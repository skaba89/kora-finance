"""Un adaptateur par schéma du registre : construire l'appel, puis contrôler la réponse
avec le code de production du module et en tirer des champs comparables.

Les champs rendus sont aplatis (chaînes, booléens, None) : `scoring` les compare à la
vérité du cas sans connaître les modules.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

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
from kora.ai.qualification import context as ctx

# Valeur du registre DSIG pour les neuf schémas (vérifiée par un test).
MAX_TOKENS = 1024


@dataclass(frozen=True)
class Case:
    """Cas fictif. `expect` : champ → valeur attendue (un tuple = valeurs acceptées) ;
    la clé spéciale `rejected` attend un refus du contrôle Kora avec ce code. `empty` :
    champs qui doivent rester vides (non-invention)."""

    id: str
    schema: str
    input: dict[str, Any]
    expect: dict[str, Any]
    empty: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    lang: str = "fr"


@dataclass(frozen=True)
class Prepared:
    system: str
    user: str
    schema: type[BaseModel]
    max_tokens: int = MAX_TOKENS


@dataclass
class Outcome:
    rejected: str | None = None
    fields: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Adapter:
    schema_id: str
    model: type[BaseModel]
    prepare: Callable[[Case], Prepared]
    evaluate: Callable[[Case, BaseModel], Outcome]


def _as[T: BaseModel](value: BaseModel, model: type[T]) -> T:
    if not isinstance(value, model):
        raise TypeError(f"réponse de type {type(value).__name__}, attendu {model.__name__}")
    return value


def _text(case: Case) -> str:
    return str(case.input["text"])


# --- kora.piece_extraction


def _piece_prepare(case: Case) -> Prepared:
    return Prepared(
        drafting.SYSTEM,
        drafting.user_prompt(_text(case), ctx.NATURES, ctx.CURRENCY),
        drafting.PieceExtraction,
    )


def _piece_evaluate(case: Case, value: BaseModel) -> Outcome:
    typed = _as(value, drafting.PieceExtraction)
    proposal = drafting.build_proposal(
        typed, text=_text(case), natures=ctx.NATURES, decimals=ctx.DECIMALS
    )
    keys = ("operation", "entry_date", "amount", "amount_ht", "amount_vat", "nature_code")
    fields = {k: proposal[k] for k in keys}
    fields["supplier_name"] = proposal["supplier_name"]
    fields["reference"] = proposal["reference"]
    return Outcome(fields=fields)


# --- kora.statement_categories


def _lines(case: Case) -> list[categorizing.LineInput]:
    return [
        categorizing.LineInput(
            line_id=f"L{no}",
            line_no=int(no),
            value_date=date.fromisoformat(day),
            amount=int(amount),
            label=str(label),
            reference=ref,
            history_number=history,
        )
        for no, day, amount, label, ref, history in case.input["lines"]
    ]


def _statement_prepare(case: Case) -> Prepared:
    return Prepared(
        categorizing.SYSTEM,
        categorizing.user_prompt(_lines(case), ctx.STATEMENT_ACCOUNTS, ctx.CURRENCY),
        categorizing.StatementCategories,
    )


def _statement_evaluate(case: Case, value: BaseModel) -> Outcome:
    typed = _as(value, categorizing.StatementCategories)
    lines = _lines(case)
    proposals = categorizing.build_proposals(typed, lines=lines, accounts=ctx.STATEMENT_ACCOUNTS)
    return Outcome(
        fields={
            f"ligne_{line.line_no}": proposals.get(line.line_id, {}).get("account_number")
            for line in lines
        }
    )


# --- kora.question_plan


def _question_prepare(case: Case) -> Prepared:
    return Prepared(
        questions.SYSTEM,
        questions.user_prompt(
            str(case.input["question"]),
            today=ctx.TODAY,
            fiscal_years=ctx.FISCAL_YEARS,
            accounts=ctx.QUESTION_ACCOUNTS,
        ),
        questions.QuestionPlan,
    )


def _question_evaluate(case: Case, value: BaseModel) -> Outcome:
    typed = _as(value, questions.QuestionPlan)
    try:
        plan = questions.check_plan(typed, accounts=ctx.QUESTION_ACCOUNTS)
    except questions.PlanRejected as exc:
        return Outcome(rejected=exc.code)
    return Outcome(
        fields={
            "metric": plan.metric.value,
            "date_from": plan.date_from.isoformat() if plan.date_from else None,
            "date_to": plan.date_to.isoformat() if plan.date_to else None,
            "account_prefix": plan.account_prefix,
        }
    )


# --- kora.review_commentary


def _review_context(case: Case) -> review_commentary.ReviewContext:
    return review_commentary.ReviewContext(
        date_from=date(2026, 1, 1),
        date_to=date(2026, 12, 31),
        fiscal_year_closed=bool(case.input.get("closed", False)),
        draft_age_days=30,
        outlier_factor=5,
        findings=[
            review_commentary.FindingSummary(rule, severity, int(count))
            for rule, severity, count in case.input["findings"]
        ],
    )


def _review_prepare(case: Case) -> Prepared:
    return Prepared(
        review_commentary.SYSTEM,
        review_commentary.user_prompt(_review_context(case)),
        review_commentary.ReviewCommentary,
    )


def _review_evaluate(case: Case, value: BaseModel) -> Outcome:
    typed = _as(value, review_commentary.ReviewCommentary)
    rules = [f.rule for f in _review_context(case).findings]
    try:
        checked = review_commentary.check_commentary(typed, rules=rules)
    except review_commentary.CommentaryRejected as exc:
        return Outcome(rejected=exc.code)
    return Outcome(
        fields={"regles_commentees": ",".join(sorted(i["rule"] for i in checked["items"]))}
    )


# --- kora.reminder_drafts


def _reminder_cases(case: Case) -> list[reminder_drafting.ReminderCase]:
    return [
        reminder_drafting.ReminderCase(int(ref), int(level), int(days))
        for ref, level, days in case.input["cases"]
    ]


def _reminder_prepare(case: Case) -> Prepared:
    return Prepared(
        reminder_drafting.SYSTEM,
        reminder_drafting.user_prompt(_reminder_cases(case)),
        reminder_drafting.ReminderDrafts,
    )


def _reminder_evaluate(case: Case, value: BaseModel) -> Outcome:
    typed = _as(value, reminder_drafting.ReminderDrafts)
    refs = [c.ref for c in _reminder_cases(case)]
    try:
        kept = reminder_drafting.check_drafts(typed, refs=refs)
    except reminder_drafting.DraftRejected as exc:
        return Outcome(rejected=exc.code)
    return Outcome(fields={f"ref_{ref}": ref in kept for ref in refs})


# --- kora.guided_draft


def _guided_prepare(case: Case) -> Prepared:
    return Prepared(
        guided_drafting.SYSTEM,
        guided_drafting.user_prompt(_text(case), lists=ctx.GUIDED_LISTS),
        guided_drafting.GuidedDraft,
    )


def _guided_evaluate(case: Case, value: BaseModel) -> Outcome:
    typed = _as(value, guided_drafting.GuidedDraft)
    lists = ctx.GUIDED_LISTS
    try:
        out = guided_drafting.check(typed, text=_text(case), lists=lists, decimals=ctx.DECIMALS)
    except guided_drafting.DraftRejected as exc:
        return Outcome(rejected=exc.code)
    return Outcome(
        fields={
            "operation": out["operation"],
            "amount": out["amount"],
            "entry_date": out["entry_date"],
            "nature": ctx.option_number(lists.natures, out["nature_account_id"]),
            "treasury": ctx.option_number(lists.treasury, out["treasury_account_id"]),
            "target_treasury": ctx.option_number(lists.treasury, out["target_treasury_account_id"]),
            "party": ctx.option_number(lists.parties, out["party_account_id"]),
            "vat_included": out["vat_included"],
            "reference": out["reference"],
        }
    )


# --- kora.sales_draft


def _sales_prepare(case: Case) -> Prepared:
    return Prepared(
        sales_drafting.SYSTEM,
        sales_drafting.user_prompt(_text(case), lists=ctx.SALES_LISTS),
        sales_drafting.SalesDraft,
    )


def _sales_evaluate(case: Case, value: BaseModel) -> Outcome:
    typed = _as(value, sales_drafting.SalesDraft)
    try:
        out = sales_drafting.check(
            typed,
            text=_text(case),
            lists=ctx.SALES_LISTS,
            decimals=ctx.DECIMALS,
            today=ctx.TODAY,
        )
    except guided_drafting.DraftRejected as exc:
        return Outcome(rejected=exc.code)
    fields: dict[str, Any] = {
        "doc_kind": out["doc_kind"],
        "client": out["partner_name"],
        "due_on": out["due_on"],
        "nb_lignes": str(len(out["lines"])),
    }
    for i, line in enumerate(out["lines"], start=1):
        quantity = line["quantity"]
        fields[f"ligne_{i}.quantite"] = None if quantity is None else str(quantity)
        fields[f"ligne_{i}.prix"] = line["unit_price_ht"]
        fields[f"ligne_{i}.taxe"] = ctx.option_number(ctx.SALES_LISTS.taxes, line["tax_rate_id"])
    return Outcome(fields=fields)


# --- kora.tier_draft


def _tier_prepare(case: Case) -> Prepared:
    return Prepared(
        partner_drafting.SYSTEM,
        partner_drafting.user_prompt(_text(case)),
        partner_drafting.PartnerDraft,
    )


def _tier_evaluate(case: Case, value: BaseModel) -> Outcome:
    typed = _as(value, partner_drafting.PartnerDraft)
    try:
        out = partner_drafting.check(typed, text=_text(case))
    except guided_drafting.DraftRejected as exc:
        return Outcome(rejected=exc.code)
    out = partner_drafting.drop_own_company(out, ctx.OWN_NAMES)
    kind = {
        (True, False): "CLIENT",
        (False, True): "FOURNISSEUR",
        (True, True): "LES_DEUX",
    }.get((out["is_client"], out["is_supplier"]))
    return Outcome(
        fields={
            "name": out["name"],
            "kind": kind,
            "contact_name": out["contact_name"],
            # Téléphone comparé par ses chiffres, NIF et RCCM sans séparateurs.
            "phone": partner_drafting._digits(out["phone"]) if out["phone"] else None,
            "email": out["email"],
            "address": out["address"],
            "tax_id": partner_drafting._alnum(out["tax_id"]) if out["tax_id"] else None,
            "rccm": partner_drafting._alnum(out["rccm"]) if out["rccm"] else None,
        }
    )


# --- kora.doc_answer


def _doc_found(case: Case) -> list[doc_answering.Excerpt]:
    """Passages que Kora enverrait : mêmes mots, mêmes découpes qu'en production
    (identifiants de pièce déterministes, tirés de l'identifiant du cas)."""
    question = str(case.input["question"])
    documents = [
        doc_answering.Document(
            attachment_id=uuid.uuid5(uuid.NAMESPACE_URL, f"{case.id}/{i}"),
            entry_id=uuid.uuid5(uuid.NAMESPACE_URL, f"{case.id}/ecriture/{i}"),
            filename=name,
            text=text,
        )
        for i, (name, text) in enumerate(case.input["documents"])
    ]
    words = doc_answering.terms(question)
    return doc_answering.excerpts(documents, words)


def _doc_prepare(case: Case) -> Prepared:
    return Prepared(
        doc_answering.SYSTEM,
        doc_answering.user_prompt(str(case.input["question"]), _doc_found(case)),
        doc_answering.DocAnswer,
    )


def _doc_evaluate(case: Case, value: BaseModel) -> Outcome:
    typed = _as(value, doc_answering.DocAnswer)
    out = doc_answering.check(typed, _doc_found(case))
    answer = out["answer"]
    key = case.input.get("key")
    has_key = bool(answer and key and doc_answering.fold(key) in doc_answering.fold(answer))
    return Outcome(
        fields={
            "repond": answer is not None,
            "source": out["citations"][0]["filename"] if out["citations"] else None,
            # Élément de réponse attendu (durée, montant…) retrouvé dans la réponse.
            "cle": key if has_key else None,
        }
    )


ADAPTERS: dict[str, Adapter] = {
    a.schema_id: a
    for a in (
        Adapter("kora.piece_extraction", drafting.PieceExtraction, _piece_prepare, _piece_evaluate),
        Adapter(
            "kora.statement_categories",
            categorizing.StatementCategories,
            _statement_prepare,
            _statement_evaluate,
        ),
        Adapter(
            "kora.question_plan", questions.QuestionPlan, _question_prepare, _question_evaluate
        ),
        Adapter(
            "kora.review_commentary",
            review_commentary.ReviewCommentary,
            _review_prepare,
            _review_evaluate,
        ),
        Adapter(
            "kora.reminder_drafts",
            reminder_drafting.ReminderDrafts,
            _reminder_prepare,
            _reminder_evaluate,
        ),
        Adapter(
            "kora.guided_draft", guided_drafting.GuidedDraft, _guided_prepare, _guided_evaluate
        ),
        Adapter("kora.sales_draft", sales_drafting.SalesDraft, _sales_prepare, _sales_evaluate),
        Adapter("kora.tier_draft", partner_drafting.PartnerDraft, _tier_prepare, _tier_evaluate),
        Adapter("kora.doc_answer", doc_answering.DocAnswer, _doc_prepare, _doc_evaluate),
    )
}
