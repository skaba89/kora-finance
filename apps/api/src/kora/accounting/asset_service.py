"""Consultation du registre par un utilisateur authentifié et autorisé."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.asset_schedule import AssetPeriod, asset_schedule
from kora.core.errors import BusinessRuleError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.assets import FixedAsset
from kora.models.identity import User
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


def _authorize(session: Session, user: User, company_id: uuid.UUID) -> None:
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_READ not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)


def list_assets(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[FixedAsset]:
    _authorize(session, user, company_id)
    if not 1 <= limit <= 200 or offset < 0:
        raise BusinessRuleError("Pagination invalide.")
    return list(
        session.scalars(
            select(FixedAsset)
            .where(FixedAsset.tenant_id == company_id)
            .order_by(FixedAsset.code, FixedAsset.id)
            .limit(limit)
            .offset(offset)
        )
    )


def read_asset_schedule(
    session: Session, user: User, company_id: uuid.UUID, asset_id: uuid.UUID
) -> tuple[AssetPeriod, ...]:
    _authorize(session, user, company_id)
    asset = session.scalar(
        select(FixedAsset).where(FixedAsset.tenant_id == company_id, FixedAsset.id == asset_id)
    )
    if asset is None:
        raise NotFoundError("Immobilisation introuvable.")
    return asset_schedule(cost=asset.cost, residual=asset.residual, periods=asset.periods)
