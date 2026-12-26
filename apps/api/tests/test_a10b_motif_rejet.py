"""A10b — rejet d'une proposition d'agent avec un motif facultatif.

Recette :
- motif conservé sans espaces de tête ni de fin, renvoyé par l'API (proposition et liste
  des rejets) et journalisé dans l'audit chaîné ;
- sans corps, ou motif vide : rejet sans motif, rien dans l'audit ;
- motif de plus de 500 caractères ou champ inconnu : 422, la proposition reste à décider ;
- la base refuse un motif sur une proposition qui n'est pas rejetée.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.models.agents import AiAgentProposal
from kora.models.audit import AuditEvent
from tests.conftest import CompanyFixture
from tests.test_a03b_outils import _context, _proposal, actif, catalogue  # noqa: F401
from tests.test_ai_automatismes import module_ia  # noqa: F401  (fixture)


def _url(company: CompanyFixture, proposal_id: object, action: str = "reject") -> str:
    return f"/api/v1/companies/{company.id}/ai/agent-proposals/{proposal_id}/{action}"


def _audit(db: Session, proposal_id: object) -> list[dict[str, object]]:
    return list(
        db.scalars(select(AuditEvent.payload).where(AuditEvent.entity_id == str(proposal_id))).all()
    )


def test_rejet_avec_motif_conserve_et_journalise(
    actif: CompanyFixture,  # noqa: F811
    db: Session,
    client: TestClient,
) -> None:
    _, proposal_id = _proposal(db, actif)
    response = client.post(
        _url(actif, proposal_id),
        json={"reason": "  Montant déjà rapproché à la main.  "},
        headers=actif.headers,
    )
    assert response.status_code == 200, response.text
    proposal = response.json()["proposal"]
    assert proposal["status"] == "REJECTED"
    assert proposal["decision_reason"] == "Montant déjà rapproché à la main."
    listing = client.get(
        f"/api/v1/companies/{actif.id}/ai/agent-proposals",
        params={"status": "REJECTED"},
        headers=actif.headers,
    ).json()
    assert [(p["id"], p["decision_reason"]) for p in listing["items"]] == [
        (str(proposal_id), "Montant déjà rapproché à la main.")
    ]
    bind_tenant(db, actif.id)
    (payload,) = _audit(db, proposal_id)
    assert payload["motif"] == "Montant déjà rapproché à la main."


@pytest.mark.parametrize("body", [None, {}, {"reason": None}, {"reason": "   "}])
def test_rejet_sans_motif(
    actif: CompanyFixture,  # noqa: F811
    db: Session,
    client: TestClient,
    body: dict[str, object] | None,
) -> None:
    _, proposal_id = _proposal(db, actif)
    if body is None:
        response = client.post(_url(actif, proposal_id), headers=actif.headers)
    else:
        response = client.post(_url(actif, proposal_id), json=body, headers=actif.headers)
    assert response.status_code == 200, response.text
    assert response.json()["proposal"]["decision_reason"] is None
    bind_tenant(db, actif.id)
    (payload,) = _audit(db, proposal_id)
    assert "motif" not in payload


@pytest.mark.parametrize("body", [{"reason": "x" * 501}, {"reason": "ok", "autre": 1}])
def test_motif_invalide_refuse_sans_decision(
    actif: CompanyFixture,  # noqa: F811
    db: Session,
    client: TestClient,
    body: dict[str, object],
) -> None:
    _, proposal_id = _proposal(db, actif)
    response = client.post(_url(actif, proposal_id), json=body, headers=actif.headers)
    assert response.status_code == 422
    bind_tenant(db, actif.id)
    db.expire_all()
    assert db.get_one(AiAgentProposal, proposal_id).status == "PENDING"
    assert _audit(db, proposal_id) == []
    # 500 caractères exactement : accepté.
    ok = client.post(_url(actif, proposal_id), json={"reason": "y" * 500}, headers=actif.headers)
    assert ok.status_code == 200, ok.text


def test_base_refuse_un_motif_hors_rejet(
    actif: CompanyFixture,  # noqa: F811
    db: Session,
) -> None:
    _, proposal_id = _proposal(db, actif)
    bind_tenant(db, actif.id)
    proposal = db.get_one(AiAgentProposal, proposal_id)
    proposal.decision_reason = "motif sur une proposition à décider"
    with pytest.raises(IntegrityError, match="reason_only_rejected"):
        db.flush()
    db.rollback()
