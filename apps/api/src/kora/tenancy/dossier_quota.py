"""Quota commercial de dossiers actifs (P05-C).

Lecture et projection sous périmètre commercial explicite. Le mode
``KORA_COMMERCIAL_QUOTA_MODE`` est exposé pour l'administration ; ce module
ne refuse jamais une création (l'enforcement multi-dossiers reste hors lot).

Les dossiers archivés ne sont pas encore modélisés : tout dossier existant
compte comme actif. Le rattachement multi-dossiers d'un cabinet utilise
``ScopeKind.FIRM`` ; la licence actuelle reste liée au dossier
(``ScopeKind.COMPANY``).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.core.config import get_settings
from kora.models.common import utcnow
from kora.models.identity import Company
from kora.tenancy.collaborator_quota import collaborator_count
from kora.tenancy.commercial_scope import CommercialScope, ScopeKind
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.quota_policy import QuotaPolicy
from kora.tenancy.quota_query import policy_at
from kora.tenancy.quota_usage import ScopeUsage, summarize_scope_usage

QuotaMode = Literal["off", "observe", "enforce"]


@dataclass(frozen=True, slots=True)
class CommercialQuotaSnapshot:
    """Consommation plateforme dossiers + collaborateurs, sans effet métier."""

    usage: ScopeUsage
    licensed: bool
    mode: QuotaMode


def count_active_dossiers(session: Session, scope: CommercialScope) -> int:
    """Nombre de dossiers actifs du périmètre ; aucune décision d'autorisation."""
    if scope.kind is ScopeKind.COMPANY:
        exists = session.scalar(select(Company.id).where(Company.id == scope.subject_id))
        return 1 if exists is not None else 0
    return int(
        session.scalar(
            select(func.count()).select_from(Company).where(Company.firm_id == scope.subject_id)
        )
        or 0
    )


def company_commercial_scope(company_id: uuid.UUID) -> CommercialScope:
    """Périmètre du modèle actuel : une licence = un dossier."""
    return CommercialScope(kind=ScopeKind.COMPANY, subject_id=company_id)


def read_commercial_quota_usage(
    session: Session, *, actor_id: uuid.UUID, company_id: uuid.UUID
) -> CommercialQuotaSnapshot:
    """Lecture plateforme (administrateur DSIG) de la consommation commerciale."""
    bind_module_client(session, actor_id, company_id)
    scope = company_commercial_scope(company_id)
    policy = policy_at(session, company_id, utcnow().date())
    licensed = policy is not None
    effective = policy if policy is not None else QuotaPolicy()
    usage = summarize_scope_usage(
        scope,
        effective,
        active_dossiers=count_active_dossiers(session, scope),
        collaborators=collaborator_count(session, company_id),
    )
    return CommercialQuotaSnapshot(
        usage=usage,
        licensed=licensed,
        mode=get_settings().commercial_quota_mode,
    )
