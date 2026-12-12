"""Projection de consommation commerciale, sans décision RBAC ni activation."""

from dataclasses import dataclass

from kora.tenancy.commercial_scope import CommercialScope
from kora.tenancy.quota_policy import QuotaPolicy, permits_creation
from kora.tenancy.scope_guard import remaining_capacity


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


def usage_of(used: int, limit: int | None) -> Usage:
    """Agrège plafond, capacité restante et autorisation de création pure."""
    return Usage(
        used=used,
        limit=limit,
        remaining=remaining_capacity(used, limit),
        exceeded=limit is not None and used > limit,
        permits_next=permits_creation(used=used, limit=limit),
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
        dossiers=usage_of(active_dossiers, policy.active_dossiers),
        collaborators=usage_of(collaborators, policy.collaborators),
    )
