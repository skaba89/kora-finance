"""Revue commentée (kora.review_commentary) : constats L5a fictifs → commentaire.

Juste = accepté par `check_commentary` (aucun chiffre, règles connues, sans doublon) et
chaque constat fourni commenté une fois (`regles_commentees`, triées).
"""

from kora.ai.qualification.adapters import Case

_S = "kora.review_commentary"

Finding = tuple[str, str, int]


def _c(n: int, findings: list[Finding], *, closed: bool = False) -> Case:
    rules = ",".join(sorted(rule for rule, _, _ in findings))
    return Case(
        f"revue-{n:03d}",
        _S,
        {"findings": [list(f) for f in findings], "closed": closed},
        {"regles_commentees": rules},
        (),
        ("sans_chiffre",),
    )


CASES: list[Case] = [
    _c(1, [("cash_credit_balance", "important", 1), ("missing_attachment", "attention", 12)]),
    _c(2, [("duplicate_entries", "important", 3)]),
    _c(
        3,
        [
            ("duplicate_entries", "important", 2),
            ("cash_credit_balance", "important", 1),
            ("supplier_debit_balance", "attention", 4),
            ("customer_credit_balance", "attention", 2),
            ("old_drafts", "info", 6),
            ("missing_attachment", "attention", 25),
            ("unusual_amount", "attention", 3),
        ],
    ),
    _c(4, [("old_drafts", "info", 5), ("unusual_amount", "attention", 2)], closed=True),
    _c(
        5, [("supplier_debit_balance", "attention", 4), ("customer_credit_balance", "attention", 2)]
    ),
    _c(6, [("missing_attachment", "info", 40)]),
    _c(
        7,
        [
            ("duplicate_entries", "important", 1),
            ("cash_credit_balance", "important", 2),
            ("unusual_amount", "important", 1),
        ],
    ),
    _c(
        8,
        [
            ("customer_credit_balance", "info", 1),
            ("old_drafts", "attention", 9),
            ("missing_attachment", "attention", 3),
        ],
        closed=True,
    ),
]
