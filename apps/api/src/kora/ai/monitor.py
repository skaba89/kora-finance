"""Supervision du moteur IA par Kora (A12).

Le planificateur enfile `probe_ai_engine` toutes les `KORA_AI_MONITOR_INTERVAL_SECONDS`.
Chaque passage :

1. sonde `GET {passerelle}/readyz` (même sonde que l'état des agents, aucune clé
   envoyée, aucune redirection suivie, 3 s au plus) et mesure sa durée ;
2. enregistre la sonde dans `ai_engine_probes` (donnée plateforme, sans URL ni erreur
   brute) ;
3. décide une bascule : le moteur est déclaré **tombé** après
   `KORA_AI_MONITOR_FAILURE_THRESHOLD` échecs consécutifs, **rétabli** à la première
   sonde prête qui suit ; une seule alerte par bascule (verrou consultatif : deux
   passages simultanés n'écrivent pas deux fois) ;
4. purge l'historique au-delà de 30 jours, par lots bornés.

Les e-mails d'alerte vont aux administrateurs plateforme actifs, par l'outbox durable
(écrite dans la même transaction que la ligne de bascule).
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, delete, func, select, text
from sqlalchemy.orm import Session

from kora.ai.agents.status import probe_gateway
from kora.core.config import get_settings
from kora.email import outbox, templates
from kora.email.sender import OutgoingEmail, SerializedEmail
from kora.models.ai_monitor import AiEngineProbe, ProbeAlert, ProbeStatus
from kora.models.identity import User
from kora.tenancy.module_config import require_platform_admin

RETENTION = timedelta(days=30)
PURGE_BATCH = 5_000
MAX_OUTAGES = 10
_STATUS_LABELS: dict[str, dict[ProbeStatus, str]] = {
    "fr": {
        ProbeStatus.READY: "prêt",
        ProbeStatus.NOT_READY: "pas prêt",
        ProbeStatus.UNREACHABLE: "injoignable",
    },
    "en": {
        ProbeStatus.READY: "ready",
        ProbeStatus.NOT_READY: "not ready",
        ProbeStatus.UNREACHABLE: "unreachable",
    },
}
# Clé du verrou consultatif de transaction qui sérialise les décisions de bascule.
_LOCK_KEY = 0x4B0A12


@dataclass(frozen=True, slots=True)
class ProbeResult:
    status: ProbeStatus
    latency_ms: int


Prober = Callable[[str], str]


def probe(base_url: str, prober: Prober = probe_gateway) -> ProbeResult:
    """Sonde chronométrée ; l'état « pas applicable » n'existe pas ici (URL exigée)."""
    started = time.monotonic()
    state = prober(base_url)
    elapsed = max(0, round((time.monotonic() - started) * 1000))
    known = {s.value for s in ProbeStatus}
    status = ProbeStatus(state) if state in known else ProbeStatus.UNREACHABLE
    return ProbeResult(status=status, latency_ms=elapsed)


def decide(
    recent: list[ProbeStatus], last_alert: ProbeAlert | None, threshold: int
) -> ProbeAlert | None:
    """Bascule à notifier, d'après les sondes récentes (la plus récente en premier, y
    compris celle du passage) et la dernière alerte envoyée.

    - pas d'alerte en cours (ou dernière = UP) : DOWN si les `threshold` dernières
      sondes ont toutes échoué ;
    - alerte DOWN en cours : UP dès que la sonde du passage est prête.
    """
    if not recent:
        return None
    if last_alert is ProbeAlert.DOWN:
        return ProbeAlert.UP if recent[0] is ProbeStatus.READY else None
    window = recent[:threshold]
    if len(window) == threshold and all(s is not ProbeStatus.READY for s in window):
        return ProbeAlert.DOWN
    return None


def _platform_admins(session: Session) -> list[User]:
    return list(
        session.scalars(
            select(User).where(User.is_active, User.is_platform_admin).order_by(User.email)
        )
    )


def alert_emails(
    session: Session, alert: ProbeAlert, *, at: datetime, status: ProbeStatus, threshold: int
) -> list[OutgoingEmail]:
    settings = get_settings()
    name = "ai_engine_down" if alert is ProbeAlert.DOWN else "ai_engine_up"
    when = at.strftime("%Y-%m-%d %H:%M UTC")
    emails = []
    for user in _platform_admins(session):
        locale: templates.Locale = "en" if user.locale.startswith("en") else "fr"
        emails.append(
            templates.render(
                name,
                locale,
                to=user.email,
                url=f"{settings.web_public_url}/administration/moteur-ia",
                name=user.full_name,
                at=when,
                status=_STATUS_LABELS[locale][status],
                threshold=threshold,
            )
        )
    return emails


def run(session: Session, now: datetime, prober: Prober = probe_gateway) -> list[SerializedEmail]:
    """Un passage de supervision ; renvoie les messages (avec leur `outbox_id`) à enfiler
    après le commit, fait par l'appelant. Ne fait rien si la supervision est inactive."""
    settings = get_settings()
    if not settings.ai_monitor_active:
        return []
    result = probe(settings.ai_gateway_url, prober)
    session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
    threshold = settings.ai_monitor_failure_threshold
    previous = [
        ProbeStatus(s)
        for s in session.scalars(
            select(AiEngineProbe.status)
            .order_by(AiEngineProbe.probed_at.desc())
            .limit(max(threshold - 1, 0))
        )
    ]
    last = session.scalar(
        select(AiEngineProbe.alert)
        .where(AiEngineProbe.alert.is_not(None))
        .order_by(AiEngineProbe.probed_at.desc())
        .limit(1)
    )
    alert = decide([result.status, *previous], ProbeAlert(last) if last else None, threshold)
    session.add(
        AiEngineProbe(
            probed_at=now,
            status=result.status.value,
            latency_ms=result.latency_ms,
            alert=alert.value if alert else None,
        )
    )
    queued: list[SerializedEmail] = []
    if alert is not None:
        for email in alert_emails(
            session, alert, at=now, status=result.status, threshold=threshold
        ):
            row = outbox.record_pending(session, email.to_dict())
            queued.append(cast(SerializedEmail, {**email.to_dict(), "outbox_id": str(row.id)}))
    purge(session, now)
    return queued


def purge(session: Session, now: datetime) -> int:
    """Supprime au plus `PURGE_BATCH` sondes plus vieilles que la rétention."""
    old = (
        select(AiEngineProbe.id)
        .where(AiEngineProbe.probed_at < now - RETENTION)
        .order_by(AiEngineProbe.probed_at)
        .limit(PURGE_BATCH)
        .scalar_subquery()
    )
    result = cast(
        "CursorResult[Any]",
        session.execute(delete(AiEngineProbe).where(AiEngineProbe.id.in_(old))),
    )
    return result.rowcount or 0


# --- Lecture pour l'écran d'administration -------------------------------------------


@dataclass(frozen=True, slots=True)
class Outage:
    started_at: datetime
    ended_at: datetime | None


@dataclass(frozen=True, slots=True)
class Window:
    probes: int
    ready: int
    latency_median_ms: int | None
    latency_max_ms: int | None

    @property
    def availability(self) -> float | None:
        """Part des sondes prêtes (0–100), None sans aucune sonde."""
        return None if self.probes == 0 else round(100 * self.ready / self.probes, 2)


@dataclass(frozen=True, slots=True)
class Availability:
    active: bool
    interval_seconds: int
    failure_threshold: int
    last_probe_at: datetime | None
    last_status: ProbeStatus | None
    down: bool
    last_24h: Window
    last_7d: Window
    outages: list[Outage]


def _window(session: Session, since: datetime) -> Window:
    row = session.execute(
        select(
            func.count(AiEngineProbe.id),
            func.count(AiEngineProbe.id).filter(AiEngineProbe.status == ProbeStatus.READY.value),
            func.percentile_cont(0.5).within_group(AiEngineProbe.latency_ms),
            func.max(AiEngineProbe.latency_ms),
        ).where(AiEngineProbe.probed_at >= since)
    ).one()
    probes, ready, median, worst = row
    return Window(
        probes=int(probes),
        ready=int(ready),
        latency_median_ms=None if median is None else round(float(median)),
        latency_max_ms=None if worst is None else int(worst),
    )


def outages(alerts: list[tuple[datetime, str]]) -> list[Outage]:
    """Pannes notifiées, les plus récentes d'abord, d'après les bascules (ordre
    chronologique en entrée). Une panne sans retour reste ouverte."""
    found: list[Outage] = []
    start: datetime | None = None
    for at, alert in alerts:
        if alert == ProbeAlert.DOWN.value and start is None:
            start = at
        elif alert == ProbeAlert.UP.value and start is not None:
            found.append(Outage(started_at=start, ended_at=at))
            start = None
    if start is not None:
        found.append(Outage(started_at=start, ended_at=None))
    return list(reversed(found))[:MAX_OUTAGES]


def availability(session: Session, actor_id: uuid.UUID, now: datetime) -> Availability:
    """Tableau de disponibilité, réservé à l'administration plateforme (MFA selon
    réglage, vérifiée en base par `require_platform_admin`)."""
    require_platform_admin(session, actor_id)
    settings = get_settings()
    last = session.execute(
        select(AiEngineProbe.probed_at, AiEngineProbe.status)
        .order_by(AiEngineProbe.probed_at.desc())
        .limit(1)
    ).first()
    alerts = [
        (at, str(alert))
        for at, alert in session.execute(
            select(AiEngineProbe.probed_at, AiEngineProbe.alert)
            .where(AiEngineProbe.alert.is_not(None))
            .order_by(AiEngineProbe.probed_at)
        )
    ]
    found = outages(alerts)
    return Availability(
        active=settings.ai_monitor_active,
        interval_seconds=settings.ai_monitor_interval_seconds,
        failure_threshold=settings.ai_monitor_failure_threshold,
        last_probe_at=last[0] if last else None,
        last_status=ProbeStatus(last[1]) if last else None,
        down=bool(found) and found[0].ended_at is None,
        last_24h=_window(session, now - timedelta(hours=24)),
        last_7d=_window(session, now - timedelta(days=7)),
        outages=found,
    )
