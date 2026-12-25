"""A04 — premier agent : préparation d'une pièce (lecture puis proposition) en exécution
durable.

Recette :
- orchestrateur actif + déclenchement du dossier : le dépôt crée une exécution (pas de
  tâches de fond 7F1) ; l'agent lit puis propose, finit « à revoir », budget respecté ;
- appliquer la proposition au brouillon (chemin humain 7B) clôt la revue ;
- une seule génération à la fois : jeton occupé = réessai différé, aucun appel ;
- erreur passagère de la passerelle = réessai ; erreur définitive = échec ; une reprise
  ne relit pas une pièce déjà lue ;
- plafond du jour atteint : rien n'est créé ; orchestrateur coupé : 7F1 inchangé.

Le stockage S3 est remplacé par une lecture en mémoire (le contenu n'est pas l'objet
de ces tests) ; la passerelle et le modèle sont simulés comme dans 7B et 7F.
"""

import hashlib
import uuid
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.ai import automation, claude, gateway
from kora.ai.agents import executor, pieces, runs, slot
from kora.attachments import service as attachments_service
from kora.core.config import get_settings
from kora.core.redis import get_redis
from kora.db.tenant import bind_tenant
from kora.models.agents import AiAgentRun, RunStatus
from kora.models.ai import AiProposal, AttachmentReading, ProposalStatus, ReadingStatus
from kora.models.attachments import Attachment
from tests.ledger_helpers import Ledger
from tests.test_ai_automatismes import _set, ia, ledger, module_ia, services  # noqa: F401
from tests.test_ai_propositions import DRAFT, OCR_TEXT, PDF, _appliquer, _taches

Fake = Any


@pytest.fixture(autouse=True)
def _orchestrateur(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_agents_enabled", True)
    monkeypatch.setattr(settings, "ai_agents_window_start_hour", 0)
    monkeypatch.setattr(settings, "ai_agents_window_end_hour", 24)
    get_redis().delete(slot.KEY)


@pytest.fixture
def stockage(monkeypatch: pytest.MonkeyPatch) -> None:
    def read(session: Session, company_id: uuid.UUID, attachment_id: uuid.UUID) -> Any:
        attachment = session.execute(
            select(Attachment).where(
                Attachment.id == attachment_id, Attachment.tenant_id == company_id
            )
        ).scalar_one()
        session.expunge(attachment)
        session.rollback()
        return attachment, PDF

    monkeypatch.setattr(attachments_service, "read", read)


def _piece(db: Session, ledger: Ledger) -> tuple[str, uuid.UUID]:  # noqa: F811
    entry_id = ledger.create(DRAFT).json()["id"]
    bind_tenant(db, ledger.company.id)
    attachment = Attachment(
        tenant_id=ledger.company.id,
        entry_id=uuid.UUID(entry_id),
        filename="facture-edg.pdf",
        content_type="application/pdf",
        size_bytes=len(PDF),
        sha256=hashlib.sha256(PDF).hexdigest(),
        storage_key=f"essai/{uuid.uuid4()}",
        wrapped_key=b"cle-enveloppee-factice",
        uploaded_by_user_id=ledger.company.owner.id,
    )
    db.add(attachment)
    db.commit()
    return entry_id, attachment.id


def _deposer(db: Session, ledger: Ledger, attachment_id: uuid.UUID) -> bool:  # noqa: F811
    bind_tenant(db, ledger.company.id)
    return automation.after_attachment_added(
        db,
        company_id=ledger.company.id,
        user_id=ledger.company.owner.id,
        ip_address=None,
        attachment_id=attachment_id,
    )


def _run(db: Session, company_id: uuid.UUID, attachment_id: uuid.UUID) -> AiAgentRun:
    bind_tenant(db, company_id)
    db.expire_all()
    return db.execute(
        select(AiAgentRun).where(AiAgentRun.subject_key == pieces.subject(attachment_id))
    ).scalar_one()


def _execute(db: Session, company_id: uuid.UUID, run: AiAgentRun) -> str | None:
    bind_tenant(db, company_id)
    db.expire_all()  # la prise relit l'exécution ; pas de copie périmée en mémoire
    return executor.execute(db, company_id, run.id, "w-a04")


def test_depot_puis_preparation_durable_et_application(
    db: Session,
    ledger: Ledger,  # noqa: F811
    services: None,  # noqa: F811
    ia: Fake,  # noqa: F811
    stockage: None,
) -> None:
    assert _set(ledger, draft=True).status_code == 200
    entry_id, attachment_id = _piece(db, ledger)
    before = _taches()
    assert _deposer(db, ledger, attachment_id)
    assert _taches() == before  # ni lecture ni proposition en tâche de fond (7F1)
    run = _run(db, ledger.company.id, attachment_id)
    assert run.status == RunStatus.QUEUED
    assert run.input_snapshot == {"attachment_id": str(attachment_id), "entry_id": entry_id}
    # Déposer deux fois la même pièce ne crée pas une seconde exécution.
    assert not _deposer(db, ledger, attachment_id)

    assert _execute(db, ledger.company.id, run) == RunStatus.WAITING_REVIEW
    run = _run(db, ledger.company.id, attachment_id)
    assert (run.steps_used, run.calls_used) == (2, 2)
    assert get_redis().get(slot.KEY) is None  # jeton rendu
    reading_row = db.execute(select(AttachmentReading)).scalar_one()
    assert reading_row.status == ReadingStatus.SUCCEEDED
    assert reading_row.text == OCR_TEXT
    proposal = db.execute(select(AiProposal)).scalar_one()
    assert proposal.status == ProposalStatus.SUCCEEDED
    assert len(ia.schemas) == 1

    # L'écran de revue mène à l'écriture où la personne vérifie et applique.
    listed = ledger.client.get(f"{ledger.base}/ai/agent-runs", headers=ledger.company.headers)
    assert listed.status_code == 200
    assert [r["entry_id"] for r in listed.json()["items"]] == [entry_id]

    applied = _appliquer(ledger, str(attachment_id))
    assert applied.status_code == 200, applied.text
    assert _run(db, ledger.company.id, attachment_id).status == RunStatus.SUCCEEDED


@pytest.mark.usefixtures("services", "ia", "stockage")
def test_une_generation_a_la_fois(
    db: Session,
    ledger: Ledger,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _set(ledger, draft=True).status_code == 200
    _, attachment_id = _piece(db, ledger)
    assert _deposer(db, ledger, attachment_id)
    calls: list[int] = []
    monkeypatch.setattr(gateway, "extract", lambda *args: calls.append(1))
    get_redis().set(slot.KEY, "autre-generation", ex=60)
    run = _run(db, ledger.company.id, attachment_id)
    assert _execute(db, ledger.company.id, run) == RunStatus.QUEUED
    run = _run(db, ledger.company.id, attachment_id)
    assert run.last_error_code == "generation_busy"
    assert calls == []
    assert get_redis().get(slot.KEY) == b"autre-generation"  # jamais rendu par un autre


@pytest.mark.usefixtures("services", "ia", "stockage")
def test_erreur_passagere_de_lecture_reessayee(
    db: Session,
    ledger: Ledger,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _set(ledger, draft=True).status_code == 200
    _, attachment_id = _piece(db, ledger)
    assert _deposer(db, ledger, attachment_id)
    reads: list[int] = []

    def flaky(*args: Any) -> gateway.Extraction:
        reads.append(1)
        if len(reads) == 1:
            raise gateway.GatewayError("unavailable")
        return gateway.Extraction(text=OCR_TEXT, pages=1, confidence_pct=91, method="tesseract")

    monkeypatch.setattr(gateway, "extract", flaky)
    run = _run(db, ledger.company.id, attachment_id)
    assert _execute(db, ledger.company.id, run) == RunStatus.QUEUED
    run = _run(db, ledger.company.id, attachment_id)
    assert run.last_error_code == "unavailable"
    db.execute(
        AiAgentRun.__table__.update()
        .where(AiAgentRun.id == run.id)
        .values(not_before=run.created_at)
    )
    db.commit()
    assert _execute(db, ledger.company.id, run) == RunStatus.WAITING_REVIEW
    assert reads == [1, 1]
    run = _run(db, ledger.company.id, attachment_id)
    assert (run.attempts, run.steps_used, run.calls_used) == (2, 3, 3)


@pytest.mark.usefixtures("services", "ia", "stockage")
def test_reprise_ne_relit_pas_une_piece_deja_lue(
    db: Session,
    ledger: Ledger,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _set(ledger, draft=True).status_code == 200
    _, attachment_id = _piece(db, ledger)
    assert _deposer(db, ledger, attachment_id)
    reads: list[int] = []
    real_extract = gateway.extract

    def counted(*args: Any) -> gateway.Extraction:
        reads.append(1)
        return real_extract(*args)

    monkeypatch.setattr(gateway, "extract", counted)
    real_structured = claude.structured

    def busy(**kwargs: Any) -> Any:
        raise claude.ClaudeError("busy")

    monkeypatch.setattr(claude, "structured", busy)
    run = _run(db, ledger.company.id, attachment_id)
    assert _execute(db, ledger.company.id, run) == RunStatus.QUEUED
    assert _run(db, ledger.company.id, attachment_id).last_error_code == "busy"
    monkeypatch.setattr(claude, "structured", real_structured)
    db.execute(
        AiAgentRun.__table__.update()
        .where(AiAgentRun.id == run.id)
        .values(not_before=run.created_at)
    )
    db.commit()
    assert _execute(db, ledger.company.id, run) == RunStatus.WAITING_REVIEW
    assert reads == [1]  # lecture réussie gardée : seule la proposition est refaite


@pytest.mark.usefixtures("services", "ia", "stockage")
def test_erreur_definitive_echoue_sans_reessai(
    db: Session,
    ledger: Ledger,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _set(ledger, draft=True).status_code == 200
    _, attachment_id = _piece(db, ledger)
    assert _deposer(db, ledger, attachment_id)

    def broken(*args: Any) -> gateway.Extraction:
        raise gateway.GatewayError("invalid_response")

    monkeypatch.setattr(gateway, "extract", broken)
    run = _run(db, ledger.company.id, attachment_id)
    assert _execute(db, ledger.company.id, run) == RunStatus.FAILED
    assert _run(db, ledger.company.id, attachment_id).last_error_code == "invalid_response"


def test_plafond_du_jour_et_coupe_circuit(
    db: Session,
    ledger: Ledger,  # noqa: F811
    services: None,  # noqa: F811
    ia: Fake,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _set(ledger, draft=True).status_code == 200
    monkeypatch.setattr(get_settings(), "ai_agents_daily_runs_per_dossier", 1)
    _, first = _piece(db, ledger)
    _, second = _piece(db, ledger)
    assert _deposer(db, ledger, first)
    assert not _deposer(db, ledger, second)  # plafond : rien de créé, journalisé
    bind_tenant(db, ledger.company.id)
    assert db.execute(select(AiAgentRun.subject_key)).scalars().all() == [pieces.subject(first)]
    # Orchestrateur coupé : le déclenchement 7F1 reprend son chemin (lecture en file).
    monkeypatch.setattr(get_settings(), "ai_agents_enabled", False)
    _, third = _piece(db, ledger)
    before = len(_taches())
    assert _deposer(db, ledger, third)
    assert len(_taches()) == before + 1
    monkeypatch.setattr(get_settings(), "ai_agents_enabled", True)
    bind_tenant(db, ledger.company.id)
    with pytest.raises(runs.QuotaExceeded):
        executor.submit(
            db, ledger.company.id, pieces.spec(third, uuid.uuid4(), ledger.company.owner.id)
        )
    db.rollback()
