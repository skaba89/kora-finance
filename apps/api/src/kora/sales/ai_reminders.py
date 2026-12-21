"""Messages de relance rédigés par l'IA (lot 7F2).

Une fois par jour au plus, si le dossier l'a voulu (`ai/automation.py`), le worker
prépare un message pour chaque facture échue, relançable par email, qui n'en a pas
encore à son prochain niveau de relance. Un seul appel à l'IA pour tout le dossier ;
elle ne reçoit que le niveau et l'ancienneté du retard de chaque facture
(`kora.ai.reminder_drafting`). Les messages sont des modèles sans chiffre ; Kora y
place le client, la référence et l'échéance à l'affichage.

Rien n'est envoyé ici : une personne relit le message et crée la relance (4D), qui
reste le seul acte commercial. Aucune écriture comptable.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from kora.ai import automation, claude, provider, reminder_drafting
from kora.ai.proposals import reserve
from kora.audit.service import record_event
from kora.core.errors import KoraError
from kora.models.ai import AiReminderDraft
from kora.sales import reminders

logger = logging.getLogger(__name__)

MAX_TOKENS = 4096


@dataclass(frozen=True)
class Draft:
    invoice: reminders.OverdueInvoice
    message: str
    created_at: datetime


def _drafted(
    session: Session, company_id: uuid.UUID, invoices: list[reminders.OverdueInvoice]
) -> dict[tuple[uuid.UUID, int], AiReminderDraft]:
    if not invoices:
        return {}
    keys = [(i.document.id, i.next_level) for i in invoices]
    rows = session.execute(
        select(AiReminderDraft).where(
            AiReminderDraft.tenant_id == company_id,
            tuple_(AiReminderDraft.document_id, AiReminderDraft.level).in_(keys),
        )
    ).scalars()
    return {(row.document_id, row.level): row for row in rows}


def _candidates(
    session: Session, company_id: uuid.UUID, today: date
) -> list[reminders.OverdueInvoice]:
    """Factures échues relançables par email (adresse connue), du retard le plus ancien
    au plus récent."""
    return [
        invoice
        for invoice in reminders.overdue_invoices(session, company_id, today)
        if invoice.partner_email
    ]


def prepare(session: Session, company_id: uuid.UUID, today: date) -> int:
    """Exécutée par le worker (session liée au tenant). Renvoie le nombre de messages
    enregistrés."""
    user_id = automation.claim_scheduled(session, company_id, "reminder_drafts", today)
    if user_id is None:
        return 0
    candidates = _candidates(session, company_id, today)
    done = _drafted(session, company_id, candidates)
    todo = [c for c in candidates if (c.document.id, c.next_level) not in done]
    todo = todo[: reminder_drafting.MAX_INVOICES]
    if not todo:
        session.rollback()
        return 0
    try:
        reserve(company_id, user_id)
    except KoraError as exc:
        automation.skipped(session, "reminder_drafts", company_id, exc)
        return 0
    keys = {ref: (c.document.id, c.next_level) for ref, c in enumerate(todo, start=1)}
    cases = [
        reminder_drafting.ReminderCase(ref, c.next_level, c.days_late)
        for ref, c in enumerate(todo, start=1)
    ]
    session.rollback()  # rien n'est verrouillé pendant l'appel externe
    try:
        result = provider.structured(
            system=reminder_drafting.SYSTEM,
            user=reminder_drafting.user_prompt(cases),
            schema=reminder_drafting.ReminderDrafts,
            max_tokens=MAX_TOKENS,
        )
        kept = reminder_drafting.check_drafts(result.value, refs=list(keys))
    except (claude.ClaudeError, reminder_drafting.DraftRejected) as exc:
        logger.info(
            "Messages de relance IA non préparés",
            extra={"dossier": str(company_id), "code": getattr(exc, "code", "error")},
        )
        return 0
    for ref, message in kept.items():
        document_id, level = keys[ref]
        session.execute(
            insert(AiReminderDraft)
            .values(
                id=uuid.uuid4(),
                tenant_id=company_id,
                document_id=document_id,
                level=level,
                message=message,
                model=result.model[:64],
            )
            .on_conflict_do_nothing(index_elements=["tenant_id", "document_id", "level"])
        )
    record_event(
        session,
        action="ai_reminder_drafts.prepared",
        entity_type="ai_automation_settings",
        entity_id=company_id,
        payload={
            "factures": len(todo),
            "messages": len(kept),
            "modele": result.model,
            "jetons": result.input_tokens + result.output_tokens,
        },
        actor_user_id=user_id,
        ip_address=None,
    )
    session.commit()
    return len(kept)


def drafts(session: Session, company_id: uuid.UUID, today: date) -> list[Draft]:
    """Messages prêts pour les factures encore échues, au niveau de leur prochaine
    relance, champs remplis par Kora."""
    candidates = _candidates(session, company_id, today)
    done = _drafted(session, company_id, candidates)
    ready = []
    for invoice in candidates:
        row = done.get((invoice.document.id, invoice.next_level))
        if row is None:
            continue
        due = invoice.document.due_on
        message = reminder_drafting.fill(
            row.message,
            client=invoice.partner_name,
            facture=reminders._numero_affichage(invoice.document),
            echeance=due.strftime("%d/%m/%Y") if due else "",
        )
        ready.append(Draft(invoice=invoice, message=message, created_at=row.created_at))
    return ready
