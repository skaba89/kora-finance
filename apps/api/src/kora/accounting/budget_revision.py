"""Révision auditée d'un budget de charges (V07d), sans écriture comptable.

Le montant initial n'est jamais modifié : chaque révision ajoute une ligne
numérotée avec son motif. Concurrence optimiste : l'appelant transmet le numéro
de révision qu'il a affiché ; un écart signifie qu'une autre personne a révisé
le budget entre-temps (409). Les révisions d'un même exercice sont sérialisées
par le verrou de l'exercice (même verrou que la création).
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Subquery

from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.budgets import ExpenseBudget, ExpenseBudgetRevision
from kora.models.identity import User
from kora.models.organization import FiscalYear, FiscalYearStatus
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for

MAX_AMOUNT = 2**63 - 1


def current_amounts(company_id: uuid.UUID) -> Subquery:
    """Sous-requête : dernière révision (numéro et montant) de chaque budget."""
    latest = (
        select(
            ExpenseBudgetRevision.budget_id.label("budget_id"),
            func.max(ExpenseBudgetRevision.revision).label("revision"),
        )
        .where(ExpenseBudgetRevision.tenant_id == company_id)
        .group_by(ExpenseBudgetRevision.budget_id)
        .subquery()
    )
    return (
        select(
            ExpenseBudgetRevision.budget_id.label("budget_id"),
            ExpenseBudgetRevision.revision.label("revision"),
            ExpenseBudgetRevision.amount.label("amount"),
        )
        .join(
            latest,
            (latest.c.budget_id == ExpenseBudgetRevision.budget_id)
            & (latest.c.revision == ExpenseBudgetRevision.revision),
        )
        .where(ExpenseBudgetRevision.tenant_id == company_id)
        .subquery()
    )


def revise_budget(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    budget_id: uuid.UUID,
    *,
    amount: int,
    reason: str,
    expected_revision: int,
) -> int:
    """Renvoie le numéro de la nouvelle révision ; commit par l'appelant."""
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_WRITE not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    if type(amount) is not int or not 0 <= amount <= MAX_AMOUNT:
        raise BusinessRuleError("Montant budgétaire invalide.")
    reason = " ".join(reason.split())
    if not 3 <= len(reason) <= 500:
        raise BusinessRuleError("Motif de révision requis (3 à 500 caractères).")
    budget = session.scalar(
        select(ExpenseBudget).where(
            ExpenseBudget.tenant_id == company_id, ExpenseBudget.id == budget_id
        )
    )
    if budget is None:
        raise NotFoundError("Budget introuvable.")
    year = session.scalar(
        select(FiscalYear)
        .where(FiscalYear.tenant_id == company_id, FiscalYear.id == budget.fiscal_year_id)
        .with_for_update()
    )
    if year is None:
        raise NotFoundError("Exercice introuvable.")
    if year.status != FiscalYearStatus.OPEN:
        raise BusinessRuleError("Exercice clôturé : budget non révisable.")
    current = int(
        session.scalar(
            select(func.coalesce(func.max(ExpenseBudgetRevision.revision), 0)).where(
                ExpenseBudgetRevision.tenant_id == company_id,
                ExpenseBudgetRevision.budget_id == budget_id,
            )
        )
        or 0
    )
    if current != expected_revision:
        raise ConflictError("Budget révisé entre-temps ; actualisez avant de réessayer.")
    previous = budget.amount
    if current:
        previous = int(
            session.scalar(
                select(ExpenseBudgetRevision.amount).where(
                    ExpenseBudgetRevision.tenant_id == company_id,
                    ExpenseBudgetRevision.budget_id == budget_id,
                    ExpenseBudgetRevision.revision == current,
                )
            )
            or 0
        )
    revision = current + 1
    with session.begin_nested():
        session.add(
            ExpenseBudgetRevision(
                tenant_id=company_id,
                budget_id=budget_id,
                revision=revision,
                amount=amount,
                reason=reason,
                created_by_user_id=user.id,
            )
        )
        session.flush()
        record_event(
            session,
            action="expense_budget.revised",
            entity_type="expense_budget",
            entity_id=budget_id,
            actor_user_id=user.id,
            payload={"revision": revision, "from": previous, "to": amount, "reason": reason},
        )
    return revision
