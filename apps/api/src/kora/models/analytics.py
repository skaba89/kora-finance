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
    """Centre analytique du dossier, cible des ventilations de charges et de produits."""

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
    """Part d'une correction analytique attribuée à un centre (montant en unités mineures)."""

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


def _axis_fk() -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", "axis_id"],
        ["analytic_axes.tenant_id", "analytic_axes.id"],
        ondelete="RESTRICT",
    )


def _same_axis_fk(column: str, table: str) -> ForeignKeyConstraint:
    """La ressource référencée appartient au même dossier et au même axe."""
    return ForeignKeyConstraint(
        ["tenant_id", "axis_id", column],
        [f"{table}.tenant_id", f"{table}.axis_id", f"{table}.id"],
        ondelete="RESTRICT",
    )


class AnalyticAxisValue(Base):
    """Valeur d'un axe (PROJET → P1, P2…) ; code normalisé, unique dans l'axe."""

    __tablename__ = "analytic_axis_values"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    axis_id: Mapped[uuid.UUID]
    code: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(200))

    __table_args__ = (
        _axis_fk(),
        UniqueConstraint("tenant_id", "axis_id", "code"),
        UniqueConstraint("tenant_id", "axis_id", "id"),
        CheckConstraint("length(trim(code)) > 0", name="code_present"),
        CheckConstraint("length(trim(label)) > 0", name="label_present"),
    )


class AnalyticAxisTemplate(Base):
    """Modèle de ventilation réutilisable d'un axe (poids par valeur)."""

    __tablename__ = "analytic_axis_templates"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    axis_id: Mapped[uuid.UUID]
    name: Mapped[str] = mapped_column(String(120))
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        _axis_fk(),
        UniqueConstraint("tenant_id", "axis_id", "name"),
        UniqueConstraint("tenant_id", "axis_id", "id"),
        CheckConstraint("length(trim(name)) > 0", name="name_present"),
    )


class AnalyticAxisTemplateWeight(Base):
    """Poids d'une valeur d'axe dans un modèle de ventilation analytique."""

    __tablename__ = "analytic_axis_template_weights"

    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    axis_id: Mapped[uuid.UUID]
    template_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    value_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    weight: Mapped[int] = mapped_column(Integer)

    __table_args__ = (
        _same_axis_fk("template_id", "analytic_axis_templates"),
        _same_axis_fk("value_id", "analytic_axis_values"),
        CheckConstraint("weight BETWEEN 1 AND 1000000", name="weight_range"),
    )


class AnalyticAxisAllocation(Base):
    """Version de la ventilation d'une ligne sur un axe (1 = initiale, sans motif).

    Ajout seul : la version courante est la plus élevée. La réconciliation des parts
    avec le montant de la ligne est imposée par un déclencheur différé (0054)."""

    __tablename__ = "analytic_axis_allocations"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    axis_id: Mapped[uuid.UUID]
    line_id: Mapped[uuid.UUID]
    version: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(String(500))
    template_id: Mapped[uuid.UUID | None]
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        _axis_fk(),
        _same_axis_fk("template_id", "analytic_axis_templates"),
        ForeignKeyConstraint(
            ["tenant_id", "line_id"],
            ["journal_lines.tenant_id", "journal_lines.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "axis_id", "line_id", "version"),
        UniqueConstraint("tenant_id", "axis_id", "id"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            "(version = 1 AND reason IS NULL) OR "
            "(version > 1 AND reason IS NOT NULL AND length(btrim(reason)) >= 3)",
            name="reason_for_corrections",
        ),
    )


class AnalyticAxisShare(Base):
    """Part d'une ventilation analytique attribuée à une valeur d'axe (poids et montant en
    unités mineures)."""

    __tablename__ = "analytic_axis_shares"

    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    axis_id: Mapped[uuid.UUID]
    allocation_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    value_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    weight: Mapped[int] = mapped_column(Integer)
    amount: Mapped[int] = mapped_column(BigInteger)

    __table_args__ = (
        _same_axis_fk("allocation_id", "analytic_axis_allocations"),
        _same_axis_fk("value_id", "analytic_axis_values"),
        CheckConstraint("weight BETWEEN 1 AND 1000000", name="weight_range"),
    )
