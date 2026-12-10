import pytest

from kora.accounting.analytic_axis_preview import AxisInput, preview_axes


@pytest.mark.parametrize("amount", [101, -101, 0, 10**17])
def test_axes_reconcile_independently(amount: int) -> None:
    result = preview_axes(amount, (AxisInput("PROJET", (1, 2)), AxisInput("SITE", (1, 1, 1))))
    assert tuple(axis.code for axis in result) == ("PROJET", "SITE")
    assert all(sum(axis.amounts) == amount for axis in result)


def test_duplicate_axis_rejected() -> None:
    with pytest.raises(ValueError, match="dupliqué"):
        preview_axes(100, (AxisInput("SITE", (1,)), AxisInput(" SITE ", (1,))))


def test_empty_axes_rejected() -> None:
    with pytest.raises(ValueError, match="Nombre d'axes"):
        preview_axes(100, ())
