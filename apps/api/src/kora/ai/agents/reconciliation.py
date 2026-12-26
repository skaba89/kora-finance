"""A05 — agent de rapprochement d'un relevé importé (sans modèle de langage).

Après l'import d'un relevé, l'agent passe chaque ligne en attente au moteur de
rapprochement 3C (`treasury/reconciliation.propose_candidates` : même compte, montant
strictement égal, direction cohérente, mouvement jamais rapproché, ± 180 jours) et
classe le résultat :

- **paire nette** : un seul candidat assez proche (écart de dates ≤ 3 jours), ou un
  premier candidat qui devance le second d'au moins `MARGIN` points, et que personne
  d'autre ne revendique dans le relevé (dédoublonnage : un mouvement visé par deux
  lignes rend les deux lignes ambiguës) ;
- **ambiguë** : plusieurs candidats trop proches, ou mouvement disputé ;
- **sans candidat** : rien de comparable — à traiter à la main (mouvement à créer).

Il dépose **une seule proposition** par relevé (outil `rapprochements.proposer`), avec
pour chaque paire le score, l'écart de dates et la raison en clair ; les cas ambigus
et sans candidat sont listés sans être proposés. Rien n'est rapproché par l'agent.

L'approbation (permission `treasury:manage`, comme la confirmation 3C) confirme chaque
paire par `reconciliation.confirm_match`, au nom de la personne qui approuve : mêmes
verrous, même audit par ligne, réversible par le dé-rapprochement. La version de la
proposition est l'empreinte des lignes du relevé et des mouvements du compte : si l'une
change avant la décision (ligne rapprochée à la main, mouvement ajouté), la proposition
est périmée et rien n'est appliqué.

Aucun appel de modèle (budget d'appels nul) : des règles exactes avant toute IA,
comme le veut le cadrage A05.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from kora.accounting.entries import Actor
from kora.ai.agents import executor, proposals, runs, tools
from kora.core.errors import KoraError
from kora.models.treasury import (
    BankStatement,
    BankStatementLine,
    FinancialMovement,
    StatementLineStatus,
)
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module
from kora.tenancy.permissions import Permission
from kora.treasury import reconciliation

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from kora.models.agents import AiAgentProposal
    from kora.models.identity import User

AGENT = "releves.rapprochement"
VERSION = 1
POLICY = "2026-12-26.rapprochement.v1"
TOOL = "rapprochements.proposer"
KIND = "rapprochements_releve"
TARGET = "bank_statement"
# Lignes examinées par exécution (plafond des outils) ; au-delà, signalé comme tronqué.
MAX_LINES = 200
# Écart de score minimal entre le premier et le second candidat pour une paire nette.
MARGIN = 10
# Score minimal d'une paire nette : écart de dates ≤ 3 jours (voir `_score` en 3C).
MIN_SCORE = 18


def subject(statement_id: uuid.UUID) -> str:
    return f"statement:{statement_id}"


def spec(statement_id: uuid.UUID, user_id: uuid.UUID) -> runs.RunSpec:
    return runs.RunSpec(
        agent=AGENT,
        version=VERSION,
        subject_key=subject(statement_id),
        policy_version=POLICY,
        model_digest=None,
        snapshot={"statement_id": str(statement_id)},
        requested_by=user_id,
        max_steps=2,
        max_calls=0,
    )


# --- Analyse déterministe ---------------------------------------------------------------


@dataclass(frozen=True)
class Analysis:
    pairs: list[dict[str, Any]]
    ambiguous: list[dict[str, Any]]
    unmatched: list[dict[str, Any]]
    truncated: bool


def _reasons(days_apart: int, score: int) -> list[str]:
    reasons = ["montant identique", "même compte", "sens cohérent"]
    reasons.append("même date" if days_apart == 0 else f"{days_apart} jour(s) d'écart")
    date_points = 30 if days_apart == 0 else 18 if days_apart <= 3 else 8 if days_apart <= 7 else 0
    if score > date_points:
        reasons.append("mot commun dans les libellés")
    return reasons


def analyse(session: Session, tenant_id: uuid.UUID, statement_id: uuid.UUID) -> Analysis:
    lines = list(
        session.execute(
            select(BankStatementLine.id)
            .where(
                BankStatementLine.tenant_id == tenant_id,
                BankStatementLine.statement_id == statement_id,
                BankStatementLine.status == StatementLineStatus.PENDING.value,
            )
            .order_by(BankStatementLine.line_no)
            .limit(MAX_LINES + 1)
        ).scalars()
    )
    truncated = len(lines) > MAX_LINES
    best: list[tuple[reconciliation.LineCandidates, reconciliation.CandidateRow | None]] = []
    claims: dict[uuid.UUID, int] = {}
    for line_id in lines[:MAX_LINES]:
        found = reconciliation.propose_candidates(session, tenant_id, statement_id, line_id)
        top = found.candidates[0] if found.candidates else None
        clear = top is not None and top.score >= MIN_SCORE
        if clear and top is not None and len(found.candidates) > 1:
            clear = top.score - found.candidates[1].score >= MARGIN
        best.append((found, top if clear else None))
        if top is not None:
            claims[top.id] = claims.get(top.id, 0) + 1
    pairs: list[dict[str, Any]] = []
    ambiguous: list[dict[str, Any]] = []
    unmatched: list[dict[str, Any]] = []
    for found, chosen in best:
        line = {
            "line_id": str(found.line_id),
            "line_no": found.line_no,
            "value_date": found.value_date,
            "amount": str(found.amount),
            "label": found.label,
        }
        if not found.candidates:
            unmatched.append(line)
        elif chosen is None or claims.get(chosen.id, 0) > 1:
            ambiguous.append({**line, "candidates": len(found.candidates)})
        else:
            pairs.append(
                {
                    **line,
                    "movement_id": str(chosen.id),
                    "movement_date": chosen.movement_date,
                    "movement_label": chosen.label,
                    "entry_number": chosen.entry_number,
                    "score": chosen.score,
                    "days_apart": chosen.days_apart,
                    "reasons": _reasons(chosen.days_apart, chosen.score),
                }
            )
    return Analysis(pairs, ambiguous, unmatched, truncated)


def statement_version(
    session: Session, tenant_id: uuid.UUID, statement_id: uuid.UUID | None
) -> str | None:
    """Empreinte de ce qui décide des paires : état des lignes du relevé et mouvements du
    compte. Relevé introuvable (autre dossier, supprimé) : None, donc proposition périmée."""
    if statement_id is None:
        return None
    statement = session.execute(
        select(BankStatement).where(
            BankStatement.tenant_id == tenant_id, BankStatement.id == statement_id
        )
    ).scalar_one_or_none()
    if statement is None:
        return None
    digest = hashlib.sha256()
    for line_id, status, matched in session.execute(
        select(
            BankStatementLine.id, BankStatementLine.status, BankStatementLine.matched_movement_id
        )
        .where(
            BankStatementLine.tenant_id == tenant_id,
            BankStatementLine.statement_id == statement_id,
        )
        .order_by(BankStatementLine.id)
    ):
        digest.update(f"{line_id}:{status}:{matched};".encode())
    count, latest = session.execute(
        select(func.count(), func.max(FinancialMovement.created_at)).where(
            FinancialMovement.tenant_id == tenant_id,
            FinancialMovement.financial_account_id == statement.financial_account_id,
        )
    ).one()
    digest.update(f"movements:{count}:{latest.isoformat() if latest else '-'}".encode())
    return digest.hexdigest()


# --- Outil « brouillon » -----------------------------------------------------------------


class ProposeArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    statement_id: str = Field(
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
    )


def _propose(call: tools.ToolCall, arguments: ProposeArguments) -> tools.Draft:
    """Recalcule l'analyse côté serveur (rien n'est repris des arguments sauf
    l'identifiant du relevé, relu dans le dossier courant)."""
    statement_id = uuid.UUID(arguments.statement_id)
    version = statement_version(call.session, call.tenant_id, statement_id)
    if version is None:
        raise tools.ToolDenied("statement_not_found")
    result = analyse(call.session, call.tenant_id, statement_id)
    return tools.Draft(
        kind=KIND,
        target_type=TARGET,
        target_id=statement_id,
        target_version=version,
        payload={
            "statement_id": str(statement_id),
            "pairs": result.pairs,
            "ambiguous": result.ambiguous,
            "unmatched": result.unmatched,
            "truncated": result.truncated,
        },
        required_permission=Permission.TREASURY_MANAGE,
    )


tools.register_tool(
    tools.Tool(
        name=TOOL,
        version=1,
        arguments=ProposeArguments,
        permission=Permission.TREASURY_READ,
        effect=tools.EffectClass.DRAFT,
        max_rows=1,
        timeout_seconds=20.0,
        handler=_propose,
        description="Propose les rapprochements nets d'un relevé (règles 3C, sans modèle).",
    )
)


# --- Approbation : la confirmation 3C, au nom de la personne qui approuve ---------------


def _apply(session: Session, tenant_id: uuid.UUID, proposal: AiAgentProposal, user: User) -> None:
    require_enabled_module(session, tenant_id, Module.TREASURY)
    statement_id = uuid.UUID(str(proposal.payload["statement_id"]))
    if proposal.target_id != statement_id:
        raise RuntimeError("proposition incohérente : relevé du contenu ≠ objet visé")
    actor = Actor(tenant_id, user.id)
    for pair in proposal.payload["pairs"]:
        reconciliation.confirm_match(
            session,
            actor,
            statement_id,
            uuid.UUID(str(pair["line_id"])),
            uuid.UUID(str(pair["movement_id"])),
        )


proposals.register_target(TARGET, statement_version)
proposals.register_applier(KIND, _apply)


# --- Agent -------------------------------------------------------------------------------


@executor.register(AGENT, VERSION, tools_allowed=frozenset({TOOL}))
def reconcile(context: executor.AgentContext) -> executor.Outcome:
    statement_id = uuid.UUID(str(context.run.input_snapshot["statement_id"]))
    context.step()
    try:
        result = analyse(context.session, context.run.tenant_id, statement_id)
    except KoraError as exc:
        raise executor.AgentRefusal(exc.code) from exc
    detail = {
        "pairs": len(result.pairs),
        "ambiguous": len(result.ambiguous),
        "unmatched": len(result.unmatched),
        "truncated": result.truncated,
    }
    if not result.pairs:
        context.record("analysis", detail)
        return "succeeded"  # rien de net à proposer : l'écran 3C reste le chemin
    context.record("analysis", detail)
    context.call_tool(TOOL, {"statement_id": str(statement_id)})
    return "waiting_review"


def submit_after_import(
    session: Session, *, company_id: uuid.UUID, user_id: uuid.UUID, statement_id: uuid.UUID
) -> bool:
    """Crée l'exécution après un import (orchestrateur actif). Faux si rien n'est créé."""
    submitted = executor.submit(session, company_id, spec(statement_id, user_id))
    session.commit()
    return submitted is not None and submitted[1]
