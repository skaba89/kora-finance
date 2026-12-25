"""A04 — premier agent : préparation d'une pièce de dépense (lecture puis proposition).

Quand le dossier a choisi « préparer l'écriture à partir des pièces » (7F1) et que
l'orchestrateur est actif (`KORA_AI_AGENTS_ENABLED`), le dépôt d'une pièce crée une
exécution durable de cet agent au lieu d'enchaîner deux tâches de fond :

1. lecture de la pièce par la passerelle DSIG (7A) — un appel de modèle ;
2. proposition d'écriture à partir du seul texte reconnu (7B) — un appel de modèle ;
3. fin en « à revoir » : la personne ouvre la pièce, vérifie et complète les champs
   (compte fournisseur ou de trésorerie) et applique au **brouillon** par le chemin
   existant (`accounting/ai_apply.py`), qui clôt alors la revue de l'exécution.

L'agent ne choisit rien : c'est une suite fixe, sans outil, qui réutilise exactement les
fonctions des demandes faites d'un clic (mêmes contrôles, même audit, mêmes plafonds de
coût, au nom de la personne qui a déposé la pièce). Ce que l'orchestrateur ajoute :
reprise après une panne du worker, réessais bornés des erreurs passagères, budget
(3 étapes, 3 appels, réessais compris), plage hors pointe, journal, et **une seule
génération à la fois** sur le serveur de modèles (`slot.generation_slot`). Rien n'est
validé ni appliqué ici.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, NoReturn

from sqlalchemy import select

from kora.ai import drafting, reading
from kora.ai import proposals as ai_proposals
from kora.ai.agents import executor, runs
from kora.ai.agents.slot import generation_slot
from kora.core.config import get_settings
from kora.core.errors import KoraError, NotFoundError, TooManyRequestsError
from kora.models.agents import AiAgentRun, RunStatus
from kora.models.ai import AiProposal, AttachmentReading, ProposalStatus, ReadingStatus
from kora.models.common import utcnow

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

AGENT = "pieces.preparation"
VERSION = 1
# Version de la politique figée sur chaque exécution (consignes et schéma 7B inchangés).
POLICY = "2026-12-22.pieces.v1"
# Erreurs passagères : réessai différé. Toute autre erreur est définitive.
RETRYABLE = frozenset(
    {
        "unavailable",
        "busy",
        "timeout",
        "rate_limited",
        "overloaded",
        "storage_unavailable",
        "generation_busy",
        "in_progress",
    }
)


def subject(attachment_id: uuid.UUID) -> str:
    return f"attachment:{attachment_id}"


def spec(attachment_id: uuid.UUID, entry_id: uuid.UUID, user_id: uuid.UUID) -> runs.RunSpec:
    return runs.RunSpec(
        agent=AGENT,
        version=VERSION,
        subject_key=subject(attachment_id),
        policy_version=POLICY,
        model_digest=None,
        snapshot={"attachment_id": str(attachment_id), "entry_id": str(entry_id)},
        requested_by=user_id,
        # Cadrage A03 : 3 étapes, 3 appels. Le chemin normal en prend 2 ; le budget
        # couvre toutes les tentatives, donc un seul appel peut être refait.
        max_steps=3,
        max_calls=3,
    )


def _natures() -> list[drafting.NatureOption]:
    from kora.accounting import guided  # noqa: PLC0415  (cycle d'import, comme le worker)

    return [
        drafting.NatureOption(n.code, n.label, n.vat_possible)
        for n in guided.natures()
        if n.sense == guided.Sense.CHARGE
    ]


def _fail(code: str | None) -> NoReturn:
    code = code or "error"
    if code in RETRYABLE:
        raise executor.RetryableAgentError(code)
    raise executor.AgentRefusal(code)


def _reading(
    session: Session, tenant_id: uuid.UUID, attachment_id: uuid.UUID
) -> AttachmentReading | None:
    return session.execute(
        select(AttachmentReading).where(
            AttachmentReading.tenant_id == tenant_id,
            AttachmentReading.attachment_id == attachment_id,
        )
    ).scalar_one_or_none()


def _proposal(
    session: Session, tenant_id: uuid.UUID, attachment_id: uuid.UUID
) -> AiProposal | None:
    session.expire_all()
    return ai_proposals.find(session, tenant_id, attachment_id)


def _kora_error(exc: KoraError) -> NoReturn:
    if isinstance(exc, NotFoundError):
        raise executor.AgentRefusal("attachment_not_found") from exc
    if isinstance(exc, TooManyRequestsError):
        raise executor.RetryableAgentError("rate_limited") from exc
    raise executor.AgentRefusal(exc.code) from exc


def _read(context: executor.AgentContext, user_id: uuid.UUID, attachment_id: uuid.UUID) -> None:
    session, tenant_id = context.session, context.run.tenant_id
    session.expire_all()
    current = _reading(session, tenant_id, attachment_id)
    if current is not None and current.status == ReadingStatus.SUCCEEDED:
        return
    context.step(calls=1)
    timeout = get_settings().ai_gateway_timeout_seconds + 60
    context.heartbeat(at_least_seconds=timeout)
    with generation_slot(timeout):
        try:
            requested = reading.request(
                session,
                company_id=tenant_id,
                user_id=user_id,
                ip_address=None,
                attachment_id=attachment_id,
            )
        except KoraError as exc:
            session.rollback()
            _kora_error(exc)
        if requested.enqueue:
            reading.perform(session, requested.reading.id)
        elif requested.reading.status == ReadingStatus.PENDING:
            raise executor.RetryableAgentError("in_progress")  # lecture déjà en cours ailleurs
    session.expire_all()
    done = _reading(session, tenant_id, attachment_id)
    if done is None or done.status != ReadingStatus.SUCCEEDED:
        _fail(done.error_code if done is not None else "attachment_not_found")


def _propose(context: executor.AgentContext, user_id: uuid.UUID, attachment_id: uuid.UUID) -> None:
    session, tenant_id = context.session, context.run.tenant_id
    current = _proposal(session, tenant_id, attachment_id)
    if current is not None and current.status == ProposalStatus.SUCCEEDED:
        return
    context.step(calls=1)
    timeout = 3 * get_settings().ai_claude_timeout_seconds + 60
    context.heartbeat(at_least_seconds=timeout)
    with generation_slot(timeout):
        try:
            requested = ai_proposals.request(
                session,
                company_id=tenant_id,
                user_id=user_id,
                ip_address=None,
                attachment_id=attachment_id,
            )
        except KoraError as exc:
            session.rollback()
            _kora_error(exc)
        if requested.enqueue:
            ai_proposals.perform(session, requested.proposal.id, _natures())
        elif requested.proposal.status == ProposalStatus.PENDING:
            raise executor.RetryableAgentError("in_progress")
    done = _proposal(session, tenant_id, attachment_id)
    if done is None or done.status != ProposalStatus.SUCCEEDED:
        _fail(done.error_code if done is not None else "error")


@executor.register(AGENT, VERSION)
def prepare(context: executor.AgentContext) -> executor.Outcome:
    run = context.run
    user_id = run.requested_by_user_id
    if user_id is None:
        raise executor.AgentRefusal("no_requester")
    attachment_id = uuid.UUID(str(run.input_snapshot["attachment_id"]))
    _read(context, user_id, attachment_id)
    context.heartbeat()
    _propose(context, user_id, attachment_id)
    context.heartbeat()
    return "waiting_review"  # la proposition attend la personne


def submit_after_upload(
    session: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    attachment_id: uuid.UUID,
    entry_id: uuid.UUID,
) -> bool:
    """Crée l'exécution après un dépôt (orchestrateur actif). Faux si rien n'est créé :
    coupe-circuit, module coupé, plafond du jour atteint (journalisé par l'appelant)."""
    submitted = executor.submit(session, company_id, spec(attachment_id, entry_id, user_id))
    session.commit()
    return submitted is not None and submitted[1]


def close_review_after_apply(
    session: Session, company_id: uuid.UUID, attachment_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    """La personne a appliqué la proposition au brouillon : l'exécution en revue est
    terminée (dans la transaction de l'application, sans commit ici)."""
    run_id = session.execute(
        select(AiAgentRun.id).where(
            AiAgentRun.tenant_id == company_id,
            AiAgentRun.agent == AGENT,
            AiAgentRun.subject_key == subject(attachment_id),
            AiAgentRun.status == RunStatus.WAITING_REVIEW,
        )
    ).scalar_one_or_none()
    if run_id is not None:
        runs.review_done(session, company_id, run_id, user_id, utcnow())
