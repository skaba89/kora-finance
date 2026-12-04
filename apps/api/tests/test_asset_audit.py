from collections.abc import Callable
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.asset_creation import AssetInput, create_asset
from kora.audit.service import verify_chain
from kora.db.tenant import bind_tenant
from kora.models.assets import FixedAsset
from kora.models.audit import AuditEvent
from kora.models.identity import User
from tests.conftest import CompanyFixture


def test_audit_creation_et_rollback(
    db: Session, make_company: Callable[..., CompanyFixture]
) -> None:
    company = make_company()
    user = db.get_one(User, company.owner.id)
    data = AssetInput("MAT-AUDIT", "Matériel", date(2026, 12, 4), 100, 10, 3)
    asset_id = create_asset(db, user, company.id, data)
    query = select(AuditEvent).where(
        AuditEvent.tenant_id == company.id,
        AuditEvent.action == "asset.created",
        AuditEvent.entity_id == str(asset_id),
    )
    event = db.scalars(query).one()
    assert event.actor_user_id == user.id
    assert event.payload == {"code": "MAT-AUDIT", "cost": 100, "currency": "GNF"}
    assert verify_chain(db).ok
    db.rollback()
    bind_tenant(db, company.id)
    assert db.get(FixedAsset, asset_id) is None
    assert db.scalars(query).first() is None
