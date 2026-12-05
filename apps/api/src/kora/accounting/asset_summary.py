"""Synthèse autorisée du registre, sans écriture comptable."""

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.core.errors import ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.assets import FixedAsset
from kora.models.identity import User
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


@dataclass(frozen=True)
class AssetCurrencySummary:
    currency: str
    count: int
    cost: int
    residual: int

    @property
    def depreciable_base(self) -> int:
        return self.cost - self.residual


def summarize_assets(
    session: Session, user: User, company_id: uuid.UUID
) -> tuple[AssetCurrencySummary, ...]:
    """Agrège par devise, sans confondre base amortissable et amortissement réalisé."""
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_READ not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    rows = session.execute(
        select(
            FixedAsset.currency,
            func.count(FixedAsset.id),
            func.sum(FixedAsset.cost),
            func.sum(FixedAsset.residual),
        )
        .where(FixedAsset.tenant_id == company_id)
        .group_by(FixedAsset.currency)
        .order_by(FixedAsset.currency)
    )
    return tuple(
        AssetCurrencySummary(currency, int(count), int(cost), int(residual))
        for currency, count, cost, residual in rows
    )
