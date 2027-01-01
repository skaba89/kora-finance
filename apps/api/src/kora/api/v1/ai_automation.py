"""Déclenchements automatiques de l'assistant IA (lots 7F1 et 7F2).

Tout est désactivé par défaut. Un déclenchement ne fait que demander ce qu'une
personne aurait demandé d'un clic, ou préparer un message qu'elle relira ; rien n'est
validé, appliqué ni envoyé sans elle."""

import uuid
from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel, Field

from kora.ai import automation, provider
from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, Money, RequestBody
from kora.auth.deps import Ctx, DbSession
from kora.core.config import get_settings
from kora.models.common import utcnow
from kora.sales import ai_reminders
from kora.sales import pdf as sales_pdf
from kora.tenancy.deps import CompanyUpdate, EntriesRead, SalesRead
from kora.tenancy.module_config import effective_modules
from kora.tenancy.modules import Module, ModuleStatus

router = APIRouter(prefix="/companies/{company_id}", tags=["assistant IA"])


class AutomationAvailability(BaseModel):
    module_enabled: bool = Field(description="Module « Assistant IA » actif pour ce dossier")
    reading_service: bool = Field(description="Lecture des pièces (passerelle DSIG) activée")
    claude_service: bool = Field(description="IA générative (Claude) activée sur le service")


class AutomationOut(BaseModel):
    draft_from_attachment: bool = Field(
        description="Pièce déposée : lecture puis proposition d'écriture automatiques"
    )
    categorize_statements: bool = Field(description="Relevé importé : catégorisation automatique")
    weekly_review: bool = Field(description="Chaque lundi : revue commentée de l'exercice")
    reminder_drafts: bool = Field(
        description="Chaque jour : message de relance rédigé pour les factures échues"
    )
    revision: int
    availability: AutomationAvailability


class AutomationIn(RequestBody):
    draft_from_attachment: bool
    categorize_statements: bool
    weekly_review: bool = False
    reminder_drafts: bool = False
    expected_revision: int = Field(ge=0)


def _out(db: DbSession, company_id: uuid.UUID, settings: automation.Settings) -> AutomationOut:
    server = get_settings()
    modules = effective_modules(db, company_id)
    return AutomationOut(
        **settings.choices(),
        revision=settings.revision,
        availability=AutomationAvailability(
            module_enabled=modules[Module.AI] == ModuleStatus.ENABLED,
            reading_service=server.ai_reading_enabled,
            claude_service=provider.enabled(server),
        ),
    )


@router.get("/ai/automation", responses=TENANT_ERRORS)
def get_automation(tenant: EntriesRead, db: DbSession) -> AutomationOut:
    """Déclenchements automatiques du dossier et services disponibles."""
    return _out(db, tenant.company_id, automation.current(db, tenant.company_id))


@router.put("/ai/automation", responses=WRITE_ERRORS)
def update_automation(
    body: AutomationIn, tenant: CompanyUpdate, db: DbSession, ctx: Ctx
) -> AutomationOut:
    """Active ou désactive les déclenchements automatiques (audité). Activer exige le
    module « Assistant IA » du dossier. Les déclenchements planifiés agissent au nom de
    la personne qui enregistre ces réglages."""
    settings = automation.update(
        db,
        company_id=tenant.company_id,
        user_id=tenant.user.id,
        ip_address=ctx.ip_address,
        choices=body.model_dump(include=set(automation.TRIGGERS)),
        expected_revision=body.expected_revision,
    )
    return _out(db, tenant.company_id, settings)


class ReminderDraftOut(BaseModel):
    document_id: uuid.UUID
    number: int | None
    display_number: str = Field(description="Numéro complet, comme sur le PDF et les e-mails")
    partner_name: str
    outstanding_ttc: Money
    currency: str
    days_late: int
    level: int = Field(description="Niveau de la prochaine relance")
    message: str = Field(description="Message rédigé par l'IA, champs remplis par Kora")
    created_at: datetime


@router.get("/ai/reminder-drafts", responses=TENANT_ERRORS)
def list_reminder_drafts(tenant: SalesRead, db: DbSession) -> list[ReminderDraftOut]:
    """Messages de relance préparés par l'IA pour les factures encore échues, à relire
    avant de créer la relance. Rien n'est envoyé sans une personne."""
    brouillons = ai_reminders.drafts(db, tenant.company_id, utcnow().date())
    numeros = sales_pdf.display_numbers(
        db, tenant.company_id, [d.invoice.document for d in brouillons]
    )
    return [
        ReminderDraftOut(
            document_id=d.invoice.document.id,
            number=d.invoice.document.number,
            display_number=numeros[d.invoice.document.id],
            partner_name=d.invoice.partner_name,
            outstanding_ttc=str(d.invoice.outstanding_ttc),
            currency=d.invoice.document.currency,
            days_late=d.invoice.days_late,
            level=d.invoice.next_level,
            message=d.message,
            created_at=d.created_at,
        )
        for d in brouillons
    ]
