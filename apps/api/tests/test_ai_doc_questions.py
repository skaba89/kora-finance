"""Assistant IA A09 — questions sur les pièces du dossier (recherche plein texte).

Base PostgreSQL (RLS forcée), Redis et worker Dramatiq réels ; le moteur IA est
remplacé par un double (aucun appel sortant).

Règles vérifiées : module du dossier exigé, recherche plein texte sans accents sur le
texte reconnu des pièces du **seul** dossier, l'IA ne reçoit que des passages bornés
(jamais une pièce d'un autre dossier), sans passage trouvé l'IA n'est pas appelée,
citations et chiffres contrôlés, audit sans la question, historique propre à chaque
personne, lecteur autorisé (lecture seule)."""

import hashlib
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from kora.ai import claude, doc_answering
from kora.db.tenant import bind_tenant
from kora.models.ai import AttachmentReading, ReadingStatus
from kora.models.attachments import Attachment
from kora.models.common import utcnow
from kora.models.identity import CompanyMembership
from kora.tenancy.roles import Role
from tests.conftest import Mailbox
from tests.ledger_helpers import Ledger
from tests.test_ai_automatismes import ledger, module_ia, services  # noqa: F401
from tests.test_ai_propositions import DRAFT

BAIL = (
    "CONTRAT DE BAIL COMMERCIAL. Article 7 - Préavis : chaque partie peut résilier le "
    "bail moyennant un préavis de trois mois notifié par lettre recommandée. "
    "Article 9 - Loyer : le loyer mensuel est fixé à 4 500 000 GNF."
)
SECRET_AUTRE = "Contrat confidentiel de l'autre dossier : préavis de six mois."


class _FakeEngine:
    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.answer: dict[str, Any] = {
            "answerable": True,
            "answer": "Le préavis est de trois mois, par lettre recommandée.",
            "citations": ["E1"],
        }

    def structured(self, **kwargs: Any) -> claude.Structured[Any]:
        assert kwargs["schema"] is doc_answering.DocAnswer
        assert kwargs["system"] == doc_answering.SYSTEM
        self.prompts.append(kwargs["user"])
        return claude.Structured(
            value=doc_answering.DocAnswer(**self.answer),
            model="claude-opus-5-5",
            input_tokens=400,
            output_tokens=60,
        )


@pytest.fixture
def ia(monkeypatch: pytest.MonkeyPatch) -> _FakeEngine:
    fake = _FakeEngine()
    monkeypatch.setattr(claude, "structured", fake.structured)
    return fake


def _piece_lue(db: Session, book: Ledger, contenu: str, nom: str = "bail.pdf") -> uuid.UUID:
    entry_id = book.create(DRAFT).json()["id"]
    bind_tenant(db, book.company.id)
    attachment = Attachment(
        tenant_id=book.company.id,
        entry_id=uuid.UUID(entry_id),
        filename=nom,
        content_type="application/pdf",
        size_bytes=100,
        sha256=hashlib.sha256(contenu.encode()).hexdigest(),
        storage_key=f"essai/{uuid.uuid4()}",
        wrapped_key=b"cle-enveloppee-factice",
        uploaded_by_user_id=book.company.owner.id,
    )
    db.add(attachment)
    db.flush()
    db.add(
        AttachmentReading(
            tenant_id=book.company.id,
            attachment_id=attachment.id,
            status=ReadingStatus.SUCCEEDED,
            text=contenu,
            requested_by_user_id=book.company.owner.id,
            completed_at=utcnow(),
        )
    )
    db.commit()
    return attachment.id


def _ask(
    client: TestClient, book: Ledger, question: str, headers: dict[str, str] | None = None
) -> Any:
    return client.post(
        f"{book.base}/ai/doc-questions",
        headers=headers or book.company.headers,
        json={"question": question},
    )


def _run(client: TestClient, book: Ledger, mailbox: Mailbox, question: str) -> dict[str, Any]:
    asked = _ask(client, book, question)
    assert asked.status_code == 202, asked.text
    assert asked.json()["status"] == "pending"
    mailbox.deliver()
    got = client.get(
        f"{book.base}/ai/doc-questions/{asked.json()['id']}", headers=book.company.headers
    )
    assert got.status_code == 200, got.text
    return dict(got.json())


@pytest.mark.usefixtures("services")
def test_reponse_citee_depuis_la_piece_du_dossier(
    *,
    db: Session,
    client: TestClient,
    ledger: Ledger,  # noqa: F811
    make_company: Any,
    module_ia: Any,  # noqa: F811
    ia: _FakeEngine,
    mailbox: Mailbox,
) -> None:
    attachment_id = _piece_lue(db, ledger, BAIL)
    autre = Ledger(client, make_company())
    module_ia(autre.company, True)
    _piece_lue(db, autre, SECRET_AUTRE, "autre.pdf")

    out = _run(client, ledger, mailbox, "Quel est le preavis du bail ?")

    assert out["status"] == "succeeded"
    result = out["result"]
    assert result["answer"].startswith("Le préavis est de trois mois")
    (citation,) = result["citations"]
    assert citation["attachment_id"] == str(attachment_id)
    assert citation["filename"] == "bail.pdf"
    assert "Préavis" in citation["excerpt"]
    # L'IA n'a vu que des passages du dossier, jamais l'autre dossier.
    (prompt,) = ia.prompts
    assert "trois mois" in prompt
    assert "six mois" not in prompt
    assert "confidentiel" not in prompt


@pytest.mark.usefixtures("services")
def test_rien_trouve_sans_appel_a_l_ia(
    db: Session,
    client: TestClient,
    ledger: Ledger,  # noqa: F811
    ia: _FakeEngine,
    mailbox: Mailbox,
) -> None:
    _piece_lue(db, ledger, BAIL)
    out = _run(client, ledger, mailbox, "Quelle est la garantie décennale ?")
    assert out["status"] == "succeeded"
    assert out["result"] == {"answer": None, "citations": [], "checks": ["rien_trouve"]}
    assert ia.prompts == []


@pytest.mark.usefixtures("services")
def test_chiffre_invente_ecarte(
    db: Session,
    client: TestClient,
    ledger: Ledger,  # noqa: F811
    ia: _FakeEngine,
    mailbox: Mailbox,
) -> None:
    _piece_lue(db, ledger, BAIL)
    ia.answer = {
        "answerable": True,
        "answer": "Le loyer est de 9 000 000 GNF.",
        "citations": ["E1"],
    }
    out = _run(client, ledger, mailbox, "Quel est le loyer mensuel ?")
    assert out["result"]["answer"] is None
    assert "chiffre_non_trouve" in out["result"]["checks"]


@pytest.mark.usefixtures("services")
def test_module_ia_exige(
    db: Session,
    client: TestClient,
    ledger: Ledger,  # noqa: F811
    module_ia: Any,  # noqa: F811
) -> None:
    module_ia(ledger.company, False)
    asked = _ask(client, ledger, "Quel est le préavis ?")
    assert asked.status_code == 403, asked.text


@pytest.mark.usefixtures("services")
def test_question_sans_mot_utile_refusee(
    client: TestClient,
    ledger: Ledger,  # noqa: F811
) -> None:
    asked = _ask(client, ledger, "Qu'est-ce que c'est ?")
    assert asked.status_code == 422, asked.text


@pytest.mark.usefixtures("services")
def test_audit_sans_la_question_et_historique_personnel(
    *,
    db: Session,
    client: TestClient,
    ledger: Ledger,  # noqa: F811
    make_user: Any,
    ia: _FakeEngine,
    mailbox: Mailbox,
) -> None:
    _piece_lue(db, ledger, BAIL)
    _run(client, ledger, mailbox, "Quel est le preavis du bail ?")
    bind_tenant(db, ledger.company.id)
    payloads = (
        db.execute(
            text(
                "SELECT payload::text FROM audit_events "
                "WHERE action = 'ai_doc_question.requested' AND tenant_id = :t"
            ),
            {"t": ledger.company.id},
        )
        .scalars()
        .all()
    )
    assert payloads
    assert all("preavis" not in p and "bail" not in p for p in payloads)

    lecteur = make_user()
    bind_tenant(db, None)
    db.add(
        CompanyMembership(company_id=ledger.company.id, user_id=lecteur.id, role=Role.PME_LECTEUR)
    )
    db.commit()
    headers = lecteur.headers(client)
    assert client.get(f"{ledger.base}/ai/doc-questions", headers=headers).json() == []
    asked = _ask(client, ledger, "Quel est le préavis ?", headers=headers)
    assert asked.status_code == 202, asked.text
    mine = client.get(f"{ledger.base}/ai/doc-questions", headers=headers).json()
    assert [q["question"] for q in mine] == ["Quel est le préavis ?"]
    # Lecture seule : la pièce lue du dossier est intacte (vue sous la RLS du dossier).
    bind_tenant(db, ledger.company.id)
    db.expire_all()
    texts = db.execute(select(AttachmentReading.text)).scalars().all()
    assert texts == [BAIL]
