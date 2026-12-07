"""Budgets annuels de charges, séparés du grand livre."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, uuid_pk


class ExpenseBudget(Base):
    __tablename__ = "expense_budgets"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    fiscal_year_id: Mapped[uuid.UUID]
    account_id: Mapped[uuid.UUID]
    amount: Mapped[int] = mapped_column(BigInteger)

    __table_args__ = (
        UniqueConstraint("tenant_id", "fiscal_year_id", "account_id"),
        UniqueConstraint("tenant_id", "id"),
        ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id"],
            ["fiscal_years.tenant_id", "fiscal_years.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "account_id"], ["accounts.tenant_id", "accounts.id"], ondelete="RESTRICT"
        ),
        CheckConstraint("amount >= 0", name="amount_nonnegative"),
    )


class ExpenseBudgetRevision(Base):
    """Révision additive (V07d) : le montant courant est celui de la dernière révision."""

    __tablename__ = "expense_budget_revisions"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    budget_id: Mapped[uuid.UUID]
    revision: Mapped[int] = mapped_column(Integer)
    amount: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(String(500))
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "budget_id"],
            ["expense_budgets.tenant_id", "expense_budgets.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "budget_id", "revision"),
        CheckConstraint("revision >= 1", name="revision_positive"),
        CheckConstraint("amount >= 0", name="amount_nonnegative"),
        CheckConstraint("length(btrim(reason)) >= 3", name="reason_present"),
    )
