"""A12 : supervision du moteur IA par Kora (sonde, historique, alertes, écran admin)."""

from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from kora.ai import monitor
from kora.core.config import get_settings
from kora.models.ai_monitor import AiEngineProbe, ProbeAlert, ProbeStatus
from kora.models.common import utcnow
from kora.models.email_outbox import EmailOutbox
from kora.models.identity import User
from kora.worker.scheduler import scans_due, tick_seconds
from tests.conftest import UserFixture

URL = "/api/v1/platform/ai-engine/availability"
T0 = datetime(2026, 12, 31, 8, 0, tzinfo=UTC)
R, N, U = ProbeStatus.READY, ProbeStatus.NOT_READY, ProbeStatus.UNREACHABLE


# --- Règles pures (sans base)


def test_bascule_tombe_apres_k_echecs_consecutifs() -> None:
    assert monitor.decide([U, U], None, 3) is None  # pas encore K sondes
    assert monitor.decide([U, N, R], None, 3) is None  # une sonde prête dans la fenêtre
    assert monitor.decide([U, N, U], None, 3) is ProbeAlert.DOWN
    assert monitor.decide([U, N, U], ProbeAlert.UP, 3) is ProbeAlert.DOWN
    assert monitor.decide([U], None, 1) is ProbeAlert.DOWN


def test_une_seule_alerte_par_bascule() -> None:
    assert monitor.decide([U, U, U, U], ProbeAlert.DOWN, 3) is None  # déjà signalé
    assert monitor.decide([R, U, U], ProbeAlert.DOWN, 3) is ProbeAlert.UP
    assert monitor.decide([R, R], ProbeAlert.UP, 3) is None
    assert monitor.decide([], None, 3) is None


def test_sonde_chronometree_et_etat_inconnu_ramene_a_injoignable() -> None:
    assert monitor.probe("https://passerelle", lambda _: "ready").status is R
    result = monitor.probe("https://passerelle", lambda _: "not_applicable")
    assert result.status is U
    assert result.latency_ms >= 0


def test_pannes_reconstituees_depuis_les_bascules() -> None:
    alerts = [
        (T0, "DOWN"),
        (T0 + timedelta(minutes=20), "UP"),
        (T0 + timedelta(hours=2), "DOWN"),
    ]
    found = monitor.outages(alerts)
    assert [(o.started_at, o.ended_at) for o in found] == [
        (T0 + timedelta(hours=2), None),
        (T0, T0 + timedelta(minutes=20)),
    ]
    assert monitor.outages([]) == []
    assert monitor.outages([(T0, "UP")]) == []  # retour sans panne connue : ignoré


def test_disponibilite_en_pourcentage() -> None:
    assert monitor.Window(0, 0, None, None).availability is None
    assert monitor.Window(3, 2, 10, 20).availability == 66.67


def test_horloge_du_planificateur() -> None:
    assert tick_seconds(3600, None) == 3600
    assert tick_seconds(3600, 300) == 300
    assert tick_seconds(120, 300) == 120
    assert scans_due(None, 0.0, 3600)
    assert not scans_due(0.0, 300.0, 3600)
    assert scans_due(0.0, 3599.5, 3600)  # dérive du sommeil absorbée


def test_supervision_active_seulement_avec_une_passerelle(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_gateway_url", "")
    monkeypatch.setattr(settings, "ai_monitor_enabled", True)
    assert not settings.ai_monitor_active
    monkeypatch.setattr(settings, "ai_gateway_url", "https://passerelle")
    assert settings.ai_monitor_active
    monkeypatch.setattr(settings, "ai_monitor_enabled", False)
    assert not settings.ai_monitor_active


# --- Passages réels (base)


@pytest.fixture
def supervision(db: Session, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_gateway_url", "https://passerelle.invalid")
    monkeypatch.setattr(settings, "ai_monitor_enabled", True)
    monkeypatch.setattr(settings, "ai_monitor_failure_threshold", 3)
    db.execute(delete(AiEngineProbe))
    db.commit()
    yield
    db.execute(delete(AiEngineProbe))
    db.commit()


def _admin(db: Session, make_user: Callable[..., UserFixture]) -> UserFixture:
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    return admin


def _pass(db: Session, at: datetime, state: str) -> list[str]:
    queued = monitor.run(db, at, prober=lambda _: state)
    db.commit()
    return [str(m["to"]) for m in queued]


@pytest.mark.usefixtures("supervision")
def test_panne_puis_retour_notifies_une_fois_chacun(
    db: Session, make_user: Callable[..., UserFixture]
) -> None:
    admin = _admin(db, make_user)
    assert _pass(db, T0, "unreachable") == []
    assert _pass(db, T0 + timedelta(minutes=5), "not_ready") == []
    down = _pass(db, T0 + timedelta(minutes=10), "unreachable")
    assert admin.email in down
    assert _pass(db, T0 + timedelta(minutes=15), "unreachable") == []  # pas de répétition
    up = _pass(db, T0 + timedelta(minutes=20), "ready")
    assert admin.email in up
    assert _pass(db, T0 + timedelta(minutes=25), "ready") == []

    alerts = db.execute(
        select(AiEngineProbe.alert).where(AiEngineProbe.alert.is_not(None))
        .order_by(AiEngineProbe.probed_at)
    ).scalars().all()  # fmt: skip
    assert alerts == ["DOWN", "UP"]
    subjects = [
        row.payload["subject"]
        for row in db.scalars(select(EmailOutbox).order_by(EmailOutbox.created_at.desc()).limit(50))
        if row.payload.get("to") == admin.email
    ]
    assert "Kora : moteur IA indisponible" in subjects
    assert "Kora : moteur IA rétabli" in subjects
    # Aucun détail technique dans le message : ni URL de passerelle, ni clé.
    bodies = [
        row.payload["text"]
        for row in db.scalars(select(EmailOutbox).limit(500))
        if row.payload.get("to") == admin.email
    ]
    assert bodies
    assert all("passerelle.invalid" not in body for body in bodies)


@pytest.mark.usefixtures("supervision")
def test_rien_n_est_sonde_sans_passerelle(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_gateway_url", "")
    assert monitor.run(db, T0, prober=lambda _: "ready") == []
    db.commit()
    assert db.scalar(select(AiEngineProbe.id).limit(1)) is None


@pytest.mark.usefixtures("supervision")
def test_historique_purge_au_dela_de_30_jours(db: Session) -> None:
    now = utcnow()
    db.add_all(
        [
            AiEngineProbe(probed_at=now - timedelta(days=31), status="ready", latency_ms=5),
            AiEngineProbe(probed_at=now - timedelta(days=2), status="ready", latency_ms=5),
        ]
    )
    db.commit()
    _pass(db, now, "ready")
    kept = db.scalars(select(AiEngineProbe.probed_at)).all()
    assert len(kept) == 2
    assert min(kept) > now - timedelta(days=30)


@pytest.mark.usefixtures("supervision")
def test_ecran_admin_disponibilite_et_pannes(
    client: TestClient, db: Session, make_user: Callable[..., UserFixture]
) -> None:
    admin = _admin(db, make_user)
    now = utcnow()
    for minutes, state in ((30, "unreachable"), (25, "unreachable"), (20, "unreachable")):
        _pass(db, now - timedelta(minutes=minutes), state)
    _pass(db, now - timedelta(minutes=15), "ready")

    response = client.get(URL, headers=admin.headers(client))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["active"] is True
    assert body["failure_threshold"] == 3
    assert body["last_status"] == "ready"
    assert body["down"] is False
    assert body["last_24h"]["probes"] == 4
    assert body["last_24h"]["ready"] == 1
    assert body["last_24h"]["availability_pct"] == 25.0
    assert len(body["outages"]) == 1
    assert body["outages"][0]["ended_at"] is not None
    assert "passerelle" not in response.text  # ni URL ni détail technique


def test_ecran_admin_refuse_aux_autres(
    client: TestClient, make_user: Callable[..., UserFixture]
) -> None:
    assert client.get(URL).status_code == 401
    assert client.get(URL, headers=make_user().headers(client)).status_code == 403


def test_ecran_admin_exige_la_2fa_si_le_reglage_l_impose(
    client: TestClient,
    db: Session,
    make_user: Callable[..., UserFixture],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "platform_admin_require_mfa", True)
    admin = _admin(db, make_user)
    assert client.get(URL, headers=admin.headers(client)).status_code == 403
