"""Lecture assistée d'une pièce justificative (lot 7A).

Déroulé : l'utilisateur demande la lecture (route HTTP) → une ligne « pending » est
enregistrée et auditée → le worker lit la pièce chiffrée, l'envoie à la passerelle IA
DSIG, puis enregistre le texte reconnu et les suggestions (ou l'échec, avec un code).

Garanties :
- désactivée par défaut (`KORA_AI_READING_ENABLED`) : aucun appel réseau sinon ;
- une seule lecture par pièce ; redemander une lecture réussie ou en cours ne
  rappelle pas la passerelle ; une lecture échouée peut être relancée ;
- aucune transaction n'est gardée ouverte pendant l'appel à la passerelle ;
- **aucune écriture comptable n'est créée ni modifiée** (règle de la phase 7, testée).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.ai import gateway, suggestions
from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.core.errors import ConflictError, NotFoundError, ServiceUnavailableError
from kora.models.ai import AttachmentReading, ReadingStatus
from kora.models.attachments import Attachment
from kora.models.common import utcnow

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Requested:
    reading: AttachmentReading
    # Vrai si une lecture doit être mise en file (nouvelle, relancée ou bloquée).
    enqueue: bool


def disabled() -> ServiceUnavailableError:
    return ServiceUnavailableError(
        "La lecture assistée des pièces n'est pas activée sur ce service."
    )


def _attachment(session: Session, company_id: uuid.UUID, attachment_id: uuid.UUID) -> Attachment:
    attachment = session.execute(
        select(Attachment).where(Attachment.id == attachment_id, Attachment.tenant_id == company_id)
    ).scalar_one_or_none()
    if attachment is None:
        raise NotFoundError("Pièce introuvable.")
    return attachment


def get(session: Session, company_id: uuid.UUID, attachment_id: uuid.UUID) -> AttachmentReading:
    _attachment(session, company_id, attachment_id)
    reading = session.execute(
        select(AttachmentReading).where(
            AttachmentReading.tenant_id == company_id,
            AttachmentReading.attachment_id == attachment_id,
        )
    ).scalar_one_or_none()
    if reading is None:
        raise NotFoundError("Aucune lecture demandée pour cette pièce.")
    return reading


def request(
    session: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    ip_address: str | None,
    attachment_id: uuid.UUID,
) -> Requested:
    settings = get_settings()
    if not settings.ai_reading_enabled:
        raise disabled()
    # Verrou de la pièce : deux demandes simultanées ne créent qu'une lecture.
    attachment = session.execute(
        select(Attachment)
        .where(Attachment.id == attachment_id, Attachment.tenant_id == company_id)
        .with_for_update()
    ).scalar_one_or_none()
    if attachment is None:
        raise NotFoundError("Pièce introuvable.")
    reading = session.execute(
        select(AttachmentReading).where(
            AttachmentReading.tenant_id == company_id,
            AttachmentReading.attachment_id == attachment_id,
        )
    ).scalar_one_or_none()
    stale = timedelta(seconds=settings.ai_gateway_timeout_seconds + 60)
    if reading is not None and reading.status == ReadingStatus.SUCCEEDED:
        session.commit()
        return Requested(reading, enqueue=False)
    if reading is not None and reading.status == ReadingStatus.PENDING:
        # Encore en cours, sauf si elle n'a pas bougé depuis plus que le délai
        # d'appel : la mise en file a pu échouer après l'enregistrement.
        blocked = reading.updated_at < utcnow() - stale
        if blocked:
            reading.updated_at = utcnow()  # une seule remise en file par délai
        session.commit()
        return Requested(reading, enqueue=blocked)
    if reading is None:
        reading = AttachmentReading(
            tenant_id=company_id,
            attachment_id=attachment_id,
            status=ReadingStatus.PENDING,
            requested_by_user_id=user_id,
        )
        session.add(reading)
    else:  # échouée : relance de la même ligne
        reading.status = ReadingStatus.PENDING
        reading.error_code = None
        reading.completed_at = None
        reading.requested_by_user_id = user_id
    session.flush()
    record_event(
        session,
        action="attachment.reading_requested",
        entity_type="attachment",
        entity_id=attachment.id,
        payload={"reading_id": str(reading.id), "entry_id": str(attachment.entry_id)},
        actor_user_id=user_id,
        ip_address=ip_address,
    )
    session.commit()
    return Requested(reading, enqueue=True)


def _finish(
    session: Session,
    reading_id: uuid.UUID,
    *,
    extraction: gateway.Extraction | None = None,
    error_code: str | None = None,
) -> None:
    reading = session.execute(
        select(AttachmentReading).where(AttachmentReading.id == reading_id).with_for_update()
    ).scalar_one_or_none()
    if reading is None or reading.status != ReadingStatus.PENDING:
        session.rollback()
        return
    reading.completed_at = utcnow()
    if extraction is None:
        reading.status = ReadingStatus.FAILED
        reading.error_code = error_code or "error"
    else:
        limit = get_settings().ai_reading_max_chars
        reading.status = ReadingStatus.SUCCEEDED
        reading.error_code = None
        reading.text = extraction.text[:limit]
        reading.text_truncated = len(extraction.text) > limit
        reading.pages = extraction.pages
        reading.confidence_pct = extraction.confidence_pct
        reading.model = extraction.method[:64]
        # Suggestions calculées sur le texte complet, pas sur la partie conservée.
        reading.suggestions = suggestions.suggest(extraction.text)
    session.commit()
    logger.info(
        "Lecture de pièce terminée",
        extra={"lecture": str(reading_id), "statut": reading.status, "code": reading.error_code},
    )


def perform(session: Session, reading_id: uuid.UUID) -> None:
    """Exécutée par le worker, la session étant liée au tenant de la lecture."""
    from kora.attachments import service as attachments  # noqa: PLC0415  (cycle d'import)

    settings = get_settings()
    reading = session.get(AttachmentReading, reading_id)
    if reading is None or reading.status != ReadingStatus.PENDING:
        session.rollback()
        return
    company_id, attachment_id = reading.tenant_id, reading.attachment_id
    if not settings.ai_reading_enabled or settings.ai_gateway_key is None:
        session.rollback()
        _finish(session, reading_id, error_code="disabled")
        return
    try:
        attachment, content = attachments.read(session, company_id, attachment_id)
    except NotFoundError:
        session.rollback()
        return  # pièce retirée : la lecture a disparu avec elle (cascade)
    except ConflictError:
        _finish(session, reading_id, error_code="corrupted")
        return
    except (BotoCoreError, ClientError, ServiceUnavailableError):
        logger.warning(
            "Stockage injoignable pendant une lecture", extra={"lecture": str(reading_id)}
        )
        _finish(session, reading_id, error_code="storage_unavailable")
        return
    # `attachments.read` a clos la transaction : rien n'est verrouillé pendant l'appel.
    try:
        extraction = gateway.extract(
            settings.ai_gateway_url,
            settings.ai_gateway_key.get_secret_value(),
            settings.ai_gateway_timeout_seconds,
            content,
            attachment.content_type,
        )
    except gateway.GatewayError as exc:
        _finish(session, reading_id, error_code=exc.code)
        return
    _finish(session, reading_id, extraction=extraction)
