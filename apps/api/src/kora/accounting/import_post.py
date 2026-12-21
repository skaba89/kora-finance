"""Validation en masse des brouillons d'un import confirmé (lot L2).

- acte explicite d'un utilisateur autorisé à valider (`entries:post`), jamais
  automatique à la confirmation ;
- tout ou rien : une seule transaction ; la première écriture refusée (période
  verrouillée, compte désactivé ou devenu de regroupement, déséquilibre après
  modification…) annule l'ensemble et la désigne par sa référence et sa date ;
- ordre chronologique (date, référence) : la numérotation suit les dates ;
- mêmes contrôles que la validation unitaire (`post_pending`), chaque validation
  restant tracée dans l'audit, plus un événement de synthèse `import.posted` ;
- seuls les brouillons encore présents sont validés : un brouillon supprimé ou
  déjà validé à la main est ignoré.

La transaction tient le verrou de l'exercice pendant toute la validation : les
autres validations du dossier attendent, comme lors d'une clôture.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.entries import Actor, post_pending
from kora.accounting.import_storage import _check_rate
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ForbiddenError, NotFoundError
from kora.db.session import get_sessionmaker
from kora.db.tenant import bind_tenant
from kora.models.common import utcnow
from kora.models.identity import User
from kora.models.imports import ImportBatch, ImportBatchEntry
from kora.models.ledger import EntryStatus, JournalEntry
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


@dataclass(frozen=True)
class ImportPosting:
    """Résultat borné : un compte d'écritures, jamais leur contenu."""

    batch_id: uuid.UUID
    posted_at: datetime
    entries: int


def _authorize(session: Session, user: User, company_id: uuid.UUID) -> None:
    bind_tenant(session, company_id)
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if Permission.ENTRIES_POST not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas de valider des écritures.")


def post_staged_import(
    user: User, company_id: uuid.UUID, batch_id: uuid.UUID, *, actor: Actor
) -> ImportPosting:
    """Valide (numérote) tous les brouillons encore présents d'un import confirmé."""
    _check_rate(user.id, company_id, "post")
    with get_sessionmaker()() as session, session.begin():
        _authorize(session, user, company_id)
        batch = session.scalar(
            select(ImportBatch)
            .where(ImportBatch.tenant_id == company_id, ImportBatch.id == batch_id)
            .with_for_update()
        )
        if batch is None or batch.expires_at <= utcnow():
            raise NotFoundError("Import introuvable ou expiré.")
        if batch.confirmed_at is None:
            raise BusinessRuleError("Confirmez l'import avant de valider ses écritures.")
        entries = list(
            session.scalars(
                select(JournalEntry)
                .join(
                    ImportBatchEntry,
                    (ImportBatchEntry.tenant_id == JournalEntry.tenant_id)
                    & (ImportBatchEntry.entry_id == JournalEntry.id),
                )
                .where(
                    ImportBatchEntry.batch_id == batch_id,
                    JournalEntry.tenant_id == company_id,
                    JournalEntry.status == EntryStatus.DRAFT,
                )
                .order_by(JournalEntry.entry_date, JournalEntry.reference, JournalEntry.id)
                .with_for_update(of=JournalEntry)
            )
        )
        if not entries:
            raise BusinessRuleError("Aucun brouillon de cet import n'est à valider.")
        for entry in entries:
            try:
                post_pending(session, actor, entry)
            except BusinessRuleError as exc:
                raise BusinessRuleError(
                    f"Écriture « {entry.reference} » du {entry.entry_date:%d/%m/%Y} : "
                    f"{exc.detail} Aucune écriture de l'import n'a été validée.",
                    errors=exc.errors,
                ) from exc
        now = utcnow()
        record_event(
            session,
            action="import.posted",
            entity_type="accounting_import_batch",
            entity_id=batch_id,
            payload={"ecritures": len(entries)},
            actor_user_id=actor.user_id,
            ip_address=actor.ctx.ip_address,
        )
        return ImportPosting(batch_id=batch_id, posted_at=now, entries=len(entries))
