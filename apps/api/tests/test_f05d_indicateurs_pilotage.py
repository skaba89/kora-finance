"""Indicateurs du pilotage : marge commerciale et BFR (F05d).

Recette : la route lit les postes SYSCOHADA des états financiers déjà livrés — marge
commerciale XA = TA - RA - RB, BFR = actif circulant BK - passif circulant DP — sans
regroupement propre au pilotage ; les valeurs sont identiques à celles du bilan et du
compte de résultat. Écritures validées seulement. Affectations à valider par un
expert-comptable guinéen.
"""

from collections.abc import Callable

from fastapi.testclient import TestClient

from tests.conftest import CompanyFixture
from tests.ledger_helpers import Ledger

MakeCompany = Callable[..., CompanyFixture]


def _fy(book: Ledger) -> str:
    years = book.client.get(f"{book.base}/fiscal-years", headers=book.company.headers).json()
    return str(years[0]["id"])


def _indicateurs(book: Ledger, **params: str) -> dict[str, object]:
    response = book.client.get(
        f"{book.base}/financial-statements/indicators",
        headers=book.company.headers,
        params={"fiscal_year_id": _fy(book), **params},
    )
    assert response.status_code == 200, response.text
    body: dict[str, object] = response.json()
    return body


def _postes(book: Ledger) -> dict[str, int]:
    body = book.client.get(
        f"{book.base}/financial-statements",
        headers=book.company.headers,
        params={"fiscal_year_id": _fy(book)},
    ).json()
    postes = {line["code"]: int(line["net"]) for line in body["assets"]}
    postes.update({line["code"]: int(line["amount"]) for line in body["liabilities"]})
    postes.update({line["code"]: int(line["amount"]) for line in body["income_statement"]})
    return postes


def test_marge_et_bfr_egaux_aux_postes_des_etats(
    client: TestClient, make_company: MakeCompany
) -> None:
    book = Ledger(client, make_company())
    book.posted(
        [("521", 5_000_000, 0), ("101", 0, 5_000_000)], journal="AN", entry_date="2026-01-01"
    )
    book.posted(
        [("411", 1_180_000, 0), ("701", 0, 1_000_000), ("4431", 0, 180_000)],
        journal="VT",
        entry_date="2026-02-10",
    )
    book.posted(
        [("601", 600_000, 0), ("4452", 108_000, 0), ("401", 0, 708_000)],
        journal="AC",
        entry_date="2026-02-12",
    )
    # Brouillon : jamais compté.
    brouillon = book.create(
        [("601", 999_000, 0), ("401", 0, 999_000)], journal="AC", entry_date="2026-02-13"
    )
    assert brouillon.status_code == 201, brouillon.text
    body = _indicateurs(book)
    assert body["sales_of_goods"] == "1000000"
    assert body["commercial_margin"] == "400000"  # 1 000 000 - 600 000
    assert body["revenue"] == "1000000"
    postes = _postes(book)
    assert int(str(body["current_assets"])) == postes["BK"]
    assert int(str(body["current_liabilities"])) == postes["DP"]
    assert int(str(body["working_capital_need"])) == postes["BK"] - postes["DP"]
    assert int(str(body["commercial_margin"])) == postes["XA"]
    assert body["complete"] is True


def test_date_de_fin_et_exercice_vide(client: TestClient, make_company: MakeCompany) -> None:
    book = Ledger(client, make_company())
    vide = _indicateurs(book)
    assert vide["commercial_margin"] == "0"
    assert vide["working_capital_need"] == "0"
    book.posted([("411", 500_000, 0), ("701", 0, 500_000)], journal="VT", entry_date="2026-06-01")
    assert _indicateurs(book, date_to="2026-05-31")["sales_of_goods"] == "0"
    avant = _indicateurs(book, date_to="2026-06-30")
    assert avant["sales_of_goods"] == "500000"
    assert avant["period"] == {
        "fiscal_year_id": _fy(book),
        "start_date": "2026-01-01",
        "date_to": "2026-06-30",
    }


def test_exercice_inconnu_refuse(client: TestClient, make_company: MakeCompany) -> None:
    book = Ledger(client, make_company())
    autre = Ledger(client, make_company())
    response = client.get(
        f"{book.base}/financial-statements/indicators",
        headers=book.company.headers,
        params={"fiscal_year_id": _fy(autre)},
    )
    assert response.status_code in (404, 422), response.text
