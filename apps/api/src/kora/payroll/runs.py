"""Lots de paie mensuels simulés : brouillon recalculable → arrêté immuable → annulé.

Chaque mutation verrouille le lot (`FOR UPDATE`) puis incrémente sa révision ; l'arrêt et
l'annulation exigent la révision affichée, pour ne jamais engager un lot modifié entre-temps.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

from sqlalchemy import delete as sql_delete
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, KoraError, NotFoundError
from kora.models.common import utcnow
from kora.models.payroll import (
    PayrollContract,
    PayrollEmployee,
    PayrollItem,
    PayrollRun,
    PayrollSlip,
)
from kora.payroll import engine
from kora.payroll.registry import require_gnf

MAX_SLIPS = 1000  # même plafond que la simulation collective (fiscal/payroll_batch.py)
MAX_ITEMS_PER_SLIP = 50
TOTAL_FIELDS = (
    "base_salary",
    "gains",
    "absences",
    "gross",
    "cnss_employee",
    "cnss_employer",
    "rts",
    "vf",
    "net",
    "advances",
    "other_deductions",
    "net_payable",
    "employer_cost",
)


@dataclass(frozen=True)
class RunTotals:
    slips: int
    base_salary: int
    gains: int
    absences: int
    gross: int
    cnss_employee: int
    cnss_employer: int
    rts: int
    vf: int
    net: int
    advances: int
    other_deductions: int
    net_payable: int
    employer_cost: int


@dataclass(frozen=True)
class Check:
    code: str
    expected: int
    actual: int

    @property
    def ok(self) -> bool:
        return self.expected == self.actual


@dataclass(frozen=True)
class _Candidate:
    employee: PayrollEmployee
    contracts: list[PayrollContract]  # actifs dans le mois, le dernier est retenu


def reconcile(totals: RunTotals | PayrollSlip) -> list[Check]:
    """Identités comptables du bulletin, valables aussi pour les totaux du lot."""
    return [
        Check("GROSS", totals.base_salary + totals.gains - totals.absences, totals.gross),
        Check(
            "NET_PAYABLE",
            totals.gross
            - totals.cnss_employee
            - totals.rts
            - totals.advances
            - totals.other_deductions,
            totals.net_payable,
        ),
        Check(
            "EMPLOYER_COST", totals.gross + totals.cnss_employer + totals.vf, totals.employer_cost
        ),
    ]


def reconcile_items(totals: RunTotals | PayrollSlip, items: engine.ItemTotals) -> list[Check]:
    """Éléments variables saisis = montants repris dans les bulletins."""
    return [
        Check("ITEMS_GAINS", items.gains, totals.gains),
        Check("ITEMS_ABSENCES", items.absences, totals.absences),
        Check(
            "ITEMS_DEDUCTIONS",
            items.advances + items.other_deductions,
            totals.advances + totals.other_deductions,
        ),
    ]


# --- Lecture


def list_runs(
    session: Session, company_id: uuid.UUID, *, limit: int, offset: int
) -> tuple[list[PayrollRun], int]:
    total = session.scalar(
        select(func.count()).select_from(PayrollRun).where(PayrollRun.tenant_id == company_id)
    )
    rows = session.scalars(
        select(PayrollRun)
        .where(PayrollRun.tenant_id == company_id)
        .order_by(PayrollRun.period.desc(), PayrollRun.created_at.desc(), PayrollRun.id)
        .limit(limit)
        .offset(offset)
    )
    return list(rows), total or 0


def get_run(
    session: Session, company_id: uuid.UUID, run_id: uuid.UUID, *, lock: bool = False
) -> PayrollRun:
    query = select(PayrollRun).where(PayrollRun.tenant_id == company_id, PayrollRun.id == run_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    run = session.scalar(query)
    if run is None:
        raise NotFoundError("Lot de paie introuvable.")
    return run


def run_totals(
    session: Session, company_id: uuid.UUID, run_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, RunTotals]:
    """Totaux = somme des bulletins, calculée par PostgreSQL (aucun total recopié)."""
    totals = {run_id: RunTotals(0, *([0] * len(TOTAL_FIELDS))) for run_id in run_ids}
    columns = [func.sum(getattr(PayrollSlip, name)) for name in TOTAL_FIELDS]
    for run_id, count, *sums in session.execute(
        select(PayrollSlip.run_id, func.count(), *columns)
        .where(PayrollSlip.tenant_id == company_id, PayrollSlip.run_id.in_(run_ids))
        .group_by(PayrollSlip.run_id)
    ):
        totals[run_id] = RunTotals(count, *(int(value) for value in sums))
    return totals


def run_item_totals(
    session: Session, company_id: uuid.UUID, run_id: uuid.UUID
) -> engine.ItemTotals:
    rows = session.execute(
        select(PayrollItem.kind, func.sum(PayrollItem.amount))
        .join(
            PayrollSlip,
            (PayrollSlip.tenant_id == PayrollItem.tenant_id)
            & (PayrollSlip.id == PayrollItem.slip_id),
        )
        .where(PayrollItem.tenant_id == company_id, PayrollSlip.run_id == run_id)
        .group_by(PayrollItem.kind)
    )
    return engine.sum_items((kind, int(amount)) for kind, amount in rows)


def list_slips(
    session: Session,
    company_id: uuid.UUID,
    run_id: uuid.UUID,
    *,
    limit: int = MAX_SLIPS,
    offset: int = 0,
) -> list[PayrollSlip]:
    return list(
        session.scalars(
            select(PayrollSlip)
            .where(PayrollSlip.tenant_id == company_id, PayrollSlip.run_id == run_id)
            .order_by(PayrollSlip.matricule, PayrollSlip.id)
            .limit(limit)
            .offset(offset)
            .execution_options(populate_existing=True)
        )
    )


def get_slip(session: Session, company_id: uuid.UUID, slip_id: uuid.UUID) -> PayrollSlip:
    slip = session.scalar(
        select(PayrollSlip)
        .where(PayrollSlip.tenant_id == company_id, PayrollSlip.id == slip_id)
        .execution_options(populate_existing=True)
    )
    if slip is None:
        raise NotFoundError("Bulletin introuvable.")
    return slip


def list_items(
    session: Session, company_id: uuid.UUID, slip_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[PayrollItem]]:
    items: dict[uuid.UUID, list[PayrollItem]] = {slip_id: [] for slip_id in slip_ids}
    for row in session.scalars(
        select(PayrollItem)
        .where(PayrollItem.tenant_id == company_id, PayrollItem.slip_id.in_(slip_ids))
        .order_by(PayrollItem.created_at, PayrollItem.id)
    ):
        items[row.slip_id].append(row)
    return items


# --- Calcul


def _candidates(session: Session, company_id: uuid.UUID, period: date) -> list[_Candidate]:
    first, last = engine.month_bounds(period)
    grouped: dict[uuid.UUID, tuple[PayrollEmployee, list[PayrollContract]]] = {}
    for employee, contract in session.execute(
        select(PayrollEmployee, PayrollContract)
        .join(
            PayrollContract,
            (PayrollContract.tenant_id == PayrollEmployee.tenant_id)
            & (PayrollContract.employee_id == PayrollEmployee.id),
        )
        .where(
            PayrollEmployee.tenant_id == company_id,
            PayrollEmployee.hired_on <= last,
            (PayrollEmployee.left_on.is_(None)) | (PayrollEmployee.left_on >= first),
            PayrollContract.starts_on <= last,
            (PayrollContract.ends_on.is_(None)) | (PayrollContract.ends_on >= first),
        )
        .order_by(PayrollEmployee.matricule, PayrollContract.starts_on)
        .execution_options(populate_existing=True)
    ):
        grouped.setdefault(employee.id, (employee, []))[1].append(contract)
    candidates = []
    for employee, contracts in grouped.values():
        active = engine.active_contracts(contracts, employee.hired_on, employee.left_on, period)
        if active:
            candidates.append(_Candidate(employee, active))
    if not candidates:
        raise BusinessRuleError("Aucun contrat actif sur ce mois.")
    if len(candidates) > MAX_SLIPS:
        raise BusinessRuleError(f"Un lot de paie est limité à {MAX_SLIPS} salariés.")
    return candidates


def _slip_values(
    candidate: _Candidate,
    items: Iterable[PayrollItem],
    period: date,
    rules: list[dict[str, Any]],
) -> dict[str, Any]:
    """Contenu figé d'un bulletin, recalculé depuis le registre et les éléments saisis."""
    employee, contract = candidate.employee, candidate.contracts[-1]
    try:
        figures = engine.compute_slip(
            contract.base_salary, engine.sum_items((i.kind, i.amount) for i in items), period
        )
    except KoraError as exc:
        raise BusinessRuleError(f"Matricule {employee.matricule} : {exc.detail}") from exc
    return {
        "contract_id": contract.id,
        "matricule": employee.matricule,
        "full_name": employee.full_name,
        "job_title": employee.job_title,
        "department": employee.department,
        "category": employee.category,
        "cnss_number": employee.cnss_number,
        "contract_kind": contract.kind,
        **asdict(figures),
        "rules": rules,
        "warnings": engine.slip_warnings(
            candidate.contracts, employee.hired_on, employee.left_on, period, figures
        ),
    }


def _expected(
    session: Session, company_id: uuid.UUID, run: PayrollRun, slips: Sequence[PayrollSlip]
) -> dict[uuid.UUID, dict[str, Any]]:
    """Contenu attendu du lot, par salarié, dans l'état courant du registre."""
    by_employee = {slip.employee_id: slip.id for slip in slips}
    items = list_items(session, company_id, list(by_employee.values()))
    rules = engine.frozen_rules(run.period)
    return {
        c.employee.id: _slip_values(
            c,
            items[by_employee[c.employee.id]] if c.employee.id in by_employee else (),
            run.period,
            rules,
        )
        for c in _candidates(session, company_id, run.period)
    }


def is_outdated(session: Session, company_id: uuid.UUID, run: PayrollRun) -> bool:
    """Brouillon qui ne correspond plus au registre (contrat, salarié ou règle modifié)."""
    if run.status != "DRAFT":
        return False
    slips = list_slips(session, company_id, run.id)
    try:
        expected = _expected(session, company_id, run, slips)
    except BusinessRuleError:
        return True
    return {s.employee_id for s in slips} != set(expected) or any(
        getattr(slip, name) != value
        for slip in slips
        for name, value in expected[slip.employee_id].items()
    )


def _draft(session: Session, company_id: uuid.UUID, run_id: uuid.UUID) -> PayrollRun:
    run = get_run(session, company_id, run_id, lock=True)
    if run.status != "DRAFT":
        raise ConflictError("Ce lot n'est plus un brouillon : il n'est pas modifiable.")
    return run


# --- Mutations


def create_run(
    session: Session, company_id: uuid.UUID, period: date, *, actor_id: uuid.UUID
) -> uuid.UUID:
    """Nouveau lot du mois ; l'index unique partiel arbitre les créations simultanées."""
    require_gnf(session, company_id)
    period = period.replace(day=1)
    rules = engine.frozen_rules(period)  # refuse un mois sans règle applicable
    candidates = _candidates(session, company_id, period)
    run_id = session.scalar(
        insert(PayrollRun)
        .values(
            id=uuid.uuid4(),
            tenant_id=company_id,
            period=period,
            status="DRAFT",
            created_by_user_id=actor_id,
        )
        .on_conflict_do_nothing(
            index_elements=["tenant_id", "period"], index_where=PayrollRun.status != "CANCELLED"
        )
        .returning(PayrollRun.id)
    )
    if not isinstance(run_id, uuid.UUID):
        raise ConflictError("Un lot de paie non annulé existe déjà pour ce mois.")
    session.add_all(
        PayrollSlip(
            tenant_id=company_id,
            run_id=run_id,
            employee_id=c.employee.id,
            **_slip_values(c, (), period, rules),
        )
        for c in candidates
    )
    session.flush()
    record_event(
        session,
        action="payroll_run.created",
        entity_type="payroll_run",
        entity_id=run_id,
        actor_user_id=actor_id,
        payload={"periode": period.strftime("%Y-%m"), "bulletins": len(candidates)},
    )
    return run_id


def recalculate_run(
    session: Session, company_id: uuid.UUID, run_id: uuid.UUID, *, actor_id: uuid.UUID
) -> None:
    """Réaligne le brouillon sur le registre en conservant les éléments variables saisis."""
    run = _draft(session, company_id, run_id)
    slips = list_slips(session, company_id, run_id)
    expected = _expected(session, company_id, run, slips)
    removed = [slip.id for slip in slips if slip.employee_id not in expected]
    if removed:
        session.execute(
            sql_delete(PayrollItem).where(
                PayrollItem.tenant_id == company_id, PayrollItem.slip_id.in_(removed)
            )
        )
        session.execute(
            sql_delete(PayrollSlip).where(
                PayrollSlip.tenant_id == company_id, PayrollSlip.id.in_(removed)
            )
        )
    kept = {slip.employee_id: slip for slip in slips if slip.employee_id in expected}
    for employee_id, values in expected.items():
        slip = kept.get(employee_id)
        if slip is None:
            session.add(
                PayrollSlip(tenant_id=company_id, run_id=run_id, employee_id=employee_id, **values)
            )
        else:
            for name, value in values.items():
                setattr(slip, name, value)
    run.revision += 1
    session.flush()
    record_event(
        session,
        action="payroll_run.recalculated",
        entity_type="payroll_run",
        entity_id=run_id,
        actor_user_id=actor_id,
        payload={
            "bulletins": len(expected),
            "ajoutes": len(expected) - len(kept),
            "retires": len(removed),
        },
    )


def _recompute_slip(
    session: Session, company_id: uuid.UUID, run: PayrollRun, slip_id: uuid.UUID
) -> None:
    """Après une saisie : même contrat, nouveaux montants."""
    slip = get_slip(session, company_id, slip_id)
    items = list_items(session, company_id, [slip_id])[slip_id]
    figures = engine.compute_slip(
        slip.base_salary, engine.sum_items((i.kind, i.amount) for i in items), run.period
    )
    for name, value in asdict(figures).items():
        setattr(slip, name, value)
    slip.rules = engine.frozen_rules(run.period)
    # Seuls ces deux avertissements dépendent des montants.
    amount_codes = {"BELOW_CNSS_FLOOR", "ITEMS_TO_VALIDATE"}
    slip.warnings = [c for c in slip.warnings if c not in amount_codes] + engine.amount_warnings(
        figures, run.period
    )
    run.revision += 1
    session.flush()


def add_item(
    session: Session,
    company_id: uuid.UUID,
    slip_id: uuid.UUID,
    *,
    kind: str,
    label: str,
    amount: int,
    actor_id: uuid.UUID,
) -> uuid.UUID:
    run = _draft(session, company_id, get_slip(session, company_id, slip_id).run_id)
    label = " ".join(label.split()) or engine.ITEM_LABELS[kind]
    if "\x00" in label or len(label) > 200:
        raise BusinessRuleError("Libellé invalide.")
    if len(list_items(session, company_id, [slip_id])[slip_id]) >= MAX_ITEMS_PER_SLIP:
        raise BusinessRuleError(f"{MAX_ITEMS_PER_SLIP} éléments au plus par bulletin.")
    item = PayrollItem(
        id=uuid.uuid4(),
        tenant_id=company_id,
        slip_id=slip_id,
        kind=kind,
        label=label,
        amount=amount,
    )
    session.add(item)
    session.flush()
    _recompute_slip(session, company_id, run, slip_id)
    record_event(
        session,
        action="payroll_item.added",
        entity_type="payroll_slip",
        entity_id=slip_id,
        actor_user_id=actor_id,
        payload={"lot_id": str(run.id), "element_id": str(item.id), "nature": kind},
    )
    return item.id


def remove_item(
    session: Session,
    company_id: uuid.UUID,
    slip_id: uuid.UUID,
    item_id: uuid.UUID,
    *,
    actor_id: uuid.UUID,
) -> None:
    run = _draft(session, company_id, get_slip(session, company_id, slip_id).run_id)
    item = session.scalar(
        select(PayrollItem).where(
            PayrollItem.tenant_id == company_id,
            PayrollItem.slip_id == slip_id,
            PayrollItem.id == item_id,
        )
    )
    if item is None:
        raise NotFoundError("Élément variable introuvable.")
    kind = item.kind
    session.delete(item)
    session.flush()
    _recompute_slip(session, company_id, run, slip_id)
    record_event(
        session,
        action="payroll_item.removed",
        entity_type="payroll_slip",
        entity_id=slip_id,
        actor_user_id=actor_id,
        payload={"lot_id": str(run.id), "element_id": str(item_id), "nature": kind},
    )


def _check_revision(run: PayrollRun, expected_revision: int) -> None:
    if run.revision != expected_revision:
        raise ConflictError("Le lot a été modifié ; actualisez la page avant de réessayer.")


def finalize_run(
    session: Session,
    company_id: uuid.UUID,
    run_id: uuid.UUID,
    *,
    expected_revision: int,
    actor_id: uuid.UUID,
) -> None:
    """Arrête le lot : il devient immuable (déclencheurs PostgreSQL)."""
    run = _draft(session, company_id, run_id)
    _check_revision(run, expected_revision)
    if is_outdated(session, company_id, run):
        raise ConflictError("Le registre a changé depuis le calcul : recalculez le lot d'abord.")
    run.status = "FINALIZED"
    run.finalized_at = utcnow()
    run.finalized_by_user_id = actor_id
    run.revision += 1
    session.flush()
    record_event(
        session,
        action="payroll_run.finalized",
        entity_type="payroll_run",
        entity_id=run_id,
        actor_user_id=actor_id,
        payload={"periode": run.period.strftime("%Y-%m")},
    )


def cancel_run(
    session: Session,
    company_id: uuid.UUID,
    run_id: uuid.UUID,
    *,
    reason: str,
    expected_revision: int,
    actor_id: uuid.UUID,
) -> None:
    """Annulation motivée d'un brouillon ou d'un lot arrêté ; rien n'est supprimé. Le motif,
    texte libre, reste sur le lot : l'audit n'en garde pas de copie (données personnelles)."""
    run = get_run(session, company_id, run_id, lock=True)
    if run.status == "CANCELLED":
        raise ConflictError("Ce lot est déjà annulé.")
    _check_revision(run, expected_revision)
    reason = reason.strip()
    if not 3 <= len(reason) <= 500 or "\x00" in reason:
        raise BusinessRuleError("Motif d'annulation requis (3 à 500 caractères).")
    previous = run.status
    run.status = "CANCELLED"
    run.cancelled_at = utcnow()
    run.cancelled_by_user_id = actor_id
    run.cancel_reason = reason
    run.revision += 1
    session.flush()
    record_event(
        session,
        action="payroll_run.cancelled",
        entity_type="payroll_run",
        entity_id=run_id,
        actor_user_id=actor_id,
        payload={"periode": run.period.strftime("%Y-%m"), "statut_precedent": previous},
    )
