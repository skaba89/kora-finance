"""P07-C : ventilation multi-axes versionnée, modèles, marge par axe, exports."""

import io
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from kora.accounting.analytic_axis_allocation import correct_line
from kora.core.config import get_settings
from kora.core.errors import ConflictError
from kora.db.session import get_sessionmaker
from kora.db.tenant import bind_tenant
from kora.models.accounting import Account
from kora.models.audit import AuditEvent
from kora.models.identity import User
from kora.models.ledger import JournalLine
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import set_module_override
from kora.tenancy.modules import Module
from tests.conftest import CompanyFixture, UserFixture
from tests.ledger_helpers import Ledger

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
Enable = Callable[[CompanyFixture], None]


@pytest.fixture
def enable_analytics(db: Session, make_user: MakeUser) -> Enable:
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
            module=Module.ANALYTICS,
            enabled=True,
            expected_revision=0,
        )
        db.commit()

    return _enable


def _line_id(company: CompanyFixture, entry_id: str, account: str) -> str:
    with get_sessionmaker()() as session:
        bind_tenant(session, company.id)
        return str(
            session.execute(
                select(JournalLine.id)
                .join(Account, Account.id == JournalLine.account_id)
                .where(JournalLine.entry_id == uuid.UUID(entry_id), Account.number == account)
            ).scalar_one()
        )


@dataclass
class Analytics:
    """Raccourcis HTTP d'un dossier dont le module est actif."""

    client: TestClient
    company: CompanyFixture

    @property
    def base(self) -> str:
        return f"/api/v1/companies/{self.company.id}"

    def get(self, suffix: str, **params: Any) -> Any:
        return self.client.get(
            f"{self.base}{suffix}", headers=self.company.headers, params=params or None
        )

    def post(self, suffix: str, body: dict[str, Any]) -> Any:
        return self.client.post(f"{self.base}{suffix}", headers=self.company.headers, json=body)

    def year(self) -> str:
        return str(self.get("/fiscal-years").json()[0]["id"])

    def axis(self, code: str) -> str:
        response = self.post("/analytics/axes", {"code": code, "label": code})
        assert response.status_code == 201, response.text
        return str(response.json()["id"])

    def value(self, axis: str, code: str) -> str:
        response = self.post(f"/analytics/axes/{axis}/values", {"code": code, "label": code})
        assert response.status_code == 201, response.text
        return str(response.json()["id"])

    def line(self, account: str, amount: int, *, entry_date: str = "2026-03-15") -> str:
        """Valide une écriture ; `amount` > 0 au débit du compte, < 0 à son crédit."""
        debit, credit = max(amount, 0), max(-amount, 0)
        entry = Ledger(self.client, self.company).posted(
            [(account, debit, credit), ("571", credit, debit)],
            journal="CA",
            entry_date=entry_date,
        )
        return _line_id(self.company, entry["id"], account)

    def allocate(self, axis: str, line: str, weights: dict[str, int]) -> Any:
        return self.post(
            f"/analytics/axes/{axis}/lines/{line}/allocation", {"weights": _weights(weights)}
        )

    def correct(
        self, axis: str, line: str, weights: dict[str, int], version: int, reason: str = "Erreur"
    ) -> Any:
        return self.post(
            f"/analytics/axes/{axis}/lines/{line}/allocation/corrections",
            {"weights": _weights(weights), "reason": reason, "expected_version": version},
        )

    def report(self, axis: str, **params: Any) -> Any:
        return self.get(f"/analytics/axes/{axis}/report", fiscal_year_id=self.year(), **params)


def _weights(weights: dict[str, int]) -> list[dict[str, Any]]:
    return [{"value_id": k, "weight": v} for k, v in weights.items()]


def _margins(row: dict[str, Any]) -> tuple[str, str, str]:
    return row["income"], row["expenses"], row["margin"]


@pytest.fixture
def analytics(client: TestClient, make_company: MakeCompany, enable_analytics: Enable) -> Analytics:
    company = make_company()
    enable_analytics(company)
    return Analytics(client, company)


def _audits(db: Session, company: CompanyFixture, action: str) -> list[AuditEvent]:
    bind_tenant(db, company.id)
    return list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.tenant_id == company.id, AuditEvent.action == action)
            .order_by(AuditEvent.seq)
        )
    )


# --- Valeurs et modèles


def test_valeurs_code_normalise_unique_par_axe_et_audite(analytics: Analytics, db: Session) -> None:
    projet, site = analytics.axis("PROJET"), analytics.axis("SITE")
    p1 = analytics.value(projet, " p1 ")
    analytics.value(projet, "P0")
    listed = analytics.get(f"/analytics/axes/{projet}/values").json()
    assert [v["code"] for v in listed["items"]] == ["P0", "P1"]
    assert listed["total"] == 2
    duplicate = analytics.post(f"/analytics/axes/{projet}/values", {"code": "P1", "label": "x"})
    assert duplicate.status_code == 409
    # Le même code reste libre sur un autre axe.
    analytics.value(site, "P1")
    assert (
        analytics.post(f"/analytics/axes/{projet}/values", {"code": " ", "label": "x"}).status_code
        == 422
    )
    assert analytics.get(f"/analytics/axes/{uuid.uuid4()}/values").status_code == 404
    events = _audits(db, analytics.company, "analytic_axis_value.created")
    assert events[0].entity_id == p1
    assert events[0].payload == {"axis": "PROJET", "code": "P1", "label": " p1 ".strip()}


def test_modele_reutilisable_applique_a_une_ligne(analytics: Analytics, db: Session) -> None:
    axis, other = analytics.axis("PROJET"), analytics.axis("SITE")
    p1, p2 = analytics.value(axis, "P1"), analytics.value(axis, "P2")
    foreign = analytics.value(other, "S1")
    url = f"/analytics/axes/{axis}/templates"
    created = analytics.post(url, {"name": " Clé  60/40 ", "weights": _weights({p1: 60, p2: 40})})
    assert created.status_code == 201, created.text
    template = created.json()["id"]
    listed = analytics.get(url).json()["items"]
    assert listed[0]["name"] == "Clé 60/40"
    assert {w["value_id"]: w["weight"] for w in listed[0]["weights"]} == {p1: 60, p2: 40}
    same = {"name": "Clé 60/40", "weights": _weights({p1: 1})}
    assert analytics.post(url, same).status_code == 409
    mixed = {"name": "Mixte", "weights": _weights({p1: 1, foreign: 1})}
    assert analytics.post(url, mixed).status_code == 404
    doubled = {"name": "Double", "weights": _weights({p1: 1}) * 2}
    assert analytics.post(url, doubled).status_code == 422

    line = analytics.line("605", 1000)
    allocation = f"/analytics/axes/{axis}/lines/{line}/allocation"
    both = {"template_id": template, "weights": _weights({p1: 1})}
    assert analytics.post(allocation, both).status_code == 422
    assert analytics.post(allocation, {}).status_code == 422
    applied = analytics.post(allocation, {"template_id": template})
    assert applied.status_code == 201, applied.text
    assert applied.json()["template_id"] == template
    assert {s["value_id"]: s["amount"] for s in applied.json()["shares"]} == {p1: "600", p2: "400"}
    # Un modèle d'un autre axe est introuvable.
    on_other = f"/analytics/axes/{other}/lines/{line}/allocation"
    assert analytics.post(on_other, {"template_id": template}).status_code == 404
    assert len(_audits(db, analytics.company, "analytic_axis_template.created")) == 1


# --- Réconciliation, indépendance des axes, rapport


def test_modeles_et_historique_tries_par_code(analytics: Analytics) -> None:
    """Les identifiants sont aléatoires : l'ordre affiché suit le code de la valeur."""
    axis = analytics.axis("PROJET")
    codes = ["P6", "P2", "P5", "P1", "P4", "P3"]
    values = {code: analytics.value(axis, code) for code in codes}
    by_id = {value_id: code for code, value_id in values.items()}
    weights = _weights({value_id: 1 for value_id in values.values()})
    url = f"/analytics/axes/{axis}"
    assert analytics.post(f"{url}/templates", {"name": "M", "weights": weights}).status_code == 201
    allocation = f"{url}/lines/{analytics.line('601', 600)}/allocation"
    assert analytics.post(allocation, {"weights": weights}).status_code == 201

    template = analytics.get(f"{url}/templates").json()["items"][0]
    assert [by_id[w["value_id"]] for w in template["weights"]] == sorted(codes)
    version = analytics.get(allocation).json()["versions"][0]
    assert [by_id[s["value_id"]] for s in version["shares"]] == sorted(codes)


def test_chaque_axe_reconcilie_sans_double_comptage(analytics: Analytics) -> None:
    projet, site = analytics.axis("PROJET"), analytics.axis("SITE")
    p = [analytics.value(projet, f"P{i}") for i in range(3)]
    s = [analytics.value(site, f"S{i}") for i in range(2)]
    expense = analytics.line("605", 1000)
    income = analytics.line("701", -2001)  # montant signé négatif

    # 1000 / 3 et -2001 / 2 : restes d'arrondi distribués, somme exacte.
    first = analytics.allocate(projet, expense, dict.fromkeys(p, 1))
    assert first.status_code == 201, first.text
    amounts = [int(x["amount"]) for x in first.json()["shares"]]
    assert (sum(amounts), sorted(amounts)) == (1000, [333, 333, 334])
    negative = analytics.allocate(site, income, dict.fromkeys(s, 1)).json()
    assert sorted(int(x["amount"]) for x in negative["shares"]) == [-1001, -1000]
    assert analytics.allocate(site, expense, {s[0]: 1}).status_code == 201

    on_projet, on_site = analytics.report(projet).json(), analytics.report(site).json()
    for report in (on_projet, on_site):
        # Les deux axes portent le même total : celui du grand livre, jamais le double.
        assert _margins(report["total"]) == ("2001", "1000", "1001")
        assert report["ledger"] == report["total"]
        assert report["reconciled"] is True
        assert report["other_values"] is None
    assert _margins(on_projet["unallocated"]) == ("2001", "0", "2001")
    assert _margins(on_site["unallocated"]) == ("0", "0", "0")
    assert sum(int(r["margin"]) for r in on_site["rows"]) == 1001

    # Même total que la balance des comptes de classes 6 et 7.
    balance = analytics.get("/trial-balance", fiscal_year_id=analytics.year()).json()
    movements = {
        c: sum(
            int(r["period_credit"]) - int(r["period_debit"])
            for r in balance["rows"]
            if r["number"].startswith(c)
        )
        for c in "67"
    }
    assert movements == {"6": -1000, "7": 2001}
    # La ventilation par centre (mono-axe) reste vide et inchangée.
    assert analytics.get("/analytics/totals", fiscal_year_id=analytics.year()).json() == []


def test_rapport_filtre_par_dates_et_valeurs(analytics: Analytics) -> None:
    axis = analytics.axis("PROJET")
    p1, p2 = analytics.value(axis, "P1"), analytics.value(axis, "P2")
    analytics.allocate(axis, analytics.line("605", 300, entry_date="2026-01-10"), {p1: 1})
    analytics.allocate(axis, analytics.line("605", 500, entry_date="2026-02-10"), {p1: 1, p2: 4})
    analytics.line("701", -70, entry_date="2026-02-28")
    Ledger(analytics.client, analytics.company).create(
        [("605", 999, 0), ("571", 0, 999)], journal="CA", entry_date="2026-02-11"
    )  # brouillon : jamais compté

    report = analytics.report(axis, date_from="2026-02-01", date_to="2026-02-28").json()
    assert [(r["code"], r["expenses"]) for r in report["rows"]] == [("P1", "100"), ("P2", "400")]
    assert _margins(report["unallocated"]) == ("70", "0", "70")
    assert _margins(report["total"]) == ("70", "500", "-430")
    assert report["reconciled"] is True

    filtered = analytics.report(axis, value_id=[p2]).json()
    assert [r["code"] for r in filtered["rows"]] == ["P2"]
    assert _margins(filtered["other_values"]) == ("0", "400", "-400")
    # Le filtre ne change ni le total de l'axe ni son rapprochement.
    assert _margins(filtered["total"]) == ("70", "800", "-730")
    assert filtered["reconciled"] is True
    assert analytics.report(axis, value_id=[str(uuid.uuid4())]).status_code == 404
    assert analytics.report(axis, date_from="2025-12-31").status_code == 422


def test_lignes_statut_par_axe(analytics: Analytics) -> None:
    projet, site = analytics.axis("PROJET"), analytics.axis("SITE")
    p1 = analytics.value(projet, "P1")
    line = analytics.line("605", 100)
    analytics.allocate(projet, line, {p1: 1})
    year = analytics.year()

    def status(**params: Any) -> list[tuple[bool, int]]:
        page = analytics.get("/analytics/lines", fiscal_year_id=year, **params).json()
        return [(i["allocated"], i["version"]) for i in page["items"]]

    assert status(axis_id=projet) == [(True, 1)]
    assert status(axis_id=projet, pending_only=True) == []
    assert status(axis_id=site) == [(False, 0)]
    assert status() == [(False, 0)]  # par centre : inchangé
    unknown = analytics.get("/analytics/lines", fiscal_year_id=year, axis_id=str(uuid.uuid4()))
    assert unknown.status_code == 404


def test_seules_les_lignes_validees_des_classes_6_et_7(analytics: Analytics) -> None:
    axis = analytics.axis("PROJET")
    p1 = analytics.value(axis, "P1")
    ledger = Ledger(analytics.client, analytics.company)
    posted = ledger.posted([("605", 10, 0), ("571", 0, 10)], journal="CA")
    cash = _line_id(analytics.company, posted["id"], "571")
    assert analytics.allocate(axis, cash, {p1: 1}).status_code == 422
    draft = ledger.create([("605", 10, 0), ("571", 0, 10)], journal="CA").json()
    assert (
        analytics.allocate(
            axis, _line_id(analytics.company, draft["id"], "605"), {p1: 1}
        ).status_code
        == 404
    )


# --- Corrections


def test_corrections_versionnees_et_motivees(analytics: Analytics, db: Session) -> None:
    axis = analytics.axis("PROJET")
    p1, p2 = analytics.value(axis, "P1"), analytics.value(axis, "P2")
    line = analytics.line("605", 1001)
    assert analytics.correct(axis, line, {p1: 1}, 1).status_code == 422  # jamais ventilée
    assert analytics.allocate(axis, line, {p1: 1}).json()["version"] == 1
    assert analytics.allocate(axis, line, {p2: 1}).status_code == 409
    assert analytics.correct(axis, line, {p2: 1}, 1, reason="  a ").status_code == 422
    assert analytics.correct(axis, line, {p1: 5}, 1).status_code == 422  # mêmes montants
    done = analytics.correct(axis, line, {p2: 1}, 1, reason="Mauvais projet")
    assert done.status_code == 201, done.text
    assert analytics.correct(axis, line, {p1: 1}, 1).status_code == 409  # version périmée

    history = analytics.get(f"/analytics/axes/{axis}/lines/{line}/allocation").json()
    assert history["current_version"] == 2
    assert [(v["version"], v["reason"]) for v in history["versions"]] == [
        (2, "Mauvais projet"),
        (1, None),
    ]
    assert history["versions"][1]["shares"] == [{"value_id": p1, "weight": 1, "amount": "1001"}]
    rows = analytics.report(axis).json()["rows"]
    assert [(r["code"], r["expenses"]) for r in rows] == [("P1", "0"), ("P2", "1001")]
    event = _audits(db, analytics.company, "analytic_axis_allocation.corrected")[0]
    assert (event.payload["from"], event.payload["to"]) == ({p1: 1001}, {p2: 1001})
    assert event.payload["reason"] == "Mauvais projet"
    assert len(_audits(db, analytics.company, "analytic_axis_allocation.created")) == 1
    assert db.get_one(JournalLine, uuid.UUID(line)).debit == 1001


def test_corrections_concurrentes_une_seule_passe(analytics: Analytics) -> None:
    """Deux transactions réelles parties de la même version : la seconde reçoit 409."""
    axis = analytics.axis("PROJET")
    p1, p2, p3 = (analytics.value(axis, c) for c in ("P1", "P2", "P3"))
    line = analytics.line("605", 100)
    analytics.allocate(axis, line, {p1: 1})
    barrier = threading.Barrier(2, timeout=10)
    results: list[str] = []

    def run(value: str) -> None:
        with get_sessionmaker()() as session:
            user = session.get_one(User, analytics.company.owner.id)
            barrier.wait()
            try:
                correct_line(
                    session,
                    user,
                    analytics.company.id,
                    uuid.UUID(axis),
                    uuid.UUID(line),
                    weights={uuid.UUID(value): 1},
                    reason="Course",
                    expected_version=1,
                )
                session.commit()
                results.append("ok")
            except ConflictError:
                results.append("conflit")

    threads = [threading.Thread(target=run, args=(v,)) for v in (p2, p3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert sorted(results) == ["conflit", "ok"]
    history = analytics.get(f"/analytics/axes/{axis}/lines/{line}/allocation").json()
    assert [v["version"] for v in history["versions"]] == [2, 1]


def test_exercice_cloture_refuse_ventilation_et_correction(analytics: Analytics) -> None:
    axis = analytics.axis("PROJET")
    p1, p2 = analytics.value(axis, "P1"), analytics.value(axis, "P2")
    allocated, pending = analytics.line("605", 100), analytics.line("605", 50)
    analytics.allocate(axis, allocated, {p1: 1})
    year = analytics.year()
    # L'exercice suivant doit exister pour recevoir les à-nouveaux.
    following = {"start_date": "2027-01-01", "end_date": "2027-12-31"}
    assert analytics.post("/fiscal-years", following).status_code == 201
    closed = analytics.post(f"/fiscal-years/{year}/closing", {})
    assert closed.status_code == 200, closed.text
    for response in (
        analytics.allocate(axis, pending, {p1: 1}),
        analytics.correct(axis, allocated, {p2: 1}, 1),
    ):
        assert response.status_code == 422
        assert "clôturé" in response.json()["detail"]


# --- Garanties PostgreSQL (insertion SQL directe, rôle runtime)


def _insert_version(
    db: Session, analytics: Analytics, axis: str, line: str, *, version: int = 1
) -> uuid.UUID:
    allocation_id = uuid.uuid4()
    db.execute(
        text(
            "INSERT INTO analytic_axis_allocations "
            "(id, tenant_id, axis_id, line_id, version, reason, created_by_user_id) "
            "VALUES (:id, :tenant, :axis, :line, :version, :reason, :user)"
        ),
        {
            "id": allocation_id,
            "tenant": analytics.company.id,
            "axis": axis,
            "line": line,
            "version": version,
            "reason": None if version == 1 else "Motif SQL",
            "user": analytics.company.owner.id,
        },
    )
    return allocation_id


def _insert_share(
    db: Session, scope: tuple[Analytics, str], allocation: uuid.UUID, value: str, amount: int
) -> None:
    analytics, axis = scope
    db.execute(
        text(
            "INSERT INTO analytic_axis_shares "
            "(tenant_id, axis_id, allocation_id, value_id, weight, amount) "
            "VALUES (:tenant, :axis, :allocation, :value, 1, :amount)"
        ),
        {
            "tenant": analytics.company.id,
            "axis": axis,
            "allocation": allocation,
            "value": value,
            "amount": amount,
        },
    )


@pytest.mark.parametrize(
    ("account", "parts", "version"),
    [
        ("605", (60, 39), 1),  # somme inférieure
        ("605", (60, 41), 1),  # somme supérieure
        ("605", (150, -50), 1),  # somme exacte, signe opposé
        ("605", (), 1),  # version sans part
        ("605", (60, 40), 2),  # correction sans version initiale
        ("571", (60, 40), 1),  # compte hors classes 6 et 7
    ],
)
def test_declencheur_refuse_une_ventilation_invalide(
    analytics: Analytics, db: Session, account: str, parts: tuple[int, ...], version: int
) -> None:
    axis = analytics.axis("PROJET")
    values = [analytics.value(axis, c) for c in ("P1", "P2")]
    entry = Ledger(analytics.client, analytics.company).posted(
        [("605", 100, 0), ("521", 0, 100)]
        if account == "605"
        else [("571", 100, 0), ("701", 0, 100)],
        journal="OD",
    )
    line = _line_id(analytics.company, entry["id"], account)
    bind_tenant(db, analytics.company.id)
    allocation = _insert_version(db, analytics, axis, line, version=version)
    for value, amount in zip(values, parts, strict=False):
        _insert_share(db, (analytics, axis), allocation, value, amount)
    # Différé : les insertions passent, c'est le commit qui est refusé.
    with pytest.raises(DBAPIError, match="Ventilation"):
        db.commit()
    db.rollback()


def test_declencheur_accepte_une_ventilation_exacte_puis_refuse_un_ajout(
    analytics: Analytics, db: Session
) -> None:
    axis = analytics.axis("PROJET")
    p = [analytics.value(axis, f"P{i}") for i in range(4)]
    line = analytics.line("701", -100)
    bind_tenant(db, analytics.company.id)
    allocation = _insert_version(db, analytics, axis, line)
    _insert_share(db, (analytics, axis), allocation, p[0], -60)
    _insert_share(db, (analytics, axis), allocation, p[1], -40)
    db.commit()
    bind_tenant(db, analytics.company.id)
    _insert_share(db, (analytics, axis), allocation, p[2], -10)
    _insert_share(db, (analytics, axis), allocation, p[3], 10)
    with pytest.raises(DBAPIError, match="signe opposé"):
        db.commit()
    db.rollback()


def test_valeur_d_un_autre_axe_refusee_par_cle_etrangere(analytics: Analytics, db: Session) -> None:
    projet, site = analytics.axis("PROJET"), analytics.axis("SITE")
    foreign = analytics.value(site, "S1")
    line = analytics.line("605", 100)
    assert analytics.allocate(projet, line, {foreign: 1}).status_code == 404
    bind_tenant(db, analytics.company.id)
    allocation = _insert_version(db, analytics, projet, line)
    with pytest.raises(IntegrityError, match="foreign key"):
        _insert_share(db, (analytics, projet), allocation, foreign, 100)
    db.rollback()


def test_le_runtime_ne_modifie_ni_ne_supprime(analytics: Analytics, db: Session) -> None:
    for statement in (
        "UPDATE analytic_axis_values SET label = 'x'",
        "DELETE FROM analytic_axis_values",
        "UPDATE analytic_axis_templates SET name = 'x'",
        "DELETE FROM analytic_axis_template_weights",
        "UPDATE analytic_axis_allocations SET reason = 'falsifié'",
        "DELETE FROM analytic_axis_allocations",
        "UPDATE analytic_axis_shares SET amount = 0",
        "DELETE FROM analytic_axis_shares",
    ):
        bind_tenant(db, analytics.company.id)
        with pytest.raises(DBAPIError, match="permission denied"):
            db.execute(text(statement))
        db.rollback()


# --- Droits, isolation, module


def test_isolation_inter_dossiers(
    analytics: Analytics, make_company: MakeCompany, enable_analytics: Enable, db: Session
) -> None:
    other_company = make_company()
    enable_analytics(other_company)
    other = Analytics(analytics.client, other_company)
    axis, foreign_axis = analytics.axis("PROJET"), other.axis("PROJET")
    p1, foreign = analytics.value(axis, "P1"), other.value(foreign_axis, "P1")
    line, foreign_line = analytics.line("605", 100), other.line("605", 100)
    assert analytics.allocate(axis, line, {p1: 1}).status_code == 201
    # Ressources d'un autre dossier désignées depuis le sien : toujours introuvables.
    assert analytics.allocate(axis, foreign_line, {p1: 1}).status_code == 404
    assert analytics.allocate(foreign_axis, line, {foreign: 1}).status_code == 404
    assert other.allocate(foreign_axis, foreign_line, {p1: 1}).status_code == 404
    assert other.report(axis).status_code == 404
    assert other.get(f"/analytics/axes/{axis}/values").status_code == 404
    assert other.get(f"/analytics/axes/{axis}/templates").status_code == 404
    history = f"/analytics/axes/{foreign_axis}/lines/{line}/allocation"
    assert other.get(history).status_code == 404
    export = {"fiscal_year_id": other.year(), "axis_id": axis, "format": "pdf"}
    assert other.get("/exports/analytic-axis", **export).status_code == 404
    bind_tenant(db, other_company.id)
    assert db.execute(text("SELECT count(*) FROM analytic_axis_shares")).scalar_one() == 0


def test_lecteur_consulte_sans_ecrire(analytics: Analytics, make_user: MakeUser) -> None:
    axis = analytics.axis("PROJET")
    p1 = analytics.value(axis, "P1")
    line = analytics.line("605", 100)
    reader = make_user()
    invited = analytics.post("/members", {"email": reader.email, "role": "PME_LECTEUR"})
    assert invited.status_code == 201, invited.text
    headers = reader.headers(analytics.client)
    base = f"{analytics.base}/analytics/axes/{axis}"
    for suffix in ("/values", "/templates", f"/lines/{line}/allocation"):
        assert analytics.client.get(base + suffix, headers=headers).status_code == 200
    params = {"fiscal_year_id": analytics.year()}
    assert analytics.client.get(f"{base}/report", headers=headers, params=params).is_success
    weights = _weights({p1: 1})
    for suffix, body in (
        ("/values", {"code": "P2", "label": "P2"}),
        ("/templates", {"name": "M", "weights": weights}),
        (f"/lines/{line}/allocation", {"weights": weights}),
        (
            f"/lines/{line}/allocation/corrections",
            {"weights": weights, "reason": "Motif", "expected_version": 1},
        ),
    ):
        assert analytics.client.post(base + suffix, headers=headers, json=body).status_code == 403


def test_module_desactive_refuse_toutes_les_routes(
    client: TestClient, make_company: MakeCompany
) -> None:
    disabled = Analytics(client, make_company())
    axis, line, value = (str(uuid.uuid4()) for _ in range(3))
    base = f"/analytics/axes/{axis}"
    for response in (
        disabled.get(f"{base}/values"),
        disabled.get(f"{base}/templates"),
        disabled.get(f"{base}/lines/{line}/allocation"),
        disabled.report(axis),
        disabled.get(
            "/exports/analytic-axis", fiscal_year_id=disabled.year(), axis_id=axis, format="pdf"
        ),
        disabled.post(f"{base}/values", {"code": "P1", "label": "P1"}),
        disabled.post(f"{base}/templates", {"name": "M", "weights": _weights({value: 1})}),
        disabled.allocate(axis, line, {value: 1}),
        disabled.correct(axis, line, {value: 1}, 1),
    ):
        assert response.status_code == 403


# --- Exports


def test_exports_excel_et_pdf_audites(analytics: Analytics, db: Session) -> None:
    axis = analytics.axis("PROJET")
    p1 = analytics.value(axis, "P1")
    analytics.value(axis, "P2")
    analytics.allocate(axis, analytics.line("605", 1001), {p1: 1})
    analytics.line("701", -3000)
    params = {"fiscal_year_id": analytics.year(), "axis_id": axis}
    excel = analytics.get("/exports/analytic-axis", format="xlsx", **params)
    assert excel.status_code == 200, excel.text
    assert excel.headers["Cache-Control"] == "no-store"
    assert "analytique-axe" in excel.headers["Content-Disposition"]
    sheet = load_workbook(io.BytesIO(excel.content)).worksheets[0]
    rows = {row[1]: row[2:5] for row in sheet.iter_rows(values_only=True) if row[1]}
    assert rows["P1"] == (0, 1001, -1001)
    assert rows["Non ventilé"] == (3000, 0, 3000)
    assert rows["Total de l'axe"] == (3000, 1001, 1999)
    assert rows["Contrôle : grand livre (classes 6 et 7)"] == (3000, 1001, 1999)
    pdf = analytics.get("/exports/analytic-axis", format="pdf", value_id=[p1], **params)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF-")
    events = _audits(db, analytics.company, "export.generated")
    assert [
        (e.payload["type"], e.payload["format"], e.payload["axe"], e.payload["valeurs_filtrees"])
        for e in events
    ] == [("analytique-axe", "xlsx", "PROJET", 0), ("analytique-axe", "pdf", "PROJET", 1)]


def test_export_soumis_au_quota(analytics: Analytics, monkeypatch: pytest.MonkeyPatch) -> None:
    axis = analytics.axis("PROJET")
    monkeypatch.setenv("KORA_EXPORTS_PER_USER_PER_HOUR", "1")
    get_settings.cache_clear()
    try:
        params = {"fiscal_year_id": analytics.year(), "axis_id": axis, "format": "pdf"}
        # Une demande invalide ne consomme pas le quota.
        invalid = {**params, "axis_id": str(uuid.uuid4())}
        assert analytics.get("/exports/analytic-axis", **invalid).status_code == 404
        assert analytics.get("/exports/analytic-axis", **params).status_code == 200
        assert analytics.get("/exports/analytic-axis", **params).status_code == 429
    finally:
        get_settings.cache_clear()
