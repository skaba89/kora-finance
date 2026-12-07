"""Saisonnalité auditée d'un budget de charges (V07e), sans écriture comptable.

Le profil est une liste de poids relatifs, un par mois de l'exercice. Le budget
courant est réparti par plus forts restes (total exact, unité près). Chaque
modification ajoute une version ; concurrence optimiste sur la version affichée.
Sans profil, la répartition est linéaire en jours (comportement V07d inchangé).
"""

import uuid
from collections.abc import Iterable, Sequence
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.accounting.analytic_allocation import allocate_amount
from kora.accounting.budget_pacing import exercise_months, prorata_budget
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.budgets import ExpenseBudget, ExpenseBudgetPhasing
from kora.models.identity import User
from kora.models.organization import FiscalYear, FiscalYearStatus
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for

MAX_WEIGHT = 1_000_000


def month_spans(start: date, end: date) -> tuple[tuple[date, date], ...]:
    """Bornes incluses de chaque mois de l'exercice, coupées à l'exercice."""
    spans: list[tuple[date, date]] = []
    cursor = start
    while cursor <= end:
        following = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
        spans.append((cursor, min(end, following - timedelta(days=1))))
        cursor = following
    return tuple(spans)


def monthly_budgets(
    amount: int, weights: Sequence[int] | None, *, start: date, end: date
) -> tuple[int, ...]:
    """Budget de chaque mois : profil saisonnier, sinon linéaire en jours."""
    spans = month_spans(start, end)
    if weights is None:
        weights = [(last - first).days + 1 for first, last in spans]
    if len(weights) != len(spans):
        raise ValueError("Profil incompatible avec l'exercice.")
    return allocate_amount(amount, weights)


def phased_prorata(
    amount: int, weights: Sequence[int] | None, *, start: date, end: date, as_of: date
) -> int:
    """Budget consommable à `as_of` inclus : mois échus, puis prorata du mois en cours.

    Sans profil : prorata linéaire en jours de V07d, à l'identique."""
    if weights is None:
        return prorata_budget(amount, start=start, end=end, as_of=as_of)
    total = 0
    for (first, last), share in zip(
        month_spans(start, end), monthly_budgets(amount, weights, start=start, end=end), strict=True
    ):
        if as_of >= last:
            total += share
        elif as_of >= first:
            total += share * ((as_of - first).days + 1) // ((last - first).days + 1)
    return total


def current_phasings(
    session: Session, company_id: uuid.UUID, budget_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, tuple[int, tuple[int, ...]]]:
    """Dernière version (numéro, poids) des profils des budgets donnés."""
    ids = list(budget_ids)
    if not ids:
        return {}
    latest = (
        select(
            ExpenseBudgetPhasing.budget_id.label("budget_id"),
            func.max(ExpenseBudgetPhasing.version).label("version"),
        )
        .where(
            ExpenseBudgetPhasing.tenant_id == company_id,
            ExpenseBudgetPhasing.budget_id.in_(ids),
        )
        .group_by(ExpenseBudgetPhasing.budget_id)
        .subquery()
    )
    rows = session.execute(
        select(
            ExpenseBudgetPhasing.budget_id,
            ExpenseBudgetPhasing.version,
            ExpenseBudgetPhasing.weights,
        )
        .join(
            latest,
            (latest.c.budget_id == ExpenseBudgetPhasing.budget_id)
            & (latest.c.version == ExpenseBudgetPhasing.version),
        )
        .where(ExpenseBudgetPhasing.tenant_id == company_id)
    )
    return {
        budget_id: (int(version), tuple(int(w) for w in weights))
        for budget_id, version, weights in rows
    }


def set_phasing(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    budget_id: uuid.UUID,
    *,
    weights: Sequence[int],
    expected_version: int,
) -> int:
    """Renvoie le numéro de la nouvelle version ; commit par l'appelant."""
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_WRITE not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    if any(type(w) is not int or not 0 <= w <= MAX_WEIGHT for w in weights) or not any(weights):
        raise BusinessRuleError("Poids mensuels invalides (entiers de 0 à 1 000 000, un non nul).")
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
        raise BusinessRuleError("Exercice clôturé : budget non modifiable.")
    months = exercise_months(year.start_date, year.end_date)
    if len(weights) != len(months):
        raise BusinessRuleError(f"Un poids par mois de l'exercice est requis ({len(months)}).")
    current = int(
        session.scalar(
            select(func.coalesce(func.max(ExpenseBudgetPhasing.version), 0)).where(
                ExpenseBudgetPhasing.tenant_id == company_id,
                ExpenseBudgetPhasing.budget_id == budget_id,
            )
        )
        or 0
    )
    if current != expected_version:
        raise ConflictError("Profil modifié entre-temps ; actualisez avant de réessayer.")
    version = current + 1
    with session.begin_nested():
        session.add(
            ExpenseBudgetPhasing(
                tenant_id=company_id,
                budget_id=budget_id,
                version=version,
                weights=list(weights),
                created_by_user_id=user.id,
            )
        )
        session.flush()
        record_event(
            session,
            action="expense_budget.phased",
            entity_type="expense_budget",
            entity_id=budget_id,
            actor_user_id=user.id,
            payload={"version": version, "weights": list(weights)},
        )
    return version
