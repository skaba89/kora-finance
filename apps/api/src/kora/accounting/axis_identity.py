"""Brique préparatoire isolée, sans mutation des données."""


def normalize_axis_code(code: str) -> str:
    normalized = code.strip().upper()
    if not normalized or len(normalized) > 64:
        raise ValueError("Code d'axe invalide.")
    return normalized
