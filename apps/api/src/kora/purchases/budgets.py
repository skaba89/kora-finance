"""Budgets d'achat, engagements et règles d'approbation datées (L04).

- Un **budget** est une enveloppe HT d'un exercice. Un bon de commande peut s'y
  rattacher (même exercice, imposé par la base) ; un bon **approuvé** l'engage, un bon
  soumis est « en attente », un bon refusé ou annulé ne compte plus. Le budget n'écrit
  rien en comptabilité.
- Approuver un bon qui porte l'engagement au-delà du budget exige une justification
  (commentaire de décision) ; le bon est alors marqué `over_budget` et l'audit le trace.
  Le dépassement n'est pas bloquant : c'est une décision de gestion assumée.
- Les **règles d'approbation** sont des versions datées, jamais modifiées : celle qui
  fait foi pour un bon est la plus récente dont la date d'effet précède ou égale la
  date du bon. Une nouvelle version ne peut pas prendre effet dans le passé, pour ne
  pas changer après coup la règle des bons en attente.
- Sans version enregistrée : aucun seuil de double validation, alerte budgétaire à
  `DEFAULT_BUDGET_ALERT_BP` (80 %), valeur affichée comme paramétrable.

À valider par un expert-comptable guinéen : budgets exprimés HT, seuil de double
validation exprimé TTC, seuil d'alerte par défaut.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from kora.accounting.entries import Actor
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, NotFoundError
from kora.models.common import utcnow
from kora.models.identity import Company
from kora.models.organization import FiscalYear, FiscalYearStatus
from kora.models.purchases import (
    PurchaseApprovalRule,
    PurchaseBudget,
    PurchaseOrder,
    PurchaseOrderStatus,
)
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module

# Seuil d'alerte appliqué tant qu'aucune règle n'est enregistrée (8000 = 80 %).
DEFAULT_BUDGET_ALERT_BP = 8000

BudgetLevel = Literal["ok", "alert", "exceeded"]


@dataclass(frozen=True)
class EffectiveRules:
    """Règle d'approbation qui fait foi à une date (ou valeurs par défaut)."""

    dual_approval_threshold_ttc: int | None
    budget_alert_bp: int
    rule_id: uuid.UUID | None
    effective_from: date | None


@dataclass(frozen=True)
class BudgetUsage:
    """Consommation d'un budget : engagé (bons approuvés), en attente (bons
    soumis), disponible et niveau d'alerte."""

    committed_ht: int
    pending_ht: int
    available_ht: int
    consumption_bp: int | None
    level: BudgetLevel


def _clean(value: str | None) -> str | None:
    return value.strip() if value and value.strip() else None


def _audit(
    session: Session,
    actor: Actor,
    action: str,
    entity_id: uuid.UUID,
    payload: dict[str, object],
) -> None:
    """Événement d'audit ; le type d'entité est le préfixe de l'action
    (« purchase_budget.created » → « purchase_budget »)."""
    record_event(
        session,
        action=action,
        entity_type=action.split(".", 1)[0],
        entity_id=entity_id,
        payload=payload,
        actor_user_id=actor.user_id,
        ip_address=actor.ctx.ip_address,
    )


# --- Règles d'approbation


def effective_rules(session: Session, company_id: uuid.UUID, day: date) -> EffectiveRules:
    rule = session.execute(
        select(PurchaseApprovalRule)
        .where(
            PurchaseApprovalRule.tenant_id == company_id,
            PurchaseApprovalRule.effective_from <= day,
        )
        .order_by(PurchaseApprovalRule.effective_from.desc())
        .limit(1)
    ).scalar_one_or_none()
    if rule is None:
        return EffectiveRules(None, DEFAULT_BUDGET_ALERT_BP, None, None)
    return EffectiveRules(
        rule.dual_approval_threshold_ttc, rule.budget_alert_bp, rule.id, rule.effective_from
    )


def list_rules(session: Session, company_id: uuid.UUID) -> list[PurchaseApprovalRule]:
    return list(
        session.execute(
            select(PurchaseApprovalRule)
            .where(PurchaseApprovalRule.tenant_id == company_id)
            .order_by(PurchaseApprovalRule.effective_from.desc())
        ).scalars()
    )


def add_rule(
    session: Session,
    actor: Actor,
    *,
    effective_from: date,
    dual_approval_threshold_ttc: int | None,
    budget_alert_bp: int,
    note: str | None,
) -> PurchaseApprovalRule:
    require_enabled_module(session, actor.company_id, Module.PURCHASES)
    if effective_from < utcnow().date():
        raise BusinessRuleError(
            "Une règle d'approbation ne prend pas effet dans le passé : "
            "choisissez aujourd'hui ou une date future."
        )
    if dual_approval_threshold_ttc is not None and dual_approval_threshold_ttc <= 0:
        raise BusinessRuleError("Le seuil de double validation doit être positif.")
    if not 1 <= budget_alert_bp <= 10_000:
        raise BusinessRuleError("Le seuil d'alerte budgétaire doit être entre 0,01 % et 100 %.")
    company = session.get_one(Company, actor.company_id)
    rule = PurchaseApprovalRule(
        id=uuid.uuid4(),
        tenant_id=actor.company_id,
        effective_from=effective_from,
        dual_approval_threshold_ttc=dual_approval_threshold_ttc,
        budget_alert_bp=budget_alert_bp,
        currency=company.currency,
        note=_clean(note),
        created_by_user_id=actor.user_id,
    )
    session.add(rule)
    try:
        with session.begin_nested():
            session.flush()
    except IntegrityError as exc:
        raise ConflictError(
            "Une règle prend déjà effet à cette date : choisissez une autre date d'effet."
        ) from exc
    _audit(
        session,
        actor,
        "purchase_approval_rule.added",
        rule.id,
        {
            "date_effet": effective_from.isoformat(),
            "seuil_double_validation_ttc": dual_approval_threshold_ttc,
            "alerte_budget_bp": budget_alert_bp,
        },
    )
    session.commit()
    return rule


# --- Consommation des budgets


def usage_by_budget(
    session: Session, company_id: uuid.UUID, budget_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[int, int]]:
    """(engagé, en attente) HT par budget, en une requête."""
    if not budget_ids:
        return {}
    approved = PurchaseOrderStatus.APPROVED.value
    submitted = PurchaseOrderStatus.SUBMITTED.value
    rows = session.execute(
        select(
            PurchaseOrder.budget_id,
            func.coalesce(
                func.sum(PurchaseOrder.total_ht).filter(PurchaseOrder.status == approved), 0
            ),
            func.coalesce(
                func.sum(PurchaseOrder.total_ht).filter(PurchaseOrder.status == submitted), 0
            ),
        )
        .where(
            PurchaseOrder.tenant_id == company_id,
            PurchaseOrder.budget_id.in_(budget_ids),
        )
        .group_by(PurchaseOrder.budget_id)
    ).all()
    return {row[0]: (int(row[1]), int(row[2])) for row in rows if row[0] is not None}


def budget_level(amount_ht: int, committed_ht: int, alert_bp: int) -> BudgetLevel:
    if committed_ht > amount_ht:
        return "exceeded"
    # Comparaison entière : engagé / montant >= seuil, sans division.
    if committed_ht > 0 and committed_ht * 10_000 >= alert_bp * amount_ht:
        return "alert"
    return "ok"


def usage(budget: PurchaseBudget, committed_ht: int, pending_ht: int, alert_bp: int) -> BudgetUsage:
    return BudgetUsage(
        committed_ht=committed_ht,
        pending_ht=pending_ht,
        available_ht=budget.amount_ht - committed_ht,
        consumption_bp=(committed_ht * 10_000 // budget.amount_ht) if budget.amount_ht else None,
        level=budget_level(budget.amount_ht, committed_ht, alert_bp),
    )


# --- Budgets


def get_budget(session: Session, company_id: uuid.UUID, budget_id: uuid.UUID) -> PurchaseBudget:
    budget = session.execute(
        select(PurchaseBudget).where(
            PurchaseBudget.id == budget_id, PurchaseBudget.tenant_id == company_id
        )
    ).scalar_one_or_none()
    if budget is None:
        raise NotFoundError("Budget d'achat introuvable dans ce dossier.")
    return budget


def list_budgets(
    session: Session, company_id: uuid.UUID, fiscal_year_id: uuid.UUID | None = None
) -> list[PurchaseBudget]:
    query = select(PurchaseBudget).where(PurchaseBudget.tenant_id == company_id)
    if fiscal_year_id is not None:
        query = query.where(PurchaseBudget.fiscal_year_id == fiscal_year_id)
    return list(session.execute(query.order_by(PurchaseBudget.label)).scalars())


def _open_year(session: Session, company_id: uuid.UUID, fiscal_year_id: uuid.UUID) -> FiscalYear:
    fiscal_year = session.execute(
        select(FiscalYear).where(
            FiscalYear.id == fiscal_year_id, FiscalYear.tenant_id == company_id
        )
    ).scalar_one_or_none()
    if fiscal_year is None:
        raise NotFoundError("Exercice introuvable dans ce dossier.")
    if fiscal_year.status != FiscalYearStatus.OPEN:
        raise BusinessRuleError("L'exercice est clôturé : ses budgets ne se modifient plus.")
    return fiscal_year


def _label(label: str) -> str:
    cleaned = _clean(label)
    if cleaned is None:
        raise BusinessRuleError("Le libellé du budget est obligatoire.")
    return cleaned


def _flush_unique(session: Session) -> None:
    try:
        with session.begin_nested():
            session.flush()
    except IntegrityError as exc:
        raise ConflictError("Un budget porte déjà ce libellé sur cet exercice.") from exc


def create_budget(
    session: Session, actor: Actor, *, fiscal_year_id: uuid.UUID, label: str, amount_ht: int
) -> PurchaseBudget:
    require_enabled_module(session, actor.company_id, Module.PURCHASES)
    _open_year(session, actor.company_id, fiscal_year_id)
    if amount_ht < 0:
        raise BusinessRuleError("Le montant d'un budget ne peut pas être négatif.")
    company = session.get_one(Company, actor.company_id)
    budget = PurchaseBudget(
        id=uuid.uuid4(),
        tenant_id=actor.company_id,
        fiscal_year_id=fiscal_year_id,
        label=_label(label),
        amount_ht=amount_ht,
        currency=company.currency,
        created_by_user_id=actor.user_id,
    )
    session.add(budget)
    _flush_unique(session)
    _audit(
        session,
        actor,
        "purchase_budget.created",
        budget.id,
        {"libelle": budget.label, "montant_ht": amount_ht},
    )
    session.commit()
    return budget


def update_budget(
    session: Session,
    actor: Actor,
    budget_id: uuid.UUID,
    *,
    label: str | None = None,
    amount_ht: int | None = None,
) -> PurchaseBudget:
    require_enabled_module(session, actor.company_id, Module.PURCHASES)
    if label is None and amount_ht is None:
        raise BusinessRuleError("Aucune modification fournie.")
    budget = session.execute(
        select(PurchaseBudget)
        .where(PurchaseBudget.id == budget_id, PurchaseBudget.tenant_id == actor.company_id)
        .with_for_update()
    ).scalar_one_or_none()
    if budget is None:
        raise NotFoundError("Budget d'achat introuvable dans ce dossier.")
    _open_year(session, actor.company_id, budget.fiscal_year_id)
    payload: dict[str, object] = {}
    if label is not None:
        new_label = _label(label)
        if new_label != budget.label:
            payload["libelle"] = {"avant": budget.label, "apres": new_label}
            budget.label = new_label
    if amount_ht is not None:
        if amount_ht < 0:
            raise BusinessRuleError("Le montant d'un budget ne peut pas être négatif.")
        if amount_ht != budget.amount_ht:
            payload["montant_ht"] = {"avant": budget.amount_ht, "apres": amount_ht}
            budget.amount_ht = amount_ht
    _flush_unique(session)
    _audit(
        session,
        actor,
        "purchase_budget.updated",
        budget.id,
        payload or {"changement": "aucun"},
    )
    session.commit()
    return budget


def delete_budget(session: Session, actor: Actor, budget_id: uuid.UUID) -> None:
    require_enabled_module(session, actor.company_id, Module.PURCHASES)
    budget = session.execute(
        select(PurchaseBudget)
        .where(PurchaseBudget.id == budget_id, PurchaseBudget.tenant_id == actor.company_id)
        .with_for_update()
    ).scalar_one_or_none()
    if budget is None:
        raise NotFoundError("Budget d'achat introuvable dans ce dossier.")
    linked = session.execute(
        select(func.count())
        .select_from(PurchaseOrder)
        .where(PurchaseOrder.tenant_id == actor.company_id, PurchaseOrder.budget_id == budget.id)
    ).scalar_one()
    if linked:
        raise ConflictError(
            "Des bons de commande sont rattachés à ce budget : il ne peut pas être supprimé."
        )
    label = budget.label
    session.delete(budget)
    _audit(session, actor, "purchase_budget.deleted", budget_id, {"libelle": label})
    session.commit()


# --- Contrôles utilisés par les bons de commande


def check_order_budget(
    session: Session, company_id: uuid.UUID, budget_id: uuid.UUID, fiscal_year_id: uuid.UUID
) -> PurchaseBudget:
    """Le budget existe dans le dossier et appartient à l'exercice du bon."""
    budget = get_budget(session, company_id, budget_id)
    if budget.fiscal_year_id != fiscal_year_id:
        raise BusinessRuleError(
            f"Le budget « {budget.label} » appartient à un autre exercice que la date du bon."
        )
    return budget


def lock_budget_committed(
    session: Session, company_id: uuid.UUID, budget_id: uuid.UUID
) -> tuple[PurchaseBudget, int]:
    """Budget verrouillé et montant engagé (bons approuvés). Le verrou sérialise deux
    approbations simultanées sur le même budget : la seconde voit la première."""
    budget = session.execute(
        select(PurchaseBudget)
        .where(PurchaseBudget.id == budget_id, PurchaseBudget.tenant_id == company_id)
        .with_for_update()
    ).scalar_one()
    committed, _ = usage_by_budget(session, company_id, [budget_id]).get(budget_id, (0, 0))
    return budget, committed
