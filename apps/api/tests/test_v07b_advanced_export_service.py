from collections.abc import Callable

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.auth.service import RequestContext
from kora.db.tenant import bind_tenant
from kora.exports.service import Format, generate_advanced
from kora.models.audit import AuditEvent
from kora.models.identity import User
from kora.models.organization import FiscalYear
from tests.conftest import CompanyFixture


@pytest.mark.parametrize(("file_format", "signature"), [("pdf", b"%PDF-"), ("xlsx", b"PK")])
def test_advanced_budget_export(
    db: Session,
    make_company: Callable[..., CompanyFixture],
    file_format: Format,
    signature: bytes,
) -> None:
    company = make_company()
    bind_tenant(db, company.id)
    year = db.scalars(select(FiscalYear.id).where(FiscalYear.tenant_id == company.id)).one()
    user = db.get_one(User, company.owner.id)
    exported = generate_advanced(
        db, user, company.id, year, kind="budget", file_format=file_format, ctx=RequestContext()
    )
    assert exported.content.startswith(signature)
    assert exported.filename.endswith(f".{file_format}")
    bind_tenant(db, company.id)
    event = db.scalars(
        select(AuditEvent).where(
            AuditEvent.tenant_id == company.id, AuditEvent.action == "export.generated"
        )
    ).one()
    assert event.payload["type"] == "budget"
    assert event.payload["format"] == file_format
