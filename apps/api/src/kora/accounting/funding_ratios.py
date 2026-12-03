"""Indicateurs descriptifs pour un dossier de financement, sans décision de crédit."""

from fractions import Fraction


def current_ratio(*, current_assets: int, current_liabilities: int) -> Fraction | None:
    """Actif circulant / passif circulant ; indéfini si passif nul."""
    if type(current_assets) is not int or type(current_liabilities) is not int:
        raise ValueError("Montants entiers requis.")
    if current_assets < 0 or current_liabilities < 0:
        raise ValueError("Soldes négatifs non admis pour cet indicateur.")
    if current_liabilities == 0:
        return None
    return Fraction(current_assets, current_liabilities)


def net_working_capital(*, current_assets: int, current_liabilities: int) -> int:
    """Excédent ou déficit de liquidité comptable, sans seuil de solvabilité."""
    if type(current_assets) is not int or type(current_liabilities) is not int:
        raise ValueError("Montants entiers requis.")
    if current_assets < 0 or current_liabilities < 0:
        raise ValueError("Soldes négatifs non admis pour cet indicateur.")
    return current_assets - current_liabilities
