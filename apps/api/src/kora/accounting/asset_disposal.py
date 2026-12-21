"""Proposition de cession d'immobilisation — calculs purs, aucune écriture.

Les montants (valeur nette, produit, écart) sont mécaniques à partir de
l'échéancier linéaire déjà livré. Le **schéma d'écritures** (comptes 654/754
vs 81/82, créance 414/485 vs trésorerie, sortie courante vs HAO) est une
proposition indicative : à valider par un expert-comptable guinéen. Aucune
écriture n'est jamais auto-postée depuis ce module.
"""

from dataclasses import dataclass
from enum import StrEnum

from kora.accounting.asset_schedule import asset_schedule
from kora.accounting.limits import MAX_LINE_AMOUNT


class DisposalKind(StrEnum):
    """Nature économique proposée — choix à confirmer par l'expert."""

    CURRENT = "current"  # cession courante (654 / 754)
    HAO = "hao"  # hors activités ordinaires (81 / 82)


class LineRole(StrEnum):
    COUNTERPARTY = "counterparty"  # trésorerie ou créance sur cession
    PROCEEDS = "proceeds"  # produit de cession
    ACCUMULATED = "accumulated"  # amortissements cumulés
    CARRYING = "carrying"  # valeur nette comptable (sortie)
    GROSS = "gross"  # valeur brute de l'immobilisation


@dataclass(frozen=True)
class ProposedLine:
    role: LineRole
    label: str
    suggested_accounts: tuple[str, ...]
    debit: int
    credit: int
    note: str


@dataclass(frozen=True)
class DisposalProposal:
    cost: int
    residual: int
    periods: int
    completed_periods: int
    accumulated_depreciation: int
    carrying_amount: int
    proceeds: int
    result_amount: int  # produit - VNA (positif = plus-value candidate)
    kind: DisposalKind
    lines: tuple[ProposedLine, ...]
    warnings: tuple[str, ...]
    posting_disabled: bool = True


_EXPERT = "à valider par un expert-comptable guinéen"


def propose_disposal(
    *,
    cost: int,
    residual: int,
    periods: int,
    completed_periods: int,
    proceeds: int,
    kind: DisposalKind = DisposalKind.CURRENT,
) -> DisposalProposal:
    """Calcule la VNA à une période complète et propose des lignes non postées."""
    if type(proceeds) is not int or type(completed_periods) is not int:
        raise ValueError("Des entiers sont requis.")
    if not 0 <= proceeds <= MAX_LINE_AMOUNT:
        raise ValueError("Produit de cession hors borne.")
    if not 0 <= completed_periods <= periods:
        raise ValueError("Nombre de périodes écoulées invalide.")

    schedule = asset_schedule(cost=cost, residual=residual, periods=periods)
    accumulated = schedule[completed_periods - 1].accumulated if completed_periods else 0
    carrying = cost - accumulated
    result = proceeds - carrying

    proceeds_accounts: tuple[str, ...]
    carrying_accounts: tuple[str, ...]
    if kind is DisposalKind.CURRENT:
        proceeds_accounts = ("754",)
        carrying_accounts = ("654",)
        kind_note = (
            "Schéma « cession courante » (654 / 754) proposé ; "
            f"le basculement HAO (81 / 82) reste {_EXPERT}."
        )
    else:
        proceeds_accounts = ("82", "821", "822", "826")
        carrying_accounts = ("81", "811", "812", "816")
        kind_note = (
            f"Schéma HAO (81 / 82) proposé ; le classement cession courante vs HAO reste {_EXPERT}."
        )

    lines = (
        ProposedLine(
            role=LineRole.COUNTERPARTY,
            label="Contrepartie du produit de cession",
            suggested_accounts=("52", "53", "57", "414", "485"),
            debit=proceeds,
            credit=0,
            note=(f"Trésorerie si encaissé, sinon créance 414 (courante) ou 485 : {_EXPERT}."),
        ),
        ProposedLine(
            role=LineRole.PROCEEDS,
            label="Produit de cession",
            suggested_accounts=proceeds_accounts,
            debit=0,
            credit=proceeds,
            note=kind_note,
        ),
        ProposedLine(
            role=LineRole.ACCUMULATED,
            label="Amortissements cumulés à la date de cession",
            suggested_accounts=("28", "281", "282", "283", "284"),
            debit=accumulated,
            credit=0,
            note=(
                "Sous-compte 28x selon la nature de l'immobilisation : "
                f"{_EXPERT}. Cumul issu de l'échéancier linéaire en périodes "
                "complètes, sans prorata temporis."
            ),
        ),
        ProposedLine(
            role=LineRole.CARRYING,
            label="Valeur nette comptable cédée",
            suggested_accounts=carrying_accounts,
            debit=carrying,
            credit=0,
            note=kind_note,
        ),
        ProposedLine(
            role=LineRole.GROSS,
            label="Sortie de la valeur brute",
            suggested_accounts=("2", "21", "22", "23", "24"),
            debit=0,
            credit=cost,
            note=(f"Compte de classe 2 de l'immobilisation cédée : {_EXPERT}."),
        ),
    )

    debit_total = sum(line.debit for line in lines)
    credit_total = sum(line.credit for line in lines)
    if debit_total != credit_total:
        raise RuntimeError("Proposition de cession déséquilibrée.")

    warnings = (
        "Aucune écriture n'est créée ni validée : proposition uniquement.",
        (f"Périodes complètes uniquement, sans prorata temporis ni dépréciation 29x : {_EXPERT}."),
        (
            "Comptes suggérés à titre indicatif (SYSCOHADA révisé 2017) : "
            f"imputation exacte {_EXPERT}."
        ),
        (f"Plus-value / moins-value = produit - valeur nette ; traitement fiscal {_EXPERT}."),
    )
    return DisposalProposal(
        cost=cost,
        residual=residual,
        periods=periods,
        completed_periods=completed_periods,
        accumulated_depreciation=accumulated,
        carrying_amount=carrying,
        proceeds=proceeds,
        result_amount=result,
        kind=kind,
        lines=lines,
        warnings=warnings,
        posting_disabled=True,
    )
