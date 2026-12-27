"""P05-C : périmètres commerciaux persistés et quota transactionnel de dossiers actifs."""

import re
import threading
import uuid
from collections import Counter
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, func, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from kora.api.v1 import commercial_scopes
from kora.auth.service import RequestContext
from kora.core.config import get_settings
from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.commercial_scopes import CommercialScopeAttachment, CommercialScopeEvent
from kora.models.common import utcnow
from kora.models.identity import Company, User
from kora.organization import service as organization
from kora.organization.service import CompanyData
from kora.tenancy.archive import reactivate_company
from kora.tenancy.scope_store import DossierQuotaError
from tests.conftest import CompanyFixture, UserFixture
from tests.scope_helpers import REASON, SCOPES, Platform, make_platform

MakeUser = Callable[..., UserFixture]
MakeCompany = Callable[..., CompanyFixture]
SetMode = Callable[[str], None]


@pytest.fixture
def mode(monkeypatch: pytest.MonkeyPatch) -> SetMode:
    def _set(value: str) -> None:
        monkeypatch.setattr(get_settings(), "commercial_quota_mode", value)

    return _set


@pytest.fixture
def platform(client: TestClient, db: Session, make_user: MakeUser) -> Platform:
    return make_platform(client, db, make_user())


class Firm:
    def __init__(self, client: TestClient, admin: UserFixture) -> None:
        self.client, self.admin = client, admin
        self.headers = admin.headers(client)
        response = client.post(
            "/api/v1/firms", headers=self.headers, json={"name": f"Cabinet {uuid.uuid4().hex[:6]}"}
        )
        self.id: str = response.json()["id"]

    def create(self) -> Any:
        return self.client.post(
            "/api/v1/companies",
            headers=self.headers,
            json={"legal_name": "Dossier client", "legal_form": "SARL", "firm_id": self.id},
        )

    def new(self) -> uuid.UUID:
        response = self.create()
        assert response.status_code == 201, response.text
        return uuid.UUID(response.json()["id"])

    def switch(self, company_id: uuid.UUID, action: str) -> Any:
        return self.client.post(
            f"/api/v1/companies/{company_id}/{action}",
            headers=self.headers,
            json={"reason": REASON},
        )


@pytest.fixture
def firm(client: TestClient, make_user: MakeUser) -> Firm:
    return Firm(client, make_user())


def _firm_companies(db: Session, firm_id: str) -> int:
    db.rollback()
    return db.execute(
        select(func.count()).select_from(Company).where(Company.firm_id == uuid.UUID(firm_id))
    ).scalar_one()


# --- Limites


def test_limite_exacte_puis_refus_sans_effet(
    platform: Platform, firm: Firm, db: Session, mode: SetMode
) -> None:
    mode("enforce")
    scope = platform.open("firm", firm.id, 2)
    firm.new()
    firm.new()  # 2 / 2 : la limite exacte est permise
    refused = firm.create()
    assert refused.status_code == 409, refused.text
    assert refused.json()["code"] == "quota_dossiers"
    assert _firm_companies(db, firm.id) == 2
    assert platform.scope(scope["id"])["scope"]["dossiers"] == {
        "used": 2,
        "limit": 2,
        "remaining": 0,
        "exceeded": False,
    }
    assert platform.actions(scope["id"]) == [
        "opened",
        "dossier_attached",
        "dossier_attached",
        "quota_refused",
    ]
    event = db.scalars(
        select(AuditEvent).where(
            AuditEvent.action == "quota.dossiers.refused", AuditEvent.entity_id == scope["id"]
        )
    ).one()
    assert event.tenant_id is None
    assert event.payload == {"operation": "creation", "used": 2, "limit": 2, "mode": "enforce"}


def test_quota_nul_refuse_tout_et_illimite_ne_refuse_rien(
    platform: Platform, client: TestClient, make_user: MakeUser, mode: SetMode
) -> None:
    mode("enforce")
    zero, unlimited, without = (Firm(client, make_user()) for _ in range(3))
    platform.open("firm", zero.id, 0)
    assert zero.create().status_code == 409
    scope = platform.open("firm", unlimited.id, None)
    for _ in range(3):
        unlimited.new()
    usage = platform.scope(scope["id"])["scope"]["dossiers"]
    assert usage == {"used": 3, "limit": None, "remaining": None, "exceeded": False}
    without.new()  # cabinet sans abonnement : aucun plafond déduit


def test_observation_ne_refuse_jamais_mais_trace(
    platform: Platform, firm: Firm, db: Session
) -> None:
    assert get_settings().commercial_quota_mode == "observe"  # défaut inchangé
    scope = platform.open("firm", firm.id, 1)
    firm.new()
    second = firm.new()
    assert platform.scope(scope["id"])["scope"]["dossiers"]["exceeded"] is True
    assert platform.actions(scope["id"]) == [
        "opened",
        "dossier_attached",
        "quota_exceeded_observed",
        "dossier_attached",
    ]
    bind_tenant(db, second)
    payload = db.scalars(
        select(AuditEvent.payload).where(
            AuditEvent.tenant_id == second, AuditEvent.action == "quota.dossiers.exceeded_observed"
        )
    ).one()
    assert payload == {"operation": "creation", "mode": "observe"}
    listed = platform.client.get(
        f"{SCOPES}?exceeded_only=true&limit=200", headers=platform.headers
    ).json()
    assert scope["id"] in [item["id"] for item in listed["items"]]


def test_mode_off_ne_controle_ni_ne_trace(platform: Platform, firm: Firm, mode: SetMode) -> None:
    mode("off")
    scope = platform.open("firm", firm.id, 0)
    firm.new()
    assert platform.actions(scope["id"]) == ["opened", "dossier_attached"]


def test_depassement_preexistant_ne_bloque_que_les_ajouts(
    platform: Platform, firm: Firm, mode: SetMode
) -> None:
    scope = platform.open("firm", firm.id, 1)
    first, second, third = firm.new(), firm.new(), firm.new()
    mode("enforce")
    detail = platform.scope(scope["id"])
    assert detail["scope"]["dossiers"]["used"] == 3
    # Les dossiers existants restent pleinement utilisables.
    edited = firm.client.patch(
        f"/api/v1/companies/{third}", headers=firm.headers, json={"city": "Conakry"}
    )
    assert edited.status_code == 200
    assert firm.create().status_code == 409
    # Archiver reste possible ; revenir sous le plafond rouvre la création.
    for company_id in (first, second, third):
        assert firm.switch(company_id, "archive").status_code == 200
    firm.new()
    assert firm.create().status_code == 409


def test_abonnement_echu_ou_clos_n_impose_aucun_plafond(
    platform: Platform, client: TestClient, make_user: MakeUser, mode: SetMode
) -> None:
    mode("enforce")
    today = utcnow().date()
    expired = Firm(client, make_user())
    platform.open(
        "firm",
        expired.id,
        0,
        starts_on=(today - timedelta(days=30)).isoformat(),
        ends_on=today.isoformat(),  # fin exclusive : échu aujourd'hui
    )
    expired.new()
    closed = Firm(client, make_user())
    scope = platform.open("firm", closed.id, 1)
    kept = closed.new()
    response = client.post(
        f"{SCOPES}/{scope['id']}/closure", headers=platform.headers, json={"reason": REASON}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "closed"
    closed.new()
    assert platform.scope(scope["id"])["attached"] == []
    assert client.get(f"/api/v1/companies/{kept}", headers=closed.headers).status_code == 200


# --- Concurrence et rollback


@pytest.fixture
def many_sessions() -> Any:
    """Une connexion PostgreSQL par session : la concurrence n'est pas bridée par le pool."""
    engine = create_engine(str(get_settings().database_url), poolclass=NullPool)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()


def _race(workers: int, run: Callable[[int], None]) -> Counter[str]:
    barrier = threading.Barrier(workers)
    results: list[str] = []

    def target(index: int) -> None:
        barrier.wait()
        try:
            run(index)
        except DossierQuotaError:
            results.append("refus")
        except Exception as exc:  # signalé par l'assertion du test
            results.append(repr(exc))
        else:
            results.append("ok")

    threads = [threading.Thread(target=target, args=(i,)) for i in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)
    return Counter(results)


def test_24_creations_concurrentes_ne_depassent_jamais_le_plafond(
    platform: Platform,
    firm: Firm,
    db: Session,
    mode: SetMode,
    many_sessions: "sessionmaker[Session]",
) -> None:
    mode("enforce")
    scope = platform.open("firm", firm.id, 5)

    def create(index: int) -> None:
        with many_sessions() as session:
            organization.create_company(
                session,
                session.get_one(User, firm.admin.id),
                CompanyData(legal_name=f"Course {index}", legal_form="SARL"),
                firm_id=uuid.UUID(firm.id),
                first_fiscal_year=None,
                ctx=RequestContext(),
            )

    assert _race(24, create) == {"ok": 5, "refus": 19}
    assert _firm_companies(db, firm.id) == 5
    assert platform.scope(scope["id"])["scope"]["dossiers"]["used"] == 5
    assert Counter(platform.actions(scope["id"])) == {
        "opened": 1,
        "dossier_attached": 5,
        "quota_refused": 19,
    }


def test_creations_et_reactivations_concurrentes(
    platform: Platform,
    firm: Firm,
    mode: SetMode,
    many_sessions: "sessionmaker[Session]",
) -> None:
    """Deux chemins différents vers la même place : mêmes verrous, pas d'interblocage."""
    scope = platform.open("firm", firm.id, 3)
    archived = [firm.new() for _ in range(6)]
    for company_id in archived:
        assert firm.switch(company_id, "archive").status_code == 200
    mode("enforce")

    def run(index: int) -> None:
        with many_sessions() as session:
            if index < len(archived):
                reactivate_company(
                    session,
                    company_id=archived[index],
                    actor_id=firm.admin.id,
                    reason=REASON,
                    ip_address=None,
                )
            else:
                organization.create_company(
                    session,
                    session.get_one(User, firm.admin.id),
                    CompanyData(legal_name=f"Mixte {index}", legal_form="SARL"),
                    firm_id=uuid.UUID(firm.id),
                    first_fiscal_year=None,
                    ctx=RequestContext(),
                )

    assert _race(12, run) == {"ok": 3, "refus": 9}
    assert platform.scope(scope["id"])["scope"]["dossiers"]["used"] == 3


def test_echec_apres_controle_ne_consomme_rien(
    platform: Platform,
    firm: Firm,
    db: Session,
    mode: SetMode,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mode("enforce")
    scope = platform.open("firm", firm.id, 1)

    def boom(*_: object, **__: object) -> None:
        raise RuntimeError("panne simulée")

    with monkeypatch.context() as patch:
        patch.setattr("kora.accounting.setup.initialize_company", boom)
        with pytest.raises(RuntimeError, match="panne simulée"):
            firm.create()
    assert _firm_companies(db, firm.id) == 0
    assert platform.actions(scope["id"]) == ["opened"]
    firm.new()  # la place est toujours libre


# --- Rattachement


def test_rattachement_explicite_et_exclusif(
    platform: Platform, client: TestClient, make_company: MakeCompany, mode: SetMode
) -> None:
    mode("enforce")
    holder, other = make_company(), make_company()
    scope = platform.open("company", holder.id, 1)
    assert platform.scope(scope["id"])["attached"] == []  # rien n'est rattaché d'office
    candidates = client.get(f"{SCOPES}/{scope['id']}/candidates", headers=platform.headers).json()
    assert candidates[0]["id"] == str(holder.id)
    assert platform.attach(scope["id"], holder.id).status_code == 201

    refused = platform.attach(scope["id"], other.id)
    assert (refused.status_code, refused.json()["code"]) == (409, "quota_dossiers")
    rival = platform.open("company", other.id, 5)
    duplicate = platform.attach(rival["id"], holder.id)
    assert (duplicate.status_code, duplicate.json()["code"]) == (409, "conflit")

    detached = client.post(
        f"{SCOPES}/{scope['id']}/dossiers/{holder.id}/detachment",
        headers=platform.headers,
        json={"reason": REASON},
    )
    assert detached.status_code == 200
    assert detached.json()["dossiers"]["used"] == 0
    assert platform.attach(rival["id"], holder.id).status_code == 201
    assert platform.actions(scope["id"]) == [
        "opened",
        "dossier_attached",
        "quota_refused",
        "dossier_detached",
    ]


def test_un_cabinet_ne_recoit_que_ses_dossiers(
    platform: Platform, firm: Firm, make_company: MakeCompany
) -> None:
    before = firm.new()  # créé avant l'abonnement : non rattaché, donc non compté
    foreign = make_company()
    scope = platform.open("firm", firm.id, 5)
    assert platform.scope(scope["id"])["scope"]["dossiers"]["used"] == 0
    assert platform.attach(scope["id"], foreign.id).status_code == 422
    assert platform.attach(scope["id"], before).status_code == 201


def test_un_seul_rattachement_actif_impose_par_la_base(
    platform: Platform, make_company: MakeCompany, db: Session
) -> None:
    company = make_company()
    scope = platform.open("company", company.id, None)
    assert platform.attach(scope["id"], company.id).status_code == 201
    db.add(
        CommercialScopeAttachment(
            subscription_id=uuid.UUID(scope["id"]),
            company_id=company.id,
            attached_by_user_id=platform.admin.id,
        )
    )
    with pytest.raises(Exception, match="uq_commercial_scope_attachments_active_company"):
        db.flush()


def test_rattacher_un_archive_ne_consomme_rien(
    platform: Platform, client: TestClient, make_company: MakeCompany, mode: SetMode
) -> None:
    mode("enforce")
    company = make_company()
    url = f"/api/v1/companies/{company.id}"
    body = {"reason": REASON}
    assert client.post(f"{url}/archive", headers=company.headers, json=body).status_code == 200
    scope = platform.open("company", company.id, 0)
    assert platform.attach(scope["id"], company.id).status_code == 201
    assert platform.scope(scope["id"])["scope"]["dossiers"]["used"] == 0
    refused = client.post(f"{url}/reactivation", headers=company.headers, json=body)
    assert (refused.status_code, refused.json()["code"]) == (409, "quota_dossiers")


# --- Offre, dates


def _change_offer(platform: Platform, scope: dict[str, Any], code: str) -> Any:
    return platform.client.put(
        f"{SCOPES}/{scope['id']}/offer",
        headers=platform.headers,
        json={
            "offer_code": code,
            "offer_version": 1,
            "expected_offer_code": scope["offer_code"],
            "expected_offer_version": scope["offer_version"],
            "reason": REASON,
        },
    )


def test_changement_d_offre_permis_avec_alerte_puis_opposable(
    platform: Platform, firm: Firm, mode: SetMode
) -> None:
    mode("enforce")
    scope = platform.open("firm", firm.id, 3)
    companies = [firm.new() for _ in range(3)]
    lowered = _change_offer(platform, scope, platform.offer(1))
    assert lowered.status_code == 200, lowered.text
    assert lowered.json()["dossiers"] == {"used": 3, "limit": 1, "remaining": 0, "exceeded": True}
    assert len(platform.scope(scope["id"])["attached"]) == len(companies)
    assert firm.create().status_code == 409

    stale = _change_offer(platform, scope, platform.offer(9))  # état attendu périmé
    assert stale.status_code == 409
    raised = _change_offer(platform, lowered.json(), platform.offer(4))
    assert raised.json()["dossiers"]["exceeded"] is False
    firm.new()
    assert firm.create().status_code == 409


def test_periodes_du_meme_titulaire_sans_chevauchement(platform: Platform, firm: Firm) -> None:
    today = utcnow().date()
    scope = platform.open("firm", firm.id, 3)

    def open_from(start: int) -> Any:
        return platform.client.post(
            SCOPES,
            headers=platform.headers,
            json={
                "kind": "firm",
                "holder_id": firm.id,
                "offer_code": scope["offer_code"],
                "offer_version": 1,
                "starts_on": (today + timedelta(days=start)).isoformat(),
                "ends_on": (today + timedelta(days=90)).isoformat(),
                "reason": REASON,
            },
        )

    assert open_from(29).status_code == 409
    following = open_from(30)
    assert following.status_code == 201
    assert following.json()["status"] == "scheduled"
    overlapping = platform.client.put(
        f"{SCOPES}/{scope['id']}/end-date",
        headers=platform.headers,
        json={"ends_on": (today + timedelta(days=31)).isoformat(), "reason": REASON},
    )
    assert overlapping.status_code == 409
    shortened = platform.client.put(
        f"{SCOPES}/{scope['id']}/end-date",
        headers=platform.headers,
        json={"ends_on": (today + timedelta(days=10)).isoformat(), "reason": REASON},
    )
    assert shortened.status_code == 200
    assert platform.actions(scope["id"]) == ["opened", "end_date_changed"]


# --- Droits et confidentialité


def _platform_routes() -> list[tuple[str, str]]:
    return [
        (method, "/api/v1" + route.path)
        for route in commercial_scopes.router.routes
        if isinstance(route, APIRoute) and route.path.startswith("/platform/")
        for method in sorted(route.methods or ())
    ]


@pytest.mark.parametrize(("method", "path"), _platform_routes())
def test_routes_plateforme_refusees_aux_autres(
    client: TestClient, make_company: MakeCompany, method: str, path: str
) -> None:
    company = make_company()
    today = utcnow().date()
    url = re.sub(r"\{\w+\}", lambda _: str(uuid.uuid4()), path)
    bodies: dict[str, dict[str, object]] = {
        "offer": {
            "offer_code": "a",
            "offer_version": 1,
            "expected_offer_code": "b",
            "expected_offer_version": 1,
        },
        "end-date": {"ends_on": today.isoformat()},
        "dossiers": {"company_id": str(company.id)},
        "commercial-scopes": {
            "kind": "company",
            "holder_id": str(company.id),
            "offer_code": "a",
            "offer_version": 1,
            "starts_on": today.isoformat(),
            "ends_on": (today + timedelta(days=1)).isoformat(),
        },
    }
    body = (
        None
        if method == "GET"
        else {"reason": REASON, **bodies.get(path.rsplit("/", maxsplit=1)[-1], {})}
    )
    if method == "POST" and path.endswith("/commercial-offers"):
        # Corps valide et sans motif (champ inconnu refusé) : le refus vient bien du droit.
        body = {"code": "c03-refus", "version": 1, "modules": ["accounting"]}
    params = {"kind": "firm"} if path.endswith("holders") else None
    assert client.request(method, url, json=body, params=params).status_code == 401
    response = client.request(method, url, headers=company.headers, json=body, params=params)
    assert response.status_code == 403, response.text


def test_consommation_visible_du_seul_administrateur_du_titulaire(
    platform: Platform, firm: Firm, client: TestClient, make_user: MakeUser
) -> None:
    platform.open("firm", firm.id, 1)
    company_id = firm.new()
    firm.new()
    url = f"/api/v1/companies/{company_id}/commercial-usage"

    seen = client.get(url, headers=firm.headers).json()
    assert seen["mode"] == "observe"
    assert seen["scope"]["dossiers"] == {"used": 2, "limit": 1, "remaining": 0, "exceeded": True}
    own = client.get(f"/api/v1/firms/{firm.id}/commercial-usage", headers=firm.headers).json()
    assert own["scope"]["dossiers"] == seen["scope"]["dossiers"]

    # Le dirigeant du dossier client ne voit pas les chiffres du cabinet.
    director, accountant, outsider = make_user(), make_user(), make_user()
    for user, role in ((director, "PME_DIRIGEANT"), (accountant, "PME_COMPTABLE")):
        added = client.post(
            f"/api/v1/companies/{company_id}/members",
            headers=firm.headers,
            json={"email": user.email, "role": role},
        )
        assert added.status_code == 201
    masked = client.get(url, headers=director.headers(client)).json()
    assert masked["scope"]["kind"] == "firm"
    assert masked["scope"]["dossiers"] is None
    assert masked["scope"]["collaborators"] is None
    assert client.get(url, headers=accountant.headers(client)).status_code == 403
    assert client.get(url, headers=outsider.headers(client)).status_code == 404
    firm_url = f"/api/v1/firms/{firm.id}/commercial-usage"
    assert client.get(firm_url, headers=director.headers(client)).status_code == 404


def test_consommation_sans_perimetre_garde_la_licence_par_dossier(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = make_company()
    usage = client.get(
        f"/api/v1/companies/{company.id}/commercial-usage", headers=company.headers
    ).json()
    assert usage["licensed"] is False
    assert usage["scope"] is None
    assert usage["collaborators"]["used"] == 1


def test_historique_et_rattachements_ineffacables_par_l_application(
    platform: Platform, firm: Firm, db: Session, owner_engine: Engine
) -> None:
    scope = platform.open("firm", firm.id, 1)
    statements = (
        "DELETE FROM commercial_scope_events",
        "UPDATE commercial_scope_events SET reason = 'x'",
        "DELETE FROM commercial_scope_attachments",
        "DELETE FROM commercial_scope_subscriptions",
        "UPDATE commercial_scope_subscriptions SET starts_on = starts_on - 1",
    )
    for statement in statements:
        with pytest.raises(ProgrammingError, match="permission denied"):
            db.execute(text(statement))
        db.rollback()
    with Session(owner_engine) as owner:
        event = owner.scalars(
            select(CommercialScopeEvent).where(
                CommercialScopeEvent.subscription_id == uuid.UUID(scope["id"])
            )
        ).one()
        assert (event.actor_user_id, event.reason) == (platform.admin.id, REASON)
