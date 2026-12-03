import pytest

from kora.tenancy.quota_policy import QuotaPolicy, permits_creation


def test_clients_existants_illimites() -> None:
    policy = QuotaPolicy()
    assert permits_creation(used=100000, limit=policy.active_dossiers)
    assert permits_creation(used=100000, limit=policy.collaborators)


@pytest.mark.parametrize(
    ("used", "limit", "requested", "expected"),
    [
        (0, 0, 1, False),
        (2, 3, 1, True),
        (3, 3, 1, False),
        (5, 3, 1, False),
        (2, 3, 2, False),
        (2, 4, 2, True),
    ],
)
def test_limites_creation(used: int, limit: int, requested: int, expected: bool) -> None:
    assert permits_creation(used=used, limit=limit, requested=requested) is expected


def test_valeurs_invalides() -> None:
    with pytest.raises(ValueError, match="Plafond de quota invalide"):
        QuotaPolicy(active_dossiers=-1)
    with pytest.raises(ValueError, match="Consommation de quota invalide"):
        permits_creation(used=-1, limit=None)
    with pytest.raises(ValueError, match="Quantité demandée invalide"):
        permits_creation(used=0, limit=1, requested=0)
    with pytest.raises(ValueError, match="Plafond de quota invalide"):
        permits_creation(used=0, limit=-1)


@pytest.mark.parametrize("limit", [True, 1.5, "2"])
def test_plafonds_non_entiers(limit: object) -> None:
    with pytest.raises(ValueError, match="Plafond de quota invalide"):
        QuotaPolicy(collaborators=limit)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Plafond de quota invalide"):
        permits_creation(used=0, limit=limit)  # type: ignore[arg-type]
