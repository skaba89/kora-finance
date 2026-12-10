"""Projection de consommation commerciale, sans décision RBAC ni activation."""

from dataclasses import dataclass

from kora.tenancy.commercial_scope import CommercialScope
from kora.tenancy.quota_policy import QuotaPolicy, permits_creation


@dataclass(frozen=True, slots=True)
class Usage:
    used: int
    limit: int | None
    remaining: int | None
    exceeded: bool
    permits_next: bool


@dataclass(frozen=True, slots=True)
class ScopeUsage:
    scope: CommercialScope
    dossiers: Usage
    collaborators: Usage


def _usage(used: int, limit: int | None) -> Usage:
    permits_next = permits_creation(used=used, limit=limit)
    return Usage(
        used=used,
        limit=limit,
        remaining=None if limit is None else max(limit - used, 0),
        exceeded=limit is not None and used > limit,
        permits_next=permits_next,
    )


def summarize_scope_usage(
    scope: CommercialScope,
    policy: QuotaPolicy,
    *,
    active_dossiers: int,
    collaborators: int,
) -> ScopeUsage:
    """Consommations fournies par un appelant autorisé, sans accès aux dossiers."""
    return ScopeUsage(
        scope=scope,
        dossiers=_usage(active_dossiers, policy.active_dossiers),
        collaborators=_usage(collaborators, policy.collaborators),
    )
