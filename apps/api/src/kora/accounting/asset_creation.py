"""Création interne du registre ; aucune comptabilisation automatique."""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from kora.accounting.depreciation import linear_schedule
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.assets import FixedAsset
from kora.models.identity import Company, User
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


@dataclass(frozen=True)
class AssetInput:
    code: str
    label: str
    acquired_on: date
    cost: int
    residual: int
    periods: int


def create_asset(
    session: Session, user: User, company_id: uuid.UUID, asset: AssetInput
) -> uuid.UUID:
    """L'appelant possède la transaction : création et audit sont atomiques."""
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_WRITE not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    code, label = asset.code.strip(), asset.label.strip()
    if not 1 <= len(code) <= 64 or not 1 <= len(label) <= 200:
        raise BusinessRuleError("Référence ou désignation invalide.")
    if "\x00" in code or "\x00" in label or type(asset.acquired_on) is not date:
        raise BusinessRuleError("Données d'immobilisation invalides.")
    try:
        linear_schedule(cost=asset.cost, residual=asset.residual, periods=asset.periods)
    except ValueError as exc:
        raise BusinessRuleError(str(exc)) from exc
    if asset.cost > 2**63 - 1:
        raise BusinessRuleError("Montant hors borne.")
    currency = session.scalar(select(Company.currency).where(Company.id == company_id))
    if currency is None:
        raise NotFoundError("Dossier introuvable.")
    asset_id = session.scalar(
        insert(FixedAsset)
        .values(
            tenant_id=company_id,
            code=code,
            label=label,
            acquired_on=asset.acquired_on,
            currency=currency,
            cost=asset.cost,
            residual=asset.residual,
            periods=asset.periods,
        )
        .on_conflict_do_nothing(index_elements=["tenant_id", "code"])
        .returning(FixedAsset.id)
    )
    if asset_id is None:
        raise ConflictError("Référence d'immobilisation déjà utilisée.")
    if not isinstance(asset_id, uuid.UUID):
        raise RuntimeError("Identifiant d’immobilisation invalide.")
    record_event(
        session,
        action="asset.created",
        entity_type="fixed_asset",
        entity_id=asset_id,
        actor_user_id=user.id,
        payload={"code": code, "cost": asset.cost, "currency": currency},
    )
    return asset_id
