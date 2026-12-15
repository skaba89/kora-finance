"""L1 : dossier de financement partageable, de bout en bout (HTTP + PostgreSQL + S3)."""

import hashlib
import uuid
from collections.abc import Callable
from datetime import timedelta
from io import BytesIO
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from kora.accounting import funding_share
from kora.auth.one_time import token_hash
from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.common import utcnow
from kora.models.funding import FundingPackDocument, FundingShareAccess, FundingShareLink
from kora.models.identity import CompanyMembership, User
from kora.models.organization import FiscalYear
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import module_configuration, set_module_override
from kora.tenancy.modules import CATALOG, Module, ModuleStatus
from kora.tenancy.roles import Role
from tests.conftest import CompanyFixture, UserFixture
from tests.ledger_helpers import Ledger

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
SetModule = Callable[[CompanyFixture, bool], None]
KINDS = ["synthese", "etats-financiers", "tft", "balance"]
INVALID = "Ce lien de consultation est invalide, expiré ou révoqué."


@pytest.fixture
def set_funding(db: Session, make_user: MakeUser) -> SetModule:
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    revisions: dict[uuid.UUID, int] = {}

    def _set(company: CompanyFixture, enabled: bool) -> None:
        bind_tenant(db, None)
        bind_module_client(db, admin.id, company.id)
        set_module_override(
            db,
            company.id,
            actor_id=admin.id,
            module=Module.FUNDING,
            enabled=enabled,
            expected_revision=revisions.get(company.id, 0),
        )
        db.commit()
        revisions[company.id] = revisions.get(company.id, 0) + 1

    return _set


class Funding:
    def __init__(self, client: TestClient, company: CompanyFixture, year_id: uuid.UUID) -> None:
        self.client = client
        self.company = company
        self.year_id = year_id
        self.base = f"/api/v1/companies/{company.id}/funding"

    def call(
        self,
        method: str,
        path: str,
        expected: int = 200,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> Any:
        response = self.client.request(
            method, self.base + path, headers=headers or self.company.headers, **kwargs
        )
        assert response.status_code == expected, f"{method} {path} : {response.text}"
        is_json = response.headers.get("content-type", "").startswith("application/json")
        return response.json() if is_json else response

    def pack(self, expected: int = 201) -> Any:
        return self.call("POST", "/packs", expected, json={"fiscal_year_id": str(self.year_id)})

    def link(self, pack_id: str, expected: int = 201, **body: Any) -> Any:
        return self.call(
            "POST", f"/packs/{pack_id}/links", expected, json={"recipient": "Banque X", **body}
        )


def _year(db: Session, company: CompanyFixture) -> uuid.UUID:
    bind_tenant(db, company.id)
    return db.scalars(select(FiscalYear.id).where(FiscalYear.tenant_id == company.id)).one()


@pytest.fixture
def funding(
    client: TestClient, db: Session, make_company: MakeCompany, set_funding: SetModule
) -> Funding:
    company = make_company()
    Ledger(client, company).posted([("571", 250_000, 0), ("701", 0, 250_000)], journal="VT")
    set_funding(company, True)
    return Funding(client, company, _year(db, company))


def _public(client: TestClient, path: str, body: dict[str, str], expected: int = 200) -> Any:
    response = client.post(f"/api/v1/funding-shares/{path}", json=body)
    assert response.status_code == expected, response.text
    return response


def test_module_livre_mais_desactive_par_defaut(
    client: TestClient, db: Session, make_company: MakeCompany
) -> None:
    definition = CATALOG[Module.FUNDING]
    assert (definition.released, definition.default_enabled) == (True, False)
    company = make_company()
    bind_tenant(db, company.id)
    states = {row.module: row.configured_status for row in module_configuration(db, company.id)}
    assert states[Module.FUNDING] == ModuleStatus.DISABLED
    inactive = Funding(client, company, _year(db, company))
    inactive.call("GET", "/packs", 403)
    inactive.pack(expected=403)
    inactive.call("GET", "/links", 403)


def test_paquet_fige_partage_consulte_puis_revoque(
    client: TestClient, db: Session, funding: Funding
) -> None:
    pack = funding.pack()
    assert [d["kind"] for d in pack["documents"]] == KINDS
    listed = funding.call("GET", "/packs")
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == pack["id"]

    synthese = funding.call("GET", f"/packs/{pack['id']}/documents/synthese")
    assert synthese.content.startswith(b"%PDF-")
    text_pdf = " ".join(p.extract_text() for p in PdfReader(BytesIO(synthese.content)).pages)
    assert "Chiffre d'affaires" in text_pdf
    balance = funding.call("GET", f"/packs/{pack['id']}/documents/balance")
    assert load_workbook(BytesIO(balance.content)).active is not None
    for document in pack["documents"]:
        content = funding.call("GET", f"/packs/{pack['id']}/documents/{document['kind']}").content
        assert hashlib.sha256(content).hexdigest() == document["sha256"]

    created = funding.link(pack["id"], recipient="  Banque   Atlantique  ", expires_in_days=15)
    token = created["token"]
    assert created["recipient"] == "Banque Atlantique"
    # Seule l'empreinte est conservée.
    stored = db.get_one(FundingShareLink, uuid.UUID(created["id"]))
    assert stored.token_hash == token_hash(token)
    assert token not in stored.token_hash
    assert "token" not in funding.call("GET", "/links")["items"][0]

    # Consultation sans compte : aucune en-tête d'authentification.
    shared = _public(client, "consult", {"token": token}).json()
    assert shared["recipient"] == "Banque Atlantique"
    assert [d["kind"] for d in shared["documents"]] == KINDS
    downloaded = _public(client, "download", {"token": token, "kind": "tft"})
    assert downloaded.content.startswith(b"%PDF-")
    assert downloaded.headers["cache-control"] == "private, no-store"

    links = funding.call("GET", "/links")["items"]
    assert links[0]["access_count"] == 2
    assert links[0]["last_access_at"] is not None
    accesses = funding.call("GET", f"/links/{created['id']}/accesses")
    assert accesses["total"] == 2
    assert {a["document_kind"] for a in accesses["items"]} == {None, "tft"}

    funding.call("POST", f"/links/{created['id']}/revoke")
    funding.call("POST", f"/links/{created['id']}/revoke", 409)
    assert _public(client, "consult", {"token": token}, 400).json()["detail"] == INVALID
    _public(client, "download", {"token": token, "kind": "tft"}, 400)
    # Un lien refusé ne laisse aucune trace de consultation.
    assert funding.call("GET", f"/links/{created['id']}/accesses")["total"] == 2

    bind_tenant(db, funding.company.id)
    actions = set(
        db.scalars(select(AuditEvent.action).where(AuditEvent.tenant_id == funding.company.id))
    )
    assert {"funding.pack_created", "funding.link_created", "funding.link_revoked"} <= actions


def test_lien_inconnu_expire_ou_module_coupe_meme_reponse(
    client: TestClient,
    funding: Funding,
    set_funding: SetModule,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _public(client, "consult", {"token": "inconnu"}, 400).json()["detail"] == INVALID
    pack = funding.pack()
    token = funding.link(pack["id"], expires_in_days=1)["token"]
    _public(client, "consult", {"token": token})

    future = utcnow() + timedelta(days=1, minutes=1)
    monkeypatch.setattr(funding_share, "utcnow", lambda: future)
    assert _public(client, "consult", {"token": token}, 400).json()["detail"] == INVALID
    monkeypatch.undo()

    set_funding(funding.company, False)
    assert _public(client, "consult", {"token": token}, 400).json()["detail"] == INVALID
    set_funding(funding.company, True)
    _public(client, "consult", {"token": token})


def test_comptable_et_lecteur_ne_partagent_pas(
    client: TestClient, db: Session, funding: Funding, make_user: MakeUser
) -> None:
    pack = funding.pack()
    for role in (Role.PME_COMPTABLE, Role.PME_LECTEUR):
        member = make_user()
        db.add(CompanyMembership(company_id=funding.company.id, user_id=member.id, role=role))
        db.commit()
        headers = member.headers(client)
        funding.call("GET", "/packs", 403, headers=headers)
        funding.call("POST", f"/packs/{pack['id']}/links", 403, headers=headers,
                     json={"recipient": "Banque X"})  # fmt: skip
        funding.call("GET", f"/packs/{pack['id']}/documents/synthese", 403, headers=headers)


def test_isolation_entre_dossiers(
    client: TestClient,
    db: Session,
    funding: Funding,
    make_company: MakeCompany,
    set_funding: SetModule,
) -> None:
    pack = funding.pack()
    link = funding.link(pack["id"])
    other = make_company()
    set_funding(other, True)
    theirs = Funding(client, other, _year(db, other))
    theirs.link(pack["id"], expected=404)
    theirs.call("GET", f"/packs/{pack['id']}/documents/synthese", 404)
    theirs.call("POST", f"/links/{link['id']}/revoke", 404)
    theirs.call("GET", f"/links/{link['id']}/accesses", 404)
    assert theirs.call("GET", "/links")["total"] == 0
    assert theirs.call("GET", "/packs")["total"] == 0
    theirs.call("POST", "/packs", 404, json={"fiscal_year_id": str(funding.year_id)})


def test_duree_et_destinataire_valides(funding: Funding) -> None:
    pack = funding.pack()
    funding.link(pack["id"], expected=422, expires_in_days=0)
    funding.link(pack["id"], expected=422, expires_in_days=funding_share.MAX_LINK_DAYS + 1)
    funding.link(pack["id"], expected=422, recipient="   ")
    funding.call("POST", f"/packs/{uuid.uuid4()}/links", 404, json={"recipient": "Banque X"})


def test_base_impose_ajout_seul_et_coherence_des_dossiers(
    db: Session, funding: Funding, make_company: MakeCompany
) -> None:
    pack = funding.pack()
    link = funding.link(pack["id"])
    bind_tenant(db, funding.company.id)
    with pytest.raises(ProgrammingError):
        db.execute(text("UPDATE funding_packs SET currency = 'XOF'"))
    db.rollback()
    with pytest.raises(ProgrammingError):
        db.execute(text("DELETE FROM funding_pack_documents"))
    db.rollback()
    with pytest.raises(ProgrammingError):
        db.execute(text("DELETE FROM funding_share_links"))
    db.rollback()
    with pytest.raises(ProgrammingError):
        db.execute(
            text("UPDATE funding_share_links SET expires_at = expires_at + interval '1 year'")
        )
    db.rollback()
    with pytest.raises(ProgrammingError):
        db.execute(text("DELETE FROM funding_share_accesses"))
    db.rollback()

    # Un accès ne peut pas être rattaché au lien d'un autre dossier.
    other = make_company()
    bind_tenant(db, other.id)
    db.add(FundingShareAccess(tenant_id=other.id, link_id=uuid.UUID(link["id"])))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()

    # RLS : l'autre dossier ne voit aucun document du paquet.
    bind_tenant(db, other.id)
    assert db.scalars(select(FundingPackDocument)).all() == []
