"""D2-c : échéances des licences pour la console DSIG.

Lecture seule, réservée à l'administration plateforme. Les périodes de licence sont
sous RLS forcée : chaque dossier est lu tenant lié, l'un après l'autre, dans la même
transaction, puis le contexte plateforme est rétabli. Aucune fonction `SECURITY
DEFINER`, aucun prix, aucune donnée comptable.

Coût : une requête par dossier listé. Le filtre « expire bientôt » parcourt tous les
dossiers actifs (pas d'index transversal possible sous RLS) ; acceptable à l'échelle
visée (quelques centaines de dossiers), à revoir au-delà.
"""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.core.errors import BusinessRuleError
from kora.db.tenant import bind_tenant
from kora.models.identity import Company
from kora.tenancy.license_expiry import standing
from kora.tenancy.module_admin import _require_platform

# « Expire bientôt » : fin dans 30 jours ou moins, ou expirée depuis moins de 30 jours,
# sans période suivante programmée.
EXPIRING_DAYS = 30


@dataclass(frozen=True, slots=True)
class LicenseOverviewItem:
    id: uuid.UUID
    legal_name: str
    status: str
    kind: str | None
    last_day: date | None
    days_left: int | None
    expiring: bool


@dataclass(frozen=True, slots=True)
class LicenseOverviewPage:
    items: list[LicenseOverviewItem]
    total: int
    limit: int
    offset: int


def _item(session: Session, company_id: uuid.UUID, name: str, today: date) -> LicenseOverviewItem:
    bind_tenant(session, company_id)
    value = standing(session, company_id=company_id, today=today)
    expiring = (
        value.status in {"trial", "active", "expired"}
        and value.banner
        and value.days_left is not None
        and -EXPIRING_DAYS < value.days_left <= EXPIRING_DAYS
    )
    return LicenseOverviewItem(
        company_id, name, value.status, value.kind, value.last_day, value.days_left, expiring
    )


def license_overview(
    session: Session,
    actor_id: uuid.UUID,
    *,
    today: date,
    expiring_only: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> LicenseOverviewPage:
    _require_platform(session, actor_id)
    if not 1 <= limit <= 200 or offset < 0:
        raise BusinessRuleError("Pagination invalide.")
    ordered = select(Company.id, Company.legal_name).order_by(Company.legal_name, Company.id)
    try:
        if not expiring_only:
            total = session.scalar(select(func.count()).select_from(Company)) or 0
            rows = list(session.execute(ordered.offset(offset).limit(limit)))
            items = [_item(session, row.id, row.legal_name, today) for row in rows]
            return LicenseOverviewPage(items, total, limit, offset)
        active = list(session.execute(ordered.where(Company.archived_at.is_(None))))
        matching = [
            item
            for item in (_item(session, row.id, row.legal_name, today) for row in active)
            if item.expiring
        ]
        # Les plus urgentes d'abord : expirées, puis par jours restants.
        matching.sort(key=lambda item: (item.days_left or 0, item.legal_name))
        return LicenseOverviewPage(matching[offset : offset + limit], len(matching), limit, offset)
    finally:
        bind_tenant(session, None)
