"""Génération des exports et traçabilité (chaque export est inscrit au journal d'audit)."""

import re
import unicodedata
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.accounting.analytic_axis_access import get_axis
from kora.accounting.analytic_axis_report import axis_report_document, read_axis_report
from kora.accounting.analytic_export import read_analytic_document
from kora.accounting.asset_export import read_depreciation_document
from kora.accounting.budget_export import read_budget_document
from kora.accounting.reports import Period, resolve_period
from kora.audit.service import record_event
from kora.auth.service import RequestContext
from kora.core import quota
from kora.core.config import get_settings
from kora.core.errors import BusinessRuleError, NotFoundError, TooManyRequestsError
from kora.db.snapshot import lecture_instantanee
from kora.exports import builders, pdf, xlsx
from kora.exports.document import Document
from kora.models.assets import FixedAsset
from kora.models.identity import Company, User
from kora.models.organization import FiscalYear
from kora.payroll import documents as payroll_documents
from kora.payroll import runs

Format = Literal["pdf", "xlsx"]
Kind = Literal["balance", "grand-livre", "ecritures", "etats-financiers", "tft", "balance-agee"]

MEDIA_TYPES = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
# Au-delà, un PDF devient illisible et coûteux à produire : Excel est proposé.
MAX_PDF_ROWS = 20_000


@dataclass(frozen=True)
class ExportFile:
    content: bytes
    filename: str
    media_type: str


def _slug(text: str) -> str:
    # « Société Élégance » → « societe-elegance » : accents retirés, pas les lettres.
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", ascii_text).strip("-").lower() or "dossier"


def check_quota(actor_user_id: uuid.UUID, company_id: uuid.UUID) -> None:
    """KF-13 : budget d'exports, partagé par tous les formats et tous les types.
    Chaque export est synchrone et coûteux (lecture complète sous instantané,
    rendu PDF/Excel entièrement en mémoire) : sans quota, quelques requêtes
    automatisées suffisent à saturer l'API. Deux compteurs : par utilisateur (un
    compte ne peut pas tout consommer) et par dossier (l'ensemble de ses
    membres reste borné). Comme pour les emails, une panne Redis interrompt
    l'export (jamais de contournement silencieux)."""
    settings = get_settings()
    user_limit = settings.exports_per_user_per_hour
    company_limit = settings.exports_per_company_per_hour
    rejected = quota.reserve_all(
        (
            ("export-user", str(actor_user_id), user_limit),
            ("export-company", str(company_id), company_limit),
        ),
        window_seconds=quota.HOUR,
    )
    if rejected == 1:
        raise TooManyRequestsError(
            f"Limite de {user_limit} exports par heure atteinte pour votre compte.",
            headers={"Retry-After": quota.retry_after(quota.HOUR)},
        )
    if rejected == 2:
        raise TooManyRequestsError(
            f"Limite de {company_limit} exports par heure atteinte pour ce dossier.",
            headers={"Retry-After": quota.retry_after(quota.HOUR)},
        )


def _render(
    company: Company, document: Document, file_format: Format, kind: str, suffix: str
) -> ExportFile:
    rows = sum(len(section.rows) for section in document.sections)
    if file_format == "pdf" and rows > MAX_PDF_ROWS:
        raise BusinessRuleError(
            f"{rows} lignes : trop volumineux pour un PDF. "
            "Utilisez l'export Excel ou réduisez la période."
        )
    content = pdf.render(document) if file_format == "pdf" else xlsx.render(document)
    filename = f"{kind}-{_slug(company.legal_name)}-{suffix}.{file_format}"
    return ExportFile(content, filename, MEDIA_TYPES[file_format])


def _audit(
    session: Session,
    *,
    kind: str,
    file_format: Format,
    rows: int,
    periode: str,
    actor_user_id: uuid.UUID,
    ctx: RequestContext,
    details: dict[str, str | int] | None = None,
    entity_id: uuid.UUID | None = None,
) -> None:
    record_event(
        session,
        action="export.generated",
        entity_type="export",
        entity_id=entity_id,
        payload={
            "type": kind,
            "format": file_format,
            "periode": periode,
            "lignes": rows,
            **(details or {}),
        },
        actor_user_id=actor_user_id,
        ip_address=ctx.ip_address,
    )
    session.commit()


def generate(
    session: Session,
    company_id: uuid.UUID,
    period: Period,
    *,
    kind: Kind,
    file_format: Format,
    actor_user_id: uuid.UUID,
    ctx: RequestContext,
    account_id: uuid.UUID | None = None,
) -> ExportFile:
    company = session.get(Company, company_id)
    if company is None:
        raise NotFoundError("Dossier introuvable.")
    check_quota(actor_user_id, company_id)
    exported, rows = render_core(
        company, period, kind=kind, file_format=file_format, account_id=account_id
    )
    record_event(
        session,
        action="export.generated",
        entity_type="export",
        entity_id=None,
        payload={
            "type": kind,
            "format": file_format,
            "du": period.date_from.isoformat(),
            "au": period.date_to.isoformat(),
            "compte": str(account_id) if account_id else None,
            "lignes": rows,
        },
        actor_user_id=actor_user_id,
        ip_address=ctx.ip_address,
    )
    session.commit()
    return exported


def render_core(
    company: Company,
    period: Period,
    *,
    kind: Kind,
    file_format: Format,
    account_id: uuid.UUID | None = None,
) -> tuple[ExportFile, int]:
    """Lit et rend un export comptable ; partagé par la route synchrone et le worker (L16).

    Ni quota ni audit ici : chaque appelant les applique. Renvoie le fichier et le
    nombre de lignes du document."""
    document: Document
    # KF-05 : les données du document sont lues sous un unique instantané (REPEATABLE
    # READ) — une validation concurrente ne peut pas mélanger deux instants dans un
    # même export (soldes des à-nouveaux sans leurs lignes, N et N-1 divergents…).
    with lecture_instantanee(company.id) as snap:
        if kind == "balance":
            document = builders.trial_balance(snap, company, period)
        elif kind == "grand-livre":
            document = builders.ledger(snap, company, period, account_id)
        elif kind == "ecritures":
            document = builders.entries(snap, company, period)
        elif kind == "etats-financiers":
            document = builders.financial_statements(snap, company, period)
        else:
            document = builders.cash_flows(snap, company, period)
    rows = sum(len(section.rows) for section in document.sections)
    if file_format == "pdf" and rows > MAX_PDF_ROWS:
        raise BusinessRuleError(
            f"{rows} lignes : trop volumineux pour un PDF. "
            "Utilisez l'export Excel ou réduisez la période."
        )
    content = pdf.render(document) if file_format == "pdf" else xlsx.render(document)
    dates = f"{period.date_from:%Y%m%d}-{period.date_to:%Y%m%d}"
    filename = f"{kind}-{_slug(company.legal_name)}-{dates}.{file_format}"
    return ExportFile(content, filename, MEDIA_TYPES[file_format]), rows


def generate_aging(
    session: Session,
    company_id: uuid.UUID,
    as_of: date,
    *,
    file_format: Format,
    actor_user_id: uuid.UUID,
    ctx: RequestContext,
) -> ExportFile:
    """Export de la balance âgée clients au {as_of} (lot B-4) : même quota KF-13
    que les autres exports, même traçabilité (`export.generated`), rendu depuis
    un instantané de lecture (KF-05) — la balance ne peut pas mélanger deux
    instants si un règlement est saisi pendant le rendu."""
    company = session.get(Company, company_id)
    if company is None:
        raise NotFoundError("Dossier introuvable.")
    check_quota(actor_user_id, company_id)
    with lecture_instantanee(company_id) as snap:
        document = builders.receivables_aging(snap, company, as_of)
    exported = _render(company, document, file_format, "balance-agee", f"{as_of:%Y%m%d}")
    rows = sum(len(section.rows) for section in document.sections)
    _audit(
        session,
        kind="balance-agee",
        file_format=file_format,
        rows=rows,
        periode=as_of.isoformat(),
        actor_user_id=actor_user_id,
        ctx=ctx,
    )
    return exported


AdvancedKind = Literal["budget", "analytique", "amortissements"]


def _require_resource(
    session: Session, company_id: uuid.UUID, resource_id: uuid.UUID, kind: AdvancedKind
) -> None:
    model: type[FiscalYear] | type[FixedAsset]
    if kind == "amortissements":
        model, message = FixedAsset, "Immobilisation introuvable."
    else:
        model, message = FiscalYear, "Exercice introuvable."
    found = session.scalar(
        select(model.id).where(model.tenant_id == company_id, model.id == resource_id)
    )
    if found is None:
        raise NotFoundError(message)


def generate_advanced(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    resource_id: uuid.UUID,
    *,
    kind: AdvancedKind,
    file_format: Format,
    ctx: RequestContext,
) -> ExportFile:
    """Exports avancés internes : quota commun, lecture autorisée et audit."""
    company = session.get(Company, company_id)
    if company is None:
        raise NotFoundError("Dossier introuvable.")
    # V07c : une ressource absente ou d'un autre dossier est refusée avant le
    # quota — une demande invalide ne consomme pas le budget d'exports. Les
    # lecteurs revérifient RBAC et identifiant sous instantané.
    _require_resource(session, company_id, resource_id, kind)
    # Le quota précède la construction du document, potentiellement coûteuse.
    check_quota(user.id, company_id)
    if kind == "budget":
        document = read_budget_document(user, company_id, resource_id)
    elif kind == "analytique":
        document = read_analytic_document(user, company_id, resource_id)
    elif kind == "amortissements":
        document = read_depreciation_document(user, company_id, resource_id)
    else:
        raise BusinessRuleError("Type d'export inconnu.")
    exported = _render(company, document, file_format, kind, str(resource_id))
    _audit(
        session,
        kind=kind,
        file_format=file_format,
        rows=sum(len(section.rows) for section in document.sections),
        periode=document.period,
        actor_user_id=user.id,
        ctx=ctx,
    )
    return exported


def generate_axis_report(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    axis_id: uuid.UUID,
    *,
    fiscal_year_id: uuid.UUID,
    date_from: date | None,
    date_to: date | None,
    value_ids: Sequence[uuid.UUID],
    file_format: Format,
    ctx: RequestContext,
) -> ExportFile:
    """Marge par valeur d'un axe analytique (P07-C) : mêmes quota, instantané et audit
    que les autres exports. Axe, exercice et période sont vérifiés avant le quota."""
    company = session.get(Company, company_id)
    if company is None:
        raise NotFoundError("Dossier introuvable.")
    axis = get_axis(session, company_id, axis_id)
    resolve_period(session, company_id, fiscal_year_id, date_from, date_to)
    check_quota(user.id, company_id)
    report = read_axis_report(
        user, company_id, axis_id,
        fiscal_year_id=fiscal_year_id, date_from=date_from, date_to=date_to, value_ids=value_ids,
    )  # fmt: skip
    document = axis_report_document(report, company)
    suffix = f"{_slug(axis.code)}-{report.date_from:%Y%m%d}-{report.date_to:%Y%m%d}"
    exported = _render(company, document, file_format, "analytique-axe", suffix)
    _audit(
        session,
        kind="analytique-axe",
        file_format=file_format,
        rows=sum(len(section.rows) for section in document.sections),
        periode=document.period,
        actor_user_id=user.id,
        ctx=ctx,
        details={"axe": axis.code, "valeurs_filtrees": len(set(value_ids))},
    )
    return exported


PayrollKind = Literal["bulletin-paie", "journal-paie"]


def generate_payroll(
    session: Session,
    company_id: uuid.UUID,
    resource_id: uuid.UUID,
    *,
    kind: PayrollKind,
    file_format: Format,
    actor_user_id: uuid.UUID,
    ctx: RequestContext,
) -> ExportFile:
    """Documents de paie simulée (P17) ; permission et module vérifiés par la route.
    Nom de fichier et audit ne portent que des identifiants, jamais le nom du salarié."""
    company = session.get(Company, company_id)
    if company is None:
        raise NotFoundError("Dossier introuvable.")
    # Une ressource absente ou d'un autre dossier ne consomme pas le quota.
    if kind == "bulletin-paie":
        runs.get_slip(session, company_id, resource_id)
    else:
        runs.get_run(session, company_id, resource_id)
    check_quota(actor_user_id, company_id)
    with lecture_instantanee(company_id) as snap:
        if kind == "bulletin-paie":
            document, period = payroll_documents.payslip(snap, company, resource_id)
        else:
            document, period = payroll_documents.journal(snap, company, resource_id)
    exported = _render(
        company, document, file_format, f"simulation-{kind}", f"{period:%Y%m}-{resource_id.hex[:8]}"
    )
    _audit(
        session,
        kind=kind,
        file_format=file_format,
        rows=sum(len(section.rows) for section in document.sections),
        periode=f"{period:%Y-%m}",
        actor_user_id=actor_user_id,
        ctx=ctx,
        entity_id=resource_id,
    )
    return exported
