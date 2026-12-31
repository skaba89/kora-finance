"""Registre à fournir à l'opérateur de la passerelle DSIG (A02).

`render()` produit, au format du registre `AI_STRUCTURED_REGISTRY` de la passerelle,
l'empreinte du schéma et de la consigne de chaque tâche générative de Kora. Le fichier
committé `docs/ai/REGISTRE_DSIG_STRUCTURED.json` est vérifié par un test : modifier un
schéma ou une consigne sans changer sa version fait échouer la CI.
"""

from __future__ import annotations

import hashlib
import json

from pydantic import BaseModel

from kora.ai import (
    categorizing,
    doc_answering,
    drafting,
    dsig_structured,
    guided_drafting,
    partner_drafting,
    questions,
    reminder_drafting,
    review_commentary,
    sales_drafting,
)

TENANT = "kora-finance"
MAX_TOKENS = 1024

TASKS: tuple[tuple[type[BaseModel], str], ...] = (
    (drafting.PieceExtraction, drafting.SYSTEM),
    (categorizing.StatementCategories, categorizing.SYSTEM),
    (questions.QuestionPlan, questions.SYSTEM),
    (review_commentary.ReviewCommentary, review_commentary.SYSTEM),
    (reminder_drafting.ReminderDrafts, reminder_drafting.SYSTEM),
    (guided_drafting.GuidedDraft, guided_drafting.SYSTEM),
    (sales_drafting.SalesDraft, sales_drafting.SYSTEM),
    (partner_drafting.PartnerDraft, partner_drafting.SYSTEM),
    (doc_answering.DocAnswer, doc_answering.SYSTEM),
)


def fingerprint_schema(schema: dict[str, object]) -> str:
    """Même forme canonique que la passerelle (clés triées, sans espaces)."""
    canonical = json.dumps(schema, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def render() -> str:
    entries = []
    for schema, system in TASKS:
        schema_id, version = dsig_structured.schema_ref(schema)
        entries.append(
            {
                "id": schema_id,
                "version": version,
                "tenants": [TENANT],
                "schema_sha256": fingerprint_schema(dsig_structured.json_schema(schema)),
                "instructions_sha256": hashlib.sha256(system.encode("utf-8")).hexdigest(),
                "max_tokens": MAX_TOKENS,
            }
        )
    return json.dumps({"version": 1, "schemas": entries}, indent=2, ensure_ascii=False) + "\n"
