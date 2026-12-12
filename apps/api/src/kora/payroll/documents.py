"""Documents de paie simulée : bulletin et journal, construits depuis les montants figés."""

import uuid
from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from kora.exports.document import Column, Document, Section, format_date
from kora.models.identity import Company
from kora.models.payroll import PayrollItem, PayrollRun, PayrollSlip
from kora.payroll import SIMULATION_BANNER, SIMULATION_NOTICE, engine, runs

_STATUS = {
    "DRAFT": "Lot en brouillon, recalculable",
    "FINALIZED": "Lot arrêté",
    "CANCELLED": "LOT ANNULÉ",
}
_RULE_STATUS = {
    "sourced_official": "Source officielle",
    "sourced_secondary": "Source secondaire, non confirmée",
    "unverified": "Non vérifiée",
}
CONTRACT_LABELS = {"CDI": "CDI", "CDD": "CDD", "STAGE": "Stage", "AUTRE": "Autre"}


def _document(
    company: Company, run: PayrollRun, title: str, *, landscape: bool = False
) -> Document:
    ids = [
        f"RCCM : {company.rccm}" if company.rccm else None,
        f"NIF : {company.nif}" if company.nif else None,
    ]
    first, last = engine.month_bounds(run.period)
    return Document(
        title=title,
        company_name=company.legal_name,
        identifiers=" — ".join(i for i in ids if i) or "RCCM et NIF non renseignés",
        period=f"Paie du {format_date(first)} au {format_date(last)} — {_STATUS[run.status]}",
        currency=company.currency,
        generated_at=datetime.now(UTC),
        notes=[SIMULATION_NOTICE],
        landscape=landscape,
        banner=SIMULATION_BANNER,
    )


def _rate(slip: PayrollSlip, code: str) -> str | None:
    """Taux figé dans le bulletin (points de base → « 5 % »), sans flottant."""
    rate = next((r["rate_bp"] for r in slip.rules if r["code"] == code), None)
    if rate is None:
        return None
    whole, cents = divmod(int(rate), 100)
    return f"{whole},{cents:02d} %" if cents else f"{whole} %"


def _rules_section(slip: PayrollSlip, *, urls: bool = False) -> Section:
    section = Section(
        "Règles utilisées",
        [
            Column("Code", width=20),
            Column("Règle", width=30),
            Column("Statut", width=18),
            Column("Source", width=38),
        ],
    )
    for rule in slip.rules:
        parts = [rule["source_title"], rule["source_article"], rule["source_url"] if urls else ""]
        source = " — ".join(part for part in parts if part not in ("", "—"))
        section.add(
            rule["code"], rule["label"], _RULE_STATUS.get(rule["status"], rule["status"]), source
        )
    return section


def _item_label(item: PayrollItem) -> str:
    kind = engine.ITEM_LABELS[item.kind]
    return kind if item.label == kind else f"{kind} : {item.label}"


def payslip(session: Session, company: Company, slip_id: uuid.UUID) -> tuple[Document, date]:
    slip = runs.get_slip(session, company.id, slip_id)
    run = runs.get_run(session, company.id, slip.run_id)
    items = runs.list_items(session, company.id, [slip_id])[slip_id]
    document = _document(company, run, "Bulletin de paie simulé")
    identity = Section("Salarié", [Column("Information", width=24), Column("Valeur", width=60)])
    for label, value in (
        ("Matricule", slip.matricule),
        ("Nom", slip.full_name),
        ("Fonction", slip.job_title),
        ("Département", slip.department),
        ("Catégorie professionnelle", slip.category),
        ("Numéro CNSS", slip.cnss_number),
        ("Type de contrat", CONTRACT_LABELS[slip.contract_kind]),
    ):
        identity.add(label, value or "Non renseigné")

    body = Section(
        "Bulletin",
        [
            Column("Rubrique", width=36),
            Column("Assiette", "amount", 14),
            Column("Taux", width=10),
            Column("À payer", "amount", 14),
            Column("À retenir", "amount", 14),
            Column("Part employeur", "amount", 14),
        ],
    )
    body.add("Salaire de base", None, None, slip.base_salary, None, None)
    in_gross = [i for i in items if i.kind in (*engine.GAIN_KINDS, "ABSENCE")]
    for item in in_gross:
        label = _item_label(item)
        if item.kind == "ABSENCE":
            body.add(label, None, None, None, item.amount, None)
        else:
            body.add(label, None, None, item.amount, None, None)
    body.add("Salaire brut", None, None, slip.gross, None, None, style="subtotal")
    body.add(
        "CNSS, part salariale",
        slip.cnss_base,
        _rate(slip, "CNSS_SALARIE"),
        None,
        slip.cnss_employee,
        None,
    )
    body.add(
        "CNSS, part patronale",
        slip.cnss_base,
        _rate(slip, "CNSS_EMPLOYEUR"),
        None,
        None,
        slip.cnss_employer,
    )
    body.add(
        "Retenue sur traitements et salaires (RTS)", slip.rts_base, "Barème", None, slip.rts, None
    )
    body.add("Versement forfaitaire (VF)", slip.gross, _rate(slip, "VF_TAUX"), None, None, slip.vf)
    body.add("Net avant avances et retenues", None, None, slip.net, None, None, style="subtotal")
    for item in items:
        if item in in_gross:
            continue
        body.add(_item_label(item), None, None, None, item.amount, None)
    body.add("Net à payer", None, None, slip.net_payable, None, None, style="total")
    body.add("Coût total employeur", None, None, None, None, slip.employer_cost, style="total")

    document.sections += [identity, body]
    if slip.warnings:
        section = Section("Avertissements", [Column("À vérifier avant tout usage", width=90)])
        for code in slip.warnings:
            section.add(engine.WARNINGS[code])
        document.sections.append(section)
    document.sections.append(_rules_section(slip))
    return document, run.period


def journal(session: Session, company: Company, run_id: uuid.UUID) -> tuple[Document, date]:
    run = runs.get_run(session, company.id, run_id)
    slips = runs.list_slips(session, company.id, run_id)
    totals = runs.run_totals(session, company.id, [run_id])[run_id]
    document = _document(company, run, "Journal de paie simulé", landscape=True)
    if run.cancel_reason:
        document.notes.append(f"Motif d'annulation : {run.cancel_reason}")
    section = Section(
        "Journal de paie",
        [
            Column("Matricule", width=13),
            Column("Salarié", width=24),
            *(
                Column(label, "amount", 13)
                for label in (
                    "Brut",
                    "CNSS salariale",
                    "RTS",
                    "Avances",
                    "Autres retenues",
                    "Net à payer",
                    "CNSS patronale",
                    "VF",
                    "Coût employeur",
                )
            ),
        ],
    )
    for slip in slips:
        section.add(slip.matricule, slip.full_name, *_journal_amounts(slip))
    section.add(None, f"Total ({totals.slips})", *_journal_amounts(totals), style="total")
    document.sections.append(section)
    if slips:
        document.sections.append(_rules_section(slips[0], urls=True))
    return document, run.period


def _journal_amounts(row: PayrollSlip | runs.RunTotals) -> tuple[int, ...]:
    return (
        row.gross,
        row.cnss_employee,
        row.rts,
        row.advances,
        row.other_deductions,
        row.net_payable,
        row.cnss_employer,
        row.vf,
        row.employer_cost,
    )
