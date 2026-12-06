"""Export budgétaire interne sous instantané, sans écriture comptable."""

import uuid

from sqlalchemy import select

from kora.accounting.budget_actuals import read_budget_actuals
from kora.accounting.budget_document import budget_document
from kora.core.errors import NotFoundError
from kora.db.snapshot import lecture_instantanee
from kora.exports.document import Document
from kora.models.common import utcnow
from kora.models.identity import Company, User
from kora.models.organization import FiscalYear


def read_budget_document(user: User, company_id: uuid.UUID, fiscal_year_id: uuid.UUID) -> Document:
    with lecture_instantanee(company_id) as session:
        rows = read_budget_actuals(session, user, company_id, fiscal_year_id)
        company = session.scalar(select(Company).where(Company.id == company_id))
        year = session.scalar(
            select(FiscalYear).where(
                FiscalYear.tenant_id == company_id, FiscalYear.id == fiscal_year_id
            )
        )
        if company is None or year is None:
            raise NotFoundError("Dossier ou exercice introuvable.")
        identifiers = " ".join(value for value in (company.rccm or "", company.nif or "") if value)
        return budget_document(
            rows,
            company_name=company.legal_name,
            identifiers=identifiers,
            currency=company.currency,
            period=f"{year.start_date:%d/%m/%Y} — {year.end_date:%d/%m/%Y}",
            generated_at=utcnow(),
        )
