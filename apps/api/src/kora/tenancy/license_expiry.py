"""Alertes d'expiration de licence (D2-a).

Chaque jour, pour un dossier dont le tenant est lié (RLS), la période en cours ou tout
juste terminée est comparée aux paliers 30, 7 et 1 jour(s) avant la fin, puis 0 (expirée
la veille ou peu avant). Une alerte par palier et par période, jamais deux
(`license_expiry_notices`, unicité en base). Elle est adressée aux dirigeants actifs du
dossier et, en copie interne, à l'adresse commerciale DSIG (`KORA_SALES_EMAIL`).

Aucune incidence sur les droits (décision D2) : une licence expirée ne coupe rien. Aucun
prix ni montant dans les messages. Une période suspendue, ou suivie d'une période déjà
programmée sans interruption, ne donne lieu à aucune alerte.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.email import templates
from kora.email.sender import OutgoingEmail
from kora.models.identity import Company, CompanyMembership, User
from kora.models.licenses import CommercialLicensePeriod, LicenseExpiryNotice
from kora.tenancy.roles import Role

THRESHOLDS = (30, 7, 1)
EXPIRED = 0
# Une licence terminée depuis plus longtemps n'est plus signalée : le premier balayage
# après la mise en service ne réveille pas des licences expirées depuis des mois.
EXPIRED_WINDOW_DAYS = 7


@dataclass(frozen=True, slots=True)
class DueNotice:
    license_id: uuid.UUID
    threshold_days: int
    kind: str
    offer_code: str
    ends_on: date
    days_left: int


def due_threshold(*, ends_on: date, today: date) -> int | None:
    """Palier dû à `today` pour une période qui prend fin le `ends_on` (exclu).

    Jours restants = `ends_on - today`. Le plus petit palier qui les couvre est dû (un
    balayage manqué ne fait pas sauter l'alerte) ; 0 après la fin, pendant
    `EXPIRED_WINDOW_DAYS` jours."""
    days_left = (ends_on - today).days
    if days_left <= 0:
        return EXPIRED if -days_left < EXPIRED_WINDOW_DAYS else None
    covering = [t for t in THRESHOLDS if days_left <= t]
    return min(covering) if covering else None


def _periods(session: Session, company_id: uuid.UUID) -> list[CommercialLicensePeriod]:
    return list(
        session.scalars(
            select(CommercialLicensePeriod)
            .where(CommercialLicensePeriod.tenant_id == company_id)
            .order_by(CommercialLicensePeriod.starts_on)
        )
    )


def _concerned(
    periods: list[CommercialLicensePeriod], today: date
) -> CommercialLicensePeriod | None:
    """Période en cours, sinon la dernière terminée."""
    current = next((p for p in periods if p.starts_on <= today < p.ends_on), None)
    if current is None:
        ended = [p for p in periods if p.ends_on <= today]
        current = ended[-1] if ended else None
    return current


def _followed(periods: list[CommercialLicensePeriod], period: CommercialLicensePeriod) -> bool:
    """Une période suivante commence le jour même de la fin : pas d'interruption."""
    return any(p.starts_on == period.ends_on for p in periods)


def find_due(session: Session, *, company_id: uuid.UUID, today: date) -> DueNotice | None:
    """Alerte due pour le dossier lié, ou None. Lecture seule, sous RLS."""
    periods = _periods(session, company_id)
    current = _concerned(periods, today)
    if current is None or current.suspended:
        return None
    if _followed(periods, current):
        return None  # suite déjà programmée, sans interruption
    threshold = due_threshold(ends_on=current.ends_on, today=today)
    if threshold is None:
        return None
    already = session.scalar(
        select(LicenseExpiryNotice.id).where(
            LicenseExpiryNotice.license_id == current.id,
            LicenseExpiryNotice.threshold_days == threshold,
        )
    )
    if already is not None:
        return None
    return DueNotice(
        license_id=current.id,
        threshold_days=threshold,
        kind=current.kind,
        offer_code=current.offer_code,
        ends_on=current.ends_on,
        days_left=(current.ends_on - today).days,
    )


def _recipients(session: Session, company_id: uuid.UUID) -> list[tuple[str, str]]:
    rows = session.execute(
        select(User.email, User.locale)
        .join(CompanyMembership, CompanyMembership.user_id == User.id)
        .where(
            CompanyMembership.company_id == company_id,
            CompanyMembership.role == Role.PME_DIRIGEANT.value,
            User.is_active.is_(True),
        )
        .order_by(User.email)
    )
    return [(row.email, row.locale) for row in rows]


def _situation(notice: DueNotice, locale: str) -> str:
    last_day = date.fromordinal(notice.ends_on.toordinal() - 1).isoformat()
    trial = notice.kind == "trial"
    if locale == "en":
        what = "trial" if trial else "subscription"
        if notice.threshold_days == EXPIRED:
            return f"Your Kora Finance {what} ended on {last_day}."
        return f"Your Kora Finance {what} ends on {last_day} ({notice.days_left} day(s) left)."
    what = "période d'essai" if trial else "abonnement"
    if notice.threshold_days == EXPIRED:
        return f"Votre {what} Kora Finance a pris fin le {last_day}."
    return (
        f"Votre {what} Kora Finance se termine le {last_day} (il reste {notice.days_left} jour(s))."
    )


def notify(session: Session, *, company_id: uuid.UUID, today: date) -> list[OutgoingEmail]:
    """Enregistre l'alerte due (une fois) et renvoie les emails à envoyer.

    L'appelant a lié le tenant et commet la transaction avec l'outbox : alerte, audit et
    emails sont durables ensemble. Une alerte concurrente déjà enregistrée = rien."""
    notice = find_due(session, company_id=company_id, today=today)
    if notice is None:
        return []
    try:
        with session.begin_nested():
            session.add(
                LicenseExpiryNotice(
                    tenant_id=company_id,
                    license_id=notice.license_id,
                    threshold_days=notice.threshold_days,
                    sent_on=today,
                )
            )
            session.flush()
    except IntegrityError:
        return []
    recipients = _recipients(session, company_id)
    record_event(
        session,
        action="commercial.license_expiry_notified",
        entity_type="commercial_license_period",
        entity_id=notice.license_id,
        payload={
            "palier_jours": notice.threshold_days,
            "fin": notice.ends_on.isoformat(),
            "destinataires": len(recipients),
        },
    )
    settings = get_settings()
    company = session.get_one(Company, company_id)
    url = f"{settings.web_public_url}/dossiers"
    emails = [
        templates.render(
            "license_expiry_owner",
            locale,
            to=email,
            url=url,
            company=company.legal_name,
            situation=_situation(notice, locale),
        )
        for email, locale in recipients
    ]
    if settings.sales_email:
        emails.append(
            templates.render(
                "license_expiry_internal",
                "fr",
                to=settings.sales_email,
                url=f"{settings.web_public_url}/administration/licences",
                company=company.legal_name,
                company_id=str(company_id),
                offer=notice.offer_code,
                situation=_situation(notice, "fr"),
                recipients=len(recipients),
            )
        )
    return emails


@dataclass(frozen=True, slots=True)
class LicenseStanding:
    """Situation de licence montrée aux membres du dossier (D2-b), sans prix."""

    status: str  # none | scheduled | trial | active | suspended | expired
    kind: str | None
    last_day: date | None
    days_left: int | None
    banner: bool


# Au-delà, un abonnement payant en cours n'est pas signalé dans l'application.
BANNER_DAYS = 30


def standing(session: Session, *, company_id: uuid.UUID, today: date) -> LicenseStanding:
    """Lecture seule sous RLS. Le bandeau est décidé ici, pas dans le navigateur :
    essai en cours, suspension, abonnement qui finit dans 30 jours ou moins, licence
    expirée — sauf si une période suivante est déjà programmée sans interruption."""
    periods = _periods(session, company_id)
    current = _concerned(periods, today)
    if current is None:
        upcoming = next((p for p in periods if p.starts_on > today), None)
        status = "scheduled" if upcoming is not None else "none"
        return LicenseStanding(status, None, None, None, banner=False)
    last_day = date.fromordinal(current.ends_on.toordinal() - 1)
    days_left = (current.ends_on - today).days
    followed = _followed(periods, current)
    if current.ends_on <= today:
        later = any(p.starts_on > today for p in periods)
        return LicenseStanding("expired", current.kind, last_day, days_left, banner=not later)
    if current.suspended:
        return LicenseStanding("suspended", current.kind, last_day, days_left, banner=True)
    if current.kind == "trial":
        return LicenseStanding("trial", "trial", last_day, days_left, banner=not followed)
    banner = days_left <= BANNER_DAYS and not followed
    return LicenseStanding("active", current.kind, last_day, days_left, banner=banner)
