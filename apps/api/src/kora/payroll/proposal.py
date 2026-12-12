"""Aperçu de l'écriture de paie : lecture seule, équilibré, jamais enregistré.

Les comptes sont proposés par leur racine SYSCOHADA, seulement si elle figure dans le plan
de référence du dépôt. Toutes les imputations sont à valider par un expert-comptable guinéen.
"""

from dataclasses import dataclass

from kora.accounting.setup import reference_chart
from kora.core.errors import BusinessRuleError
from kora.payroll.runs import RunTotals

PROPOSAL_NOTICE = (
    "Aperçu indicatif : aucune écriture ni brouillon n'est créé. Comptes suggérés par leur "
    "racine SYSCOHADA, à valider par un expert-comptable guinéen."
)


@dataclass(frozen=True)
class ProposalLine:
    code: str
    label: str
    account_root: str | None  # None : contrepartie à déterminer
    account_label: str | None
    debit: int
    credit: int


# (code, libellé, racine SYSCOHADA suggérée). La nationalité du salarié n'est pas connue du
# registre : 661 (personnel national) est suggéré, 662 pouvant s'appliquer.
_ROOTS: dict[str, tuple[str, str | None]] = {
    "GROSS": ("Rémunérations brutes (661 ou 662 selon la nationalité)", "661"),
    "CNSS_EMPLOYER": ("CNSS, part patronale", "664"),
    "VF_EXPENSE": ("Versement forfaitaire sur les salaires", "641"),
    "NET_PAYABLE": ("Net à payer aux salariés", "422"),
    "CNSS_DUE": ("CNSS à verser (parts salariale et patronale)", "431"),
    "RTS_DUE": ("Retenue à la source sur salaires à verser", "447"),
    "VF_DUE": ("Versement forfaitaire à verser", "442"),
    "ADVANCES": ("Avances sur salaire récupérées", "421"),
    # La nature d'une « autre retenue » est libre : aucune contrepartie supposée.
    "OTHER_DEDUCTIONS": ("Autres retenues : contrepartie à déterminer", None),
}


def entry_proposal(totals: RunTotals) -> list[ProposalLine]:
    chart = dict(reference_chart())
    amounts = {
        "GROSS": (totals.gross, 0),
        "CNSS_EMPLOYER": (totals.cnss_employer, 0),
        "VF_EXPENSE": (totals.vf, 0),
        "NET_PAYABLE": (0, totals.net_payable),
        "CNSS_DUE": (0, totals.cnss_employee + totals.cnss_employer),
        "RTS_DUE": (0, totals.rts),
        "VF_DUE": (0, totals.vf),
        "ADVANCES": (0, totals.advances),
        "OTHER_DEDUCTIONS": (0, totals.other_deductions),
    }
    lines = []
    for code, (debit, credit) in amounts.items():
        if debit == 0 and credit == 0:
            continue
        label, root = _ROOTS[code]
        known = root if root in chart else None
        lines.append(
            ProposalLine(code, label, known, chart[known] if known else None, debit, credit)
        )
    if sum(line.debit for line in lines) != sum(line.credit for line in lines):
        raise BusinessRuleError("Aperçu d'écriture déséquilibré : anomalie à signaler au support.")
    return lines
