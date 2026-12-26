"""A07 — agent DAF et trésorerie : rapport interne hebdomadaire (sans modèle).

Chaque lundi, si l'orchestrateur est actif et que le dossier a choisi la revue du lundi
(`weekly_review`, 7F2), une exécution par dossier et par semaine ISO (sujet
`daf:<année>-S<semaine>`, unicité en base) assemble les indicateurs **déjà calculés par
Kora**, sans en inventer aucun :

- trésorerie : soldes des comptes 52/53/55/57 (tableau de bord 2h) ;
- activité de l'exercice et du mois : chiffre d'affaires, charges, résultat provisoire ;
- marge commerciale (poste XA) et BFR (BK moins DP) des états SYSCOHADA (pilotage F05d) ;
- créances : encours, part échue, DSO, taux de recouvrement (B4) ; dettes : encours,
  part échue, DPO (4F) ;
- prévision 30/60/90 jours du scénario neutre et point bas du scénario prudent (3E),
  si le module « Prévisionnel » est actif ;
- variations depuis le rapport précédent du dossier ;
- constats factuels, chacun avec sa source : brouillons non validés, comptes non
  affectés aux postes, compte de trésorerie débiteur négatif, statut de la prévision
  (seuils propres au moteur 3E), historique insuffisant.

Chaque section porte `source` : le chemin, relatif au dossier, de l'écran Kora qui
montre le même chiffre (vide : tableau de bord).
Montants en chaînes de chiffres (unités mineures), parts en points de base.

Le rapport est déposé dans « Agents IA » comme tâche interne (outil
`daf.rapport_hebdo`) ; « prendre connaissance » (droit `entries:read`) n'a aucun
effet. Un rapport plus récent rend les précédents périmés. Aucun appel de modèle,
aucune écriture, aucun envoi.

Regroupements comptables (trésorerie, marge, BFR) : à valider par un expert-comptable
guinéen, comme pour le tableau de bord et le pilotage.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from kora.accounting import dashboard, statements
from kora.ai.agents import executor, proposals, runs, tools
from kora.cashflow import service as cashflow
from kora.cashflow.assumptions import ForecastStatus, Scenario
from kora.db.snapshot import lecture_instantanee
from kora.models.agents import AiAgentProposal, AiAgentRun
from kora.models.ai import AiAutomationSettings
from kora.models.common import utcnow
from kora.models.identity import CompanyMembership
from kora.purchases.kpis import payables_kpis
from kora.sales.collections import receivables_kpis
from kora.tenancy.module_config import effective_modules
from kora.tenancy.modules import Module, ModuleStatus
from kora.tenancy.permissions import Permission

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

AGENT = "daf.rapport_hebdo"
VERSION = 1
POLICY = "2026-12-26.daf.v1"
TOOL = "daf.rapport_hebdo"
KIND = "rapport_daf"
TARGET = "rapport_daf"
FORECAST_MARKS = (30, 60, 90)
# Indicateurs suivis d'un rapport à l'autre (clé -> chemin dans le rapport).
TRACKED = (
    ("tresorerie", ("treasury", "total")),
    ("chiffre_affaires_exercice", ("activity", "revenue_ytd")),
    ("resultat_exercice", ("activity", "result_ytd")),
    ("bfr", ("margin_wcr", "working_capital_need")),
    ("creances", ("receivables", "outstanding_ttc")),
    ("creances_echues", ("receivables", "overdue_ttc")),
    ("dettes", ("payables", "outstanding_ttc")),
)


def subject(day: date) -> str:
    year, week, _ = day.isocalendar()
    return f"daf:{year}-S{week:02d}"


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


def _money(value: int) -> str:
    return str(value)


def _figures(tenant_id: uuid.UUID, as_of: date) -> dict[str, Any]:
    """Toutes les lectures comptables dans un même instantané (chiffres cohérents)."""
    with lecture_instantanee(tenant_id) as snap:
        board = dashboard.compute(snap, tenant_id, as_of)
        year = board.fiscal_year
        margin: dict[str, Any]
        unmapped: list[str] = []
        if year is None:
            margin = {"available": False, "reason": "aucun_exercice", "source": "parametres"}
        else:
            result = statements.compute(snap, tenant_id, year, min(as_of, year.end_date))
            unmapped = list(result.unmapped)
            margin = {
                "available": True,
                "reference": statements.REFERENCE,
                "fiscal_year_start": year.start_date.isoformat(),
                "fiscal_year_end": year.end_date.isoformat(),
                "commercial_margin": _money(result.amount("XA")),
                "revenue": _money(result.amount("XB")),
                "working_capital_need": _money(result.amount("BK") - result.amount("DP")),
                "complete": not result.unmapped,
                "source": "etats-financiers",
            }
        sales = receivables_kpis(snap, tenant_id, as_of)
        buys = payables_kpis(snap, tenant_id, as_of)
    return {
        "treasury": {
            "total": _money(board.treasury_total),
            "accounts": [
                {"number": a.number, "label": a.label, "balance": _money(a.balance)}
                for a in board.treasury
            ],
            "source": "tresorerie",
        },
        "activity": {
            "revenue_month": _money(board.month.revenue),
            "expenses_month": _money(board.month.expenses),
            "revenue_ytd": _money(board.year_to_date.revenue),
            "expenses_ytd": _money(board.year_to_date.expenses),
            "result_ytd": _money(board.year_to_date.result),
            "drafts": board.drafts,
            "source": "",  # tableau de bord du dossier
        },
        "margin_wcr": margin,
        "receivables": {
            "outstanding_ttc": _money(sales.outstanding_ttc),
            "overdue_ttc": _money(sales.overdue_ttc),
            "overdue_share_bp": sales.overdue_share_bp,
            "dso_days": sales.dso_days,
            "recovery_rate_bp": sales.recovery_rate_bp,
            "lookback_days": sales.lookback_days,
            "source": "ventes",
        },
        "payables": {
            "outstanding_ttc": _money(buys.outstanding_ttc),
            "overdue_ttc": _money(buys.overdue_ttc),
            "overdue_share_bp": buys.overdue_share_bp,
            "dpo_days": buys.dpo_days,
            "lookback_days": buys.lookback_days,
            "source": "achats",
        },
        "_unmapped": unmapped,
        "_negative_accounts": [a.number for a in board.treasury if a.balance < 0],
    }


def _forecast(session: Session, tenant_id: uuid.UUID, as_of: date) -> dict[str, Any]:
    if effective_modules(session, tenant_id)[Module.FORECAST] != ModuleStatus.ENABLED:
        return {"available": False, "reason": "module_inactif", "source": "tresorerie/previsions"}
    neutral, _ = cashflow.build_forecast(
        session, tenant_id, horizon_days=90, scenario=Scenario.NEUTRE, as_of=as_of
    )
    prudent, _ = cashflow.build_forecast(
        session, tenant_id, horizon_days=90, scenario=Scenario.PRUDENT, as_of=as_of
    )
    by_day = {d.flow_date: d.balance_minor for d in neutral.days}
    return {
        "available": True,
        "scenario": Scenario.NEUTRE.value,
        "opening": _money(neutral.opening_total_minor),
        "balances": {
            str(mark): _money(by_day.get(as_of + timedelta(days=mark), 0))
            for mark in FORECAST_MARKS
        },
        "status": neutral.status.value,
        "lowest": _money(neutral.lowest_balance_minor),
        "lowest_on": neutral.lowest_balance_date.isoformat(),
        "first_critical_on": (
            neutral.first_critical_date.isoformat() if neutral.first_critical_date else None
        ),
        "prudent": {
            "status": prudent.status.value,
            "lowest": _money(prudent.lowest_balance_minor),
            "lowest_on": prudent.lowest_balance_date.isoformat(),
        },
        "insufficient_data": neutral.insufficient_data,
        "history_months_used": neutral.history_months_used,
        "source": "tresorerie/previsions",
    }


def _pick(report: dict[str, Any], path: tuple[str, str]) -> str | None:
    section = report.get(path[0])
    if not isinstance(section, dict):
        return None
    value = section.get(path[1])
    return value if isinstance(value, str) else None


def _previous(session: Session, tenant_id: uuid.UUID, before: date) -> dict[str, Any] | None:
    """Dernier rapport du dossier antérieur à `before` (quel que soit son statut)."""
    row = session.execute(
        select(AiAgentProposal.payload)
        .where(
            AiAgentProposal.tenant_id == tenant_id,
            AiAgentProposal.kind == KIND,
            AiAgentProposal.payload["as_of"].astext < before.isoformat(),
        )
        .order_by(AiAgentProposal.payload["as_of"].astext.desc())
        .limit(1)
    ).scalar_one_or_none()
    return dict(row) if row is not None else None


def _variations(current: dict[str, Any], previous: dict[str, Any] | None) -> dict[str, Any]:
    if previous is None:
        return {"since": None, "items": {}}
    items: dict[str, dict[str, str]] = {}
    for key, path in TRACKED:
        now, before = _pick(current, path), _pick(previous, path)
        if now is None or before is None:
            continue
        items[key] = {"previous": before, "current": now, "delta": str(int(now) - int(before))}
    return {"since": previous.get("as_of"), "items": items}


def _anomalies(figures: dict[str, Any], forecast: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    drafts = figures["activity"]["drafts"]
    if drafts:
        found.append({"code": "brouillons_non_valides", "count": drafts, "source": "ecritures"})
    if figures["_unmapped"]:
        found.append(
            {
                "code": "comptes_non_affectes",
                "accounts": figures["_unmapped"][:20],
                "source": "etats-financiers",
            }
        )
    for number in figures["_negative_accounts"]:
        found.append({"code": "tresorerie_negative", "account": number, "source": "tresorerie"})
    if forecast.get("available"):
        if forecast["status"] != ForecastStatus.SAIN.value:
            found.append(
                {
                    "code": "prevision_" + forecast["status"].lower(),
                    "first_critical_on": forecast["first_critical_on"],
                    "source": forecast["source"],
                }
            )
        if forecast["insufficient_data"]:
            found.append({"code": "historique_insuffisant", "source": forecast["source"]})
    return found


def build(session: Session, tenant_id: uuid.UUID, as_of: date) -> dict[str, Any]:
    figures = _figures(tenant_id, as_of)
    forecast = _forecast(session, tenant_id, as_of)
    report: dict[str, Any] = {
        "as_of": as_of.isoformat(),
        "week": subject(as_of).removeprefix("daf:"),
        **{k: v for k, v in figures.items() if not k.startswith("_")},
        "forecast": forecast,
        "anomalies": _anomalies(figures, forecast),
    }
    report["variations"] = _variations(report, _previous(session, tenant_id, as_of))
    return report


def latest_week(session: Session, tenant_id: uuid.UUID, _target: uuid.UUID | None) -> str | None:
    """Version d'un rapport = semaine du rapport le plus récent du dossier : un rapport
    plus récent rend les précédents périmés (on ne prend connaissance que du dernier)."""
    return session.execute(
        select(AiAgentRun.subject_key)
        .where(AiAgentRun.tenant_id == tenant_id, AiAgentRun.agent == AGENT)
        .order_by(AiAgentRun.subject_key.desc())
        .limit(1)
    ).scalar_one_or_none()


class ReportArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    as_of: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def _report(call: tools.ToolCall, arguments: ReportArguments) -> tools.Draft:
    """Recalcule le rapport côté serveur (date bornée au jour courant)."""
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
        arguments=ReportArguments,
        permission=Permission.ENTRIES_READ,
        effect=tools.EffectClass.DRAFT,
        max_rows=1,
        timeout_seconds=30.0,
        handler=_report,
        description="Rapport DAF hebdomadaire : indicateurs calculés par Kora, sans envoi.",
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
    """Crée l'exécution de la semaine le lundi ; rejouer la même semaine est sans effet.
    Faux si rien n'est créé (autre jour, choix absent, orchestrateur coupé, quota)."""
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
