"""Application, par une personne, d'une contrepartie proposée par l'IA (lot 7C).

Hors du paquet `kora.ai` à dessein : c'est le seul chemin par lequel la
catégorisation d'un relevé touche la comptabilité, toujours sur le clic d'une
personne et pour **une** ligne, avec le compte **qu'elle confirme** (la proposition
ou un autre). L'opération reprend les chemins existants : mouvement de trésorerie
(écriture validée, mêmes contrôles) puis rapprochement explicite de la ligne.

Une ligne ne peut être appliquée qu'une fois : la proposition est verrouillée puis
marquée dans la même transaction que le mouvement ; une seconde demande
concurrente attend ce verrou et est refusée.

Type de mouvement déduit, à valider par un expert-comptable guinéen : entrée de
fonds → dépôt ; sortie vers un compte 631 (frais bancaires) → frais ; autre sortie
→ retrait.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.entries import Actor
from kora.audit.service import record_event
from kora.core.errors import ConflictError, NotFoundError
from kora.models.accounting import Account
from kora.models.ai import AiStatementCategorization, ProposalStatus
from kora.models.treasury import BankStatement, BankStatementLine, StatementLineStatus
from kora.treasury import reconciliation, service


def _kind(amount: int, counterpart: Account) -> str:
    if amount > 0:
        return "DEPOT"
    return "FRAIS" if counterpart.number.startswith("631") else "RETRAIT"


def apply_line(
    session: Session,
    actor: Actor,
    statement_id: uuid.UUID,
    line_id: uuid.UUID,
    counterpart_account_id: uuid.UUID,
) -> BankStatementLine:
    statement = session.execute(
        select(BankStatement).where(
            BankStatement.id == statement_id, BankStatement.tenant_id == actor.company_id
        )
    ).scalar_one_or_none()
    if statement is None:
        raise NotFoundError("Relevé introuvable.")
    row = session.execute(
        select(AiStatementCategorization)
        .where(
            AiStatementCategorization.tenant_id == actor.company_id,
            AiStatementCategorization.statement_id == statement_id,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if row is None or row.status != ProposalStatus.SUCCEEDED:
        raise ConflictError("Aucune catégorisation prête pour ce relevé.")
    proposal = (row.proposals or {}).get(str(line_id))
    if proposal is None:
        raise NotFoundError("Aucune proposition pour cette ligne.")
    if proposal.get("applied_movement_id"):
        raise ConflictError("Cette proposition a déjà été appliquée.")
    line = session.execute(
        select(BankStatementLine).where(
            BankStatementLine.id == line_id,
            BankStatementLine.statement_id == statement_id,
            BankStatementLine.tenant_id == actor.company_id,
        )
    ).scalar_one_or_none()
    if line is None:
        raise NotFoundError("Ligne de relevé introuvable.")
    if line.status != StatementLineStatus.PENDING.value:
        raise ConflictError("Cette ligne n'est plus en attente de rapprochement.")
    counterpart = session.execute(
        select(Account).where(
            Account.id == counterpart_account_id, Account.tenant_id == actor.company_id
        )
    ).scalar_one_or_none()
    if counterpart is None:
        raise NotFoundError("Compte introuvable dans le plan comptable du dossier.")

    # Marque posée dans la transaction du mouvement : validée ensemble, ou pas du tout.
    movement_id = uuid.uuid4()
    row.proposals = {
        **(row.proposals or {}),
        str(line_id): {**proposal, "applied_movement_id": str(movement_id)},
    }
    record_event(
        session,
        action="ai_categorization.applied",
        entity_type="bank_statement_line",
        entity_id=line.id,
        payload={
            "releve": statement.filename,
            "ligne": line.line_no,
            "compte_propose": proposal.get("account_number"),
            "compte_retenu": counterpart.number,
            "modifie": proposal.get("account_id") != str(counterpart.id),
        },
        actor_user_id=actor.user_id,
        ip_address=actor.ctx.ip_address,
    )
    movement = service.record_movement(
        session,
        actor,
        statement.financial_account_id,
        service.MovementData(
            kind=_kind(line.amount, counterpart),
            amount=abs(line.amount),
            movement_date=line.value_date,
            label=line.label,
            counterpart_account_id=counterpart.id,
            reference=line.reference,
        ),
        movement_id=movement_id,
    )
    return reconciliation.confirm_match(session, actor, statement_id, line.id, movement.id)
