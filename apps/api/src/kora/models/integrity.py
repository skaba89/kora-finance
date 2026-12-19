"""Historique du contrôle d'intégrité des données (P2-08b).

Chaque passage du contrôle (manuel ou planifié) est conservé en ajout seul : le rôle
applicatif peut lire et insérer, jamais modifier ni supprimer (droits PostgreSQL).
Un passage planifié est unique par exercice et par jour : un balayage doublé est
sans effet.
"""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, uuid_pk


class IntegrityRunOrigin:
    MANUAL = "manual"
    SCHEDULED = "scheduled"


class IntegrityRun(Base):
    """Passage du contrôle d'intégrité d'un exercice (manuel ou hebdomadaire) : résultat
    des six contrôles conservé en ajout seul, avec le lignage de chaque contrôle."""

    __tablename__ = "integrity_runs"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    fiscal_year_id: Mapped[uuid.UUID]
    origin: Mapped[str] = mapped_column(String(16))
    run_date: Mapped[date] = mapped_column(Date)
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    ok: Mapped[bool] = mapped_column(Boolean)
    anomaly_count: Mapped[int] = mapped_column(Integer)
    # [{"check": …, "count": …, "samples": [{"id": …, "detail": …}]}] dans l'ordre des contrôles.
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id"],
            ["fiscal_years.tenant_id", "fiscal_years.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("origin IN ('manual', 'scheduled')", name="origin_valid"),
        CheckConstraint(
            "(origin = 'manual' AND requested_by_user_id IS NOT NULL) "
            "OR (origin = 'scheduled' AND requested_by_user_id IS NULL)",
            name="requester_coherent",
        ),
        CheckConstraint("anomaly_count >= 0", name="anomaly_count_nonnegative"),
        CheckConstraint("ok = (anomaly_count = 0)", name="ok_coherent"),
        Index("ix_integrity_runs_tenant_year", "tenant_id", "fiscal_year_id", "created_at"),
        Index(
            "uq_integrity_runs_scheduled_daily",
            "tenant_id",
            "fiscal_year_id",
            "run_date",
            unique=True,
            postgresql_where=text("origin = 'scheduled'"),
        ),
    )
