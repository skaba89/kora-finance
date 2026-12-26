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
from datetime import date
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.ai import proposals, provider, reading, statement_categories
from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.core.errors import ConflictError, KoraError
from kora.models.ai import AiAutomationSettings, AttachmentReading, ReadingStatus
from kora.models.identity import CompanyMembership
from kora.tenancy.module_config import effective_modules, require_enabled_module
from kora.tenancy.modules import Module, ModuleStatus

logger = logging.getLogger(__name__)

# Déclenchements sur événement (7F1) puis planifiés (7F2, `kora.worker.scheduler`).
TRIGGERS = ("draft_from_attachment", "categorize_statements", "weekly_review", "reminder_drafts")


@dataclass(frozen=True)
class Settings:
    draft_from_attachment: bool
    categorize_statements: bool
    weekly_review: bool
    reminder_drafts: bool
    revision: int

    def choices(self) -> dict[str, bool]:
        return {trigger: bool(getattr(self, trigger)) for trigger in TRIGGERS}


def _row(session: Session, company_id: uuid.UUID) -> AiAutomationSettings | None:
    return session.execute(
        select(AiAutomationSettings).where(AiAutomationSettings.tenant_id == company_id)
    ).scalar_one_or_none()


def current(session: Session, company_id: uuid.UUID) -> Settings:
    row = _row(session, company_id)
    if row is None:
        return Settings(False, False, False, False, revision=0)
    return Settings(
        row.draft_from_attachment,
        row.categorize_statements,
        row.weekly_review,
        row.reminder_drafts,
        row.revision,
    )


def update(
    session: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    ip_address: str | None,
    choices: dict[str, bool],
    expected_revision: int,
) -> Settings:
    """Enregistre les quatre déclenchements (`TRIGGERS`) ; un déclenchement absent de
    `choices` est désactivé."""
    wanted = {trigger: bool(choices.get(trigger, False)) for trigger in TRIGGERS}
    if any(wanted.values()):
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
    for trigger, enabled in wanted.items():
        setattr(row, trigger, enabled)
    row.revision = revision + 1
    # Les déclenchements planifiés s'exécutent au nom de la dernière personne qui a
    # enregistré les réglages (plafonds de coût et audit imputés à elle).
    row.updated_by_user_id = user_id
    session.flush()
    record_event(
        session,
        action="ai_automation.updated",
        entity_type="ai_automation_settings",
        entity_id=company_id,
        payload={"avant": before.choices(), "apres": wanted},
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


def trace(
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
    if get_settings().ai_agents_enabled:
        return _submit_agent(session, company_id, user_id, attachment_id)
    try:
        requested = reading.request(
            session,
            company_id=company_id,
            user_id=user_id,
            ip_address=ip_address,
            attachment_id=attachment_id,
        )
        if requested.enqueue:
            trace(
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


def _submit_agent(
    session: Session, company_id: uuid.UUID, user_id: uuid.UUID, attachment_id: uuid.UUID
) -> bool:
    """Orchestrateur actif (A04) : une exécution durable de l'agent « préparation de
    pièce » remplace l'enchaînement des deux tâches de fond (lecture puis proposition).
    Elle part dans la plage horaire des agents ; le plafond du jour atteint est
    journalisé, et la personne peut toujours demander la lecture d'un clic."""
    from kora.ai.agents import pieces, runs  # noqa: PLC0415  (inscrit l'agent)
    from kora.models.attachments import Attachment  # noqa: PLC0415

    attachment = session.get(Attachment, attachment_id)
    if attachment is None or attachment.tenant_id != company_id:
        session.rollback()
        return False
    try:
        created = pieces.submit_after_upload(
            session,
            company_id=company_id,
            user_id=user_id,
            attachment_id=attachment_id,
            entry_id=attachment.entry_id,
        )
    except runs.QuotaExceeded:
        session.rollback()
        logger.info(
            "Agent IA non lancé : plafond quotidien du dossier atteint",
            extra={"declencheur": "draft_from_attachment", "cible": str(attachment_id)},
        )
        return False
    if created:
        trace(
            session,
            company_id=company_id,
            user_id=user_id,
            trigger="draft_from_attachment",
            step="agent",
            target=attachment_id,
        )
    return created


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
    if not provider.enabled(get_settings()):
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
            trace(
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
    reconciling = False
    if get_settings().ai_agents_enabled:
        reconciling = _submit_reconciliation(session, company_id, user_id, statement_id)
    if not provider.enabled(get_settings()):
        session.rollback()
        return reconciling
    try:
        requested = statement_categories.request(
            session,
            company_id=company_id,
            user_id=user_id,
            ip_address=ip_address,
            statement_id=statement_id,
        )
        if requested.enqueue:
            trace(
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
        return reconciling
    return requested.enqueue or reconciling


def _submit_reconciliation(
    session: Session, company_id: uuid.UUID, user_id: uuid.UUID, statement_id: uuid.UUID
) -> bool:
    """Orchestrateur actif (A05) : une exécution de l'agent de rapprochement prépare les
    paires nettes du relevé (règles 3C, sans modèle), à revoir dans « Agents IA »."""
    from kora.ai.agents import reconciliation, runs  # noqa: PLC0415  (inscrit l'agent)

    try:
        created = reconciliation.submit_after_import(
            session, company_id=company_id, user_id=user_id, statement_id=statement_id
        )
    except runs.QuotaExceeded:
        session.rollback()
        logger.info(
            "Agent IA non lancé : plafond quotidien du dossier atteint",
            extra={"declencheur": "categorize_statements", "cible": str(statement_id)},
        )
        return False
    if created:
        trace(
            session,
            company_id=company_id,
            user_id=user_id,
            trigger="categorize_statements",
            step="agent_rapprochement",
            target=statement_id,
        )
    return created


# --- Déclenchements planifiés (7F2)

Scheduled = Literal["weekly_review", "reminder_drafts"]


def claim_scheduled(
    session: Session, company_id: uuid.UUID, trigger: Scheduled, today: date
) -> uuid.UUID | None:
    """Réserve l'exécution planifiée du jour : si le dossier l'a voulue, que le module
    est actif, que l'IA générative est activée et qu'elle n'a pas déjà tourné
    aujourd'hui, la date du jour est enregistrée (une exécution par jour au plus, quel
    qu'en soit le résultat) et la personne au nom de qui agir est renvoyée — la
    dernière à avoir enregistré les réglages, si elle est toujours membre du dossier."""
    server = get_settings()
    row = session.execute(
        select(AiAutomationSettings)
        .where(AiAutomationSettings.tenant_id == company_id)
        .with_for_update()
    ).scalar_one_or_none()
    ran_on = f"{trigger}_ran_on"
    if (
        row is None
        or not getattr(row, trigger)
        or getattr(row, ran_on) == today
        or not provider.ready(server)
        or effective_modules(session, company_id)[Module.AI] != ModuleStatus.ENABLED
    ):
        session.rollback()
        return None
    user_id = row.updated_by_user_id
    setattr(row, ran_on, today)
    member = session.execute(
        select(CompanyMembership.user_id).where(
            CompanyMembership.company_id == company_id, CompanyMembership.user_id == user_id
        )
    ).scalar_one_or_none()
    session.commit()
    if member is None:
        logger.info(
            "Déclenchement IA planifié ignoré : la personne n'a plus accès au dossier",
            extra={"declencheur": trigger, "dossier": str(company_id)},
        )
        return None
    return user_id


def skipped(session: Session, trigger: str, target: uuid.UUID, exc: KoraError) -> None:
    """Journalise un déclenchement non effectué (refus métier, plafond, service)."""
    _skipped(session, trigger, target, exc)
