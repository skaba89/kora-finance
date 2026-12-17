"""L16a : exports comptables préparés en tâche de fond par le worker."""

import io
import uuid
from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.exports import jobs, service
from kora.models.audit import AuditEvent
from kora.models.common import utcnow
from kora.models.exports import ExportJob
from kora.models.identity import CompanyMembership
from kora.tenancy.roles import Role
from tests.conftest import CompanyFixture, Mailbox, UserFixture
from tests.ledger_helpers import Ledger, account_id
from tests.test_import_confirm import storage  # noqa: F401

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]


@pytest.fixture
def book(client: TestClient, make_company: MakeCompany) -> Ledger:
    ledger = Ledger(client, make_company(legal_name="Quincaillerie de Kaloum SARL"))
    ledger.posted(
        [("521", 5_000_000, 0), ("101", 0, 5_000_000)], journal="AN", entry_date="2026-01-01"
    )
    ledger.posted(
        [("411", 1_180_000, 0), ("701", 0, 1_000_000), ("4431", 0, 180_000)],
        journal="VT",
        entry_date="2026-02-10",
    )
    return ledger


@pytest.fixture
def limit_exports(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[int], None]]:
    def _fixe(utilisateur: int) -> None:
        monkeypatch.setenv("KORA_EXPORTS_PER_USER_PER_HOUR", str(utilisateur))
        get_settings.cache_clear()

    yield _fixe
    get_settings.cache_clear()


def _fy(book: Ledger) -> str:
    years = book.client.get(f"{book.base}/fiscal-years", headers=book.company.headers).json()
    return str(years[0]["id"])


def _url(book: Ledger) -> str:
    return f"{book.base}/export-jobs"


def _request(
    book: Ledger,
    *,
    kind: str = "balance",
    file_format: str = "xlsx",
    expected: int = 202,
    headers: dict[str, str] | None = None,
    **extra: str,
) -> Any:
    response = book.client.post(
        _url(book),
        headers=headers or book.company.headers,
        json={"kind": kind, "file_format": file_format, "fiscal_year_id": _fy(book), **extra},
    )
    assert response.status_code == expected, response.text
    return response.json()


def _read(book: Ledger, job_id: str, headers: dict[str, str] | None = None) -> Any:
    response = book.client.get(f"{_url(book)}/{job_id}", headers=headers or book.company.headers)
    assert response.status_code == 200, response.text
    return response.json()


def _rows(content: bytes) -> list[tuple[Any, ...]]:
    workbook = load_workbook(io.BytesIO(content), read_only=True)
    return [
        tuple(row) for sheet in workbook.worksheets for row in sheet.iter_rows(values_only=True)
    ]


def test_preparation_par_le_worker_fichier_chiffre_et_identique_au_synchrone(
    book: Ledger,
    db: Session,
    mailbox: Mailbox,
    storage: dict[str, bytes],  # noqa: F811
) -> None:
    job = _request(book)
    assert job["status"] == "queued"
    assert job["date_from"] == "2026-01-01"
    assert job["date_to"] == "2026-12-31"

    mailbox.deliver()
    done = _read(book, job["id"])
    assert done["status"] == "succeeded", done
    assert done["filename"] == "balance-quincaillerie-de-kaloum-sarl-20260101-20261231.xlsx"
    assert done["rows"] > 0
    assert done["expires_at"]

    # Fichier chiffré dans le stockage, sous la clé du dossier et de la tâche.
    key = f"exports/{book.company.id}/{job['id']}"
    assert list(storage) == [key]
    response = book.client.get(f"{_url(book)}/{job['id']}/file", headers=book.company.headers)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith(service.MEDIA_TYPES["xlsx"])
    assert response.headers["cache-control"] == "no-store"
    assert done["filename"] in response.headers["content-disposition"]
    assert done["size_bytes"] == len(response.content)
    assert response.content not in storage[key]

    # Même document que l'export synchrone.
    synchronous = book.client.get(
        f"{book.base}/exports/trial-balance",
        headers=book.company.headers,
        params={"fiscal_year_id": _fy(book), "format": "xlsx"},
    )
    assert _rows(response.content) == _rows(synchronous.content)

    bind_tenant(db, book.company.id)
    events = db.scalars(
        select(AuditEvent).where(AuditEvent.entity_id == job["id"]).order_by(AuditEvent.seq)
    ).all()
    assert [event.action for event in events] == ["export.generated", "export.downloaded"]
    assert events[0].payload["mode"] == "tache_de_fond"
    assert events[0].payload["lignes"] == done["rows"]


def test_grand_livre_d_un_compte_et_pdf(
    book: Ledger,
    mailbox: Mailbox,
    storage: dict[str, bytes],  # noqa: F811
) -> None:
    compte = account_id(book.client, book.base, book.company.headers, "521")
    job = _request(book, kind="grand-livre", file_format="pdf", account_id=compte)
    assert job["account_id"] == compte
    mailbox.deliver()
    done = _read(book, job["id"])
    assert done["status"] == "succeeded", done
    content = book.client.get(f"{_url(book)}/{job['id']}/file", headers=book.company.headers)
    assert content.content.startswith(b"%PDF")
    # Le compte ne s'applique qu'au grand livre.
    _request(book, kind="balance", account_id=compte, expected=422)


def test_echec_metier_consigne_le_motif(
    book: Ledger,
    mailbox: Mailbox,
    storage: dict[str, bytes],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service, "MAX_PDF_ROWS", 1)
    job = _request(book, kind="ecritures", file_format="pdf")
    mailbox.deliver()
    failed = _read(book, job["id"])
    assert failed["status"] == "failed"
    assert "trop volumineux pour un PDF" in failed["error_detail"]
    assert failed["filename"] is None
    assert storage == {}
    response = book.client.get(f"{_url(book)}/{job['id']}/file", headers=book.company.headers)
    assert response.status_code == 404


def test_reserve_a_la_personne_qui_l_a_demande(
    book: Ledger,
    db: Session,
    make_company: MakeCompany,
    make_user: MakeUser,
    storage: dict[str, bytes],  # noqa: F811
) -> None:
    job = _request(book)
    colleague = make_user()
    db.add(
        CompanyMembership(company_id=book.company.id, user_id=colleague.id, role=Role.PME_COMPTABLE)
    )
    db.commit()
    headers = colleague.headers(book.client)
    assert book.client.get(f"{_url(book)}/{job['id']}", headers=headers).status_code == 404
    file_url = f"{_url(book)}/{job['id']}/file"
    assert book.client.get(file_url, headers=headers).status_code == 404
    assert book.client.get(_url(book), headers=headers).json()["total"] == 0
    assert book.client.get(_url(book), headers=book.company.headers).json()["total"] == 1

    # Un autre dossier ne voit rien, même avec l'identifiant.
    other = make_company()
    other_url = f"/api/v1/companies/{other.id}/export-jobs/{job['id']}"
    assert book.client.get(other_url, headers=other.headers).status_code == 404


def test_droits_relus_a_l_execution(
    book: Ledger,
    db: Session,
    make_user: MakeUser,
    storage: dict[str, bytes],  # noqa: F811
) -> None:
    # Sans worker démarré (pas de fixture mailbox) : la tâche reste en file jusqu'à
    # l'exécution explicite, après le retrait des droits.
    accountant = make_user()
    membership = CompanyMembership(
        company_id=book.company.id, user_id=accountant.id, role=Role.PME_COMPTABLE
    )
    db.add(membership)
    db.commit()
    headers = accountant.headers(book.client)
    job = _request(book, headers=headers)
    db.delete(membership)
    db.commit()
    jobs.run_job(book.company.id, uuid.UUID(job["id"]))
    bind_tenant(db, book.company.id)
    failed = db.get(ExportJob, uuid.UUID(job["id"]))
    assert failed is not None
    assert failed.status == "failed"
    assert failed.error_detail == "Le compte qui a demandé l'export n'a plus accès à ce dossier."
    assert storage == {}


def test_trois_preparations_au_plus_et_tache_perdue(
    book: Ledger,
    storage: dict[str, bytes],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Sans worker démarré : les tâches restent en file.
    first = _request(book)
    _request(book)
    _request(book)
    refused = _request(book, expected=409)
    assert "déjà en préparation" in refused["detail"]

    later = utcnow() + jobs.STALE_AFTER + timedelta(minutes=1)
    with monkeypatch.context() as patch:
        patch.setattr(jobs, "utcnow", lambda: later)
        fourth = _request(book)
    lost = _read(book, first["id"])
    assert lost["status"] == "failed"
    assert lost["error_detail"] == jobs.LOST

    # Le message de la tâche perdue, rejoué, est ignoré ; une tâche en file aboutit.
    jobs.run_job(book.company.id, uuid.UUID(first["id"]))
    jobs.run_job(book.company.id, uuid.UUID(fourth["id"]))
    assert _read(book, first["id"])["status"] == "failed"
    assert _read(book, fourth["id"])["status"] == "succeeded"


def test_quota_d_exports_consomme_a_la_demande(
    book: Ledger,
    storage: dict[str, bytes],  # noqa: F811
    limit_exports: Callable[[int], None],
) -> None:
    limit_exports(1)
    _request(book)
    response = book.client.post(
        _url(book),
        headers=book.company.headers,
        json={"kind": "balance", "file_format": "xlsx", "fiscal_year_id": _fy(book)},
    )
    assert response.status_code == 429
    assert response.headers["retry-after"]
    # L'export synchrone partage le même budget.
    synchronous = book.client.get(
        f"{book.base}/exports/trial-balance",
        headers=book.company.headers,
        params={"fiscal_year_id": _fy(book), "format": "xlsx"},
    )
    assert synchronous.status_code == 429


def test_purge_des_fichiers_expires(
    book: Ledger,
    db: Session,
    mailbox: Mailbox,
    storage: dict[str, bytes],  # noqa: F811
) -> None:
    job = _request(book)
    mailbox.deliver()
    assert _read(book, job["id"])["status"] == "succeeded"
    assert jobs.purge_expired(book.company.id) == 0
    bind_tenant(db, book.company.id)
    db.execute(
        text("UPDATE export_jobs SET expires_at = now() - interval '1 minute' WHERE id = :id"),
        {"id": job["id"]},
    )
    db.commit()
    # Expiré mais pas encore purgé : déjà indisponible.
    file_url = f"{_url(book)}/{job['id']}/file"
    assert book.client.get(file_url, headers=book.company.headers).status_code == 404
    assert jobs.purge_expired(book.company.id) == 1
    assert storage == {}
    expired = _read(book, job["id"])
    assert expired["status"] == "expired"
    assert expired["filename"] == "balance-quincaillerie-de-kaloum-sarl-20260101-20261231.xlsx"


def test_base_interdit_suppression_et_modification_des_parametres(
    book: Ledger,
    db: Session,
    storage: dict[str, bytes],  # noqa: F811
) -> None:
    _request(book)
    bind_tenant(db, book.company.id)
    for statement in (
        "UPDATE export_jobs SET kind = 'tft'",
        "UPDATE export_jobs SET requested_by_user_id = requested_by_user_id",
        "UPDATE export_jobs SET date_from = date_from",
        "DELETE FROM export_jobs",
    ):
        with pytest.raises(ProgrammingError):
            db.execute(text(statement))
        db.rollback()
        bind_tenant(db, book.company.id)
    # État incohérent refusé par la base : réussite sans fichier.
    with pytest.raises(Exception, match="ck_export_jobs_status_coherent"):
        db.execute(text("UPDATE export_jobs SET status = 'succeeded', finished_at = now()"))
    db.rollback()
