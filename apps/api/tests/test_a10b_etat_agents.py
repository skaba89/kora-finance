"""A10b — état des agents d'un dossier (orchestrateur, quota, erreurs, moteur).

Recette :
- quota du jour et échecs sur 7 jours comptés pour le seul dossier demandé (un échec
  dans un autre dossier n'apparaît pas) ; code d'erreur seulement, jamais de message ;
- moteur `dsig` : passerelle prête, pas prête (503) ou injoignable, sondée réellement sur
  `/readyz` ; pas prête ou injoignable = statut dégradé explicite ;
- moteur coupé : ni sonde ni dégradé ; lecteur autorisé (lecture seule).
"""

import threading
from collections.abc import Callable, Iterator
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from kora.ai.agents import runs, status
from kora.core.config import get_settings
from kora.models.common import utcnow
from tests.conftest import CompanyFixture, UserFixture
from tests.test_a03b_outils import _context, _member, actif, catalogue  # noqa: F401
from tests.test_ai_automatismes import module_ia  # noqa: F401  (fixture)

MakeUser = Callable[..., UserFixture]
MakeCompany = Callable[..., CompanyFixture]
SetModule = Callable[[CompanyFixture, bool], None]


def _url(company: CompanyFixture) -> str:
    return f"/api/v1/companies/{company.id}/ai/agents/status"


def _failed(db: Session, company: CompanyFixture, code: str) -> None:
    context = _context(db, company)
    runs.fail(
        db,
        company.id,
        context.run.id,
        "w",
        utcnow(),
        error_code=code,
        retryable=False,
        backoff=timedelta(seconds=1),
    )
    db.commit()


@pytest.fixture
def passerelle() -> Iterator[Callable[[int], str]]:
    """Fausse passerelle locale : `/readyz` répond avec le code demandé."""
    servers: list[HTTPServer] = []

    def start(code: int) -> str:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.send_response(code if self.path == "/readyz" else 404)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *_args: object) -> None:
                return None

        server = HTTPServer(("127.0.0.1", 0), Handler)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{server.server_port}"

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def test_quota_et_erreurs_du_seul_dossier(
    actif: CompanyFixture,  # noqa: F811
    db: Session,
    client: TestClient,
    *,
    make_company: MakeCompany,
    module_ia: SetModule,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "ai_structured_provider", "disabled")
    _failed(db, actif, "timeout")
    _context(db, actif)  # une exécution en cours : comptée dans le quota, pas en erreur
    other = make_company()
    module_ia(other, True)
    _failed(db, other, "autre_dossier")

    body = client.get(_url(actif), headers=actif.headers).json()
    assert body["runs_today"] == 2
    assert body["daily_limit"] == get_settings().ai_agents_daily_runs_per_dossier
    assert body["failures_7d"] == 1
    assert [(f["agent"], f["code"]) for f in body["recent_failures"]] == [("essai", "timeout")]
    assert body["module_enabled"] is True
    assert body["agents_enabled"] is False
    assert body["engine"] == "disabled"
    assert body["gateway"] == "not_applicable"
    assert body["degraded"] is False


@pytest.mark.parametrize(
    ("code", "gateway", "degraded"),
    [(200, "ready", False), (503, "not_ready", True), (None, "unreachable", True)],
)
def test_passerelle_sondee_et_statut_degrade(
    actif: CompanyFixture,  # noqa: F811
    client: TestClient,
    passerelle: Callable[[int], str],
    *,
    monkeypatch: pytest.MonkeyPatch,
    code: int | None,
    gateway: str,
    degraded: bool,
) -> None:
    settings = get_settings()
    # Port fermé (aucun serveur) pour le cas injoignable.
    url = passerelle(code) if code is not None else "http://127.0.0.1:9"
    monkeypatch.setattr(settings, "ai_structured_provider", "dsig")
    monkeypatch.setattr(settings, "ai_gateway_url", url)
    monkeypatch.setattr(settings, "ai_dsig_structured_key", "cle-essai")
    body = client.get(_url(actif), headers=actif.headers).json()
    assert body["engine"] == "dsig"
    assert body["engine_ready"] is True
    assert body["gateway"] == gateway
    assert body["degraded"] is degraded


def test_url_invalide_et_lecteur(
    actif: CompanyFixture,  # noqa: F811
    db: Session,
    client: TestClient,
    make_user: MakeUser,
) -> None:
    assert status.probe_gateway("ftp://passerelle") == "unreachable"
    person = _member(db, make_user, actif, "PME_LECTEUR")
    reader = UserFixture(person.id, person.email, "Mot-de-passe-solide-2026").headers(client)
    assert client.get(_url(actif), headers=reader).status_code == 200
