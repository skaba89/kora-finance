"""L03 : bons de commande fournisseurs et circuit d'approbation.

Cycle brouillon → soumis (numéro BC) → approuvé ou refusé → annulé ; séparation
des tâches (la personne qui soumet n'approuve pas tant qu'une autre le peut) ;
facture fournisseur en brouillon issue d'un bon approuvé ; contenu figé après
soumission, garanti aussi par la base ; aucune écriture comptable ; isolation et
permissions.
"""

from collections.abc import Callable

from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from kora.db.session import get_sessionmaker
from kora.db.tenant import bind_tenant
from tests.conftest import CompanyFixture, UserFixture
from tests.exercice_glissant import jour_passe, numero
from tests.test_purchases import _creer_fournisseur
from tests.test_sales import _creer_tva, _dossier

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]


def _member(client: TestClient, company: CompanyFixture, user: UserFixture, role: str) -> None:
    response = client.post(
        f"/api/v1/companies/{company.id}/members",
        headers=company.headers,
        json={"email": user.email, "role": role},
    )
    assert response.status_code == 201, response.text


class Orders:
    def __init__(self, client: TestClient, company: CompanyFixture) -> None:
        self.client = client
        self.company = company
        self.base = f"/api/v1/companies/{company.id}/purchase-orders"

    def _h(self, headers: dict[str, str] | None) -> dict[str, str]:
        return headers or self.company.headers

    def create(self, body: dict[str, object], headers: dict[str, str] | None = None) -> Response:
        return self.client.post(self.base, headers=self._h(headers), json=body)

    def get(self, order_id: str, headers: dict[str, str] | None = None) -> Response:
        return self.client.get(f"{self.base}/{order_id}", headers=self._h(headers))

    def act(
        self,
        order_id: str,
        action: str,
        body: dict[str, object] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Response:
        return self.client.post(
            f"{self.base}/{order_id}/{action}", headers=self._h(headers), json=body or {}
        )


def _body(client: TestClient, company: CompanyFixture, tva_id: str) -> dict[str, object]:
    return {
        "partner_id": _creer_fournisseur(client, company),
        "order_date": jour_passe("06-15"),
        "expected_on": jour_passe("06-30"),
        "reference": "Devis fournisseur D-118",
        "lines": [
            {
                "label": "Ciment CPA 42,5 (sac de 50 kg)",
                "quantity": 100_000,  # 100 sacs, en millièmes
                "unit_price_ht": "85000",
                "tax_rate_id": tva_id,
            },
            {
                "label": "Transport Conakry – Kindia",
                "quantity": 1000,
                "unit_price_ht": "500000",
                "tax_exempt_reason": "Prestation hors champ (article du CGI à documenter)",
            },
        ],
    }


def _entries_count(client: TestClient, company: CompanyFixture) -> int:
    response = client.get(f"/api/v1/companies/{company.id}/entries", headers=company.headers)
    assert response.status_code == 200, response.text
    return int(response.json()["total"])


def test_cycle_complet_avec_separation_des_taches(
    client: TestClient, make_company: MakeCompany, make_user: MakeUser
) -> None:
    company = _dossier(make_company)
    comptable = make_user()
    _member(client, company, comptable, "PME_COMPTABLE")
    as_comptable = comptable.headers(client)
    orders = Orders(client, company)
    tva = _creer_tva(client, company)
    entries_before = _entries_count(client, company)

    created = orders.create(_body(client, company, tva), headers=as_comptable)
    assert created.status_code == 201, created.text
    order = created.json()
    assert order["status"] == "DRAFT"
    assert order["number"] is None
    assert order["display_number"] is None
    # 100 × 85 000 = 8 500 000 HT + TVA 18 % = 1 530 000 ; transport 500 000 exonéré.
    assert order["total_ht"] == "9000000"
    assert order["total_tax"] == "1530000"
    assert order["total_ttc"] == "10530000"

    submitted = orders.act(order["id"], "submit", headers=as_comptable)
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "SUBMITTED"
    assert submitted.json()["display_number"] == numero("BC", 1)

    # Le comptable n'a pas le droit d'approuver ; le dirigeant l'a.
    assert orders.act(order["id"], "approve", headers=as_comptable).status_code == 403
    approved = orders.act(order["id"], "approve", {"comment": "Conforme au budget chantier."})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["self_approved"] is False
    assert approved.json()["decision_comment"] == "Conforme au budget chantier."

    invoiced = orders.act(order["id"], "invoice", headers=as_comptable)
    assert invoiced.status_code == 201, invoiced.text
    invoice_id = invoiced.json()["invoice_id"]
    invoice = client.get(
        f"/api/v1/companies/{company.id}/purchases/{invoice_id}", headers=company.headers
    ).json()
    assert invoice["status"] == "DRAFT"
    assert invoice["doc_kind"] == "supplier_invoice"
    assert invoice["total_ttc"] == "10530000"
    assert invoice["notes"] == f"Issue du bon de commande {numero('BC', 1)}."
    assert [line["label"] for line in invoice["lines"]] == [
        "Ciment CPA 42,5 (sac de 50 kg)",
        "Transport Conakry – Kindia",
    ]

    detail = orders.get(order["id"]).json()
    assert detail["invoiced_count"] == 1
    assert detail["invoiced_ttc"] == "10530000"
    assert [i["id"] for i in detail["invoices"]] == [invoice_id]
    # Entièrement facturé : pas de seconde facture ; annulation refusée tant que la
    # facture vit.
    assert orders.act(order["id"], "invoice").status_code == 409
    assert orders.act(order["id"], "cancel", {"reason": "Chantier reporté"}).status_code == 409

    deleted = client.delete(
        f"/api/v1/companies/{company.id}/purchases/{invoice_id}", headers=company.headers
    )
    assert deleted.status_code == 204, deleted.text
    cancelled = orders.act(order["id"], "cancel", {"reason": "Chantier reporté"})
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["cancel_reason"] == "Chantier reporté"
    assert cancelled.json()["invoiced_count"] == 0

    # Aucune écriture comptable : un bon de commande est un engagement, pas une charge.
    assert _entries_count(client, company) == entries_before


def test_auto_validation_seulement_sans_autre_approbateur(
    client: TestClient, make_company: MakeCompany, make_user: MakeUser
) -> None:
    company = _dossier(make_company)
    orders = Orders(client, company)
    tva = _creer_tva(client, company)

    seul = orders.create(_body(client, company, tva)).json()
    orders.act(seul["id"], "submit")
    approved = orders.act(seul["id"], "approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["self_approved"] is True

    # Un second dirigeant peut approuver : l'auteur de la soumission ne le peut plus.
    associe = make_user()
    _member(client, company, associe, "PME_DIRIGEANT")
    second = orders.create(_body(client, company, tva)).json()
    orders.act(second["id"], "submit")
    refused = orders.act(second["id"], "approve")
    assert refused.status_code == 422, refused.text
    assert "séparation des tâches" in refused.json()["detail"]
    ok = orders.act(second["id"], "approve", headers=associe.headers(client))
    assert ok.status_code == 200, ok.text
    assert ok.json()["self_approved"] is False
    assert ok.json()["display_number"] == numero("BC", 2)


def test_refus_motif_obligatoire_et_definitif(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = _dossier(make_company)
    orders = Orders(client, company)
    order = orders.create(_body(client, company, _creer_tva(client, company))).json()

    assert orders.act(order["id"], "approve").status_code == 409  # brouillon
    assert orders.act(order["id"], "invoice").status_code == 409
    orders.act(order["id"], "submit")
    assert orders.act(order["id"], "reject", {"reason": "   "}).status_code == 422
    rejected = orders.act(order["id"], "reject", {"reason": "Prix supérieur au marché"})
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "REJECTED"
    assert rejected.json()["decision_comment"] == "Prix supérieur au marché"
    assert orders.act(order["id"], "approve").status_code == 409
    assert orders.act(order["id"], "cancel", {"reason": "x"}).status_code == 409
    assert orders.act(order["id"], "submit").status_code == 409


def test_brouillon_modifiable_puis_fige(client: TestClient, make_company: MakeCompany) -> None:
    company = _dossier(make_company)
    orders = Orders(client, company)
    tva = _creer_tva(client, company)
    order = orders.create(_body(client, company, tva)).json()

    patched = client.patch(
        f"{orders.base}/{order['id']}",
        headers=company.headers,
        json={
            "notes": "Livraison au dépôt de Matoto",
            "lines": [
                {
                    "label": "Fer à béton 12 mm",
                    "quantity": 2000,
                    "unit_price_ht": "120000",
                    "tax_rate_id": tva,
                }
            ],
        },
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["total_ttc"] == "283200"  # 240 000 + 18 %
    assert patched.json()["notes"] == "Livraison au dépôt de Matoto"

    orders.act(order["id"], "submit")
    frozen = client.patch(
        f"{orders.base}/{order['id']}", headers=company.headers, json={"notes": "Autre"}
    )
    assert frozen.status_code == 409
    assert client.delete(f"{orders.base}/{order['id']}", headers=company.headers).status_code == 409

    # Un brouillon se supprime sans consommer de numéro.
    draft = orders.create(_body(client, company, tva)).json()
    assert client.delete(f"{orders.base}/{draft['id']}", headers=company.headers).status_code == 204
    assert orders.get(draft["id"]).status_code == 404
    third = orders.create(_body(client, company, tva)).json()
    assert orders.act(third["id"], "submit").json()["display_number"] == numero("BC", 2)


def _refused_by_database(company: CompanyFixture, statement: str, order_id: str) -> str:
    """Exécute une requête directe (rôle applicatif, RLS liée) et renvoie le refus."""
    with get_sessionmaker()() as session:
        bind_tenant(session, company.id)
        try:
            session.execute(text(statement), {"id": order_id})
            session.flush()
        except DBAPIError as exc:
            session.rollback()
            return str(exc.orig)
    raise AssertionError(f"La base a accepté : {statement}")


def test_la_base_fige_un_bon_soumis(client: TestClient, make_company: MakeCompany) -> None:
    company = _dossier(make_company)
    orders = Orders(client, company)
    order = orders.create(_body(client, company, _creer_tva(client, company))).json()
    orders.act(order["id"], "submit")

    statements = (
        "UPDATE purchase_orders SET total_ttc = 1 WHERE id = :id",
        "UPDATE purchase_orders SET status = 'DRAFT' WHERE id = :id",
        "DELETE FROM purchase_orders WHERE id = :id",
        "UPDATE purchase_order_lines SET unit_price_ht = 1 WHERE order_id = :id",
        "DELETE FROM purchase_order_lines WHERE order_id = :id",
    )
    for statement in statements:
        message = _refused_by_database(company, statement, order["id"])
        assert "bon de commande" in message.lower(), message


def test_permissions_et_isolation(
    client: TestClient, make_company: MakeCompany, make_user: MakeUser
) -> None:
    company = _dossier(make_company)
    other = _dossier(make_company)
    orders = Orders(client, company)
    order = orders.create(_body(client, company, _creer_tva(client, company))).json()

    lecteur = make_user()
    _member(client, company, lecteur, "PME_LECTEUR")
    as_lecteur = lecteur.headers(client)
    assert orders.get(order["id"], headers=as_lecteur).status_code == 200
    listed = client.get(orders.base, headers=as_lecteur)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert orders.act(order["id"], "submit", headers=as_lecteur).status_code == 403
    assert orders.create(_body(client, company, "x"), headers=as_lecteur).status_code in (403, 422)

    # Un autre dossier ne voit pas ce bon, même avec son identifiant.
    foreign = client.get(
        f"/api/v1/companies/{other.id}/purchase-orders/{order['id']}", headers=other.headers
    )
    assert foreign.status_code == 404
    assert (
        client.get(f"/api/v1/companies/{other.id}/purchase-orders", headers=other.headers).json()[
            "total"
        ]
        == 0
    )


def test_fournisseur_exige_et_dates_coherentes(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = _dossier(make_company)
    orders = Orders(client, company)
    tva = _creer_tva(client, company)
    client_only = client.post(
        f"/api/v1/companies/{company.id}/partners",
        headers=company.headers,
        json={"name": "Client seulement SARL", "is_client": True},
    ).json()["id"]
    body = _body(client, company, tva)
    assert orders.create({**body, "partner_id": client_only}).status_code == 422
    assert orders.create({**body, "expected_on": jour_passe("06-01")}).status_code == 422
    assert (
        orders.create({**body, "order_date": "2031-01-10", "expected_on": None}).status_code == 422
    )
