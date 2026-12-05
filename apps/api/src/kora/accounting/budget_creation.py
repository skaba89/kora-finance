"""Création auditée de budgets annuels de charges, sans écriture comptable."""

import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.accounting import Account
from kora.models.budgets import ExpenseBudget
from kora.models.identity import User
from kora.models.organization import FiscalYear, FiscalYearStatus
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


def create_budget(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    *,
    fiscal_year_id: uuid.UUID,
    account_id: uuid.UUID,
    amount: int,
) -> uuid.UUID:
    role = resolve_role(session, user, company_id)
    if role is None:
        raise NotFoundError("Dossier introuvable.")
    if not user.is_active or Permission.ENTRIES_WRITE not in permissions_for(role):
        raise ForbiddenError("Votre rôle ne permet pas cette action.")
    bind_tenant(session, company_id)
    if type(amount) is not int or not 0 <= amount <= 2**63 - 1:
        raise BusinessRuleError("Montant budgétaire invalide.")
    year = session.scalar(
        select(FiscalYear)
        .where(FiscalYear.tenant_id == company_id, FiscalYear.id == fiscal_year_id)
        .with_for_update()
    )
    if year is None:
        raise NotFoundError("Exercice introuvable.")
    if year.status != FiscalYearStatus.OPEN:
        raise BusinessRuleError("Exercice clôturé.")
    account = session.scalar(
        select(Account).where(Account.tenant_id == company_id, Account.id == account_id)
    )
    if account is None:
        raise NotFoundError("Compte introuvable.")
    if not account.is_active or not account.number.startswith("6"):
        raise BusinessRuleError("Compte de charges actif requis.")
    with session.begin_nested():
        budget_id = session.scalar(
            insert(ExpenseBudget)
            .values(
                tenant_id=company_id,
                fiscal_year_id=fiscal_year_id,
                account_id=account_id,
                amount=amount,
            )
            .on_conflict_do_nothing(index_elements=["tenant_id", "fiscal_year_id", "account_id"])
            .returning(ExpenseBudget.id)
        )
        if budget_id is None:
            raise ConflictError("Un budget existe déjà pour ce compte et cet exercice.")
        if not isinstance(budget_id, uuid.UUID):
            raise RuntimeError("Identifiant budgétaire invalide.")
        record_event(
            session,
            action="expense_budget.created",
            entity_type="expense_budget",
            entity_id=budget_id,
            actor_user_id=user.id,
            payload={
                "fiscal_year_id": str(fiscal_year_id),
                "account_id": str(account_id),
                "amount": amount,
            },
        )
    return budget_id
