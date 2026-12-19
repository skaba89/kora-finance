"""Registre des salariés et lots de paie en SIMULATION (P17).

Données sensibles : chaque table est sous RLS, les bulletins figent leurs montants
et les règles utilisées. L'immuabilité d'un lot arrêté et l'absence de chevauchement
des contrats sont garanties par PostgreSQL (migration 0056).
"""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, updated_at_column, uuid_pk


class PayrollEmployee(Base):
    """Salarié du dossier pour la paie : matricule, poste, catégorie, numéro CNSS, dates
    d'entrée et de sortie."""

    __tablename__ = "payroll_employees"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    matricule: Mapped[str] = mapped_column(String(32))
    full_name: Mapped[str] = mapped_column(String(200))
    job_title: Mapped[str | None] = mapped_column(String(120))
    department: Mapped[str | None] = mapped_column(String(120))
    category: Mapped[str | None] = mapped_column(String(120))
    cnss_number: Mapped[str | None] = mapped_column(String(40))
    hired_on: Mapped[date] = mapped_column(Date)
    left_on: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "matricule"),
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint("matricule ~ '^[A-Z0-9][A-Z0-9._/-]{0,31}$'", name="matricule_valid"),
        CheckConstraint("length(btrim(full_name)) > 0", name="full_name_present"),
        CheckConstraint("left_on IS NULL OR left_on >= hired_on", name="dates_ordered"),
    )


class PayrollContract(Base):
    """Contrat daté ; seule la date de fin peut évoluer (déclencheur PostgreSQL)."""

    __tablename__ = "payroll_contracts"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    employee_id: Mapped[uuid.UUID]
    kind: Mapped[str] = mapped_column(String(16))
    base_salary: Mapped[int] = mapped_column(BigInteger)
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "employee_id"],
            ["payroll_employees.tenant_id", "payroll_employees.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id"),
        # Cible de la clé étrangère des bulletins : contrat ET salarié concordants.
        UniqueConstraint("tenant_id", "employee_id", "id"),
        CheckConstraint("kind IN ('CDI', 'CDD', 'STAGE', 'AUTRE')", name="kind_known"),
        CheckConstraint("base_salary > 0", name="base_salary_positive"),
        CheckConstraint("ends_on IS NULL OR ends_on >= starts_on", name="dates_ordered"),
        # Non-chevauchement : contrainte d'exclusion posée par la migration 0056.
    )


class PayrollRun(Base):
    """Lot mensuel : DRAFT (recalculable) → FINALIZED (immuable) → CANCELLED (motivé)."""

    __tablename__ = "payroll_runs"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    period: Mapped[date] = mapped_column(Date)  # premier jour du mois
    status: Mapped[str] = mapped_column(String(16), server_default="DRAFT", default="DRAFT")
    revision: Mapped[int] = mapped_column(server_default="1", default=1)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at_column()
    finalized_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        Index(
            "uq_payroll_runs_active_period",
            "tenant_id",
            "period",
            unique=True,
            postgresql_where=text("status <> 'CANCELLED'"),
        ),
        CheckConstraint("status IN ('DRAFT', 'FINALIZED', 'CANCELLED')", name="status_known"),
        CheckConstraint("extract(day FROM period) = 1", name="period_first_day"),
        CheckConstraint("revision >= 1", name="revision_positive"),
        CheckConstraint(
            "(finalized_at IS NULL) = (finalized_by_user_id IS NULL) "
            "AND (status <> 'FINALIZED' OR finalized_at IS NOT NULL) "
            "AND (status <> 'DRAFT' OR finalized_at IS NULL)",
            name="finalized_consistent",
        ),
        CheckConstraint(
            "CASE WHEN status = 'CANCELLED' THEN cancelled_at IS NOT NULL "
            "AND cancelled_by_user_id IS NOT NULL AND cancel_reason IS NOT NULL "
            "AND length(btrim(cancel_reason)) >= 3 "
            "ELSE cancelled_at IS NULL AND cancelled_by_user_id IS NULL "
            "AND cancel_reason IS NULL END",
            name="cancelled_consistent",
        ),
    )


class PayrollSlip(Base):
    """Bulletin simulé : identité, contrat, montants et règles figés dans le lot."""

    __tablename__ = "payroll_slips"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    run_id: Mapped[uuid.UUID]
    employee_id: Mapped[uuid.UUID]
    contract_id: Mapped[uuid.UUID]
    matricule: Mapped[str] = mapped_column(String(32))
    full_name: Mapped[str] = mapped_column(String(200))
    job_title: Mapped[str | None] = mapped_column(String(120))
    department: Mapped[str | None] = mapped_column(String(120))
    category: Mapped[str | None] = mapped_column(String(120))
    cnss_number: Mapped[str | None] = mapped_column(String(40))
    contract_kind: Mapped[str] = mapped_column(String(16))
    base_salary: Mapped[int] = mapped_column(BigInteger)
    gains: Mapped[int] = mapped_column(BigInteger)
    absences: Mapped[int] = mapped_column(BigInteger)
    gross: Mapped[int] = mapped_column(BigInteger)
    cnss_base: Mapped[int] = mapped_column(BigInteger)
    cnss_employee: Mapped[int] = mapped_column(BigInteger)
    cnss_employer: Mapped[int] = mapped_column(BigInteger)
    rts_base: Mapped[int] = mapped_column(BigInteger)
    rts: Mapped[int] = mapped_column(BigInteger)
    vf: Mapped[int] = mapped_column(BigInteger)
    net: Mapped[int] = mapped_column(BigInteger)
    advances: Mapped[int] = mapped_column(BigInteger)
    other_deductions: Mapped[int] = mapped_column(BigInteger)
    net_payable: Mapped[int] = mapped_column(BigInteger)
    employer_cost: Mapped[int] = mapped_column(BigInteger)
    rules: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    warnings: Mapped[list[str]] = mapped_column(JSONB)

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "run_id"],
            ["payroll_runs.tenant_id", "payroll_runs.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "employee_id", "contract_id"],
            [
                "payroll_contracts.tenant_id",
                "payroll_contracts.employee_id",
                "payroll_contracts.id",
            ],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "run_id", "employee_id"),
        CheckConstraint(
            "base_salary > 0 AND least(gains, absences, gross, cnss_base, cnss_employee, "
            "cnss_employer, rts_base, rts, vf, net, advances, other_deductions, net_payable, "
            "employer_cost) >= 0",
            name="amounts_positive",
        ),
        CheckConstraint("gross = base_salary + gains - absences", name="gross_reconciled"),
        CheckConstraint("net = gross - cnss_employee - rts", name="net_reconciled"),
        CheckConstraint(
            "net_payable = net - advances - other_deductions", name="net_payable_reconciled"
        ),
        CheckConstraint("employer_cost = gross + cnss_employer + vf", name="cost_reconciled"),
        CheckConstraint(
            "jsonb_typeof(rules) = 'array' AND jsonb_array_length(rules) > 0",
            name="rules_present",
        ),
    )


class PayrollItem(Base):
    """Élément variable saisi en montant (aucun taux, aucune exonération supposée)."""

    __tablename__ = "payroll_items"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    slip_id: Mapped[uuid.UUID]
    kind: Mapped[str] = mapped_column(String(24))
    label: Mapped[str] = mapped_column(String(200))
    amount: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "slip_id"],
            ["payroll_slips.tenant_id", "payroll_slips.id"],
            ondelete="RESTRICT",
        ),
        Index("ix_payroll_items_tenant_id_slip_id", "tenant_id", "slip_id"),
        CheckConstraint(
            "kind IN ('PRIME', 'INDEMNITE', 'HEURES_SUPPLEMENTAIRES', 'ABSENCE', 'AVANCE', "
            "'AUTRE_RETENUE')",
            name="kind_known",
        ),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("length(btrim(label)) > 0", name="label_present"),
    )
