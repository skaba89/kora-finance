"""Règles commerciales pures : aucune mutation ni autorisation RBAC."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class QuotaPolicy:
    """Plafonds par version d'offre ; None signifie illimité."""

    active_dossiers: int | None = None
    collaborators: int | None = None

    def __post_init__(self) -> None:
        for limit in (self.active_dossiers, self.collaborators):
            if limit is not None and (type(limit) is not int or limit < 0):
                raise ValueError("Plafond de quota invalide.")


def permits_creation(*, used: int, limit: int | None, requested: int = 1) -> bool:
    """Évalue une nouvelle création, à appeler sous verrou transactionnel.

    Le comptage et le périmètre commercial relèvent du service appelant.
    Ne jamais utiliser cette fonction pour autoriser une lecture ou une écriture comptable.
    """
    if type(used) is not int or used < 0:
        raise ValueError("Consommation de quota invalide.")
    if type(requested) is not int or requested < 1:
        raise ValueError("Quantité demandée invalide.")
    if limit is not None and (type(limit) is not int or limit < 0):
        raise ValueError("Plafond de quota invalide.")
    return limit is None or used + requested <= limit
