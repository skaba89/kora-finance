"""L2 : précontrôle, confirmation et validation en masse des imports en tâche de fond."""

import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from kora.accounting import import_jobs
from kora.db.tenant import bind_tenant
from kora.models.accounting import Account
from kora.models.audit import AuditEvent
from kora.models.common import utcnow
from kora.models.identity import CompanyMembership
from kora.models.imports import ImportJob
from kora.models.ledger import EntryStatus, JournalEntry, JournalSequence
from kora.tenancy.roles import Role
from tests.conftest import CompanyFixture, Mailbox, UserFixture
from tests.test_import_confirm import URL, _csv_deux_ecritures, _upload, storage  # noqa: F401
from tests.test_import_service import HEADER

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]


def _base(company: CompanyFixture, batch_id: str) -> str:
    return f"{URL.format(company_id=company.id)}/{batch_id}"


def _job(
    client: TestClient,
    company: CompanyFixture,
    batch_id: str,
    kind: str,
    *,
    expected: int = 202,
    headers: dict[str, str] | None = None,
) -> Any:
    base = _base(company, batch_id)
    if kind == "post":
        response = client.post(f"{base}/post-job", headers=headers or company.headers)
    else:
        response = client.post(
            f"{base}/jobs", json={"kind": kind}, headers=headers or company.headers
        )
    assert response.status_code == expected, response.text
    return response.json()


def _read(client: TestClient, company: CompanyFixture, batch_id: str, job_id: str) -> Any:
    response = client.get(f"{_base(company, batch_id)}/jobs/{job_id}", headers=company.headers)
    assert response.status_code == 200, response.text
    return response.json()


def _run(
    client: TestClient, company: CompanyFixture, batch_id: str, kind: str, mailbox: Mailbox
) -> Any:
    job = _job(client, company, batch_id, kind)
    assert job["status"] == "queued"
    mailbox.deliver()
    return _read(client, company, batch_id, job["id"])


def test_precontrole_confirmation_et_validation_en_masse_par_le_worker(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    mailbox: Mailbox,
    storage: dict[str, bytes],  # noqa: F811
) -> None:
    company = make_company()
    batch_id = _upload(client, company, _csv_deux_ecritures())

    precheck = _run(client, company, batch_id, "precheck", mailbox)
    assert precheck["status"] == "succeeded", precheck
    assert precheck["result"] == {
        "rows": 4, "entries": 2, "debit": "4500000", "credit": "4500000",
        "valid": True, "issue_count": 0,
    }  # fmt: skip
    assert precheck["started_at"]
    assert precheck["finished_at"]

    confirm = _run(client, company, batch_id, "confirm", mailbox)
    assert confirm["status"] == "succeeded", confirm
    assert confirm["result"]["entries"] == 2
    bind_tenant(db, company.id)
    assert db.scalar(select(func.count()).select_from(JournalEntry)) == 2
    assert db.scalar(select(func.count()).select_from(JournalSequence)) == 0

    posted = _run(client, company, batch_id, "post", mailbox)
    assert posted["status"] == "succeeded", posted
    assert posted["result"] == {"entries": 2}
    db.expire_all()
    bind_tenant(db, company.id)
    entries = db.scalars(select(JournalEntry).order_by(JournalEntry.entry_date)).all()
    assert [e.status for e in entries] == [EntryStatus.POSTED, EntryStatus.POSTED]
    # Numérotation dans l'ordre chronologique.
    assert [(e.reference, e.number) for e in entries] == [("FA-2026-001", 1), ("FA-2026-002", 2)]
    actions = list(db.scalars(select(AuditEvent.action)))
    assert actions.count("entry.posted") == 2
    assert "import.posted" in actions

    listed = client.get(f"{_base(company, batch_id)}/jobs", headers=company.headers).json()
    assert listed["total"] == 3
    assert [j["kind"] for j in listed["items"]] == ["post", "confirm", "precheck"]

    # Plus rien à valider : échec métier consigné, sans effet.
    again = _run(client, company, batch_id, "post", mailbox)
    assert again["status"] == "failed"
    assert again["error_detail"] == "Aucun brouillon de cet import n'est à valider."
    # Déjà confirmé : refus immédiat, aucune tâche créée.
    _job(client, company, batch_id, "confirm", expected=409)


def test_validation_en_masse_tout_ou_rien(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    mailbox: Mailbox,
    storage: dict[str, bytes],  # noqa: F811
) -> None:
    company = make_company()
    batch_id = _upload(client, company, _csv_deux_ecritures())
    _job(client, company, batch_id, "post", expected=422)  # pas encore confirmé
    assert _run(client, company, batch_id, "confirm", mailbox)["status"] == "succeeded"

    # Le compte de la seconde écriture est désactivé après la confirmation.
    bind_tenant(db, company.id)
    db.scalars(select(Account).where(Account.number == "411")).one().is_active = False
    db.commit()

    failed = _run(client, company, batch_id, "post", mailbox)
    assert failed["status"] == "failed"
    assert "FA-2026-002" in failed["error_detail"]
    assert "Aucune écriture de l'import n'a été validée." in failed["error_detail"]
    assert failed["result"] is None
    db.expire_all()
    bind_tenant(db, company.id)
    assert set(db.scalars(select(JournalEntry.status))) == {EntryStatus.DRAFT}
    assert db.scalar(select(func.count()).select_from(JournalSequence)) == 0


def test_une_seule_tache_active_et_tache_perdue_relancable(
    client: TestClient,
    make_company: MakeCompany,
    storage: dict[str, bytes],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Sans worker démarré : les tâches restent en file, exécutées explicitement plus bas.
    company = make_company()
    batch_id = _upload(client, company, _csv_deux_ecritures())
    first = _job(client, company, batch_id, "precheck")
    _job(client, company, batch_id, "precheck", expected=409)
    _job(client, company, batch_id, "confirm", expected=409)

    # Worker perdu : au-delà du délai, la tâche est déclarée perdue et une autre part.
    later = utcnow() + import_jobs.STALE_AFTER + timedelta(minutes=1)
    with monkeypatch.context() as patch:
        patch.setattr(import_jobs, "utcnow", lambda: later)
        second = _job(client, company, batch_id, "precheck")
    lost = _read(client, company, batch_id, first["id"])
    assert lost["status"] == "failed"
    assert lost["error_detail"] == import_jobs.LOST

    # Le message de la tâche perdue, rejoué, est ignoré ; la nouvelle aboutit.
    import_jobs.run_job(company.id, uuid.UUID(first["id"]))
    import_jobs.run_job(company.id, uuid.UUID(second["id"]))
    assert _read(client, company, batch_id, first["id"])["status"] == "failed"
    assert _read(client, company, batch_id, second["id"])["status"] == "succeeded"


def test_echec_metier_conserve_le_motif_et_des_exemples(
    client: TestClient,
    make_company: MakeCompany,
    mailbox: Mailbox,
    storage: dict[str, bytes],  # noqa: F811
) -> None:
    company = make_company()
    content = (
        HEADER + "VT;FA-1;2026-02-01;571;Vente;1000;0\n" + "VT;FA-1;2026-02-01;701;Vente;0;900\n"
    ).encode()
    batch_id = _upload(client, company, content)
    failed = _run(client, company, batch_id, "confirm", mailbox)
    assert failed["status"] == "failed"
    assert failed["error_detail"].startswith("Le fichier contient des anomalies")
    assert failed["error_samples"]
    assert all(sample.startswith("ligne ") for sample in failed["error_samples"])


def test_droits_et_isolation(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    make_user: MakeUser,
    storage: dict[str, bytes],  # noqa: F811
) -> None:
    company = make_company()
    batch_id = _upload(client, company, _csv_deux_ecritures())
    reader = make_user()
    db.add(CompanyMembership(company_id=company.id, user_id=reader.id, role=Role.PME_LECTEUR))
    db.commit()
    headers = reader.headers(client)
    _job(client, company, batch_id, "precheck", expected=403, headers=headers)
    _job(client, company, batch_id, "post", expected=403, headers=headers)

    job = _job(client, company, batch_id, "precheck")
    other = make_company()
    _job(client, other, batch_id, "precheck", expected=404)
    response = client.get(f"{_base(other, batch_id)}/jobs/{job['id']}", headers=other.headers)
    assert response.status_code == 404
    assert client.get(f"{_base(other, batch_id)}/jobs", headers=other.headers).json()["total"] == 0
    _job(client, company, str(uuid.uuid4()), "precheck", expected=404)


def test_base_interdit_suppression_et_modification_de_la_nature(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    storage: dict[str, bytes],  # noqa: F811
) -> None:
    company = make_company()
    batch_id = _upload(client, company, _csv_deux_ecritures())
    _job(client, company, batch_id, "precheck")
    bind_tenant(db, company.id)
    for statement in (
        "UPDATE accounting_import_jobs SET kind = 'post'",
        "UPDATE accounting_import_jobs SET requested_by_user_id = requested_by_user_id",
        "DELETE FROM accounting_import_jobs",
    ):
        with pytest.raises(ProgrammingError):
            db.execute(text(statement))
        db.rollback()
    # Deux tâches actives sur un même import : refusé par la base.
    bind_tenant(db, company.id)
    active = db.scalars(select(ImportJob)).one()
    db.add(
        ImportJob(
            tenant_id=company.id,
            batch_id=active.batch_id,
            kind="confirm",
            status="queued",
            requested_by_user_id=active.requested_by_user_id,
        )
    )
    with pytest.raises(Exception, match="uq_accounting_import_jobs_active"):
        db.flush()
    db.rollback()
    # Annuler l'import emporte ses tâches (CASCADE), sans droit de suppression direct.
    response = client.post(f"{_base(company, batch_id)}/cancel", headers=company.headers)
    assert response.status_code == 200, response.text
    bind_tenant(db, company.id)
    assert db.scalar(select(func.count()).select_from(ImportJob)) == 0
