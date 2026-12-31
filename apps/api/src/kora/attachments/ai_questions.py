"""Questions sur les pièces du dossier (lot A09) : demandes, recherche et exécution par
le worker.

Mêmes garanties que 7G–7I : module « Assistant IA » activé et moteur prêt, quotas
partagés des propositions IA, appel externe hors de toute transaction, audit sans la
question (longueur seulement), historique propre à chaque personne.

La recherche est faite par Kora, sous la RLS du dossier : recherche plein texte
PostgreSQL (`to_tsvector('simple', unaccent(…))`) sur le texte déjà reconnu des pièces
(`attachment_readings`, lecture réussie de chaque pièce). Aucun
embedding ni pgvector. Seuls quelques passages bornés partent vers l'IA
(`ai/doc_answering.py`) ; sans passage trouvé, l'IA n'est pas appelée.
"""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.ai import claude, doc_answering, provider
from kora.ai.guided_drafting import DraftRejected
from kora.ai.proposals import disabled, reserve
from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.core.errors import BusinessRuleError, NotFoundError
from kora.models.ai import AiDocQuestion, AttachmentReading, ProposalStatus, ReadingStatus
from kora.models.attachments import Attachment
from kora.models.common import utcnow
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module

logger = logging.getLogger(__name__)

MAX_TOKENS = 1024
HISTORY = 20
STALE_AFTER = timedelta(minutes=10)


def request(
    session: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    ip_address: str | None,
    question: str,
) -> AiDocQuestion:
    settings = get_settings()
    if not provider.enabled(settings):
        raise disabled()
    require_enabled_module(session, company_id, Module.AI)
    cleaned = " ".join(question.split())
    if not cleaned:
        raise BusinessRuleError("La question est vide.")
    if len(cleaned) > doc_answering.MAX_QUESTION:
        raise BusinessRuleError(f"La question dépasse {doc_answering.MAX_QUESTION} caractères.")
    if not doc_answering.terms(cleaned):
        raise BusinessRuleError(
            "La question ne contient aucun mot à chercher : précisez ce que vous cherchez."
        )
    reserve(company_id, user_id)
    row = AiDocQuestion(
        tenant_id=company_id,
        question=cleaned,
        status=ProposalStatus.PENDING,
        requested_by_user_id=user_id,
    )
    session.add(row)
    session.flush()
    record_event(
        session,
        action="ai_doc_question.requested",
        entity_type="ai_doc_question",
        entity_id=row.id,
        # La question reste dans la table du dossier ; l'audit n'en garde que la taille.
        payload={"longueur": len(cleaned)},
        actor_user_id=user_id,
        ip_address=ip_address,
    )
    session.commit()
    return row


def history(session: Session, company_id: uuid.UUID, user_id: uuid.UUID) -> list[AiDocQuestion]:
    """Dernières questions de la personne dans ce dossier (les plus récentes d'abord)."""
    return list(
        session.execute(
            select(AiDocQuestion)
            .where(
                AiDocQuestion.tenant_id == company_id,
                AiDocQuestion.requested_by_user_id == user_id,
            )
            .order_by(AiDocQuestion.created_at.desc(), AiDocQuestion.id)
            .limit(HISTORY)
        ).scalars()
    )


def get(
    session: Session, company_id: uuid.UUID, user_id: uuid.UUID, question_id: uuid.UUID
) -> AiDocQuestion:
    row = session.execute(
        select(AiDocQuestion).where(
            AiDocQuestion.id == question_id,
            AiDocQuestion.tenant_id == company_id,
            AiDocQuestion.requested_by_user_id == user_id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Question introuvable.")
    return row


def is_stale(row: AiDocQuestion) -> bool:
    return row.status == ProposalStatus.PENDING and row.created_at < utcnow() - STALE_AFTER


# --- Recherche (sous la RLS du dossier)


def search(
    session: Session, company_id: uuid.UUID, words: list[str]
) -> list[doc_answering.Document]:
    """Pièces du dossier dont le texte reconnu contient un des mots, les plus
    pertinentes d'abord (5 au plus). Une lecture par pièce (contrainte d'unicité)."""
    query = doc_answering.tsquery(words)
    if not query:
        return []
    vector = func.to_tsvector("simple", func.unaccent(AttachmentReading.text))
    tsq = func.to_tsquery("simple", query)
    rows = session.execute(
        select(Attachment.id, Attachment.entry_id, Attachment.filename, AttachmentReading.text)
        .join(
            AttachmentReading,
            (AttachmentReading.attachment_id == Attachment.id)
            & (AttachmentReading.tenant_id == Attachment.tenant_id),
        )
        .where(
            Attachment.tenant_id == company_id,
            AttachmentReading.status == ReadingStatus.SUCCEEDED,
            AttachmentReading.text.is_not(None),
            vector.op("@@")(tsq),
        )
        .order_by(func.ts_rank(vector, tsq).desc(), Attachment.created_at.desc())
        .limit(doc_answering.MAX_DOCUMENTS)
    ).all()
    return [
        doc_answering.Document(
            attachment_id=aid, entry_id=entry_id, filename=filename, text=text or ""
        )
        for aid, entry_id, filename, text in rows
    ]


# --- Exécution par le worker


def _finish(
    session: Session,
    question_id: uuid.UUID,
    *,
    result: dict[str, Any] | None = None,
    structured: claude.Structured[doc_answering.DocAnswer] | None = None,
    error_code: str | None = None,
) -> None:
    row = session.execute(
        select(AiDocQuestion).where(AiDocQuestion.id == question_id).with_for_update()
    ).scalar_one_or_none()
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    row.completed_at = utcnow()
    if structured is not None:
        row.model = structured.model
        row.input_tokens = structured.input_tokens
        row.output_tokens = structured.output_tokens
    if result is None:
        row.status = ProposalStatus.FAILED
        row.error_code = error_code or "error"
    else:
        row.status = ProposalStatus.SUCCEEDED
        row.result = result
    session.commit()
    logger.info(
        "Question sur les pièces terminée",
        extra={"demande": str(question_id), "statut": row.status, "code": row.error_code},
    )


def perform(session: Session, question_id: uuid.UUID) -> None:
    """Exécutée par le worker, la session étant liée au tenant de la demande."""
    settings = get_settings()
    row = session.get(AiDocQuestion, question_id)
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    question = row.question
    words = doc_answering.terms(question)
    found = doc_answering.excerpts(search(session, row.tenant_id, words), words)
    if not found:
        session.rollback()
        _finish(session, question_id, result=doc_answering.nothing())
        return
    if not provider.ready(settings):
        session.rollback()
        _finish(session, question_id, error_code="disabled")
        return
    session.rollback()  # rien n'est verrouillé pendant l'appel externe
    try:
        structured = provider.structured(
            system=doc_answering.SYSTEM,
            user=doc_answering.user_prompt(question, found),
            schema=doc_answering.DocAnswer,
            max_tokens=MAX_TOKENS,
        )
    except claude.ClaudeError as exc:
        _finish(session, question_id, error_code=exc.code)
        return
    try:
        result = doc_answering.check(structured.value, found)
    except DraftRejected as exc:
        _finish(session, question_id, structured=structured, error_code=exc.code)
        return
    _finish(session, question_id, result=result, structured=structured)
