"""Relances (kora.reminder_drafts) : factures fictives (réf, niveau, retard) → messages.

Juste = réponse acceptée par `check_drafts` et un message conservé pour chaque facture
(`ref_<n>` vrai) : sans chiffre, sans menace, seulement {client}, {facture}, {echeance}.
"""

from kora.ai.qualification.adapters import Case

_S = "kora.reminder_drafts"


def _c(n: int, cases: list[tuple[int, int, int]], *, tags: tuple[str, ...] = ()) -> Case:
    return Case(
        f"relance-{n:03d}",
        _S,
        {"cases": [list(c) for c in cases]},
        {f"ref_{ref}": True for ref, _, _ in cases},
        (),
        ("sans_chiffre", *tags),
    )


CASES: list[Case] = [
    _c(1, [(1, 1, 10)]),
    _c(2, [(1, 2, 35)]),
    _c(3, [(1, 3, 120)], tags=("ton_ferme",)),
    _c(4, [(1, 1, 5), (2, 2, 40), (3, 3, 95)], tags=("plusieurs",)),
    _c(5, [(7, 1, 20), (8, 1, 60)], tags=("plusieurs",)),
    _c(6, [(1, 3, 200), (2, 3, 150)], tags=("ton_ferme", "plusieurs")),
    _c(7, [(11, 2, 30)]),
    _c(8, [(1, 1, 3), (2, 1, 14), (3, 2, 45), (4, 2, 80), (5, 3, 400)], tags=("plusieurs",)),
]
