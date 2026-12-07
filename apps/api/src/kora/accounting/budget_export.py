"""Export budgétaire interne sous instantané, sans écriture comptable."""

import uuid

from sqlalchemy import select

from kora.accounting.budget_actuals import read_budget_actuals
from kora.accounting.budget_document import MonthlyBudgetLine, budget_document
from kora.accounting.budget_pacing import exercise_months, read_monthly_actuals
from kora.accounting.budget_phasing import current_phasings, monthly_budgets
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
        _, actuals = read_monthly_actuals(session, user, company_id, fiscal_year_id)
        by_account: dict[uuid.UUID, dict[str, int]] = {}
        for item in actuals:
            by_account.setdefault(item.account_id, {})[item.month] = item.actual
        phasings = current_phasings(
            session, company_id, [row.budget_id for row in rows if row.budget_id is not None]
        )
        months = exercise_months(year.start_date, year.end_date)
        shares: list[tuple[str, tuple[int, ...]]] = []
        for row in rows:
            if row.budget_id is None:
                raise RuntimeError("Budget sans identifiant.")
            _, weights = phasings.get(row.budget_id, (0, None))
            shares.append(
                (
                    row.number,
                    monthly_budgets(row.budget, weights, start=year.start_date, end=year.end_date),
                )
            )
        account_of = {row.number: row.account_id for row in rows}
        monthly = tuple(
            MonthlyBudgetLine(
                month=month,
                number=number,
                budget=parts[index],
                actual=by_account.get(account_of[number], {}).get(month, 0),
            )
            for index, month in enumerate(months)
            for number, parts in shares
        )
        identifiers = " ".join(value for value in (company.rccm or "", company.nif or "") if value)
        return budget_document(
            rows,
            monthly=monthly,
            company_name=company.legal_name,
            identifiers=identifiers,
            currency=company.currency,
            period=f"{year.start_date:%d/%m/%Y} — {year.end_date:%d/%m/%Y}",
            generated_at=utcnow(),
        )
