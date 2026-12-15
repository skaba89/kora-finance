"""Métadonnées des fichiers d'import comptable en attente de traitement."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, updated_at_column, uuid_pk


class ImportBatch(Base):
    """Référence d'un objet chiffré, jamais le contenu du fichier en clair."""

    __tablename__ = "accounting_import_batches"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    format: Mapped[str] = mapped_column(String(8))
    currency: Mapped[str] = mapped_column(String(3))
    delimiter: Mapped[str] = mapped_column(String(4))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(200), unique=True)
    wrapped_key: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = created_at_column()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Rapport de précontrôle persisté : NULL tant qu'aucun précontrôle n'a tourné.
    # `stored_issues` borne la volumétrie ; le total réel reste dans `issue_count`.
    precheck_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    precheck_rows: Mapped[int | None] = mapped_column(BigInteger)
    precheck_entries: Mapped[int | None] = mapped_column(BigInteger)
    precheck_debit: Mapped[int | None] = mapped_column(BigInteger)
    precheck_credit: Mapped[int | None] = mapped_column(BigInteger)
    precheck_valid: Mapped[bool | None] = mapped_column(Boolean)
    precheck_issue_count: Mapped[int | None] = mapped_column(Integer)
    precheck_stored_issues: Mapped[int | None] = mapped_column(Integer)
    # Confirmation humaine : une seule, sous verrou de ligne. Les brouillons générés
    # sont référencés dans `accounting_import_entries` (traçabilité et annulation).
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    confirmed_entries: Mapped[int | None] = mapped_column(BigInteger)

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "sha256", "format", "currency", "delimiter"),
        CheckConstraint(
            "format IN ('csv', 'fec', 'xlsx', 'raw-csv', 'raw-xlsx', 'mapped')",
            name="format_valid",
        ),
        CheckConstraint("currency = 'GNF'", name="currency_valid"),
        CheckConstraint(
            "(format = 'fec' AND delimiter IN ('PIPE', 'TAB')) OR "
            "(format <> 'fec' AND delimiter = 'NONE')",
            name="delimiter_valid",
        ),
        CheckConstraint(
            "size_bytes > 0 AND size_bytes <= CASE WHEN format IN ('xlsx', 'raw-xlsx') "
            "THEN 16777216 ELSE 33554432 END",
            name="size_valid",
        ),
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="sha256_format"),
        CheckConstraint("expires_at > created_at", name="expiry_valid"),
        CheckConstraint(
            "storage_key = 'imports/' || tenant_id::text || '/' || id::text",
            name="storage_key_valid",
        ),
        CheckConstraint("octet_length(wrapped_key) > 0", name="wrapped_key_present"),
        CheckConstraint(
            "(precheck_at IS NULL AND precheck_rows IS NULL AND precheck_entries IS NULL "
            "AND precheck_debit IS NULL AND precheck_credit IS NULL AND precheck_valid IS NULL "
            "AND precheck_issue_count IS NULL AND precheck_stored_issues IS NULL) "
            "OR (precheck_at IS NOT NULL AND precheck_rows IS NOT NULL "
            "AND precheck_entries IS NOT NULL AND precheck_debit IS NOT NULL "
            "AND precheck_credit IS NOT NULL AND precheck_valid IS NOT NULL "
            "AND precheck_issue_count IS NOT NULL AND precheck_stored_issues IS NOT NULL)",
            name="precheck_coherent",
        ),
        CheckConstraint(
            "precheck_issue_count >= 0 AND precheck_stored_issues >= 0 "
            "AND precheck_stored_issues <= precheck_issue_count",
            name="precheck_counts_valid",
        ),
        CheckConstraint(
            "(confirmed_at IS NULL AND confirmed_by_user_id IS NULL AND confirmed_entries IS NULL) "
            "OR (confirmed_at IS NOT NULL AND confirmed_by_user_id IS NOT NULL "
            "AND confirmed_entries IS NOT NULL)",
            name="confirmation_coherent",
        ),
        CheckConstraint(
            "confirmed_entries IS NULL OR confirmed_entries >= 1",
            name="confirmed_entries_valid",
        ),
        Index("ix_accounting_import_batches_tenant_expiry", "tenant_id", "expires_at"),
    )


class ImportBatchIssue(Base):
    """Anomalie persistée d'un rapport de précontrôle, bornée et ordonnée."""

    __tablename__ = "accounting_import_issues"

    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounting_import_batches.id", ondelete="CASCADE"), primary_key=True
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    row_number: Mapped[int] = mapped_column(Integer)
    code: Mapped[str] = mapped_column(String(64))

    __table_args__ = (
        CheckConstraint("seq >= 0", name="seq_valid"),
        CheckConstraint("row_number >= 1", name="row_number_valid"),
        CheckConstraint("octet_length(code) > 0", name="code_present"),
    )


class ImportBatchEntry(Base):
    """Traçabilité d'un batch confirmé : une ligne par brouillon généré.

    Lien purement additif : aucune colonne ni contrainte ajoutée aux écritures.
    La suppression d'un brouillon par son auteur emporte la ligne (CASCADE) —
    l'annulation d'un batch ne visera que les brouillons encore présents. Un
    brouillon ne peut appartenir qu'à un seul batch (unicité dossier + écriture).
    """

    __tablename__ = "accounting_import_entries"

    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounting_import_batches.id", ondelete="CASCADE"), primary_key=True
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    entry_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "entry_id"],
            ["journal_entries.tenant_id", "journal_entries.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("tenant_id", "entry_id"),
    )


class ImportProfile(Base):
    """Correspondance réutilisable d'un dossier. `version` augmente à chaque modification ;
    chaque migration conserve la copie exacte des réglages qu'elle a employés."""

    __tablename__ = "accounting_import_profiles"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(16))
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"), default=1)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    updated_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "name"),
        CheckConstraint("length(trim(name)) > 0", name="name_present"),
        CheckConstraint("kind IN ('journal', 'opening_balance')", name="kind_valid"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("jsonb_typeof(config) = 'object'", name="config_object"),
    )


class ImportMappingRun(Base):
    """Trace durable d'une correspondance appliquée : empreinte du fichier source,
    réglages, totaux et issue. Survit à la purge des fichiers (24 h), d'où l'absence de
    clé étrangère vers les batches."""

    __tablename__ = "accounting_import_mapping_runs"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    source_batch_id: Mapped[uuid.UUID]
    batch_id: Mapped[uuid.UUID]
    kind: Mapped[str] = mapped_column(String(16))
    source_format: Mapped[str] = mapped_column(String(8))
    source_sha256: Mapped[str] = mapped_column(String(64))
    mapped_sha256: Mapped[str] = mapped_column(String(64))
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    config_sha256: Mapped[str] = mapped_column(String(64))
    profile_id: Mapped[uuid.UUID | None]
    profile_version: Mapped[int | None] = mapped_column(Integer)
    source_rows: Mapped[int] = mapped_column(Integer)
    ignored_rows: Mapped[int] = mapped_column(Integer)
    entries: Mapped[int] = mapped_column(Integer)
    debit: Mapped[int] = mapped_column(BigInteger)
    credit: Mapped[int] = mapped_column(BigInteger)
    warnings: Mapped[int] = mapped_column(Integer)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("tenant_id", "source_batch_id"),
        CheckConstraint("kind IN ('journal', 'opening_balance')", name="kind_valid"),
        CheckConstraint("source_format IN ('raw-csv', 'raw-xlsx')", name="source_format_valid"),
        CheckConstraint(
            "source_sha256 ~ '^[0-9a-f]{64}$' AND mapped_sha256 ~ '^[0-9a-f]{64}$' "
            "AND config_sha256 ~ '^[0-9a-f]{64}$'",
            name="sha256_format",
        ),
        CheckConstraint(
            "debit = credit AND debit > 0 AND entries >= 1 AND source_rows >= 1 "
            "AND ignored_rows >= 0 AND warnings >= 0",
            name="totals_valid",
        ),
        CheckConstraint(
            "(profile_id IS NULL) = (profile_version IS NULL)", name="profile_complete"
        ),
        Index("ix_accounting_import_mapping_runs_tenant_batch", "tenant_id", "batch_id"),
        Index("ix_accounting_import_mapping_runs_tenant_source", "tenant_id", "source_sha256"),
    )


class ImportJob(Base):
    """Tâche de fond d'un import (lot L2) : précontrôle, confirmation ou validation en
    masse exécutés par le worker, jamais dans la requête HTTP.

    Une seule tâche active (en file ou en cours) par batch, imposée par un index unique
    partiel. Le rôle applicatif ne peut que créer une tâche et faire évoluer son état :
    aucune suppression (la purge du batch l'emporte par CASCADE). Le résultat ne
    contient que des comptes, jamais le contenu du fichier.
    """

    __tablename__ = "accounting_import_jobs"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    batch_id: Mapped[uuid.UUID]
    kind: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'queued'"))
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    ip_address: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[datetime] = created_at_column()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_detail: Mapped[str | None] = mapped_column(String(500))
    error_samples: Mapped[list[str] | None] = mapped_column(JSONB)

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        ForeignKeyConstraint(
            ["tenant_id", "batch_id"],
            ["accounting_import_batches.tenant_id", "accounting_import_batches.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("kind IN ('precheck', 'confirm', 'post')", name="kind_valid"),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')", name="status_valid"
        ),
        CheckConstraint(
            "(status = 'queued' AND started_at IS NULL AND finished_at IS NULL "
            "AND result IS NULL AND error_detail IS NULL) "
            "OR (status = 'running' AND started_at IS NOT NULL AND finished_at IS NULL "
            "AND result IS NULL AND error_detail IS NULL) "
            "OR (status = 'succeeded' AND finished_at IS NOT NULL AND result IS NOT NULL "
            "AND error_detail IS NULL) "
            "OR (status = 'failed' AND finished_at IS NOT NULL AND result IS NULL "
            "AND error_detail IS NOT NULL)",
            name="status_coherent",
        ),
        CheckConstraint("result IS NULL OR jsonb_typeof(result) = 'object'", name="result_object"),
        CheckConstraint(
            "error_samples IS NULL OR (jsonb_typeof(error_samples) = 'array' "
            "AND jsonb_array_length(error_samples) <= 10)",
            name="error_samples_bounded",
        ),
        Index("ix_accounting_import_jobs_tenant_batch", "tenant_id", "batch_id", "created_at"),
        Index(
            "uq_accounting_import_jobs_active",
            "tenant_id",
            "batch_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )
