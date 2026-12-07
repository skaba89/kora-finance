"""Lecture commerciale des plafonds ; aucune décision d'autorisation métier."""

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.core.errors import BusinessRuleError
from kora.models.licenses import CommercialLicensePeriod
from kora.models.offers import CommercialOfferVersion
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.quota_policy import QuotaPolicy


def read_dossier_quotas(
    session: Session, *, actor_id: uuid.UUID, company_id: uuid.UUID, as_of: date
) -> QuotaPolicy | None:
    """Retourne les plafonds de la période, même suspendue, sans les appliquer.

    None indique une absence de période ; QuotaPolicy() une offre illimitée.
    Le contexte commercial multi-dossiers reste à modéliser séparément.
    """
    if type(as_of) is not date:
        raise BusinessRuleError("Date civile requise.")
    bind_module_client(session, actor_id, company_id)
    return policy_at(session, company_id, as_of)


def policy_at(session: Session, company_id: uuid.UUID, as_of: date) -> QuotaPolicy | None:
    """Plafonds de la période couvrant `as_of` (même suspendue) ; tenant déjà lié.

    Partagé par la lecture plateforme et le contrôle des quotas (C01-B)."""
    row = session.execute(
        select(CommercialOfferVersion.active_dossiers, CommercialOfferVersion.collaborators)
        .join(
            CommercialLicensePeriod,
            (CommercialLicensePeriod.offer_code == CommercialOfferVersion.code)
            & (CommercialLicensePeriod.offer_version == CommercialOfferVersion.version),
        )
        .where(
            CommercialLicensePeriod.tenant_id == company_id,
            CommercialLicensePeriod.starts_on <= as_of,
            CommercialLicensePeriod.ends_on > as_of,
        )
    ).one_or_none()
    if row is None:
        return None
    return QuotaPolicy(active_dossiers=row.active_dossiers, collaborators=row.collaborators)
