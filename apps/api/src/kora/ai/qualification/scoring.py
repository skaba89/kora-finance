"""Notation d'un cas et rapport agrégé (Markdown), sans modèle ni base.

Un enregistrement (une ligne du JSONL) contient la réponse brute du modèle ; la notation
la recontrôle avec l'adaptateur du schéma, si bien qu'une correction de la vérité d'un
cas ne demande pas de rejouer le modèle.
"""

from __future__ import annotations

import math
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from kora.ai.qualification.adapters import ADAPTERS, Case, Outcome


def _norm(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = " ".join(str(value).split()).casefold()
    text = unicodedata.normalize("NFKC", text)
    return text or None


def matches(expected: Any, got: Any) -> bool:
    """Égalité tolérante (espaces, casse) ; un tuple liste les valeurs acceptées."""
    if isinstance(expected, tuple):
        return any(matches(option, got) for option in expected)
    return bool(_norm(expected) == _norm(got))


def _is_empty(value: Any) -> bool:
    return value is None or value == "" or value is False


@dataclass
class CaseScore:
    case_id: str
    schema: str
    status: str  # ok | refus_attendu | refus_a_tort | fausse_acceptation | erreur_technique
    fields: dict[str, bool] = field(default_factory=dict)
    empty: dict[str, bool] = field(default_factory=dict)
    rejected: str | None = None


def score(case: Case, outcome: Outcome | None, error: str | None = None) -> CaseScore:
    result = CaseScore(case.id, case.schema, "ok")
    if error is not None or outcome is None:
        result.status = "erreur_technique"
        result.rejected = error
        return result
    result.rejected = outcome.rejected
    expected_rejection = case.expect.get("rejected")
    if expected_rejection is not None:
        result.status = (
            "refus_attendu"
            if matches(expected_rejection, outcome.rejected)
            else "fausse_acceptation"
        )
        return result
    if outcome.rejected is not None:
        result.status = "refus_a_tort"
        result.fields = {name: False for name in case.expect}
        result.empty = {name: False for name in case.empty}
        return result
    result.fields = {
        name: matches(value, outcome.fields.get(name)) for name, value in case.expect.items()
    }
    result.empty = {name: _is_empty(outcome.fields.get(name)) for name in case.empty}
    return result


def evaluate_record(case: Case, record: dict[str, Any]) -> tuple[Outcome | None, CaseScore]:
    """Recontrôle la réponse brute enregistrée, puis la note."""
    if record.get("status") != "ok":
        return None, score(case, None, str(record.get("error_code") or "inconnue"))
    adapter = ADAPTERS[case.schema]
    value = adapter.model.model_validate(record["raw"])
    outcome = adapter.evaluate(case, value)
    return outcome, score(case, outcome)


def percentile(values: list[float], q: float) -> float | None:
    """Percentile par rang le plus proche (pas d'interpolation)."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]


@dataclass
class _Totals:
    cases: int = 0
    statuses: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    field_ok: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    field_n: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    empty_ok: int = 0
    empty_n: int = 0
    durations: list[float] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    fully_right: int = 0


def _pct(ok: int, n: int) -> str:
    return "—" if n == 0 else f"{100 * ok / n:.0f} % ({ok}/{n})"


def _seconds(value: float | None) -> str:
    return "—" if value is None else f"{value:.0f} s"


def _field_family(name: str) -> str:
    """`ligne_2.prix` → `ligne_*.prix`, `ref_3` → `ref_*` : agrégation par nature de champ."""
    head, _, tail = name.partition(".")
    if head.startswith(("ligne_", "ref_")):
        head = head.split("_")[0] + "_*"
    return f"{head}.{tail}" if tail else head


def build_report(
    cases: list[Case], records: list[dict[str, Any]], *, title: str = "Qualification A11"
) -> str:
    by_id = {c.id: c for c in cases}
    per_schema: dict[str, _Totals] = defaultdict(_Totals)
    models: set[str] = set()
    failures: list[str] = []
    for record in records:
        case = by_id.get(str(record.get("id")))
        if case is None:
            continue
        _, result = evaluate_record(case, record)
        totals = per_schema[case.schema]
        totals.cases += 1
        totals.statuses[result.status] += 1
        if record.get("status") == "ok":
            totals.durations.append(float(record.get("duration_s") or 0))
            totals.input_tokens += int(record.get("input_tokens") or 0)
            totals.output_tokens += int(record.get("output_tokens") or 0)
            if record.get("model"):
                models.add(str(record["model"]))
        for name, ok in result.fields.items():
            family = _field_family(name)
            totals.field_n[family] += 1
            totals.field_ok[family] += int(ok)
        totals.empty_n += len(result.empty)
        totals.empty_ok += sum(result.empty.values())
        right = result.status == "refus_attendu" or (
            result.status == "ok" and all(result.fields.values()) and all(result.empty.values())
        )
        totals.fully_right += int(right)
        if not right:
            wrong = [n for n, ok in result.fields.items() if not ok]
            invented = [n for n, ok in result.empty.items() if not ok]
            detail = ", ".join([*(f"faux:{n}" for n in wrong), *(f"inventé:{n}" for n in invented)])
            failures.append(f"| {case.id} | {result.status} | {result.rejected or ''} | {detail} |")

    lines = [f"# {title}", ""]
    done = sum(t.cases for t in per_schema.values())
    lines.append(
        f"Cas exécutés : {done} sur {len(cases)} ; modèle(s) : {', '.join(sorted(models)) or '—'}."
    )
    lines += [
        "",
        "Données entièrement fictives (dossier « Kankan Négoce SARL », GNF). Exactitude = "
        "champ attendu identique après contrôle Kora ; non-invention = champ qui devait "
        "rester vide et l'est resté.",
        "",
        "## Synthèse par schéma",
        "",
        "| Schéma | Cas | Entièrement justes | Exactitude des champs | Non-invention | "
        "Refus à tort | Fausses acceptations | Erreurs techniques | Durée p50 | p90 | "
        "Jetons entrée/sortie (moy.) |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for schema in sorted(per_schema):
        t = per_schema[schema]
        ok_fields = sum(t.field_ok.values())
        n_fields = sum(t.field_n.values())
        answered = max(1, len(t.durations))
        lines.append(
            f"| {schema} | {t.cases} | {_pct(t.fully_right, t.cases)} | "
            f"{_pct(ok_fields, n_fields)} | {_pct(t.empty_ok, t.empty_n)} | "
            f"{t.statuses['refus_a_tort']} | {t.statuses['fausse_acceptation']} | "
            f"{t.statuses['erreur_technique']} | {_seconds(percentile(t.durations, 50))} | "
            f"{_seconds(percentile(t.durations, 90))} | "
            f"{t.input_tokens // answered} / {t.output_tokens // answered} |"
        )
    lines += ["", "## Exactitude par champ", ""]
    for schema in sorted(per_schema):
        t = per_schema[schema]
        if not t.field_n:
            continue
        lines += [f"### {schema}", "", "| Champ | Exactitude |", "|---|---|"]
        lines += [
            f"| {name} | {_pct(t.field_ok[name], t.field_n[name])} |" for name in sorted(t.field_n)
        ]
        lines.append("")
    lines += ["## Cas non entièrement justes", ""]
    if failures:
        lines += ["| Cas | Statut | Refus | Écarts |", "|---|---|---|---|", *failures]
    else:
        lines.append("Aucun.")
    return "\n".join(lines) + "\n"
