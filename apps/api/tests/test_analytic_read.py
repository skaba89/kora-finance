from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.analytic_read import read_allocation
from kora.core.errors import NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.identity import User
from kora.models.ledger import JournalLine
from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger


def test_consultation_ventilation(
    db: Session, client: TestClient, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    Ledger(client, mine).posted([("571", 101, 0), ("701", 0, 101)], journal="VT")
    bind_tenant(db, mine.id)
    line_id = db.scalars(
        select(JournalLine.id).where(JournalLine.tenant_id == mine.id, JournalLine.debit == 101)
    ).one()
    user = db.get_one(User, mine.owner.id)
    assert read_allocation(db, user, mine.id, line_id) == {}
    with pytest.raises(NotFoundError):
        read_allocation(db, db.get_one(User, other.owner.id), other.id, line_id)
    with pytest.raises(NotFoundError):
        read_allocation(db, user, other.id, line_id)
    db.rollback()
