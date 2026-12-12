"""Assistant IA, lot 7A : lecture assistée des pièces justificatives (table tenant, RLS).

Une lecture = le texte reconnu d'une pièce par la passerelle IA DSIG (OCR local) et
des **suggestions** (dates, montants entiers, préfixes de comptes) extraites de ce
texte. Elle n'est jamais appliquée automatiquement : aucune écriture n'est créée
ni modifiée par ce module.
Une seule lecture par pièce ; une lecture échouée peut être redemandée.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, updated_at_column, uuid_pk


class ReadingStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class AttachmentReading(Base):
    __tablename__ = "attachment_readings"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    attachment_id: Mapped[uuid.UUID]
    status: Mapped[str] = mapped_column(String(16))
    # Texte reconnu, borné par KORA_AI_READING_MAX_CHARS (text_truncated l'indique).
    text: Mapped[str | None] = mapped_column(Text)
    text_truncated: Mapped[bool] = mapped_column(default=False)
    pages: Mapped[int | None] = mapped_column(Integer)
    # Confiance moyenne de l'OCR en pourcentage entier (absente pour un PDF texte).
    confidence_pct: Mapped[int | None] = mapped_column(Integer)
    # {"dates": […], "amounts": […], "accounts": ["41", …]} : chaînes, jamais de flottant.
    suggestions: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(64))
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        # Une lecture par pièce (réessai = remise à « pending » de la même ligne).
        UniqueConstraint("tenant_id", "attachment_id"),
        # La pièce appartient au même dossier : pas de lecture croisée possible.
        ForeignKeyConstraint(
            ["tenant_id", "attachment_id"],
            ["attachments.tenant_id", "attachments.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("status IN ('pending', 'succeeded', 'failed')", name="status_valid"),
        CheckConstraint(
            "confidence_pct IS NULL OR confidence_pct BETWEEN 0 AND 100",
            name="confidence_range",
        ),
        CheckConstraint("pages IS NULL OR pages >= 0", name="pages_positive"),
        CheckConstraint("(status = 'failed') = (error_code IS NOT NULL)", name="error_iff_failed"),
    )
