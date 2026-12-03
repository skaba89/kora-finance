"""Indicateurs descriptifs dérivés d'un bilan et d'un résultat cohérents."""

from dataclasses import dataclass
from fractions import Fraction

from kora.accounting.funding_ratios import current_ratio, net_working_capital
from kora.accounting.statements import Statements


@dataclass(frozen=True)
class FundingIndicators:
    liquidity: Fraction | None
    net_current_assets: int
    net_margin: Fraction | None


def from_statements(statements: Statements) -> FundingIndicators:
    """Inclut les postes de trésorerie dans les actifs/passifs circulants."""
    if not statements.balanced:
        raise ValueError("États financiers incomplets ou déséquilibrés.")
    assets = statements.amount("BK") + statements.amount("BT")
    liabilities = statements.amount("DP") + statements.amount("DT")
    revenue = statements.amount("XB")
    return FundingIndicators(
        liquidity=current_ratio(current_assets=assets, current_liabilities=liabilities),
        net_current_assets=net_working_capital(
            current_assets=assets, current_liabilities=liabilities
        ),
        net_margin=Fraction(statements.net_result, revenue) if revenue > 0 else None,
    )
