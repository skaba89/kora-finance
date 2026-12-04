from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session

from kora.core.errors import BusinessRuleError, ConflictError
from kora.db.tenant import bind_tenant
from kora.models.identity import User
from kora.tenancy.module_config import effective_modules
from kora.tenancy.module_profile import apply_module_profile
from kora.tenancy.modules import CATALOG, Module, ModuleStatus
from tests.conftest import CompanyFixture, UserFixture


def test_profil_atomique(
    db: Session,
    make_user: Callable[..., UserFixture],
    make_company: Callable[..., CompanyFixture],
) -> None:
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    company = make_company()
    revisions = dict.fromkeys(CATALOG, 0)
    with pytest.raises(BusinessRuleError):
        apply_module_profile(
            db,
            company.id,
            actor_id=admin.id,
            selected=frozenset({Module.FORECAST}),
            expected_revisions=revisions,
        )
    db.rollback()
    bind_tenant(db, None)
    selected = frozenset({Module.ACCOUNTING, Module.SALES})
    updated = apply_module_profile(
        db, company.id, actor_id=admin.id, selected=selected, expected_revisions=revisions
    )
    assert updated[Module.TREASURY] == 1
    assert effective_modules(db, company.id)[Module.TREASURY] == ModuleStatus.DISABLED
    db.commit()
    bind_tenant(db, None)
    with pytest.raises(ConflictError):
        apply_module_profile(
            db, company.id, actor_id=admin.id, selected=selected, expected_revisions=revisions
        )
    db.rollback()
    bind_tenant(db, None)
    assert (
        apply_module_profile(
            db, company.id, actor_id=admin.id, selected=selected, expected_revisions=updated
        )
        == updated
    )
    db.rollback()
