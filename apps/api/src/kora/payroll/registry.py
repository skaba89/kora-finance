"""Registre des salariés et de leurs contrats datés.

Un salaire ne s'écrase jamais : toute modification est un nouveau contrat (avenant).
L'audit ne contient que des identifiants et les noms des champs modifiés : ni nom de
personne, ni montant individuel.
"""

import re
import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, NotFoundError
from kora.models.identity import Company
from kora.models.payroll import PayrollContract, PayrollEmployee

_MATRICULE = re.compile(r"[A-Z0-9][A-Z0-9._/-]{0,31}")
# Les règles du registre fiscal sont exprimées en francs guinéens.
PAYROLL_CURRENCY = "GNF"


@dataclass(frozen=True)
class EmployeeInput:
    matricule: str
    full_name: str
    job_title: str | None
    department: str | None
    category: str | None
    cnss_number: str | None
    hired_on: date
    left_on: date | None


@dataclass(frozen=True)
class ContractInput:
    kind: str
    base_salary: int
    starts_on: date
    ends_on: date | None
    # Avenant : clôt la veille le contrat en cours à cette date, dans la même transaction.
    amends_current: bool = False


def require_gnf(session: Session, company_id: uuid.UUID) -> Company:
    company = session.get(Company, company_id)
    if company is None:
        raise NotFoundError("Dossier introuvable.")
    if company.currency != PAYROLL_CURRENCY:
        raise BusinessRuleError("La paie simulée n'est disponible que pour un dossier en GNF.")
    return company


def _text(value: str | None, label: str, *, maximum: int, required: bool = False) -> str | None:
    cleaned = " ".join((value or "").split())
    if "\x00" in cleaned or len(cleaned) > maximum or (required and not cleaned):
        raise BusinessRuleError(f"{label} : valeur invalide.")
    return cleaned or None


def _check_dates(hired_on: date, left_on: date | None) -> None:
    if left_on is not None and left_on < hired_on:
        raise BusinessRuleError("La date de sortie précède la date d'entrée.")


def _identity(data: EmployeeInput) -> dict[str, str | None]:
    return {
        "full_name": _text(data.full_name, "Nom", maximum=200, required=True),
        "job_title": _text(data.job_title, "Fonction", maximum=120),
        "department": _text(data.department, "Département", maximum=120),
        "category": _text(data.category, "Catégorie professionnelle", maximum=120),
        "cnss_number": _text(data.cnss_number, "Numéro CNSS", maximum=40),
    }


def list_employees(
    session: Session, company_id: uuid.UUID, *, limit: int, offset: int
) -> tuple[list[PayrollEmployee], int]:
    total = session.scalar(
        select(func.count())
        .select_from(PayrollEmployee)
        .where(PayrollEmployee.tenant_id == company_id)
    )
    rows = session.scalars(
        select(PayrollEmployee)
        .where(PayrollEmployee.tenant_id == company_id)
        .order_by(PayrollEmployee.matricule, PayrollEmployee.id)
        .limit(limit)
        .offset(offset)
    )
    return list(rows), total or 0


def get_employee(
    session: Session, company_id: uuid.UUID, employee_id: uuid.UUID, *, lock: bool = False
) -> PayrollEmployee:
    query = select(PayrollEmployee).where(
        PayrollEmployee.tenant_id == company_id, PayrollEmployee.id == employee_id
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    employee = session.scalar(query)
    if employee is None:
        raise NotFoundError("Salarié introuvable.")
    return employee


def list_contracts(
    session: Session, company_id: uuid.UUID, employee_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[PayrollContract]]:
    """Contrats par salarié, du plus ancien au plus récent."""
    contracts: dict[uuid.UUID, list[PayrollContract]] = {i: [] for i in employee_ids}
    for row in session.scalars(
        select(PayrollContract)
        .where(
            PayrollContract.tenant_id == company_id, PayrollContract.employee_id.in_(employee_ids)
        )
        .order_by(PayrollContract.starts_on)
        .execution_options(populate_existing=True)
    ):
        contracts[row.employee_id].append(row)
    return contracts


def create_employee(
    session: Session, company_id: uuid.UUID, data: EmployeeInput, *, actor_id: uuid.UUID
) -> uuid.UUID:
    require_gnf(session, company_id)
    matricule = data.matricule.strip().upper()
    if not _MATRICULE.fullmatch(matricule):
        raise BusinessRuleError(
            "Matricule invalide : lettres, chiffres et . _ / - uniquement (32 caractères au plus)."
        )
    _check_dates(data.hired_on, data.left_on)
    employee_id = uuid.uuid4()
    created = session.scalar(
        insert(PayrollEmployee)
        .values(
            id=employee_id,
            tenant_id=company_id,
            matricule=matricule,
            hired_on=data.hired_on,
            left_on=data.left_on,
            **_identity(data),
        )
        .on_conflict_do_nothing(index_elements=["tenant_id", "matricule"])
        .returning(PayrollEmployee.id)
    )
    if created is None:
        raise ConflictError("Ce matricule est déjà utilisé dans le dossier.")
    record_event(
        session,
        action="payroll_employee.created",
        entity_type="payroll_employee",
        entity_id=employee_id,
        actor_user_id=actor_id,
    )
    return employee_id


def update_employee(
    session: Session,
    company_id: uuid.UUID,
    employee_id: uuid.UUID,
    data: EmployeeInput,
    *,
    actor_id: uuid.UUID,
) -> PayrollEmployee:
    """Le matricule identifie le salarié : il n'est pas modifiable."""
    employee = get_employee(session, company_id, employee_id, lock=True)
    if data.matricule.strip().upper() != employee.matricule:
        raise BusinessRuleError("Le matricule d'un salarié n'est pas modifiable.")
    _check_dates(data.hired_on, data.left_on)
    contracts = list_contracts(session, company_id, [employee_id])[employee_id]
    if contracts and contracts[0].starts_on < data.hired_on:
        raise BusinessRuleError("Un contrat commence avant cette date d'entrée.")
    if contracts and data.left_on is not None and contracts[-1].starts_on > data.left_on:
        raise BusinessRuleError("Un contrat commence après cette date de sortie.")
    values: dict[str, object] = {
        **_identity(data),
        "hired_on": data.hired_on,
        "left_on": data.left_on,
    }
    changed = sorted(name for name, value in values.items() if getattr(employee, name) != value)
    if not changed:
        return employee
    for name in changed:
        setattr(employee, name, values[name])
    session.flush()
    record_event(
        session,
        action="payroll_employee.updated",
        entity_type="payroll_employee",
        entity_id=employee_id,
        actor_user_id=actor_id,
        payload={"champs": list(changed)},
    )
    return employee


def _overlaps(contract: PayrollContract, starts_on: date, ends_on: date | None) -> bool:
    return (ends_on is None or contract.starts_on <= ends_on) and (
        contract.ends_on is None or contract.ends_on >= starts_on
    )


def create_contract(
    session: Session,
    company_id: uuid.UUID,
    employee_id: uuid.UUID,
    data: ContractInput,
    *,
    actor_id: uuid.UUID,
) -> uuid.UUID:
    """Nouveau contrat ou avenant. Le verrou du salarié sérialise les créations ; la
    contrainte d'exclusion PostgreSQL reste la garantie finale."""
    require_gnf(session, company_id)
    employee = get_employee(session, company_id, employee_id, lock=True)
    if data.ends_on is not None and data.ends_on < data.starts_on:
        raise BusinessRuleError("La fin du contrat précède son début.")
    if data.starts_on < employee.hired_on:
        raise BusinessRuleError("Le contrat commence avant la date d'entrée du salarié.")
    if employee.left_on is not None and data.starts_on > employee.left_on:
        raise BusinessRuleError("Le contrat commence après la date de sortie du salarié.")
    contracts = list_contracts(session, company_id, [employee_id])[employee_id]
    amended: PayrollContract | None = None
    if data.amends_current:
        amended = next(
            (
                c
                for c in contracts
                if c.starts_on < data.starts_on
                and (c.ends_on is None or c.ends_on >= data.starts_on)
            ),
            None,
        )
        if amended is None:
            raise BusinessRuleError("Aucun contrat en cours à la veille de cette date d'effet.")
    if any(c is not amended and _overlaps(c, data.starts_on, data.ends_on) for c in contracts):
        raise ConflictError("Ce contrat chevauche un contrat existant du salarié.")
    contract_id = uuid.uuid4()
    try:
        with session.begin_nested():
            if amended is not None:
                amended.ends_on = data.starts_on - timedelta(days=1)
                session.flush()
            session.add(
                PayrollContract(
                    id=contract_id,
                    tenant_id=company_id,
                    employee_id=employee_id,
                    kind=data.kind,
                    base_salary=data.base_salary,
                    starts_on=data.starts_on,
                    ends_on=data.ends_on,
                    created_by_user_id=actor_id,
                )
            )
            session.flush()
    except IntegrityError as exc:
        raise ConflictError("Ce contrat chevauche un contrat existant du salarié.") from exc
    record_event(
        session,
        action="payroll_contract.created",
        entity_type="payroll_contract",
        entity_id=contract_id,
        actor_user_id=actor_id,
        payload={
            "salarie_id": str(employee_id),
            "debut": data.starts_on.isoformat(),
            "fin": data.ends_on.isoformat() if data.ends_on else None,
            "avenant_de": str(amended.id) if amended is not None else None,
        },
    )
    return contract_id


def end_contract(
    session: Session,
    company_id: uuid.UUID,
    employee_id: uuid.UUID,
    contract_id: uuid.UUID,
    ends_on: date,
    *,
    actor_id: uuid.UUID,
) -> None:
    """Fixe ou corrige la date de fin ; le salaire et le début restent inchangés."""
    get_employee(session, company_id, employee_id, lock=True)
    contracts = list_contracts(session, company_id, [employee_id])[employee_id]
    contract = next((c for c in contracts if c.id == contract_id), None)
    if contract is None:
        raise NotFoundError("Contrat introuvable.")
    if ends_on < contract.starts_on:
        raise BusinessRuleError("La fin du contrat précède son début.")
    if any(c is not contract and _overlaps(c, contract.starts_on, ends_on) for c in contracts):
        raise ConflictError("Cette date de fin chevauche un autre contrat du salarié.")
    contract.ends_on = ends_on
    session.flush()
    record_event(
        session,
        action="payroll_contract.ended",
        entity_type="payroll_contract",
        entity_id=contract_id,
        actor_user_id=actor_id,
        payload={"salarie_id": str(employee_id), "fin": ends_on.isoformat()},
    )
