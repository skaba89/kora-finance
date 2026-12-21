"""Imputation multi-comptes des lignes de vente et d'achat (L02, migration 0070).

Recette : une ligne peut porter son propre compte (produits classe 7 pour une vente ;
charges classe 6 ou immobilisations classe 2 pour un achat). À la comptabilisation, le
HT est réparti par compte ; le tiers et la TVA restent inchangés et l'écriture reste
équilibrée. Une ligne sans compte suit le compte choisi à la comptabilisation, sinon le
compte par défaut (701 / 601) : les documents existants se comptabilisent comme avant.
Compte d'un autre dossier, de mauvaise classe, de regroupement ou désactivé : refusé.
Règle d'usage courant, à valider par un expert-comptable guinéen.
"""

from collections.abc import Callable

from fastapi.testclient import TestClient

from tests.conftest import CompanyFixture
from tests.ledger_helpers import account_id
from tests.test_purchases import Purchases, _creer_fournisseur
from tests.test_purchases_accounting import PEntries, _tva_avec_comptes
from tests.test_sales import Sales, _creer_tier, _dossier
from tests.test_sales_accounting import Entries, _lignes_avec_comptes, _tva_avec_compte

MakeCompany = Callable[..., CompanyFixture]


def _compte(client: TestClient, company: CompanyFixture, number: str) -> str:
    return account_id(client, f"/api/v1/companies/{company.id}", company.headers, number)


def _ligne(label: str, prix: int, tva: str | None, compte: str | None) -> dict[str, object]:
    ligne: dict[str, object] = {"label": label, "quantity": 1000, "unit_price_ht": prix}
    if tva:
        ligne["tax_rate_id"] = tva
    else:
        ligne["tax_exempt_reason"] = "Exonération (article du CGI à documenter)"
    if compte:
        ligne["account_id"] = compte
    return ligne


def _facture_vente(sales: Sales, lignes: list[dict[str, object]]) -> str:
    response = sales.create(
        {
            "doc_kind": "invoice",
            "partner_id": _creer_tier(sales.client, sales.company),
            "lines": lignes,
        }
    )
    assert response.status_code == 201, response.text
    doc_id: str = response.json()["id"]
    return doc_id


def test_facture_trois_comptes_ecriture_exacte_et_equilibree(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = _dossier(make_company)
    sales = Sales(client, company)
    tva = _tva_avec_compte(client, company)
    c706 = _compte(client, company, "706")
    c707 = _compte(client, company, "707")
    invoice_id = _facture_vente(
        sales,
        [
            _ligne("Marchandises", 1_000_000, tva, None),
            _ligne("Installation", 500_000, tva, c706),
            _ligne("Location", 200_000, tva, c707),
            _ligne("Maintenance", 300_000, tva, c706),
            _ligne("Formation exonérée", 100_000, None, c706),
        ],
    )
    detail = sales.get(invoice_id).json()
    assert [ligne["account_id"] for ligne in detail["lines"]] == [None, c706, c707, c706, c706]
    assert sales.issue(invoice_id).json()["document"]["status"] == "ISSUED"
    api = Entries(client, company)
    response = api.post_document(invoice_id)
    assert response.status_code == 200, response.text
    ecriture = api.entry(response.json()["entry_id"]).json()
    credits_ventes: dict[str, int] = {}
    for ligne in ecriture["lines"]:
        if str(ligne["account_number"]).startswith("7"):
            numero = str(ligne["account_number"])
            credits_ventes[numero] = credits_ventes.get(numero, 0) + int(ligne["credit"])
    # 706 : 800 000 au taux de 18 % + 100 000 exonéré (deux groupes de taux).
    assert credits_ventes == {"701": 1_000_000, "706": 900_000, "707": 200_000}
    lignes = _lignes_avec_comptes(ecriture)
    assert lignes["4431"] == (0, 360_000)  # 18 % de 2 000 000
    assert lignes["411"] == (2_460_000, 0)
    assert int(ecriture["total_debit"]) == int(ecriture["total_credit"]) == 2_460_000


def test_compte_choisi_a_la_comptabilisation_pour_les_lignes_sans_compte(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = _dossier(make_company)
    sales = Sales(client, company)
    c702 = _compte(client, company, "702")
    c707 = _compte(client, company, "707")
    invoice_id = _facture_vente(
        sales,
        [_ligne("Produit fini", 400_000, None, None), _ligne("Accessoire", 50_000, None, c707)],
    )
    sales.issue(invoice_id)
    api = Entries(client, company)
    response = api.post_document_with_account(invoice_id, c702)
    assert response.status_code == 200, response.text
    lignes = _lignes_avec_comptes(api.entry(response.json()["entry_id"]).json())
    assert lignes["702"] == (0, 400_000)
    assert lignes["707"] == (0, 50_000)
    assert "701" not in lignes


def test_avoir_multi_comptes_ecriture_inverse(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = _dossier(make_company)
    sales = Sales(client, company)
    tva = _tva_avec_compte(client, company)
    c706 = _compte(client, company, "706")
    invoice_id = _facture_vente(
        sales, [_ligne("Vente", 1_000_000, tva, None), _ligne("Service", 600_000, tva, c706)]
    )
    sales.issue(invoice_id)
    avoir = sales.create(
        {
            "doc_kind": "credit_note",
            "partner_id": sales.get(invoice_id).json()["partner_id"],
            "origin_document_id": invoice_id,
            "lines": [
                _ligne("Retour", 100_000, tva, None),
                _ligne("Service non rendu", 200_000, tva, c706),
            ],
        }
    )
    assert avoir.status_code == 201, avoir.text
    avoir_id = avoir.json()["id"]
    assert sales.issue(avoir_id).json()["document"]["status"] == "ISSUED"
    api = Entries(client, company)
    response = api.post_document(avoir_id)
    assert response.status_code == 200, response.text
    lignes = _lignes_avec_comptes(api.entry(response.json()["entry_id"]).json())
    assert lignes["701"] == (100_000, 0)
    assert lignes["706"] == (200_000, 0)
    assert lignes["4431"] == (54_000, 0)
    assert lignes["411"] == (0, 354_000)


def test_compte_refuse_autre_dossier_mauvaise_classe_regroupement_desactive(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = _dossier(make_company)
    autre = _dossier(make_company)
    sales = Sales(client, company)
    partner = _creer_tier(client, company)

    def statut(compte: str) -> tuple[int, str]:
        response = sales.create(
            {"doc_kind": "invoice", "partner_id": partner, "lines": [_ligne("X", 1, None, compte)]}
        )
        return response.status_code, response.text

    code, texte = statut(_compte(client, autre, "701"))
    assert code == 422, texte
    assert "introuvable dans ce dossier" in texte
    code, texte = statut(_compte(client, company, "411"))
    assert code == 422, texte
    assert "classe 7" in texte
    code, texte = statut(_compte(client, company, "70"))
    assert code == 422, texte
    assert "sous-comptes" in texte
    c708 = _compte(client, company, "707")
    response = client.patch(
        f"/api/v1/companies/{company.id}/accounts/{c708}",
        headers=company.headers,
        json={"is_active": False},
    )
    assert response.status_code == 200, response.text
    code, texte = statut(c708)
    assert code == 422, texte
    assert "désactivé" in texte
    # Rien n'a été créé par les tentatives refusées.
    assert sales.list().json()["total"] == 0


def test_compte_fige_apres_emission(client: TestClient, make_company: MakeCompany) -> None:
    company = _dossier(make_company)
    sales = Sales(client, company)
    invoice_id = _facture_vente(sales, [_ligne("Vente", 100_000, None, None)])
    sales.issue(invoice_id)
    response = sales.patch(
        invoice_id,
        {"lines": [_ligne("Vente", 100_000, None, _compte(client, company, "706"))]},
    )
    assert response.status_code == 409, response.text
    assert sales.get(invoice_id).json()["lines"][0]["account_id"] is None


def test_achat_charges_et_immobilisation(client: TestClient, make_company: MakeCompany) -> None:
    company = _dossier(make_company)
    purchases = Purchases(client, company)
    tva = _tva_avec_comptes(client, company)
    c605 = _compte(client, company, "605")
    c245 = _compte(client, company, "245")
    response = purchases.create(
        {
            "doc_kind": "supplier_invoice",
            "partner_id": _creer_fournisseur(client, company),
            "lines": [
                _ligne("Marchandises", 700_000, tva, None),
                _ligne("Fournitures", 100_000, tva, c605),
                _ligne("Véhicule", 2_000_000, tva, c245),
            ],
        }
    )
    assert response.status_code == 201, response.text
    doc_id = response.json()["id"]
    assert purchases.issue(doc_id).json()["document"]["status"] == "ISSUED"
    api = PEntries(client, company)
    response = api.post_document(doc_id)
    assert response.status_code == 200, response.text
    ecriture = api.entry(response.json()["entry_id"]).json()
    lignes = _lignes_avec_comptes(ecriture)
    assert lignes["601"] == (700_000, 0)
    assert lignes["605"] == (100_000, 0)
    assert lignes["245"] == (2_000_000, 0)
    assert lignes["4452"] == (504_000, 0)
    assert lignes["401"] == (0, 3_304_000)
    assert int(ecriture["total_debit"]) == int(ecriture["total_credit"]) == 3_304_000


def test_achat_compte_de_produits_refuse(client: TestClient, make_company: MakeCompany) -> None:
    company = _dossier(make_company)
    response = Purchases(client, company).create(
        {
            "doc_kind": "supplier_invoice",
            "partner_id": _creer_fournisseur(client, company),
            "lines": [_ligne("X", 1, None, _compte(client, company, "701"))],
        }
    )
    assert response.status_code == 422, response.text
    assert "classe 6 ou classe 2" in response.text
