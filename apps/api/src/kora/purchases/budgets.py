"""Engagements des bons de commande sur les budgets de charges et règles
d'approbation datées (L04).

- Les budgets sont ceux de V07 (`expense_budgets` : un compte de charges par exercice,
  montant courant = dernière révision). Un bon de commande peut s'y rattacher (même
  exercice, imposé par la base).
- **Engagé** : bons approuvés, pour leur montant HT diminué du HT de leurs factures
  fournisseurs émises et déjà comptabilisées — celles-ci figurent dans le **réalisé**
  (grand livre) et ne sont donc pas comptées deux fois. **En attente** : bons soumis.
  **Disponible** = budget - réalisé - engagé (négatif en cas de dépassement).
- Approuver un bon qui porte réalisé + engagé au-delà du budget exige une justification
  (commentaire de décision) ; le bon est marqué `over_budget` et l'audit le trace. Le
  dépassement n'est pas bloquant : c'est une décision de gestion assumée.
- Les **règles d'approbation** sont des versions datées, jamais modifiées : celle qui
  fait foi pour un bon est la plus récente dont la date d'effet précède ou égale la
  date du bon. Une nouvelle version ne peut pas prendre effet dans le passé, pour ne
  pas changer après coup la règle des bons en attente.
- Sans version enregistrée : aucun seuil de double validation, alerte budgétaire à
  `DEFAULT_BUDGET_ALERT_BP` (80 %), valeur affichée comme paramétrable.

À valider par un expert-comptable guinéen : engagement exprimé HT, extinction de
l'engagement à la comptabilisation de la facture (y compris quand la facture est
imputée sur un autre compte que celui du budget), seuil de double validation TTC,
seuil d'alerte par défaut.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Literal

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from kora.accounting.budget_revision import current_amounts
from kora.accounting.entries import Actor
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, NotFoundError
from kora.models.accounting import Account
from kora.models.budgets import ExpenseBudget
from kora.models.common import utcnow
from kora.models.identity import Company
from kora.models.ledger import EntryStatus, JournalEntry, JournalLine
from kora.models.purchases import (
    PurchaseApprovalRule,
    PurchaseDocStatus,
    PurchaseDocument,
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
class BudgetCommitment:
    """Un budget de charges vu par les achats : montant courant, réalisé (grand
    livre), engagé (bons approuvés non encore comptabilisés), en attente (bons
    soumis), disponible et niveau d'alerte."""

    budget_id: uuid.UUID
    fiscal_year_id: uuid.UUID
    account_id: uuid.UUID
    account_number: str
    account_label: str
    amount: int
    actual: int
    committed: int
    pending: int

    @property
    def available(self) -> int:
        return self.amount - self.actual - self.committed

    @property
    def consumption_bp(self) -> int | None:
        used = self.actual + self.committed
        return used * 10_000 // self.amount if self.amount > 0 else None

    def level(self, alert_bp: int) -> BudgetLevel:
        return budget_level(self.amount, self.actual + self.committed, alert_bp)


def _clean(value: str | None) -> str | None:
    return value.strip() if value and value.strip() else None


def budget_level(amount: int, used: int, alert_bp: int) -> BudgetLevel:
    if used > amount:
        return "exceeded"
    # Comparaison entière : consommé / montant >= seuil, sans division.
    if used > 0 and used * 10_000 >= alert_bp * amount:
        return "alert"
    return "ok"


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
    record_event(
        session,
        action="purchase_approval_rule.added",
        entity_type="purchase_approval_rule",
        entity_id=rule.id,
        payload={
            "date_effet": effective_from.isoformat(),
            "seuil_double_validation_ttc": dual_approval_threshold_ttc,
            "alerte_budget_bp": budget_alert_bp,
        },
        actor_user_id=actor.user_id,
        ip_address=actor.ctx.ip_address,
    )
    session.commit()
    return rule


# --- Engagements sur les budgets de charges


def commitments_by_budget(
    session: Session, company_id: uuid.UUID, budget_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[int, int]]:
    """(engagé, en attente) HT par budget, en une requête. Engagé d'un bon approuvé =
    max(0, HT du bon - HT de ses factures émises et comptabilisées)."""
    if not budget_ids:
        return {}
    posted = (
        select(
            PurchaseDocument.purchase_order_id.label("order_id"),
            func.sum(PurchaseDocument.total_ht).label("posted_ht"),
        )
        .where(
            PurchaseDocument.tenant_id == company_id,
            PurchaseDocument.purchase_order_id.is_not(None),
            PurchaseDocument.status == PurchaseDocStatus.ISSUED.value,
            PurchaseDocument.entry_id.is_not(None),
        )
        .group_by(PurchaseDocument.purchase_order_id)
        .subquery()
    )
    open_ht = func.greatest(PurchaseOrder.total_ht - func.coalesce(posted.c.posted_ht, 0), 0)
    approved = PurchaseOrder.status == PurchaseOrderStatus.APPROVED.value
    submitted = PurchaseOrder.status == PurchaseOrderStatus.SUBMITTED.value
    rows = session.execute(
        select(
            PurchaseOrder.budget_id,
            func.coalesce(func.sum(case((approved, open_ht), else_=0)), 0),
            func.coalesce(func.sum(case((submitted, PurchaseOrder.total_ht), else_=0)), 0),
        )
        .outerjoin(posted, posted.c.order_id == PurchaseOrder.id)
        .where(PurchaseOrder.tenant_id == company_id, PurchaseOrder.budget_id.in_(budget_ids))
        .group_by(PurchaseOrder.budget_id)
    ).all()
    return {row[0]: (int(row[1]), int(row[2])) for row in rows if row[0] is not None}


def budget_commitments(
    session: Session,
    company_id: uuid.UUID,
    *,
    fiscal_year_id: uuid.UUID | None = None,
    budget_id: uuid.UUID | None = None,
) -> list[BudgetCommitment]:
    """Budgets de charges du dossier avec réalisé (écritures validées de l'exercice
    sur le compte du budget, comme V07) et engagements des bons de commande."""
    actuals = (
        select(
            JournalEntry.fiscal_year_id.label("fiscal_year_id"),
            JournalLine.account_id.label("account_id"),
            (func.sum(JournalLine.debit) - func.sum(JournalLine.credit)).label("actual"),
        )
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .where(
            JournalLine.tenant_id == company_id,
            JournalEntry.tenant_id == company_id,
            JournalEntry.status == EntryStatus.POSTED,
        )
        .group_by(JournalEntry.fiscal_year_id, JournalLine.account_id)
        .subquery()
    )
    revised = current_amounts(company_id)
    query = (
        select(
            ExpenseBudget.id,
            ExpenseBudget.fiscal_year_id,
            ExpenseBudget.account_id,
            Account.number,
            Account.label,
            func.coalesce(revised.c.amount, ExpenseBudget.amount),
            func.coalesce(actuals.c.actual, 0),
        )
        .join(Account, Account.id == ExpenseBudget.account_id)
        .outerjoin(
            actuals,
            (actuals.c.account_id == ExpenseBudget.account_id)
            & (actuals.c.fiscal_year_id == ExpenseBudget.fiscal_year_id),
        )
        .outerjoin(revised, revised.c.budget_id == ExpenseBudget.id)
        .where(ExpenseBudget.tenant_id == company_id, Account.tenant_id == company_id)
    )
    if fiscal_year_id is not None:
        query = query.where(ExpenseBudget.fiscal_year_id == fiscal_year_id)
    if budget_id is not None:
        query = query.where(ExpenseBudget.id == budget_id)
    rows = session.execute(query.order_by(Account.number, ExpenseBudget.id)).all()
    commitments = commitments_by_budget(session, company_id, [row[0] for row in rows])
    return [
        BudgetCommitment(
            budget_id=row[0],
            fiscal_year_id=row[1],
            account_id=row[2],
            account_number=row[3],
            account_label=row[4],
            amount=int(row[5]),
            actual=int(row[6]),
            committed=commitments.get(row[0], (0, 0))[0],
            pending=commitments.get(row[0], (0, 0))[1],
        )
        for row in rows
    ]


# --- Contrôles utilisés par les bons de commande


def check_order_budget(
    session: Session, company_id: uuid.UUID, budget_id: uuid.UUID, fiscal_year_id: uuid.UUID
) -> ExpenseBudget:
    """Le budget de charges existe dans le dossier et appartient à l'exercice du bon."""
    budget = session.execute(
        select(ExpenseBudget).where(
            ExpenseBudget.id == budget_id, ExpenseBudget.tenant_id == company_id
        )
    ).scalar_one_or_none()
    if budget is None:
        raise NotFoundError("Budget de charges introuvable dans ce dossier.")
    if budget.fiscal_year_id != fiscal_year_id:
        raise BusinessRuleError(
            "Ce budget de charges appartient à un autre exercice que la date du bon."
        )
    return budget


def _lock_key(budget_id: uuid.UUID) -> str:
    return f"kora:purchase-budget-commitment:{budget_id}"


def lock_budget_commitment(
    session: Session, company_id: uuid.UUID, budget_id: uuid.UUID
) -> BudgetCommitment:
    """Budget verrouillé puis relu (réalisé et engagé). Le verrou sérialise deux
    approbations simultanées sur le même budget : la seconde attend le commit de la
    première puis relit un engagé frais (READ COMMITTED, nouvelle requête).

    Verrou consultatif de transaction et non `FOR UPDATE` : `kora_app` n'a pas le droit
    UPDATE sur `expense_budgets` (budgets V07 en ajout seul, révisions additives), et
    ce droit n'est pas élargi pour les achats. Le verrou tombe au commit ou au rollback ;
    une collision de hachage ne ferait que sérialiser deux budgets sans rapport."""
    session.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(_lock_key(budget_id), 0)))
    )
    [commitment] = budget_commitments(session, company_id, budget_id=budget_id)
    return commitment
