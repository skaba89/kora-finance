"""V12: atomic reservations using the dedicated integration-test Redis."""

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from redis.exceptions import RedisError

from kora.core import quota


def test_rejected_company_does_not_consume_user(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(quota.time, "time", lambda: 120.0)
    user = uuid.uuid4().hex
    company = uuid.uuid4().hex
    assert quota.reserve_all((("company", company, 1),), window_seconds=60) == 0
    assert quota.reserve_all(
        (("user", user, 1), ("company", company, 1)), window_seconds=60
    ) == 2
    assert quota.reserve_all((("user", user, 1),), window_seconds=60) == 0


def test_concurrent_reservations_cannot_exceed_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(quota.time, "time", lambda: 120.0)
    company = uuid.uuid4().hex

    def reserve(index: int) -> int:
        return quota.reserve_all(
            (("user", str(index), 1), ("company", company, 4)), window_seconds=60
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(reserve, range(16)))
    assert results.count(0) == 4
    assert results.count(2) == 12


def test_reservation_redis_failure_is_not_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    def unavailable() -> None:
        raise RedisError("Redis unavailable")

    monkeypatch.setattr(quota, "get_redis", unavailable)
    with pytest.raises(RedisError):
        quota.reserve_all((("user", "subject", 1),), window_seconds=60)


def test_user_rejection_does_not_consume_company(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(quota.time, "time", lambda: 120.0)
    user = uuid.uuid4().hex
    company = uuid.uuid4().hex
    assert quota.reserve_all((("user", user, 1),), window_seconds=60) == 0
    assert (
        quota.reserve_all((("user", user, 1), ("company", company, 1)), window_seconds=60)
        == 1
    )
    assert quota.reserve_all((("company", company, 1),), window_seconds=60) == 0
