from kora.billing.renewal_overlap import periods_overlap


def test_contract() -> None:
    from datetime import date

    a, b, c = date(2027, 1, 1), date(2027, 2, 1), date(2027, 3, 1)
    assert not periods_overlap(a, b, b, c)
    assert periods_overlap(a, c, b, c)
