"""File de sortie durable des emails (outbox, KF-22 / HYG-1).

Chaque message sortant est enregistré sérialisé (même forme JSON que la file
Dramatiq) AVANT l'enfilage : une indisponibilité de Redis ou la mort du worker
entre le commit et l'enfilage ne perd plus la notification — le balayage
périodique retrouve les lignes `pending` et les re-enfile. La table est en
ajout seul pour le rôle applicatif : DELETE/TRUNCATE refusés par privilèges.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base


class OutboxStatus:
    """États d'une ligne d'outbox : à enfiler, confirmée envoyée, lettre morte."""

    PENDING = "pending"
    DISPATCHED = "dispatched"
    DEAD = "dead"


class EmailOutbox(Base):
    """File d'envoi des emails préparés par l'API et distribués par le worker, avec réessais
    tracés."""

    __tablename__ = "email_outbox"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Même forme sérialisée que la file Dramatiq (SerializedEmail) : l'outbox
    # est un doublon durable du message, ré-enfilable tel quel.
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16))
    attempts: Mapped[int] = mapped_column(Integer)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("status IN ('pending', 'dispatched', 'dead')", name="status_valid"),
        Index("ix_email_outbox_status_created", "status", "created_at"),
    )
