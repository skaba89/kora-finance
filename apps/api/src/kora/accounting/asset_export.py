"""Export interne des échéanciers, sous instantané et contrôle des accès."""

import uuid

from sqlalchemy import select

from kora.accounting.asset_document import depreciation_document
from kora.core.errors import ForbiddenError, NotFoundError
from kora.db.snapshot import lecture_instantanee
from kora.exports.document import Document
from kora.models.assets import FixedAsset
from kora.models.common import utcnow
from kora.models.identity import Company, User
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


def read_depreciation_document(
    user: User, company_id: uuid.UUID, asset_id: uuid.UUID
) -> Document:
    with lecture_instantanee(company_id) as session:
        role = resolve_role(session, user, company_id)
        if role is None:
            raise NotFoundError("Dossier introuvable.")
        if not user.is_active or Permission.ENTRIES_READ not in permissions_for(role):
            raise ForbiddenError("Votre rôle ne permet pas cette action.")
        company = session.scalar(select(Company).where(Company.id == company_id))
        if company is None:
            raise NotFoundError("Dossier introuvable.")
        asset = session.scalar(
            select(FixedAsset).where(
                FixedAsset.tenant_id == company_id, FixedAsset.id == asset_id
            )
        )
        if asset is None:
            raise NotFoundError("Immobilisation introuvable.")
        identifiers = " ".join(value for value in (company.rccm or "", company.nif or "") if value)
        return depreciation_document(
            company_name=company.legal_name,
            identifiers=identifiers,
            currency=asset.currency,
            generated_at=utcnow(),
            code=asset.code,
            label=asset.label,
            cost=asset.cost,
            residual=asset.residual,
            periods=asset.periods,
        )
