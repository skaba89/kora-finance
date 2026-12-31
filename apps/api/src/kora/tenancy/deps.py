"""Dépendances FastAPI de contexte tenant et de permissions.

Toute route sous `/companies/{company_id}/…` doit passer par `require(permission)`.
Le test `test_isolation_tenants.py` vérifie automatiquement qu'aucune route de ce type
ne répond autre chose que 404 à un utilisateur sans accès au dossier.

Lecture seule d'un dossier archivé (P05-C) : `get_tenant` refuse (409) toute méthode
d'écriture. La garde est donc acquise à toute nouvelle route ; une exception se déclare
explicitement avec `allowed_when_archived` (liste figée dans les tests).
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Path, Request

from kora.auth.deps import CurrentUser, DbSession
from kora.core.errors import ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.identity import User
from kora.tenancy.access import resolve_role
from kora.tenancy.archive import ensure_not_archived
from kora.tenancy.permissions import Permission, permissions_for
from kora.tenancy.roles import Role

_READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_ARCHIVED_FLAG = "kora_allowed_when_archived"


def allowed_when_archived[F: Callable[..., object]](endpoint: F) -> F:
    """Autorise une route d'écriture sur un dossier archivé (réactivation, retrait
    d'accès). À placer sous le décorateur de route."""
    setattr(endpoint, _ARCHIVED_FLAG, True)
    return endpoint


def is_allowed_when_archived(endpoint: object) -> bool:
    return getattr(endpoint, _ARCHIVED_FLAG, False) is True


@dataclass(frozen=True)
class TenantContext:
    company_id: uuid.UUID
    user: User
    role: Role
    permissions: frozenset[Permission]


def get_tenant(
    company_id: Annotated[uuid.UUID, Path(description="Identifiant du dossier d'entreprise")],
    request: Request,
    user: CurrentUser,
    db: DbSession,
) -> TenantContext:
    role = resolve_role(db, user, company_id)
    if role is None:
        # 404 et non 403 : on ne révèle pas l'existence d'un dossier inaccessible.
        raise NotFoundError("Dossier introuvable.")
    if request.method not in _READ_METHODS and not is_allowed_when_archived(
        request.scope.get("endpoint")
    ):
        ensure_not_archived(db, company_id)
    bind_tenant(db, company_id)
    return TenantContext(company_id, user, role, permissions_for(role))


def require(permission: Permission) -> Callable[..., TenantContext]:
    def dependency(tenant: Annotated[TenantContext, Depends(get_tenant)]) -> TenantContext:
        if permission not in tenant.permissions:
            raise ForbiddenError("Votre rôle ne permet pas cette action.")
        return tenant

    dependency.__name__ = f"require_{permission.value.replace(':', '_')}"
    return dependency


# Contexte tenant exigeant une permission donnée, à utiliser comme type de paramètre.
CompanyRead = Annotated[TenantContext, Depends(require(Permission.COMPANY_READ))]
CompanyUpdate = Annotated[TenantContext, Depends(require(Permission.COMPANY_UPDATE))]
MembersRead = Annotated[TenantContext, Depends(require(Permission.MEMBERS_READ))]
MembersManage = Annotated[TenantContext, Depends(require(Permission.MEMBERS_MANAGE))]
FiscalYearsRead = Annotated[TenantContext, Depends(require(Permission.FISCAL_YEARS_READ))]
FiscalYearsManage = Annotated[TenantContext, Depends(require(Permission.FISCAL_YEARS_MANAGE))]
FiscalYearsClose = Annotated[TenantContext, Depends(require(Permission.FISCAL_YEARS_CLOSE))]
AccountsRead = Annotated[TenantContext, Depends(require(Permission.ACCOUNTS_READ))]
AccountsManage = Annotated[TenantContext, Depends(require(Permission.ACCOUNTS_MANAGE))]
TaxesRead = Annotated[TenantContext, Depends(require(Permission.TAXES_READ))]
TaxesManage = Annotated[TenantContext, Depends(require(Permission.TAXES_MANAGE))]
AuditRead = Annotated[TenantContext, Depends(require(Permission.AUDIT_READ))]
JournalsManage = Annotated[TenantContext, Depends(require(Permission.JOURNALS_MANAGE))]
EntriesRead = Annotated[TenantContext, Depends(require(Permission.ENTRIES_READ))]
EntriesWrite = Annotated[TenantContext, Depends(require(Permission.ENTRIES_WRITE))]
EntriesPost = Annotated[TenantContext, Depends(require(Permission.ENTRIES_POST))]
LetteringManage = Annotated[TenantContext, Depends(require(Permission.LETTERING_MANAGE))]
TreasuryRead = Annotated[TenantContext, Depends(require(Permission.TREASURY_READ))]
TreasuryManage = Annotated[TenantContext, Depends(require(Permission.TREASURY_MANAGE))]
PartnersRead = Annotated[TenantContext, Depends(require(Permission.PARTNERS_READ))]
PartnersManage = Annotated[TenantContext, Depends(require(Permission.PARTNERS_MANAGE))]
SalesRead = Annotated[TenantContext, Depends(require(Permission.SALES_READ))]
SalesManage = Annotated[TenantContext, Depends(require(Permission.SALES_MANAGE))]
SalesCollect = Annotated[TenantContext, Depends(require(Permission.SALES_COLLECT))]
PurchasesRead = Annotated[TenantContext, Depends(require(Permission.PURCHASES_READ))]
PurchasesManage = Annotated[TenantContext, Depends(require(Permission.PURCHASES_MANAGE))]
PurchasesApprove = Annotated[TenantContext, Depends(require(Permission.PURCHASES_APPROVE))]
PayrollRead = Annotated[TenantContext, Depends(require(Permission.PAYROLL_READ))]
PayrollManage = Annotated[TenantContext, Depends(require(Permission.PAYROLL_MANAGE))]
FundingShare = Annotated[TenantContext, Depends(require(Permission.FUNDING_SHARE))]
