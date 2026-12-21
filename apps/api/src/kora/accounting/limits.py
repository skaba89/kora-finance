"""Bornes communes des lignes comptables, indépendantes de la persistance."""

MAX_LINE_AMOUNT = 10**13
MAX_LINES_PER_ENTRY = 500


def amounts_exceeding(amounts: dict[str, int]) -> list[str]:
    """Libellés des montants hors de [0, MAX_LINE_AMOUNT] (P02).

    Un document dont une ligne ou le total TTC dépasse le plafond ne pourrait pas être
    comptabilisé (une écriture ne porte pas de ligne au-delà) ni stocké sans risque
    de dépassement de BIGINT : il est refusé dès la saisie.
    """
    return [label for label, value in amounts.items() if not 0 <= value <= MAX_LINE_AMOUNT]
