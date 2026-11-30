"""Outbox durable des emails sortants (KF-22 / HYG-1).

Le worker écrit chaque message dans `email_outbox` avant de l'enfiler : si
Redis est indisponible (ou si le worker meurt entre commit et enfilage), la
ligne reste `pending` et le balayage périodique `sweep_email_outbox` la
re-enfile. La confirmation d'envoi (`dispatched`, posée par le worker après
`sender.send`) rend le balayage idempotent : une ligne confirmée n'est jamais
re-enfilée. Après `MAX_ATTEMPTS` enfilements sans confirmation, la ligne passe
`dead` (lettre morte) et est signalée dans les journaux pour exploitation.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.email.sender import SerializedEmail
from kora.models.email_outbox import EmailOutbox, OutboxStatus

logger = logging.getLogger(__name__)

# Délai de sécurité : une ligne très récente peut déjà être en route vers le
# worker (enfilage réussi, confirmation pas encore revenue) — le balayage ne
# re-enfile que ce qui est plus ancien que ce délai.
SAFETY_DELAY_SECONDS = 120
# Enfilements sans confirmation avant lettre morte (tick horaire du
# planificateur : la ligne meurt après environ un jour de file injoignable).
MAX_ATTEMPTS = 20
# Taille d'un lot de balayage : borné, le tick suivant reprend la suite.
BATCH_LIMIT = 50


def record_pending(session: Session, message: SerializedEmail) -> EmailOutbox:
    """Enregistre le message sérialisé avant l'enfilage (doublon durable)."""
    now = datetime.now(UTC)
    row = EmailOutbox(
        id=uuid.uuid4(),
        payload=dict(message),
        status=OutboxStatus.PENDING,
        attempts=0,
        last_error=None,
        created_at=now,
        dispatched_at=None,
        updated_at=now,
    )
    session.add(row)
    session.flush()
    return row


def sweep_pending(
    session: Session,
    *,
    now: datetime,
    delay_seconds: int = SAFETY_DELAY_SECONDS,
    max_attempts: int = MAX_ATTEMPTS,
    limit: int = BATCH_LIMIT,
) -> list[EmailOutbox]:
    """Lettres mortes puis retourne les messages durables à (re)enfiler.

    Sélection : lignes `pending` plus anciennes que le délai de sécurité et
    sous le plafond de tentatives ; chaque ligne retournée voit son compteur
    d'enfilements incrémenté. Verrouillage `FOR UPDATE SKIP LOCKED` : deux
    balayages simultanés (deux planificateurs, tick doublé) se partagent les
    lots sans jamais enfileter deux fois la même ligne dans un même tour.
    """
    deadline = now - timedelta(seconds=delay_seconds)

    # D'abord les lettres mortes : lignes enfilees max_attempts fois jamais
    # confirmees — le filet a echoue, une alerte remplace les nouveaux essais.
    dead = list(
        session.scalars(
            select(EmailOutbox)
            .where(
                EmailOutbox.status == OutboxStatus.PENDING,
                EmailOutbox.attempts >= max_attempts,
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    )
    for row in dead:
        row.status = OutboxStatus.DEAD
        row.updated_at = now
    if dead:
        session.flush()
        logger.warning("emails en lettre morte", extra={"nombre": len(dead)})

    rows = list(
        session.scalars(
            select(EmailOutbox)
            .where(
                EmailOutbox.status == OutboxStatus.PENDING,
                EmailOutbox.created_at <= deadline,
                EmailOutbox.attempts < max_attempts,
            )
            .order_by(EmailOutbox.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    )
    for row in rows:
        row.attempts += 1
        row.updated_at = now
    return rows


def mark_dispatched(session: Session, outbox_id: uuid.UUID, *, now: datetime | None = None) -> bool:
    """Confirme l'envoi effectif (appelé par le worker après `sender.send`).

    Idempotent : une ligne déjà confirmée (ou morte) n'est pas retouchée, un
    doublon de message dans la file ne réécrit pas l'historique.
    """
    row = session.get(EmailOutbox, outbox_id, with_for_update=True)
    if row is None or row.status != OutboxStatus.PENDING:
        return False
    row.status = OutboxStatus.DISPATCHED
    row.dispatched_at = now if now is not None else datetime.now(UTC)
    row.updated_at = row.dispatched_at
    return True
