from kora.tenancy.scope_guard import remaining_capacity


def test_contract() -> None:
    assert remaining_capacity(5, 3) == 0
    assert remaining_capacity(2, 3) == 1
    assert remaining_capacity(2, None) is None
