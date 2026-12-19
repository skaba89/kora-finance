"""Route des états financiers : bilan et compte de résultat (exercice N et N-1)."""

import uuid
from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel, Field

from kora.accounting import cashflows, reports, statements
from kora.accounting.statements import Statements
from kora.api.v1.common import TENANT_ERRORS, SignedMoney
from kora.auth.deps import DbSession
from kora.db.snapshot import lecture_instantanee
from kora.tenancy.deps import EntriesRead

router = APIRouter(prefix="/companies/{company_id}", tags=["états financiers"])


class AssetLineOut(BaseModel):
    code: str
    label: str
    is_total: bool
    gross: SignedMoney
    depreciation: SignedMoney
    net: SignedMoney
    previous_net: SignedMoney | None


class StatementLineOut(BaseModel):
    code: str
    label: str
    is_total: bool
    amount: SignedMoney
    previous_amount: SignedMoney | None


class PeriodRef(BaseModel):
    fiscal_year_id: uuid.UUID
    start_date: date
    date_to: date


class CashFlowLineOut(BaseModel):
    code: str
    label: str
    is_section: bool
    is_total: bool
    amount: SignedMoney
    previous_amount: SignedMoney | None


class CashFlowStatementOut(BaseModel):
    reference: str = Field(description="Version du référentiel d'affectation du TFT")
    period: PeriodRef
    previous_period: PeriodRef | None
    opening: SignedMoney = Field(description="Trésorerie nette d'ouverture")
    variation: SignedMoney = Field(description="Variation de trésorerie de la période")
    closing: SignedMoney = Field(description="Trésorerie nette de clôture")
    coherent: bool = Field(
        description="Ouverture + variation = solde réel de la trésorerie, sans contrepartie ignorée"
    )
    unmapped_accounts: list[str]
    lines: list[CashFlowLineOut]


class FinancialStatementsOut(BaseModel):
    reference: str = Field(description="Version du référentiel d'affectation des comptes")
    period: PeriodRef
    previous_period: PeriodRef | None
    assets: list[AssetLineOut]
    liabilities: list[StatementLineOut]
    income_statement: list[StatementLineOut]
    net_result: SignedMoney
    balanced: bool = Field(description="Total actif = total passif et tous les comptes affectés")
    unmapped_accounts: list[str]


def _period(result: Statements | cashflows.CashFlows) -> PeriodRef:
    return PeriodRef(
        fiscal_year_id=result.fiscal_year.id,
        start_date=result.fiscal_year.start_date,
        date_to=result.date_to,
    )


@router.get("/financial-statements", responses={**TENANT_ERRORS, 422: TENANT_ERRORS[404]})
def financial_statements(
    tenant: EntriesRead, db: DbSession, fiscal_year_id: uuid.UUID, date_to: date | None = None
) -> FinancialStatementsOut:
    """Bilan et compte de résultat SYSCOHADA révisé sur les écritures validées, avec
    l'exercice précédent en comparaison (s'il existe dans Kora).

    KF-05 : exercices N et N-1 calculés sous le même instantané (REPEATABLE READ).
    """
    period = reports.resolve_period(db, tenant.company_id, fiscal_year_id, None, date_to)
    with lecture_instantanee(tenant.company_id) as snap:
        current = statements.compute(snap, tenant.company_id, period.fiscal_year, period.date_to)
        before = statements.previous_year(snap, tenant.company_id, period.fiscal_year)
        previous = statements.compute(snap, tenant.company_id, before) if before else None

    def prev(code: str) -> int | None:
        return previous.amount(code) if previous else None

    lines = statements.template()
    return FinancialStatementsOut(
        reference=statements.REFERENCE,
        period=_period(current),
        previous_period=_period(previous) if previous else None,
        assets=[
            AssetLineOut(
                code=line.code,
                label=line.label,
                is_total=line.kind == "total",
                gross=current.values[line.code].gross,
                depreciation=current.values[line.code].depreciation,
                net=current.values[line.code].net,
                previous_net=prev(line.code),
            )
            for line in lines
            if line.statement == "ACTIF"
        ],
        liabilities=[
            StatementLineOut(
                code=line.code,
                label=line.label,
                is_total=line.kind == "total",
                amount=current.amount(line.code),
                previous_amount=prev(line.code),
            )
            for line in lines
            if line.statement == "PASSIF"
        ],
        income_statement=[
            StatementLineOut(
                code=line.code,
                label=line.label,
                is_total=line.kind == "total",
                amount=current.amount(line.code),
                previous_amount=prev(line.code),
            )
            for line in lines
            if line.statement == "RESULTAT"
        ],
        net_result=current.net_result,
        balanced=current.balanced,
        unmapped_accounts=current.unmapped,
    )


@router.get("/cash-flow-statement", responses={**TENANT_ERRORS, 422: TENANT_ERRORS[404]})
def cash_flow_statement(
    tenant: EntriesRead, db: DbSession, fiscal_year_id: uuid.UUID, date_to: date | None = None
) -> CashFlowStatementOut:
    """Tableau des flux de trésorerie SYSCOHADA révisé (méthode directe), exercice N
    avec N-1 en comparaison s'il existe dans Kora.

    Le flux d'une écriture est mesuré sur ses comptes de trésorerie (classe 5) et
    classé d'après sa contrepartie ; voir `docs/ARBITRAGE_COMPTABLE.md` (KF-15).
    """
    period = reports.resolve_period(db, tenant.company_id, fiscal_year_id, None, date_to)
    with lecture_instantanee(tenant.company_id) as snap:
        current = cashflows.compute(snap, tenant.company_id, period.fiscal_year, period.date_to)
        before = cashflows.previous_year(snap, tenant.company_id, period.fiscal_year)
        previous = cashflows.compute(snap, tenant.company_id, before) if before else None

    def prev(code: str) -> int | None:
        return previous.amount(code) if previous else None

    return CashFlowStatementOut(
        reference=cashflows.REFERENCE,
        period=_period(current),
        previous_period=_period(previous) if previous else None,
        opening=current.opening,
        variation=current.variation,
        closing=current.closing,
        coherent=current.coherent,
        unmapped_accounts=current.unmapped,
        lines=[
            CashFlowLineOut(
                code=line.code,
                label=line.label,
                is_section=line.kind == "section",
                is_total=line.kind == "total",
                amount=current.amount(line.code),
                previous_amount=prev(line.code),
            )
            for line in cashflows.template()
        ],
    )


class FinancialIndicatorsOut(BaseModel):
    """Indicateurs du pilotage (F05d) lus sur les postes SYSCOHADA des états financiers :
    aucun regroupement propre au pilotage. Affectations des comptes aux postes : à valider
    par un expert-comptable guinéen (référentiel `etats_affectations_2017.csv`)."""

    reference: str = Field(description="Version du référentiel d'affectation des comptes")
    period: PeriodRef
    sales_of_goods: SignedMoney = Field(description="Ventes de marchandises (poste TA)")
    commercial_margin: SignedMoney = Field(
        description="Marge commerciale (poste XA = TA - RA - RB)"
    )
    revenue: SignedMoney = Field(description="Chiffre d'affaires (poste XB)")
    current_assets: SignedMoney = Field(description="Total actif circulant (poste BK)")
    current_liabilities: SignedMoney = Field(description="Total passif circulant (poste DP)")
    working_capital_need: SignedMoney = Field(
        description="Besoin en fonds de roulement = BK - DP (négatif : ressource)"
    )
    complete: bool = Field(description="Tous les comptes mouvementés sont affectés à un poste")


@router.get(
    "/financial-statements/indicators", responses={**TENANT_ERRORS, 422: TENANT_ERRORS[404]}
)
def financial_indicators(
    tenant: EntriesRead, db: DbSession, fiscal_year_id: uuid.UUID, date_to: date | None = None
) -> FinancialIndicatorsOut:
    """Marge commerciale et BFR d'un exercice, sur les écritures validées. Exercice courant
    seul (pas de comparaison N-1) : lecture légère, adaptée au tableau de bord."""
    period = reports.resolve_period(db, tenant.company_id, fiscal_year_id, None, date_to)
    with lecture_instantanee(tenant.company_id) as snap:
        current = statements.compute(snap, tenant.company_id, period.fiscal_year, period.date_to)
    return FinancialIndicatorsOut(
        reference=statements.REFERENCE,
        period=_period(current),
        sales_of_goods=current.amount("TA"),
        commercial_margin=current.amount("XA"),
        revenue=current.amount("XB"),
        current_assets=current.amount("BK"),
        current_liabilities=current.amount("DP"),
        working_capital_need=current.amount("BK") - current.amount("DP"),
        complete=not current.unmapped,
    )
