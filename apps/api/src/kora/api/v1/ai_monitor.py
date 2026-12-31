"""Supervision du moteur IA (A12) : disponibilité vue par Kora, pour l'administration.

Donnée plateforme (aucune donnée de dossier) : états des sondes `/readyz` de la
passerelle, pannes notifiées et durées de sonde. Ni URL, ni clé, ni erreur brute.
"""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from kora.ai import monitor
from kora.api.v1.common import TENANT_ERRORS
from kora.auth.deps import CurrentUser, DbSession
from kora.models.common import utcnow

router = APIRouter(tags=["assistant IA"])


class AiEngineWindowOut(BaseModel):
    probes: int = Field(description="Sondes de la période")
    ready: int = Field(description="Sondes où le moteur était prêt")
    availability_pct: float | None = Field(
        description="Part des sondes prêtes, en pourcentage ; null sans sonde"
    )
    latency_median_ms: int | None = Field(description="Durée médiane d'une sonde (ms)")
    latency_max_ms: int | None = Field(description="Durée maximale d'une sonde (ms)")


class AiEngineOutageOut(BaseModel):
    started_at: datetime = Field(description="Bascule « tombé » notifiée")
    ended_at: datetime | None = Field(description="Bascule « rétabli » ; null si en cours")


class AiEngineAvailabilityOut(BaseModel):
    active: bool = Field(description="Supervision active (passerelle configurée, non coupée)")
    interval_seconds: int
    failure_threshold: int = Field(description="Échecs consécutifs avant l'alerte")
    last_probe_at: datetime | None
    last_status: Literal["ready", "not_ready", "unreachable"] | None
    down: bool = Field(description="Une panne notifiée est en cours")
    last_24h: AiEngineWindowOut
    last_7d: AiEngineWindowOut
    outages: list[AiEngineOutageOut] = Field(description="10 dernières pannes, récentes d'abord")


def _window(window: monitor.Window) -> AiEngineWindowOut:
    return AiEngineWindowOut(
        probes=window.probes,
        ready=window.ready,
        availability_pct=window.availability,
        latency_median_ms=window.latency_median_ms,
        latency_max_ms=window.latency_max_ms,
    )


@router.get("/platform/ai-engine/availability", responses=TENANT_ERRORS)
def ai_engine_availability(user: CurrentUser, db: DbSession) -> AiEngineAvailabilityOut:
    """Réservé à l'administration plateforme (double authentification selon réglage)."""
    data = monitor.availability(db, user.id, utcnow())
    return AiEngineAvailabilityOut(
        active=data.active,
        interval_seconds=data.interval_seconds,
        failure_threshold=data.failure_threshold,
        last_probe_at=data.last_probe_at,
        last_status=data.last_status.value if data.last_status else None,
        down=data.down,
        last_24h=_window(data.last_24h),
        last_7d=_window(data.last_7d),
        outages=[
            AiEngineOutageOut(started_at=o.started_at, ended_at=o.ended_at) for o in data.outages
        ],
    )
