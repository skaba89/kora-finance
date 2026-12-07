"""V11b : droits des offres et licences, côté serveur, sur PostgreSQL.

Règle existante (kora.tenancy.licenses) : une licence est un cycle commercial pur,
sans effet sur les permissions ni sur les données. Les droits fonctionnels ne
viennent que des modules configurés explicitement (service audité plateforme).
Ces tests qualifient cette séparation : expiration et suspension ne retirent ni
n'accordent rien en silence ; une « rétrogradation » (module désactivé) refuse les
routes en 403 sans perte de données ; aucun dossier n'hérite des droits d'un autre ;
un client ne peut pas modifier ses propres modules ni lire ses licences.
"""

import uuid
from collections.abc import Callable
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.models.analytics import AnalyticCenter
from kora.models.identity import User
from kora.models.licenses import CommercialLicensePeriod
from kora.models.offers import CommercialOfferVersion
from tests.conftest import CompanyFixture, UserFixture

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]


def _admin(client: TestClient, db: Session, make_user: MakeUser) -> dict[str, str]:
    admin = make_user()
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    return admin.headers(client)


def _capabilities(client: TestClient, company: CompanyFixture) -> dict[str, str]:
    response = client.get(
        f"/api/v1/companies/{company.id}/module-capabilities", headers=company.headers
    )
    assert response.status_code == 200, response.text
    return {row["module"]: row["configured_status"] for row in response.json()}


def _license(
    owner_engine: Engine,
    company: CompanyFixture,
    *,
    starts_on: date,
    ends_on: date,
    suspended: bool = False,
) -> str:
    code = f"test-{uuid.uuid4().hex}"
    with Session(owner_engine) as owner:
        bind_tenant(owner, company.id)
        owner.add(CommercialOfferVersion(code=code, version=1, modules=["sales"]))
        owner.flush()
        owner.add(
            CommercialLicensePeriod(
                tenant_id=company.id,
                offer_code=code,
                offer_version=1,
                kind="paid",
                starts_on=starts_on,
                ends_on=ends_on,
                suspended=suspended,
            )
        )
        owner.commit()
    return code


def test_licence_expiree_ou_suspendue_sans_effet_silencieux_sur_les_droits(
    client: TestClient,
    db: Session,
    owner_engine: Engine,
    make_company: MakeCompany,
    make_user: MakeUser,
) -> None:
    reference, expired, suspended = make_company(), make_company(), make_company()
    _license(owner_engine, expired, starts_on=date(2025, 1, 1), ends_on=date(2025, 2, 1))
    _license(
        owner_engine,
        suspended,
        starts_on=date(2026, 1, 1),
        ends_on=date(2027, 1, 1),
        suspended=True,
    )
    headers = _admin(client, db, make_user)
    as_of = {"as_of": "2026-06-15"}
    statuses = {
        company.id: [
            row["status"]
            for row in client.get(
                f"/api/v1/platform/module-clients/{company.id}/licenses",
                headers=headers,
                params=as_of,
            ).json()
        ]
        for company in (reference, expired, suspended)
    }
    assert statuses == {reference.id: [], expired.id: ["expired"], suspended.id: ["suspended"]}

    # Mêmes modules que le dossier sans licence : aucune coupure ni ouverture implicite.
    baseline = _capabilities(client, reference)
    assert _capabilities(client, expired) == baseline
    assert _capabilities(client, suspended) == baseline
    for company in (expired, suspended):
        years = client.get(f"/api/v1/companies/{company.id}/fiscal-years", headers=company.headers)
        assert years.status_code == 200, years.text
        assert len(years.json()) == 1
        # Module optionnel non activé : toujours refusé malgré la licence.
        denied = client.get(
            f"/api/v1/companies/{company.id}/analytics/centers", headers=company.headers
        )
        assert denied.status_code == 403


def test_retrogradation_module_refuse_en_403_sans_perte_de_donnees(
    client: TestClient,
    db: Session,
    make_company: MakeCompany,
    make_user: MakeUser,
) -> None:
    company, neighbour = make_company(), make_company()
    headers = _admin(client, db, make_user)
    config = f"/api/v1/platform/module-clients/{company.id}/modules/analytics"
    base = f"/api/v1/companies/{company.id}/analytics"
    enabled = client.put(config, headers=headers, json={"enabled": True, "expected_revision": 0})
    assert enabled.status_code == 200, enabled.text
    created = client.post(
        f"{base}/centers", headers=company.headers, json={"code": "ATL", "label": "Atelier"}
    )
    assert created.status_code == 201, created.text
    center_id = created.json()["id"]
    # L'activation d'un dossier n'ouvre rien chez un autre.
    assert _capabilities(client, neighbour)["analytics"] == "disabled"
    assert (
        client.get(
            f"/api/v1/companies/{neighbour.id}/analytics/centers", headers=neighbour.headers
        ).status_code
        == 403
    )

    disabled = client.put(config, headers=headers, json={"enabled": False, "expected_revision": 1})
    assert disabled.status_code == 200, disabled.text
    assert _capabilities(client, company)["analytics"] == "disabled"
    year = client.get(f"/api/v1/companies/{company.id}/fiscal-years", headers=company.headers)
    year_id = year.json()[0]["id"]
    line = uuid.uuid4()
    for method, path, payload in (
        ("GET", "/centers", None),
        ("POST", "/centers", {"code": "BTQ", "label": "Boutique"}),
        ("GET", f"/totals?fiscal_year_id={year_id}", None),
        ("GET", f"/lines?fiscal_year_id={year_id}", None),
        ("GET", f"/lines/{line}/allocation", None),
        ("POST", f"/lines/{line}/allocation", {"weights": [{"center_id": center_id, "weight": 1}]}),
    ):
        denied = client.request(method, f"{base}{path}", headers=company.headers, json=payload)
        assert denied.status_code == 403, (method, path, denied.text)

    # Données conservées, puis de nouveau visibles après réactivation explicite.
    bind_tenant(db, company.id)
    kept = db.scalars(select(AnalyticCenter).where(AnalyticCenter.tenant_id == company.id)).all()
    assert [str(row.id) for row in kept] == [center_id]
    db.rollback()
    bind_tenant(db, None)
    again = client.put(config, headers=headers, json={"enabled": True, "expected_revision": 2})
    assert again.status_code == 200, again.text
    listed = client.get(f"{base}/centers", headers=company.headers)
    assert [row["id"] for row in listed.json()["items"]] == [center_id]


def test_client_ne_peut_ni_activer_ses_modules_ni_lire_ses_licences(
    client: TestClient,
    owner_engine: Engine,
    make_company: MakeCompany,
) -> None:
    company, other = make_company(), make_company()
    _license(owner_engine, company, starts_on=date(2026, 1, 1), ends_on=date(2027, 1, 1))
    clients = "/api/v1/platform/module-clients"
    for headers in (company.headers, other.headers):
        for method, path, payload in (
            ("PUT", f"/{company.id}/modules/analytics", {"enabled": True, "expected_revision": 0}),
            ("PUT", f"/{company.id}/modules/assets", {"enabled": True, "expected_revision": 0}),
            (
                "PUT",
                f"/{company.id}/modules",
                {"selected": ["analytics"], "expected_revisions": {}},
            ),
            ("GET", f"/{company.id}/modules", None),
            ("GET", f"/{company.id}/licenses?as_of=2026-06-15", None),
            ("GET", "", None),
        ):
            response = client.request(method, f"{clients}{path}", headers=headers, json=payload)
            assert response.status_code == 403, (method, path, response.text)
    # Rien n'a changé : modules optionnels toujours refusés, y compris les immobilisations.
    assert _capabilities(client, company)["analytics"] == "disabled"
    assert _capabilities(client, company)["assets"] == "disabled"
    assert (
        client.get(
            f"/api/v1/companies/{company.id}/fixed-assets/summary", headers=company.headers
        ).status_code
        == 403
    )
    # Un dossier ne lit pas les capacités d'un autre.
    assert (
        client.get(
            f"/api/v1/companies/{company.id}/module-capabilities", headers=other.headers
        ).status_code
        == 404
    )
