"""Le moteur IA annoncé à l'écran est celui réellement utilisé (information avant envoi)."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from kora.core.config import get_settings
from tests.conftest import UserFixture

URL = "/api/v1/ai/engine"


@pytest.mark.parametrize(
    "case",
    [
        ("claude", True, "claude"),
        # Mode claude sans le service ouvert : aucune génération, rien à annoncer.
        ("claude", False, "disabled"),
        ("dsig", False, "dsig"),
        ("dsig", True, "dsig"),
        ("disabled", True, "disabled"),
    ],
)
def test_moteur_annonce_selon_la_configuration(
    client: TestClient,
    make_user: Callable[..., UserFixture],
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str, bool, str],
) -> None:
    provider, claude_enabled, expected = case
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_structured_provider", provider)
    monkeypatch.setattr(settings, "ai_claude_enabled", claude_enabled)
    headers = make_user().headers(client)
    response = client.get(URL, headers=headers)
    assert response.status_code == 200, response.text
    # Seul le nom du moteur sort : ni clé, ni URL de passerelle, ni modèle.
    assert response.json() == {"engine": expected}


def test_moteur_reserve_aux_personnes_connectees(client: TestClient) -> None:
    assert client.get(URL).status_code == 401
