"""Aides des tests P05-C : offres publiées, administrateur plateforme, périmètres."""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.models.common import utcnow
from kora.models.identity import User
from kora.tenancy.modules import Module
from kora.tenancy.offer_publication import publish_offer
from kora.tenancy.offers import OfferVersion
from kora.tenancy.quota_policy import QuotaPolicy
from tests.conftest import UserFixture

SCOPES = "/api/v1/platform/commercial-scopes"
REASON = "Contrat signé"


@dataclass
class Platform:
    client: TestClient
    db: Session
    admin: UserFixture
    headers: dict[str, str]

    def offer(self, dossiers: int | None, collaborators: int | None = None) -> str:
        code = f"p05c-{uuid.uuid4().hex}"
        bind_tenant(self.db, None)
        publish_offer(
            self.db,
            actor_id=self.admin.id,
            offer=OfferVersion(
                code=code,
                version=1,
                modules=frozenset({Module.ACCOUNTING}),
                quotas=QuotaPolicy(active_dossiers=dossiers, collaborators=collaborators),
            ),
        )
        self.db.commit()
        return code

    def open(
        self, kind: str, holder_id: uuid.UUID | str, dossiers: int | None, **dates: str
    ) -> dict[str, Any]:
        today = utcnow().date()
        response = self.client.post(
            SCOPES,
            headers=self.headers,
            json={
                "kind": kind,
                "holder_id": str(holder_id),
                "offer_code": self.offer(dossiers),
                "offer_version": 1,
                "starts_on": (today - timedelta(days=1)).isoformat(),
                "ends_on": (today + timedelta(days=30)).isoformat(),
                "reason": REASON,
                **dates,
            },
        )
        assert response.status_code == 201, response.text
        body: dict[str, Any] = response.json()
        return body

    def attach(self, scope_id: str, company_id: uuid.UUID) -> Any:
        return self.client.post(
            f"{SCOPES}/{scope_id}/dossiers",
            headers=self.headers,
            json={"company_id": str(company_id), "reason": REASON},
        )

    def scope(self, scope_id: str) -> dict[str, Any]:
        response = self.client.get(f"{SCOPES}/{scope_id}", headers=self.headers)
        assert response.status_code == 200, response.text
        body: dict[str, Any] = response.json()
        return body

    def actions(self, scope_id: str) -> list[str]:
        """Historique, du plus ancien au plus récent."""
        response = self.client.get(f"{SCOPES}/{scope_id}/events", headers=self.headers)
        assert response.status_code == 200, response.text
        return [event["action"] for event in reversed(response.json()["items"])]


def make_platform(client: TestClient, db: Session, admin: UserFixture) -> Platform:
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    return Platform(client, db, admin, admin.headers(client))
