from datetime import date

import pytest

from kora.billing.renewal_overlap import has_overlapping_period, periods_overlap


def test_contract() -> None:
    a, b, c = date(2027, 1, 1), date(2027, 2, 1), date(2027, 3, 1)
    assert not periods_overlap(a, b, b, c)
    assert periods_overlap(a, c, b, c)


def test_has_overlapping_period_detecte_et_ignore_les_contigus() -> None:
    start, mid, end = date(2027, 1, 1), date(2027, 2, 1), date(2027, 3, 1)
    assert not has_overlapping_period(mid, end, [(start, mid)])
    assert has_overlapping_period(start, end, [(mid, end)])
    assert not has_overlapping_period(start, mid, [])


def test_periode_invalide_refusee() -> None:
    day = date(2027, 1, 1)
    with pytest.raises(ValueError, match="Période invalide"):
        periods_overlap(day, day, day, date(2027, 2, 1))
