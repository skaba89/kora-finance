from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session

from kora.accounting.analytic_centers import create_center
from kora.accounting.analytic_preview import preview_allocation
from kora.core.errors import BusinessRuleError, NotFoundError
from kora.models.identity import User
from tests.conftest import CompanyFixture


def test_ventilation_simulee(
    db: Session, make_company: Callable[..., CompanyFixture]
) -> None:
    mine, other = make_company(), make_company()
    user = db.get_one(User, mine.owner.id)
    other_user = db.get_one(User, other.owner.id)
    first = create_center(db, user, mine.id, code="A", label="Production")
    second = create_center(db, user, mine.id, code="B", label="Commercial")
    foreign = create_center(db, other_user, other.id, code="A", label="Autre")
    db.commit()
    weights = {first: 1, second: 2}
    result = preview_allocation(db, user, mine.id, amount=101, weights=weights)
    assert result == {first: 34, second: 67}
    assert preview_allocation(db, user, mine.id, amount=-101, weights=weights) == {
        first: -34,
        second: -67,
    }
    with pytest.raises(NotFoundError):
        preview_allocation(db, user, mine.id, amount=101, weights={foreign: 1})
    with pytest.raises(BusinessRuleError):
        preview_allocation(db, user, mine.id, amount=101, weights={first: 0})
    with pytest.raises(BusinessRuleError):
        preview_allocation(db, user, mine.id, amount=101, weights={})
    with pytest.raises(NotFoundError):
        preview_allocation(db, user, other.id, amount=101, weights={foreign: 1})
    db.rollback()
