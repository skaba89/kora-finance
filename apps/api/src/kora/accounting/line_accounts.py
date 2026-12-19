"""Compte d'imputation d'une ligne de document de vente ou d'achat (multi-comptes, L02).

Une ligne peut porter son propre compte : le montant HT de la facture est alors réparti
par compte à la comptabilisation. Règles (usage courant, **à valider par un
expert-comptable guinéen**) : le compte appartient au plan du dossier, est actif, est un
compte d'imputation (sans sous-compte) et relève de la bonne classe — produits (7) pour
une vente ; charges (6) ou immobilisations (2) pour un achat.
"""

import uuid
from collections.abc import Callable, Sequence
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.entries import accounts_with_subaccounts
from kora.core.errors import BusinessRuleError
from kora.models.accounting import Account

SALES_CLASSES = ("7",)
PURCHASE_CLASSES = ("6", "2")


def check_line_account(
    session: Session,
    company_id: uuid.UUID,
    account_id: uuid.UUID,
    *,
    classes: tuple[str, ...],
    line_no: int,
) -> Account:
    account = session.execute(
        select(Account).where(Account.tenant_id == company_id, Account.id == account_id)
    ).scalar_one_or_none()
    if account is None:
        raise BusinessRuleError(f"Le compte de la ligne {line_no} est introuvable dans ce dossier.")
    if not account.is_active:
        raise BusinessRuleError(f"Le compte {account.number} de la ligne {line_no} est désactivé.")
    if not account.number.startswith(classes):
        expected = " ou ".join(f"classe {c}" for c in classes)
        raise BusinessRuleError(
            f"Le compte {account.number} de la ligne {line_no} n'est pas un compte de {expected}."
        )
    if accounts_with_subaccounts(session, company_id, [account]):
        raise BusinessRuleError(
            f"Le compte {account.number} de la ligne {line_no} a des sous-comptes : "
            "choisissez un sous-compte."
        )
    return account


class _DocumentLine(Protocol):
    """Ligne de vente ou d'achat (lecture seule) : ce dont la répartition a besoin."""

    @property
    def line_no(self) -> int: ...
    @property
    def tax_rate_id(self) -> uuid.UUID | None: ...
    @property
    def account_id(self) -> uuid.UUID | None: ...
    @property
    def line_ht(self) -> int: ...


def ht_by_account(
    lines: Sequence[_DocumentLine],
    default: Account,
    resolve: Callable[[uuid.UUID, int], Account],
) -> tuple[dict[uuid.UUID | None, dict[uuid.UUID, int]], dict[uuid.UUID, Account]]:
    """Répartit le HT de chaque taux par compte : compte de la ligne, sinon `default`.
    `resolve(account_id, line_no)` relit un compte de ligne (actif, du dossier) au moment
    de comptabiliser. Renvoie le HT par taux puis par compte, et les comptes rencontrés."""
    by_rate: dict[uuid.UUID | None, dict[uuid.UUID, int]] = {}
    accounts: dict[uuid.UUID, Account] = {default.id: default}
    for line in lines:
        account_id = line.account_id or default.id
        if account_id not in accounts:
            accounts[account_id] = resolve(account_id, line.line_no)
        amounts = by_rate.setdefault(line.tax_rate_id, {})
        amounts[account_id] = amounts.get(account_id, 0) + line.line_ht
    return by_rate, accounts
