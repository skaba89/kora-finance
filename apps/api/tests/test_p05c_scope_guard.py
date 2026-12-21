import pytest

from kora.tenancy.scope_guard import evaluate_capacity, remaining_capacity


def test_capacite_restante() -> None:
    assert remaining_capacity(5, 3) == 0
    assert remaining_capacity(2, 3) == 1
    assert remaining_capacity(2, None) is None


def test_capacite_restante_invalide() -> None:
    with pytest.raises(ValueError, match="Consommation invalide"):
        remaining_capacity(-1, 3)
    with pytest.raises(ValueError, match="Plafond invalide"):
        remaining_capacity(1, -2)


def test_evaluation_creation_dossier() -> None:
    exact = evaluate_capacity(used=3, limit=3)
    assert exact.remaining == 0
    assert not exact.permits_next
    assert not exact.exceeded

    excess = evaluate_capacity(used=4, limit=3)
    assert excess.remaining == 0
    assert not excess.permits_next
    assert excess.exceeded

    free = evaluate_capacity(used=1, limit=3, requested=2)
    assert free.remaining == 2
    assert free.permits_next

    unlimited = evaluate_capacity(used=100, limit=None)
    assert unlimited.remaining is None
    assert unlimited.permits_next
    assert not unlimited.exceeded
