"""Indicateurs des dettes fournisseurs (F05b) : encours, part échue, DPO.

Symétrique du DSO (lot B-4) : calcul en lecture depuis les soldes de
l'échéancier fournisseurs, arithmétique entière, montants en chaînes (`Money`).
Échéances **dynamiques** : aucune date calendaire en dur.
"""

from collections.abc import Callable
from datetime import timedelta

from fastapi.testclient import TestClient

from kora.models.common import utcnow
from tests.conftest import CompanyFixture
from tests.test_purchases import Purchases, _facture_achat_brouillon
from tests.test_purchases_payments import _decaissement
from tests.test_sales import _creer_tva, _dossier

MakeCompany = Callable[..., CompanyFixture]


def _kpis(client: TestClient, company: CompanyFixture, **params: object) -> dict[str, object]:
    reponse = client.get(
        f"/api/v1/companies/{company.id}/payables/kpis",
        headers=company.headers,
        params={k: str(v) for k, v in params.items()},
    )
    assert reponse.status_code == 200, reponse.text
    body: dict[str, object] = reponse.json()
    return body


def _factures(client: TestClient, company: CompanyFixture) -> tuple[Purchases, str, str]:
    """Une facture fournisseur non échue émise aujourd'hui et une facture échue
    depuis 45 jours, émise il y a 45 jours (rattrapage de saisie)."""
    purchases = Purchases(client, company)
    tva_id = _creer_tva(client, company)
    jour = utcnow().date()
    future = (jour + timedelta(days=45)).isoformat()
    passee = (jour - timedelta(days=45)).isoformat()
    non_echue = _facture_achat_brouillon(purchases, tva_id, due_on=future)
    assert purchases.issue(non_echue).status_code == 200
    echue = _facture_achat_brouillon(purchases, tva_id, due_on=future)
    assert purchases.patch(echue, {"due_on": passee}).status_code == 200
    reponse = purchases.issue(echue, issued_on=passee)
    assert reponse.status_code == 200, reponse.text
    return purchases, non_echue, echue


def test_dossier_sans_achat_indicateurs_nuls(client: TestClient, make_company: MakeCompany) -> None:
    body = _kpis(client, _dossier(make_company))
    assert body["outstanding_ttc"] == "0"
    assert body["overdue_ttc"] == "0"
    assert body["purchased_ttc"] == "0"
    assert body["overdue_share_bp"] == 0
    assert body["dpo_days"] == 0
    assert body["lookback_days"] == 90


def test_encours_echu_et_dpo(client: TestClient, make_company: MakeCompany) -> None:
    """L'encours égale le total de l'échéancier ; la part échue est celle de la
    facture en retard ; le DPO suit `encours × N ÷ acheté(N)`, borné à N."""
    company = _dossier(make_company)
    purchases, non_echue, echue = _factures(client, company)
    ttc_non_echue = int(purchases.get(non_echue).json()["total_ttc"])
    ttc_echue = int(purchases.get(echue).json()["total_ttc"])
    total = ttc_non_echue + ttc_echue

    body = _kpis(client, company)
    assert body["outstanding_ttc"] == str(total)
    assert body["overdue_ttc"] == str(ttc_echue)
    assert body["purchased_ttc"] == str(total)
    assert body["overdue_share_bp"] == (ttc_echue * 10_000 + total // 2) // total
    # Tout l'acheté de la fenêtre reste dû : le DPO atteint la borne.
    assert body["dpo_days"] == 90

    aging = client.get(
        f"/api/v1/companies/{company.id}/payables/aging", headers=company.headers
    ).json()
    assert body["outstanding_ttc"] == str(aging["grand_total_ttc"])

    # Un décaissement partiel réduit l'encours, la part échue et le DPO.
    paye = 1_000
    reponse = _decaissement(client, company, echue, paye, paid_on=utcnow().date().isoformat())
    assert reponse.status_code == 201, reponse.text
    apres = _kpis(client, company)
    encours = total - paye
    assert apres["outstanding_ttc"] == str(encours)
    assert apres["overdue_ttc"] == str(ttc_echue - paye)
    assert apres["dpo_days"] == (encours * 90 + total // 2) // total


def test_fenetre_courte_exclut_les_achats_anciens(
    client: TestClient, make_company: MakeCompany
) -> None:
    """Sur 30 jours, la facture émise il y a 45 jours n'est plus dans l'acheté :
    l'encours la dépasse et le DPO est borné à la fenêtre."""
    company = _dossier(make_company)
    purchases, non_echue, _ = _factures(client, company)
    body = _kpis(client, company, lookback_days=30)
    assert body["purchased_ttc"] == str(purchases.get(non_echue).json()["total_ttc"])
    assert body["dpo_days"] == 30
    assert body["lookback_days"] == 30


def test_fenetre_hors_bornes_refusee(client: TestClient, make_company: MakeCompany) -> None:
    company = _dossier(make_company)
    for valeur in (6, 366):
        reponse = client.get(
            f"/api/v1/companies/{company.id}/payables/kpis",
            headers=company.headers,
            params={"lookback_days": str(valeur)},
        )
        assert reponse.status_code == 422, reponse.text


def test_un_autre_dossier_ne_voit_rien(client: TestClient, make_company: MakeCompany) -> None:
    company = _dossier(make_company)
    _factures(client, company)
    vide = _kpis(client, _dossier(make_company))
    assert vide["outstanding_ttc"] == "0"
    assert vide["purchased_ttc"] == "0"
