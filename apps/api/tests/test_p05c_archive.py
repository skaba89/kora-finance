"""P05-C : archivage d'un dossier (lecture seule) et réactivation."""

import re
import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.accounting.import_storage import stage_import
from kora.api.v1 import PREFIX, ROUTERS
from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.common import utcnow
from kora.models.identity import Company, CompanyMembership, Invitation, User
from kora.models.imports import ImportBatch
from kora.models.ledger import JournalEntry, JournalLine
from kora.sales import auto_reminders
from kora.storage import objects
from kora.tenancy.archive import is_archived
from kora.tenancy.deps import is_allowed_when_archived
from kora.worker import tasks
from tests.conftest import CompanyFixture, Mailbox, UserFixture
from tests.ledger_helpers import Ledger

MakeUser = Callable[..., UserFixture]
MakeCompany = Callable[..., CompanyFixture]

# Seules écritures admises sur un dossier archivé : le rouvrir et retirer un accès.
ALLOWED = {
    ("POST", "/api/v1/companies/{company_id}/reactivation"),
    ("DELETE", "/api/v1/companies/{company_id}/members/{membership_id}"),
    ("DELETE", "/api/v1/companies/{company_id}/invitations/{invitation_id}"),
}


def _routes() -> list[tuple[str, str, object]]:
    return [
        (method, PREFIX + route.path, route.endpoint)
        for router in ROUTERS
        for route in router.routes
        if isinstance(route, APIRoute) and "{company_id}" in route.path
        for method in sorted(route.methods or ())
    ]


def _url(path: str, company: CompanyFixture) -> str:
    return re.sub(
        r"\{(\w+)\}", lambda m: str(company.id if m[1] == "company_id" else uuid.uuid4()), path
    )


def _switch(client: TestClient, company: CompanyFixture, action: str, **options: Any) -> Any:
    return client.post(
        f"/api/v1/companies/{company.id}/{action}",
        headers=options.get("headers", company.headers),
        json={"reason": options.get("reason", "Cessation d'activité")},
    )


def _audit_count(db: Session, company: CompanyFixture) -> int:
    db.rollback()
    bind_tenant(db, company.id)
    return db.execute(
        select(func.count()).select_from(AuditEvent).where(AuditEvent.tenant_id == company.id)
    ).scalar_one()


def test_liste_figee_des_ecritures_admises() -> None:
    flagged = {
        (method, path) for method, path, endpoint in _routes() if is_allowed_when_archived(endpoint)
    }
    assert flagged == ALLOWED


def test_toute_ecriture_est_refusee_et_toute_lecture_reste_possible(
    client: TestClient, db: Session, make_company: MakeCompany
) -> None:
    """Parcourt `ROUTERS` : une nouvelle route est couverte sans rien ajouter ici."""
    company = make_company()
    reads = [_url(path, company) for method, path, _ in _routes() if method == "GET"]
    before = {url: client.get(url, headers=company.headers).status_code for url in reads}
    assert _switch(client, company, "archive").status_code == 200

    audit = _audit_count(db, company)
    writes = [
        (method, path)
        for method, path, _ in _routes()
        if method != "GET" and (method, path) not in ALLOWED
    ]
    assert len(writes) >= 60
    for method, path in writes:
        response = client.request(method, _url(path, company), headers=company.headers, json={})
        assert response.status_code == 409, f"{method} {path} → {response.status_code}"
        assert response.json()["code"] == "dossier_archive", f"{method} {path}"
    assert _audit_count(db, company) == audit

    after = {url: client.get(url, headers=company.headers).status_code for url in reads}
    assert after == before
    assert 200 in after.values()


def test_archiver_puis_reactiver_avec_trace(
    client: TestClient, db: Session, make_company: MakeCompany
) -> None:
    company = make_company()
    url = f"/api/v1/companies/{company.id}"
    archived = _switch(client, company, "archive")
    assert archived.status_code == 200
    assert archived.json()["archive_reason"] == "Cessation d'activité"
    assert client.get(url, headers=company.headers).json()["company"]["archived_at"] is not None
    assert _switch(client, company, "archive").status_code == 409

    edit = {"city": "Kindia"}
    assert client.patch(url, headers=company.headers, json=edit).status_code == 409
    assert _switch(client, company, "reactivation", reason="Reprise").status_code == 200
    assert client.patch(url, headers=company.headers, json=edit).status_code == 200
    assert _switch(client, company, "reactivation").status_code == 409

    bind_tenant(db, company.id)
    events = db.execute(
        select(AuditEvent.action, AuditEvent.payload, AuditEvent.actor_user_id)
        .where(
            AuditEvent.tenant_id == company.id,
            AuditEvent.action.in_(("company.archived", "company.reactivated")),
        )
        .order_by(AuditEvent.seq)
    ).all()
    assert [tuple(event) for event in events] == [
        ("company.archived", {"reason": "Cessation d'activité"}, company.owner.id),
        (
            "company.reactivated",
            {"reason": "Reprise", "archive_reason": "Cessation d'activité"},
            company.owner.id,
        ),
    ]
    verification = client.get(f"{url}/audit-events/verification", headers=company.headers).json()
    assert verification["ok"] is True


def test_motif_obligatoire(client: TestClient, make_company: MakeCompany) -> None:
    company = make_company()
    assert _switch(client, company, "archive", reason="  ").status_code == 422


def test_seuls_les_administrateurs_du_dossier(
    client: TestClient, make_company: MakeCompany, make_user: MakeUser
) -> None:
    company = make_company()
    for role, action in (
        ("PME_COMPTABLE", "archive"),
        ("PME_LECTEUR", "archive"),
    ):
        user = make_user()
        added = client.post(
            f"/api/v1/companies/{company.id}/members",
            headers=company.headers,
            json={"email": user.email, "role": role},
        )
        assert added.status_code == 201
        headers = user.headers(client)
        assert _switch(client, company, action, headers=headers).status_code == 403
        assert _switch(client, company, "reactivation", headers=headers).status_code == 403
    outsider = make_company()
    assert _switch(client, company, "archive", headers=outsider.headers).status_code == 404


def test_acces_geles_mais_retirables(
    client: TestClient, db: Session, make_user: MakeUser, make_company: MakeCompany
) -> None:
    company = make_company(owner=make_user(verified=True))
    member = make_user()
    base = f"/api/v1/companies/{company.id}"
    membership = client.post(
        f"{base}/members",
        headers=company.headers,
        json={"email": member.email, "role": "PME_LECTEUR"},
    ).json()["member"]["id"]
    invited = client.post(
        f"{base}/members",
        headers=company.headers,
        json={"email": f"invite-{uuid.uuid4().hex[:8]}@exemple.gn", "role": "PME_LECTEUR"},
    ).json()["invitation"]["id"]
    assert _switch(client, company, "archive").status_code == 200

    # L'email préparé après l'archivage n'ouvre aucun accès.
    tasks.send_invitation.fn(invited)
    db.rollback()
    assert db.get_one(Invitation, uuid.UUID(invited)).sent_at is None

    for path in (f"members/{membership}", f"invitations/{invited}"):
        assert client.delete(f"{base}/{path}", headers=company.headers).status_code == 204
    remaining = db.scalars(
        select(CompanyMembership.user_id).where(CompanyMembership.company_id == company.id)
    ).all()
    assert remaining == [company.owner.id]


def test_invitation_recue_avant_l_archivage_refusee(
    client: TestClient, mailbox: Mailbox, make_user: MakeUser, make_company: MakeCompany
) -> None:
    company = make_company(owner=make_user(verified=True))
    email = f"invite-{uuid.uuid4().hex[:8]}@exemple.gn"
    client.post(
        f"/api/v1/companies/{company.id}/members",
        headers=company.headers,
        json={"email": email, "role": "PME_LECTEUR"},
    )
    found = re.search(r"jeton=([\w-]+)", mailbox.last_to(email).text)
    assert found
    assert _switch(client, company, "archive").status_code == 200
    body = {"token": found[1], "full_name": "Mamadou Bah", "password": "Mot-de-passe-solide-2026"}
    refused = client.post("/api/v1/invitations/accept", json=body)
    assert (refused.status_code, refused.json()["code"]) == (409, "dossier_archive")
    assert _switch(client, company, "reactivation").status_code == 200
    assert client.post("/api/v1/invitations/accept", json=body).status_code < 300


def test_affectation_de_cabinet_refusee_sur_un_archive(
    client: TestClient, make_user: MakeUser, make_company: MakeCompany
) -> None:
    admin, collaborator = make_user(), make_user()
    headers = admin.headers(client)
    firm = client.post("/api/v1/firms", headers=headers, json={"name": "Cabinet"}).json()["id"]
    company = make_company(owner=admin, firm_id=firm)
    membership = client.post(
        f"/api/v1/firms/{firm}/members",
        headers=headers,
        json={"email": collaborator.email, "role": "CABINET_COLLABORATEUR"},
    ).json()["id"]
    assert _switch(client, company, "archive").status_code == 200
    response = client.post(
        f"/api/v1/firms/{firm}/assignments",
        headers=headers,
        json={"firm_membership_id": membership, "company_id": str(company.id)},
    )
    assert (response.status_code, response.json()["code"]) == (409, "dossier_archive")
    portfolio = client.get(f"/api/v1/firms/{firm}/portfolio", headers=headers).json()
    assert portfolio[0]["archived_at"] is not None


def test_le_worker_n_ecrit_pas_dans_un_dossier_archive(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    active, archived = make_company(), make_company()
    assert _switch(client, archived, "archive").status_code == 200
    called: list[str] = []

    def record(name: str) -> Callable[..., Any]:
        def _record(*args: object, **_: object) -> Any:
            called.append(name)
            if name == "run_policy":
                return auto_reminders.PolicyRun(enabled=False)
            return 0

        return _record

    monkeypatch.setattr("kora.sales.auto_reminders.run_policy", record("run_policy"))
    monkeypatch.setattr("kora.sales.reminders.prepare_email", record("reminder"))
    monkeypatch.setattr("kora.sales.document_emails.prepare_email", record("document"))
    monkeypatch.setattr("kora.ai.reading.perform", record("reading"))

    tenant, other = str(archived.id), str(uuid.uuid4())
    tasks.run_reminder_policy.fn(tenant)
    tasks.send_sales_reminder.fn(tenant, other)
    tasks.send_sales_document_email.fn(tenant, other)
    tasks.read_attachment.fn(tenant, other)
    assert called == []

    # Les mêmes tâches s'exécutent bien sur un dossier actif.
    tasks.run_reminder_policy.fn(str(active.id))
    tasks.read_attachment.fn(str(active.id), other)
    assert called == ["run_policy", "reading"]

    # Le balayage des relances n'enfile que les dossiers actifs.
    sent: list[str] = []
    monkeypatch.setattr(tasks.run_reminder_policy, "send", sent.append)
    tasks.scan_automatic_reminders.fn()
    assert sent.count(str(active.id)) == 1
    assert tenant not in sent
    db.rollback()
    assert db.get_one(Company, archived.id).archived_at is not None


def test_la_purge_de_retention_des_imports_continue_sur_un_archive(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fichier source temporaire purgé à son échéance (vrai S3), comptabilité intacte."""
    company = make_company()
    Ledger(client, company).posted([("571", 1000, 0), ("701", 0, 1000)])
    staged = stage_import(
        db.get_one(User, company.owner.id),
        company.id,
        b"fichier source sensible",
        file_format="csv",
        source_currency="GNF",
    )
    prefix = f"imports/{company.id}/"
    assert [key for key, _ in objects.list_page(prefix)[0]] == [f"{prefix}{staged.id}"]
    assert _switch(client, company, "archive").status_code == 200

    def accounting() -> tuple[list[Any], list[Any]]:
        db.rollback()
        bind_tenant(db, company.id)
        entries = select(JournalEntry.__table__).order_by(JournalEntry.id)
        lines = select(JournalLine.__table__).order_by(JournalLine.id)
        return [tuple(r) for r in db.execute(entries)], [tuple(r) for r in db.execute(lines)]

    before = accounting()
    assert len(before[1]) == 2
    batch = db.get_one(ImportBatch, staged.id)
    batch.created_at = utcnow() - timedelta(days=2)
    batch.expires_at = utcnow() - timedelta(days=1)
    db.commit()

    queued: list[str] = []
    pages: list[str] = []
    monkeypatch.setattr(tasks.maintain_imports, "send", queued.append)
    monkeypatch.setattr(tasks.reconcile_import_objects, "send", pages.append)
    tasks.scan_import_maintenance.fn()
    assert str(company.id) in queued
    tasks.maintain_imports.fn(str(company.id))
    assert pages == [str(company.id)]
    tasks.reconcile_import_objects.fn(str(company.id))

    assert accounting() == before
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(ImportBatch)) == 0
    assert objects.list_page(prefix)[0] == []
    assert is_archived(db, company.id)
