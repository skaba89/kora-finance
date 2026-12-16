"""Routes des budgets d'achat et des règles d'approbation datées (L04).

Lecture : `purchases:read`. Création, modification et suppression des budgets,
nouvelle version des règles : `purchases:approve` (dirigeant, administrateur de
cabinet), les personnes qui engagent les achats. Rien n'est écrit en comptabilité.
"""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, status
from pydantic import BaseModel, Field, model_validator

from kora.accounting.entries import Actor
from kora.api.v1.common import WRITE_ERRORS, Money, RequestBody, SignedMoney
from kora.auth.deps import Ctx, DbSession
from kora.core.errors import ErrorResponse
from kora.models.common import utcnow
from kora.models.purchases import PurchaseApprovalRule, PurchaseBudget
from kora.purchases import budgets
from kora.tenancy.deps import PurchasesApprove, PurchasesRead, TenantContext

router = APIRouter(prefix="/companies/{company_id}", tags=["achats"])


def _actor(tenant: TenantContext, ctx: Ctx) -> Actor:
    return Actor(tenant.company_id, tenant.user.id, ctx)


class PurchaseBudgetOut(BaseModel):
    id: uuid.UUID
    fiscal_year_id: uuid.UUID
    label: str
    amount_ht: Money
    currency: str
    # Bons approuvés (engagé) et soumis (en attente), montants HT.
    committed_ht: Money
    pending_ht: Money
    # Négatif en cas de dépassement.
    available_ht: SignedMoney
    # Engagé / montant en points de base ; absent pour un budget à zéro.
    consumption_bp: int | None
    level: Literal["ok", "alert", "exceeded"]


class PurchaseBudgetsOut(BaseModel):
    items: list[PurchaseBudgetOut]
    # Seuil d'alerte de la règle en vigueur aujourd'hui (ou valeur par défaut).
    budget_alert_bp: int


class PurchaseBudgetCreate(RequestBody):
    fiscal_year_id: uuid.UUID
    label: Annotated[str, Field(min_length=1, max_length=100)]
    amount_ht: Money


class PurchaseBudgetUpdate(RequestBody):
    label: Annotated[str | None, Field(min_length=1, max_length=100)] = None
    amount_ht: Money | None = None

    @model_validator(mode="after")
    def _not_empty(self) -> "PurchaseBudgetUpdate":
        if self.label is None and self.amount_ht is None:
            raise ValueError("Aucune modification fournie.")
        return self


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


def _budget_out(
    db: DbSession, company_id: uuid.UUID, items: list[PurchaseBudget]
) -> list[PurchaseBudgetOut]:
    alert_bp = budgets.effective_rules(db, company_id, utcnow().date()).budget_alert_bp
    usage = budgets.usage_by_budget(db, company_id, [b.id for b in items])
    result = []
    for budget in items:
        committed, pending = usage.get(budget.id, (0, 0))
        computed = budgets.usage(budget, committed, pending, alert_bp)
        result.append(
            PurchaseBudgetOut(
                id=budget.id,
                fiscal_year_id=budget.fiscal_year_id,
                label=budget.label,
                amount_ht=budget.amount_ht,
                currency=budget.currency,
                committed_ht=computed.committed_ht,
                pending_ht=computed.pending_ht,
                available_ht=computed.available_ht,
                consumption_bp=computed.consumption_bp,
                level=computed.level,
            )
        )
    return result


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


@router.get("/purchase-budgets", responses={404: {"model": ErrorResponse}})
def list_budgets(
    tenant: PurchasesRead, db: DbSession, fiscal_year_id: uuid.UUID | None = None
) -> PurchaseBudgetsOut:
    """Budgets d'achat du dossier avec leur consommation (engagé, en attente)."""
    items = budgets.list_budgets(db, tenant.company_id, fiscal_year_id)
    return PurchaseBudgetsOut(
        items=_budget_out(db, tenant.company_id, items),
        budget_alert_bp=budgets.effective_rules(
            db, tenant.company_id, utcnow().date()
        ).budget_alert_bp,
    )


@router.post("/purchase-budgets", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS)
def create_budget(
    body: PurchaseBudgetCreate, tenant: PurchasesApprove, db: DbSession, ctx: Ctx
) -> PurchaseBudgetOut:
    budget = budgets.create_budget(
        db,
        _actor(tenant, ctx),
        fiscal_year_id=body.fiscal_year_id,
        label=body.label,
        amount_ht=body.amount_ht,
    )
    return _budget_out(db, tenant.company_id, [budget])[0]


@router.patch("/purchase-budgets/{budget_id}", responses=WRITE_ERRORS)
def update_budget(
    budget_id: uuid.UUID,
    body: PurchaseBudgetUpdate,
    tenant: PurchasesApprove,
    db: DbSession,
    ctx: Ctx,
) -> PurchaseBudgetOut:
    budget = budgets.update_budget(
        db, _actor(tenant, ctx), budget_id, label=body.label, amount_ht=body.amount_ht
    )
    return _budget_out(db, tenant.company_id, [budget])[0]


@router.delete("/purchase-budgets/{budget_id}", status_code=204, responses=WRITE_ERRORS)
def delete_budget(budget_id: uuid.UUID, tenant: PurchasesApprove, db: DbSession, ctx: Ctx) -> None:
    budgets.delete_budget(db, _actor(tenant, ctx), budget_id)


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
        _actor(tenant, ctx),
        effective_from=body.effective_from,
        dual_approval_threshold_ttc=body.dual_approval_threshold_ttc,
        budget_alert_bp=body.budget_alert_bp,
        note=body.note,
    )
    return _rule_out(rule)
