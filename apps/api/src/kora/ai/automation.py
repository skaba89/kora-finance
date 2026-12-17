"""Déclenchements automatiques de l'assistant IA (lot 7F).

Pour les tâches les plus fréquentes, le dossier peut demander à l'IA de **préparer**
le travail sans attendre un clic :

- ``draft_from_attachment`` : une pièce jointe à une écriture est lue (7A, passerelle
  DSIG) ; dès que la lecture réussit, une proposition d'écriture est demandée (7B) ;
- ``categorize_statements`` : un relevé importé est catégorisé en lot (7C).

Garanties :

- tout est désactivé par défaut ; activer un déclenchement exige le module « Assistant
  IA » du dossier et le droit de modifier le dossier ; chaque changement est audité ;
- un déclenchement automatique fait **exactement** la demande qu'une personne aurait
  faite (mêmes contrôles, même audit, mêmes plafonds de coût, imputés à la personne
  qui a déposé la pièce ou importé le relevé) ; il ne valide ni n'applique rien ;
- il est « au mieux » : un service désactivé, un plafond atteint ou une file
  injoignable sont journalisés et n'empêchent jamais le dépôt ou l'import d'aboutir ;
  la personne peut toujours demander l'action à la main.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.ai import proposals, reading, statement_categories
from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.core.errors import ConflictError, KoraError
from kora.models.ai import AiAutomationSettings, AttachmentReading, ReadingStatus
from kora.tenancy.module_config import effective_modules, require_enabled_module
from kora.tenancy.modules import Module, ModuleStatus

logger = logging.getLogger(__name__)

TRIGGERS = ("draft_from_attachment", "categorize_statements")


@dataclass(frozen=True)
class Settings:
    draft_from_attachment: bool
    categorize_statements: bool
    revision: int


def _row(session: Session, company_id: uuid.UUID) -> AiAutomationSettings | None:
    return session.execute(
        select(AiAutomationSettings).where(AiAutomationSettings.tenant_id == company_id)
    ).scalar_one_or_none()


def current(session: Session, company_id: uuid.UUID) -> Settings:
    row = _row(session, company_id)
    if row is None:
        return Settings(draft_from_attachment=False, categorize_statements=False, revision=0)
    return Settings(row.draft_from_attachment, row.categorize_statements, row.revision)


def update(
    session: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    ip_address: str | None,
    draft_from_attachment: bool,
    categorize_statements: bool,
    expected_revision: int,
) -> Settings:
    if draft_from_attachment or categorize_statements:
        require_enabled_module(session, company_id, Module.AI)
    row = session.execute(
        select(AiAutomationSettings)
        .where(AiAutomationSettings.tenant_id == company_id)
        .with_for_update()
    ).scalar_one_or_none()
    revision = row.revision if row is not None else 0
    if revision != expected_revision:
        raise ConflictError("Les réglages ont été modifiés entre-temps : rechargez la page.")
    before = current(session, company_id)
    if row is None:
        row = AiAutomationSettings(tenant_id=company_id, revision=0)
        session.add(row)
    row.draft_from_attachment = draft_from_attachment
    row.categorize_statements = categorize_statements
    row.revision = revision + 1
    row.updated_by_user_id = user_id
    session.flush()
    record_event(
        session,
        action="ai_automation.updated",
        entity_type="ai_automation_settings",
        entity_id=company_id,
        payload={
            "avant": {
                "draft_from_attachment": before.draft_from_attachment,
                "categorize_statements": before.categorize_statements,
            },
            "apres": {
                "draft_from_attachment": draft_from_attachment,
                "categorize_statements": categorize_statements,
            },
        },
        actor_user_id=user_id,
        ip_address=ip_address,
    )
    session.commit()
    return current(session, company_id)


def _active(session: Session, company_id: uuid.UUID, trigger: str) -> bool:
    """Déclenchement voulu par le dossier ET module toujours actif (il a pu être
    désactivé depuis)."""
    settings = current(session, company_id)
    if not getattr(settings, trigger):
        return False
    return effective_modules(session, company_id)[Module.AI] == ModuleStatus.ENABLED


def _traced(
    session: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    trigger: str,
    step: str,
    target: uuid.UUID,
) -> None:
    """Trace d'audit distincte : la demande enregistrée au nom de la personne n'a pas
    été faite d'un clic, mais par le déclenchement automatique du dossier."""
    record_event(
        session,
        action="ai_automation.triggered",
        entity_type="ai_automation_settings",
        entity_id=company_id,
        payload={"declencheur": trigger, "etape": step, "cible": str(target)},
        actor_user_id=user_id,
        ip_address=None,
    )
    session.commit()


def _skipped(session: Session, trigger: str, target: uuid.UUID, exc: KoraError) -> None:
    session.rollback()
    logger.info(
        "Déclenchement IA automatique non effectué",
        extra={"declencheur": trigger, "cible": str(target), "motif": type(exc).__name__},
    )


def after_attachment_added(
    session: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    ip_address: str | None,
    attachment_id: uuid.UUID,
) -> bool:
    """Après le dépôt d'une pièce (transaction du dépôt déjà validée) : demande sa
    lecture si le dossier l'a voulu. Renvoie vrai si une lecture a été mise en file."""
    from kora.worker import tasks  # noqa: PLC0415  (cycle d'import)
    from kora.worker.enqueue import enqueue  # noqa: PLC0415

    if not _active(session, company_id, "draft_from_attachment"):
        session.rollback()
        return False
    if not get_settings().ai_reading_enabled:
        session.rollback()
        return False
    try:
        requested = reading.request(
            session,
            company_id=company_id,
            user_id=user_id,
            ip_address=ip_address,
            attachment_id=attachment_id,
        )
        if requested.enqueue:
            _traced(
                session,
                company_id=company_id,
                user_id=user_id,
                trigger="draft_from_attachment",
                step="lecture",
                target=attachment_id,
            )
            enqueue(tasks.read_attachment, str(company_id), str(requested.reading.id))
    except KoraError as exc:
        _skipped(session, "draft_from_attachment", attachment_id, exc)
        return False
    return requested.enqueue


def after_reading_succeeded(session: Session, reading_id: uuid.UUID) -> bool:
    """Dans le worker, après une lecture : si elle a réussi et que le dossier l'a
    voulu, demande la proposition d'écriture au nom de la personne qui a demandé la
    lecture. Renvoie vrai si une proposition a été mise en file."""
    from kora.worker import tasks  # noqa: PLC0415  (cycle d'import)
    from kora.worker.enqueue import enqueue  # noqa: PLC0415

    row = session.get(AttachmentReading, reading_id)
    if row is None or row.status != ReadingStatus.SUCCEEDED:
        session.rollback()
        return False
    company_id, attachment_id, user_id = row.tenant_id, row.attachment_id, row.requested_by_user_id
    if not _active(session, company_id, "draft_from_attachment"):
        session.rollback()
        return False
    if not get_settings().ai_claude_enabled:
        session.rollback()
        return False
    try:
        requested = proposals.request(
            session,
            company_id=company_id,
            user_id=user_id,
            ip_address=None,
            attachment_id=attachment_id,
        )
        if requested.enqueue:
            _traced(
                session,
                company_id=company_id,
                user_id=user_id,
                trigger="draft_from_attachment",
                step="proposition",
                target=attachment_id,
            )
            enqueue(tasks.propose_from_attachment, str(company_id), str(requested.proposal.id))
    except KoraError as exc:
        _skipped(session, "draft_from_attachment", attachment_id, exc)
        return False
    return requested.enqueue


def after_statement_imported(
    session: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    ip_address: str | None,
    statement_id: uuid.UUID,
) -> bool:
    """Après l'import d'un relevé (transaction de l'import déjà validée) : demande sa
    catégorisation en lot si le dossier l'a voulu."""
    from kora.worker import tasks  # noqa: PLC0415  (cycle d'import)
    from kora.worker.enqueue import enqueue  # noqa: PLC0415

    if not _active(session, company_id, "categorize_statements"):
        session.rollback()
        return False
    if not get_settings().ai_claude_enabled:
        session.rollback()
        return False
    try:
        requested = statement_categories.request(
            session,
            company_id=company_id,
            user_id=user_id,
            ip_address=ip_address,
            statement_id=statement_id,
        )
        if requested.enqueue:
            _traced(
                session,
                company_id=company_id,
                user_id=user_id,
                trigger="categorize_statements",
                step="categorisation",
                target=statement_id,
            )
            enqueue(tasks.categorize_statement, str(company_id), str(requested.categorization.id))
    except KoraError as exc:
        _skipped(session, "categorize_statements", statement_id, exc)
        return False
    return requested.enqueue
