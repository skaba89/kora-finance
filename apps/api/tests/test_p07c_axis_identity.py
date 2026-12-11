from kora.accounting.axis_identity import normalize_axis_code


def test_contract() -> None:
    assert normalize_axis_code(" site ") == "SITE"
