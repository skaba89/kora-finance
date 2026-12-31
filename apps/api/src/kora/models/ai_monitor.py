"""Supervision du moteur IA (A12) : historique des sondes, donnée plateforme.

Table sans `tenant_id` (donc sans RLS), comme `demo_requests` : elle ne contient
aucune donnée de dossier, seulement l'état de la passerelle IA vu par Kora (prête,
pas prête, injoignable), la durée de la sonde et, sur les lignes de bascule, l'alerte
envoyée. Ni URL, ni clé, ni message d'erreur brut. Purge par Kora au-delà de 30 jours.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import uuid_pk


class ProbeStatus(StrEnum):
    READY = "ready"
    NOT_READY = "not_ready"
    UNREACHABLE = "unreachable"


class ProbeAlert(StrEnum):
    DOWN = "DOWN"
    UP = "UP"


class AiEngineProbe(Base):
    """Une sonde `GET /readyz` de la passerelle IA ; `alert` marque une bascule notifiée."""

    __tablename__ = "ai_engine_probes"

    id: Mapped[uuid.UUID] = uuid_pk()
    probed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16))
    latency_ms: Mapped[int] = mapped_column(Integer)
    alert: Mapped[str | None] = mapped_column(String(8))

    __table_args__ = (
        Index("ix_ai_engine_probes_probed_at", "probed_at"),
        CheckConstraint("status IN ('ready', 'not_ready', 'unreachable')", name="status_valid"),
        CheckConstraint("latency_ms >= 0", name="latency_positive"),
        CheckConstraint("alert IS NULL OR alert IN ('DOWN', 'UP')", name="alert_valid"),
    )
