"""C01-B : quota commercial de collaborateurs (observation par défaut, refus en enforce)."""

import threading
import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from dramatiq.brokers.stub import StubBroker
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from kora.auth.service import RequestContext
from kora.core.config import get_settings
from kora.db.session import get_sessionmaker
from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.common import utcnow
from kora.models.identity import CompanyMembership, Invitation, User
from kora.models.licenses import CommercialLicensePeriod
from kora.models.offers import CommercialOfferVersion
from kora.organization.service import TenantLike, add_member
from kora.tenancy.collaborator_quota import CollaboratorQuotaError
from kora.worker.broker import broker
from tests.conftest import CompanyFixture, UserFixture

MakeUser = Callable[..., UserFixture]
MakeCompany = Callable[..., CompanyFixture]


@pytest.fixture
def license_with(owner_engine: Engine) -> Callable[[CompanyFixture, int | None], None]:
    """Période de licence couvrant aujourd'hui, sur une offre au plafond donné."""

    def _license(company: CompanyFixture, collaborators: int | None) -> None:
        code = f"test-{uuid.uuid4().hex}"
        today = utcnow().date()
        with Session(owner_engine) as owner:
            bind_tenant(owner, company.id)
            owner.add(
                CommercialOfferVersion(
                    code=code,
                    version=1,
                    modules=["sales"],
                    active_dossiers=None,
                    collaborators=collaborators,
                )
            )
            owner.flush()
            owner.add(
                CommercialLicensePeriod(
                    tenant_id=company.id,
                    offer_code=code,
                    offer_version=1,
                    kind="paid",
                    starts_on=today - timedelta(days=1),
                    ends_on=today + timedelta(days=30),
                    suspended=False,
                )
            )
            owner.commit()

    return _license


@pytest.fixture
def mode(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    def _set(value: str) -> None:
        monkeypatch.setattr(get_settings(), "commercial_quota_mode", value)

    return _set


@pytest.fixture
def company(make_company: MakeCompany, make_user: MakeUser) -> CompanyFixture:
    return make_company(owner=make_user(verified=True))


def _add(client: TestClient, company: CompanyFixture, email: str) -> Any:
    return client.post(
        f"/api/v1/companies/{company.id}/members",
        headers=company.headers,
        json={"email": email, "role": "PME_COMPTABLE"},
    )


def _members(db: Session, company: CompanyFixture) -> int:
    bind_tenant(db, company.id)
    return int(
        db.scalar(
            select(func.count())
            .select_from(CompanyMembership)
            .where(CompanyMembership.company_id == company.id)
        )
        or 0
    )


def _events(db: Session, company: CompanyFixture, action: str) -> list[AuditEvent]:
    bind_tenant(db, company.id)
    return list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.tenant_id == company.id, AuditEvent.action == action)
            .order_by(AuditEvent.seq)
        )
    )


def test_mode_par_defaut_observation() -> None:
    assert get_settings().commercial_quota_mode == "observe"


def test_limite_exacte_puis_refus_sans_effet_en_enforce(
    client: TestClient,
    *,
    db: Session,
    company: CompanyFixture,
    make_user: MakeUser,
    license_with: Callable[[CompanyFixture, int | None], None],
    mode: Callable[[str], None],
) -> None:
    mode("enforce")
    license_with(company, 2)  # le dirigeant occupe déjà une place
    assert _add(client, company, make_user().email).status_code == 201  # 2 / 2 : exact
    refused = _add(client, company, make_user().email)
    assert refused.status_code == 409, refused.text
    assert refused.json()["code"] == "quota_collaborateurs"
    assert _members(db, company) == 2
    [event] = _events(db, company, "quota.collaborators.refused")
    assert event.payload == {"used": 2, "limit": 2, "mode": "enforce"}


def test_quota_nul_refuse_l_invitation_sans_ligne_ni_email(
    client: TestClient,
    db: Session,
    company: CompanyFixture,
    license_with: Callable[[CompanyFixture, int | None], None],
    mode: Callable[[str], None],
) -> None:
    mode("enforce")
    license_with(company, 0)
    response = _add(client, company, f"nouveau-{uuid.uuid4().hex[:8]}@exemple.gn")
    assert response.status_code == 409
    bind_tenant(db, company.id)
    assert db.scalar(select(func.count()).select_from(Invitation)) == 0
    assert isinstance(broker, StubBroker)
    assert all(queue.qsize() == 0 for queue in broker.queues.values())  # aucun email
    assert len(_events(db, company, "quota.collaborators.refused")) == 1
    assert _events(db, company, "invitation.created") == []


def test_invitations_en_attente_comptees(
    client: TestClient,
    *,
    db: Session,
    company: CompanyFixture,
    make_user: MakeUser,
    license_with: Callable[[CompanyFixture, int | None], None],
    mode: Callable[[str], None],
) -> None:
    mode("enforce")
    license_with(company, 2)
    invited = _add(client, company, f"attente-{uuid.uuid4().hex[:8]}@exemple.gn")
    assert invited.status_code == 201, invited.text
    # 1 membre + 1 invitation en attente = 2 : un compte existant est refusé.
    assert _add(client, company, make_user().email).status_code == 409
    # Une invitation expirée ne compte plus.
    bind_tenant(db, company.id)
    for invitation in db.scalars(select(Invitation).where(Invitation.company_id == company.id)):
        invitation.expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    assert _add(client, company, make_user().email).status_code == 201


def test_illimite_et_sans_licence(
    client: TestClient,
    make_company: MakeCompany,
    make_user: MakeUser,
    license_with: Callable[[CompanyFixture, int | None], None],
    mode: Callable[[str], None],
) -> None:
    mode("enforce")
    unlimited = make_company(owner=make_user(verified=True))
    license_with(unlimited, None)
    unlicensed = make_company(owner=make_user(verified=True))
    for target in (unlimited, unlicensed):
        for _ in range(3):
            assert _add(client, target, make_user().email).status_code == 201


def test_observation_trace_sans_refuser_et_off_ne_trace_rien(
    client: TestClient,
    *,
    db: Session,
    make_company: MakeCompany,
    make_user: MakeUser,
    license_with: Callable[[CompanyFixture, int | None], None],
    mode: Callable[[str], None],
) -> None:
    observed = make_company(owner=make_user(verified=True))
    license_with(observed, 1)
    mode("observe")
    assert _add(client, observed, make_user().email).status_code == 201
    [event] = _events(db, observed, "quota.collaborators.exceeded_observed")
    assert event.payload == {"used": 1, "limit": 1, "mode": "observe"}
    assert _members(db, observed) == 2

    silent = make_company(owner=make_user(verified=True))
    license_with(silent, 1)
    mode("off")
    assert _add(client, silent, make_user().email).status_code == 201
    assert _events(db, silent, "quota.collaborators.exceeded_observed") == []
    assert _events(db, silent, "quota.collaborators.refused") == []


def test_isolation_et_lecture_plateforme(
    client: TestClient,
    *,
    db: Session,
    make_company: MakeCompany,
    make_user: MakeUser,
    license_with: Callable[[CompanyFixture, int | None], None],
    mode: Callable[[str], None],
) -> None:
    mode("enforce")
    full = make_company(owner=make_user(verified=True))
    license_with(full, 1)
    other = make_company(owner=make_user(verified=True))
    assert _add(client, full, make_user().email).status_code == 409
    assert _add(client, other, make_user().email).status_code == 201  # autre dossier intact

    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    headers = admin.headers(client)
    usage = client.get(
        f"/api/v1/platform/module-clients/{full.id}/collaborator-usage", headers=headers
    )
    assert usage.status_code == 200, usage.text
    assert usage.json() == {"used": 1, "limit": 1, "licensed": True, "mode": "enforce"}
    other_usage = client.get(
        f"/api/v1/platform/module-clients/{other.id}/collaborator-usage", headers=headers
    ).json()
    assert other_usage == {"used": 2, "limit": None, "licensed": False, "mode": "enforce"}
    # Un dirigeant de dossier n'accède pas à la lecture plateforme.
    forbidden = client.get(
        f"/api/v1/platform/module-clients/{full.id}/collaborator-usage", headers=full.headers
    )
    assert forbidden.status_code == 403


def test_vingt_ajouts_concurrents_sans_depassement(
    db: Session,
    company: CompanyFixture,
    make_user: MakeUser,
    license_with: Callable[[CompanyFixture, int | None], None],
    mode: Callable[[str], None],
) -> None:
    mode("enforce")
    license_with(company, 5)  # dirigeant + 4 places
    emails = [make_user().email for _ in range(20)]
    outcomes: list[str] = []
    lock = threading.Lock()
    start = threading.Barrier(len(emails))

    def attempt(email: str) -> None:
        session = get_sessionmaker()()
        try:
            bind_tenant(session, company.id)
            start.wait()
            add_member(
                session,
                TenantLike(company.id, company.owner.id),
                email=email,
                role="PME_COMPTABLE",
                ctx=RequestContext(),
            )
            result = "ok"
        except CollaboratorQuotaError:
            session.rollback()
            result = "refused"
        finally:
            session.close()
        with lock:
            outcomes.append(result)

    threads = [threading.Thread(target=attempt, args=(email,)) for email in emails]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(outcomes) == ["ok"] * 4 + ["refused"] * 16
    assert _members(db, company) == 5
    assert len(_events(db, company, "quota.collaborators.refused")) == 16
