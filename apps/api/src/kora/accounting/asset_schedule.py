"""Échéancier d'immobilisation sans mutation comptable."""

from dataclasses import dataclass

from kora.accounting.depreciation import linear_schedule


@dataclass(frozen=True)
class AssetPeriod:
    period: int
    expense: int
    accumulated: int
    carrying_amount: int


def asset_schedule(*, cost: int, residual: int, periods: int) -> tuple[AssetPeriod, ...]:
    amounts = linear_schedule(cost=cost, residual=residual, periods=periods)
    result: list[AssetPeriod] = []
    accumulated = 0
    for period, expense in enumerate(amounts, start=1):
        accumulated += expense
        result.append(AssetPeriod(period, expense, accumulated, cost - accumulated))
    return tuple(result)
