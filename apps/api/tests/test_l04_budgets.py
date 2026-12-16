"""L04 : budgets d'achat, engagements et règles d'approbation datées.

Un bon approuvé engage le budget de son exercice ; approuver au-delà du disponible
exige une justification (tracée, `over_budget`) ; au-delà du seuil de double
validation, l'auto-validation est refusée même sans autre approbateur ; les règles
sont des versions datées que la base interdit de modifier.
"""

import uuid
from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import text

from kora.db.session import get_sessionmaker
from kora.db.tenant import bind_tenant
from kora.models.common import utcnow
from tests.conftest import CompanyFixture, UserFixture
from tests.test_l03_bons_de_commande import Orders, _body, _member, _refused_by_database
from tests.test_purchases import _creer_fournisseur
from tests.test_sales import _creer_tva, _dossier

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]


def _year_id(client: TestClient, company: CompanyFixture, start: str = "2026-01-01") -> str:
    years = client.get(
        f"/api/v1/companies/{company.id}/fiscal-years", headers=company.headers
    ).json()
    return str(next(y["id"] for y in years if y["start_date"] == start))


def _budget(
    client: TestClient,
    company: CompanyFixture,
    amount: str,
    *,
    label: str = "Chantier Kindia",
    year: str | None = None,
    headers: dict[str, str] | None = None,
) -> Response:
    return client.post(
        f"/api/v1/companies/{company.id}/purchase-budgets",
        headers=headers or company.headers,
        json={
            "fiscal_year_id": year or _year_id(client, company),
            "label": label,
            "amount_ht": amount,
        },
    )


def _budgets(client: TestClient, company: CompanyFixture) -> dict[str, Any]:
    response = client.get(
        f"/api/v1/companies/{company.id}/purchase-budgets", headers=company.headers
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _small_order(client: TestClient, company: CompanyFixture, amount: str) -> dict[str, object]:
    return {
        "partner_id": _creer_fournisseur(client, company),
        "order_date": "2026-06-20",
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
    """Version de règle datée du 1er janvier 2026, insérée directement : le service
    refuse une date d'effet passée, pour ne pas changer les bons en attente."""
    with get_sessionmaker()() as session:
        bind_tenant(session, company.id)
        session.execute(
            text(
                "INSERT INTO purchase_approval_rules (id, tenant_id, effective_from, "
                "dual_approval_threshold_ttc, budget_alert_bp, currency, created_by_user_id) "
                "VALUES (:id, :tenant, '2026-01-01', :threshold, :alert, 'GNF', :user)"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": company.id,
                "threshold": threshold,
                "alert": alert_bp,
                "user": company.owner.id,
            },
        )
        session.commit()


def test_un_bon_approuve_engage_son_budget(
    client: TestClient, make_company: MakeCompany, make_user: MakeUser
) -> None:
    company = _dossier(make_company)
    comptable = make_user()
    _member(client, company, comptable, "PME_COMPTABLE")
    as_comptable = comptable.headers(client)
    orders = Orders(client, company)

    budget = _budget(client, company, "10000000")
    assert budget.status_code == 201, budget.text
    budget_id = budget.json()["id"]
    assert budget.json()["level"] == "ok"
    # Le comptable prépare les bons mais ne fixe pas les budgets.
    assert _budget(client, company, "1", label="Autre", headers=as_comptable).status_code == 403

    big = orders.create(
        {**_body(client, company, _creer_tva(client, company)), "budget_id": budget_id},
        headers=as_comptable,
    ).json()
    assert big["budget_id"] == budget_id
    orders.act(big["id"], "submit", headers=as_comptable)
    [row] = _budgets(client, company)["items"]
    assert (row["pending_ht"], row["committed_ht"]) == ("9000000", "0")

    approved = orders.act(big["id"], "approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["over_budget"] is False
    [row] = _budgets(client, company)["items"]
    # 9 000 000 HT engagés sur 10 000 000 : 90 %, au-delà de l'alerte par défaut (80 %).
    assert row["committed_ht"] == "9000000"
    assert row["available_ht"] == "1000000"
    assert row["consumption_bp"] == 9000
    assert row["level"] == "alert"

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
    [row] = _budgets(client, company)["items"]
    assert row["available_ht"] == "-1000000"
    assert row["level"] == "exceeded"

    # Un budget engagé ne se supprime pas ; annuler un bon libère son engagement.
    deleted = client.delete(
        f"/api/v1/companies/{company.id}/purchase-budgets/{budget_id}", headers=company.headers
    )
    assert deleted.status_code == 409
    orders.act(big["id"], "cancel", {"reason": "Chantier reporté"})
    [row] = _budgets(client, company)["items"]
    assert row["committed_ht"] == "2000000"

    # Montant révisé : audité, et la consommation suit.
    raised = client.patch(
        f"/api/v1/companies/{company.id}/purchase-budgets/{budget_id}",
        headers=company.headers,
        json={"amount_ht": "2500000"},
    )
    assert raised.status_code == 200, raised.text
    assert raised.json()["consumption_bp"] == 8000
    assert raised.json()["level"] == "alert"


def test_budget_du_meme_exercice_et_libelle_unique(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = _dossier(make_company)
    orders = Orders(client, company)
    created = client.post(
        f"/api/v1/companies/{company.id}/fiscal-years",
        headers=company.headers,
        json={"start_date": "2027-01-01", "end_date": "2027-12-31"},
    )
    assert created.status_code == 201, created.text
    next_year = _budget(client, company, "5000000", year=_year_id(client, company, "2027-01-01"))
    assert next_year.status_code == 201, next_year.text

    # Bon daté de 2026 sur un budget de 2027 : refusé.
    mismatch = orders.create(
        {**_small_order(client, company, "1000"), "budget_id": next_year.json()["id"]}
    )
    assert mismatch.status_code == 422
    assert "autre exercice" in mismatch.json()["detail"]
    assert (
        orders.create(
            {**_small_order(client, company, "1000"), "budget_id": str(uuid.uuid4())}
        ).status_code
        == 404
    )

    # Changer la date d'un brouillon vers un autre exercice que son budget : refusé.
    current = _budget(client, company, "5000000").json()
    draft = orders.create(
        {**_small_order(client, company, "1000"), "budget_id": current["id"]}
    ).json()
    moved = client.patch(
        f"/api/v1/companies/{company.id}/purchase-orders/{draft['id']}",
        headers=company.headers,
        json={"order_date": "2027-02-01"},
    )
    assert moved.status_code == 422
    detached = client.patch(
        f"/api/v1/companies/{company.id}/purchase-orders/{draft['id']}",
        headers=company.headers,
        json={"budget_id": None},
    )
    assert detached.status_code == 200, detached.text
    assert detached.json()["budget_id"] is None

    assert _budget(client, company, "1").status_code == 409  # même libellé, même exercice
    assert _budget(client, company, "-5").status_code == 422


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
        json={"effective_from": "2026-01-01", "budget_alert_bp": 9000},
    )
    if today.isoformat() > "2026-01-01":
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
    assert _budgets(client, company)["budget_alert_bp"] == 7500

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
    budget_id = _budget(client, company, "100").json()["id"]
    assert _budget(client, company, "100", label="Autre enveloppe").status_code == 201
    order = orders.create({**_small_order(client, company, "1000"), "budget_id": budget_id}).json()
    orders.act(order["id"], "submit")

    frozen = _refused_by_database(
        company,
        "UPDATE purchase_orders SET budget_id = (SELECT b.id FROM purchase_budgets b"
        " WHERE b.tenant_id = purchase_orders.tenant_id AND b.label = 'Autre enveloppe')"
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
