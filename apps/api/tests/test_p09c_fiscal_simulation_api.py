"""P09-C : routes de simulation fiscale en lecture seule."""

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from kora.api.v1.fiscal import DISCLAIMER
from tests.conftest import CompanyFixture, UserFixture

ON = "2026-12-01"
MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]


def test_catalogue_regles_simulation_et_statuts(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = make_company()
    response = client.get(
        f"/api/v1/companies/{company.id}/fiscal/rules",
        params={"on": ON},
        headers=company.headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "simulation"
    assert body["disclaimer"] == DISCLAIMER
    # Le disclaimer dit « ne sont pas certifiés » : on refuse toute affirmation positive.
    assert "ne sont pas certifiés" in body["disclaimer"].lower()
    assert "calcul certifié" not in body["disclaimer"].lower()
    codes = {rule["code"] for rule in body["rules"]}
    assert "TVA_TAUX_NORMAL" in codes
    assert "CNSS_SALARIE" in codes
    assert "CNSS_BRANCHES" in codes
    by_code = {rule["code"]: rule for rule in body["rules"]}
    assert by_code["TVA_TAUX_NORMAL"]["status"] == "sourced_official"
    assert by_code["TVA_TAUX_NORMAL"]["usable_in_simulation"] is True
    assert by_code["TVA_TAUX_NORMAL"]["reviewed_for_emission"] is False
    assert by_code["CNSS_SALARIE"]["status"] == "sourced_secondary"
    assert by_code["CNSS_BRANCHES"]["status"] == "unverified"
    assert by_code["CNSS_BRANCHES"]["usable_in_simulation"] is False
    assert by_code["TVA_TAUX_NORMAL"]["effective_from"] == "2026-01-01"
    assert by_code["TVA_TAUX_NORMAL"]["sources"][0]["url"]


def test_date_anterieure_refusee(client: TestClient, make_company: MakeCompany) -> None:
    company = make_company()
    response = client.get(
        f"/api/v1/companies/{company.id}/fiscal/simulate/vat",
        params={"base": 1_000_000, "on": "2025-12-31"},
        headers=company.headers,
    )
    assert response.status_code == 422
    assert response.json()["code"] == "regle_metier"


def test_simulation_bulletin_sans_ecriture(
    client: TestClient, make_company: MakeCompany, owner_engine: Engine
) -> None:
    company = make_company()
    with owner_engine.connect() as conn:
        before_audit = conn.execute(text("SELECT COUNT(*) FROM audit_events")).scalar_one()
        before_entries = conn.execute(text("SELECT COUNT(*) FROM journal_entries")).scalar_one()
    response = client.get(
        f"/api/v1/companies/{company.id}/fiscal/simulate/payslip",
        params={"gross": 2_000_000, "on": ON},
        headers=company.headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "simulation"
    assert body["simulation"] is True
    assert body["disclaimer"] == DISCLAIMER
    assert body["gross"] == "2000000"
    assert body["cnss_employee"] == "100000"
    assert body["rts"] == "45000"
    assert body["net"] == "1855000"
    assert body["employer_cost"] == "2480000"
    assert {ref["code"] for ref in body["rules_used"]} >= {
        "CNSS_SALARIE",
        "RTS_BAREME",
        "VF_TAUX",
    }
    with owner_engine.connect() as conn:
        after_audit = conn.execute(text("SELECT COUNT(*) FROM audit_events")).scalar_one()
        after_entries = conn.execute(text("SELECT COUNT(*) FROM journal_entries")).scalar_one()
    assert after_audit == before_audit
    assert after_entries == before_entries


def test_simulations_tva_is_imf(client: TestClient, make_company: MakeCompany) -> None:
    company = make_company()
    vat = client.get(
        f"/api/v1/companies/{company.id}/fiscal/simulate/vat",
        params={"base": 1_000_000, "on": ON},
        headers=company.headers,
    )
    assert vat.status_code == 200
    assert vat.json()["result"] == "180000"
    assert vat.json()["simulation"] is True
    assert vat.json()["rule_status"] == "sourced_official"

    zero = client.get(
        f"/api/v1/companies/{company.id}/fiscal/simulate/vat",
        params={"base": 1_000_000, "on": ON, "zero_rated": True},
        headers=company.headers,
    )
    assert zero.json()["result"] == "0"

    is_ = client.get(
        f"/api/v1/companies/{company.id}/fiscal/simulate/corporate-tax",
        params={
            "profit": 10_000_000,
            "category": "IS_TAUX_AUTRES",
            "on": ON,
        },
        headers=company.headers,
    )
    assert is_.status_code == 200
    assert is_.json()["result"] == "2500000"

    imf = client.get(
        f"/api/v1/companies/{company.id}/fiscal/simulate/minimum-tax",
        params={"prior_turnover": 3_000_000_000, "size": "moyenne", "on": ON},
        headers=company.headers,
    )
    assert imf.status_code == 200
    # 0,5 % × 3 000 000 000 = 15 000 000, borné [10M ; 100M]
    assert imf.json()["result"] == "15000000"


def test_acces_refuse_hors_dossier(
    client: TestClient, make_company: MakeCompany, make_user: MakeUser
) -> None:
    company = make_company()
    ok = client.get(
        f"/api/v1/companies/{company.id}/fiscal/rules",
        params={"on": ON},
        headers=company.headers,
    )
    assert ok.status_code == 200

    stranger = make_user()
    denied = client.get(
        f"/api/v1/companies/{company.id}/fiscal/rules",
        params={"on": ON},
        headers=stranger.headers(client),
    )
    assert denied.status_code == 404


SIMULATIONS: tuple[tuple[str, dict[str, str | int]], ...] = (
    ("payslip", {"gross": 1_000_000}),
    ("vat", {"base": 1_000_000}),
    ("corporate-tax", {"profit": 1_000_000, "category": "IS_TAUX_AUTRES"}),
    ("minimum-tax", {"prior_turnover": 1_000_000, "size": "moyenne"}),
)


def test_simulation_refusee_pour_un_dossier_hors_gnf(
    client: TestClient, make_company: MakeCompany
) -> None:
    """Les seuils et montants du registre sont en GNF : aucune application silencieuse
    à un dossier tenu dans une autre devise, et aucune conversion implicite."""
    company = make_company(currency="XOF")
    for route, params in SIMULATIONS:
        response = client.get(
            f"/api/v1/companies/{company.id}/fiscal/simulate/{route}",
            params={**params, "on": ON},
            headers=company.headers,
        )
        assert response.status_code == 422, (route, response.text)
        assert response.json()["code"] == "regle_metier"
        assert "GNF" in response.json()["detail"]
        assert "XOF" in response.json()["detail"]
    # Le catalogue des règles reste consultable : il ne calcule rien.
    rules = client.get(
        f"/api/v1/companies/{company.id}/fiscal/rules",
        params={"on": ON},
        headers=company.headers,
    )
    assert rules.status_code == 200


def test_simulation_acceptee_pour_un_dossier_gnf(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = make_company(currency="GNF")
    for route, params in SIMULATIONS:
        response = client.get(
            f"/api/v1/companies/{company.id}/fiscal/simulate/{route}",
            params={**params, "on": ON},
            headers=company.headers,
        )
        assert response.status_code == 200, (route, response.text)


def test_montant_au_dela_de_2_53_conserve_exactement(
    client: TestClient, make_company: MakeCompany
) -> None:
    """2^53 + 1 n'est pas représentable en flottant IEEE 754 : l'API doit le restituer
    à l'unité près (chaîne), et la TVA doit être calculée sur la valeur exacte."""
    company = make_company()
    base = 2**53 + 1
    response = client.get(
        f"/api/v1/companies/{company.id}/fiscal/simulate/vat",
        params={"base": base, "on": ON},
        headers=company.headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["input_amount"] == str(base)
    assert isinstance(body["result"], str)


def test_montant_au_dela_du_plafond_refuse(client: TestClient, make_company: MakeCompany) -> None:
    company = make_company()
    for value in (10**17 + 1, -1):
        response = client.get(
            f"/api/v1/companies/{company.id}/fiscal/simulate/vat",
            params={"base": value, "on": ON},
            headers=company.headers,
        )
        assert response.status_code == 422, (value, response.text)
