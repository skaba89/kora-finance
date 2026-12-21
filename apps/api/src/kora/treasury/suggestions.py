"""Suggestion du compte de contrepartie d'un mouvement de trésorerie (L5b).

Catégorisation **sans modèle de langage** : le dossier a déjà choisi, à la main, la
contrepartie de ses mouvements passés. Quand un nouveau libellé ressemble à un
ancien, le compte utilisé alors est proposé, avec l'explication (combien de
mouvements semblables, quel exemple). Rien n'est jamais appliqué : la personne
clique pour reprendre la proposition, ou choisit un autre compte. La trésorerie
n'invente toujours pas de contrepartie ; elle rappelle celle que le dossier a choisie.

Règles déterministes (même entrée → même réponse) :
- libellés comparés après pliage (minuscules, sans accents), en mots d'au moins
  trois lettres, nombres et mots outils écartés ;
- ressemblance = mots communs / mots distincts des deux libellés (indice de
  Jaccard, en pourcentage entier), retenue à partir de `MIN_SIMILARITY` ;
- historique = les `HISTORY_LIMIT` derniers mouvements du dossier dans le même sens
  (entrée de fonds pour un dépôt, sortie pour un retrait ou des frais), tous comptes
  financiers confondus ; virements internes exclus (sans contrepartie) ;
- comptes désactivés ou devenus comptes de regroupement écartés (la saisie les
  refuserait) ;
- classement : nombre de mouvements semblables, puis meilleure ressemblance, puis
  usage le plus récent, puis numéro de compte.

Heuristique indicative, à valider par un expert-comptable guinéen : un même libellé
peut appeler une contrepartie différente (« Orange » fournisseur ou client).
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import date
from unicodedata import combining, normalize

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.models.accounting import Account
from kora.models.treasury import FinancialMovement, MovementDirection
from kora.treasury.service import _has_subaccounts

MIN_SIMILARITY = 50
HISTORY_LIMIT = 1000
MAX_SUGGESTIONS = 3
MIN_TOKEN_LENGTH = 3

# Mots outils fréquents dans les libellés de banque et de caisse (français, anglais).
_STOP_WORDS = frozenset(
    {
        "les", "des", "pour", "par", "sur", "avec", "aux", "une", "dans", "son", "ses",
        "the", "and", "for", "from",
    }
)  # fmt: skip
_WORD = re.compile(r"[a-z0-9]+")

_DIRECTION_BY_KIND = {
    "DEPOT": MovementDirection.DEBIT.value,
    "RETRAIT": MovementDirection.CREDIT.value,
    "FRAIS": MovementDirection.CREDIT.value,
}


@dataclass(frozen=True)
class Suggestion:
    account_id: uuid.UUID
    account_number: str
    account_label: str
    # Mouvements passés semblables qui ont utilisé ce compte.
    uses: int
    # Meilleure ressemblance observée, en pourcentage entier (0 à 100).
    similarity: int
    example_label: str
    example_date: date


def tokens(label: str) -> frozenset[str]:
    """Mots significatifs d'un libellé, pliés (sans accents ni majuscules)."""
    folded = "".join(ch for ch in normalize("NFKD", label.casefold()) if not combining(ch))
    return frozenset(
        word
        for word in _WORD.findall(folded)
        if len(word) >= MIN_TOKEN_LENGTH and not word.isdigit() and word not in _STOP_WORDS
    )


def similarity(left: frozenset[str], right: frozenset[str]) -> int:
    """Indice de Jaccard en pourcentage entier (arrondi inférieur)."""
    union = len(left | right)
    if union == 0:
        return 0
    return 100 * len(left & right) // union


def suggest_counterparts(
    session: Session, company_id: uuid.UUID, label: str, kind: str
) -> list[Suggestion]:
    direction = _DIRECTION_BY_KIND.get(kind)
    wanted = tokens(label)
    if direction is None or not wanted:
        return []
    history = session.execute(
        select(
            FinancialMovement.counterpart_account_id,
            FinancialMovement.label,
            FinancialMovement.movement_date,
        )
        .where(
            FinancialMovement.tenant_id == company_id,
            FinancialMovement.direction == direction,
            FinancialMovement.kind != "VIREMENT_INTERNE",
            FinancialMovement.counterpart_account_id.is_not(None),
        )
        .order_by(
            FinancialMovement.movement_date.desc(),
            FinancialMovement.created_at.desc(),
            FinancialMovement.id.desc(),
        )
        .limit(HISTORY_LIMIT)
    ).all()

    # Par compte : nombre d'usages semblables, meilleur exemple (le plus récent à
    # ressemblance égale, l'historique étant parcouru du plus récent au plus ancien).
    stats: dict[uuid.UUID, tuple[int, int, str, date, date]] = {}
    for account_id, past_label, past_date in history:
        score = similarity(wanted, tokens(past_label))
        if account_id is None or score < MIN_SIMILARITY:
            continue
        current = stats.get(account_id)
        if current is None:
            stats[account_id] = (1, score, past_label, past_date, past_date)
            continue
        uses, best, example, example_date, last = current
        if score > best:
            best, example, example_date = score, past_label, past_date
        stats[account_id] = (uses + 1, best, example, example_date, last)
    if not stats:
        return []

    accounts = {
        account.id: account
        for account in session.execute(
            select(Account).where(Account.tenant_id == company_id, Account.id.in_(stats))
        ).scalars()
    }
    usable = [
        account
        for account in accounts.values()
        if account.is_active and not _has_subaccounts(session, company_id, account)
    ]
    usable.sort(
        key=lambda a: (
            -stats[a.id][0],
            -stats[a.id][1],
            -stats[a.id][4].toordinal(),
            a.number,
        )
    )
    return [
        Suggestion(
            account_id=account.id,
            account_number=account.number,
            account_label=account.label,
            uses=stats[account.id][0],
            similarity=stats[account.id][1],
            example_label=stats[account.id][2],
            example_date=stats[account.id][3],
        )
        for account in usable[:MAX_SUGGESTIONS]
    ]
