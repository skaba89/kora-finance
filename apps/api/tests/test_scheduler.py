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
    monkeypatch.setattr("kora.worker.scheduler.time.sleep", sleep)

    with pytest.raises(RuntimeError, match="fin du test"):
        scheduler.main()

    reminders.assert_called_once_with()
    imports.assert_called_once_with()
    outbox.assert_called_once_with()
    sleep.assert_called_once_with(get_settings().reminder_scan_interval_seconds)
