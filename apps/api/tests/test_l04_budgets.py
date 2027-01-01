"""L04 : engagements des bons de commande sur les budgets de charges (V07) et règles
d'approbation datées.

Un bon approuvé engage le budget de charges de son exercice ; la facture fournisseur
comptabilisée passe de l'engagé au réalisé (jamais comptée deux fois) ; approuver
au-delà du disponible exige une justification (tracée, `over_budget`) ; au-delà du
seuil de double validation, l'auto-validation est refusée même sans autre
approbateur ; les règles sont des versions datées que la base interdit de modifier.
"""

import threading
import uuid
from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text

import kora.purchases.orders as purchase_orders
from kora.accounting.entries import Actor
from kora.core.errors import BusinessRuleError
from kora.db.session import get_sessionmaker
from kora.db.tenant import bind_tenant
from kora.models.common import utcnow
from tests.conftest import CompanyFixture, UserFixture
from tests.exercice_glissant import ANNEE, DEBUT, EXERCICE_SUIVANT, jour_passe
from tests.ledger_helpers import account_id
from tests.test_l03_bons_de_commande import Orders, _body, _member, _refused_by_database
from tests.test_purchases import _creer_fournisseur
from tests.test_sales import _creer_tva, _dossier

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]


def _year_id(client: TestClient, company: CompanyFixture, start: str = DEBUT) -> str:
    years = client.get(
        f"/api/v1/companies/{company.id}/fiscal-years", headers=company.headers
    ).json()
    return str(next(y["id"] for y in years if y["start_date"] == start))


def _budget(
    client: TestClient,
    company: CompanyFixture,
    amount: str,
    *,
    account: str = "601",
    year: str | None = None,
) -> str:
    """Budget de charges créé par l'écran V07 (`/budgets`, saisie comptable)."""
    base = f"/api/v1/companies/{company.id}"
    response = client.post(
        f"{base}/budgets",
        headers=company.headers,
        json={
            "fiscal_year_id": year or _year_id(client, company),
            "account_id": account_id(client, base, company.headers, account),
            "amount": amount,
        },
    )
    assert response.status_code == 201, response.text
    budget_id: str = response.json()["id"]
    return budget_id


def _commitments(
    client: TestClient, company: CompanyFixture, headers: dict[str, str] | None = None
) -> dict[str, Any]:
    response = client.get(
        f"/api/v1/companies/{company.id}/purchase-budget-commitments",
        headers=headers or company.headers,
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _v07_row(client: TestClient, company: CompanyFixture, budget_id: str) -> dict[str, Any]:
    rows = client.get(
        f"/api/v1/companies/{company.id}/budget-actuals",
        headers=company.headers,
        params={"fiscal_year_id": _year_id(client, company)},
    ).json()
    row: dict[str, Any] = next(r for r in rows if r["budget_id"] == budget_id)
    return row


def _small_order(client: TestClient, company: CompanyFixture, amount: str) -> dict[str, object]:
    return {
        "partner_id": _creer_fournisseur(client, company),
        "order_date": jour_passe("06-20"),
        "lines": [
            {
                "label": "Fournitures de chantier",
                "quantity": 1000,
                "unit_price_ht": amount,
                "tax_exempt_reason": "Hors champ (à documenter)",
            }
        ],
    }


def _insert_rule(company: CompanyFixture, threshold: int | None, alert_bp: int = 8000) -> None:
    """Version de règle datée du début de l'exercice (passé), insérée directement : le service
    refuse une date d'effet passée, pour ne pas changer les bons en attente."""
    with get_sessionmaker()() as session:
        bind_tenant(session, company.id)
        session.execute(
            text(
                "INSERT INTO purchase_approval_rules (id, tenant_id, effective_from, "
                "dual_approval_threshold_ttc, budget_alert_bp, currency, created_by_user_id) "
                "VALUES (:id, :tenant, :effective_from, :threshold, :alert, 'GNF', :user)"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": company.id,
                "effective_from": DEBUT,
                "threshold": threshold,
                "alert": alert_bp,
                "user": company.owner.id,
            },
        )
        session.commit()


def test_un_bon_approuve_engage_son_budget_de_charges(
    client: TestClient, make_company: MakeCompany, make_user: MakeUser
) -> None:
    company = _dossier(make_company)
    comptable = make_user()
    _member(client, company, comptable, "PME_COMPTABLE")
    as_comptable = comptable.headers(client)
    orders = Orders(client, company)
    budget_id = _budget(client, company, "10000000")

    big = orders.create(
        {**_body(client, company, _creer_tva(client, company)), "budget_id": budget_id},
        headers=as_comptable,
    ).json()
    assert big["budget_id"] == budget_id
    orders.act(big["id"], "submit", headers=as_comptable)
    [row] = _commitments(client, company, as_comptable)["items"]
    assert row["account_number"] == "601"
    assert (row["pending"], row["committed"], row["actual"]) == ("9000000", "0", "0")

    approved = orders.act(big["id"], "approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["over_budget"] is False
    [row] = _commitments(client, company)["items"]
    # 9 000 000 HT engagés sur 10 000 000 : 90 %, au-delà de l'alerte par défaut (80 %).
    assert row["committed"] == "9000000"
    assert row["available"] == "1000000"
    assert row["consumption_bp"] == 9000
    assert row["level"] == "alert"
    # L'écran V07 affiche l'engagé à côté du réalisé.
    v07 = _v07_row(client, company, budget_id)
    assert (v07["committed"], v07["actual"], v07["available"]) == ("9000000", "0", "1000000")

    extra = orders.create(
        {**_small_order(client, company, "2000000"), "budget_id": budget_id},
        headers=as_comptable,
    ).json()
    orders.act(extra["id"], "submit", headers=as_comptable)
    refused = orders.act(extra["id"], "approve")
    assert refused.status_code == 422
    assert "justifiez" in refused.json()["detail"]
    justified = orders.act(extra["id"], "approve", {"comment": "Hausse du prix du fer validée."})
    assert justified.status_code == 200, justified.text
    assert justified.json()["over_budget"] is True
    [row] = _commitments(client, company)["items"]
    assert row["available"] == "-1000000"
    assert row["level"] == "exceeded"

    # Annuler un bon libère son engagement.
    orders.act(big["id"], "cancel", {"reason": "Chantier reporté"})
    [row] = _commitments(client, company)["items"]
    assert row["committed"] == "2000000"

    # Révision V07 du budget (motif obligatoire) : la consommation suit.
    revised = client.post(
        f"/api/v1/companies/{company.id}/budgets/{budget_id}/revisions",
        headers=company.headers,
        json={"amount": "2500000", "reason": "Réduction du périmètre", "expected_revision": 0},
    )
    assert revised.status_code == 201, revised.text
    [row] = _commitments(client, company)["items"]
    assert (row["amount"], row["consumption_bp"], row["level"]) == ("2500000", 8000, "alert")


def test_la_facture_comptabilisee_passe_de_l_engage_au_realise(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = _dossier(make_company)
    base = f"/api/v1/companies/{company.id}"
    orders = Orders(client, company)
    budget_id = _budget(client, company, "5000000")
    order = orders.create(
        {**_small_order(client, company, "3000000"), "budget_id": budget_id}
    ).json()
    orders.act(order["id"], "submit")
    assert orders.act(order["id"], "approve").status_code == 200

    invoice = orders.act(order["id"], "invoice")
    assert invoice.status_code == 201, invoice.text
    invoice_id = invoice.json()["invoice_id"]
    issued = client.post(
        f"{base}/purchases/{invoice_id}/issue",
        headers=company.headers,
        json={"issued_on": jour_passe("06-25")},
    )
    assert issued.status_code == 200, issued.text
    # Émise mais pas encore comptabilisée : toujours engagée, pas encore réalisée.
    [row] = _commitments(client, company)["items"]
    assert (row["committed"], row["actual"]) == ("3000000", "0")

    posted = client.post(f"{base}/purchases/{invoice_id}/entry", headers=company.headers, json={})
    assert posted.status_code == 200, posted.text
    # Comptabilisée sur le 601 : réalisée, plus engagée — comptée une seule fois.
    [row] = _commitments(client, company)["items"]
    assert (row["committed"], row["actual"], row["available"]) == ("0", "3000000", "2000000")
    v07 = _v07_row(client, company, budget_id)
    assert (v07["committed"], v07["actual"], v07["available"]) == ("0", "3000000", "2000000")


def test_deux_approbations_simultanees_se_voient(
    client: TestClient, make_company: MakeCompany
) -> None:
    """Chaque bon tient seul dans le budget, pas les deux : approuvés en même temps,
    l'un passe et l'autre exige une justification (verrou par budget)."""
    company = _dossier(make_company)
    orders = Orders(client, company)
    budget_id = _budget(client, company, "1000000")
    ids = []
    for _ in range(2):
        order = orders.create(
            {**_small_order(client, company, "600000"), "budget_id": budget_id}
        ).json()
        orders.act(order["id"], "submit")
        ids.append(order["id"])

    barrier = threading.Barrier(2)
    outcomes: list[str] = []

    def approve(order_id: str) -> None:
        with get_sessionmaker()() as session:
            bind_tenant(session, company.id)
            session.execute(text("SET LOCAL lock_timeout = '30s'"))
            barrier.wait(10)
            try:
                purchase_orders.approve_order(
                    session, Actor(company.id, company.owner.id), uuid.UUID(order_id)
                )
                outcomes.append("approuvé")
            except BusinessRuleError as exc:
                outcomes.append("justification" if "justifiez" in exc.detail else exc.detail)

    threads = [threading.Thread(target=approve, args=(order_id,)) for order_id in ids]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
        assert not thread.is_alive(), "approbation bloquée : la course s'est interbloquée"
    assert sorted(outcomes) == ["approuvé", "justification"], outcomes
    [row] = _commitments(client, company)["items"]
    assert row["committed"] == "600000"


def test_budget_du_meme_exercice(client: TestClient, make_company: MakeCompany) -> None:
    company = _dossier(make_company)
    orders = Orders(client, company)
    created = client.post(
        f"/api/v1/companies/{company.id}/fiscal-years",
        headers=company.headers,
        json=EXERCICE_SUIVANT,
    )
    assert created.status_code == 201, created.text
    next_year = _budget(
        client, company, "5000000", year=_year_id(client, company, EXERCICE_SUIVANT["start_date"])
    )

    # Bon daté de l'exercice en cours sur un budget de l'exercice suivant : refusé.
    mismatch = orders.create({**_small_order(client, company, "1000"), "budget_id": next_year})
    assert mismatch.status_code == 422
    assert "autre exercice" in mismatch.json()["detail"]
    unknown = orders.create(
        {**_small_order(client, company, "1000"), "budget_id": str(uuid.uuid4())}
    )
    assert unknown.status_code == 404

    # Changer la date d'un brouillon vers un autre exercice que son budget : refusé.
    current = _budget(client, company, "5000000")
    draft = orders.create({**_small_order(client, company, "1000"), "budget_id": current}).json()
    moved = client.patch(
        f"/api/v1/companies/{company.id}/purchase-orders/{draft['id']}",
        headers=company.headers,
        json={"order_date": f"{ANNEE + 1}-02-01"},
    )
    assert moved.status_code == 422
    detached = client.patch(
        f"/api/v1/companies/{company.id}/purchase-orders/{draft['id']}",
        headers=company.headers,
        json={"budget_id": None},
    )
    assert detached.status_code == 200, detached.text
    assert detached.json()["budget_id"] is None

    # Filtre par exercice : seuls les budgets de l'exercice suivant.
    filtered = client.get(
        f"/api/v1/companies/{company.id}/purchase-budget-commitments",
        headers=company.headers,
        params={"fiscal_year_id": _year_id(client, company, EXERCICE_SUIVANT["start_date"])},
    ).json()
    assert [item["budget_id"] for item in filtered["items"]] == [next_year]


def test_seuil_de_double_validation(
    client: TestClient, make_company: MakeCompany, make_user: MakeUser
) -> None:
    company = _dossier(make_company)
    orders = Orders(client, company)
    _insert_rule(company, threshold=5_000_000)

    # Seul approbateur du dossier : sous le seuil, l'auto-validation reste permise.
    small = orders.create(_small_order(client, company, "1000000")).json()
    orders.act(small["id"], "submit")
    allowed = orders.act(small["id"], "approve")
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["self_approved"] is True

    # Au-delà (10 530 000 TTC ≥ 5 000 000) : refusée, même sans autre approbateur.
    big = orders.create(_body(client, company, _creer_tva(client, company))).json()
    orders.act(big["id"], "submit")
    refused = orders.act(big["id"], "approve")
    assert refused.status_code == 422
    assert "seuil de double validation" in refused.json()["detail"]

    second = make_user()
    _member(client, company, second, "PME_DIRIGEANT")
    approved = orders.act(big["id"], "approve", headers=second.headers(client))
    assert approved.status_code == 200, approved.text
    assert approved.json()["self_approved"] is False


def test_regles_datees_jamais_modifiees(
    client: TestClient, make_company: MakeCompany, make_user: MakeUser
) -> None:
    company = _dossier(make_company)
    base = f"/api/v1/companies/{company.id}/purchase-approval-rules"
    empty = client.get(base, headers=company.headers).json()
    assert empty["current"] is None
    assert empty["default_budget_alert_bp"] == 8000

    today = utcnow().date()
    past = client.post(
        base,
        headers=company.headers,
        json={"effective_from": DEBUT, "budget_alert_bp": 9000},
    )
    if today.isoformat() > DEBUT:
        assert past.status_code == 422
        assert "passé" in past.json()["detail"]
    body = {
        "effective_from": today.isoformat(),
        "dual_approval_threshold_ttc": "20000000",
        "budget_alert_bp": 7500,
        "note": "Décision du dirigeant (à valider par un expert-comptable guinéen)",
    }
    created = client.post(base, headers=company.headers, json=body)
    assert created.status_code == 201, created.text
    assert created.json()["dual_approval_threshold_ttc"] == "20000000"
    assert client.post(base, headers=company.headers, json=body).status_code == 409

    listed = client.get(base, headers=company.headers).json()
    assert listed["current"]["id"] == created.json()["id"]
    assert _commitments(client, company)["budget_alert_bp"] == 7500

    comptable = make_user()
    _member(client, company, comptable, "PME_COMPTABLE")
    assert client.post(base, headers=comptable.headers(client), json=body).status_code == 403
    assert client.get(base, headers=comptable.headers(client)).status_code == 200

    for statement in (
        "UPDATE purchase_approval_rules SET budget_alert_bp = 1 WHERE id = :id",
        "DELETE FROM purchase_approval_rules WHERE id = :id",
    ):
        message = _refused_by_database(company, statement, created.json()["id"])
        assert "règle d'approbation" in message.lower(), message


def test_la_base_fige_budget_et_justification(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = _dossier(make_company)
    orders = Orders(client, company)
    budget_id = _budget(client, company, "100")
    _budget(client, company, "100", account="605")
    order = orders.create({**_small_order(client, company, "1000"), "budget_id": budget_id}).json()
    orders.act(order["id"], "submit")

    frozen = _refused_by_database(
        company,
        "UPDATE purchase_orders SET budget_id = (SELECT b.id FROM expense_budgets b"
        " JOIN accounts a ON a.id = b.account_id"
        " WHERE b.tenant_id = purchase_orders.tenant_id AND a.number = '605')"
        " WHERE id = :id",
        order["id"],
    )
    assert "contenu figé" in frozen, frozen
    unjustified = _refused_by_database(
        company,
        "UPDATE purchase_orders SET status = 'APPROVED', decided_at = now(), "
        "decided_by_user_id = created_by_user_id, over_budget = true WHERE id = :id",
        order["id"],
    )
    assert "over_budget_justified" in unjustified, unjustified
