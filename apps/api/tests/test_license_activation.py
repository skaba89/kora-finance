"""Activation essai → payé : autorisation plateforme, transitions et audit."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from kora.audit.service import verify_chain
from kora.core.errors import BusinessRuleError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.identity import User
from kora.models.licenses import CommercialLicensePeriod
from kora.models.offers import CommercialOfferVersion
from kora.tenancy.license_activation import activate_license
from tests.conftest import CompanyFixture, UserFixture


def _seed_license(
    owner_engine: Engine,
    company_id: uuid.UUID,
    *,
    kind: str = "trial",
    suspended: bool = False,
    starts_on: date = date(2027, 1, 1),
    ends_on: date = date(2028, 1, 1),
) -> uuid.UUID:
    identifier = uuid.uuid4()
    code = f"test-{uuid.uuid4().hex}"
    with Session(owner_engine) as owner:
        bind_tenant(owner, company_id)
        owner.add(CommercialOfferVersion(code=code, version=1, modules=["sales"]))
        owner.flush()
        owner.add(
            CommercialLicensePeriod(
                id=identifier,
                tenant_id=company_id,
                offer_code=code,
                offer_version=1,
                kind=kind,
                starts_on=starts_on,
                ends_on=ends_on,
                suspended=suspended,
            )
        )
        owner.commit()
    return identifier


@dataclass(frozen=True)
class _AuditRow:
    """Copie des attributs lus avant rollback : les objets ORM expirés ne
    se rafraîchissent plus une fois le contexte tenant restitué (RLS)."""

    action: str
    tenant_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    payload: dict[str, object]


def _activated_events(db: Session, tenant_id: uuid.UUID, license_id: uuid.UUID) -> list[_AuditRow]:
    # La RLS est fermée : les événements de la chaîne du dossier ne sont
    # visibles qu'en contexte de ce dossier (jamais en contexte plateforme).
    bind_tenant(db, tenant_id)
    events = db.scalars(
        select(AuditEvent).where(
            AuditEvent.action == "commercial.license_activated",
            AuditEvent.entity_id == str(license_id),
        )
    ).all()
    rows = [
        _AuditRow(
            action=event.action,
            tenant_id=event.tenant_id,
            actor_user_id=event.actor_user_id,
            payload=dict(event.payload),
        )
        for event in events
    ]
    db.rollback()
    return rows


def test_activation_service_autorisation_idempotence_et_audit(
    db: Session,
    owner_engine: Engine,
    make_company: Callable[..., CompanyFixture],
    make_user: Callable[..., UserFixture],
) -> None:
    company = make_company()
    trial = _seed_license(owner_engine, company.id, kind="trial")
    # La contrainte d'exclusion interdit deux périodes chevauchantes d'un même
    # dossier : la période déjà payée vit sur une année ultérieure.
    paid = _seed_license(
        owner_engine, company.id, kind="paid", starts_on=date(2029, 1, 1), ends_on=date(2030, 1, 1)
    )
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()

    # RBAC : un simple dirigeant de dossier n'est pas un admin plateforme.
    with pytest.raises(ForbiddenError):
        activate_license(
            db,
            actor_id=company.owner.id,
            company_id=company.id,
            license_id=trial,
            reason="Conversion après démo",
        )
    db.rollback()
    # IDOR : licence d'un autre dossier ou licence inconnue.
    with pytest.raises(NotFoundError):
        activate_license(
            db,
            actor_id=admin.id,
            company_id=company.id,
            license_id=uuid.uuid4(),
            reason="Conversion après démo",
        )
    # bind_tenant mémorise le tenant dans session.info : cet état survit au
    # rollback SQL, il faut restituer explicitement le contexte plateforme.
    bind_tenant(db, None)
    db.rollback()
    # Idempotence : une période déjà payée est un succès sans effet ni audit.
    assert (
        activate_license(
            db,
            actor_id=admin.id,
            company_id=company.id,
            license_id=paid,
            reason="Conversion après démo",
        )
        is False
    )
    db.commit()
    assert _activated_events(db, company.id, paid) == []
    # La lecture d'audit a lié la session au dossier : restituer le contexte
    # plateforme exigé par l'intervention suivante.
    bind_tenant(db, None)

    # Activation de l'essai : un seul événement, dans la chaîne du dossier.
    assert (
        activate_license(
            db,
            actor_id=admin.id,
            company_id=company.id,
            license_id=trial,
            reason="Conversion après démo",
        )
        is True
    )
    db.commit()
    period = db.get_one(CommercialLicensePeriod, trial)
    assert period.kind == "paid"
    # Les dates et l'offre ne bougent jamais : pas de chevauchement créé.
    assert (period.starts_on, period.ends_on) == (date(2027, 1, 1), date(2028, 1, 1))
    events = _activated_events(db, company.id, trial)
    assert len(events) == 1
    assert events[0].payload == {
        "previous_kind": "trial",
        "kind": "paid",
        "reason": "Conversion après démo",
    }
    assert events[0].actor_user_id == admin.id
    assert events[0].tenant_id == company.id  # chaîne du dossier, pas la plateforme
    bind_tenant(db, company.id)
    assert verify_chain(db).ok


def test_activation_refuse_essai_suspendu(
    db: Session,
    owner_engine: Engine,
    make_company: Callable[..., CompanyFixture],
    make_user: Callable[..., UserFixture],
) -> None:
    company = make_company()
    suspended_trial = _seed_license(owner_engine, company.id, kind="trial", suspended=True)
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    with pytest.raises(BusinessRuleError):
        activate_license(
            db,
            actor_id=admin.id,
            company_id=company.id,
            license_id=suspended_trial,
            reason="Conversion après démo",
        )
    bind_tenant(db, company.id)
    db.rollback()
    assert db.get_one(CommercialLicensePeriod, suspended_trial).kind == "trial"
    assert _activated_events(db, company.id, suspended_trial) == []


@pytest.mark.parametrize("reason", ["", "  ab  ", "x" * 501, "motif\x00nul", 12])
def test_activation_exige_motif_valide_avant_acces(db: Session, reason: object) -> None:
    with pytest.raises(BusinessRuleError):
        activate_license(
            db,
            actor_id=uuid.uuid4(),
            company_id=uuid.uuid4(),
            license_id=uuid.uuid4(),
            reason=reason,  # type: ignore[arg-type]
        )


def test_activation_http_rbac_idor_validation_et_transitions(
    client: TestClient,
    db: Session,
    owner_engine: Engine,
    make_company: Callable[..., CompanyFixture],
    make_user: Callable[..., UserFixture],
) -> None:
    company, other = make_company(), make_company()
    trial = _seed_license(owner_engine, company.id, kind="trial")
    other_trial = _seed_license(owner_engine, other.id, kind="trial")
    admin, revoked = make_user(), make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.get_one(User, revoked.id).is_platform_admin = True
    db.commit()
    admin_headers, revoked_headers = admin.headers(client), revoked.headers(client)
    db.get_one(User, revoked.id).is_platform_admin = False
    db.commit()

    def url(client_id: uuid.UUID, lic: uuid.UUID) -> str:
        return f"/api/v1/platform/module-clients/{client_id}/licenses/{lic}/activation"

    body = {"reason": "Conversion après démo"}
    target = url(company.id, trial)
    # Authentification et RBAC : anonyme, propriétaire et admin révoqué refusés.
    assert client.put(target, json=body).status_code == 401
    assert client.put(target, headers=company.headers, json=body).status_code == 403
    assert client.put(target, headers=other.headers, json=body).status_code == 403
    assert client.put(target, headers=revoked_headers, json=body).status_code == 403
    # IDOR : licence d'un autre dossier, dossier inconnu, licence inconnue.
    for client_id, lic in (
        (company.id, other_trial),
        (other.id, trial),
        (uuid.uuid4(), trial),
        (company.id, uuid.uuid4()),
    ):
        response = client.put(url(client_id, lic), headers=admin_headers, json=body)
        assert response.status_code == 404, (client_id, lic)
    # Validation stricte du corps : motif manquant, vide, trop long, champ inconnu.
    for invalid in (
        {},
        {**body, "reason": "  "},
        {**body, "reason": "x" * 501},
        {**body, "kind": "paid"},
    ):
        assert client.put(target, headers=admin_headers, json=invalid).status_code == 422, invalid

    response = client.put(target, headers=admin_headers, json=body)
    assert response.status_code == 200, response.text
    assert response.json() == {"id": str(trial), "kind": "paid", "changed": True}
    # Double envoi : déjà payé → succès sans second changement.
    response = client.put(target, headers=admin_headers, json=body)
    assert response.status_code == 200, response.text
    assert response.json() == {"id": str(trial), "kind": "paid", "changed": False}

    bind_tenant(db, company.id)
    events = db.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.action == "commercial.license_activated",
            AuditEvent.entity_id == str(trial),
        )
        .order_by(AuditEvent.seq)
    ).all()
    assert len(events) == 1
    assert events[0].payload["reason"] == "Conversion après démo"
    assert verify_chain(db).ok
    period = db.get_one(CommercialLicensePeriod, trial)
    assert (period.kind, period.starts_on, period.ends_on) == (
        "paid",
        date(2027, 1, 1),
        date(2028, 1, 1),
    )
