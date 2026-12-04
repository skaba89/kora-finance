from collections.abc import Callable

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.audit.service import verify_chain
from kora.core.errors import ForbiddenError
from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.identity import User
from kora.tenancy.module_config import effective_modules
from kora.tenancy.module_profile import apply_module_profile
from kora.tenancy.modules import CATALOG, Module, ModuleStatus
from tests.conftest import CompanyFixture, UserFixture


def test_profil_isolation_et_rollback(
    db: Session,
    make_user: Callable[..., UserFixture],
    make_company: Callable[..., CompanyFixture],
) -> None:
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    mine, other = make_company(), make_company()
    bind_tenant(db, None)
    revisions = dict.fromkeys(CATALOG, 0)
    selected = frozenset({Module.ACCOUNTING})
    with pytest.raises(ForbiddenError):
        apply_module_profile(
            db, mine.id, actor_id=mine.owner.id, selected=selected, expected_revisions=revisions
        )
    db.rollback()
    bind_tenant(db, None)
    apply_module_profile(
        db, mine.id, actor_id=admin.id, selected=selected, expected_revisions=revisions
    )
    assert effective_modules(db, mine.id)[Module.SALES] == ModuleStatus.DISABLED
    query = select(AuditEvent).where(AuditEvent.action == "module.configuration_changed")
    assert db.scalars(query).all()
    assert verify_chain(db).ok
    db.rollback()
    for company in (mine, other):
        bind_tenant(db, company.id)
        assert effective_modules(db, company.id)[Module.SALES] == ModuleStatus.ENABLED
        assert db.scalars(query).all() == []
    db.rollback()
