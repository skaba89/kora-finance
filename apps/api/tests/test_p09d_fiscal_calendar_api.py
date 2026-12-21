"""P09-D : routes HTTP calendrier / préparations / revues — lecture seule."""

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from kora.api.v1.fiscal import PREP_DISCLAIMER
from tests.conftest import CompanyFixture, UserFixture

ON = "2026-12-01"
MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]


def test_calendrier_rts_source_sans_ecriture(
    client: TestClient, make_company: MakeCompany, owner_engine: Engine
) -> None:
    company = make_company()
    with owner_engine.connect() as conn:
        before_audit = conn.execute(text("SELECT COUNT(*) FROM audit_events")).scalar_one()
        before_entries = conn.execute(text("SELECT COUNT(*) FROM journal_entries")).scalar_one()
    response = client.get(
        f"/api/v1/companies/{company.id}/fiscal/calendar",
        params={"year": 2026, "month": 11},
        headers=company.headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "preparation"
    assert body["disclaimer"] == PREP_DISCLAIMER
    assert "ne sont pas certifiés" in body["disclaimer"].lower()
    assert "calcul certifié" not in body["disclaimer"].lower()
    by_code = {o["code"]: o for o in body["obligations"]}
    assert by_code["RTS_VERSEMENT"]["due_date"] == "2026-12-15"
    assert by_code["RTS_VERSEMENT"]["deadline_sourced"] is True
    assert by_code["TVA_RAPPEL"]["due_date"] is None
    assert by_code["TVA_RAPPEL"]["deadline_sourced"] is False
    with owner_engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM audit_events")).scalar_one() == before_audit
        assert (
            conn.execute(text("SELECT COUNT(*) FROM journal_entries")).scalar_one()
            == before_entries
        )


def test_preparations_et_revues_bloquent_emission(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = make_company()
    packs = client.get(
        f"/api/v1/companies/{company.id}/fiscal/preparations",
        params={"on": ON},
        headers=company.headers,
    )
    assert packs.status_code == 200, packs.text
    body = packs.json()
    assert body["mode"] == "preparation"
    assert all(p["emission_blocked"] for p in body["packs"])
    assert all(p["preparation_only"] for p in body["packs"])

    reviews = client.get(
        f"/api/v1/companies/{company.id}/fiscal/rule-reviews",
        params={"on": ON},
        headers=company.headers,
    )
    assert reviews.status_code == 200, reviews.text
    rev = reviews.json()
    assert rev["mode"] == "preparation"
    assert (
        "persistée" in rev["persistence_note"].lower()
        or "persist" in rev["persistence_note"].lower()
    )
    assert all(r["documentary_source_is_not_approval"] for r in rev["reviews"])
    assert all(not r["reviewed_for_emission"] for r in rev["reviews"])


def test_calendrier_autre_dossier_404(
    client: TestClient, make_company: MakeCompany, make_user: MakeUser
) -> None:
    owner = make_company()
    stranger = make_company(owner=make_user(email="etranger-fiscal@example.com"))
    response = client.get(
        f"/api/v1/companies/{stranger.id}/fiscal/calendar",
        params={"year": 2026, "month": 12},
        headers=owner.headers,
    )
    assert response.status_code == 404
