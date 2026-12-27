"""Planificateur des relances automatiques (Phase B, lot 2).

Lancement : `python -m kora.worker.scheduler` (service compose `scheduler`).

Boucle d'horloge minimale : toutes les `KORA_REMINDER_SCAN_INTERVAL_SECONDS`
(secondes, 3 600 par défaut), le planificateur enfile le balayage
`scan_automatic_reminders` dans la même file que le worker. Séparé du worker :
un worker qui redémarre (déploiement, crash) ne touche pas l'horloge, et le
balayage reste périodique même si le worker est momentanément indisponible.

Idempotence de bout en bout : le balayage enfile une exécution par dossier,
l'exécution ne crée qu'une relance par facture et par jour (unicité en base,
même contrat que la relance 4D) — un tick doublé (deux planificateurs par
mégarde), un tick manqué ou un redémarrage est sans effet négatif. La file
injoignable au moment d'un tick est journalisée : le tick suivant réessaie.
"""

import logging
import time
from datetime import UTC, date, datetime

from kora.core.config import get_settings
from kora.core.logging import configure_logging
from kora.worker import broker as _broker  # noqa: F401  (enregistre le broker)
from kora.worker.tasks import (
    scan_agent_runs,
    scan_ai_automations,
    scan_automatic_reminders,
    scan_export_purge,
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


def main() -> None:
    settings = get_settings()
    interval = settings.reminder_scan_interval_seconds
    logger.info("planificateur des relances automatiques démarré", extra={"intervalle_s": interval})
    licenses_checked_on: date | None = None
    while True:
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
        # D2-a : échéances de licence une fois par jour, à partir de 06 h UTC. Un
        # redémarrage le même jour relance le balayage : il est idempotent (une alerte
        # par palier, garantie en base).
        now = datetime.now(UTC)
        if now.hour >= LICENSE_SCAN_HOUR_UTC and licenses_checked_on != now.date():
            try:
                scan_license_expiry.send()
                licenses_checked_on = now.date()
            except Exception:
                logger.exception("enfilage des échéances de licence impossible (réessai au tick)")
        time.sleep(interval)


if __name__ == "__main__":
    main()
