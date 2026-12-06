"""Export analytique interne, sans modification du grand livre."""

import uuid

from sqlalchemy import select

from kora.accounting.analytic_document import analytic_document
from kora.accounting.analytic_totals import read_center_totals
from kora.core.errors import NotFoundError
from kora.db.snapshot import lecture_instantanee
from kora.exports.document import Document
from kora.models.common import utcnow
from kora.models.identity import Company, User
from kora.models.organization import FiscalYear


def read_analytic_document(
    user: User, company_id: uuid.UUID, fiscal_year_id: uuid.UUID
) -> Document:
    with lecture_instantanee(company_id) as session:
        rows = read_center_totals(session, user, company_id, fiscal_year_id)
        company = session.scalar(select(Company).where(Company.id == company_id))
        year = session.scalar(
            select(FiscalYear).where(
                FiscalYear.tenant_id == company_id, FiscalYear.id == fiscal_year_id
            )
        )
        if company is None or year is None:
            raise NotFoundError("Dossier ou exercice introuvable.")
        identifiers = " ".join(value for value in (company.rccm or "", company.nif or "") if value)
        return analytic_document(
            rows,
            company_name=company.legal_name,
            identifiers=identifiers,
            currency=company.currency,
            period=f"{year.start_date:%d/%m/%Y} — {year.end_date:%d/%m/%Y}",
            generated_at=utcnow(),
        )
