"""Planificateur des relances automatiques (Phase B, lot 2).

Lancement : `python -m kora.worker.scheduler` (service compose `scheduler`).

Boucle d'horloge minimale : toutes les `KORA_REMINDER_SCAN_INTERVAL_SECONDS`
(secondes, 3 600 par défaut), le planificateur enfile le balayage
`scan_automatic_reminders` dans la même file que le worker. Séparé du worker :
un worker qui redémarre (déploiement, crash) ne touche pas l'horloge, et le
balayage reste périodique même si le worker est momentanément indisponible.

Supervision du moteur IA (A12) : si elle est active, l'horloge bat au plus court de
`KORA_REMINDER_SCAN_INTERVAL_SECONDS` et `KORA_AI_MONITOR_INTERVAL_SECONDS` ; la sonde
part à chaque battement, les balayages métier gardent leur propre intervalle.

Idempotence de bout en bout : le balayage enfile une exécution par dossier,
l'exécution ne crée qu'une relance par facture et par jour (unicité en base,
même contrat que la relance 4D) — un tick doublé (deux planificateurs par
mégarde), un tick manqué ou un redémarrage est sans effet négatif. La file
injoignable au moment d'un tick est journalisée : le tick suivant réessaie.
"""

import logging
import time
from datetime import UTC, date, datetime

from dramatiq import Actor

from kora.core.config import get_settings
from kora.core.logging import configure_logging
from kora.worker import broker as _broker  # noqa: F401  (enregistre le broker)
from kora.worker.tasks import (
    probe_ai_engine,
    scan_agent_runs,
    scan_ai_automations,
    scan_automatic_reminders,
    scan_export_purge,
    scan_fiscal_year_renewal,
    scan_import_maintenance,
    scan_integrity_checks,
    scan_license_expiry,
    sweep_email_outbox,
)

configure_logging(get_settings().log_level)
logger = logging.getLogger(__name__)

# Heure UTC (= heure de Conakry) à partir de laquelle les échéances de licence du jour
# sont vérifiées (D2-a).
LICENSE_SCAN_HOUR_UTC = 6


def tick_seconds(scan_interval: int, monitor_interval: int | None) -> int:
    """Pas de l'horloge : le plus court des deux intervalles (supervision active ou non)."""
    return scan_interval if monitor_interval is None else min(scan_interval, monitor_interval)


def scans_due(last_scan: float | None, now: float, scan_interval: int) -> bool:
    """Balayages métier : au premier tour, puis une fois par intervalle (une petite marge
    absorbe la dérive du sommeil, pour ne pas sauter un tour sur deux)."""
    return last_scan is None or now - last_scan >= scan_interval - 1


def _probe_ai_engine() -> None:
    try:
        probe_ai_engine.send()
    except Exception:
        logger.exception("enfilage de la sonde du moteur IA impossible (réessai au tick)")


def _daily(actor: Actor[..., None], done_on: date | None, now: datetime, label: str) -> date | None:
    """Enfile `actor` une fois par jour à partir de `LICENSE_SCAN_HOUR_UTC` ; renvoie le
    jour du dernier enfilage réussi (un échec sera réessayé au tick suivant)."""
    if now.hour < LICENSE_SCAN_HOUR_UTC or done_on == now.date():
        return done_on
    try:
        actor.send()
    except Exception:
        logger.exception("enfilage impossible (réessai au tick)", extra={"balayage": label})
        return done_on
    return now.date()


def main() -> None:
    settings = get_settings()
    interval = settings.reminder_scan_interval_seconds
    monitor = settings.ai_monitor_interval_seconds if settings.ai_monitor_active else None
    tick = tick_seconds(interval, monitor)
    logger.info(
        "planificateur des relances automatiques démarré",
        extra={"intervalle_s": interval, "sonde_ia_s": monitor},
    )
    licenses_checked_on: date | None = None
    fiscal_checked_on: date | None = None
    last_scan: float | None = None
    while True:
        if monitor is not None:
            _probe_ai_engine()
        if not scans_due(last_scan, time.monotonic(), interval):
            time.sleep(tick)
            continue
        last_scan = time.monotonic()
        try:
            scan_automatic_reminders.send()
        except Exception:
            logger.exception("enfilage du balayage impossible (réessai au prochain tick)")
        try:
            scan_import_maintenance.send()
        except Exception:
            logger.exception("enfilage de la maintenance des imports impossible")
        try:
            sweep_email_outbox.send()
        except Exception:
            logger.exception("enfilage du balayage de l'outbox impossible (réessai au tick)")
        try:
            scan_ai_automations.send()
        except Exception:
            logger.exception("enfilage des automatismes IA impossible (réessai au tick)")
        try:
            scan_agent_runs.send()
        except Exception:
            logger.exception("enfilage du balayage des agents IA impossible (réessai au tick)")
        try:
            scan_export_purge.send()
        except Exception:
            logger.exception("enfilage de la purge des exports impossible (réessai au tick)")
        try:
            scan_integrity_checks.send()
        except Exception:
            logger.exception("enfilage du contrôle d'intégrité impossible (réessai au tick)")
        # Balayages quotidiens, à partir de 06 h UTC. Un redémarrage le même jour les
        # relance : ils sont idempotents (D2-a : une alerte par palier ; fin d'exercice :
        # un rappel par exercice, garantis en base).
        now = datetime.now(UTC)
        licenses_checked_on = _daily(
            scan_license_expiry, licenses_checked_on, now, "échéances de licence"
        )
        fiscal_checked_on = _daily(
            scan_fiscal_year_renewal, fiscal_checked_on, now, "rappels de fin d'exercice"
        )
        time.sleep(tick)


if __name__ == "__main__":
    main()
