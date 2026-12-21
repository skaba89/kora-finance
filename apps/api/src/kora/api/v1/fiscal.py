"""Fiscalité guinéenne en lecture seule (P09-C simulation + P09-D préparation).

Expose le registre versionné, des calculateurs purs, le calendrier préparatoire
et le statut de revue humaine. Aucune écriture en base, aucune pièce comptable,
aucune certification, aucun taux inventé.
"""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.api.v1.common import TENANT_ERRORS, Money
from kora.auth.deps import DbSession
from kora.core.errors import BusinessRuleError
from kora.fiscal import payroll, taxes
from kora.fiscal.calendar import calendar_for_month
from kora.fiscal.preparation import preparation_packs
from kora.fiscal.review import review_statuses
from kora.fiscal.rules import (
    RULES,
    FiscalRule,
    NoRuleError,
    RuleNotUsableError,
    RuleStatus,
    rule_at,
)
from kora.models.identity import Company
from kora.tenancy.deps import TaxesRead, TenantContext

# Montants en entrée GET : entiers GNF (unités mineures). La réponse reste en Money (chaîne).
GrossAmount = Annotated[int, Query(ge=0, le=10**17, description="Montant entier en GNF")]
OnDate = Annotated[date, Query(description="Date d'effet")]
YearParam = Annotated[int, Query(ge=2026, le=2100, description="Année civile")]
MonthParam = Annotated[int, Query(ge=1, le=12, description="Mois civil (1–12)")]

router = APIRouter(prefix="/companies/{company_id}/fiscal", tags=["fiscalité"])

DISCLAIMER = (
    "Simulation indicative uniquement. Les montants ne sont pas certifiés et ne "
    "remplacent pas une déclaration validée par un expert-comptable inscrit ou "
    "l'administration fiscale guinéenne."
)
PREP_DISCLAIMER = (
    "Préparation indicative uniquement. Les échéances et dossiers ne sont pas "
    "certifiés, ne constituent pas une déclaration déposée et ne génèrent aucune "
    "écriture comptable. Aucun taux n'est inventé ; une source documentaire "
    "n'équivaut pas à une validation d'expert-comptable."
)

Mode = Literal["simulation"]
PrepMode = Literal["preparation"]
RuleStatusOut = Literal["sourced_official", "sourced_secondary", "unverified"]
PeriodKindOut = Literal["month", "year", "on_demand"]
IsCategoryOut = Literal[
    "IS_TAUX_TELECOM_BANQUE_ASSURANCE_PETROLE",
    "IS_TAUX_MINIER",
    "IS_TAUX_AUTRES",
]
CompanySizeOut = Literal["moyenne", "grande"]


class SourceOut(BaseModel):
    title: str
    url: str
    article: str
    page: str


class BracketOut(BaseModel):
    upper: int | None
    rate_bp: int


class AmountOut(BaseModel):
    key: str
    value: int


class FiscalRuleOut(BaseModel):
    code: str
    label: str
    status: RuleStatusOut
    effective_from: date
    effective_to: date | None
    validated_by: str | None
    notes: str
    sources: list[SourceOut]
    rate_bp: int | None
    brackets: list[BracketOut]
    amounts: list[AmountOut]
    usable_in_simulation: bool
    reviewed_for_emission: bool


class FiscalRulesOut(BaseModel):
    mode: Mode = "simulation"
    disclaimer: str
    on: date
    rules: list[FiscalRuleOut]


class RuleRefOut(BaseModel):
    code: str
    status: RuleStatusOut
    url: str
    article: str


class PayslipSimulationOut(BaseModel):
    mode: Mode = "simulation"
    disclaimer: str
    period: date
    gross: Money
    cnss_base: Money
    cnss_employee: Money
    cnss_employer: Money
    rts_base: Money
    rts: Money
    vf: Money
    net: Money
    employer_cost: Money
    simulation: bool
    rules_used: list[RuleRefOut]


class AmountSimulationOut(BaseModel):
    mode: Mode = "simulation"
    disclaimer: str
    on: date
    input_amount: Money
    result: Money
    rule_code: str
    rule_status: RuleStatusOut
    sources: list[SourceOut]
    simulation: bool


class CalendarObligationOut(BaseModel):
    code: str
    label: str
    period_start: date
    period_end: date
    due_date: date | None
    deadline_sourced: bool
    rule_codes: list[str]
    legal_basis: str
    source_url: str
    source_article: str
    notes: str
    preparation_only: bool = True


class FiscalCalendarOut(BaseModel):
    mode: PrepMode = "preparation"
    disclaimer: str
    year: int
    month: int
    obligations: list[CalendarObligationOut]


class PreparationPackOut(BaseModel):
    code: str
    label: str
    period_kind: PeriodKindOut
    rule_codes: list[str]
    emission_blocked: bool
    blockers: list[str]
    notes: str
    preparation_only: bool = True


class FiscalPreparationsOut(BaseModel):
    mode: PrepMode = "preparation"
    disclaimer: str
    on: date
    packs: list[PreparationPackOut]


class RuleReviewOut(BaseModel):
    code: str
    label: str
    status: RuleStatusOut
    validated_by: str | None
    reviewed_for_emission: bool
    documentary_source_is_not_approval: bool = True
    blocker_reason: str | None


class FiscalRuleReviewsOut(BaseModel):
    mode: PrepMode = "preparation"
    disclaimer: str
    on: date
    reviews: list[RuleReviewOut]
    persistence_note: str = Field(
        default=(
            "Aucune validation humaine n'est persistée dans ce lot : "
            "validated_by reste lu depuis le registre versionné (non pré-rempli)."
        )
    )


def _source(rule: FiscalRule) -> list[SourceOut]:
    return [
        SourceOut(title=s.title, url=s.url, article=s.article, page=s.page) for s in rule.sources
    ]


def _status(value: str) -> RuleStatusOut:
    mapping: dict[str, RuleStatusOut] = {
        "sourced_official": "sourced_official",
        "sourced_secondary": "sourced_secondary",
        "unverified": "unverified",
    }
    try:
        return mapping[value]
    except KeyError as exc:
        raise ValueError(f"Statut documentaire inconnu : {value}") from exc


def _rule_out(rule: FiscalRule) -> FiscalRuleOut:
    return FiscalRuleOut(
        code=rule.code,
        label=rule.label,
        status=_status(rule.status.value),
        effective_from=rule.effective_from,
        effective_to=rule.effective_to,
        validated_by=rule.validated_by,
        notes=rule.notes,
        sources=_source(rule),
        rate_bp=rule.rate_bp,
        brackets=[BracketOut(upper=b.upper, rate_bp=b.rate_bp) for b in rule.brackets],
        amounts=[AmountOut(key=k, value=v) for k, v in rule.amounts],
        usable_in_simulation=rule.status is not RuleStatus.UNVERIFIED,
        reviewed_for_emission=bool(rule.validated_by and rule.validated_by.strip()),
    )


# Les règles du registre sont exprimées en GNF (seuils, plafonds, montants fixes).
SIMULATION_CURRENCY = "GNF"


def _require_gnf_company(tenant: TenantContext, db: Session) -> None:
    """Refuse d'appliquer les règles guinéennes aux montants d'un dossier tenu dans une
    autre devise : un seuil en GNF appliqué à des XOF ou des EUR donnerait un résultat
    faux présenté comme plausible."""
    currency = db.scalar(select(Company.currency).where(Company.id == tenant.company_id))
    if currency != SIMULATION_CURRENCY:
        raise BusinessRuleError(
            "Les règles fiscales guinéennes sont exprimées en GNF ; ce dossier est tenu en "
            f"{currency}. Simulation refusée : aucune conversion n'est appliquée."
        )


def _map_calc_error(exc: Exception) -> BusinessRuleError:
    if isinstance(exc, (NoRuleError, RuleNotUsableError, ValueError)):
        return BusinessRuleError(str(exc))
    return BusinessRuleError("Simulation fiscale impossible.")


@router.get("/rules", responses=TENANT_ERRORS)
def list_fiscal_rules(tenant: TaxesRead, on: OnDate) -> FiscalRulesOut:
    """Catalogue des règles en vigueur à la date, sans calcul ni écriture."""
    del tenant  # contrôle d'accès uniquement ; calcul pur hors tenant
    applicable = [rule for rule in RULES if rule.applies_on(on)]
    return FiscalRulesOut(
        disclaimer=DISCLAIMER,
        on=on,
        rules=[_rule_out(rule) for rule in applicable],
    )


@router.get("/simulate/payslip", responses=TENANT_ERRORS)
def simulate_payslip(
    tenant: TaxesRead,
    db: DbSession,
    gross: GrossAmount,
    on: OnDate,
    apply_cnss_floor: Annotated[
        bool, Query(description="Appliquer le plancher CNSS (portée non établie)")
    ] = False,
) -> PayslipSimulationOut:
    """Bulletin mensuel simulé (CNSS secondaire ⇒ toujours simulation)."""
    _require_gnf_company(tenant, db)
    try:
        slip = payroll.compute_payslip(
            gross, on, allow_secondary=True, apply_cnss_floor=apply_cnss_floor
        )
    except (NoRuleError, RuleNotUsableError, ValueError) as exc:
        raise _map_calc_error(exc) from exc
    return PayslipSimulationOut(
        disclaimer=DISCLAIMER,
        period=slip.period,
        gross=slip.gross,
        cnss_base=slip.cnss_base,
        cnss_employee=slip.cnss_employee,
        cnss_employer=slip.cnss_employer,
        rts_base=slip.rts_base,
        rts=slip.rts,
        vf=slip.vf,
        net=slip.net,
        employer_cost=slip.employer_cost,
        simulation=True,  # l'écran ne revendique jamais un calcul certifié
        rules_used=[
            RuleRefOut(
                code=ref.code,
                status=_status(ref.status),
                url=ref.url,
                article=ref.article,
            )
            for ref in slip.rules_used
        ],
    )


@router.get("/simulate/vat", responses=TENANT_ERRORS)
def simulate_vat(
    tenant: TaxesRead,
    db: DbSession,
    base: GrossAmount,
    on: OnDate,
    zero_rated: Annotated[
        bool, Query(description="Taux zéro (export / transport international)")
    ] = False,
) -> AmountSimulationOut:
    """TVA simulée sur une base HT."""
    _require_gnf_company(tenant, db)
    code = "TVA_TAUX_ZERO" if zero_rated else "TVA_TAUX_NORMAL"
    try:
        rule = rule_at(code, on)
        result = taxes.vat_amount(base, on, zero_rated=zero_rated)
    except (NoRuleError, RuleNotUsableError, ValueError) as exc:
        raise _map_calc_error(exc) from exc
    return AmountSimulationOut(
        disclaimer=DISCLAIMER,
        on=on,
        input_amount=base,
        result=result,
        rule_code=rule.code,
        rule_status=_status(rule.status.value),
        sources=_source(rule),
        simulation=True,
    )


@router.get("/simulate/corporate-tax", responses=TENANT_ERRORS)
def simulate_corporate_tax(
    tenant: TaxesRead,
    db: DbSession,
    profit: GrossAmount,
    category: Annotated[IsCategoryOut, Query(description="Catégorie d'IS (art. 229)")],
    on: OnDate,
) -> AmountSimulationOut:
    """Impôt sur les sociétés simulé."""
    _require_gnf_company(tenant, db)
    try:
        rule = rule_at(category, on)
        result = taxes.corporate_tax(profit, taxes.IsCategory(category), on)
    except (NoRuleError, RuleNotUsableError, ValueError) as exc:
        raise _map_calc_error(exc) from exc
    return AmountSimulationOut(
        disclaimer=DISCLAIMER,
        on=on,
        input_amount=profit,
        result=result,
        rule_code=rule.code,
        rule_status=_status(rule.status.value),
        sources=_source(rule),
        simulation=True,
    )


@router.get("/simulate/minimum-tax", responses=TENANT_ERRORS)
def simulate_minimum_tax(
    tenant: TaxesRead,
    db: DbSession,
    prior_turnover: GrossAmount,
    size: Annotated[CompanySizeOut, Query(description="Taille pour plafonds IMF (art. 244)")],
    on: OnDate,
) -> AmountSimulationOut:
    """Impôt minimum forfaitaire simulé (moyennes et grandes entreprises)."""
    _require_gnf_company(tenant, db)
    try:
        rule = rule_at("IMF", on)
        result = taxes.minimum_tax(prior_turnover, taxes.CompanySize(size), on)
    except (NoRuleError, RuleNotUsableError, ValueError) as exc:
        raise _map_calc_error(exc) from exc
    return AmountSimulationOut(
        disclaimer=DISCLAIMER,
        on=on,
        input_amount=prior_turnover,
        result=result,
        rule_code=rule.code,
        rule_status=_status(rule.status.value),
        sources=_source(rule),
        simulation=True,
    )


@router.get("/calendar", responses=TENANT_ERRORS)
def get_fiscal_calendar(
    tenant: TaxesRead,
    year: YearParam,
    month: MonthParam,
) -> FiscalCalendarOut:
    """Calendrier préparatoire du mois : échéances sourcées uniquement."""
    del tenant
    try:
        obligations = calendar_for_month(year, month)
    except ValueError as exc:
        raise BusinessRuleError(str(exc)) from exc
    return FiscalCalendarOut(
        disclaimer=PREP_DISCLAIMER,
        year=year,
        month=month,
        obligations=[
            CalendarObligationOut(
                code=o.code,
                label=o.label,
                period_start=o.period_start,
                period_end=o.period_end,
                due_date=o.due_date,
                deadline_sourced=o.deadline_sourced,
                rule_codes=list(o.rule_codes),
                legal_basis=o.legal_basis,
                source_url=o.source_url,
                source_article=o.source_article,
                notes=o.notes,
                preparation_only=o.preparation_only,
            )
            for o in obligations
        ],
    )


@router.get("/preparations", responses=TENANT_ERRORS)
def list_fiscal_preparations(tenant: TaxesRead, on: OnDate) -> FiscalPreparationsOut:
    """Dossiers préparatoires : règles requises et blocages d'émission."""
    del tenant
    packs = preparation_packs(on)
    return FiscalPreparationsOut(
        disclaimer=PREP_DISCLAIMER,
        on=on,
        packs=[
            PreparationPackOut(
                code=p.code,
                label=p.label,
                period_kind=p.period_kind.value,
                rule_codes=list(p.rule_codes),
                emission_blocked=p.emission_blocked,
                blockers=list(p.blockers),
                notes=p.notes,
                preparation_only=p.preparation_only,
            )
            for p in packs
        ],
    )


@router.get("/rule-reviews", responses=TENANT_ERRORS)
def list_fiscal_rule_reviews(tenant: TaxesRead, on: OnDate) -> FiscalRuleReviewsOut:
    """Statut de revue humaine (lecture) : source ≠ validation métier."""
    del tenant
    reviews = review_statuses(on)
    return FiscalRuleReviewsOut(
        disclaimer=PREP_DISCLAIMER,
        on=on,
        reviews=[
            RuleReviewOut(
                code=r.code,
                label=r.label,
                status=_status(r.status.value),
                validated_by=r.validated_by,
                reviewed_for_emission=r.reviewed_for_emission,
                documentary_source_is_not_approval=r.documentary_source_is_not_approval,
                blocker_reason=r.blocker_reason,
            )
            for r in reviews
        ],
    )
