"""Suggestions extraites du texte reconnu d'une pièce : dates, montants et comptes.

Règles volontairement simples et déterministes (aucun modèle génératif : un petit
modèle local inventerait des montants). Ce ne sont que des **propositions** affichées
à l'utilisateur, jamais appliquées : il choisit, corrige ou ignore.

- Dates : JJ/MM/AAAA, JJ-MM-AAAA, JJ.MM.AAAA et AAAA-MM-JJ, années 2000 à 2099,
  dates impossibles écartées.
- Montants : entiers (GNF, 0 décimale), en chaînes de chiffres. Retenus seulement
  s'ils sont groupés par milliers (« 1 500 000 », « 1.500.000 ») ou suivis d'une
  devise (GNF, FG, francs) — un numéro de téléphone ou de facture n'est pas un montant.
  Une partie décimale non nulle écarte le nombre (ce n'est pas un montant GNF).
  Les montants proches de « total », « net à payer », « TTC », « montant » passent
  en premier, puis les plus grands.
- Comptes : préfixes SYSCOHADA candidats via mots-clés français (loyer→622,
  salaire→66, client→41, fournisseur→40, banque→52, caisse→57,
  TVA→443 et 445). Heuristique indicative — à valider par un expert-comptable
  guinéen ; jamais appliquée automatiquement.
"""

from __future__ import annotations

import re
from datetime import date
from unicodedata import normalize

MAX_DATES = 5
MAX_AMOUNTS = 5
MAX_ACCOUNTS = 8

_DMY = re.compile(r"(?<!\d)(\d{1,2})[/.\-](\d{1,2})[/.\-](20\d{2})(?!\d)")
_YMD = re.compile(r"(?<!\d)(20\d{2})-(\d{2})-(\d{2})(?!\d)")
# Groupes de milliers séparés par espace, espace insécable (fine ou non) ou point.
_GROUPED = r"\d{1,3}(?:[ \u00a0\u202f.]\d{3})+"
_CURRENCY = r"(?:GNF|FG|F\s?G|francs?(?:\s+guinéens?)?)"
_AMOUNT = re.compile(
    rf"(?<![\d.,])(?P<int>{_GROUPED}|\d+)(?:,(?P<frac>\d{{1,2}}))?(?![\d])"
    rf"(?P<cur>\s*{_CURRENCY}\b)?",
    re.IGNORECASE,
)
_KEYWORDS = re.compile(r"total|net\s+[àa]\s+payer|ttc|montant|[àa]\s+payer", re.IGNORECASE)
_KEYWORD_WINDOW = 40

# Mots-clés FR → préfixes SYSCOHADA usuels (ordre = priorité d'apparition).
# Affectations à confirmer par un expert-comptable guinéen.
# Motifs sur texte plié (sans accents) — ex. « rémunération » → « remuneration ».
_ACCOUNT_RULES: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    # 622 « Locations et charges locatives » (61 = Transports en SYSCOHADA révisé),
    # comme la saisie guidée (data/saisie_guidee_v1.csv, nature LOYER).
    (re.compile(r"\bloyers?\b|\blocations?\b"), ("622",)),
    (re.compile(r"\bsalaires?\b|\bremunerations?\b|\bpaie\b"), ("66",)),
    (re.compile(r"\bfournisseurs?\b"), ("40",)),
    # « Facture » seule ne dit pas si la pièce est un achat ou une vente : aucun compte.
    (re.compile(r"\bclients?\b"), ("41",)),
    (re.compile(r"\bbanques?\b|\bbancaires?\b|\bvirements?\b"), ("52",)),
    (re.compile(r"\bcaisses?\b|\bespeces\b"), ("57",)),
    # Collectée (443…) / déductible (445…) : les deux candidats si « TVA » seul.
    (re.compile(r"\btva\b"), ("443", "445")),
)


def _valid(year: int, month: int, day: int) -> str | None:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def extract_dates(text: str) -> list[str]:
    found: list[tuple[int, str]] = []
    for m in _DMY.finditer(text):
        iso = _valid(int(m[3]), int(m[2]), int(m[1]))
        if iso:
            found.append((m.start(), iso))
    for m in _YMD.finditer(text):
        iso = _valid(int(m[1]), int(m[2]), int(m[3]))
        if iso:
            found.append((m.start(), iso))
    out: list[str] = []
    for _, iso in sorted(found):
        if iso not in out:
            out.append(iso)
    return out[:MAX_DATES]


def _without_dates(text: str) -> str:
    """Les chiffres des dates ne doivent pas devenir des montants."""

    def blank(m: re.Match[str]) -> str:
        return " " * len(m[0])

    return _YMD.sub(blank, _DMY.sub(blank, text))


def extract_amounts(text: str) -> list[str]:
    clean = _without_dates(text)
    scored: dict[str, tuple[bool, int]] = {}
    for m in _AMOUNT.finditer(clean):
        raw = m["int"]
        grouped = not raw.isdigit()
        if not grouped and not m["cur"]:
            continue
        if m["frac"] and int(m["frac"]) != 0:
            continue
        digits = re.sub(r"\D", "", raw).lstrip("0")
        if not digits or len(digits) > 15:
            continue
        before = clean[max(0, m.start() - _KEYWORD_WINDOW) : m.start()]
        near_keyword = bool(_KEYWORDS.search(before))
        best = scored.get(digits)
        if best is None or (near_keyword and not best[0]):
            scored[digits] = (near_keyword, int(digits))
    ranked = sorted(scored.items(), key=lambda kv: (not kv[1][0], -kv[1][1]))
    return [digits for digits, _ in ranked][:MAX_AMOUNTS]


def _fold(text: str) -> str:
    """Minuscules sans accents pour matcher loyers / rémunération de façon robuste."""
    return "".join(c for c in normalize("NFD", text.casefold()) if not ("\u0300" <= c <= "\u036f"))


def extract_accounts(text: str) -> list[str]:
    """Préfixes SYSCOHADA candidats (chaînes), jamais appliqués automatiquement.

    Heuristique déterministe à valider par un expert-comptable guinéen.
    """
    folded = _fold(text)
    found: list[tuple[int, str]] = []
    for pattern, codes in _ACCOUNT_RULES:
        for m in pattern.finditer(folded):
            for code in codes:
                found.append((m.start(), code))
    out: list[str] = []
    for _, code in sorted(found):
        if code not in out:
            out.append(code)
        if len(out) >= MAX_ACCOUNTS:
            break
    return out


def suggest(text: str) -> dict[str, list[str]]:
    return {
        "dates": extract_dates(text),
        "amounts": extract_amounts(text),
        "accounts": extract_accounts(text),
    }
