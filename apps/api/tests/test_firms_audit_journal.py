"""CAB-2 : création d'un cabinet et ajout d'un membre sont journalisés dans la
chaîne d'audit de la plateforme (tenant_id NULL), sans doublon en cas de conflit."""

import uuid
from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from tests.conftest import UserFixture

MakeUser = Callable[..., UserFixture]


def _platform_events(db: Session, action: str, entity_id: uuid.UUID) -> list[AuditEvent]:
    """Lit les événements de la chaîne plateforme (hors tenant) pour une action et une entité."""
    bind_tenant(db, None)
    events = (
        db.execute(
            select(AuditEvent)
            .where(AuditEvent.action == action, AuditEvent.entity_id == str(entity_id))
            .order_by(AuditEvent.seq)
        )
        .scalars()
        .all()
    )
    db.commit()
    return list(events)


def test_creation_de_cabinet_est_journalisee(
    client: TestClient, db: Session, make_user: MakeUser
) -> None:
    admin = make_user()
    response = client.post(
        "/api/v1/firms", headers=admin.headers(client), json={"name": "Cabinet Barry"}
    )
    assert response.status_code == 201, response.text
    firm_id = uuid.UUID(response.json()["id"])

    events = _platform_events(db, "firm.created", firm_id)
    assert len(events) == 1
    event = events[0]
    assert event.entity_type == "firm"
    assert event.tenant_id is None  # chaîne plateforme : un cabinet n'est pas un tenant
    assert event.actor_user_id == admin.id
    assert event.payload == {"nom": "Cabinet Barry"}


def test_ajout_de_collaborateur_est_journalise(
    client: TestClient, db: Session, make_user: MakeUser
) -> None:
    admin = make_user()
    headers = admin.headers(client)
    firm = client.post("/api/v1/firms", headers=headers, json={"name": "Cabinet Barry"}).json()
    firm_id = uuid.UUID(firm["id"])
    collaborateur = make_user()

    added = client.post(
        f"/api/v1/firms/{firm_id}/members",
        headers=headers,
        json={"email": collaborateur.email, "role": "CABINET_COLLABORATEUR"},
    )
    assert added.status_code == 201, added.text

    events = _platform_events(db, "firm.member_added", firm_id)
    assert len(events) == 1
    event = events[0]
    assert event.entity_type == "firm"
    assert event.tenant_id is None
    assert event.actor_user_id == admin.id
    assert event.payload == {
        "user_id": str(collaborateur.id),
        "role": "CABINET_COLLABORATEUR",
    }

    # Un doublon est refusé (409) et ne produit aucun second événement d'audit.
    duplicate = client.post(
        f"/api/v1/firms/{firm_id}/members",
        headers=headers,
        json={"email": collaborateur.email, "role": "CABINET_COLLABORATEUR"},
    )
    assert duplicate.status_code == 409
    assert len(_platform_events(db, "firm.member_added", firm_id)) == 1
