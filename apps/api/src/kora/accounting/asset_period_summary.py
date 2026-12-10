"""Situation patrimoniale prévisionnelle en périodes complètes, sans écriture."""

from dataclasses import dataclass

from kora.accounting.asset_schedule import asset_schedule


@dataclass(frozen=True)
class AssetPeriodSummary:
    completed_periods: int
    accumulated: int
    carrying_amount: int
    remaining_depreciation: int


def summarize_asset_period(
    *, cost: int, residual: int, periods: int, completed_periods: int
) -> AssetPeriodSummary:
    schedule = asset_schedule(cost=cost, residual=residual, periods=periods)
    if type(completed_periods) is not int or not 0 <= completed_periods <= periods:
        raise ValueError("Nombre de périodes écoulées invalide.")
    accumulated = schedule[completed_periods - 1].accumulated if completed_periods else 0
    return AssetPeriodSummary(
        completed_periods=completed_periods,
        accumulated=accumulated,
        carrying_amount=cost - accumulated,
        remaining_depreciation=cost - residual - accumulated,
    )
