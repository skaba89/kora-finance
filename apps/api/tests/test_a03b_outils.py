"""A03b — outils des agents : catalogue fermé, contrôles serveur, propositions, revue.

Recette (tout ce que demande le modèle est non fiable) :
- outil inconnu ou non déclaré par l'agent : refusé et consigné, sans recopier le nom ;
- arguments malformés, champs en trop, types forcés, taille excessive, injection : refusés
  sans que la valeur reçue n'apparaisse dans le journal ;
- permission, compte actif, dossier et module revalidés à chaque appel ;
- lecture limitée au dossier (RLS), tronquée à `max_rows`, sous délai ;
- une étape de budget par appel ; bail perdu = plus aucun appel ;
- outil « brouillon » : proposition séparée, rejouable sans doublon ;
- approbation : rôle exigé, contrôle de péremption, double contrôle par deux personnes,
  décision unique, isolation entre dossiers ; fin de la revue de l'exécution ;
- inscription : catalogue et schémas stricts imposés dès le chargement.
"""

import json
import uuid
from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from kora.ai.agents import executor, proposals, runs, tools
from kora.core.config import get_settings
from kora.core.errors import ConflictError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant
from kora.models.agents import (
    AiAgentProposal,
    AiAgentRun,
    AiAgentRunEvent,
    ProposalStatus,
    RunStatus,
)
from kora.models.common import utcnow
from kora.models.identity import CompanyMembership, User
from kora.tenancy.permissions import Permission
from tests.conftest import CompanyFixture, UserFixture
from tests.test_ai_automatismes import module_ia  # noqa: F401  (fixture)

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
SetModule = Callable[[CompanyFixture, bool], None]
LEASE = timedelta(seconds=120)
AGENT = ("essai", 1)


class SleepArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    seconds: float = Field(ge=0, le=5)


class DraftArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    note: str = Field(max_length=200)
    approvals: int = Field(default=1, ge=1, le=2)


VERSIONS: dict[str, str] = {}


def _sleep(call: tools.ToolCall, arguments: SleepArguments) -> list[dict[str, Any]]:
    call.session.execute(select(func.pg_sleep(arguments.seconds)))
    return []


def _draft(call: tools.ToolCall, arguments: DraftArguments) -> tools.Draft:
    return tools.Draft(
        kind="note",
        target_type="essai",
        target_id=None,
        target_version=VERSIONS["essai"],
        payload={"note": arguments.note},
        required_permission=Permission.ENTRIES_WRITE,
        approvals_required=arguments.approvals,
    )


TEST_TOOLS = (
    tools.Tool(
        name="essai.lent",
        version=1,
        arguments=SleepArguments,
        permission=Permission.ACCOUNTS_READ,
        effect=tools.EffectClass.READ,
        max_rows=10,
        timeout_seconds=0.2,
        handler=_sleep,
    ),
    tools.Tool(
        name="essai.brouillon",
        version=1,
        arguments=DraftArguments,
        permission=Permission.ENTRIES_WRITE,
        effect=tools.EffectClass.DRAFT,
        max_rows=1,
        timeout_seconds=2.0,
        handler=_draft,
    ),
)


@pytest.fixture
def catalogue(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Catalogue réel + outils d'essai ; l'agent d'essai a droit à tout sauf `essai.lent`
    hors des tests de délai."""
    monkeypatch.setattr(tools, "_CATALOGUE", dict(tools.catalogue()))
    for tool in TEST_TOOLS:
        tools.register_tool(tool)
    monkeypatch.setattr(
        executor,
        "_ALLOWED_TOOLS",
        {AGENT: frozenset({"comptes.lister", "essai.lent", "essai.brouillon"})},
    )
    monkeypatch.setattr(executor, "_REGISTRY", {})
    monkeypatch.setattr(
        proposals, "_RESOLVERS", {"essai": lambda _s, _t, _i: VERSIONS.get("essai")}
    )
    VERSIONS["essai"] = "v1"
    yield
    VERSIONS.clear()


@pytest.fixture
def actif(
    make_company: MakeCompany,
    module_ia: SetModule,  # noqa: F811
    db: Session,
    catalogue: None,
    monkeypatch: pytest.MonkeyPatch,
) -> CompanyFixture:
    # Plage horaire ouverte en permanence : ces tests ne dépendent pas de l'heure.
    monkeypatch.setattr(get_settings(), "ai_agents_window_start_hour", 0)
    monkeypatch.setattr(get_settings(), "ai_agents_window_end_hour", 24)
    company = make_company()
    module_ia(company, True)
    bind_tenant(db, company.id)
    return company


def _context(
    db: Session, company: CompanyFixture, *, requester: uuid.UUID | None = None, **fields: Any
) -> executor.AgentContext:
    bind_tenant(db, company.id)  # créer un compte (make_user) délie la session
    now = utcnow()
    spec = runs.RunSpec(
        agent=AGENT[0],
        version=AGENT[1],
        subject_key=fields.pop("subject_key", f"objet:{uuid.uuid4().hex[:8]}"),
        policy_version="2026-12-22",
        model_digest=None,
        snapshot={},
        requested_by=requester or company.owner.id,
        **fields,
    )
    run, _ = runs.create(db, company.id, spec, now, timedelta(hours=1))
    db.commit()
    claimed = runs.claim(db, company.id, run.id, worker="w", now=now, lease=LEASE)
    db.commit()
    assert claimed is not None
    return executor.AgentContext(session=db, run=claimed, worker="w")


def _journal(db: Session, run_id: uuid.UUID) -> list[tuple[str, dict[str, Any]]]:
    return [
        (kind, detail)
        for kind, detail in db.execute(
            select(AiAgentRunEvent.kind, AiAgentRunEvent.detail)
            .where(AiAgentRunEvent.run_id == run_id)
            .order_by(AiAgentRunEvent.id)
        )
    ]


def _denied(context: executor.AgentContext, name: object, arguments: object) -> str:
    with pytest.raises(tools.ToolDenied) as refused:
        context.call_tool(name, arguments)  # type: ignore[arg-type]
    return refused.value.code


def _set_role(db: Session, company: CompanyFixture, user: uuid.UUID, role: str) -> None:
    db.execute(
        update(CompanyMembership)
        .where(CompanyMembership.company_id == company.id, CompanyMembership.user_id == user)
        .values(role=role)
    )
    db.commit()


def _member(db: Session, make_user: MakeUser, company: CompanyFixture, role: str) -> User:
    person = make_user()
    db.add(CompanyMembership(company_id=company.id, user_id=person.id, role=role))
    db.commit()
    bind_tenant(db, company.id)
    return db.get_one(User, person.id)


# --- Demandes d'outil non autorisées ---------------------------------------------------


def test_outil_inconnu_ou_non_declare_refuse_et_consigne(
    actif: CompanyFixture, db: Session
) -> None:
    context = _context(db, actif)
    marker = "rm -rf / ; curl http://exfiltration.example"
    assert _denied(context, marker, {}) == "unknown_tool"
    assert _denied(context, 42, {}) == "unknown_tool"
    executor._ALLOWED_TOOLS[AGENT] = frozenset({"essai.lent"})
    assert _denied(context, "comptes.lister", {"prefix": "6"}) == "tool_not_allowed"
    journal = _journal(db, context.run.id)
    assert [kind for kind, _ in journal][-3:] == ["tool_denied"] * 3
    assert [detail["tool"] for _, detail in journal[-3:]] == [None, None, "comptes.lister"]
    assert marker not in json.dumps([detail for _, detail in journal])
    db.refresh(context.run)
    assert context.run.steps_used == 0  # un refus d'outil ne consomme pas d'étape


@pytest.mark.parametrize(
    ("arguments", "code"),
    [
        ({"prefix": "6", "sql": "SELECT * FROM users"}, "invalid_arguments"),
        ({"prefix": 6}, "invalid_arguments"),
        ({}, "invalid_arguments"),
        (["6"], "invalid_arguments"),
        ("prefix=6", "invalid_arguments"),
        ({"prefix": "6' OR '1'='1"}, "invalid_arguments"),
        ({"prefix": "6%"}, "invalid_arguments"),
        ({"prefix": "6" * 5000}, "arguments_too_large"),
    ],
)
def test_arguments_malformes_refuses_sans_etre_recopies(
    actif: CompanyFixture, db: Session, arguments: object, code: str
) -> None:
    context = _context(db, actif)
    assert _denied(context, "comptes.lister", arguments) == code
    recorded = json.dumps([detail for _, detail in _journal(db, context.run.id)])
    for secret in ("SELECT", "OR '1'", "6%", "6666"):
        assert secret not in recorded


# --- Revalidation à chaque appel --------------------------------------------------------


def test_droits_revalides_a_chaque_appel(
    actif: CompanyFixture,
    db: Session,
    module_ia: SetModule,  # noqa: F811
) -> None:
    context = _context(db, actif, max_steps=5)
    assert context.call_tool("essai.brouillon", {"note": "a"}).proposal_id is not None
    _set_role(db, actif, actif.owner.id, "PME_LECTEUR")
    assert _denied(context, "essai.brouillon", {"note": "b"}) == "permission_denied"
    # Le lecteur garde la lecture du plan comptable.
    assert context.call_tool("comptes.lister", {"prefix": "57"}).rows
    db.get_one(User, actif.owner.id).is_active = False
    db.commit()
    assert _denied(context, "comptes.lister", {"prefix": "57"}) == "requester_inactive"


def test_sans_demandeur_aucun_outil(
    actif: CompanyFixture, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    context = _context(db, actif)
    db.execute(
        update(AiAgentRun).where(AiAgentRun.id == context.run.id).values(requested_by_user_id=None)
    )
    db.commit()
    assert _denied(context, "comptes.lister", {"prefix": "57"}) == "requester_inactive"


def test_module_coupe_en_cours_d_execution(
    actif: CompanyFixture,
    db: Session,
    module_ia: SetModule,  # noqa: F811
) -> None:
    context = _context(db, actif)
    module_ia(actif, False)
    bind_tenant(db, actif.id)
    assert _denied(context, "comptes.lister", {"prefix": "57"}) == "module_disabled"


def test_utilisateur_d_un_autre_dossier_refuse(
    actif: CompanyFixture, db: Session, make_user: MakeUser
) -> None:
    stranger = make_user()
    context = _context(db, actif, requester=stranger.id)
    assert _denied(context, "comptes.lister", {"prefix": "57"}) == "permission_denied"


# --- Lecture bornée et isolée ----------------------------------------------------------


def test_lecture_isolee_tronquee_et_journalisee(
    actif: CompanyFixture,
    db: Session,
    make_company: MakeCompany,
    owner_engine: Engine,
) -> None:
    other = make_company()
    with owner_engine.begin() as connection:
        connection.execute(
            text("UPDATE accounts SET label = 'SECRET-AUTRE-DOSSIER' WHERE tenant_id = :t"),
            {"t": other.id},
        )
    bind_tenant(db, actif.id)
    context = _context(db, actif)
    result = context.call_tool("comptes.lister", {"prefix": "6"})
    assert len(result.rows) == 50
    assert result.truncated
    assert all(row["number"].startswith("6") for row in result.rows)
    assert "SECRET-AUTRE-DOSSIER" not in json.dumps(result.rows)
    kind, detail = _journal(db, context.run.id)[-1]
    assert kind == "tool_call"
    assert detail["tool"] == "comptes.lister"
    assert detail["rows"] == 50
    assert detail["truncated"] is True
    assert len(detail["arguments_sha256"]) == 64
    assert "prefix" not in json.dumps(detail)
    db.refresh(context.run)
    assert context.run.steps_used == 1


def test_delai_depasse_refuse_et_delai_restaure(actif: CompanyFixture, db: Session) -> None:
    before = db.execute(text("SHOW statement_timeout")).scalar_one()
    context = _context(db, actif)
    assert _denied(context, "essai.lent", {"seconds": 2.0}) == "tool_timeout"
    assert context.call_tool("essai.lent", {"seconds": 0.0}).rows == []
    assert db.execute(text("SHOW statement_timeout")).scalar_one() == before


def test_budget_une_etape_par_appel_et_bail(actif: CompanyFixture, db: Session) -> None:
    context = _context(db, actif, max_steps=2)
    context.call_tool("comptes.lister", {"prefix": "57"})
    context.call_tool("comptes.lister", {"prefix": "52"})
    with pytest.raises(runs.BudgetExhausted):
        context.call_tool("comptes.lister", {"prefix": "53"})
    stolen = _context(db, actif)
    db.execute(
        update(AiAgentRun).where(AiAgentRun.id == stolen.run.id).values(lease_owner="autre-worker")
    )
    db.commit()
    with pytest.raises(runs.LeaseLost):
        stolen.call_tool("comptes.lister", {"prefix": "57"})


# --- Propositions et revue humaine ------------------------------------------------------


def test_brouillon_rejoue_sans_doublon(actif: CompanyFixture, db: Session) -> None:
    context = _context(db, actif, max_steps=5)
    first = context.call_tool("essai.brouillon", {"note": "TVA à vérifier"})
    again = context.call_tool("essai.brouillon", {"note": "TVA à vérifier"})
    other = context.call_tool("essai.brouillon", {"note": "autre"})
    assert first.proposal_id == again.proposal_id != other.proposal_id
    count = db.execute(
        select(func.count()).where(AiAgentProposal.run_id == context.run.id)
    ).scalar_one()
    assert count == 2


def _proposal(
    db: Session, company: CompanyFixture, *, approvals: int = 1
) -> tuple[executor.AgentContext, uuid.UUID]:
    context = _context(db, company)
    proposal_id = context.call_tool(
        "essai.brouillon", {"note": "proposition", "approvals": approvals}
    ).proposal_id
    assert proposal_id is not None
    runs.succeed(db, company.id, context.run.id, "w", utcnow(), needs_review=True)
    db.commit()
    return context, proposal_id


def test_approbation_role_peremption_et_fin_de_revue(
    actif: CompanyFixture, db: Session, make_user: MakeUser
) -> None:
    owner = db.get_one(User, actif.owner.id)
    reader = _member(db, make_user, actif, "PME_LECTEUR")
    context, proposal_id = _proposal(db, actif)
    with pytest.raises(ForbiddenError):
        proposals.approve(db, actif.id, proposal_id, reader, utcnow())
    db.rollback()
    decision = proposals.approve(db, actif.id, proposal_id, owner, utcnow())
    db.commit()
    assert decision.status == ProposalStatus.APPROVED
    db.refresh(context.run)
    assert context.run.status == RunStatus.SUCCEEDED
    with pytest.raises(ConflictError):
        proposals.reject(db, actif.id, proposal_id, owner, utcnow())
    db.rollback()

    _, stale_id = _proposal(db, actif)
    VERSIONS["essai"] = "v2"  # l'objet visé a changé depuis la proposition
    assert proposals.approve(db, actif.id, stale_id, owner, utcnow()).status == "STALE"
    db.commit()
    with pytest.raises(ConflictError):
        proposals.approve(db, actif.id, stale_id, owner, utcnow())


def test_type_d_objet_sans_controle_de_version_jamais_approuve(
    actif: CompanyFixture, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, proposal_id = _proposal(db, actif)
    monkeypatch.setattr(proposals, "_RESOLVERS", {})
    with pytest.raises(ConflictError):
        proposals.approve(db, actif.id, proposal_id, db.get_one(User, actif.owner.id), utcnow())


def test_double_controle_deux_personnes_distinctes(
    actif: CompanyFixture, db: Session, make_user: MakeUser
) -> None:
    owner = db.get_one(User, actif.owner.id)
    accountant = _member(db, make_user, actif, "PME_COMPTABLE")
    _, proposal_id = _proposal(db, actif, approvals=2)
    first = proposals.approve(db, actif.id, proposal_id, owner, utcnow())
    db.commit()
    assert first.status == ProposalStatus.PENDING
    assert first.awaiting_second_approval
    with pytest.raises(ConflictError):
        proposals.approve(db, actif.id, proposal_id, owner, utcnow())
    db.rollback()
    second = proposals.approve(db, actif.id, proposal_id, accountant, utcnow())
    db.commit()
    assert second.status == ProposalStatus.APPROVED
    # La base refuse aussi une double approbation par la même personne.
    _, other_id = _proposal(db, actif, approvals=2)
    with pytest.raises(IntegrityError):
        db.execute(
            update(AiAgentProposal)
            .where(AiAgentProposal.id == other_id)
            .values(
                status="APPROVED",
                first_approver_user_id=owner.id,
                decided_by_user_id=owner.id,
                decided_at=utcnow(),
            )
        )
    db.rollback()


def test_proposition_d_un_autre_dossier_introuvable(
    actif: CompanyFixture, db: Session, make_company: MakeCompany
) -> None:
    _, proposal_id = _proposal(db, actif)
    other = make_company()
    bind_tenant(db, other.id)
    intruder = db.get_one(User, other.owner.id)
    with pytest.raises(NotFoundError):
        proposals.approve(db, other.id, proposal_id, intruder, utcnow())
    db.rollback()
    # Même en passant l'identifiant du bon dossier, la session liée à l'autre ne voit rien.
    with pytest.raises(NotFoundError):
        proposals.approve(db, actif.id, proposal_id, intruder, utcnow())
    db.rollback()


def test_propositions_jamais_supprimees(actif: CompanyFixture, db: Session) -> None:
    _, proposal_id = _proposal(db, actif)
    with pytest.raises(Exception, match="permission denied"):
        db.execute(text("DELETE FROM ai_agent_proposals WHERE id = :i"), {"i": proposal_id})
    db.rollback()


# --- Inscription et agent complet -------------------------------------------------------


def test_inscription_stricte(catalogue: None) -> None:
    class Loose(BaseModel):
        prefix: str

    base = TEST_TOOLS[0]
    for broken in (
        base,  # nom déjà inscrit
        tools.Tool(**{**base.__dict__, "name": "x.lache", "arguments": Loose}),
        tools.Tool(**{**base.__dict__, "name": "x.lignes", "max_rows": 0}),
        tools.Tool(**{**base.__dict__, "name": "x.delai", "timeout_seconds": 600.0}),
        tools.Tool(**{**base.__dict__, "name": "x.effet", "effect": "action"}),
    ):
        with pytest.raises(RuntimeError):
            tools.register_tool(broken)
    with pytest.raises(RuntimeError):
        executor.register("x", 1, tools_allowed=frozenset({"shell.exec"}))(
            lambda _context: "succeeded"
        )


def test_agent_qui_demande_un_outil_interdit_echoue(actif: CompanyFixture, db: Session) -> None:
    def agent(context: executor.AgentContext) -> executor.Outcome:
        context.call_tool("comptes.lister", {"prefix": "57"})
        context.call_tool("essai.brouillon", {"note": "proposition"})
        return "waiting_review"

    def rogue(context: executor.AgentContext) -> executor.Outcome:
        context.call_tool("export.dossier", {"format": "fec"})
        return "succeeded"

    executor._REGISTRY.update({AGENT: agent, ("voyou", 1): rogue})
    now = utcnow()
    for name, expected in ((AGENT[0], RunStatus.WAITING_REVIEW), ("voyou", RunStatus.FAILED)):
        spec = runs.RunSpec(
            agent=name,
            version=1,
            subject_key="objet:complet",
            policy_version="2026-12-22",
            model_digest=None,
            snapshot={},
            requested_by=actif.owner.id,
        )
        run, _ = runs.create(db, actif.id, spec, now, timedelta(hours=1))
        db.commit()
        assert executor.execute(db, actif.id, run.id, "w") == expected
        bind_tenant(db, actif.id)
        db.refresh(run)
        if name == "voyou":
            assert run.last_error_code == "unknown_tool"
        else:
            assert run.steps_used == 2
