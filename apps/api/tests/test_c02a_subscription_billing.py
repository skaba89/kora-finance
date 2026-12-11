"""C02-A : facturation des abonnements Kora par DSIG, paiements manuels uniquement."""

import re
import threading
import uuid
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from kora.billing import service
from kora.billing.service import InvoiceInput, InvoiceStatus, PaymentInput
from kora.core.errors import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from kora.db.session import get_sessionmaker
from kora.models.audit import AuditEvent
from kora.models.billing import (
    BillingCounter,
    PaymentMethod,
    SubscriptionInvoice,
    SubscriptionPayment,
)
from kora.models.common import utcnow
from kora.models.identity import User
from tests.conftest import CompanyFixture, UserFixture

BASE = "/api/v1/platform/billing"
TODAY = utcnow().date()


@pytest.fixture
def admin(db: Session, make_user: Callable[..., UserFixture]) -> UserFixture:
    user = make_user()
    db.get_one(User, user.id).is_platform_admin = True
    db.commit()
    return user


@pytest.fixture
def company(make_company: Callable[..., CompanyFixture]) -> CompanyFixture:
    return make_company()


def _invoice_input(company_id: uuid.UUID, **changes: Any) -> InvoiceInput:
    values: dict[str, Any] = {
        "company_id": company_id,
        "label": "Abonnement Kora Finance — PME Pro",
        "period_start": TODAY.replace(day=1),
        "period_months": 1,
        "issue_date": TODAY,
        "due_date": TODAY + timedelta(days=15),
        "amount_ht": 850_000,
        "vat_rate_bp": 0,
    }
    values.update(changes)
    return InvoiceInput(**values)


def _payment(amount: int, **changes: Any) -> PaymentInput:
    values: dict[str, Any] = {
        "amount": amount,
        "method": PaymentMethod.MOBILE_MONEY,
        "reference": "OM-2026-0001",
        "received_on": TODAY,
        "idempotency_key": uuid.uuid4().hex,
    }
    values.update(changes)
    return PaymentInput(**values)


def _issue(db: Session, admin: UserFixture, company_id: uuid.UUID, **changes: Any) -> uuid.UUID:
    invoice = service.create_invoice(db, admin.id, _invoice_input(company_id, **changes))
    db.commit()
    return invoice.id


# --- Service : émission, TVA, numérotation -----------------------------------------


def test_emission_numerotee_auditee_et_tva_explicite(
    db: Session, admin: UserFixture, company: CompanyFixture
) -> None:
    invoice = service.create_invoice(
        db, admin.id, _invoice_input(company.id, amount_ht=850_003, vat_rate_bp=1800)
    )
    db.commit()
    assert re.fullmatch(rf"KF-{TODAY.year}-\d{{6}}", invoice.number)
    # 850 003 × 18 % = 153 000,54 → 153 001 (arrondi à l'unité la plus proche)
    assert invoice.vat_amount == 153_001
    assert invoice.amount_ttc == 1_003_004
    assert invoice.period_end == service.add_months(invoice.period_start, 1)
    event = db.scalars(
        select(AuditEvent).where(
            AuditEvent.action == "subscription_invoice.issued",
            AuditEvent.entity_id == str(invoice.id),
        )
    ).one()
    assert event.actor_user_id == admin.id
    assert event.payload["montant_ttc"] == "1003004"
    assert event.tenant_id is None


def test_tva_a_zero_possible_et_aucun_taux_par_defaut(
    db: Session, admin: UserFixture, company: CompanyFixture
) -> None:
    invoice = service.create_invoice(db, admin.id, _invoice_input(company.id, vat_rate_bp=0))
    assert invoice.vat_amount == 0
    assert invoice.amount_ttc == invoice.amount_ht
    db.rollback()


@pytest.mark.parametrize(
    "changes",
    [
        {"amount_ht": 0},
        {"amount_ht": -5},
        {"vat_rate_bp": 10_001},
        {"period_months": 0},
        {"period_months": 37},
        {"label": "   "},
        {"due_date": TODAY - timedelta(days=1)},
        {"offer_code": "INCONNUE", "offer_version": 1},
        {"offer_code": "SANS_VERSION"},
    ],
)
def test_emission_invalide_refusee(
    db: Session, admin: UserFixture, company: CompanyFixture, changes: dict[str, Any]
) -> None:
    with pytest.raises(BusinessRuleError):
        service.create_invoice(db, admin.id, _invoice_input(company.id, **changes))
    db.rollback()


def test_emission_sur_dossier_inconnu(db: Session, admin: UserFixture) -> None:
    with pytest.raises(NotFoundError):
        service.create_invoice(db, admin.id, _invoice_input(uuid.uuid4()))
    db.rollback()


def test_ajout_de_mois_ramene_au_dernier_jour() -> None:
    assert service.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert service.add_months(date(2027, 11, 30), 3) == date(2028, 2, 29)
    assert service.add_months(date(2026, 12, 1), 12) == date(2027, 12, 1)


@pytest.fixture
def far_year(owner_engine: Engine) -> Iterator[int]:
    """Année dédiée au test (compteur neuf), nettoyée avec le rôle propriétaire."""
    year = 2200 + uuid.uuid4().int % 700
    yield year
    with owner_engine.begin() as conn:
        ids = select(SubscriptionInvoice.id).where(
            func.extract("year", SubscriptionInvoice.issue_date) == year
        )
        conn.execute(delete(SubscriptionPayment).where(SubscriptionPayment.invoice_id.in_(ids)))
        conn.execute(delete(SubscriptionInvoice).where(SubscriptionInvoice.id.in_(ids)))
        conn.execute(delete(BillingCounter).where(BillingCounter.year == year))


def test_numerotation_concurrente_sans_trou_ni_doublon(
    admin: UserFixture, company: CompanyFixture, far_year: int
) -> None:
    """24 émissions simultanées sur 24 sessions : numéros 1..24 exactement."""
    threads_count = 24
    barrier = threading.Barrier(threads_count)
    numbers: list[str] = []
    errors: list[BaseException] = []
    lock = threading.Lock()
    issue_date = date(far_year, 3, 1)

    def worker(index: int) -> None:
        session = get_sessionmaker()()
        try:
            barrier.wait(timeout=30)
            # Périodes disjointes : le verrou anti-chevauchement ne doit pas
            # empêcher la preuve de numérotation sans trou.
            period_start = service.add_months(date(far_year, 1, 1), index)
            invoice = service.create_invoice(
                session,
                admin.id,
                _invoice_input(
                    company.id,
                    issue_date=issue_date,
                    due_date=issue_date,
                    period_start=period_start,
                ),
            )
            session.commit()
            with lock:
                numbers.append(invoice.number)
        except BaseException as exc:  # remonté par l'assertion ci-dessous
            with lock:
                errors.append(exc)
        finally:
            session.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(threads_count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert errors == []
    assert sorted(numbers) == [f"KF-{far_year}-{n:06d}" for n in range(1, threads_count + 1)]


def test_emission_refuse_le_chevauchement_actif(
    db: Session, admin: UserFixture, company: CompanyFixture
) -> None:
    first = service.create_invoice(db, admin.id, _invoice_input(company.id))
    db.commit()
    with pytest.raises(ConflictError, match="chevauche"):
        service.create_invoice(db, admin.id, _invoice_input(company.id))
    db.rollback()
    service.cancel_invoice(db, admin.id, first.id, "Période à remplacer avant réémission")
    db.commit()
    replacement = service.create_invoice(db, admin.id, _invoice_input(company.id))
    db.commit()
    assert replacement.id != first.id


def test_un_rollback_ne_consomme_pas_de_numero(
    admin: UserFixture, company: CompanyFixture, far_year: int
) -> None:
    issue_date = date(far_year, 5, 2)
    changes = {"issue_date": issue_date, "due_date": issue_date, "period_start": issue_date}
    with get_sessionmaker()() as session:
        service.create_invoice(session, admin.id, _invoice_input(company.id, **changes))
        session.rollback()
    with get_sessionmaker()() as session:
        invoice = service.create_invoice(session, admin.id, _invoice_input(company.id, **changes))
        session.commit()
        assert invoice.number == f"KF-{far_year}-000001"


# --- Paiements : trop-perçu, idempotence, statuts ------------------------------------


def test_paiements_partiel_puis_solde_avec_recus_numerotes(
    db: Session, admin: UserFixture, company: CompanyFixture
) -> None:
    invoice_id = _issue(db, admin, company.id, amount_ht=1_000_000)
    first = service.record_payment(db, admin.id, invoice_id, _payment(400_000), today=TODAY)
    db.commit()
    invoice = db.get_one(SubscriptionInvoice, invoice_id)
    assert service.status_of(invoice, TODAY) is InvoiceStatus.PARTIALLY_PAID
    second = service.record_payment(
        db,
        admin.id,
        invoice_id,
        _payment(600_000, method=PaymentMethod.CASH, reference=None),
        today=TODAY,
    )
    db.commit()
    db.refresh(invoice)
    assert invoice.paid_amount == 1_000_000
    assert service.status_of(invoice, TODAY) is InvoiceStatus.PAID
    assert first.payment.receipt_number != second.payment.receipt_number
    assert re.fullmatch(rf"RC-{TODAY.year}-\d{{6}}", second.payment.receipt_number)
    event = db.scalars(
        select(AuditEvent).where(
            AuditEvent.action == "subscription_payment.recorded",
            AuditEvent.entity_id == str(second.payment.id),
        )
    ).one()
    assert event.payload["reste_du"] == "0"
    with pytest.raises(BusinessRuleError, match="soldée"):
        service.record_payment(db, admin.id, invoice_id, _payment(1), today=TODAY)
    db.rollback()


def test_trop_percu_refuse(db: Session, admin: UserFixture, company: CompanyFixture) -> None:
    invoice_id = _issue(db, admin, company.id, amount_ht=500_000, vat_rate_bp=1800)
    with pytest.raises(BusinessRuleError, match="reste dû"):
        service.record_payment(db, admin.id, invoice_id, _payment(590_001), today=TODAY)
    db.rollback()
    service.record_payment(db, admin.id, invoice_id, _payment(590_000), today=TODAY)
    db.commit()
    assert db.get_one(SubscriptionInvoice, invoice_id).paid_amount == 590_000


def test_idempotence_meme_cle_memes_donnees_puis_autres_donnees(
    db: Session, admin: UserFixture, company: CompanyFixture
) -> None:
    invoice_id = _issue(db, admin, company.id)
    data = _payment(100_000)
    first = service.record_payment(db, admin.id, invoice_id, data, today=TODAY)
    db.commit()
    replay = service.record_payment(db, admin.id, invoice_id, data, today=TODAY)
    db.commit()
    assert replay.replayed is True
    assert replay.payment.id == first.payment.id
    assert db.get_one(SubscriptionInvoice, invoice_id).paid_amount == 100_000
    count = db.scalar(
        select(func.count()).where(SubscriptionPayment.idempotency_key == data.idempotency_key)
    )
    assert count == 1
    with pytest.raises(ConflictError):
        service.record_payment(
            db, admin.id, invoice_id, _payment(99_999, idempotency_key=data.idempotency_key),
            today=TODAY,
        )  # fmt: skip
    db.rollback()
    # Période suivante : l'émission refuse désormais tout chevauchement actif.
    next_start = service.add_months(TODAY.replace(day=1), 1)
    other = _issue(
        db,
        admin,
        company.id,
        period_start=next_start,
        issue_date=next_start,
        due_date=next_start + timedelta(days=15),
    )
    with pytest.raises(ConflictError):
        service.record_payment(db, admin.id, other, data, today=TODAY)
    db.rollback()


def test_paiements_concurrents_ne_depassent_jamais_le_total(
    admin: UserFixture, company: CompanyFixture, db: Session
) -> None:
    """20 saisies simultanées de 100 000 sur une facture de 1 000 000 : 10 acceptées."""
    invoice_id = _issue(db, admin, company.id, amount_ht=1_000_000)
    barrier = threading.Barrier(20)
    outcomes: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        session = get_sessionmaker()()
        try:
            barrier.wait(timeout=30)
            service.record_payment(session, admin.id, invoice_id, _payment(100_000), today=TODAY)
            session.commit()
            outcome = "ok"
        except BusinessRuleError:
            session.rollback()
            outcome = "refus"
        finally:
            session.close()
        with lock:
            outcomes.append(outcome)

    threads = [threading.Thread(target=worker) for _ in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert sorted(outcomes) == ["ok"] * 10 + ["refus"] * 10
    db.expire_all()
    assert db.get_one(SubscriptionInvoice, invoice_id).paid_amount == 1_000_000


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"method": PaymentMethod.BANK_TRANSFER, "reference": None}, "Référence"),
        ({"method": PaymentMethod.MOBILE_MONEY, "reference": "  "}, "Référence"),
        ({"received_on": TODAY + timedelta(days=1)}, "futur"),
        ({"received_on": TODAY - timedelta(days=40)}, "précéder"),
        ({"idempotency_key": "court"}, "idempotence"),
        ({"amount": 0}, "Montant"),
    ],
)
def test_paiement_invalide_refuse(
    db: Session, admin: UserFixture, company: CompanyFixture, changes: dict[str, Any], message: str
) -> None:
    invoice_id = _issue(db, admin, company.id)
    with pytest.raises(BusinessRuleError, match=message):
        service.record_payment(
            db, admin.id, invoice_id, _payment(**{"amount": 1_000, **changes}), today=TODAY
        )
    db.rollback()


def test_statut_echu_selon_la_date(
    db: Session, admin: UserFixture, company: CompanyFixture
) -> None:
    invoice_id = _issue(db, admin, company.id)
    invoice = db.get_one(SubscriptionInvoice, invoice_id)
    assert service.status_of(invoice, invoice.due_date) is InvoiceStatus.ISSUED
    late = invoice.due_date + timedelta(days=1)
    assert service.status_of(invoice, late) is InvoiceStatus.OVERDUE
    page = service.list_invoices(
        db, admin.id, as_of=late, status=InvoiceStatus.OVERDUE, company_id=company.id
    )
    assert [row.invoice.id for row in page.items] == [invoice_id]
    assert (
        service.list_invoices(
            db,
            admin.id,
            as_of=invoice.due_date,
            status=InvoiceStatus.OVERDUE,
            company_id=company.id,
        ).items
        == []
    )


# --- Annulation ----------------------------------------------------------------------


def test_annulation_motivee_auditee_et_definitive(
    db: Session, admin: UserFixture, company: CompanyFixture
) -> None:
    invoice_id = _issue(db, admin, company.id)
    with pytest.raises(BusinessRuleError, match="Motif"):
        service.cancel_invoice(db, admin.id, invoice_id, "pas assez")
    db.rollback()
    invoice = service.cancel_invoice(db, admin.id, invoice_id, "Erreur de période facturée")
    db.commit()
    assert service.status_of(invoice, TODAY) is InvoiceStatus.CANCELLED
    with pytest.raises(ConflictError):
        service.cancel_invoice(db, admin.id, invoice_id, "Deuxième annulation demandée")
    db.rollback()
    with pytest.raises(BusinessRuleError, match="annulée"):
        service.record_payment(db, admin.id, invoice_id, _payment(1_000), today=TODAY)
    db.rollback()
    assert (
        db.scalar(
            select(func.count()).where(
                AuditEvent.action == "subscription_invoice.cancelled",
                AuditEvent.entity_id == str(invoice_id),
            )
        )
        == 1
    )


def test_annulation_refusee_apres_paiement(
    db: Session, admin: UserFixture, company: CompanyFixture
) -> None:
    invoice_id = _issue(db, admin, company.id)
    service.record_payment(db, admin.id, invoice_id, _payment(1_000), today=TODAY)
    db.commit()
    with pytest.raises(BusinessRuleError, match="payée"):
        service.cancel_invoice(db, admin.id, invoice_id, "Annulation après paiement")
    db.rollback()


# --- Indicateurs exacts --------------------------------------------------------------


def test_indicateurs_exacts_sur_une_annee_isolee(
    admin: UserFixture, make_company: Callable[..., CompanyFixture], far_year: int, db: Session
) -> None:
    """Jeu de données daté dans une année dédiée : chaque indicateur est calculé à la main."""
    a, b, c = make_company(), make_company(), make_company()
    jan = date(far_year, 1, 1)
    as_of = date(far_year, 2, 10)
    # A : mensuel 350 000 HT, TVA 18 %, période janv.→févr. : ne couvre pas le 10/02.
    _issue(db, admin, a.id, period_start=jan, period_months=1, issue_date=jan,
           due_date=date(far_year, 1, 15), amount_ht=350_000, vat_rate_bp=1800)  # fmt: skip
    # A : février, 350 000 HT TVA 18 % = 413 000 TTC, échue le 05/02, payée 100 000.
    feb_a = _issue(db, admin, a.id, period_start=date(far_year, 2, 1), period_months=1,
                   issue_date=date(far_year, 2, 1), due_date=date(far_year, 2, 5),
                   amount_ht=350_000, vat_rate_bp=1800)  # fmt: skip
    # B : trimestriel 2 000 000 HT sans TVA à compter du 01/01, échéance 28/02, soldée.
    q_b = _issue(db, admin, b.id, period_start=jan, period_months=3, issue_date=jan,
                 due_date=date(far_year, 2, 28), amount_ht=2_000_000, vat_rate_bp=0)  # fmt: skip
    # C : facture mensuelle puis annulée (exclue) avant l'annuel — pas de chevauchement actif.
    cancelled = _issue(db, admin, c.id, period_start=jan, period_months=1, issue_date=jan,
                       due_date=jan, amount_ht=999_999, vat_rate_bp=0)  # fmt: skip
    service.cancel_invoice(db, admin.id, cancelled, "Doublon de facturation constaté")
    # C : annuel 1 000 000 HT (MRR 83 333,33…), non payé, échéance future.
    _issue(db, admin, c.id, period_start=jan, period_months=12, issue_date=jan,
           due_date=date(far_year, 3, 1), amount_ht=1_000_000, vat_rate_bp=0)  # fmt: skip
    # Paiements : en janvier (hors mois) et en février (dans le mois).
    service.record_payment(db, admin.id, q_b, _payment(500_000, received_on=jan),
                           today=as_of)  # fmt: skip
    service.record_payment(db, admin.id, q_b, _payment(1_500_000, received_on=date(far_year, 2, 3)),
                           today=as_of)  # fmt: skip
    service.record_payment(db, admin.id, feb_a, _payment(100_000, received_on=date(far_year, 2, 9)),
                           today=as_of)  # fmt: skip
    db.commit()

    result = service.metrics(db, admin.id, as_of=as_of)
    # Le jeu de test n'est pas seul en base : on vérifie l'écart dû à ces factures,
    # en mesurant d'abord le même indicateur sans elles (avant l'année dédiée : rien).
    # MRR couvrant le 10/02 : 350 000 + 2 000 000/3 + 1 000 000/12 = 1 100 000 exactement.
    assert result.mrr == 1_100_000
    assert result.arr == 13_200_000
    assert result.active_clients == 3
    # Encours : janvier A 413 000 + février A 313 000 + C 1 000 000 = 1 726 000.
    assert result.outstanding - _outstanding_outside(db, far_year) == 1_726_000
    # Échus au 10/02 : janvier A (413 000) et février A (313 000).
    assert result.overdue_count - _overdue_count_outside(db, far_year, as_of) == 2
    assert result.overdue_amount - _overdue_amount_outside(db, far_year, as_of) == 726_000
    # Encaissé en février : 1 500 000 + 100 000.
    assert result.collected_month == 1_600_000
    assert result.counts[InvoiceStatus.CANCELLED] >= 1


def _outside(year: int) -> Any:
    return func.extract("year", SubscriptionInvoice.issue_date) != year


def _outstanding_outside(db: Session, year: int) -> int:
    inv = SubscriptionInvoice
    return int(
        db.scalar(
            select(func.coalesce(func.sum(inv.amount_ttc - inv.paid_amount), 0)).where(
                inv.cancelled_at.is_(None), _outside(year)
            )
        )
        or 0
    )


def _overdue(year: int, as_of: date) -> Any:
    inv = SubscriptionInvoice
    return (
        inv.cancelled_at.is_(None),
        inv.paid_amount < inv.amount_ttc,
        inv.due_date < as_of,
        _outside(year),
    )


def _overdue_count_outside(db: Session, year: int, as_of: date) -> int:
    return int(db.scalar(select(func.count()).where(*_overdue(year, as_of))) or 0)


def _overdue_amount_outside(db: Session, year: int, as_of: date) -> int:
    inv = SubscriptionInvoice
    return int(
        db.scalar(
            select(func.coalesce(func.sum(inv.amount_ttc - inv.paid_amount), 0)).where(
                *_overdue(year, as_of)
            )
        )
        or 0
    )


# --- Droits : plateforme uniquement, runtime sans suppression ------------------------


def test_service_reserve_a_l_administration_plateforme(
    db: Session, make_user: Callable[..., UserFixture], company: CompanyFixture
) -> None:
    ordinary = make_user()
    with pytest.raises(ForbiddenError):
        service.create_invoice(db, ordinary.id, _invoice_input(company.id))
    with pytest.raises(ForbiddenError):
        service.metrics(db, ordinary.id, as_of=TODAY)
    db.rollback()


def test_le_runtime_ne_modifie_ni_ne_supprime_un_paiement(
    db: Session, admin: UserFixture, company: CompanyFixture
) -> None:
    invoice_id = _issue(db, admin, company.id)
    result = service.record_payment(db, admin.id, invoice_id, _payment(1_000), today=TODAY)
    db.commit()
    payment_id = result.payment.id
    for statement in (
        update(SubscriptionPayment).where(SubscriptionPayment.id == payment_id).values(amount=999),
        delete(SubscriptionPayment).where(SubscriptionPayment.id == payment_id),
        delete(SubscriptionInvoice).where(SubscriptionInvoice.id == invoice_id),
        update(SubscriptionInvoice)
        .where(SubscriptionInvoice.id == invoice_id)
        .values(amount_ttc=1),
    ):
        with pytest.raises(ProgrammingError, match="permission denied"):
            db.execute(statement)
        db.rollback()


# --- HTTP ----------------------------------------------------------------------------


def _admin_headers(client: TestClient, admin: UserFixture) -> dict[str, str]:
    return admin.headers(client)


def _invoice_body(company_id: uuid.UUID, **changes: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "company_id": str(company_id),
        "label": "Abonnement Kora Finance — Essentiel",
        "period_start": TODAY.replace(day=1).isoformat(),
        "period_months": 1,
        "issue_date": TODAY.isoformat(),
        "due_date": (TODAY + timedelta(days=10)).isoformat(),
        "amount_ht": "350000",
        "vat_rate_bp": 1800,
    }
    body.update(changes)
    return body


def test_parcours_http_complet_avec_pdf(
    client: TestClient, admin: UserFixture, company: CompanyFixture
) -> None:
    headers = _admin_headers(client, admin)
    created = client.post(f"{BASE}/invoices", headers=headers, json=_invoice_body(company.id))
    assert created.status_code == 201, created.text
    invoice = created.json()
    assert invoice["amount_ttc"] == "413000"
    assert invoice["status"] == "ISSUED"
    assert invoice["payments"] == []

    key = uuid.uuid4().hex
    body = {"amount": "13000", "method": "MOBILE_MONEY", "reference": "OM-778899",
            "received_on": TODAY.isoformat(), "idempotency_key": key}  # fmt: skip
    paid = client.post(f"{BASE}/invoices/{invoice['id']}/payments", headers=headers, json=body)
    assert paid.status_code == 201, paid.text
    assert paid.json()["replayed"] is False
    assert paid.json()["invoice"]["remaining"] == "400000"
    assert paid.json()["invoice"]["status"] == "PARTIALLY_PAID"
    replay = client.post(f"{BASE}/invoices/{invoice['id']}/payments", headers=headers, json=body)
    assert replay.status_code == 201
    assert replay.json()["replayed"] is True
    assert replay.json()["payment"]["id"] == paid.json()["payment"]["id"]
    over = client.post(
        f"{BASE}/invoices/{invoice['id']}/payments",
        headers=headers,
        json={**body, "amount": "400001", "idempotency_key": uuid.uuid4().hex},
    )
    assert over.status_code == 422

    detail = client.get(f"{BASE}/invoices/{invoice['id']}", headers=headers)
    assert detail.status_code == 200
    assert [p["receipt_number"] for p in detail.json()["payments"]] == [
        paid.json()["payment"]["receipt_number"]
    ]
    listing = client.get(
        f"{BASE}/invoices", headers=headers,
        params={"company_id": str(company.id), "status": "PARTIALLY_PAID"},
    )  # fmt: skip
    assert listing.status_code == 200
    assert [item["id"] for item in listing.json()["items"]] == [invoice["id"]]

    pdf = client.get(f"{BASE}/invoices/{invoice['id']}/pdf", headers=headers)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF-")
    assert pdf.headers["cache-control"] == "no-store"
    assert invoice["number"] in pdf.headers["content-disposition"]
    receipt = client.get(f"{BASE}/payments/{paid.json()['payment']['id']}/pdf", headers=headers)
    assert receipt.status_code == 200
    assert receipt.content.startswith(b"%PDF-")

    metrics = client.get(f"{BASE}/metrics", headers=headers)
    assert metrics.status_code == 200
    data = metrics.json()
    assert data["currency"] == "GNF"
    assert all(isinstance(data[k], str) for k in ("mrr", "arr", "outstanding", "overdue_amount"))
    assert {c["status"] for c in data["counts"]} == {s.value for s in InvoiceStatus}


def test_annulation_http_et_conflit(
    client: TestClient, admin: UserFixture, company: CompanyFixture
) -> None:
    headers = _admin_headers(client, admin)
    invoice = client.post(f"{BASE}/invoices", headers=headers, json=_invoice_body(company.id))
    url = f"{BASE}/invoices/{invoice.json()['id']}/cancellation"
    assert client.post(url, headers=headers, json={"reason": "court"}).status_code == 422
    done = client.post(url, headers=headers, json={"reason": "Client parti avant activation"})
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "CANCELLED"
    again = client.post(url, headers=headers, json={"reason": "Client parti avant activation"})
    assert again.status_code == 409


@pytest.mark.parametrize(
    "changes",
    [
        {"amount_ht": "350000.5"},
        {"vat_rate_bp": "1800"},
        {"issue_date": 1767225600},
        {"inconnu": True},
    ],
)
def test_corps_http_invalide(
    client: TestClient, admin: UserFixture, company: CompanyFixture, changes: dict[str, Any]
) -> None:
    response = client.post(
        f"{BASE}/invoices", headers=_admin_headers(client, admin),
        json=_invoice_body(company.id, **changes),
    )  # fmt: skip
    assert response.status_code == 422, (changes, response.text)


def test_routes_reservees_a_la_plateforme(
    client: TestClient,
    db: Session,
    admin: UserFixture,
    company: CompanyFixture,
    make_user: Callable[..., UserFixture],
) -> None:
    invoice_id = _issue(db, admin, company.id)
    payment = service.record_payment(db, admin.id, invoice_id, _payment(1_000), today=TODAY)
    db.commit()
    calls: list[tuple[str, str, dict[str, Any] | None]] = [
        ("GET", f"{BASE}/metrics", None),
        ("GET", f"{BASE}/invoices", None),
        ("POST", f"{BASE}/invoices", _invoice_body(company.id)),
        ("GET", f"{BASE}/invoices/{invoice_id}", None),
        ("GET", f"{BASE}/invoices/{invoice_id}/pdf", None),
        ("GET", f"{BASE}/payments/{payment.payment.id}/pdf", None),
        ("POST", f"{BASE}/invoices/{invoice_id}/payments",
         {"amount": "1", "method": "CASH", "received_on": TODAY.isoformat(),
          "idempotency_key": uuid.uuid4().hex}),
        ("POST", f"{BASE}/invoices/{invoice_id}/cancellation",
         {"reason": "Tentative non autorisée"}),
    ]  # fmt: skip
    # Le dirigeant du dossier facturé n'y accède pas davantage qu'un inconnu.
    for headers in (make_user().headers(client), company.headers):
        for method, url, body in calls:
            response = client.request(method, url, headers=headers, json=body)
            assert response.status_code == 403, (method, url, response.text)
    for method, url, body in calls:
        assert client.request(method, url, json=body).status_code == 401
    db.expire_all()
    assert db.get_one(SubscriptionInvoice, invoice_id).paid_amount == 1_000
    unknown = client.get(f"{BASE}/invoices/{uuid.uuid4()}", headers=_admin_headers(client, admin))
    assert unknown.status_code == 404


def test_idempotence_note_normalisee_et_modification_refusee(
    db: Session, admin: UserFixture, company: CompanyFixture
) -> None:
    invoice_id = _issue(db, admin, company.id)
    data = _payment(100_000, note="Règlement   vérifié")
    first = service.record_payment(db, admin.id, invoice_id, data, today=TODAY)
    db.commit()
    replay = service.record_payment(
        db,
        admin.id,
        invoice_id,
        _payment(100_000, idempotency_key=data.idempotency_key, note="Règlement vérifié"),
        today=TODAY,
    )
    assert replay.replayed
    assert replay.payment.id == first.payment.id
    db.commit()
    with pytest.raises(ConflictError):
        service.record_payment(
            db,
            admin.id,
            invoice_id,
            _payment(100_000, idempotency_key=data.idempotency_key, note="Autre note"),
            today=TODAY,
        )
    db.rollback()
    assert db.get_one(SubscriptionInvoice, invoice_id).paid_amount == 100_000
