from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.analytic_centers import create_center
from kora.accounting.analytic_record import record_allocation
from kora.core.errors import ConflictError
from kora.db.tenant import bind_tenant
from kora.models.analytics import AnalyticAllocation
from kora.models.audit import AuditEvent
from kora.models.identity import User
from kora.models.ledger import JournalLine
from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger


def test_ventilation_auditee(
    db: Session, client: TestClient, make_company: Callable[..., CompanyFixture]
) -> None:
    company = make_company()
    Ledger(client, company).posted([("571", 101, 0), ("701", 0, 101)], journal="VT")
    bind_tenant(db, company.id)
    line = db.scalars(
        select(JournalLine).where(JournalLine.tenant_id == company.id, JournalLine.debit == 101)
    ).one()
    line_id = line.id
    user = db.get_one(User, company.owner.id)
    center_id = create_center(db, user, company.id, code="A", label="Production")
    db.commit()
    assert record_allocation(db, user, company.id, line_id, weights={center_id: 1}) == {
        center_id: 101
    }
    with pytest.raises(ConflictError):
        record_allocation(db, user, company.id, line_id, weights={center_id: 1})
    query = select(AuditEvent).where(
        AuditEvent.tenant_id == company.id,
        AuditEvent.action == "analytic_allocation.created",
        AuditEvent.entity_id == str(line_id),
    )
    assert db.scalars(query).one().payload == {"amounts": {str(center_id): 101}}
    db.rollback()
    bind_tenant(db, company.id)
    assert db.get(AnalyticAllocation, (line_id, center_id)) is None
    assert db.scalars(query).first() is None
