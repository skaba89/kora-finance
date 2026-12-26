"""A08 — agent qualité des données et audit : contrôle hebdomadaire (sans modèle).

Chaque lundi, si l'orchestrateur est actif et que le dossier a choisi la revue du lundi
(`weekly_review`, 7F2), une exécution par dossier et par semaine ISO (sujet
`qualite:<année>-S<semaine>`) rassemble des contrôles **déterministes et existants**,
sans rien corriger :

- revue automatique L5a sur l'exercice en cours jusqu'au jour (doublons probables,
  soldes anormaux, vieux brouillons, pièces manquantes, montants inhabituels) ;
- intégrité de la chaîne d'audit du dossier (`audit.verify_chain` : contenu altéré,
  maillon ou fin de chaîne supprimés) — seul le résultat est rapporté, jamais le
  contenu des événements ;
- comptes mouvementés non affectés aux postes des états financiers ;
- données manquantes : clients actifs sans email (relance impossible), tiers actifs
  sans identifiant fiscal (mentions des factures) ;
- lignes de relevé encore à rapprocher (nombre, plus ancienne date de valeur).

Chaque section porte `source`, le chemin relatif au dossier de l'écran qui corrige.
Les gravités sont celles des règles L5a ; une chaîne d'audit rompue est « important ».
Règles et seuils : ceux de L5a, à valider par un expert-comptable guinéen.

Le rapport est une tâche interne dans « Agents IA » (outil `qualite.controle_hebdo`,
droit `entries:read`) ; la prise de connaissance n'a aucun effet et un rapport plus
récent rend le précédent périmé. Aucun appel de modèle, aucune écriture, aucun envoi.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select

from kora.accounting import review, statements
from kora.accounting.reports import Period
from kora.ai.agents import executor, proposals, runs, tools
from kora.audit.service import verify_chain
from kora.db.snapshot import lecture_instantanee
from kora.models.agents import AiAgentRun
from kora.models.ai import AiAutomationSettings
from kora.models.common import utcnow
from kora.models.identity import CompanyMembership
from kora.models.organization import FiscalYear
from kora.models.partners import Partner
from kora.models.treasury import BankStatementLine, StatementLineStatus
from kora.tenancy.permissions import Permission

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

AGENT = "qualite.controle_hebdo"
VERSION = 1
POLICY = "2026-12-26.qualite.v1"
TOOL = "qualite.controle_hebdo"
KIND = "controle_qualite"
TARGET = "controle_qualite"
# Références listées par constat (le nombre total est toujours donné).
MAX_REFS = 20


def subject(day: date) -> str:
    year, week, _ = day.isocalendar()
    return f"qualite:{year}-S{week:02d}"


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


def _year(session: Session, tenant_id: uuid.UUID, as_of: date) -> FiscalYear | None:
    return session.execute(
        select(FiscalYear).where(
            FiscalYear.tenant_id == tenant_id,
            FiscalYear.start_date <= as_of,
            FiscalYear.end_date >= as_of,
        )
    ).scalar_one_or_none()


def _finding(finding: review.Finding) -> dict[str, Any]:
    return {
        "rule": finding.rule.value,
        "severity": finding.severity.value,
        "count": finding.count,
        "entries": [
            {
                "id": str(e.id),
                "entry_date": e.entry_date.isoformat(),
                "journal": e.journal_code,
                "number": e.number,
                "amount": str(e.amount),
            }
            for e in finding.entries[:MAX_REFS]
        ],
        "accounts": [
            {"number": a.number, "label": a.label, "balance": str(a.balance)}
            for a in finding.accounts[:MAX_REFS]
        ],
        "source": "revue",
    }


def _ledger(tenant_id: uuid.UUID, as_of: date) -> dict[str, Any]:
    """Revue L5a et comptes non affectés, dans un même instantané."""
    with lecture_instantanee(tenant_id) as snap:
        year = _year(snap, tenant_id, as_of)
        if year is None:
            return {"period": None, "review": [], "unmapped_accounts": []}
        period = Period(fiscal_year=year, date_from=year.start_date, date_to=as_of)
        findings = review.review(snap, tenant_id, period)
        unmapped = statements.compute(snap, tenant_id, year, as_of).unmapped
    return {
        "period": {"date_from": year.start_date.isoformat(), "date_to": as_of.isoformat()},
        "review": [_finding(f) for f in findings],
        "unmapped_accounts": list(unmapped),
    }


def _partners(session: Session, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
    def refs(*conditions: Any) -> dict[str, Any]:
        where = (Partner.tenant_id == tenant_id, Partner.is_active.is_(True), *conditions)
        total = session.execute(select(func.count()).select_from(Partner).where(*where))
        rows = session.execute(
            select(Partner.id, Partner.name).where(*where).order_by(Partner.name).limit(MAX_REFS)
        )
        return {
            "count": total.scalar_one(),
            "partners": [{"id": str(r.id), "name": r.name} for r in rows],
        }

    blank_email = or_(Partner.email.is_(None), func.trim(Partner.email) == "")
    blank_tax = or_(Partner.tax_id.is_(None), func.trim(Partner.tax_id) == "")
    found = [
        {"code": "client_sans_email", **refs(Partner.is_client.is_(True), blank_email)},
        {"code": "tiers_sans_identifiant_fiscal", **refs(blank_tax)},
    ]
    return [{**item, "source": "tiers"} for item in found if item["count"]]


def _pending_lines(session: Session, tenant_id: uuid.UUID) -> dict[str, Any]:
    count, oldest = session.execute(
        select(func.count(), func.min(BankStatementLine.value_date)).where(
            BankStatementLine.tenant_id == tenant_id,
            BankStatementLine.status == StatementLineStatus.PENDING,
        )
    ).one()
    return {
        "pending_lines": count,
        "oldest_value_date": oldest.isoformat() if oldest else None,
        "source": "tresorerie",
    }


def build(session: Session, tenant_id: uuid.UUID, as_of: date) -> dict[str, Any]:
    ledger = _ledger(tenant_id, as_of)
    chain = verify_chain(session)
    report: dict[str, Any] = {
        "as_of": as_of.isoformat(),
        "week": subject(as_of).removeprefix("qualite:"),
        "period": ledger["period"],
        "review": ledger["review"],
        "audit_chain": {
            "ok": chain.ok,
            "events_checked": chain.events_checked,
            "broken_at_seq": chain.broken_at_seq,
            "reason": chain.reason,
            "severity": "info" if chain.ok else review.Severity.IMPORTANT.value,
            "source": "journal-audit",
        },
        "unmapped_accounts": {
            "count": len(ledger["unmapped_accounts"]),
            "accounts": ledger["unmapped_accounts"][:MAX_REFS],
            "source": "etats-financiers",
        },
        "missing_data": _partners(session, tenant_id),
        "reconciliation": _pending_lines(session, tenant_id),
    }
    summary = {s.value: 0 for s in review.Severity}
    for item in report["review"]:
        summary[item["severity"]] += 1
    if not chain.ok:
        summary[review.Severity.IMPORTANT.value] += 1
    report["summary"] = summary
    return report


def latest_week(session: Session, tenant_id: uuid.UUID, _target: uuid.UUID | None) -> str | None:
    """Version = semaine du contrôle le plus récent du dossier : un contrôle plus récent
    rend les précédents périmés."""
    return session.execute(
        select(AiAgentRun.subject_key)
        .where(AiAgentRun.tenant_id == tenant_id, AiAgentRun.agent == AGENT)
        .order_by(AiAgentRun.subject_key.desc())
        .limit(1)
    ).scalar_one_or_none()


class CheckArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    as_of: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def _check(call: tools.ToolCall, arguments: CheckArguments) -> tools.Draft:
    """Recalcule le contrôle côté serveur (date bornée au jour courant)."""
    as_of = date.fromisoformat(arguments.as_of)
    if as_of > utcnow().date():
        raise tools.ToolDenied("future_date")
    return tools.Draft(
        kind=KIND,
        target_type=TARGET,
        target_id=None,
        target_version=subject(as_of),
        payload=build(call.session, call.tenant_id, as_of),
        required_permission=Permission.ENTRIES_READ,
    )


tools.register_tool(
    tools.Tool(
        name=TOOL,
        version=1,
        arguments=CheckArguments,
        permission=Permission.ENTRIES_READ,
        effect=tools.EffectClass.DRAFT,
        max_rows=1,
        timeout_seconds=30.0,
        handler=_check,
        description="Contrôle qualité du lundi : revue L5a, chaîne d'audit, données manquantes.",
    )
)
proposals.register_target(TARGET, latest_week)


@executor.register(AGENT, VERSION, tools_allowed=frozenset({TOOL}))
def weekly(context: executor.AgentContext) -> executor.Outcome:
    as_of = date.fromisoformat(str(context.run.input_snapshot["as_of"]))
    context.step()
    context.record("analysis", {"semaine": subject(as_of)})
    context.call_tool(TOOL, {"as_of": as_of.isoformat()})
    return "waiting_review"


def _requester(session: Session, company_id: uuid.UUID) -> uuid.UUID | None:
    """La personne qui a choisi la revue du lundi (7F2), si elle est toujours membre du
    dossier ; sinon rien n'est lancé (coupe-circuit et module : `executor.submit`)."""
    row = session.execute(
        select(AiAutomationSettings).where(AiAutomationSettings.tenant_id == company_id)
    ).scalar_one_or_none()
    if row is None or not row.weekly_review or row.updated_by_user_id is None:
        return None
    member = session.execute(
        select(CompanyMembership.user_id).where(
            CompanyMembership.company_id == company_id,
            CompanyMembership.user_id == row.updated_by_user_id,
        )
    ).scalar_one_or_none()
    return row.updated_by_user_id if member is not None else None


def submit_weekly(session: Session, company_id: uuid.UUID, today: date) -> bool:
    """Crée l'exécution de la semaine le lundi ; rejouer la même semaine est sans effet."""
    if today.weekday() != 0:
        return False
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
