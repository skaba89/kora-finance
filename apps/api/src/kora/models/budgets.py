"""Budgets annuels de charges, séparés du grand livre."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, uuid_pk


class BudgetDimension(Base):
    """Valeur de dimension budgétaire (catalogue) ; non liée aux expense_budgets."""

    __tablename__ = "budget_dimensions"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(String(32))
    code: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))

    __table_args__ = (
        UniqueConstraint("tenant_id", "kind", "code"),
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint("kind IN ('project', 'department', 'site')", name="kind_known"),
        CheckConstraint("length(trim(code)) > 0", name="code_present"),
        CheckConstraint("length(trim(label)) > 0", name="label_present"),
    )


class ExpenseBudget(Base):
    """Budget de charges d'un compte pour un exercice (montant en unités mineures)."""

    __tablename__ = "expense_budgets"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    fiscal_year_id: Mapped[uuid.UUID]
    account_id: Mapped[uuid.UUID]
    amount: Mapped[int] = mapped_column(BigInteger)

    __table_args__ = (
        UniqueConstraint("tenant_id", "fiscal_year_id", "account_id"),
        UniqueConstraint("tenant_id", "id"),
        # L04 : cible de la clé étrangère des bons de commande (même exercice).
        UniqueConstraint("tenant_id", "fiscal_year_id", "id"),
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


class ExpenseBudgetPhasing(Base):
    """Profil mensuel versionné (V07e) : poids relatifs, un par mois de l'exercice."""

    __tablename__ = "expense_budget_phasings"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    budget_id: Mapped[uuid.UUID]
    version: Mapped[int] = mapped_column(Integer)
    weights: Mapped[list[int]] = mapped_column(ARRAY(BigInteger))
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
        UniqueConstraint("tenant_id", "budget_id", "version"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            "array_ndims(weights) = 1 AND cardinality(weights) BETWEEN 1 AND 24",
            name="weights_shape",
        ),
        CheckConstraint(
            "0 <= ALL(weights) AND 1000000 >= ALL(weights) AND 0 < ANY(weights)",
            name="weights_range",
        ),
    )
