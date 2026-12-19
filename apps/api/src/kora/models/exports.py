"""Exports préparés en tâche de fond (lot L16).

Le fichier produit par le worker est chiffré (AES-256-GCM, clé propre à l'objet,
enveloppée par les clés maîtres) et conservé dans le stockage S3 sous
`exports/<dossier>/<tâche>` jusqu'à `expires_at` ; la purge du worker supprime
l'objet puis passe la tâche à l'état « expired ». Le rôle applicatif crée une tâche
et fait évoluer son état : il ne peut ni la supprimer, ni changer sa nature, ses
paramètres ou son demandeur.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, uuid_pk


class ExportJob(Base):
    """Export demandé (balance, grand livre, états…) produit en tâche de fond, fichier chiffré
    et expirant."""

    __tablename__ = "export_jobs"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32))
    file_format: Mapped[str] = mapped_column(String(8))
    fiscal_year_id: Mapped[uuid.UUID]
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    account_id: Mapped[uuid.UUID | None]
    status: Mapped[str] = mapped_column(String(16), server_default=text("'queued'"))
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    ip_address: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[datetime] = created_at_column()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rows: Mapped[int | None] = mapped_column(Integer)
    filename: Mapped[str | None] = mapped_column(String(200))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    storage_key: Mapped[str | None] = mapped_column(String(200))
    wrapped_key: Mapped[bytes | None] = mapped_column(LargeBinary)
    error_detail: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id"],
            ["fiscal_years.tenant_id", "fiscal_years.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "kind IN ('balance', 'grand-livre', 'ecritures', 'etats-financiers', 'tft')",
            name="kind_valid",
        ),
        CheckConstraint("file_format IN ('pdf', 'xlsx')", name="format_valid"),
        CheckConstraint("date_from <= date_to", name="period_valid"),
        CheckConstraint(
            "account_id IS NULL OR kind = 'grand-livre'", name="account_only_for_ledger"
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'expired')",
            name="status_valid",
        ),
        CheckConstraint(
            "(status = 'queued' AND started_at IS NULL AND finished_at IS NULL "
            "AND storage_key IS NULL AND error_detail IS NULL) "
            "OR (status = 'running' AND started_at IS NOT NULL AND finished_at IS NULL "
            "AND storage_key IS NULL AND error_detail IS NULL) "
            "OR (status = 'succeeded' AND finished_at IS NOT NULL AND expires_at IS NOT NULL "
            "AND storage_key IS NOT NULL AND wrapped_key IS NOT NULL AND filename IS NOT NULL "
            "AND size_bytes IS NOT NULL AND rows IS NOT NULL AND error_detail IS NULL) "
            "OR (status = 'failed' AND finished_at IS NOT NULL AND storage_key IS NULL "
            "AND error_detail IS NOT NULL) "
            "OR (status = 'expired' AND finished_at IS NOT NULL AND storage_key IS NULL "
            "AND wrapped_key IS NULL AND error_detail IS NULL)",
            name="status_coherent",
        ),
        CheckConstraint(
            "storage_key IS NULL OR storage_key = 'exports/' || tenant_id::text || '/' || id::text",
            name="storage_key_valid",
        ),
        CheckConstraint("rows IS NULL OR rows >= 0", name="rows_nonnegative"),
        CheckConstraint("size_bytes IS NULL OR size_bytes > 0", name="size_positive"),
        Index("ix_export_jobs_tenant_requester", "tenant_id", "requested_by_user_id", "created_at"),
        Index(
            "ix_export_jobs_tenant_expiry",
            "tenant_id",
            "expires_at",
            postgresql_where=text("status = 'succeeded'"),
        ),
    )
