"""Exercice « glissant » des dossiers commerciaux de test (changement d'année).

Les tests des ventes, des achats et des relances émettent, encaissent et
comptabilisent **à la date du jour** (et à J-45, J+30…), alors que leurs dates fixes
avaient été écrites pour 2026 : au 1er janvier 2027, plus aucun exercice ne couvrait
le jour présent et la suite a cassé. Leur dossier (`tests.test_sales._dossier`)
reçoit donc un premier exercice de 24 mois, plafond admis par Kora pour un premier
exercice, qui couvre l'année précédente et l'année en cours :

- la date du jour et les dates relatives proches y tombent toujours, quel que soit
  le jour de l'année où la suite tourne ;
- les dates fixes sont prises dans l'année précédente : toujours passées, comme
  lorsqu'elles ont été écrites (un règlement du 15 juin précède l'émission du jour) ;
- l'exercice suivant commence le 1er janvier de l'année prochaine.

Les autres tests gardent l'exercice 2026 en dur de `make_company` : leurs dates sont
toutes fixes et ne dépendent pas du jour présent.
"""

from kora.models.common import utcnow

ANNEE = utcnow().year
ANNEE_PASSEE = ANNEE - 1
DEBUT = f"{ANNEE_PASSEE}-01-01"
FIN = f"{ANNEE}-12-31"
AVANT_EXERCICE = f"{ANNEE_PASSEE - 1}-12-31"
EXERCICE: dict[str, str] = {"start_date": DEBUT, "end_date": FIN}
EXERCICE_SUIVANT: dict[str, str] = {
    "start_date": f"{ANNEE + 1}-01-01",
    "end_date": f"{ANNEE + 1}-12-31",
}


def jour_passe(mois_jour: str) -> str:
    """Date fixe « MM-JJ » dans l'année précédente (dans l'exercice, avant aujourd'hui)."""
    return f"{ANNEE_PASSEE}-{mois_jour}"


def numero(prefixe: str, rang: int = 1) -> str:
    """Numéro affiché d'une pièce de l'exercice glissant (année de début d'exercice)."""
    return f"{prefixe}-{ANNEE_PASSEE}-{rang:05d}"
