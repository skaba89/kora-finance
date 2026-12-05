"""Référentiel des centres analytiques, sans modification du grand livre."""

import uuid

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import uuid_pk


class AnalyticCenter(Base):
    __tablename__ = "analytic_centers"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    code: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(200))

    __table_args__ = (
        UniqueConstraint("tenant_id", "code"),
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint("length(trim(code)) > 0", name="code_present"),
        CheckConstraint("length(trim(label)) > 0", name="label_present"),
    )


class AnalyticAllocation(Base):
    """Ventilation séparée du grand livre, non modifiable par le rôle runtime."""

    __tablename__ = "analytic_allocations"

    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    line_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    center_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    amount: Mapped[int] = mapped_column(BigInteger)

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "line_id"],
            ["journal_lines.tenant_id", "journal_lines.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "center_id"],
            ["analytic_centers.tenant_id", "analytic_centers.id"],
            ondelete="RESTRICT",
        ),
    )
