"""Déclenchements automatiques de l'assistant IA (lot 7F) : réglages du dossier.

Tout est désactivé par défaut. Un déclenchement ne fait que demander ce qu'une
personne aurait demandé d'un clic ; rien n'est validé ni appliqué en comptabilité."""

import uuid

from fastapi import APIRouter
from pydantic import BaseModel, Field

from kora.ai import automation
from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, RequestBody
from kora.auth.deps import Ctx, DbSession
from kora.core.config import get_settings
from kora.tenancy.deps import CompanyUpdate, EntriesRead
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
    revision: int
    availability: AutomationAvailability


class AutomationIn(RequestBody):
    draft_from_attachment: bool
    categorize_statements: bool
    expected_revision: int = Field(ge=0)


def _out(db: DbSession, company_id: uuid.UUID, settings: automation.Settings) -> AutomationOut:
    server = get_settings()
    modules = effective_modules(db, company_id)
    return AutomationOut(
        draft_from_attachment=settings.draft_from_attachment,
        categorize_statements=settings.categorize_statements,
        revision=settings.revision,
        availability=AutomationAvailability(
            module_enabled=modules[Module.AI] == ModuleStatus.ENABLED,
            reading_service=server.ai_reading_enabled,
            claude_service=server.ai_claude_enabled,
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
    module « Assistant IA » du dossier."""
    settings = automation.update(
        db,
        company_id=tenant.company_id,
        user_id=tenant.user.id,
        ip_address=ctx.ip_address,
        draft_from_attachment=body.draft_from_attachment,
        categorize_statements=body.categorize_statements,
        expected_revision=body.expected_revision,
    )
    return _out(db, tenant.company_id, settings)
