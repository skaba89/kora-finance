"""Périmètres commerciaux (administration plateforme), consommation vue par le client et
archivage d'un dossier (P05-C)."""

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, status
from pydantic import (
    BaseModel,
    BeforeValidator,
    Field,
    StrictInt,
    StringConstraints,
    field_validator,
)

from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, Limit, Offset, Page, RequestBody
from kora.auth.deps import Ctx, CurrentUser, DbSession
from kora.core.errors import BusinessRuleError
from kora.tenancy import archive, scope_admin, scope_usage
from kora.tenancy.commercial_scope import ScopeKind
from kora.tenancy.deps import CompanyUpdate, allowed_when_archived
from kora.tenancy.license_suspension import REASON_MAX_LENGTH, REASON_MIN_LENGTH
from kora.tenancy.modules import Module
from kora.tenancy.offer_publication import publish_offer
from kora.tenancy.offers import OfferVersion
from kora.tenancy.quota_policy import QuotaPolicy
from kora.tenancy.quota_usage import Usage

router = APIRouter(tags=["périmètres commerciaux"])

_SCOPES = "/platform/commercial-scopes"
_SCOPE = _SCOPES + "/{scope_id}"

QuotaMode = Literal["off", "observe", "enforce"]
Reason = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=REASON_MIN_LENGTH, max_length=REASON_MAX_LENGTH
    ),
]
OfferCode = Annotated[str, Field(min_length=1, max_length=64)]
OfferVersionNumber = Annotated[StrictInt, Field(ge=1, le=2_147_483_647)]
Search = Annotated[str, Query(max_length=200, description="Filtre sur le nom")]


def _iso_date_only(value: object) -> object:
    """Refuse les horodatages numériques que le mode souple convertirait en date."""
    if not isinstance(value, str | date):
        raise ValueError("Date civile AAAA-MM-JJ attendue.")
    return value


CivilDate = Annotated[date, BeforeValidator(_iso_date_only)]


class UsageOut(BaseModel):
    used: int
    limit: int | None
    remaining: int | None
    exceeded: bool

    @classmethod
    def of(cls, usage: Usage) -> "UsageOut":
        return cls.model_validate(usage, from_attributes=True)


class OfferOut(BaseModel):
    code: str
    version: int
    modules: list[str]
    active_dossiers: int | None
    collaborators: int | None


QuotaLimit = Annotated[StrictInt, Field(ge=0, le=2_147_483_647)]


class OfferPublishIn(RequestBody):
    """Version immuable : une correction se publie en version suivante."""

    code: Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9-]*$")]
    version: OfferVersionNumber
    modules: Annotated[list[Module], Field(min_length=1)]
    active_dossiers: Annotated[QuotaLimit | None, Field(description="null = illimité")] = None
    collaborators: Annotated[QuotaLimit | None, Field(description="null = illimité")] = None

    @field_validator("modules")
    @classmethod
    def unique_modules(cls, value: list[Module]) -> list[Module]:
        if len(set(value)) != len(value):
            raise ValueError("Modules dupliqués.")
        return value


class NamedOut(BaseModel):
    id: uuid.UUID
    name: str


class ScopeOut(BaseModel):
    id: uuid.UUID
    kind: ScopeKind
    holder_id: uuid.UUID
    holder_name: str
    offer_code: str
    offer_version: int
    starts_on: date
    ends_on: date
    status: Literal["scheduled", "active", "expired", "closed"]
    mode: QuotaMode
    dossiers: UsageOut
    collaborators: UsageOut

    @classmethod
    def of(cls, view: scope_admin.ScopeView) -> "ScopeOut":
        return cls.model_validate(view, from_attributes=True)


class AttachedDossierOut(BaseModel):
    company_id: uuid.UUID
    legal_name: str
    attached_at: datetime
    archived_at: datetime | None


class ScopeDetailOut(BaseModel):
    scope: ScopeOut
    attached: list[AttachedDossierOut]


class ScopeEventOut(BaseModel):
    id: int
    occurred_at: datetime
    action: str
    actor_name: str
    company_name: str | None
    reason: str | None
    payload: dict[str, Any]


class ScopeCreate(RequestBody):
    kind: ScopeKind
    holder_id: uuid.UUID
    offer_code: OfferCode
    offer_version: OfferVersionNumber
    starts_on: CivilDate
    ends_on: Annotated[CivilDate, Field(description="Fin exclusive (AAAA-MM-JJ)")]
    reason: Reason


class ScopeOfferIn(RequestBody):
    offer_code: OfferCode
    offer_version: OfferVersionNumber
    expected_offer_code: OfferCode
    expected_offer_version: OfferVersionNumber
    reason: Reason


class ScopeEndDateIn(RequestBody):
    ends_on: Annotated[CivilDate, Field(description="Fin exclusive (AAAA-MM-JJ)")]
    reason: Reason


class ReasonIn(RequestBody):
    reason: Reason


class AttachIn(RequestBody):
    company_id: uuid.UUID
    reason: Reason


class ScopeConsumptionOut(BaseModel):
    kind: ScopeKind
    starts_on: date
    ends_on: date
    # null : l'utilisateur n'administre pas le titulaire de l'abonnement.
    dossiers: UsageOut | None
    collaborators: UsageOut | None


class FirmUsageOut(BaseModel):
    mode: QuotaMode
    scope: ScopeConsumptionOut | None


class CompanyUsageOut(BaseModel):
    mode: QuotaMode
    licensed: bool
    collaborators: UsageOut
    scope: ScopeConsumptionOut | None


class ArchiveStateOut(BaseModel):
    company_id: uuid.UUID
    archived_at: datetime | None
    archive_reason: str | None


# --- Administration plateforme


@router.get("/platform/commercial-offers", responses=TENANT_ERRORS)
def platform_commercial_offers(user: CurrentUser, db: DbSession) -> list[OfferOut]:
    """Versions d'offre publiées et leurs plafonds (null = illimité)."""
    return [
        OfferOut.model_validate(row, from_attributes=True)
        for row in scope_admin.list_offers(db, actor_id=user.id)
    ]


@router.post(
    "/platform/commercial-offers", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS
)
def platform_publish_offer(body: OfferPublishIn, user: CurrentUser, db: DbSession) -> OfferOut:
    """Publie une version d'offre (modules et plafonds), sans prix ni client attribué.

    409 : version déjà publiée. 422 : module non livré ou prérequis absent.
    """
    try:
        offer = OfferVersion(
            code=body.code,
            version=body.version,
            modules=frozenset(body.modules),
            quotas=QuotaPolicy(
                active_dossiers=body.active_dossiers, collaborators=body.collaborators
            ),
        )
    except ValueError as exc:
        raise BusinessRuleError(str(exc)) from exc
    publish_offer(db, actor_id=user.id, offer=offer)
    db.commit()
    return OfferOut(
        code=offer.code,
        version=offer.version,
        modules=sorted(module.value for module in offer.modules),
        active_dossiers=body.active_dossiers,
        collaborators=body.collaborators,
    )


@router.get("/platform/commercial-holders", responses=TENANT_ERRORS)
def platform_commercial_holders(
    user: CurrentUser, db: DbSession, kind: ScopeKind, q: Search = ""
) -> list[NamedOut]:
    """Cabinets ou entreprises pouvant porter un abonnement (100 au plus)."""
    rows = scope_admin.search_holders(db, actor_id=user.id, kind=kind, search=q.strip())
    return [NamedOut.model_validate(row, from_attributes=True) for row in rows]


@router.get(_SCOPES, responses=TENANT_ERRORS)
def platform_commercial_scopes(
    user: CurrentUser,
    db: DbSession,
    exceeded_only: Annotated[
        bool, Query(description="Seulement les périmètres au-dessus de leur plafond de dossiers")
    ] = False,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Page[ScopeOut]:
    rows, total = scope_admin.list_scopes(
        db, actor_id=user.id, exceeded_only=exceeded_only, limit=limit, offset=offset
    )
    return Page(items=[ScopeOut.of(row) for row in rows], total=total, limit=limit, offset=offset)


@router.post(_SCOPES, status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS)
def platform_open_scope(body: ScopeCreate, user: CurrentUser, db: DbSession, ctx: Ctx) -> ScopeOut:
    """Ouvre un abonnement de périmètre ; aucun dossier n'est rattaché d'office."""
    return ScopeOut.of(
        scope_admin.open_scope(db, actor_id=user.id, ip_address=ctx.ip_address, **body.model_dump())
    )


@router.get(_SCOPE, responses=TENANT_ERRORS)
def platform_commercial_scope(
    scope_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> ScopeDetailOut:
    view, attached = scope_admin.read_scope(db, actor_id=user.id, subscription_id=scope_id)
    return ScopeDetailOut(
        scope=ScopeOut.of(view),
        attached=[AttachedDossierOut.model_validate(row, from_attributes=True) for row in attached],
    )


@router.get(_SCOPE + "/events", responses=TENANT_ERRORS)
def platform_scope_events(
    scope_id: uuid.UUID, user: CurrentUser, db: DbSession, limit: Limit = 50, offset: Offset = 0
) -> Page[ScopeEventOut]:
    """Historique du périmètre (qui, quand, motif), du plus récent au plus ancien."""
    rows, total = scope_admin.list_scope_events(
        db, actor_id=user.id, subscription_id=scope_id, limit=limit, offset=offset
    )
    return Page(
        items=[ScopeEventOut.model_validate(row, from_attributes=True) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(_SCOPE + "/candidates", responses=TENANT_ERRORS)
def platform_scope_candidates(
    scope_id: uuid.UUID, user: CurrentUser, db: DbSession, q: Search = ""
) -> list[NamedOut]:
    """Dossiers sans périmètre pouvant être rattachés (100 au plus)."""
    rows = scope_admin.list_candidates(
        db, actor_id=user.id, subscription_id=scope_id, search=q.strip()
    )
    return [NamedOut.model_validate(row, from_attributes=True) for row in rows]


@router.put(_SCOPE + "/offer", responses=WRITE_ERRORS)
def platform_scope_offer(
    scope_id: uuid.UUID, body: ScopeOfferIn, user: CurrentUser, db: DbSession, ctx: Ctx
) -> ScopeOut:
    """Change l'offre, même si la consommation dépasse (`dossiers.exceeded` alerte)."""
    return ScopeOut.of(
        scope_admin.change_offer(
            db,
            actor_id=user.id,
            ip_address=ctx.ip_address,
            subscription_id=scope_id,
            **body.model_dump(),
        )
    )


@router.put(_SCOPE + "/end-date", responses=WRITE_ERRORS)
def platform_scope_end_date(
    scope_id: uuid.UUID, body: ScopeEndDateIn, user: CurrentUser, db: DbSession, ctx: Ctx
) -> ScopeOut:
    return ScopeOut.of(
        scope_admin.change_end_date(
            db,
            actor_id=user.id,
            ip_address=ctx.ip_address,
            subscription_id=scope_id,
            ends_on=body.ends_on,
            reason=body.reason,
        )
    )


@router.post(_SCOPE + "/closure", responses=WRITE_ERRORS)
def platform_close_scope(
    scope_id: uuid.UUID, body: ReasonIn, user: CurrentUser, db: DbSession, ctx: Ctx
) -> ScopeOut:
    """Clôt l'abonnement et détache ses dossiers, dont les données restent intactes."""
    return ScopeOut.of(
        scope_admin.close_scope(
            db,
            actor_id=user.id,
            ip_address=ctx.ip_address,
            subscription_id=scope_id,
            reason=body.reason,
        )
    )


@router.post(_SCOPE + "/dossiers", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS)
def platform_attach_dossier(
    scope_id: uuid.UUID, body: AttachIn, user: CurrentUser, db: DbSession, ctx: Ctx
) -> ScopeOut:
    return ScopeOut.of(
        scope_admin.attach_dossier(
            db,
            actor_id=user.id,
            ip_address=ctx.ip_address,
            subscription_id=scope_id,
            company_id=body.company_id,
            reason=body.reason,
        )
    )


@router.post(_SCOPE + "/dossiers/{dossier_id}/detachment", responses=WRITE_ERRORS)
def platform_detach_dossier(
    scope_id: uuid.UUID,
    dossier_id: uuid.UUID,
    body: ReasonIn,
    user: CurrentUser,
    db: DbSession,
    ctx: Ctx,
) -> ScopeOut:
    return ScopeOut.of(
        scope_admin.detach_dossier(
            db,
            actor_id=user.id,
            ip_address=ctx.ip_address,
            subscription_id=scope_id,
            company_id=dossier_id,
            reason=body.reason,
        )
    )


# --- Client : consommation (lecture seule) et archivage


@router.get("/companies/{company_id}/commercial-usage", responses=TENANT_ERRORS)
def company_commercial_usage(tenant: CompanyUpdate, db: DbSession) -> CompanyUsageOut:
    """Consommation commerciale, pour les administrateurs du dossier."""
    usage = scope_usage.company_consumption(
        db, user=tenant.user, role=tenant.role, company_id=tenant.company_id
    )
    return CompanyUsageOut.model_validate(usage, from_attributes=True)


@router.get("/firms/{firm_id}/commercial-usage", responses=TENANT_ERRORS)
def firm_commercial_usage(firm_id: uuid.UUID, user: CurrentUser, db: DbSession) -> FirmUsageOut:
    """Consommation commerciale du cabinet, pour ses administrateurs."""
    usage = scope_usage.firm_consumption(db, user=user, firm_id=firm_id)
    return FirmUsageOut.model_validate(usage, from_attributes=True)


@router.post("/companies/{company_id}/archive", responses=WRITE_ERRORS)
def archive_company(
    body: ReasonIn, tenant: CompanyUpdate, db: DbSession, ctx: Ctx
) -> ArchiveStateOut:
    """Passe le dossier en lecture seule ; aucune donnée n'est supprimée."""
    company = archive.archive_company(
        db,
        company_id=tenant.company_id,
        actor_id=tenant.user.id,
        reason=body.reason,
        ip_address=ctx.ip_address,
    )
    return ArchiveStateOut(
        company_id=company.id,
        archived_at=company.archived_at,
        archive_reason=company.archive_reason,
    )


@router.post("/companies/{company_id}/reactivation", responses=WRITE_ERRORS)
@allowed_when_archived
def reactivate_company(
    body: ReasonIn, tenant: CompanyUpdate, db: DbSession, ctx: Ctx
) -> ArchiveStateOut:
    """Rend le dossier modifiable ; 409 `quota_dossiers` si le plafond est opposable."""
    company = archive.reactivate_company(
        db,
        company_id=tenant.company_id,
        actor_id=tenant.user.id,
        reason=body.reason,
        ip_address=ctx.ip_address,
    )
    return ArchiveStateOut(
        company_id=company.id,
        archived_at=company.archived_at,
        archive_reason=company.archive_reason,
    )
