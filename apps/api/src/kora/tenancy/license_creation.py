"""Première attribution d'une licence par l'administration plateforme.

Ouvre une période d'essai ou payée sur une version d'offre publiée, sans
paiement constaté ni effet sur les droits métier. Les protections
(administrateur actif, offre publiée, chevauchement) sont celles
d'`assign_license` ; ce module ajoute le motif et le refus du rétroactif.
"""

import uuid
from datetime import date

from sqlalchemy.orm import Session

from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError
from kora.models.common import utcnow
from kora.tenancy.license_assignment import assign_license
from kora.tenancy.license_suspension import clean_reason
from kora.tenancy.licenses import LicenseKind, LicensePeriod


def create_license(
    session: Session,
    *,
    actor_id: uuid.UUID,
    company_id: uuid.UUID,
    offer_code: str,
    offer_version: int,
    kind: LicenseKind,
    starts_on: date,
    ends_on: date,
    reason: str,
    today: date | None = None,
) -> uuid.UUID:
    """Insère une période ; le commit appartient à l'appelant.

    Pas d'attribution rétroactive, comme pour le renouvellement (décision
    métier du 2026-11-24) : le début doit être aujourd'hui ou plus tard.
    `today` est injectable pour les tests ; par défaut, date UTC (Guinée : UTC+0).
    Aucune durée d'essai n'est imposée : la grille commerciale n'est pas validée.
    """
    if (
        type(starts_on) is not date
        or type(ends_on) is not date
        or not isinstance(kind, LicenseKind)
        or (today is not None and type(today) is not date)
    ):
        raise BusinessRuleError("Dates ou type de licence invalides.")
    cleaned_reason = clean_reason(reason)
    if starts_on < (today or utcnow().date()):
        raise BusinessRuleError(
            "Attribution rétroactive refusée : la période doit commencer aujourd'hui ou plus tard."
        )
    try:
        period = LicensePeriod(
            tenant_id=company_id,
            offer_code=offer_code,
            offer_version=offer_version,
            kind=kind,
            starts_on=starts_on,
            ends_on=ends_on,
        )
    except ValueError as exc:
        raise BusinessRuleError(str(exc)) from exc
    new_id = assign_license(session, actor_id=actor_id, period=period)
    # assign_license a relié le dossier : l'événement rejoint sa chaîne d'audit.
    record_event(
        session,
        action="commercial.license_created",
        entity_type="commercial_license",
        entity_id=new_id,
        actor_user_id=actor_id,
        payload={"reason": cleaned_reason},
    )
    return new_id
