"""Exécution du corpus : un cas à la fois, pause entre deux, reprise et arrêt propre.

Le fichier JSONL est la seule mémoire : un cas déjà présent (réussi ou non) n'est pas
rejoué, sauf si `retry_errors` demande de rejouer les erreurs techniques. Chaque ligne
est écrite et vidée sur disque dès la fin du cas : une coupure ne perd que le cas en
cours. Rien d'autre que le corpus fictif et la réponse du modèle n'y est écrit.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from kora.ai.claude import ClaudeError, Structured
from kora.ai.qualification.adapters import ADAPTERS, Case, Outcome, Prepared
from kora.ai.qualification.scoring import score

Call = Callable[[Prepared, int | None], Structured[Any]]


def read_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    return records


def _latest(records: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Dernier enregistrement de chaque cas (une erreur rejouée est remplacée)."""
    latest: dict[str, dict[str, Any]] = {}
    for record in records:
        latest[str(record["id"])] = record
    return latest


def latest_records(path: Path) -> list[dict[str, Any]]:
    return list(_latest(read_records(path)).values())


@dataclass
class Stop:
    """Drapeau d'arrêt posé par un signal ; vérifié entre deux cas et pendant la pause."""

    requested: bool = False


@dataclass
class RunSummary:
    done: int = 0
    skipped: int = 0
    errors: int = 0
    stopped_by: str | None = None
    ids: list[str] = field(default_factory=list)


def _pause(seconds: float, stop: Stop, sleep: Callable[[float], None]) -> None:
    remaining = seconds
    while remaining > 0 and not stop.requested:
        step = min(1.0, remaining)
        sleep(step)
        remaining -= step


def run_case(
    case: Case, call: Call, timeout: int | None, clock: Callable[[], float]
) -> dict[str, Any]:
    adapter = ADAPTERS[case.schema]
    prepared = adapter.prepare(case)
    record: dict[str, Any] = {
        "id": case.id,
        "schema": case.schema,
        "lang": case.lang,
        "tags": list(case.tags),
        "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    started = clock()
    outcome: Outcome | None = None
    try:
        answer = call(prepared, timeout)
    except ClaudeError as exc:
        record.update(status="erreur", error_code=exc.code)
    else:
        record.update(
            status="ok",
            model=answer.model,
            input_tokens=answer.input_tokens,
            output_tokens=answer.output_tokens,
            raw=answer.value.model_dump(mode="json"),
        )
        outcome = adapter.evaluate(case, answer.value)
        record["outcome"] = {"rejected": outcome.rejected, "fields": outcome.fields}
    record["duration_s"] = round(clock() - started, 1)
    result = score(case, outcome, record.get("error_code"))
    record["score"] = {"status": result.status, "fields": result.fields, "empty": result.empty}
    return record


def run(
    cases: list[Case],
    call: Call,
    out: Path,
    *,
    pause_seconds: float = 20.0,
    limit: int | None = None,
    timeout: int | None = None,
    max_minutes: float | None = None,
    retry_errors: bool = False,
    stop: Stop | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    log: Callable[[str], None] = print,
) -> RunSummary:
    stop = stop or Stop()
    out.parent.mkdir(parents=True, exist_ok=True)
    previous = _latest(read_records(out))
    summary = RunSummary()
    started = clock()
    with out.open("a", encoding="utf-8") as sink:
        for case in cases:
            known = previous.get(case.id)
            if known is not None and not (retry_errors and known.get("status") != "ok"):
                summary.skipped += 1
                continue
            if stop.requested:
                summary.stopped_by = "signal"
                break
            if limit is not None and summary.done >= limit:
                summary.stopped_by = "tranche"
                break
            if max_minutes is not None and clock() - started >= max_minutes * 60:
                summary.stopped_by = "duree_max"
                break
            if summary.done:
                _pause(pause_seconds, stop, sleep)
                if stop.requested:
                    summary.stopped_by = "signal"
                    break
            record = run_case(case, call, timeout, clock)
            sink.write(json.dumps(record, ensure_ascii=False) + "\n")
            sink.flush()
            summary.done += 1
            summary.ids.append(case.id)
            if record["status"] != "ok":
                summary.errors += 1
            log(
                f"{case.id} : {record['score']['status']} en {record['duration_s']} s"
                + (f" ({record['error_code']})" if record.get("error_code") else "")
            )
    return summary
