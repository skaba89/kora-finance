import uuid

import pytest

from kora.tenancy.commercial_scope import CommercialScope, ScopeKind


def test_scope_distinguishes_company_and_firm() -> None:
    subject = uuid.uuid4()
    company = CommercialScope(kind=ScopeKind.COMPANY, subject_id=subject)
    firm = CommercialScope(kind=ScopeKind.FIRM, subject_id=subject)
    assert company != firm
    assert len({company, firm}) == 2


def test_scope_rejects_nil_identity() -> None:
    with pytest.raises(ValueError, match="Identifiant"):
        CommercialScope(kind=ScopeKind.COMPANY, subject_id=uuid.UUID(int=0))


def test_scope_rejects_untyped_kind() -> None:
    with pytest.raises(ValueError, match="Type"):
        CommercialScope(kind="company", subject_id=uuid.uuid4())  # type: ignore[arg-type]
