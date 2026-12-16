"""Engagements des bons de commande sur les budgets de charges et règles
d'approbation datées (L04).

Les budgets eux-mêmes se créent et se révisent dans V07 (`/budgets`, saisie
comptable). Ici : lecture des engagements (`purchases:read`) et nouvelle version des
règles (`purchases:approve`, dirigeant et administrateur de cabinet). Rien n'est écrit
en comptabilité.
"""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from kora.accounting.entries import Actor
from kora.api.v1.common import WRITE_ERRORS, Money, RequestBody, SignedMoney
from kora.auth.deps import Ctx, DbSession
from kora.core.errors import ErrorResponse
from kora.models.common import utcnow
from kora.models.purchases import PurchaseApprovalRule
from kora.purchases import budgets
from kora.tenancy.deps import PurchasesApprove, PurchasesRead

router = APIRouter(prefix="/companies/{company_id}", tags=["achats"])


class BudgetCommitmentOut(BaseModel):
    budget_id: uuid.UUID
    fiscal_year_id: uuid.UUID
    account_id: uuid.UUID
    account_number: str
    account_label: str
    # Montant courant (dernière révision V07).
    amount: Money
    # Charges comptabilisées sur le compte (peut être négatif : reprises).
    actual: SignedMoney
    # Bons approuvés non encore comptabilisés (HT) et bons soumis (HT).
    committed: Money
    pending: Money
    # Budget - réalisé - engagé ; négatif en cas de dépassement.
    available: SignedMoney
    consumption_bp: int | None
    level: Literal["ok", "alert", "exceeded"]


class BudgetCommitmentsOut(BaseModel):
    items: list[BudgetCommitmentOut]
    # Seuil d'alerte de la règle en vigueur aujourd'hui (ou valeur par défaut).
    budget_alert_bp: int


class PurchaseApprovalRuleOut(BaseModel):
    id: uuid.UUID
    effective_from: date
    dual_approval_threshold_ttc: Money | None
    budget_alert_bp: int
    currency: str
    note: str | None
    created_at: str


class PurchaseApprovalRulesOut(BaseModel):
    # Règle en vigueur aujourd'hui ; absente tant qu'aucune version n'est enregistrée.
    current: PurchaseApprovalRuleOut | None
    default_budget_alert_bp: int
    items: list[PurchaseApprovalRuleOut]


class PurchaseApprovalRuleCreate(RequestBody):
    effective_from: date
    # Absent : pas de seuil de double validation dans cette version.
    dual_approval_threshold_ttc: Money | None = None
    budget_alert_bp: Annotated[int, Field(ge=1, le=10_000)]
    note: Annotated[str | None, Field(max_length=500)] = None


def _rule_out(rule: PurchaseApprovalRule) -> PurchaseApprovalRuleOut:
    return PurchaseApprovalRuleOut(
        id=rule.id,
        effective_from=rule.effective_from,
        dual_approval_threshold_ttc=rule.dual_approval_threshold_ttc,
        budget_alert_bp=rule.budget_alert_bp,
        currency=rule.currency,
        note=rule.note,
        created_at=rule.created_at.isoformat(),
    )


@router.get("/purchase-budget-commitments", responses={404: {"model": ErrorResponse}})
def list_commitments(
    tenant: PurchasesRead, db: DbSession, fiscal_year_id: uuid.UUID | None = None
) -> BudgetCommitmentsOut:
    """Budgets de charges avec réalisé, engagé et en attente des bons de commande."""
    alert_bp = budgets.effective_rules(db, tenant.company_id, utcnow().date()).budget_alert_bp
    items = budgets.budget_commitments(db, tenant.company_id, fiscal_year_id=fiscal_year_id)
    return BudgetCommitmentsOut(
        items=[
            BudgetCommitmentOut(
                budget_id=item.budget_id,
                fiscal_year_id=item.fiscal_year_id,
                account_id=item.account_id,
                account_number=item.account_number,
                account_label=item.account_label,
                amount=item.amount,
                actual=item.actual,
                committed=item.committed,
                pending=item.pending,
                available=item.available,
                consumption_bp=item.consumption_bp,
                level=item.level(alert_bp),
            )
            for item in items
        ],
        budget_alert_bp=alert_bp,
    )


@router.get("/purchase-approval-rules", responses={404: {"model": ErrorResponse}})
def list_rules(tenant: PurchasesRead, db: DbSession) -> PurchaseApprovalRulesOut:
    """Versions datées des règles d'approbation, la plus récente en premier."""
    items = budgets.list_rules(db, tenant.company_id)
    today = utcnow().date()
    current = next((rule for rule in items if rule.effective_from <= today), None)
    return PurchaseApprovalRulesOut(
        current=_rule_out(current) if current is not None else None,
        default_budget_alert_bp=budgets.DEFAULT_BUDGET_ALERT_BP,
        items=[_rule_out(rule) for rule in items],
    )


@router.post(
    "/purchase-approval-rules", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS
)
def add_rule(
    body: PurchaseApprovalRuleCreate, tenant: PurchasesApprove, db: DbSession, ctx: Ctx
) -> PurchaseApprovalRuleOut:
    rule = budgets.add_rule(
        db,
        Actor(tenant.company_id, tenant.user.id, ctx),
        effective_from=body.effective_from,
        dual_approval_threshold_ttc=body.dual_approval_threshold_ttc,
        budget_alert_bp=body.budget_alert_bp,
        note=body.note,
    )
    return _rule_out(rule)
