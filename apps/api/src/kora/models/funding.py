"""Dossier de financement (phase 6) : paquet figé, liens de consultation, journal.

- `funding_packs` / `funding_pack_documents` (tenant, RLS) : documents générés une fois,
  chiffrés dans le stockage objet ; un paquet n'est jamais recalculé ni modifié.
- `funding_share_links` (plateforme, sans RLS, comme `invitations`) : un lien est
  résolu sans session ni contexte de dossier ; seule l'empreinte SHA-256 du jeton est
  stockée. Expiration obligatoire, révocation définitive.
- `funding_share_accesses` (tenant, RLS) : une ligne par consultation, en ajout seul.

Les clés étrangères composites `(tenant_id, …)` garantissent, dans la base, qu'un
document, un lien ou un accès ne désigne qu'un objet de son propre dossier.
"""

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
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
)
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, uuid_pk


class FundingDocumentKind(StrEnum):
    SYNTHESE = "synthese"
    ETATS_FINANCIERS = "etats-financiers"
    TFT = "tft"
    BALANCE = "balance"


_KINDS = ", ".join(f"'{kind.value}'" for kind in FundingDocumentKind)


class FundingPack(Base):
    """Dossier de financement figé sur un exercice et une période, partageable avec un
    partenaire financier."""

    __tablename__ = "funding_packs"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    fiscal_year_id: Mapped[uuid.UUID] = mapped_column()
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3))
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id"],
            ["fiscal_years.tenant_id", "fiscal_years.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("date_from <= date_to", name="period_valid"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_valid"),
        Index("ix_funding_packs_tenant_created", "tenant_id", "created_at"),
    )


class FundingPackDocument(Base):
    """Pièce figée d'un dossier de financement, chiffrée dans le stockage objet (clé
    enveloppée, empreinte SHA-256)."""

    __tablename__ = "funding_pack_documents"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    pack_id: Mapped[uuid.UUID] = mapped_column()
    kind: Mapped[str] = mapped_column(String(32))
    filename: Mapped[str] = mapped_column(String(200))
    media_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(200), unique=True)
    wrapped_key: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "pack_id"],
            ["funding_packs.tenant_id", "funding_packs.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("pack_id", "kind"),
        CheckConstraint(f"kind IN ({_KINDS})", name="kind_valid"),
        CheckConstraint("size_bytes > 0", name="size_positive"),
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="sha256_format"),
        Index("ix_funding_pack_documents_tenant_pack", "tenant_id", "pack_id"),
    )


class FundingShareLink(Base):
    """Lien de partage expirable et révocable d'un dossier de financement ; seule l'empreinte
    du jeton est conservée."""

    __tablename__ = "funding_share_links"

    id: Mapped[uuid.UUID] = uuid_pk()
    company_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    pack_id: Mapped[uuid.UUID] = mapped_column()
    recipient: Mapped[str] = mapped_column(String(200))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        UniqueConstraint("company_id", "id"),
        ForeignKeyConstraint(
            ["company_id", "pack_id"],
            ["funding_packs.tenant_id", "funding_packs.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("length(trim(recipient)) > 0", name="recipient_present"),
        CheckConstraint("token_hash ~ '^[0-9a-f]{64}$'", name="token_hash_format"),
        CheckConstraint("expires_at > created_at", name="expiry_after_creation"),
        CheckConstraint(
            "(revoked_at IS NULL) = (revoked_by_user_id IS NULL)", name="revocation_complete"
        ),
        Index("ix_funding_share_links_pack", "pack_id"),
    )


class FundingShareAccess(Base):
    """Consultation tracée d'un lien de partage de dossier de financement (document consulté,
    IP, navigateur)."""

    __tablename__ = "funding_share_accesses"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    link_id: Mapped[uuid.UUID] = mapped_column()
    # NULL : ouverture de la page de consultation ; sinon, document téléchargé.
    document_kind: Mapped[str | None] = mapped_column(String(32))
    ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(200))
    accessed_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "link_id"],
            ["funding_share_links.company_id", "funding_share_links.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            f"document_kind IS NULL OR document_kind IN ({_KINDS})", name="document_kind_valid"
        ),
        Index("ix_funding_share_accesses_tenant_link", "tenant_id", "link_id", "accessed_at"),
    )


__all__ = [
    "FundingDocumentKind",
    "FundingPack",
    "FundingPackDocument",
    "FundingShareAccess",
    "FundingShareLink",
]
