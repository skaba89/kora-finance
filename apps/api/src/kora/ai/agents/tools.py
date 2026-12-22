"""Catalogue fermé des outils des agents (A03b) et leur appel contrôlé côté serveur.

Un modèle ne fait que *demander* un outil par son nom, avec des arguments : tout ce qu'il
écrit est non fiable. Chaque appel est donc décidé ici, indépendamment de lui :

1. l'outil existe dans le catalogue (inscrit dans le code, jamais lu en base) ;
2. l'agent a le droit de l'utiliser (liste déclarée à son inscription) ;
3. l'exécution est toujours tenue par ce worker et son budget le permet (une étape par
   appel, décomptée avant) ;
4. le dossier est actif, le module « ai » activé, et la personne pour qui l'agent
   travaille existe, est active et détient encore la permission de l'outil ;
5. les arguments respectent le schéma strict de l'outil (champs inconnus refusés,
   taille bornée) ;
6. l'outil s'exécute sous délai (`statement_timeout`) et dans la session du dossier
   (RLS) : il ne peut lire qu'à travers les requêtes écrites dans le code, jamais de SQL
   produit par le modèle, jamais le réseau ni un shell ;
7. le résultat est tronqué à `max_rows` lignes ;
8. l'appel est consigné dans le journal de l'exécution — nom, issue, empreinte des
   arguments, nombre de lignes — sans les arguments eux-mêmes ni le résultat.

Deux classes d'effet seulement : `read` (lecture) et `draft` (proposition écrite dans
`ai_agent_proposals`, rien d'autre). Une action réelle (écriture validée, envoi, clôture,
suppression, export) n'est jamais un outil d'agent : elle passe par l'approbation d'une
personne (`proposals.approve`) puis par la route métier habituelle.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any, NoReturn

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from kora.ai.agents import runs
from kora.models.accounting import Account
from kora.models.agents import AiAgentProposal, AiAgentRun, ProposalStatus
from kora.models.common import utcnow
from kora.models.identity import Company, User
from kora.tenancy.access import resolve_role
from kora.tenancy.module_config import effective_modules
from kora.tenancy.modules import Module, ModuleStatus
from kora.tenancy.permissions import Permission, permissions_for

if TYPE_CHECKING:
    from kora.ai.agents.executor import AgentContext

# Taille maximale des arguments sérialisés : un modèle ne peut pas faire passer un
# document entier, ni épuiser la mémoire, par les arguments d'un outil.
MAX_ARGUMENT_BYTES = 4096
MAX_ROWS_CEILING = 200
MAX_TIMEOUT_SECONDS = 30.0


class EffectClass(StrEnum):
    READ = "read"
    DRAFT = "draft"


class ToolDenied(Exception):  # noqa: N818  (refus métier, consigné avec son code)
    """Appel d'outil refusé par le serveur. Le code est sûr à renvoyer au modèle : il ne
    contient ni argument, ni donnée, ni détail de validation."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Draft:
    """Ce qu'un outil `draft` propose : enregistré tel quel dans `ai_agent_proposals`."""

    kind: str
    target_type: str
    target_id: uuid.UUID | None
    target_version: str | None
    payload: dict[str, Any]
    required_permission: Permission
    approvals_required: int = 1


@dataclass(frozen=True)
class ToolCall:
    """Ce que reçoit le code d'un outil : la session du dossier, le dossier, et la limite
    de lignes à demander (max_rows + 1, pour savoir si le résultat est tronqué)."""

    session: Session
    tenant_id: uuid.UUID
    run_id: uuid.UUID
    limit: int


@dataclass(frozen=True)
class ToolResult:
    rows: list[dict[str, Any]] = field(default_factory=list)
    truncated: bool = False
    proposal_id: uuid.UUID | None = None


ReadHandler = Callable[[ToolCall, Any], list[dict[str, Any]]]
DraftHandler = Callable[[ToolCall, Any], Draft]


@dataclass(frozen=True)
class Tool:
    name: str
    version: int
    arguments: type[BaseModel]
    permission: Permission
    effect: EffectClass
    max_rows: int
    timeout_seconds: float
    handler: ReadHandler | DraftHandler
    description: str = ""


_CATALOGUE: dict[str, Tool] = {}


def register_tool(tool: Tool) -> Tool:
    """Inscrit un outil au catalogue ; refuse tout ce qui sortirait du cadre."""
    if tool.name in _CATALOGUE:
        raise RuntimeError(f"outil déjà inscrit : {tool.name}")
    if not isinstance(tool.effect, EffectClass):
        raise RuntimeError(f"classe d'effet inconnue pour {tool.name}")
    if not 1 <= tool.max_rows <= MAX_ROWS_CEILING:
        raise RuntimeError(f"max_rows hors bornes pour {tool.name}")
    if not 0 < tool.timeout_seconds <= MAX_TIMEOUT_SECONDS:
        raise RuntimeError(f"délai hors bornes pour {tool.name}")
    config = tool.arguments.model_config
    if config.get("extra") != "forbid" or not config.get("strict"):
        raise RuntimeError(f"schéma d'arguments non strict pour {tool.name}")
    _CATALOGUE[tool.name] = tool
    return tool


def catalogue() -> Mapping[str, Tool]:
    return dict(_CATALOGUE)


def arguments_digest(run_id: uuid.UUID, tool: str, arguments: Mapping[str, Any]) -> str:
    canonical = json.dumps(arguments, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(f"{run_id}|{tool}|{canonical}".encode()).hexdigest()


def invoke(
    context: AgentContext, allowed: frozenset[str], name: str, raw_arguments: object
) -> ToolResult:
    """Appelle l'outil `name` pour l'exécution de `context`, après tous les contrôles.

    `ToolDenied` en cas de refus (consigné), `runs.LeaseLost` si le worker a perdu la
    main, `runs.BudgetExhausted` si le budget d'étapes est épuisé."""
    session, run = context.session, context.run
    tool = _CATALOGUE.get(name) if isinstance(name, str) else None
    if tool is None:
        _deny(context, "unknown_tool", name=None)
    if name not in allowed:
        _deny(context, "tool_not_allowed", name=name)
    context.step()
    _authorize(session, run, tool, context)
    arguments = _validate(context, tool, raw_arguments)
    digest = arguments_digest(run.id, tool.name, arguments.model_dump(mode="json"))
    started = time.monotonic()
    result = _run(context, tool, arguments, digest)
    _journal(
        context,
        kind="tool_call",
        detail={
            "tool": tool.name,
            "version": tool.version,
            "effect": tool.effect.value,
            "arguments_sha256": digest,
            "rows": len(result.rows),
            "truncated": result.truncated,
            "proposal": str(result.proposal_id) if result.proposal_id else None,
            "ms": int((time.monotonic() - started) * 1000),
        },
    )
    session.commit()
    return result


def _deny(context: AgentContext, code: str, *, name: str | None) -> NoReturn:
    session = context.session
    session.rollback()
    _journal(context, kind="tool_denied", detail={"code": code, "tool": _safe_name(name)})
    session.commit()
    raise ToolDenied(code)


def _safe_name(name: object) -> str | None:
    """Nom d'outil consignable : seul un nom du catalogue est recopié tel quel ; un nom
    inventé par le modèle pourrait porter une injection ou une donnée."""
    return name if isinstance(name, str) and name in _CATALOGUE else None


def _journal(context: AgentContext, *, kind: str, detail: dict[str, Any]) -> None:
    run = context.run
    runs.record(
        context.session, run.tenant_id, run.id, context.worker, utcnow(), kind=kind, detail=detail
    )


def _authorize(session: Session, run: AiAgentRun, tool: Tool, context: AgentContext) -> None:
    """Revalide à chaque appel ce qui a pu changer depuis la création de l'exécution."""
    company = session.get(Company, run.tenant_id)
    if company is None or company.archived_at is not None:
        _deny(context, "dossier_inactive", name=tool.name)
    if effective_modules(session, run.tenant_id)[Module.AI] != ModuleStatus.ENABLED:
        _deny(context, "module_disabled", name=tool.name)
    user = session.get(User, run.requested_by_user_id) if run.requested_by_user_id else None
    if user is None or not user.is_active:
        _deny(context, "requester_inactive", name=tool.name)
    role = resolve_role(session, user, run.tenant_id)
    if role is None or tool.permission not in permissions_for(role):
        _deny(context, "permission_denied", name=tool.name)


def _validate(context: AgentContext, tool: Tool, raw: object) -> BaseModel:
    if not isinstance(raw, dict):
        _deny(context, "invalid_arguments", name=tool.name)
    try:
        size = len(json.dumps(raw, default=str).encode())
    except (TypeError, ValueError):
        _deny(context, "invalid_arguments", name=tool.name)
    if size > MAX_ARGUMENT_BYTES:
        _deny(context, "arguments_too_large", name=tool.name)
    try:
        return tool.arguments.model_validate(raw)
    except ValidationError:
        # Le détail de validation n'est ni consigné ni renvoyé : il recopie l'entrée.
        _deny(context, "invalid_arguments", name=tool.name)


def _run(context: AgentContext, tool: Tool, arguments: BaseModel, digest: str) -> ToolResult:
    session, run = context.session, context.run
    call = ToolCall(
        session=session, tenant_id=run.tenant_id, run_id=run.id, limit=tool.max_rows + 1
    )
    previous = session.execute(select(func.current_setting("statement_timeout"))).scalar_one()
    milliseconds = str(int(tool.timeout_seconds * 1000))
    session.execute(select(func.set_config("statement_timeout", milliseconds, True)))
    try:
        produced = tool.handler(call, arguments)
    except OperationalError as exc:
        if "statement timeout" not in str(exc.orig):
            raise
        _deny(context, "tool_timeout", name=tool.name)
    session.execute(select(func.set_config("statement_timeout", previous, True)))
    if tool.effect is EffectClass.READ:
        rows = list(produced) if isinstance(produced, list) else []
        return ToolResult(rows=rows[: tool.max_rows], truncated=len(rows) > tool.max_rows)
    if not isinstance(produced, Draft):
        raise TypeError(f"l'outil {tool.name} doit renvoyer un Draft")
    return ToolResult(proposal_id=_propose(session, run, tool, produced, digest))


def _propose(session: Session, run: AiAgentRun, tool: Tool, draft: Draft, digest: str) -> uuid.UUID:
    """Enregistre la proposition une seule fois : rejouer le même appel renvoie la même."""
    if not 1 <= draft.approvals_required <= 2:
        raise ValueError("approvals_required doit valoir 1 ou 2")
    inserted = session.execute(
        insert(AiAgentProposal)
        .values(
            id=uuid.uuid4(),
            tenant_id=run.tenant_id,
            run_id=run.id,
            tool=tool.name,
            kind=draft.kind,
            target_type=draft.target_type,
            target_id=draft.target_id,
            target_version=draft.target_version,
            payload=draft.payload,
            idempotency_key=digest,
            required_permission=draft.required_permission.value,
            approvals_required=draft.approvals_required,
            status=ProposalStatus.PENDING,
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        .on_conflict_do_nothing(index_elements=["tenant_id", "idempotency_key"])
        .returning(AiAgentProposal.id)
    ).scalar_one_or_none()
    if inserted is not None:
        return inserted
    return session.execute(
        select(AiAgentProposal.id).where(
            AiAgentProposal.tenant_id == run.tenant_id,
            AiAgentProposal.idempotency_key == digest,
        )
    ).scalar_one()


# --- Outils inscrits -------------------------------------------------------------------


class ListAccountsArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    # Préfixe de numéro de compte : chiffres uniquement, rien d'autre ne passe.
    prefix: str = Field(pattern=r"^[0-9]{1,8}$")


def _list_accounts(call: ToolCall, arguments: ListAccountsArguments) -> list[dict[str, Any]]:
    rows = call.session.execute(
        select(Account.number, Account.label)
        .where(
            Account.tenant_id == call.tenant_id,
            Account.is_active.is_(True),
            Account.number.startswith(arguments.prefix, autoescape=True),
        )
        .order_by(Account.number)
        .limit(call.limit)
    ).all()
    return [{"number": number, "label": label} for number, label in rows]


register_tool(
    Tool(
        name="comptes.lister",
        version=1,
        arguments=ListAccountsArguments,
        permission=Permission.ACCOUNTS_READ,
        effect=EffectClass.READ,
        max_rows=50,
        timeout_seconds=2.0,
        handler=_list_accounts,
        description="Comptes actifs du plan du dossier dont le numéro commence par un préfixe.",
    )
)
