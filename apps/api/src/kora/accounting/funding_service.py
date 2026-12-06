"""Génération interne d'un document de financement, sans partage externe."""

import uuid
from datetime import date

from sqlalchemy import select

from kora.accounting.funding_document import funding_document
from kora.accounting.reports import resolve_period
from kora.accounting.statements import compute
from kora.core.errors import BusinessRuleError, ForbiddenError, NotFoundError
from kora.db.snapshot import lecture_instantanee
from kora.exports.document import Document
from kora.exports.pdf import render
from kora.exports.xlsx import render as render_xlsx
from kora.models.common import utcnow
from kora.models.identity import Company, User
from kora.tenancy.access import resolve_role
from kora.tenancy.permissions import Permission, permissions_for


def _read_funding_document(
    user: User, company_id: uuid.UUID, fiscal_year_id: uuid.UUID, date_to: date | None = None
) -> Document:
    with lecture_instantanee(company_id) as session:
        role = resolve_role(session, user, company_id)
        if role is None:
            raise NotFoundError("Dossier introuvable.")
        if not user.is_active or Permission.ENTRIES_READ not in permissions_for(role):
            raise ForbiddenError("Votre rôle ne permet pas cette action.")
        company = session.scalar(select(Company).where(Company.id == company_id))
        if company is None:
            raise NotFoundError("Dossier introuvable.")
        period = resolve_period(session, company_id, fiscal_year_id, None, date_to)
        statements = compute(session, company_id, period.fiscal_year, period.date_to)
        identifiers = " ".join(value for value in (company.rccm or "", company.nif or "") if value)
        try:
            document = funding_document(
                statements,
                company_name=company.legal_name,
                identifiers=identifiers,
                currency=company.currency,
                generated_at=utcnow(),
            )
        except ValueError as exc:
            raise BusinessRuleError(str(exc)) from exc
    return document


def generate_funding_pdf(
    user: User, company_id: uuid.UUID, fiscal_year_id: uuid.UUID, date_to: date | None = None
) -> bytes:
    return render(_read_funding_document(user, company_id, fiscal_year_id, date_to))


def generate_funding_xlsx(
    user: User, company_id: uuid.UUID, fiscal_year_id: uuid.UUID, date_to: date | None = None
) -> bytes:
    return render_xlsx(_read_funding_document(user, company_id, fiscal_year_id, date_to))
