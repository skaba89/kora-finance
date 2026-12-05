from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session

from kora.core.errors import BusinessRuleError
from kora.db.tenant import bind_tenant
from kora.models.identity import User
from kora.tenancy.module_config import module_configuration
from kora.tenancy.module_profile import apply_module_profile
from kora.tenancy.modules import CATALOG, Module
from tests.conftest import CompanyFixture, UserFixture


def test_revisions_et_modules_invalides(
    db: Session,
    make_user: Callable[..., UserFixture],
    make_company: Callable[..., CompanyFixture],
) -> None:
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    company = make_company()
    revisions = dict.fromkeys(CATALOG, 0)
    cases: tuple[tuple[frozenset[Module], dict[Module, int]], ...] = (
        (frozenset({Module.OCR}), revisions),
        (frozenset({Module.OFFLINE}), revisions),
        (frozenset({Module.SALES}), {}),
        (frozenset({Module.SALES}), {**revisions, Module.SALES: -1}),
        (frozenset({Module.SALES}), {**revisions, Module.SALES: 2147483647}),
    )
    for selected, expected in cases:
        bind_tenant(db, None)
        with pytest.raises(BusinessRuleError):
            apply_module_profile(
                db,
                company.id,
                actor_id=admin.id,
                selected=selected,
                expected_revisions=expected,
            )
        db.rollback()
        bind_tenant(db, company.id)
        assert all(row.revision == 0 for row in module_configuration(db, company.id))
        db.rollback()
