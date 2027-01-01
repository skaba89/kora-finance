"""Le planificateur continue les autres balayages en cas de panne isolée."""

from unittest.mock import Mock

import pytest

from kora.core.config import get_settings
from kora.worker import scheduler


@pytest.mark.parametrize("failure", [False, True])
def test_tick_planificateur(monkeypatch: pytest.MonkeyPatch, failure: bool) -> None:
    reminders = Mock(side_effect=RuntimeError("file indisponible") if failure else None)
    imports = Mock(side_effect=RuntimeError("file indisponible") if failure else None)
    outbox = Mock(side_effect=RuntimeError("file indisponible") if failure else None)
    sleep = Mock(side_effect=RuntimeError("fin du test"))
    monkeypatch.setattr("kora.worker.scheduler.scan_automatic_reminders.send", reminders)
    monkeypatch.setattr("kora.worker.scheduler.scan_import_maintenance.send", imports)
    monkeypatch.setattr("kora.worker.scheduler.sweep_email_outbox.send", outbox)
    licenses = Mock()
    monkeypatch.setattr("kora.worker.scheduler.scan_license_expiry.send", licenses)
    monkeypatch.setattr("kora.worker.scheduler.scan_fiscal_year_renewal.send", Mock())
    monkeypatch.setattr("kora.worker.scheduler.time.sleep", sleep)

    with pytest.raises(RuntimeError, match="fin du test"):
        scheduler.main()

    reminders.assert_called_once_with()
    imports.assert_called_once_with()
    outbox.assert_called_once_with()
    sleep.assert_called_once_with(get_settings().reminder_scan_interval_seconds)


@pytest.mark.parametrize(("hour", "expected"), [(5, 0), (6, 1), (23, 1)])
def test_echeances_de_licence_une_fois_par_jour_apres_6h(
    monkeypatch: pytest.MonkeyPatch, hour: int, expected: int
) -> None:
    """D2-a : le balayage des licences n'est enfilé qu'une fois par jour, à partir de 6 h UTC,
    quel que soit le nombre de ticks."""
    from datetime import UTC, datetime  # noqa: PLC0415

    class _Horloge(datetime):
        @classmethod
        def now(cls, tz: object = None) -> "_Horloge":
            return cls(2026, 12, 28, hour, 0, tzinfo=UTC)

    for name in (
        "scan_automatic_reminders",
        "scan_import_maintenance",
        "sweep_email_outbox",
        "scan_ai_automations",
        "scan_agent_runs",
        "scan_export_purge",
        "scan_integrity_checks",
    ):
        monkeypatch.setattr(f"kora.worker.scheduler.{name}.send", Mock())
    licenses = Mock()
    monkeypatch.setattr("kora.worker.scheduler.scan_license_expiry.send", licenses)
    fiscal = Mock()
    monkeypatch.setattr("kora.worker.scheduler.scan_fiscal_year_renewal.send", fiscal)
    monkeypatch.setattr("kora.worker.scheduler.datetime", _Horloge)
    ticks = Mock(side_effect=[None, None, RuntimeError("fin du test")])
    monkeypatch.setattr("kora.worker.scheduler.time.sleep", ticks)

    with pytest.raises(RuntimeError, match="fin du test"):
        scheduler.main()

    assert licenses.call_count == expected
    # Rappel de fin d'exercice : même créneau quotidien, une fois par jour.
    assert fiscal.call_count == expected
