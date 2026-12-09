"""Suggestions extraites du texte reconnu d'une pièce : dates et montants candidats.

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
"""

from __future__ import annotations

import re
from datetime import date

MAX_DATES = 5
MAX_AMOUNTS = 5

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


def suggest(text: str) -> dict[str, list[str]]:
    return {"dates": extract_dates(text), "amounts": extract_amounts(text)}
