"""A06 — agent de recouvrement : liste quotidienne des relances à faire (sans modèle).

Chaque jour, si l'orchestrateur est actif et que le dossier a choisi les messages de
relance (`reminder_drafts`, 7F2), une exécution par dossier et par jour (sujet
`recouvrement:<date>`, unicité en base) relit les factures échues et non soldées
(`sales/reminders.overdue_invoices`, requête déterministe) et les classe :

1. tranche de retard (plus de 90 jours, 61–90, 31–60, 1–30) ;
2. solde restant dû (le plus élevé d'abord) ;
3. ancienneté du retard, puis numéro de facture.

Chaque ligne porte ses raisons en clair et des signalements : pas d'adresse email (la
relance 4D est impossible avant de compléter la fiche), déjà relancée aujourd'hui (la
relance du jour existe), message IA préparé pour le prochain niveau (7F2). Les montants
sont des chaînes de chiffres, calculés par Kora (solde = TTC moins lettré).

Le résultat est une **tâche interne** déposée dans « Agents IA » (outil
`recouvrement.proposer_liste`) : la personne la prend en charge (approbation, droit
`sales:manage`) ou l'écarte. Elle n'a **aucun effet** : rien n'est créé ni envoyé.
Chaque relance reste un acte humain dans l'écran Recouvrement (4D), avec ses règles
(unicité quotidienne, niveau compté, facture échue et non soldée) ; les relances
automatiques B2 gardent leur propre politique. Aucun email, SMS ni WhatsApp.

Aucun appel de modèle (budget d'appels nul), aucune promesse ni menace : la liste ne
contient que des faits du dossier.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, tuple_

from kora.ai.agents import executor, proposals, runs, tools
from kora.models.ai import AiAutomationSettings, AiReminderDraft
from kora.models.common import utcnow
from kora.models.identity import CompanyMembership
from kora.models.sales import SalesReminder
from kora.sales import reminders
from kora.tenancy.permissions import Permission

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

AGENT = "recouvrement.priorites"
VERSION = 1
POLICY = "2026-12-26.recouvrement.v1"
TOOL = "recouvrement.proposer_liste"
KIND = "relances_a_faire"
TARGET = "recouvrement_jour"
# Factures listées dans la tâche ; au-delà, signalé comme tronqué (totaux complets).
MAX_ITEMS = 50
# Bornes des tranches de retard, en jours (du plus grave au moins grave).
BUCKETS = ((90, "plus_de_90"), (60, "61_90"), (30, "31_60"), (0, "1_30"))


def subject(day: date) -> str:
    return f"recouvrement:{day.isoformat()}"


def spec(day: date, user_id: uuid.UUID) -> runs.RunSpec:
    return runs.RunSpec(
        agent=AGENT,
        version=VERSION,
        subject_key=subject(day),
        policy_version=POLICY,
        model_digest=None,
        snapshot={"as_of": day.isoformat()},
        requested_by=user_id,
        max_steps=2,
        max_calls=0,
    )


def _bucket(days_late: int) -> tuple[int, str]:
    for rank, (threshold, name) in enumerate(BUCKETS):
        if days_late > threshold:
            return len(BUCKETS) - rank, name
    return 0, "1_30"


@dataclass(frozen=True)
class Worklist:
    items: list[dict[str, Any]]
    total_count: int
    total_outstanding: int
    by_bucket: dict[str, int]
    truncated: bool


def worklist(session: Session, tenant_id: uuid.UUID, as_of: date) -> Worklist:
    overdue = reminders.overdue_invoices(session, tenant_id, as_of)
    ids = [o.document.id for o in overdue]
    today_reminded = (
        set(
            session.execute(
                select(SalesReminder.document_id).where(
                    SalesReminder.tenant_id == tenant_id,
                    SalesReminder.document_id.in_(ids),
                    SalesReminder.reminded_on == as_of,
                )
            ).scalars()
        )
        if ids
        else set()
    )
    keys = [(o.document.id, o.next_level) for o in overdue]
    drafted: set[tuple[uuid.UUID, int]] = (
        {
            (row.document_id, row.level)
            for row in session.execute(
                select(AiReminderDraft.document_id, AiReminderDraft.level).where(
                    AiReminderDraft.tenant_id == tenant_id,
                    tuple_(AiReminderDraft.document_id, AiReminderDraft.level).in_(keys),
                )
            )
        }
        if keys
        else set()
    )
    ranked = sorted(
        overdue,
        key=lambda o: (
            -_bucket(o.days_late)[0],
            -o.outstanding_ttc,
            -o.days_late,
            o.document.number or 0,
        ),
    )
    by_bucket: dict[str, int] = {name: 0 for _, name in BUCKETS}
    items: list[dict[str, Any]] = []
    for position, invoice in enumerate(ranked, start=1):
        _, bucket = _bucket(invoice.days_late)
        by_bucket[bucket] += 1
        if position > MAX_ITEMS:
            continue
        flags: list[str] = []
        if not invoice.partner_email:
            flags.append("sans_email")
        if invoice.document.id in today_reminded:
            flags.append("relancee_aujourdhui")
        if (invoice.document.id, invoice.next_level) in drafted:
            flags.append("message_ia_prepare")
        items.append(
            {
                "rank": position,
                "document_id": str(invoice.document.id),
                "number": invoice.document.number,
                "partner": invoice.partner_name,
                "due_on": invoice.document.due_on.isoformat() if invoice.document.due_on else None,
                "days_late": invoice.days_late,
                "outstanding_ttc": str(invoice.outstanding_ttc),
                "currency": invoice.document.currency,
                "reminders_sent": invoice.reminders_count,
                "next_level": invoice.next_level,
                "bucket": bucket,
                "reasons": [
                    f"retard de {invoice.days_late} jour(s)",
                    f"relance de niveau {invoice.next_level} à faire",
                ],
                "flags": flags,
            }
        )
    return Worklist(
        items=items,
        total_count=len(ranked),
        total_outstanding=sum(o.outstanding_ttc for o in ranked),
        by_bucket=by_bucket,
        truncated=len(ranked) > MAX_ITEMS,
    )


def worklist_version(session: Session, tenant_id: uuid.UUID, _target: uuid.UUID | None) -> str:
    """Empreinte de l'état décidant de la liste (factures échues, soldes, relances
    envoyées) au jour courant : un paiement lettré, une relance faite ou une nouvelle
    échéance rend la tâche périmée ; il faut alors celle du jour."""
    digest = hashlib.sha256()
    for invoice in reminders.overdue_invoices(session, tenant_id, utcnow().date()):
        digest.update(
            f"{invoice.document.id}:{invoice.outstanding_ttc}:{invoice.reminders_count};".encode()
        )
    return digest.hexdigest()


class ProposeArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    as_of: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def _propose(call: tools.ToolCall, arguments: ProposeArguments) -> tools.Draft:
    """Recalcule la liste côté serveur pour la date demandée (bornée au jour courant)."""
    as_of = date.fromisoformat(arguments.as_of)
    if as_of > utcnow().date():
        raise tools.ToolDenied("future_date")
    result = worklist(call.session, call.tenant_id, as_of)
    return tools.Draft(
        kind=KIND,
        target_type=TARGET,
        target_id=None,
        target_version=worklist_version(call.session, call.tenant_id, None),
        payload={
            "as_of": as_of.isoformat(),
            "items": result.items,
            "total_count": result.total_count,
            "total_outstanding": str(result.total_outstanding),
            "by_bucket": result.by_bucket,
            "truncated": result.truncated,
        },
        required_permission=Permission.SALES_MANAGE,
    )


tools.register_tool(
    tools.Tool(
        name=TOOL,
        version=1,
        arguments=ProposeArguments,
        permission=Permission.SALES_READ,
        effect=tools.EffectClass.DRAFT,
        max_rows=1,
        timeout_seconds=20.0,
        handler=_propose,
        description="Liste priorisée des relances à faire (factures échues, sans envoi).",
    )
)
proposals.register_target(TARGET, worklist_version)


@executor.register(AGENT, VERSION, tools_allowed=frozenset({TOOL}))
def prioritize(context: executor.AgentContext) -> executor.Outcome:
    as_of = date.fromisoformat(str(context.run.input_snapshot["as_of"]))
    context.step()
    result = worklist(context.session, context.run.tenant_id, as_of)
    context.record(
        "analysis",
        {
            "factures": result.total_count,
            "tranches": result.by_bucket,
            "truncated": result.truncated,
        },
    )
    if not result.total_count:
        return "succeeded"  # aucune facture échue : pas de tâche
    context.call_tool(TOOL, {"as_of": as_of.isoformat()})
    return "waiting_review"


def _requester(session: Session, company_id: uuid.UUID) -> uuid.UUID | None:
    """La personne qui a choisi les messages de relance (7F2), si elle est toujours
    membre du dossier ; sinon rien n'est lancé (le coupe-circuit et le module sont
    vérifiés par `executor.submit`)."""
    row = session.execute(
        select(AiAutomationSettings).where(AiAutomationSettings.tenant_id == company_id)
    ).scalar_one_or_none()
    if row is None or not row.reminder_drafts or row.updated_by_user_id is None:
        return None
    member = session.execute(
        select(CompanyMembership.user_id).where(
            CompanyMembership.company_id == company_id,
            CompanyMembership.user_id == row.updated_by_user_id,
        )
    ).scalar_one_or_none()
    return row.updated_by_user_id if member is not None else None


def submit_daily(session: Session, company_id: uuid.UUID, today: date) -> bool:
    """Crée l'exécution du jour (orchestrateur actif, choix du dossier, module actif) ;
    rejouer le même jour est sans effet. Faux si rien n'est créé."""
    user_id = _requester(session, company_id)
    if user_id is None:
        session.rollback()
        return False
    try:
        submitted = executor.submit(session, company_id, spec(today, user_id))
    except runs.QuotaExceeded:
        session.rollback()
        return False
    session.commit()
    return submitted is not None and submitted[1]
