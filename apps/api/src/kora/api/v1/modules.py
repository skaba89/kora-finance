"""Configuration plateforme et lecture des capacités d'un dossier."""

import uuid
from dataclasses import asdict
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status
from pydantic import (
    BaseModel,
    BeforeValidator,
    Field,
    StrictBool,
    StrictInt,
    StringConstraints,
    field_validator,
)

from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, Limit, Offset, RequestBody
from kora.auth.deps import CurrentUser, DbSession
from kora.models.common import utcnow
from kora.models.licenses import CommercialLicensePeriod
from kora.tenancy.collaborator_quota import read_collaborator_usage
from kora.tenancy.deps import CompanyRead
from kora.tenancy.dossier_quota import read_commercial_quota_usage
from kora.tenancy.license_activation import activate_license
from kora.tenancy.license_creation import create_license
from kora.tenancy.license_expiry import standing
from kora.tenancy.license_overview import LicenseOverviewPage, license_overview
from kora.tenancy.license_query import list_license_periods
from kora.tenancy.license_renewal_assignment import renew_license
from kora.tenancy.license_suspension import (
    REASON_MAX_LENGTH,
    REASON_MIN_LENGTH,
    change_license_suspension,
)
from kora.tenancy.licenses import LicenseKind, LicensePeriod
from kora.tenancy.module_admin import ModuleClientPage, bind_module_client, list_module_clients
from kora.tenancy.module_config import (
    ModuleConfiguration,
    module_configuration,
    set_module_override,
)
from kora.tenancy.module_profile import apply_module_profile
from kora.tenancy.modules import Module, ModuleStatus

router = APIRouter(tags=["modules"])


class ModuleOverrideIn(RequestBody):
    enabled: StrictBool
    expected_revision: Annotated[StrictInt, Field(ge=0, le=2147483646)]


class ModuleProfileIn(RequestBody):
    selected: list[Module]
    expected_revisions: dict[Module, Annotated[StrictInt, Field(ge=0, le=2147483646)]]

    @field_validator("selected")
    @classmethod
    def unique_modules(cls, value: list[Module]) -> list[Module]:
        if len(set(value)) != len(value):
            raise ValueError("Modules dupliqués.")
        return value


# Motif d'intervention commerciale : mêmes bornes que le service.
Reason = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=REASON_MIN_LENGTH, max_length=REASON_MAX_LENGTH
    ),
]


class LicenseSuspensionIn(RequestBody):
    suspended: StrictBool
    expected_suspended: StrictBool
    reason: Reason


def _iso_date_only(value: object) -> object:
    """Refuse les horodatages numériques que le mode souple convertirait en date."""
    if not isinstance(value, str | date):
        raise ValueError("Date civile AAAA-MM-JJ attendue.")
    return value


class LicenseRenewalIn(RequestBody):
    ends_on: Annotated[
        date,
        BeforeValidator(_iso_date_only),
        Field(description="Fin exclusive (AAAA-MM-JJ)"),
    ]
    kind: LicenseKind
    reason: Reason


class LicenseRenewalOut(BaseModel):
    id: uuid.UUID
    starts_on: date
    ends_on: date
    kind: LicenseKind


class LicenseSuspensionOut(BaseModel):
    id: uuid.UUID
    suspended: bool
    changed: bool


class LicenseActivationIn(RequestBody):
    reason: Reason


class LicenseActivationOut(BaseModel):
    id: uuid.UUID
    kind: LicenseKind
    changed: bool


class ModuleCapability(BaseModel):
    module: Module
    configured_status: ModuleStatus


class LicensePeriodOut(BaseModel):
    id: uuid.UUID
    offer_code: str
    offer_version: int
    kind: str
    starts_on: date
    ends_on: date
    suspended: bool
    status: str


@router.get("/platform/module-clients/{client_id}/licenses", responses=TENANT_ERRORS)
def platform_client_licenses(
    client_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    as_of: Annotated[date, Query(description="Date civile de consultation")],
) -> list[LicensePeriodOut]:
    return [
        LicensePeriodOut.model_validate(row, from_attributes=True)
        for row in list_license_periods(db, actor_id=user.id, company_id=client_id, as_of=as_of)
    ]


class CollaboratorUsageOut(BaseModel):
    used: int
    limit: int | None
    licensed: bool
    mode: Literal["off", "observe", "enforce"]


class QuotaDimensionOut(BaseModel):
    used: int
    limit: int | None
    remaining: int | None
    exceeded: bool
    permits_next: bool


class CommercialQuotaUsageOut(BaseModel):
    scope_kind: Literal["company", "firm"]
    licensed: bool
    mode: Literal["off", "observe", "enforce"]
    dossiers: QuotaDimensionOut
    collaborators: QuotaDimensionOut


@router.get("/platform/module-clients/{client_id}/collaborator-usage", responses=TENANT_ERRORS)
def platform_client_collaborator_usage(
    client_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> CollaboratorUsageOut:
    """C01-B : consommation du quota de collaborateurs (administration plateforme)."""
    usage = read_collaborator_usage(db, actor_id=user.id, company_id=client_id)
    return CollaboratorUsageOut(
        used=usage.used,
        limit=usage.limit,
        licensed=usage.licensed,
        mode=usage.mode,
    )


@router.get("/platform/module-clients/{client_id}/quota-usage", responses=TENANT_ERRORS)
def platform_client_quota_usage(
    client_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> CommercialQuotaUsageOut:
    """P05-C : consommation dossiers actifs et collaborateurs (lecture seule)."""
    snapshot = read_commercial_quota_usage(db, actor_id=user.id, company_id=client_id)
    usage = snapshot.usage
    return CommercialQuotaUsageOut(
        scope_kind=usage.scope.kind.value,
        licensed=snapshot.licensed,
        mode=snapshot.mode,
        dossiers=QuotaDimensionOut(
            used=usage.dossiers.used,
            limit=usage.dossiers.limit,
            remaining=usage.dossiers.remaining,
            exceeded=usage.dossiers.exceeded,
            permits_next=usage.dossiers.permits_next,
        ),
        collaborators=QuotaDimensionOut(
            used=usage.collaborators.used,
            limit=usage.collaborators.limit,
            remaining=usage.collaborators.remaining,
            exceeded=usage.collaborators.exceeded,
            permits_next=usage.collaborators.permits_next,
        ),
    )


class LicenseCreateIn(RequestBody):
    offer_code: Annotated[str, Field(min_length=1, max_length=64)]
    offer_version: Annotated[StrictInt, Field(ge=1, le=2_147_483_647)]
    kind: LicenseKind
    starts_on: Annotated[date, BeforeValidator(_iso_date_only), Field(description="AAAA-MM-JJ")]
    ends_on: Annotated[
        date,
        BeforeValidator(_iso_date_only),
        Field(description="Fin exclusive (AAAA-MM-JJ)"),
    ]
    reason: Reason


@router.post(
    "/platform/module-clients/{client_id}/licenses",
    responses=WRITE_ERRORS,
    status_code=status.HTTP_201_CREATED,
)
def platform_license_creation(
    client_id: uuid.UUID, body: LicenseCreateIn, user: CurrentUser, db: DbSession
) -> LicensePeriodOut:
    """Ouvre une période d'essai ou payée sur une version d'offre publiée.

    404 : dossier ou version d'offre inconnus. 409 : chevauchement (dont double
    envoi). 422 : dates invalides ou début dans le passé. Aucun paiement constaté,
    aucun module activé : les droits métier restent ceux du dossier.
    """
    new_id = create_license(
        db,
        actor_id=user.id,
        company_id=client_id,
        offer_code=body.offer_code,
        offer_version=body.offer_version,
        kind=body.kind,
        starts_on=body.starts_on,
        ends_on=body.ends_on,
        reason=body.reason,
    )
    period = db.get_one(CommercialLicensePeriod, new_id)
    result = LicensePeriodOut(
        id=new_id,
        offer_code=period.offer_code,
        offer_version=period.offer_version,
        kind=period.kind,
        starts_on=period.starts_on,
        ends_on=period.ends_on,
        suspended=period.suspended,
        status=LicensePeriod(
            tenant_id=period.tenant_id,
            offer_code=period.offer_code,
            offer_version=period.offer_version,
            kind=LicenseKind(period.kind),
            starts_on=period.starts_on,
            ends_on=period.ends_on,
            suspended=period.suspended,
        )
        .status_on(utcnow().date())
        .value,
    )
    db.commit()
    return result


@router.put(
    "/platform/module-clients/{client_id}/licenses/{license_id}/suspension",
    responses=WRITE_ERRORS,
)
def platform_license_suspension(
    client_id: uuid.UUID,
    license_id: uuid.UUID,
    body: LicenseSuspensionIn,
    user: CurrentUser,
    db: DbSession,
) -> LicenseSuspensionOut:
    """Suspend ou réactive une période commerciale, sans effet sur paiements ou droits comptables.

    `expected_suspended` rejette (409) une demande fondée sur un état obsolète.
    Le changement et son audit (avec motif) sont validés dans une seule transaction.
    """
    changed = change_license_suspension(
        db,
        actor_id=user.id,
        company_id=client_id,
        license_id=license_id,
        suspended=body.suspended,
        expected_suspended=body.expected_suspended,
        reason=body.reason,
    )
    db.commit()
    return LicenseSuspensionOut(id=license_id, suspended=body.suspended, changed=changed)


@router.put(
    "/platform/module-clients/{client_id}/licenses/{license_id}/activation",
    responses=WRITE_ERRORS,
)
def platform_license_activation(
    client_id: uuid.UUID,
    license_id: uuid.UUID,
    body: LicenseActivationIn,
    user: CurrentUser,
    db: DbSession,
) -> LicenseActivationOut:
    """Convertit une période d'essai en période payée, sans paiement ni dates modifiées.

    Une licence déjà payée répond 200 avec `changed: false` (demande déjà
    satisfaite) ; une licence suspendue exige une réactivation d'abord (422).
    Aucun paiement n'est constaté et aucune donnée comptable n'est touchée.
    """
    changed = activate_license(
        db,
        actor_id=user.id,
        company_id=client_id,
        license_id=license_id,
        reason=body.reason,
    )
    kind = LicenseKind(db.get_one(CommercialLicensePeriod, license_id).kind)
    result = LicenseActivationOut(id=license_id, kind=kind, changed=changed)
    db.commit()
    return result


@router.post(
    "/platform/module-clients/{client_id}/licenses/{license_id}/renewals",
    responses=WRITE_ERRORS,
    status_code=status.HTTP_201_CREATED,
)
def platform_license_renewal(
    client_id: uuid.UUID,
    license_id: uuid.UUID,
    body: LicenseRenewalIn,
    user: CurrentUser,
    db: DbSession,
) -> LicenseRenewalOut:
    """Ajoute une période adjacente ; l'ancienne reste inchangée.

    422 : période suspendue, fin non postérieure ou début dans le passé.
    409 : chevauchement (dont double envoi). Aucun paiement ni droit comptable.
    """
    new_id = renew_license(
        db,
        actor_id=user.id,
        company_id=client_id,
        previous_id=license_id,
        ends_on=body.ends_on,
        kind=body.kind,
        reason=body.reason,
    )
    period = db.get_one(CommercialLicensePeriod, new_id)
    result = LicenseRenewalOut(
        id=new_id, starts_on=period.starts_on, ends_on=period.ends_on, kind=LicenseKind(period.kind)
    )
    db.commit()
    return result


@router.get("/platform/module-clients", responses=TENANT_ERRORS)
def platform_module_clients(
    user: CurrentUser, db: DbSession, limit: Limit = 50, offset: Offset = 0
) -> ModuleClientPage:
    return list_module_clients(db, user.id, limit=limit, offset=offset)


@router.get("/platform/license-overview", responses=TENANT_ERRORS)
def platform_license_overview(
    user: CurrentUser,
    db: DbSession,
    limit: Limit = 50,
    offset: Offset = 0,
    expiring: Annotated[
        bool, Query(description="Seulement les licences qui expirent bientôt.")
    ] = False,
) -> LicenseOverviewPage:
    """D2-c : fin de licence de chaque dossier (console DSIG), sans prix."""
    return license_overview(
        db, user.id, today=utcnow().date(), expiring_only=expiring, limit=limit, offset=offset
    )


@router.get("/platform/module-clients/{client_id}/modules", responses=TENANT_ERRORS)
def platform_module_configuration(
    client_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> list[ModuleConfiguration]:
    bind_module_client(db, user.id, client_id)
    return module_configuration(db, client_id)


@router.put("/platform/module-clients/{client_id}/modules", responses=WRITE_ERRORS)
def platform_module_profile(
    client_id: uuid.UUID, body: ModuleProfileIn, user: CurrentUser, db: DbSession
) -> list[ModuleConfiguration]:
    """Applique atomiquement un profil explicite avec contrôle de toutes les révisions."""
    apply_module_profile(
        db,
        client_id,
        actor_id=user.id,
        selected=frozenset(body.selected),
        expected_revisions=body.expected_revisions,
    )
    configuration = module_configuration(db, client_id)
    db.commit()
    return configuration


@router.put("/platform/module-clients/{client_id}/modules/{module}", responses=WRITE_ERRORS)
def platform_module_update(
    client_id: uuid.UUID, module: Module, body: ModuleOverrideIn, user: CurrentUser, db: DbSession
) -> list[ModuleConfiguration]:
    bind_module_client(db, user.id, client_id)
    set_module_override(
        db,
        client_id,
        actor_id=user.id,
        module=module,
        enabled=body.enabled,
        expected_revision=body.expected_revision,
    )
    configuration = module_configuration(db, client_id)
    db.commit()
    return configuration


@router.get("/companies/{company_id}/module-capabilities", responses=TENANT_ERRORS)
def company_module_capabilities(tenant: CompanyRead, db: DbSession) -> list[ModuleCapability]:
    return [
        ModuleCapability(module=row.module, configured_status=row.configured_status)
        for row in module_configuration(db, tenant.company_id)
    ]


class LicenseStandingOut(BaseModel):
    """D2-b : situation de licence du dossier pour le bandeau de l'application. Aucun prix ;
    aucune incidence sur les droits (une licence expirée ne coupe rien)."""

    status: Literal["none", "scheduled", "trial", "active", "suspended", "expired"]
    kind: Literal["trial", "paid"] | None
    last_day: date | None = Field(description="Dernier jour couvert (inclus).")
    days_left: int | None = Field(description="Jours avant la fin ; 0 ou moins si expirée.")
    banner: bool = Field(description="Le bandeau doit être affiché.")


@router.get("/companies/{company_id}/license-standing", responses=TENANT_ERRORS)
def company_license_standing(tenant: CompanyRead, db: DbSession) -> LicenseStandingOut:
    value = standing(db, company_id=tenant.company_id, today=utcnow().date())
    return LicenseStandingOut.model_validate(asdict(value))
