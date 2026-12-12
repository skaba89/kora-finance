"""Registre des salariés et paie guinéenne en SIMULATION (P17).

Module « payroll » désactivé par défaut et permissions dédiées `payroll:read` /
`payroll:manage` : le lecteur du dossier n'a aucun accès. Aucune route ne crée d'écriture
comptable. Les routes de liste n'acceptent pas de recherche par nom : un paramètre d'URL
finirait dans les journaux d'accès.
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from kora.accounting.limits import MAX_LINE_AMOUNT
from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, Limit, Money, Offset, Page, RequestBody
from kora.auth.deps import Ctx, DbSession
from kora.core.errors import ErrorResponse
from kora.exports import service as exports
from kora.models.payroll import PayrollContract, PayrollEmployee, PayrollRun, PayrollSlip
from kora.payroll import SIMULATION_NOTICE, engine, proposal, registry, runs
from kora.tenancy.deps import PayrollManage, PayrollRead, TenantContext
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module

router = APIRouter(prefix="/companies/{company_id}/payroll", tags=["paie"])

ContractKind = Literal["CDI", "CDD", "STAGE", "AUTRE"]
RunStatus = Literal["DRAFT", "FINALIZED", "CANCELLED"]
ItemKind = Literal[
    "PRIME", "INDEMNITE", "HEURES_SUPPLEMENTAIRES", "ABSENCE", "AVANCE", "AUTRE_RETENUE"
]
WarningCode = Literal[
    "ENTRY_DURING_MONTH",
    "EXIT_DURING_MONTH",
    "CONTRACT_PARTIAL_MONTH",
    "SEVERAL_CONTRACTS",
    "CONTRACT_KIND_UNVERIFIED",
    "BELOW_CNSS_FLOOR",
    "ITEMS_TO_VALIDATE",
]
CheckCode = Literal[
    "GROSS", "NET_PAYABLE", "EMPLOYER_COST", "ITEMS_GAINS", "ITEMS_ABSENCES", "ITEMS_DEDUCTIONS"
]
ProposalCode = Literal[
    "GROSS",
    "CNSS_EMPLOYER",
    "VF_EXPENSE",
    "NET_PAYABLE",
    "CNSS_DUE",
    "RTS_DUE",
    "VF_DUE",
    "ADVANCES",
    "OTHER_DEDUCTIONS",
]
PositiveMoney = Annotated[Money, Field(gt=0, le=MAX_LINE_AMOUNT)]
OptionalText = Annotated[str | None, Field(max_length=120)]


class _FromAttributes(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PayrollCreatedOut(BaseModel):
    id: uuid.UUID


class PayrollContractOut(_FromAttributes):
    id: uuid.UUID
    kind: ContractKind
    base_salary: Money
    starts_on: date
    ends_on: date | None


class PayrollEmployeeOut(_FromAttributes):
    id: uuid.UUID
    matricule: str
    full_name: str
    job_title: str | None
    department: str | None
    category: str | None
    cnss_number: str | None
    hired_on: date
    left_on: date | None


class PayrollEmployeeRow(PayrollEmployeeOut):
    latest_contract: PayrollContractOut | None


class PayrollEmployeeDetail(PayrollEmployeeOut):
    contracts: list[PayrollContractOut]


class PayrollEmployeeIn(RequestBody):
    matricule: str = Field(min_length=1, max_length=32)
    full_name: str = Field(min_length=1, max_length=200)
    job_title: OptionalText = None
    department: OptionalText = None
    category: OptionalText = None
    cnss_number: str | None = Field(default=None, max_length=40)
    hired_on: date
    left_on: date | None = None

    def to_input(self) -> registry.EmployeeInput:
        return registry.EmployeeInput(**self.model_dump())


class PayrollContractIn(RequestBody):
    kind: ContractKind
    base_salary: PositiveMoney
    starts_on: date
    ends_on: date | None = None
    amends_current: bool = Field(
        default=False, description="Avenant : clôt la veille le contrat en cours"
    )


class PayrollContractEndIn(RequestBody):
    ends_on: date


class PayrollRunCreateIn(RequestBody):
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)


class PayrollRunFinalizeIn(RequestBody):
    expected_revision: int = Field(ge=1)


class PayrollRunCancelIn(RequestBody):
    expected_revision: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=500)


class PayrollItemIn(RequestBody):
    kind: ItemKind
    label: str = Field(default="", max_length=200)
    amount: PositiveMoney


class PayrollTotalsOut(_FromAttributes):
    slips: int
    base_salary: Money
    gains: Money
    absences: Money
    gross: Money
    cnss_employee: Money
    cnss_employer: Money
    rts: Money
    vf: Money
    net: Money
    advances: Money
    other_deductions: Money
    net_payable: Money
    employer_cost: Money


class PayrollCheckOut(_FromAttributes):
    code: CheckCode
    expected: Money
    actual: Money
    ok: bool


class PayrollRunRow(BaseModel):
    id: uuid.UUID
    period: date
    status: RunStatus
    revision: int
    created_at: datetime
    finalized_at: datetime | None
    cancelled_at: datetime | None
    cancel_reason: str | None
    totals: PayrollTotalsOut
    simulation: Literal[True] = True


class PayrollRunDetail(PayrollRunRow):
    notice: str
    outdated: bool = Field(description="Le registre a changé : recalcul requis avant l'arrêt")
    reconciled: bool
    checks: list[PayrollCheckOut]


class PayrollSlipRow(_FromAttributes):
    id: uuid.UUID
    employee_id: uuid.UUID
    matricule: str
    full_name: str
    job_title: str | None
    gross: Money
    cnss_employee: Money
    rts: Money
    advances: Money
    other_deductions: Money
    net_payable: Money
    cnss_employer: Money
    vf: Money
    employer_cost: Money
    warnings: list[WarningCode]


class PayrollItemOut(_FromAttributes):
    id: uuid.UUID
    kind: ItemKind
    label: str
    amount: Money


class PayrollFrozenBracketOut(BaseModel):
    upper: int | None
    rate_bp: int


class PayrollFrozenAmountOut(BaseModel):
    key: str
    value: int


class PayrollFrozenRuleOut(BaseModel):
    code: str
    label: str
    status: Literal["sourced_official", "sourced_secondary", "unverified"]
    effective_from: date
    source_title: str
    source_url: str
    source_article: str
    rate_bp: int | None
    brackets: list[PayrollFrozenBracketOut]
    amounts: list[PayrollFrozenAmountOut]


class PayrollSlipDetail(PayrollSlipRow):
    run_id: uuid.UUID
    run_status: RunStatus
    period: date
    department: str | None
    category: str | None
    cnss_number: str | None
    contract_kind: ContractKind
    base_salary: Money
    gains: Money
    absences: Money
    cnss_base: Money
    rts_base: Money
    net: Money
    items: list[PayrollItemOut]
    rules: list[PayrollFrozenRuleOut]
    reconciled: bool
    checks: list[PayrollCheckOut]
    notice: str
    simulation: Literal[True] = True


class PayrollProposalLineOut(_FromAttributes):
    code: ProposalCode
    label: str
    account_root: str | None
    account_label: str | None
    debit: Money
    credit: Money


class PayrollProposalOut(BaseModel):
    """Aperçu en lecture seule : aucun brouillon n'est créé."""

    notice: str
    lines: list[PayrollProposalLineOut]
    total_debit: Money
    total_credit: Money
    balanced: bool
    validated: Literal[False] = False


def _guard(db: Session, tenant: TenantContext) -> uuid.UUID:
    require_enabled_module(db, tenant.company_id, Module.PAYROLL)
    return tenant.company_id


# --- Registre


@router.get("/employees", responses=TENANT_ERRORS)
def list_employees(
    tenant: PayrollRead, db: DbSession, limit: Limit = 50, offset: Offset = 0
) -> Page[PayrollEmployeeRow]:
    """Registre trié par matricule, avec le contrat le plus récent."""
    company_id = _guard(db, tenant)
    employees, total = registry.list_employees(db, company_id, limit=limit, offset=offset)
    contracts = registry.list_contracts(db, company_id, [e.id for e in employees])
    return Page(
        items=[_employee_row(e, contracts[e.id]) for e in employees],
        total=total,
        limit=limit,
        offset=offset,
    )


def _employee_row(
    employee: PayrollEmployee, contracts: list[PayrollContract]
) -> PayrollEmployeeRow:
    return PayrollEmployeeRow(
        **PayrollEmployeeOut.model_validate(employee).model_dump(),
        latest_contract=PayrollContractOut.model_validate(contracts[-1]) if contracts else None,
    )


def _employee_detail(
    db: Session, company_id: uuid.UUID, employee_id: uuid.UUID
) -> PayrollEmployeeDetail:
    employee = registry.get_employee(db, company_id, employee_id)
    contracts = registry.list_contracts(db, company_id, [employee_id])[employee_id]
    return PayrollEmployeeDetail(
        **PayrollEmployeeOut.model_validate(employee).model_dump(),
        contracts=[PayrollContractOut.model_validate(c) for c in contracts],
    )


@router.post("/employees", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS)
def create_employee(
    tenant: PayrollManage, db: DbSession, body: PayrollEmployeeIn
) -> PayrollCreatedOut:
    company_id = _guard(db, tenant)
    employee_id = registry.create_employee(db, company_id, body.to_input(), actor_id=tenant.user.id)
    db.commit()
    return PayrollCreatedOut(id=employee_id)


@router.get("/employees/{employee_id}", responses=TENANT_ERRORS)
def get_employee(
    tenant: PayrollRead, db: DbSession, employee_id: uuid.UUID
) -> PayrollEmployeeDetail:
    return _employee_detail(db, _guard(db, tenant), employee_id)


@router.put("/employees/{employee_id}", responses=WRITE_ERRORS)
def update_employee(
    tenant: PayrollManage, db: DbSession, employee_id: uuid.UUID, body: PayrollEmployeeIn
) -> PayrollEmployeeDetail:
    """Met à jour la fiche ; le matricule n'est pas modifiable, ni le salaire (avenant)."""
    company_id = _guard(db, tenant)
    registry.update_employee(db, company_id, employee_id, body.to_input(), actor_id=tenant.user.id)
    db.commit()
    return _employee_detail(db, company_id, employee_id)


@router.post(
    "/employees/{employee_id}/contracts",
    status_code=status.HTTP_201_CREATED,
    responses=WRITE_ERRORS,
)
def create_contract(
    tenant: PayrollManage, db: DbSession, employee_id: uuid.UUID, body: PayrollContractIn
) -> PayrollCreatedOut:
    """Nouveau contrat ou avenant ; aucun chevauchement pour un même salarié."""
    company_id = _guard(db, tenant)
    contract_id = registry.create_contract(
        db,
        company_id,
        employee_id,
        registry.ContractInput(
            kind=body.kind,
            base_salary=body.base_salary,
            starts_on=body.starts_on,
            ends_on=body.ends_on,
            amends_current=body.amends_current,
        ),
        actor_id=tenant.user.id,
    )
    db.commit()
    return PayrollCreatedOut(id=contract_id)


@router.put("/employees/{employee_id}/contracts/{contract_id}/end", responses=WRITE_ERRORS)
def end_contract(
    tenant: PayrollManage,
    db: DbSession,
    employee_id: uuid.UUID,
    contract_id: uuid.UUID,
    body: PayrollContractEndIn,
) -> PayrollEmployeeDetail:
    company_id = _guard(db, tenant)
    registry.end_contract(
        db, company_id, employee_id, contract_id, body.ends_on, actor_id=tenant.user.id
    )
    db.commit()
    return _employee_detail(db, company_id, employee_id)


# --- Lots mensuels


def _run_fields(run: PayrollRun, totals: runs.RunTotals) -> dict[str, Any]:
    return {
        "id": run.id,
        "period": run.period,
        "status": run.status,
        "revision": run.revision,
        "created_at": run.created_at,
        "finalized_at": run.finalized_at,
        "cancelled_at": run.cancelled_at,
        "cancel_reason": run.cancel_reason,
        "totals": PayrollTotalsOut.model_validate(totals),
    }


def _run_detail(db: Session, company_id: uuid.UUID, run_id: uuid.UUID) -> PayrollRunDetail:
    run = runs.get_run(db, company_id, run_id)
    totals = runs.run_totals(db, company_id, [run_id])[run_id]
    checks = runs.reconcile(totals) + runs.reconcile_items(
        totals, runs.run_item_totals(db, company_id, run_id)
    )
    return PayrollRunDetail(
        **_run_fields(run, totals),
        notice=SIMULATION_NOTICE,
        outdated=runs.is_outdated(db, company_id, run),
        reconciled=all(check.ok for check in checks),
        checks=[PayrollCheckOut.model_validate(check) for check in checks],
    )


@router.get("/runs", responses=TENANT_ERRORS)
def list_runs(
    tenant: PayrollRead, db: DbSession, limit: Limit = 50, offset: Offset = 0
) -> Page[PayrollRunRow]:
    company_id = _guard(db, tenant)
    rows, total = runs.list_runs(db, company_id, limit=limit, offset=offset)
    totals = runs.run_totals(db, company_id, [r.id for r in rows])
    return Page(
        items=[PayrollRunRow(**_run_fields(r, totals[r.id])) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/runs", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS)
def create_run(tenant: PayrollManage, db: DbSession, body: PayrollRunCreateIn) -> PayrollCreatedOut:
    """Crée le brouillon du mois depuis les contrats actifs ; un seul lot non annulé."""
    company_id = _guard(db, tenant)
    run_id = runs.create_run(
        db, company_id, date(body.year, body.month, 1), actor_id=tenant.user.id
    )
    db.commit()
    return PayrollCreatedOut(id=run_id)


@router.get("/runs/{run_id}", responses=TENANT_ERRORS)
def get_run(tenant: PayrollRead, db: DbSession, run_id: uuid.UUID) -> PayrollRunDetail:
    return _run_detail(db, _guard(db, tenant), run_id)


@router.get("/runs/{run_id}/payslips", responses=TENANT_ERRORS)
def list_payslips(
    tenant: PayrollRead, db: DbSession, run_id: uuid.UUID, limit: Limit = 50, offset: Offset = 0
) -> Page[PayrollSlipRow]:
    company_id = _guard(db, tenant)
    runs.get_run(db, company_id, run_id)
    return Page(
        items=[
            PayrollSlipRow.model_validate(slip)
            for slip in runs.list_slips(db, company_id, run_id, limit=limit, offset=offset)
        ],
        total=runs.run_totals(db, company_id, [run_id])[run_id].slips,
        limit=limit,
        offset=offset,
    )


@router.post("/runs/{run_id}/recalculate", responses=WRITE_ERRORS)
def recalculate_run(tenant: PayrollManage, db: DbSession, run_id: uuid.UUID) -> PayrollRunDetail:
    """Réaligne un brouillon sur le registre ; les éléments variables sont conservés."""
    company_id = _guard(db, tenant)
    runs.recalculate_run(db, company_id, run_id, actor_id=tenant.user.id)
    db.commit()
    return _run_detail(db, company_id, run_id)


@router.post("/runs/{run_id}/finalize", responses=WRITE_ERRORS)
def finalize_run(
    tenant: PayrollManage, db: DbSession, run_id: uuid.UUID, body: PayrollRunFinalizeIn
) -> PayrollRunDetail:
    """Arrête le lot : bulletins et éléments deviennent immuables."""
    company_id = _guard(db, tenant)
    runs.finalize_run(
        db,
        company_id,
        run_id,
        expected_revision=body.expected_revision,
        actor_id=tenant.user.id,
    )
    db.commit()
    return _run_detail(db, company_id, run_id)


@router.post("/runs/{run_id}/cancel", responses=WRITE_ERRORS)
def cancel_run(
    tenant: PayrollManage, db: DbSession, run_id: uuid.UUID, body: PayrollRunCancelIn
) -> PayrollRunDetail:
    """Annulation motivée : le lot reste consultable, le mois redevient disponible."""
    company_id = _guard(db, tenant)
    runs.cancel_run(
        db,
        company_id,
        run_id,
        reason=body.reason,
        expected_revision=body.expected_revision,
        actor_id=tenant.user.id,
    )
    db.commit()
    return _run_detail(db, company_id, run_id)


@router.get("/runs/{run_id}/entry-proposal", responses={**TENANT_ERRORS, 422: TENANT_ERRORS[404]})
def entry_proposal(tenant: PayrollRead, db: DbSession, run_id: uuid.UUID) -> PayrollProposalOut:
    """Aperçu équilibré de l'écriture de paie ; rien n'est enregistré."""
    company_id = _guard(db, tenant)
    runs.get_run(db, company_id, run_id)
    lines = proposal.entry_proposal(runs.run_totals(db, company_id, [run_id])[run_id])
    debit, credit = sum(x.debit for x in lines), sum(x.credit for x in lines)
    return PayrollProposalOut(
        notice=proposal.PROPOSAL_NOTICE,
        lines=[PayrollProposalLineOut.model_validate(line) for line in lines],
        total_debit=debit,
        total_credit=credit,
        balanced=debit == credit,
    )


# --- Bulletins


def _slip_detail(db: Session, company_id: uuid.UUID, slip_id: uuid.UUID) -> PayrollSlipDetail:
    slip = runs.get_slip(db, company_id, slip_id)
    run = runs.get_run(db, company_id, slip.run_id)
    items = runs.list_items(db, company_id, [slip_id])[slip_id]
    checks = runs.reconcile(slip) + runs.reconcile_items(
        slip, engine.sum_items((i.kind, i.amount) for i in items)
    )
    fields = {name: getattr(slip, name) for name in _SLIP_COLUMNS}
    return PayrollSlipDetail(
        **fields,
        run_status=run.status,
        period=run.period,
        items=[PayrollItemOut.model_validate(item) for item in items],
        reconciled=all(check.ok for check in checks),
        checks=[PayrollCheckOut.model_validate(check) for check in checks],
        notice=SIMULATION_NOTICE,
    )


_SLIP_COLUMNS = tuple(
    name for name in PayrollSlipDetail.model_fields if name in PayrollSlip.__table__.columns
)


@router.get("/payslips/{slip_id}", responses=TENANT_ERRORS)
def get_payslip(tenant: PayrollRead, db: DbSession, slip_id: uuid.UUID) -> PayrollSlipDetail:
    return _slip_detail(db, _guard(db, tenant), slip_id)


@router.post(
    "/payslips/{slip_id}/items", status_code=status.HTTP_201_CREATED, responses=WRITE_ERRORS
)
def add_item(
    tenant: PayrollManage, db: DbSession, slip_id: uuid.UUID, body: PayrollItemIn
) -> PayrollSlipDetail:
    """Ajoute un élément variable en montant et recalcule le bulletin (brouillon)."""
    company_id = _guard(db, tenant)
    runs.add_item(
        db,
        company_id,
        slip_id,
        kind=body.kind,
        label=body.label,
        amount=body.amount,
        actor_id=tenant.user.id,
    )
    db.commit()
    return _slip_detail(db, company_id, slip_id)


@router.delete("/payslips/{slip_id}/items/{item_id}", responses=WRITE_ERRORS)
def remove_item(
    tenant: PayrollManage, db: DbSession, slip_id: uuid.UUID, item_id: uuid.UUID
) -> PayrollSlipDetail:
    company_id = _guard(db, tenant)
    runs.remove_item(db, company_id, slip_id, item_id, actor_id=tenant.user.id)
    db.commit()
    return _slip_detail(db, company_id, slip_id)


# --- Documents simulés


def _file(media: tuple[exports.Format, ...]) -> dict[int | str, dict[str, Any]]:
    return {
        200: {
            "content": {
                exports.MEDIA_TYPES[name]: {"schema": {"type": "string", "format": "binary"}}
                for name in media
            },
            "description": "Document simulé, non réglementaire",
        },
        **TENANT_ERRORS,
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
    }


def _download(exported: exports.ExportFile) -> Response:
    return Response(
        content=exported.content,
        media_type=exported.media_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="{exported.filename}"; '
                f"filename*=UTF-8''{quote(exported.filename)}"
            ),
            "Cache-Control": "no-store",
        },
    )


@router.get("/payslips/{slip_id}/export", response_class=Response, responses=_file(("pdf",)))
def export_payslip(
    tenant: PayrollRead,
    db: DbSession,
    ctx: Ctx,
    slip_id: uuid.UUID,
    file_format: Annotated[Literal["pdf"], Query(alias="format")] = "pdf",
) -> Response:
    """Bulletin PDF simulé ; quota et audit communs aux exports."""
    company_id = _guard(db, tenant)
    return _download(
        exports.generate_payroll(
            db,
            company_id,
            slip_id,
            kind="bulletin-paie",
            file_format=file_format,
            actor_user_id=tenant.user.id,
            ctx=ctx,
        )
    )


@router.get(
    "/runs/{run_id}/journal/export", response_class=Response, responses=_file(("pdf", "xlsx"))
)
def export_journal(
    tenant: PayrollRead,
    db: DbSession,
    ctx: Ctx,
    run_id: uuid.UUID,
    file_format: Annotated[exports.Format, Query(alias="format")],
) -> Response:
    """Journal de paie simulé du lot, en Excel ou PDF."""
    company_id = _guard(db, tenant)
    return _download(
        exports.generate_payroll(
            db,
            company_id,
            run_id,
            kind="journal-paie",
            file_format=file_format,
            actor_user_id=tenant.user.id,
            ctx=ctx,
        )
    )
