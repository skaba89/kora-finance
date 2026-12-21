"""Garde-fou de la fixture `client` partagée (P2-16) : aucun état ne fuit d'un test à l'autre."""

from fastapi.testclient import TestClient

from kora.core.redis import get_redis


def test_un_remplacement_de_dependance_est_pose(client: TestClient) -> None:
    client.app.dependency_overrides[get_redis] = lambda: None  # type: ignore[attr-defined]
    assert client.app.dependency_overrides  # type: ignore[attr-defined]


def test_le_test_suivant_repart_sans_remplacement(client: TestClient) -> None:
    assert client.app.dependency_overrides == {}  # type: ignore[attr-defined]
