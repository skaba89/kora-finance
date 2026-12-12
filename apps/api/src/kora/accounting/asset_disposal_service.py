"""Cession d'immobilisation : preview et enregistrement de proposition (audit).

Aucune écriture comptable n'est créée. L'enregistrement durable d'un statut
« cédée » (table dédiée) est hors de cette tranche.
"""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.asset_disposal import (
    DisposalKind,
    DisposalProposal,
    propose_disposal,
)
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.assets import FixedAsset
from kora.models.identity import User
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


@dataclass(frozen=True)
class DisposalRequest:
    disposed_on: date
    proceeds: int
    completed_periods: int
    kind: DisposalKind = DisposalKind.CURRENT
    note: str | None = None


def _authorize_read(session: Session, user: User, company_id: uuid.UUID) -> None:
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_READ not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)


def _authorize_write(session: Session, user: User, company_id: uuid.UUID) -> None:
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_WRITE not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)


def _load_asset(session: Session, company_id: uuid.UUID, asset_id: uuid.UUID) -> FixedAsset:
    asset = session.scalar(
        select(FixedAsset).where(FixedAsset.tenant_id == company_id, FixedAsset.id == asset_id)
    )
    if asset is None:
        raise NotFoundError("Immobilisation introuvable.")
    return asset


def _validate_request(asset: FixedAsset, request: DisposalRequest) -> None:
    if type(request.disposed_on) is not date:
        raise BusinessRuleError("Date de cession invalide.")
    if request.disposed_on < asset.acquired_on:
        raise BusinessRuleError("La date de cession ne peut pas précéder l'acquisition.")
    if request.note is not None and (len(request.note) > 500 or "\x00" in request.note):
        raise BusinessRuleError("Commentaire de cession invalide.")
    try:
        propose_disposal(
            cost=asset.cost,
            residual=asset.residual,
            periods=asset.periods,
            completed_periods=request.completed_periods,
            proceeds=request.proceeds,
            kind=request.kind,
        )
    except ValueError as exc:
        raise BusinessRuleError(str(exc)) from exc


def _build(asset: FixedAsset, request: DisposalRequest) -> DisposalProposal:
    return propose_disposal(
        cost=asset.cost,
        residual=asset.residual,
        periods=asset.periods,
        completed_periods=request.completed_periods,
        proceeds=request.proceeds,
        kind=request.kind,
    )


def preview_disposal(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    asset_id: uuid.UUID,
    request: DisposalRequest,
) -> tuple[FixedAsset, DisposalProposal]:
    """Calcule la proposition sans aucune persistance."""
    _authorize_read(session, user, company_id)
    asset = _load_asset(session, company_id, asset_id)
    _validate_request(asset, request)
    return asset, _build(asset, request)


def record_disposal_proposal(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    asset_id: uuid.UUID,
    request: DisposalRequest,
) -> tuple[FixedAsset, DisposalProposal]:
    """Trace la proposition dans l'audit ; ne crée aucune écriture."""
    _authorize_write(session, user, company_id)
    asset = _load_asset(session, company_id, asset_id)
    _validate_request(asset, request)
    proposal = _build(asset, request)
    payload: dict[str, object] = {
        "code": asset.code,
        "disposed_on": request.disposed_on.isoformat(),
        "proceeds": request.proceeds,
        "currency": asset.currency,
        "completed_periods": request.completed_periods,
        "accumulated_depreciation": proposal.accumulated_depreciation,
        "carrying_amount": proposal.carrying_amount,
        "result_amount": proposal.result_amount,
        "kind": request.kind.value,
        "posting_disabled": True,
        "lines": [
            {
                "role": line.role.value,
                "debit": line.debit,
                "credit": line.credit,
                "suggested_accounts": list(line.suggested_accounts),
            }
            for line in proposal.lines
        ],
    }
    if request.note:
        payload["note"] = request.note.strip()
    record_event(
        session,
        action="asset.disposal_proposed",
        entity_type="fixed_asset",
        entity_id=asset.id,
        actor_user_id=user.id,
        payload=payload,
    )
    return asset, proposal
