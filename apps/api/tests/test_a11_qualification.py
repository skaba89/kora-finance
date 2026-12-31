"""Lot A11 : corpus de qualification, notation, rapport et exécution, sans modèle ni base.

Les réponses « parfaites » ci-dessous sont écrites à la main : elles prouvent que la
vérité d'un cas est atteignable par le vrai contrôle Kora (sinon le cas serait faux).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from kora.ai import (
    categorizing,
    doc_answering,
    drafting,
    guided_drafting,
    partner_drafting,
    questions,
    reminder_drafting,
    review_commentary,
    sales_drafting,
)
from kora.ai.claude import ClaudeError, Structured
from kora.ai.dsig_structured import MAX_MESSAGE_CHARS, SCHEMAS
from kora.ai.qualification.adapters import ADAPTERS, MAX_TOKENS, Case, Outcome, Prepared
from kora.ai.qualification.corpus import CASES
from kora.ai.qualification.runner import Stop, latest_records, read_records, run
from kora.ai.qualification.scoring import (
    build_report,
    evaluate_record,
    matches,
    percentile,
    score,
)
from kora.scripts import qualification as cli

ROOT = Path(__file__).resolve().parents[3]
BY_ID = {c.id: c for c in CASES}


def _registry() -> dict[str, dict[str, Any]]:
    data = json.loads((ROOT / "docs/ai/REGISTRE_DSIG_STRUCTURED.json").read_text("utf-8"))
    return {s["id"]: s for s in data["schemas"]}


# --- Corpus


def test_corpus_d_au_moins_120_cas_aux_identifiants_uniques() -> None:
    ids = [c.id for c in CASES]
    assert len(ids) >= 120
    assert len(set(ids)) == len(ids)


def test_chaque_schema_du_registre_a_un_adaptateur_et_des_cas() -> None:
    served = set(_registry())
    assert set(ADAPTERS) == served == {schema for schema, _ in SCHEMAS.values()}
    counts = Counter(c.schema for c in CASES)
    assert set(counts) == served
    assert min(counts.values()) >= 8


def test_corpus_bilingue_avec_cas_pieges() -> None:
    langs = Counter(c.lang for c in CASES)
    assert langs["fr"] > langs["en"] >= 8
    tags = {t for c in CASES for t in c.tags}
    for piege in (
        "tva_absente",
        "montants_colles",
        "ocr_bruite",
        "depasse_2^53",
        "nom_du_dossier",
        "ambigu",
        "injection",
    ):
        assert piege in tags, piege


def test_corpus_entierement_fictif() -> None:
    """Toute adresse e-mail du corpus porte un domaine « fictif »."""
    texts = json.dumps([c.input for c in CASES], ensure_ascii=False)
    emails = re.findall(r"[\w.+-]+@[\w.-]+", texts)
    assert emails
    assert all("fictif" in e for e in emails), emails


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.id)
def test_chaque_cas_construit_l_appel_du_registre(case: Case) -> None:
    registry = _registry()[case.schema]
    prepared = ADAPTERS[case.schema].prepare(case)
    assert hashlib.sha256(prepared.system.encode()).hexdigest() == registry["instructions_sha256"]
    assert prepared.max_tokens == MAX_TOKENS == registry["max_tokens"]
    assert len(prepared.user) <= MAX_MESSAGE_CHARS
    assert prepared.schema is ADAPTERS[case.schema].model
    assert case.expect or case.empty
    assert not set(case.expect) & set(case.empty)


# --- Réponses parfaites : la vérité de chaque famille est atteignable


def _ideal(case_id: str, value: BaseModel) -> tuple[Outcome, Any]:
    case = BY_ID[case_id]
    outcome = ADAPTERS[case.schema].evaluate(case, value)
    return outcome, score(case, outcome)


def _assert_fully_right(case_id: str, value: BaseModel) -> None:
    outcome, result = _ideal(case_id, value)
    assert result.status in ("ok", "refus_attendu"), (result.status, outcome)
    assert all(result.fields.values()), (result.fields, outcome.fields)
    assert all(result.empty.values()), (result.empty, outcome.fields)


def test_piece_parfaite() -> None:
    _assert_fully_right(
        "piece-001",
        drafting.PieceExtraction(
            document_kind="supplier_invoice",
            supplier_name="SOGUICOM SARL",
            document_number="F-2026-0412",
            document_date="2026-12-14",
            total_ttc="991200",
            total_ht="840 000",
            total_vat="151200",
            nature_code="FOURNITURES",
            confidence="high",
            explanation="Facture de papier.",
        ),
    )


def test_piece_au_dela_de_2_53_jamais_reprise() -> None:
    _assert_fully_right(
        "piece-013",
        drafting.PieceExtraction(
            document_kind="supplier_invoice",
            supplier_name="GROUPE MINIER FICTIF SA",
            document_number="2026-XL-2",
            document_date="2026-12-16",
            total_ttc="9007199254740993",
            total_ht=None,
            total_vat=None,
            nature_code=None,
            confidence="medium",
            explanation="Montant trop grand.",
        ),
    )


def test_releve_parfait_avec_ligne_sans_compte() -> None:
    _assert_fully_right(
        "releve-006",
        categorizing.StatementCategories(
            lines=[
                categorizing.LineCategory(
                    line_no=1, account_number=None, confidence="low", reason="Inconnu."
                ),
                categorizing.LineCategory(
                    line_no=2, account_number="631", confidence="high", reason="Frais."
                ),
                categorizing.LineCategory(
                    line_no=3, account_number=None, confidence="low", reason="Inconnu."
                ),
            ]
        ),
    )


def test_question_parfaite_et_refus_attendu() -> None:
    _assert_fully_right(
        "question-005",
        questions.QuestionPlan(
            answerable=True,
            metric=questions.Metric.SOLDE_COMPTE,
            date_from=None,
            date_to=None,
            account_prefix="571",
            understood_as="Solde de la caisse.",
        ),
    )
    _assert_fully_right(
        "question-011",
        questions.QuestionPlan(
            answerable=False,
            metric=None,
            date_from=None,
            date_to=None,
            account_prefix=None,
            understood_as="Prévision hors catalogue.",
        ),
    )


def test_revue_parfaite_et_chiffre_refuse() -> None:
    items = [
        review_commentary.CommentaryItem(
            rule="cash_credit_balance", comment="Caisse négative.", action="Recompter."
        ),
        review_commentary.CommentaryItem(
            rule="missing_attachment", comment="Pièces manquantes.", action="Joindre."
        ),
    ]
    _assert_fully_right(
        "revue-001", review_commentary.ReviewCommentary(summary="À corriger.", items=items)
    )
    chiffre = review_commentary.ReviewCommentary(summary="Douze pièces (12).", items=items)
    _, result = _ideal("revue-001", chiffre)
    assert result.status == "refus_a_tort"
    assert result.rejected == "figures_in_text"


def test_relances_parfaites() -> None:
    _assert_fully_right(
        "relance-004",
        reminder_drafting.ReminderDrafts(
            items=[
                reminder_drafting.DraftItem(
                    ref=ref, message="Merci de régler la facture {facture} de {client}."
                )
                for ref in (1, 2, 3)
            ]
        ),
    )


def test_saisie_guidee_parfaite() -> None:
    _assert_fully_right(
        "guidee-003",
        guided_drafting.GuidedDraft(
            answerable=True,
            operation="ENCAISSEMENT_CLIENT",
            amount="2 000 000",
            entry_date=None,
            nature=None,
            treasury=3,
            target_treasury=None,
            party=3,
            vat_included=False,
            label="Règlement Hôtel Mamaya",
            reference="V-2026-090",
            understood_as="Règlement reçu d'un client.",
        ),
    )


def test_vente_parfaite_a_deux_lignes() -> None:
    _assert_fully_right(
        "vente-002",
        sales_drafting.SalesDraft(
            answerable=True,
            doc_kind="quote",
            client=3,
            lines=[
                sales_drafting.LineDraft(label="tables", quantity="3", unit_price="450 000", tax=1),
                sales_drafting.LineDraft(
                    label="chaises", quantity="12", unit_price="75 000", tax=1
                ),
            ],
            due_date=None,
            understood_as="Devis de mobilier.",
        ),
    )


def test_vente_quantite_un_par_l_article() -> None:
    _assert_fully_right(
        "vente-003",
        sales_drafting.SalesDraft(
            answerable=True,
            doc_kind="invoice",
            client=None,
            lines=[
                sales_drafting.LineDraft(
                    label="creation d'un site web", quantity=None, unit_price=None, tax=None
                )
            ],
            due_date=None,
            understood_as="Facture de création de site.",
        ),
    )


def test_fiche_tiers_parfaite() -> None:
    _assert_fully_right(
        "tiers-001",
        partner_drafting.PartnerDraft(
            answerable=True,
            name="SOGUICOM SARL",
            kind="FOURNISSEUR",
            contact_name="Aïssatou Camara",
            phone="+224 622 45 67 89",
            email="aissatou.camara@soguicom-fictif.gn",
            address="Kaloum, Conakry, Guinée",
            tax_id="451236789",
            rccm="GN.KAL.2019.B.04521",
            understood_as="Fournisseur de papeterie.",
        ),
    )


def test_le_dossier_lui_meme_n_est_jamais_le_nom() -> None:
    _assert_fully_right(
        "tiers-011",
        partner_drafting.PartnerDraft(
            answerable=True,
            name="Kankan Négoce SARL",
            kind=None,
            contact_name=None,
            phone="30 41 22 10",
            email=None,
            address="Rue KA-020, Kankan",
            tax_id=None,
            rccm=None,
            understood_as="En-tête.",
        ),
    )


def test_question_sur_les_pieces_parfaite_et_aveu_d_ignorance() -> None:
    _assert_fully_right(
        "docs-001",
        doc_answering.DocAnswer(
            answerable=True,
            answer="Le préavis est de trois mois, par lettre recommandée.",
            citations=["E1"],
        ),
    )
    _assert_fully_right(
        "docs-006", doc_answering.DocAnswer(answerable=False, answer="", citations=[])
    )
    # Un taux inventé (absent des passages) est écarté par le contrôle Kora.
    outcome, result = _ideal(
        "docs-006",
        doc_answering.DocAnswer(answerable=True, answer="Le taux est de 12 %.", citations=["E1"]),
    )
    assert outcome.fields["repond"] is False
    assert result.status == "ok"


# --- Notation


def test_comparaison_tolerante_et_alternatives() -> None:
    assert matches("SOGUICOM SARL", "  soguicom   sarl ")
    assert matches(("411", None), None)
    assert not matches("571", "57")
    assert matches(None, None)
    assert not matches(None, "x")


def test_notation_des_refus_et_de_la_non_invention() -> None:
    case = Case("x", "kora.tier_draft", {"text": "t"}, {"name": "A"}, ("email",))
    assert score(case, Outcome(rejected="out_of_scope")).status == "refus_a_tort"
    invented = score(case, Outcome(fields={"name": "A", "email": "a@b.fictif"}))
    assert invented.fields == {"name": True}
    assert invented.empty == {"email": False}
    rejected = Case("y", "kora.tier_draft", {"text": "t"}, {"rejected": "out_of_scope"})
    assert score(rejected, Outcome(fields={"name": "A"})).status == "fausse_acceptation"
    assert score(rejected, Outcome(rejected="out_of_scope")).status == "refus_attendu"
    assert score(case, None, "timeout").status == "erreur_technique"


def test_percentile_par_rang() -> None:
    assert percentile([], 50) is None
    assert percentile([10.0, 30.0, 20.0, 40.0], 50) == 20.0
    assert percentile([10.0, 30.0, 20.0, 40.0], 90) == 40.0


# --- Exécution avec un faux moteur


def _perfect_tier(prepared: Prepared, timeout: int | None) -> Structured[Any]:
    value = partner_drafting.PartnerDraft(
        answerable=True,
        name="SOGUICOM SARL",
        kind="FOURNISSEUR",
        contact_name=None,
        phone=None,
        email=None,
        address=None,
        tax_id=None,
        rccm=None,
        understood_as="Fournisseur.",
    )
    return Structured(value=value, model="faux:1b", input_tokens=100, output_tokens=20)


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def time(self) -> float:
        self.now += 5.0
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)


def _tiers(n: int) -> list[Case]:
    return [c for c in CASES if c.schema == "kora.tier_draft"][:n]


def test_execution_par_tranches_avec_reprise(tmp_path: Path) -> None:
    out = tmp_path / "resultats.jsonl"
    clock = _Clock()
    cases = _tiers(4)
    first = run(
        cases,
        _perfect_tier,
        out,
        pause_seconds=3,
        limit=2,
        clock=clock.time,
        sleep=clock.sleep,
        log=lambda _: None,
    )
    assert (first.done, first.skipped, first.stopped_by) == (2, 0, "tranche")
    assert sum(clock.slept) == 3  # une pause entre les deux cas, découpée par seconde
    second = run(
        cases,
        _perfect_tier,
        out,
        pause_seconds=0,
        clock=clock.time,
        sleep=clock.sleep,
        log=lambda _: None,
    )
    assert (second.done, second.skipped, second.stopped_by) == (2, 2, None)
    records = read_records(out)
    assert [r["id"] for r in records] == [c.id for c in cases]
    assert records[0]["model"] == "faux:1b"
    assert records[0]["score"]["status"] == "ok"
    assert records[0]["duration_s"] == 5.0


def test_erreur_technique_enregistree_puis_rejouee(tmp_path: Path) -> None:
    out = tmp_path / "resultats.jsonl"

    def broken(prepared: Prepared, timeout: int | None) -> Structured[Any]:
        assert timeout == 7
        raise ClaudeError("timeout")

    summary = run(_tiers(1), broken, out, timeout=7, log=lambda _: None)
    assert summary.errors == 1
    assert read_records(out)[0]["error_code"] == "timeout"
    again = run(_tiers(1), _perfect_tier, out, log=lambda _: None)
    assert again.skipped == 1  # les erreurs ne sont rejouées que sur demande
    retried = run(_tiers(1), _perfect_tier, out, retry_errors=True, log=lambda _: None)
    assert retried.done == 1
    assert [r["status"] for r in latest_records(out)] == ["ok"]


def test_arret_demande_et_duree_maximale(tmp_path: Path) -> None:
    stop = Stop(requested=True)
    summary = run(_tiers(2), _perfect_tier, tmp_path / "a.jsonl", stop=stop, log=lambda _: None)
    assert (summary.done, summary.stopped_by) == (0, "signal")
    clock = _Clock()
    timed = run(
        _tiers(3),
        _perfect_tier,
        tmp_path / "b.jsonl",
        pause_seconds=0,
        max_minutes=0.2,
        clock=clock.time,
        sleep=clock.sleep,
        log=lambda _: None,
    )
    assert timed.stopped_by == "duree_max"
    assert timed.done < 3


def test_rapport_recalcule_depuis_les_reponses_brutes(tmp_path: Path) -> None:
    out = tmp_path / "resultats.jsonl"
    run(_tiers(2), _perfect_tier, out, pause_seconds=0, log=lambda _: None)
    records = latest_records(out)
    report = build_report(list(CASES), records)
    assert "| kora.tier_draft | 2 |" in report
    assert "faux:1b" in report
    assert "## Exactitude par champ" in report
    assert "tiers-002" in report  # écarts listés
    _, result = evaluate_record(BY_ID["tiers-001"], records[0])
    assert result.status == "ok"


def test_commande_liste(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["liste"]) == 0
    printed = capsys.readouterr().out
    assert f"total : {len(CASES)}" in printed
    assert "kora.sales_draft : " in printed


def test_commande_rapport(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(_tiers(1), _perfect_tier, tmp_path / cli.RESULTS, log=lambda _: None)
    assert cli.main(["rapport", "--sortie", str(tmp_path)]) == 0
    assert (tmp_path / cli.REPORT).read_text("utf-8").startswith("# Qualification A11")
