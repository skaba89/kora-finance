"""Application, par une personne, d'une proposition d'écriture de l'IA (lot 7B).

Hors du paquet `kora.ai` à dessein : c'est le seul chemin par lequel une
proposition touche la comptabilité, et il part toujours des champs **soumis et
confirmés par l'utilisateur** (pré-remplis par la proposition, modifiables), jamais
de la réponse de l'IA elle-même. L'écriture est reconstruite par la saisie guidée
(mêmes règles, même TVA du dossier) et remplace le **brouillon** de l'écriture à
laquelle la pièce est jointe ; une écriture validée est refusée (contre-passation).
L'audit consigne les champs que la personne a modifiés par rapport à la proposition.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting import entries, guided
from kora.accounting.entries import Actor
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, NotFoundError
from kora.models.ai import AiProposal, ProposalStatus
from kora.models.attachments import Attachment
from kora.models.common import utcnow
from kora.models.ledger import JournalEntry

# Opérations qu'une pièce de dépense peut produire.
ALLOWED = frozenset({guided.Operation.FACTURE_FOURNISSEUR, guided.Operation.ACHAT_COMPTANT})


def _changed(
    proposal: dict[str, object], data: guided.GuidedData, built: guided.Built
) -> list[str]:
    submitted: dict[str, object] = {
        "operation": data.operation.value,
        "entry_date": data.entry_date.isoformat(),
        "amount": str(data.amount),
        "vat_included": data.vat_included,
        "nature_code": built.nature.code if built.nature else None,
        "reference": built.reference,
        "label": built.label,
    }
    return sorted(key for key, value in submitted.items() if proposal.get(key) != value)


def apply(
    session: Session, actor: Actor, attachment_id: uuid.UUID, data: guided.GuidedData
) -> JournalEntry:
    if data.operation not in ALLOWED:
        raise BusinessRuleError("Une pièce de dépense produit une facture ou un achat payé.")
    attachment = session.execute(
        select(Attachment).where(
            Attachment.id == attachment_id, Attachment.tenant_id == actor.company_id
        )
    ).scalar_one_or_none()
    if attachment is None:
        raise NotFoundError("Pièce introuvable.")
    proposal = session.execute(
        select(AiProposal)
        .where(AiProposal.tenant_id == actor.company_id, AiProposal.attachment_id == attachment_id)
        .with_for_update()
    ).scalar_one_or_none()
    if proposal is None or proposal.status != ProposalStatus.SUCCEEDED:
        raise ConflictError("Aucune proposition prête pour cette pièce.")
    if proposal.applied_at is not None:
        raise ConflictError("Cette proposition a déjà été appliquée.")
    built = guided.build(session, actor.company_id, data)
    proposal.applied_at = utcnow()
    proposal.applied_by_user_id = actor.user_id
    record_event(
        session,
        action="ai_proposal.applied",
        entity_type="journal_entry",
        entity_id=attachment.entry_id,
        payload={
            "proposal_id": str(proposal.id),
            "attachment_id": str(attachment.id),
            "modifie": _changed(proposal.proposal or {}, data, built),
        },
        actor_user_id=actor.user_id,
        ip_address=actor.ctx.ip_address,
    )
    # Une exécution d'agent en revue sur cette pièce (A04) est terminée par cet acte.
    from kora.ai.agents import pieces  # noqa: PLC0415  (cycle d'import)

    pieces.close_review_after_apply(session, actor.company_id, attachment.id, actor.user_id)
    # Brouillon uniquement (refus sinon) ; valide l'ensemble en une transaction.
    return entries.update_draft(
        session, actor, attachment.entry_id, built.entry_data(data.entry_date)
    )
