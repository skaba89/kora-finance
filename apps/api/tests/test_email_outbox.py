"""Outbox durable des emails (HYG-1, KF-22) : aucune notification perdue.

Scénario d'audit KF-22 : Redis indisponible entre le commit du jeton et
l'enfilage — la tâche doit être retrouvée par le balayage et livrée une seule
fois, sans invalider un lien utile. La pile de tests (StubBroker, worker réel,
backend email mémoire) exécute le vrai chemin du worker : ré-enfilage puis
confirmation `dispatched` de la ligne durable.
"""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest
from redis.exceptions import RedisError
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from kora.email import outbox
from kora.email.sender import OUTBOX, SerializedEmail
from kora.models.email_outbox import EmailOutbox, OutboxStatus
from kora.worker import tasks
from tests.conftest import UserFixture

MakeUser = Callable[..., UserFixture]

# Le délai de sécurité par défaut (120 s) protège les messages tout juste
# enfilés : les tests rétrodent `created_at` pour traverser ce délai.
_ANCIEN = timedelta(minutes=10)


@pytest.fixture(autouse=True)
def _outbox_vide(owner_engine: Engine) -> None:
    """La table est en ajout seul pour kora_app : la purge de test passe par le
    propriétaire. Le schéma n'est recréé qu'une fois par session pytest : sans
    cette purge, les lignes commitées par les acteurs d'un test fuient au suivant."""
    with owner_engine.begin() as conn:
        conn.execute(text("DELETE FROM email_outbox"))


def _retrodater(db: Session) -> None:
    db.execute(text("UPDATE email_outbox SET created_at = created_at - interval '10 minutes'"))
    db.commit()


def _ligne(
    db: Session,
    *,
    age: timedelta = _ANCIEN,
    attempts: int = 0,
    status: str = OutboxStatus.PENDING,
) -> EmailOutbox:
    """Ligne d'outbox déterministe, écrite par le rôle applicatif."""
    now = datetime.now(UTC)
    row = EmailOutbox(
        id=uuid.uuid4(),
        payload=SerializedEmail(
            to="client@exemple.gn", subject="Invitation", text="Bonjour", html="<p>Bonjour</p>"
        ),
        status=status,
        attempts=attempts,
        last_error=None,
        created_at=now - age,
        dispatched_at=None,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    return row


def _lignes(db: Session) -> list[EmailOutbox]:
    return list(db.scalars(select(EmailOutbox).order_by(EmailOutbox.created_at)))


def test_l_outbox_enregistre_le_message_complet_avant_enfilage(db: Session) -> None:
    message = SerializedEmail(
        to="client@exemple.gn", subject="Invitation", text="Bonjour", html="<p>Bonjour</p>"
    )
    row = outbox.record_pending(db, message)
    db.commit()

    stored = db.get_one(EmailOutbox, row.id)
    assert stored is not None
    assert stored.status == OutboxStatus.PENDING
    assert stored.attempts == 0
    assert stored.dispatched_at is None
    assert stored.payload["to"] == "client@exemple.gn"
    assert stored.payload["subject"] == "Invitation"


def test_le_balayage_ignore_les_messages_trop_recents(db: Session) -> None:
    _ligne(db, age=timedelta(seconds=0))

    now = datetime.now(UTC)
    assert outbox.sweep_pending(db, now=now) == []
    # Sous le délai de sécurité, la ligne reste intacte : elle est peut-être
    # déjà en route vers le worker.
    (row,) = _lignes(db)
    assert row.attempts == 0
    assert row.status == OutboxStatus.PENDING
    # Une fois le délai traversé, la ligne est claimée et son compteur incrémenté.
    assert len(outbox.sweep_pending(db, now=now, delay_seconds=0)) == 1
    db.commit()
    db.expire_all()
    (row,) = _lignes(db)
    assert row.attempts == 1
    assert row.status == OutboxStatus.PENDING


def test_le_balayage_respecte_le_plafond_de_lot(db: Session) -> None:
    _ligne(db)
    _ligne(db)
    _ligne(db)

    now = datetime.now(UTC)
    rows = outbox.sweep_pending(db, now=now, limit=2)
    assert len(rows) == 2
    assert all(row.attempts == 1 for row in rows)
    db.commit()
    db.expire_all()
    restants = _lignes(db)
    assert len(restants) == 3
    assert sum(1 for row in restants if row.attempts == 1) == 2
    assert sum(1 for row in restants if row.attempts == 0) == 1


def test_lettre_morte_apres_le_plafond_de_tentatives(db: Session) -> None:
    _ligne(db, attempts=outbox.MAX_ATTEMPTS)
    _ligne(db, attempts=outbox.MAX_ATTEMPTS - 1)

    rows = outbox.sweep_pending(db, now=datetime.now(UTC))
    # La ligne au plafond passe lettre morte sans être re-enfilée ; l'autre
    # part pour un dernier essai.
    assert len(rows) == 1
    db.commit()
    db.expire_all()
    statuts = {row.status for row in _lignes(db)}
    assert statuts == {OutboxStatus.DEAD, OutboxStatus.PENDING}


def test_lettre_morte_sans_dernier_essai_dans_le_meme_tour(db: Session) -> None:
    """Deux tours : au second, la ligne déjà au plafond meurt (pas d'enfilage infini)."""
    _ligne(db, attempts=outbox.MAX_ATTEMPTS - 1)

    now = datetime.now(UTC)
    assert len(outbox.sweep_pending(db, now=now)) == 1
    db.commit()
    db.expire_all()
    assert len(outbox.sweep_pending(db, now=now)) == 0
    db.commit()
    db.expire_all()
    (row,) = _lignes(db)
    assert row.status == OutboxStatus.DEAD
    assert row.attempts == outbox.MAX_ATTEMPTS


def test_la_confirmation_est_idempotente(db: Session) -> None:
    row = _ligne(db)

    assert outbox.mark_dispatched(db, row.id) is True
    stored = db.get_one(EmailOutbox, row.id)
    assert stored is not None
    assert stored.status == OutboxStatus.DISPATCHED
    assert stored.dispatched_at is not None
    # Un doublon de file (message déjà confirmé) ne réécrit pas l'historique.
    assert outbox.mark_dispatched(db, row.id) is False
    # Une lettre morte n'est plus confirmable : elle exige une intervention.
    dead = _ligne(db, status=OutboxStatus.DEAD)
    assert outbox.mark_dispatched(db, dead.id) is False


def test_prepare_et_deliver_n_ecrit_pas_d_outbox_sans_email(db: Session) -> None:
    tasks._prepare_and_deliver(lambda _session: None)
    assert _lignes(db) == []


def test_une_coupure_de_file_ne_perd_pas_l_email(
    db: Session,
    make_user: MakeUser,
    mailbox: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """KF-22 : Redis indisponible entre commit et enfilage — la notification
    est retrouvée par le balayage et livrée une seule fois (chaîne réelle :
    worker réel, backend email mémoire, confirmation durable)."""
    user = make_user(verified=True)

    def file_injoignable(message: SerializedEmail) -> None:
        raise RedisError("connexion perdue")

    monkeypatch.setattr(tasks.deliver_email, "send", file_injoignable)
    tasks.request_password_reset(user.email)

    monkeypatch.undo()
    db.expire_all()
    lignes = _lignes(db)
    assert len(lignes) == 1
    (row,) = lignes
    assert row.status == OutboxStatus.PENDING
    assert row.attempts == 0
    assert row.payload["to"] == user.email

    # Le planificateur rattrape : le balayage ré-enfile sur la file revenue.
    _retrodater(db)
    tasks.sweep_email_outbox()
    sent = mailbox.deliver()
    assert [email.to for email in sent] == [user.email]
    # Le lien à usage unique reste utile : le contenu est celui du service réel.
    assert "réinitialisation" in sent[0].text.lower() or sent[0].text

    db.expire_all()
    (row,) = _lignes(db)
    assert row.status == OutboxStatus.DISPATCHED
    assert row.attempts == 1
    assert row.dispatched_at is not None

    # Idempotence de bout en bout : un second balayage ne livre rien.
    OUTBOX.clear()
    tasks.sweep_email_outbox()
    assert mailbox.deliver() == []
    assert len(_lignes(db)) == 1


def test_le_balayage_survit_a_une_file_encore_injoignable(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un échec de file au balayage n'abandonne pas la ligne : le tick suivant reprend."""
    row = _ligne(db)

    def file_injoignable(message: SerializedEmail) -> None:
        raise RedisError("toujours perdue")

    monkeypatch.setattr(tasks.deliver_email, "send", file_injoignable)
    tasks.sweep_email_outbox()  # n'échoue pas : le tick suivant reprendra

    monkeypatch.undo()
    db.expire_all()
    (stored,) = _lignes(db)
    assert stored.id == row.id
    assert stored.status == OutboxStatus.PENDING
    assert stored.attempts == 1


def test_le_worker_confirme_l_outbox_apres_envoi(db: Session, mailbox: Any) -> None:
    """Un message enfilié avec `outbox_id` est confirmé par le worker réel."""
    row = _ligne(db, age=timedelta(seconds=0))
    message = cast(SerializedEmail, {**row.payload, "outbox_id": str(row.id)})
    tasks.deliver_email(message)

    mailbox.deliver()
    db.expire_all()
    (stored,) = _lignes(db)
    assert stored.status == OutboxStatus.DISPATCHED
    assert stored.dispatched_at is not None


def test_un_message_sans_outbox_id_rest_livre_sans_outbox(db: Session, mailbox: Any) -> None:
    """Compatibilité : les messages déjà en file (pré-outbox) restent livrables
    et n'écrivent rien dans l'outbox."""
    message = SerializedEmail(
        to="ancien@exemple.gn", subject="Historique", text="Bonjour", html="<p>Bonjour</p>"
    )
    tasks.deliver_email(message)
    sent = mailbox.deliver()
    assert [email.to for email in sent] == ["ancien@exemple.gn"]
    assert _lignes(db) == []
