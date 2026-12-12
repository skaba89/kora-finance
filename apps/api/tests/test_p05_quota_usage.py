import uuid

import pytest

from kora.tenancy.commercial_scope import CommercialScope, ScopeKind
from kora.tenancy.quota_policy import QuotaPolicy
from kora.tenancy.quota_usage import summarize_scope_usage


def test_scope_usage() -> None:
    scope = CommercialScope(kind=ScopeKind.FIRM, subject_id=uuid.uuid4())
    result = summarize_scope_usage(
        scope, QuotaPolicy(active_dossiers=3), active_dossiers=3, collaborators=20
    )
    assert result.scope == scope
    assert result.dossiers.remaining == 0
    assert not result.dossiers.exceeded
    assert not result.dossiers.permits_next
    assert result.collaborators.remaining is None
    assert result.collaborators.permits_next


def test_existing_excess() -> None:
    scope = CommercialScope(kind=ScopeKind.COMPANY, subject_id=uuid.uuid4())
    result = summarize_scope_usage(
        scope, QuotaPolicy(active_dossiers=0), active_dossiers=1, collaborators=0
    )
    assert result.dossiers.exceeded
    assert result.dossiers.remaining == 0
    assert not result.dossiers.permits_next


def test_invalid_usage() -> None:
    scope = CommercialScope(kind=ScopeKind.FIRM, subject_id=uuid.uuid4())
    # Passe par remaining_capacity (scope_guard), pas permits_creation.
    with pytest.raises(ValueError, match="Consommation invalide"):
        summarize_scope_usage(scope, QuotaPolicy(), active_dossiers=-1, collaborators=0)
