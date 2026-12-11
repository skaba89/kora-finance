"""Brique préparatoire isolée, sans mutation des données."""


def remaining_capacity(used: int, limit: int | None) -> int | None:
    if type(used) is not int or used < 0:
        raise ValueError("Consommation invalide.")
    if limit is None:
        return None
    if type(limit) is not int or limit < 0:
        raise ValueError("Plafond invalide.")
    return max(0, limit - used)
