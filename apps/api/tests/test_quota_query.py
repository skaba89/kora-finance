import uuid
from collections.abc import Callable
from datetime import date

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from kora.core.errors import BusinessRuleError, ForbiddenError
from kora.db.tenant import bind_tenant
from kora.models.identity import User
from kora.models.licenses import CommercialLicensePeriod
from kora.models.offers import CommercialOfferVersion
from kora.tenancy.quota_policy import QuotaPolicy
from kora.tenancy.quota_query import read_dossier_quotas
from tests.conftest import CompanyFixture, UserFixture


def test_quota_query(
    db: Session,
    owner_engine: Engine,
    make_company: Callable[..., CompanyFixture],
    make_user: Callable[..., UserFixture],
) -> None:
    company, other = make_company(), make_company()
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    code = f"test-{uuid.uuid4().hex}"
    with Session(owner_engine) as owner:
        bind_tenant(owner, company.id)
        owner.add(
            CommercialOfferVersion(
                code=code, version=1, modules=["sales"], active_dossiers=5, collaborators=0
            )
        )
        owner.flush()
        owner.add(
            CommercialLicensePeriod(
                tenant_id=company.id,
                offer_code=code,
                offer_version=1,
                kind="trial",
                starts_on=date(2027, 1, 1),
                ends_on=date(2027, 2, 1),
                suspended=True,
            )
        )
        owner.commit()
    with pytest.raises(ForbiddenError):
        read_dossier_quotas(
            db, actor_id=other.owner.id, company_id=company.id, as_of=date(2027, 1, 1)
        )
    with pytest.raises(BusinessRuleError):
        read_dossier_quotas(
            db,
            actor_id=admin.id,
            company_id=company.id,
            as_of="2027-01-01",  # type: ignore[arg-type]
        )
    assert read_dossier_quotas(
        db, actor_id=admin.id, company_id=company.id, as_of=date(2027, 1, 1)
    ) == QuotaPolicy(active_dossiers=5, collaborators=0)
    bind_tenant(db, None)
    assert (
        read_dossier_quotas(
            db, actor_id=admin.id, company_id=company.id, as_of=date(2027, 2, 1)
        )
        is None
    )
    bind_tenant(db, None)
    assert (
        read_dossier_quotas(
            db, actor_id=admin.id, company_id=other.id, as_of=date(2027, 1, 1)
        )
        is None
    )
