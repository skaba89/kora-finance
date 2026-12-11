"""Référentiel des centres et axes analytiques, sans modification du grand livre."""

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
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, uuid_pk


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


class AnalyticAxis(Base):
    """Catalogue d'axes (identité) ; aucune ventilation stockée ici (pas de double comptage)."""

    __tablename__ = "analytic_axes"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    code: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))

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


class AnalyticAllocationCorrection(Base):
    """Version motivée de la ventilation d'une ligne (V08d) ; l'initiale reste intacte."""

    __tablename__ = "analytic_allocation_corrections"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    line_id: Mapped[uuid.UUID]
    version: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(500))
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "line_id"],
            ["journal_lines.tenant_id", "journal_lines.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "line_id", "version"),
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("length(btrim(reason)) >= 3", name="reason_present"),
    )


class AnalyticCorrectionShare(Base):
    __tablename__ = "analytic_correction_shares"

    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    correction_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    center_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    amount: Mapped[int] = mapped_column(BigInteger)

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "correction_id"],
            ["analytic_allocation_corrections.tenant_id", "analytic_allocation_corrections.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "center_id"],
            ["analytic_centers.tenant_id", "analytic_centers.id"],
            ondelete="RESTRICT",
        ),
    )
