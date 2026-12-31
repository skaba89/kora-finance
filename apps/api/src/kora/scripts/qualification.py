"""Qualification des modèles (lot A11) : corpus fictif passé par le vrai chemin Kora.

À lancer DANS le conteneur api de la démonstration (moteur et clé de la démo), jamais
en production, et seulement après accord et coordination (Contabo partagé) :

    python -m kora.scripts.qualification liste
    python -m kora.scripts.qualification executer --sortie /tmp/a11 --tranche 30 --pause 20
    python -m kora.scripts.qualification rapport --sortie /tmp/a11

`executer` reprend où il s'était arrêté (résultats.jsonl) ; Ctrl-C ou SIGTERM termine
le cas en cours puis s'arrête. Aucune base n'est lue ni écrite.
"""

from __future__ import annotations

import argparse
import signal
import sys
from collections import Counter
from pathlib import Path
from types import FrameType
from typing import Any

from kora.ai import provider
from kora.ai.claude import Structured
from kora.ai.qualification.adapters import Case, Prepared
from kora.ai.qualification.corpus import CASES
from kora.ai.qualification.runner import Stop, latest_records, run
from kora.ai.qualification.scoring import build_report
from kora.core.config import get_settings

RESULTS = "resultats.jsonl"
REPORT = "rapport.md"


def _select(schemas: str | None, ids: str | None) -> list[Case]:
    cases = list(CASES)
    if schemas:
        wanted = {s.strip() for s in schemas.split(",") if s.strip()}
        cases = [c for c in cases if c.schema in wanted]
    if ids:
        wanted_ids = {i.strip() for i in ids.split(",") if i.strip()}
        cases = [c for c in cases if c.id in wanted_ids]
    return cases


def _call(prepared: Prepared, timeout: int | None) -> Structured[Any]:
    return provider.structured(
        system=prepared.system,
        user=prepared.user,
        schema=prepared.schema,
        max_tokens=prepared.max_tokens,
        timeout_seconds=timeout,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m kora.scripts.qualification")
    sub = parser.add_subparsers(dest="commande", required=True)
    sub.add_parser("liste", help="nombre de cas par schéma, sans appel au modèle")
    run_p = sub.add_parser("executer", help="exécute les cas pas encore faits")
    run_p.add_argument("--sortie", required=True, type=Path)
    run_p.add_argument("--pause", type=float, default=20.0, help="secondes entre deux cas")
    run_p.add_argument("--tranche", type=int, default=None, help="nombre maximal de cas")
    run_p.add_argument("--delai-appel", type=int, default=400, help="délai d'un appel (s)")
    run_p.add_argument("--duree-max", type=float, default=None, help="minutes au plus")
    run_p.add_argument("--schemas", default=None, help="ex. kora.sales_draft,kora.tier_draft")
    run_p.add_argument("--cas", default=None, help="identifiants séparés par des virgules")
    run_p.add_argument("--rejouer-erreurs", action="store_true")
    rep_p = sub.add_parser("rapport", help="recalcule le rapport Markdown")
    rep_p.add_argument("--sortie", required=True, type=Path)
    args = parser.parse_args(argv)

    if args.commande == "liste":
        counts = Counter(c.schema for c in CASES)
        for schema, n in sorted(counts.items()):
            print(f"{schema} : {n}")
        print(f"total : {len(CASES)}")
        return 0

    out_dir: Path = args.sortie
    if args.commande == "rapport":
        records = latest_records(out_dir / RESULTS)
        (out_dir / REPORT).write_text(build_report(list(CASES), records), encoding="utf-8")
        print(f"rapport écrit : {out_dir / REPORT} ({len(records)} cas)")
        return 0

    mode = get_settings().ai_structured_provider
    if mode != "dsig":
        print(f"Moteur « {mode} » : la qualification vise le moteur dsig.", file=sys.stderr)
        return 2
    stop = Stop()

    def _on_signal(signum: int, frame: FrameType | None) -> None:
        stop.requested = True
        print("arrêt demandé : fin du cas en cours", file=sys.stderr)

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)
    summary = run(
        _select(args.schemas, args.cas),
        _call,
        out_dir / RESULTS,
        pause_seconds=args.pause,
        limit=args.tranche,
        timeout=args.delai_appel,
        max_minutes=args.duree_max,
        retry_errors=args.rejouer_erreurs,
        stop=stop,
    )
    records = latest_records(out_dir / RESULTS)
    (out_dir / REPORT).write_text(build_report(list(CASES), records), encoding="utf-8")
    print(
        f"faits : {summary.done}, déjà faits : {summary.skipped}, erreurs : {summary.errors}, "
        f"arrêt : {summary.stopped_by or 'fin du corpus'} ; rapport : {out_dir / REPORT}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
