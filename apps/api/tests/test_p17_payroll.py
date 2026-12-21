"""P17 : registre des salariés et lots de paie simulés, de bout en bout (HTTP + PostgreSQL)."""

import io
import logging
import threading
import uuid
from collections.abc import Callable
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from kora.core.errors import ConflictError
from kora.db.session import get_sessionmaker
from kora.db.tenant import bind_tenant
from kora.exports import pdf as pdf_renderer
from kora.exports.document import Document
from kora.models.audit import AuditEvent
from kora.models.identity import User
from kora.models.ledger import JournalEntry
from kora.models.payroll import PayrollContract, PayrollItem, PayrollRun, PayrollSlip
from kora.payroll import SIMULATION_BANNER, runs
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import module_configuration, set_module_override
from kora.tenancy.modules import CATALOG, Module, ModuleStatus
from tests.conftest import CompanyFixture, UserFixture

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
Enable = Callable[[CompanyFixture], None]
NAME = "Fatoumata Binta Camara"


@pytest.fixture
def enable_payroll(db: Session, make_user: MakeUser) -> Enable:
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()

    def _enable(company: CompanyFixture) -> None:
        bind_tenant(db, None)
        bind_module_client(db, admin.id, company.id)
        set_module_override(
            db,
            company.id,
            actor_id=admin.id,
            module=Module.PAYROLL,
            enabled=True,
            expected_revision=0,
        )
        db.commit()

    return _enable


class Payroll:
    """Raccourcis d'appel à l'API de paie pour un dossier."""

    def __init__(self, client: TestClient, company: CompanyFixture) -> None:
        self.client = client
        self.company = company
        self.base = f"/api/v1/companies/{company.id}/payroll"

    def call(self, method: str, path: str, expected: int = 200, **kwargs: Any) -> Any:
        response = self.client.request(
            method, self.base + path, headers=self.company.headers, **kwargs
        )
        assert response.status_code == expected, f"{method} {path} : {response.text}"
        is_json = response.headers.get("content-type", "").startswith("application/json")
        return response.json() if is_json else response

    def employee(self, matricule: str = "E-001", **fields: Any) -> str:
        body = {
            "matricule": matricule,
            "full_name": NAME,
            "hired_on": "2026-01-01",
            **fields,
        }
        return str(self.call("POST", "/employees", 201, json=body)["id"])

    def contract(self, employee: str, salary: int, expected: int = 201, **fields: Any) -> Any:
        body = {
            "kind": "CDI",
            "base_salary": str(salary),
            "starts_on": "2026-01-01",
            **fields,
        }
        return self.call("POST", f"/employees/{employee}/contracts", expected, json=body)

    def hire(self, matricule: str, salary: int, **fields: Any) -> str:
        employee = self.employee(matricule, **fields)
        self.contract(employee, salary, starts_on=fields.get("hired_on", "2026-01-01"))
        return employee

    def run(self, month: int = 3, expected: int = 201, year: int = 2026) -> Any:
        created = self.call("POST", "/runs", expected, json={"year": year, "month": month})
        return created["id"] if expected == 201 else created

    def slips(self, run: str) -> dict[str, Any]:
        items = self.call("GET", f"/runs/{run}/payslips")["items"]
        return {slip["matricule"]: slip for slip in items}

    def item(self, slip: str, kind: str, amount: int, expected: int = 201) -> Any:
        return self.call(
            "POST",
            f"/payslips/{slip}/items",
            expected,
            json={"kind": kind, "label": "", "amount": str(amount)},
        )

    def finalize(self, run: str, expected: int = 200, revision: int | None = None) -> Any:
        if revision is None:
            revision = self.call("GET", f"/runs/{run}")["revision"]
        return self.call(
            "POST", f"/runs/{run}/finalize", expected, json={"expected_revision": revision}
        )

    def cancel(self, run: str, reason: str = "Erreur de saisie", expected: int = 200) -> Any:
        revision = self.call("GET", f"/runs/{run}")["revision"]
        return self.call(
            "POST",
            f"/runs/{run}/cancel",
            expected,
            json={"expected_revision": revision, "reason": reason},
        )


@pytest.fixture
def payroll(client: TestClient, make_company: MakeCompany, enable_payroll: Enable) -> Payroll:
    company = make_company()
    enable_payroll(company)
    return Payroll(client, company)


def _sum(rows: list[dict[str, Any]], field: str) -> int:
    return sum(int(row[field]) for row in rows)


# --- Module et permissions


def test_module_livre_mais_desactive_par_defaut(
    client: TestClient, db: Session, make_company: MakeCompany
) -> None:
    definition = CATALOG[Module.PAYROLL]
    assert (definition.released, definition.default_enabled) == (True, False)
    assert definition.dependencies == {Module.ACCOUNTING}
    company = make_company()
    bind_tenant(db, company.id)
    states = {row.module: row.configured_status for row in module_configuration(db, company.id)}
    assert states[Module.PAYROLL] == ModuleStatus.DISABLED
    inactive = Payroll(client, company)
    some = uuid.uuid4()
    inactive.call("GET", "/employees", 403)
    inactive.call("GET", "/runs", 403)
    inactive.call("GET", f"/payslips/{some}/export", 403)
    inactive.call("GET", f"/runs/{some}/journal/export", 403, params={"format": "xlsx"})
    inactive.call("GET", f"/runs/{some}/entry-proposal", 403)
    inactive.run(expected=403)
    inactive.call(
        "POST",
        "/employees",
        403,
        json={"matricule": "A", "full_name": "B", "hired_on": "2026-01-01"},
    )


def test_lecteur_refuse_comptable_autorise(
    client: TestClient, payroll: Payroll, make_user: MakeUser
) -> None:
    payroll.hire("E-001", 3_000_000)
    run = payroll.run()
    slip = payroll.slips(run)["E-001"]["id"]
    statuses = {}
    for role in ("PME_LECTEUR", "PME_COMPTABLE"):
        member = make_user()
        added = client.post(
            f"/api/v1/companies/{payroll.company.id}/members",
            headers=payroll.company.headers,
            json={"email": member.email, "role": role},
        )
        assert added.status_code == 201
        headers = member.headers(client)
        statuses[role] = {
            client.get(payroll.base + path, headers=headers).status_code
            for path in (
                "/employees",
                "/runs",
                f"/runs/{run}",
                f"/runs/{run}/payslips",
                f"/runs/{run}/entry-proposal",
                f"/runs/{run}/journal/export?format=xlsx",
                f"/payslips/{slip}",
                f"/payslips/{slip}/export",
            )
        }
        permissions = next(
            c["permissions"]
            for c in client.get("/api/v1/companies", headers=headers).json()
            if c["company"]["id"] == str(payroll.company.id)
        )
        assert ("payroll:read" in permissions) == (role == "PME_COMPTABLE")
    assert statuses == {"PME_LECTEUR": {403}, "PME_COMPTABLE": {200}}


def test_isolation_entre_dossiers(
    client: TestClient, make_company: MakeCompany, enable_payroll: Enable, db: Session
) -> None:
    companies = make_company(), make_company()
    for company in companies:
        enable_payroll(company)
    mine, other = (Payroll(client, c) for c in companies)
    employee = mine.hire("E-001", 3_000_000)
    run = mine.run()
    slip = mine.slips(run)["E-001"]["id"]
    # Même matricule possible ailleurs ; mes identifiants y sont introuvables.
    other.employee("E-001")
    for path in (f"/employees/{employee}", f"/runs/{run}", f"/payslips/{slip}"):
        other.call("GET", path, 404)
    other.call("GET", f"/payslips/{slip}/export", 404)
    other.contract(employee, 1_000_000, 404, starts_on="2027-01-01")
    other.item(slip, "PRIME", 1, 404)
    assert other.call("GET", "/runs")["total"] == 0
    bind_tenant(db, other.company.id)
    assert db.scalars(select(PayrollSlip)).all() == []


# --- Registre et contrats


def test_matricule_unique_normalise_et_non_modifiable(payroll: Payroll) -> None:
    employee = payroll.employee(" e-001 ", job_title="Caissière", cnss_number="")
    body = {"matricule": "E-001", "full_name": "Autre Nom", "hired_on": "2026-01-01"}
    payroll.call("POST", "/employees", 409, json=body)
    payroll.call("POST", "/employees", 422, json={**body, "matricule": "É 1"})
    payroll.call(
        "POST", "/employees", 422, json={**body, "matricule": "X", "left_on": "2025-12-31"}
    )
    detail = payroll.call("GET", f"/employees/{employee}")
    assert (detail["matricule"], detail["cnss_number"]) == ("E-001", None)
    payroll.call("PUT", f"/employees/{employee}", 422, json={**body, "matricule": "E-002"})
    updated = payroll.call(
        "PUT", f"/employees/{employee}", json={**body, "department": " Ventes  Conakry "}
    )
    assert updated["department"] == "Ventes Conakry"
    assert updated["job_title"] is None


def test_contrats_sans_chevauchement_et_avenant(payroll: Payroll) -> None:
    employee = payroll.employee()
    payroll.contract(employee, 2_000_000)
    payroll.contract(employee, 2_500_000, 409, starts_on="2026-04-01")
    payroll.contract(employee, 2_500_000, 422, starts_on="2025-12-31")  # avant l'entrée
    payroll.contract(employee, 0, 422, starts_on="2026-04-01", amends_current=True)
    payroll.contract(employee, 2_500_000, starts_on="2026-04-01", amends_current=True)
    contracts = payroll.call("GET", f"/employees/{employee}")["contracts"]
    # L'ancien salaire est conservé, son contrat clos la veille de l'avenant.
    assert [(c["base_salary"], c["starts_on"], c["ends_on"]) for c in contracts] == [
        ("2000000", "2026-01-01", "2026-03-31"),
        ("2500000", "2026-04-01", None),
    ]
    first = contracts[0]["id"]
    payroll.call(
        "PUT", f"/employees/{employee}/contracts/{first}/end", 409, json={"ends_on": "2026-04-01"}
    )
    payroll.call(
        "PUT", f"/employees/{employee}/contracts/{first}/end", json={"ends_on": "2026-02-28"}
    )
    payroll.contract(employee, 1, 422, starts_on="2026-03-15", amends_current=True)


def _sql(db: Session, company: CompanyFixture, statement: str, **params: Any) -> None:
    bind_tenant(db, company.id)
    try:
        db.execute(text(statement), params)
        db.commit()
    finally:
        db.rollback()


def test_contrats_proteges_par_postgresql(payroll: Payroll, db: Session) -> None:
    employee = payroll.hire("E-001", 2_000_000)
    other = payroll.employee("E-002")
    insert = (
        "INSERT INTO payroll_contracts (id, tenant_id, employee_id, kind, base_salary, "
        "starts_on, ends_on, created_by_user_id) VALUES (gen_random_uuid(), :t, :e, 'CDI', 5, "
        ":s, :f, :u)"
    )
    params = {"t": payroll.company.id, "u": payroll.company.owner.id}
    with pytest.raises(IntegrityError, match="ex_payroll_contracts_no_overlap"):
        _sql(db, payroll.company, insert, e=employee, s="2027-06-01", f=None, **params)
    # Un autre salarié n'est pas concerné ; dates contiguës permises, jour commun refusé.
    _sql(db, payroll.company, insert, e=other, s="2026-01-01", f="2026-01-31", **params)
    _sql(db, payroll.company, insert, e=other, s="2026-02-01", f=None, **params)
    with pytest.raises(IntegrityError, match="ex_payroll_contracts_no_overlap"):
        _sql(db, payroll.company, insert, e=other, s="2026-01-31", f="2026-01-31", **params)
    with pytest.raises(IntegrityError, match="seule la date de fin"):
        _sql(db, payroll.company, "UPDATE payroll_contracts SET base_salary = base_salary + 1")
    with pytest.raises(ProgrammingError, match="permission denied"):
        _sql(db, payroll.company, "DELETE FROM payroll_contracts")


def test_contrats_simultanes_un_seul_enregistre(payroll: Payroll) -> None:
    employee = payroll.employee()
    barrier = threading.Barrier(2)
    results: list[int] = []

    def create() -> None:
        barrier.wait()
        response = payroll.client.post(
            f"{payroll.base}/employees/{employee}/contracts",
            headers=payroll.company.headers,
            json={"kind": "CDI", "base_salary": "1000000", "starts_on": "2026-01-01"},
        )
        results.append(response.status_code)

    threads = [threading.Thread(target=create) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == [201, 409]


# --- Lots mensuels


def test_reconciliations_du_lot_et_des_bulletins(payroll: Payroll) -> None:
    payroll.hire("E-001", 3_000_000)
    payroll.hire("E-002", 1_234_567)
    payroll.hire("E-003", 25_000_019)
    run = payroll.run()
    slip = payroll.slips(run)["E-001"]["id"]
    for kind, amount in (
        ("PRIME", 300_000),
        ("INDEMNITE", 150_000),
        ("HEURES_SUPPLEMENTAIRES", 50_000),
        ("ABSENCE", 200_000),
        ("AVANCE", 100_000),
        ("AUTRE_RETENUE", 50_000),
    ):
        detail = payroll.item(slip, kind, amount)
    assert detail["gross"] == "3300000"
    assert detail["net_payable"] == "2911000"
    assert detail["employer_cost"] == "3948000"
    assert detail["reconciled"] is True
    assert "ITEMS_TO_VALIDATE" in detail["warnings"]
    assert {r["code"]: r["status"] for r in detail["rules"]}["CNSS_SALARIE"] == "sourced_secondary"

    rows = list(payroll.slips(run).values())
    for row in rows:
        values = {k: int(v) for k, v in row.items() if isinstance(v, str) and v.isdigit()}
        assert values["net_payable"] == (
            values["gross"]
            - values["cnss_employee"]
            - values["rts"]
            - values["advances"]
            - values["other_deductions"]
        )
        assert values["employer_cost"] == values["gross"] + values["cnss_employer"] + values["vf"]
    lot = payroll.call("GET", f"/runs/{run}")
    assert lot["reconciled"] is True
    assert lot["simulation"] is True
    assert {c["code"] for c in lot["checks"]} >= {"NET_PAYABLE", "EMPLOYER_COST", "ITEMS_GAINS"}
    assert lot["totals"]["slips"] == 3
    for field in (
        "gross",
        "cnss_employee",
        "cnss_employer",
        "rts",
        "vf",
        "advances",
        "other_deductions",
        "net_payable",
        "employer_cost",
    ):
        assert int(lot["totals"][field]) == _sum(rows, field), field


def test_brut_ou_net_negatif_refuse_sans_rien_enregistrer(payroll: Payroll) -> None:
    payroll.hire("E-001", 1_000_000)
    run = payroll.run()
    slip = payroll.slips(run)["E-001"]["id"]
    assert "brut négatif" in payroll.item(slip, "ABSENCE", 1_000_001, 422)["detail"]
    assert "net à payer négatif" in payroll.item(slip, "AVANCE", 950_001, 422)["detail"]
    payroll.item(slip, "PRIME", 0, 422)
    detail = payroll.call("GET", f"/payslips/{slip}")
    assert (detail["items"], detail["net_payable"]) == ([], "950000")
    added = payroll.item(slip, "AVANCE", 950_000)
    assert added["net_payable"] == "0"
    removed = payroll.call("DELETE", f"/payslips/{slip}/items/{added['items'][0]['id']}")
    assert (removed["items"], removed["net_payable"]) == ([], "950000")


def test_mois_sans_regle_ou_sans_contrat_refuse(
    client: TestClient, payroll: Payroll, make_company: MakeCompany, enable_payroll: Enable
) -> None:
    assert "Aucun contrat actif" in payroll.run(expected=422)["detail"]
    payroll.hire("E-001", 1_000_000, hired_on="2025-01-01")
    assert "Aucune règle" in payroll.run(12, 422, year=2025)["detail"]
    euro = make_company(currency="EUR")
    enable_payroll(euro)
    body = {"matricule": "A", "full_name": "B", "hired_on": "2026-01-01"}
    refused = Payroll(client, euro).call("POST", "/employees", 422, json=body)
    assert "GNF" in refused["detail"]


def test_entree_et_sortie_en_cours_de_mois_sans_prorata(payroll: Payroll) -> None:
    payroll.hire("ENTRE", 3_000_000, hired_on="2026-03-16")
    payroll.hire("SORTI", 3_000_000, left_on="2026-03-10")
    payroll.hire("PARTI", 3_000_000, left_on="2026-02-28")
    payroll.hire("FUTUR", 3_000_000, hired_on="2026-04-01")
    changed = payroll.hire("AUGMENTE", 2_000_000)
    payroll.contract(changed, 3_000_000, starts_on="2026-03-20", amends_current=True)
    slips = payroll.slips(payroll.run())
    assert set(slips) == {"ENTRE", "SORTI", "AUGMENTE"}
    # Salaire de base entier dans tous les cas, avec avertissement explicite.
    assert {s["gross"] for s in slips.values()} == {"3000000"}
    assert slips["ENTRE"]["warnings"] == ["ENTRY_DURING_MONTH"]
    assert slips["SORTI"]["warnings"] == ["EXIT_DURING_MONTH"]
    assert slips["AUGMENTE"]["warnings"] == ["SEVERAL_CONTRACTS"]


def test_recalcul_conserve_les_elements_et_suit_le_registre(payroll: Payroll) -> None:
    raised = payroll.hire("E-001", 2_000_000)
    gone = payroll.hire("E-002", 1_000_000)
    run = payroll.run()
    slips = payroll.slips(run)
    payroll.item(slips["E-001"]["id"], "PRIME", 100_000)
    payroll.item(slips["E-002"]["id"], "PRIME", 1)
    payroll.contract(raised, 3_000_000, starts_on="2026-03-01", amends_current=True)
    person = {"matricule": "E-002", "full_name": NAME, "hired_on": "2026-01-01"}
    payroll.call("PUT", f"/employees/{gone}", json={**person, "left_on": "2026-02-15"})
    payroll.hire("E-003", 1_500_000)
    assert payroll.call("GET", f"/runs/{run}")["outdated"] is True
    assert "recalculez" in payroll.finalize(run, 409)["detail"]
    lot = payroll.call("POST", f"/runs/{run}/recalculate")
    assert (lot["outdated"], lot["reconciled"]) == (False, True)
    after = payroll.slips(run)
    assert set(after) == {"E-001", "E-003"}
    assert after["E-001"]["id"] == slips["E-001"]["id"]
    assert after["E-001"]["gross"] == "3100000"
    payroll.finalize(run)


def test_cycle_arrete_annule_puis_nouveau_lot(payroll: Payroll, db: Session) -> None:
    employee = payroll.hire("E-001", 3_000_000)
    run = payroll.run()
    assert "existe déjà" in payroll.run(expected=409)["detail"]
    payroll.finalize(run, 409, revision=99)
    lot = payroll.finalize(run)
    assert lot["status"] == "FINALIZED"
    slip = payroll.slips(run)["E-001"]["id"]
    frozen = payroll.call("GET", f"/payslips/{slip}")
    payroll.item(slip, "PRIME", 1, 409)
    payroll.call("POST", f"/runs/{run}/recalculate", 409)
    payroll.finalize(run, 409)
    payroll.run(expected=409)
    # Le registre évolue, le bulletin arrêté reste figé.
    payroll.contract(employee, 9_000_000, starts_on="2026-03-01", amends_current=True)
    assert payroll.call("GET", f"/payslips/{slip}") == frozen
    assert payroll.call("GET", f"/runs/{run}")["outdated"] is False

    payroll.cancel(run, reason="ab", expected=422)
    cancelled = payroll.cancel(run, reason="Mauvais mois")
    assert (cancelled["status"], cancelled["cancel_reason"]) == ("CANCELLED", "Mauvais mois")
    payroll.cancel(run, expected=409)
    replacement = payroll.run()
    assert payroll.slips(replacement)["E-001"]["gross"] == "9000000"
    listed = payroll.call("GET", "/runs")
    assert {r["id"]: r["status"] for r in listed["items"]} == {
        run: "CANCELLED",
        replacement: "DRAFT",
    }
    bind_tenant(db, payroll.company.id)
    assert db.scalars(select(JournalEntry)).all() == []  # aucune écriture comptable


def test_lot_arrete_immuable_en_sql_direct(payroll: Payroll, db: Session) -> None:
    payroll.hire("E-001", 3_000_000)
    run = payroll.run()
    slip = payroll.slips(run)["E-001"]["id"]
    payroll.item(slip, "PRIME", 100)
    company = payroll.company
    # Même en brouillon : montants incohérents, suppression du lot et statut forcé refusés.
    with pytest.raises(IntegrityError, match="net_payable_reconciled"):
        _sql(db, company, "UPDATE payroll_slips SET net_payable = net_payable + 1")
    with pytest.raises(ProgrammingError, match="permission denied"):
        _sql(db, company, "DELETE FROM payroll_runs")
    with pytest.raises(ProgrammingError, match="permission denied"):
        _sql(db, company, "UPDATE payroll_items SET amount = 5")
    payroll.finalize(run)
    for statement in (
        "UPDATE payroll_slips SET full_name = 'X'",
        "UPDATE payroll_slips SET gains = gains + 1, gross = gross + 1, net = net + 1, "
        "net_payable = net_payable + 1, employer_cost = employer_cost + 1",
        "DELETE FROM payroll_items",
        "DELETE FROM payroll_slips",
        "INSERT INTO payroll_items (id, tenant_id, slip_id, kind, label, amount) "
        "SELECT gen_random_uuid(), tenant_id, id, 'PRIME', 'x', 1 FROM payroll_slips",
        "UPDATE payroll_runs SET status = 'DRAFT', finalized_at = NULL, "
        "finalized_by_user_id = NULL",
        "UPDATE payroll_runs SET period = '2026-04-01'",
        "UPDATE payroll_runs SET revision = revision + 1",
    ):
        with pytest.raises(IntegrityError, match=r"non modifiable|arrêté"):
            _sql(db, company, statement)
    # Annulation sans motif refusée par la base.
    with pytest.raises(IntegrityError, match="cancelled_consistent"):
        _sql(
            db,
            company,
            "UPDATE payroll_runs SET status = 'CANCELLED', cancelled_at = now(), "
            "cancelled_by_user_id = created_by_user_id",
        )
    payroll.cancel(run)
    with pytest.raises(IntegrityError, match="annulé : modification interdite"):
        _sql(db, company, "UPDATE payroll_runs SET cancel_reason = 'autre motif'")


def test_creations_simultanees_un_seul_lot(payroll: Payroll) -> None:
    payroll.hire("E-001", 3_000_000)
    owner = payroll.company.owner.id
    barrier = threading.Barrier(4)
    outcomes: list[str] = []

    def create() -> None:
        with get_sessionmaker()() as session:
            bind_tenant(session, payroll.company.id)
            barrier.wait()
            try:
                runs.create_run(session, payroll.company.id, date(2026, 3, 1), actor_id=owner)
                session.commit()
                outcomes.append("ok")
            except ConflictError:
                outcomes.append("conflit")

    threads = [threading.Thread(target=create) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(outcomes) == ["conflit", "conflit", "conflit", "ok"]
    assert payroll.call("GET", "/runs")["total"] == 1


def test_saisie_concurrente_de_l_arret_attend_puis_est_refusee(
    payroll: Payroll, db: Session
) -> None:
    """L'arrêt tient le verrou du lot : une saisie parallèle attend, puis échoue en 409."""
    payroll.hire("E-001", 3_000_000)
    run = payroll.run()
    slip = payroll.slips(run)["E-001"]["id"]
    bind_tenant(db, payroll.company.id)
    runs.finalize_run(
        db,
        payroll.company.id,
        uuid.UUID(run),
        expected_revision=1,
        actor_id=payroll.company.owner.id,
    )
    results: list[int] = []

    def add() -> None:
        response = payroll.client.post(
            f"{payroll.base}/payslips/{slip}/items",
            headers=payroll.company.headers,
            json={"kind": "PRIME", "amount": "1"},
        )
        results.append(response.status_code)

    thread = threading.Thread(target=add)
    thread.start()
    thread.join(timeout=0.5)
    assert thread.is_alive(), "la saisie n'a pas attendu le verrou du lot"
    db.commit()
    thread.join(timeout=10)
    assert results == [409]


# --- Aperçu d'écriture, documents, confidentialité


def test_apercu_d_ecriture_sans_enregistrement(payroll: Payroll, db: Session) -> None:
    payroll.hire("E-001", 3_000_000)
    run = payroll.run()
    payroll.item(payroll.slips(run)["E-001"]["id"], "AVANCE", 100_000)
    preview = payroll.call("GET", f"/runs/{run}/entry-proposal")
    assert preview["balanced"] is True
    assert preview["validated"] is False
    assert preview["total_debit"] == preview["total_credit"] == "3630000"
    assert "expert-comptable" in preview["notice"]
    assert {(x["account_root"], x["debit"], x["credit"]) for x in preview["lines"]} == {
        ("661", "3000000", "0"),
        ("664", "450000", "0"),
        ("641", "180000", "0"),
        ("422", "0", "2681250"),
        ("431", "0", "575000"),
        ("447", "0", "93750"),
        ("442", "0", "180000"),
        ("421", "0", "100000"),
    }
    bind_tenant(db, payroll.company.id)
    assert db.scalars(select(JournalEntry)).all() == []


def test_bulletin_et_journal_portent_la_mention_simulation(
    payroll: Payroll, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    payroll.hire("E-001", 3_000_000)
    payroll.hire("E-002", 1_000_000)
    run = payroll.run()
    slip = payroll.slips(run)["E-001"]["id"]
    payroll.item(slip, "PRIME", 500_000)

    rendered: list[Document] = []
    banners: list[str] = []
    render, draw = pdf_renderer.render, pdf_renderer._NumberedCanvas._draw_banner

    def spy_render(document: Document) -> bytes:
        rendered.append(document)
        return render(document)

    def spy_draw(self: Any, width: float, height: float, banner: str) -> None:
        banners.append(banner)
        draw(self, width, height, banner)

    monkeypatch.setattr(pdf_renderer, "render", spy_render)
    monkeypatch.setattr(pdf_renderer._NumberedCanvas, "_draw_banner", spy_draw)

    response = payroll.call("GET", f"/payslips/{slip}/export")
    assert response.content.startswith(b"%PDF")
    assert response.headers["cache-control"] == "no-store"
    disposition = response.headers["content-disposition"]
    assert "simulation-bulletin-paie" in disposition
    assert "camara" not in disposition.lower()
    document = rendered[0]
    assert document.banner == SIMULATION_BANNER == "SIMULATION — document non réglementaire"
    assert banners
    assert set(banners) == {SIMULATION_BANNER}
    cells = [cell for s in document.sections for row in s.rows for cell in row.cells]
    assert NAME in cells
    assert 3_500_000 in cells  # brut
    assert "5 %" in cells

    journal = payroll.call("GET", f"/runs/{run}/journal/export", params={"format": "pdf"})
    assert journal.content.startswith(b"%PDF")
    xlsx = payroll.call("GET", f"/runs/{run}/journal/export", params={"format": "xlsx"})
    workbook = load_workbook(io.BytesIO(xlsx.content))
    for sheet in workbook.worksheets:
        assert sheet["A1"].value == SIMULATION_BANNER
    rows = list(workbook.worksheets[0].iter_rows(values_only=True))
    body = [r for r in rows if r[0] in {"E-001", "E-002"}]
    total = next(r for r in rows if isinstance(r[1], str) and r[1].startswith("Total"))
    for column in range(2, 11):
        assert total[column] == sum(int(str(r[column])) for r in body)
    assert total[2] == 4_500_000
    payroll.call("GET", f"/runs/{run}/journal/export", 422, params={"format": "csv"})

    bind_tenant(db, payroll.company.id)
    events = db.scalars(select(AuditEvent).where(AuditEvent.action == "export.generated")).all()
    assert sorted((e.payload["type"], e.payload["format"]) for e in events) == [
        ("bulletin-paie", "pdf"),
        ("journal-paie", "pdf"),
        ("journal-paie", "xlsx"),
    ]


def test_exports_soumis_au_quota_commun(payroll: Payroll, monkeypatch: pytest.MonkeyPatch) -> None:
    payroll.hire("E-001", 3_000_000)
    run = payroll.run()
    limit = 30
    for _ in range(limit):
        monkeypatch.setattr("kora.exports.service._render", _fake_render)
        payroll.call("GET", f"/runs/{run}/journal/export", params={"format": "xlsx"})
    refused = payroll.client.get(
        f"{payroll.base}/runs/{run}/journal/export",
        headers=payroll.company.headers,
        params={"format": "xlsx"},
    )
    assert refused.status_code == 429
    assert "retry-after" in refused.headers


def _fake_render(*_: object) -> Any:
    from kora.exports.service import ExportFile  # noqa: PLC0415

    return ExportFile(b"x", "x.xlsx", "application/octet-stream")


def test_ni_nom_ni_salaire_dans_l_audit_et_les_journaux(
    payroll: Payroll, db: Session, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    salary, bonus, reason = 3_141_592, 271_828, "Motif confidentiel"
    employee = payroll.hire("E-001", salary)
    body = {"matricule": "E-001", "full_name": NAME, "hired_on": "2026-01-01", "category": "B2"}
    payroll.call("PUT", f"/employees/{employee}", json=body)
    run = payroll.run()
    slip = payroll.slips(run)["E-001"]["id"]
    payroll.item(slip, "PRIME", bonus)
    payroll.call("POST", f"/runs/{run}/recalculate")
    payroll.finalize(run)
    payroll.call("GET", f"/payslips/{slip}/export")
    payroll.cancel(run, reason=reason)
    bind_tenant(db, payroll.company.id)
    events = db.scalars(select(AuditEvent).where(AuditEvent.tenant_id == payroll.company.id)).all()
    actions = {e.action for e in events}
    assert {
        "payroll_employee.created",
        "payroll_employee.updated",
        "payroll_contract.created",
        "payroll_run.created",
        "payroll_item.added",
        "payroll_run.recalculated",
        "payroll_run.finalized",
        "payroll_run.cancelled",
    } <= actions
    trace = " ".join(str(e.payload) for e in events if e.action != "company.created")
    logs = " ".join(record.getMessage() for record in caplog.records)
    for secret in (NAME, str(salary), str(bonus), reason):
        assert secret not in trace
        assert secret not in logs


def test_tables_de_paie_toutes_utilisees(payroll: Payroll, db: Session) -> None:
    """Les lignes créées par l'API portent toutes le dossier courant."""
    payroll.hire("E-001", 3_000_000)
    run = payroll.run()
    payroll.item(payroll.slips(run)["E-001"]["id"], "PRIME", 1)
    bind_tenant(db, payroll.company.id)
    for column in (
        PayrollContract.tenant_id,
        PayrollRun.tenant_id,
        PayrollSlip.tenant_id,
        PayrollItem.tenant_id,
    ):
        assert db.scalars(select(column)).all() == [payroll.company.id]
