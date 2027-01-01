"""Couverture des exercices d'un dossier et rappel de fin d'exercice par e-mail.

Lecture sous la RLS du dossier (session liée au tenant par la route ou le worker). Le
rappel part une seule fois par exercice, `REMINDER_DAYS` jours avant sa fin, quand aucun
exercice ne lui fait suite : l'unicité est garantie en base par une mise à jour
conditionnelle de `fiscal_years.renewal_reminded_on` (migration 0083). Destinataires :
membres actifs du dossier dont le rôle permet de créer un exercice
(`fiscal_years:manage`). Rien n'est créé ni clôturé automatiquement.
"""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.email import templates
from kora.email.sender import OutgoingEmail
from kora.models.identity import Company, CompanyMembership, User
from kora.models.organization import FiscalYear
from kora.organization import fiscal_coverage
from kora.organization.fiscal_coverage import Coverage, Period
from kora.tenancy.permissions import ROLE_PERMISSIONS, Permission
from kora.tenancy.roles import COMPANY_ROLES

# Rôles de dossier autorisés à créer un exercice (source unique : la matrice).
MANAGER_ROLES = tuple(
    role.value for role in COMPANY_ROLES if Permission.FISCAL_YEARS_MANAGE in ROLE_PERMISSIONS[role]
)


def _years(session: Session, company_id: uuid.UUID) -> list[FiscalYear]:
    return list(
        session.scalars(
            select(FiscalYear)
            .where(FiscalYear.tenant_id == company_id)
            .order_by(FiscalYear.start_date)
        )
    )


def company_coverage(session: Session, company_id: uuid.UUID, today: date) -> Coverage:
    """État de couverture de `today` pour le dossier lié. Lecture seule."""
    periods = [Period(start=y.start_date, end=y.end_date) for y in _years(session, company_id)]
    return fiscal_coverage.coverage(periods, today)


def _recipients(session: Session, company_id: uuid.UUID) -> list[tuple[str, str]]:
    rows = session.execute(
        select(User.email, User.locale)
        .join(CompanyMembership, CompanyMembership.user_id == User.id)
        .where(
            CompanyMembership.company_id == company_id,
            CompanyMembership.role.in_(MANAGER_ROLES),
            User.is_active.is_(True),
        )
        .order_by(User.email)
    )
    return [(row.email, row.locale) for row in rows]


def _situation(cov: Coverage, current: Period, locale: str) -> str:
    end = current.end.isoformat()
    start, stop = cov.proposed.start.isoformat(), cov.proposed.end.isoformat()
    if locale == "en":
        return (
            f"The current financial year ends on {end} ({cov.days_left} day(s) left) and the "
            f"next one has not been created yet. Without it, nothing dated after {end} can be "
            f"recorded. Suggested next year: {start} to {stop}."
        )
    return (
        f"L'exercice en cours se termine le {end} (il reste {cov.days_left} jour(s)) et "
        f"l'exercice suivant n'est pas encore créé. Sans lui, aucune pièce datée après le {end} "
        f"ne pourra être enregistrée. Exercice proposé : du {start} au {stop}."
    )


def notify(session: Session, *, company_id: uuid.UUID, today: date) -> list[OutgoingEmail]:
    """Enregistre le rappel dû (une fois par exercice) et renvoie les e-mails à envoyer.

    L'appelant a lié le tenant et commet avec l'outbox : rappel, audit et e-mails sont
    durables ensemble. Un rappel déjà enregistré (même en concurrence) = rien."""
    cov = company_coverage(session, company_id, today)
    current = cov.current
    if current is None or not fiscal_coverage.reminder_due(cov):
        return []
    recipients = _recipients(session, company_id)
    if not recipients:
        # Personne pour agir aujourd'hui : rien n'est consommé, nouvel essai demain.
        return []
    marked = session.execute(
        update(FiscalYear)
        .where(
            FiscalYear.tenant_id == company_id,
            FiscalYear.start_date == current.start,
            FiscalYear.end_date == current.end,
            FiscalYear.renewal_reminded_on.is_(None),
        )
        .values(renewal_reminded_on=today)
        .returning(FiscalYear.id)
    ).scalar_one_or_none()
    if marked is None:
        return []
    record_event(
        session,
        action="fiscal_year.renewal_reminded",
        entity_type="fiscal_year",
        entity_id=marked,
        payload={
            "fin": current.end.isoformat(),
            "jours_restants": cov.days_left,
            "destinataires": len(recipients),
        },
    )
    settings = get_settings()
    company = session.get_one(Company, company_id)
    url = f"{settings.web_public_url}/dossiers/{company_id}/parametres/exercices"
    return [
        templates.render(
            "fiscal_year_renewal",
            locale,
            to=email,
            url=url,
            company=company.legal_name,
            situation=_situation(cov, current, locale),
        )
        for email, locale in recipients
    ]
