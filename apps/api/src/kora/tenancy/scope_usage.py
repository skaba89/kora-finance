"""Consommation commerciale vue par le client, en lecture seule (P05-C).

Confidentialité : le dirigeant d'un dossier géré par un cabinet ne voit jamais la
consommation du cabinet, et un dossier rattaché au périmètre d'une autre entreprise ne
voit les chiffres que si l'utilisateur administre aussi cette entreprise.
"""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.core.config import get_settings
from kora.core.errors import ForbiddenError, NotFoundError
from kora.models.commercial_scopes import CommercialScopeSubscription
from kora.models.common import utcnow
from kora.models.identity import FirmMembership, User
from kora.tenancy.access import resolve_role
from kora.tenancy.collaborator_quota import collaborator_count
from kora.tenancy.commercial_scope import ScopeKind
from kora.tenancy.permissions import Permission, permissions_for
from kora.tenancy.quota_query import policy_at
from kora.tenancy.quota_usage import Usage, usage_of
from kora.tenancy.roles import Role
from kora.tenancy.scope_store import active_attachment, count_attached_active, offer_policy


@dataclass(frozen=True, slots=True)
class ScopeConsumption:
    kind: ScopeKind
    starts_on: date
    ends_on: date
    # None : l'utilisateur n'administre pas le titulaire, les chiffres sont masqués.
    dossiers: Usage | None
    collaborators: Usage | None


@dataclass(frozen=True, slots=True)
class FirmConsumption:
    mode: str
    scope: ScopeConsumption | None


@dataclass(frozen=True, slots=True)
class CompanyConsumption:
    mode: str
    # Licence du dossier lui-même (C01-B) : collaborateurs du dossier.
    licensed: bool
    collaborators: Usage
    scope: ScopeConsumption | None


def scope_collaborators(session: Session, subscription: CommercialScopeSubscription) -> int:
    """Cabinet : membres du cabinet ; entreprise : collaborateurs du dossier titulaire.

    Chiffre indicatif : le seul contrôle de collaborateurs reste celui de la licence
    par dossier (`collaborator_quota`)."""
    if subscription.firm_id is not None:
        return session.execute(
            select(func.count())
            .select_from(FirmMembership)
            .where(FirmMembership.firm_id == subscription.firm_id)
        ).scalar_one()
    assert subscription.company_id is not None  # noqa: S101 (contrainte holder_consistent)
    return collaborator_count(session, subscription.company_id)


def _in_force(subscription: CommercialScopeSubscription, today: date) -> bool:
    return subscription.closed_at is None and subscription.starts_on <= today < subscription.ends_on


def _consumption(
    session: Session, subscription: CommercialScopeSubscription, *, visible: bool
) -> ScopeConsumption:
    dossiers = collaborators = None
    if visible:
        policy = offer_policy(session, subscription.offer_code, subscription.offer_version)
        dossiers = usage_of(count_attached_active(session, subscription.id), policy.active_dossiers)
        collaborators = usage_of(scope_collaborators(session, subscription), policy.collaborators)
    return ScopeConsumption(
        kind=ScopeKind(subscription.kind),
        starts_on=subscription.starts_on,
        ends_on=subscription.ends_on,
        dossiers=dossiers,
        collaborators=collaborators,
    )


def _administers(
    session: Session, user: User, role: Role, subscription: CommercialScopeSubscription
) -> bool:
    if subscription.firm_id is not None:
        return role is Role.CABINET_ADMIN
    assert subscription.company_id is not None  # noqa: S101 (contrainte holder_consistent)
    holder_role = resolve_role(session, user, subscription.company_id)
    return holder_role is not None and Permission.COMPANY_UPDATE in permissions_for(holder_role)


def company_consumption(
    session: Session, *, user: User, role: Role, company_id: uuid.UUID
) -> CompanyConsumption:
    """Tenant déjà lié et permission d'administration du dossier déjà vérifiée."""
    today = utcnow().date()
    policy = policy_at(session, company_id, today)
    attachment = active_attachment(session, company_id)
    scope = None
    if attachment is not None:
        subscription = session.get_one(CommercialScopeSubscription, attachment.subscription_id)
        if _in_force(subscription, today):
            scope = _consumption(
                session,
                subscription,
                visible=_administers(session, user, role, subscription),
            )
    return CompanyConsumption(
        mode=get_settings().commercial_quota_mode,
        licensed=policy is not None,
        collaborators=usage_of(
            collaborator_count(session, company_id), policy.collaborators if policy else None
        ),
        scope=scope,
    )


def firm_consumption(session: Session, *, user: User, firm_id: uuid.UUID) -> FirmConsumption:
    """Réservé à l'administrateur du cabinet ; 404 pour un non-membre."""
    role = session.execute(
        select(FirmMembership.role).where(
            FirmMembership.firm_id == firm_id, FirmMembership.user_id == user.id
        )
    ).scalar_one_or_none()
    if role is None:
        raise NotFoundError("Cabinet introuvable.")
    if role != Role.CABINET_ADMIN:
        raise ForbiddenError("Action réservée aux administrateurs du cabinet.")
    today = utcnow().date()
    subscription = session.execute(
        select(CommercialScopeSubscription).where(
            CommercialScopeSubscription.firm_id == firm_id,
            CommercialScopeSubscription.closed_at.is_(None),
            CommercialScopeSubscription.starts_on <= today,
            CommercialScopeSubscription.ends_on > today,
        )
    ).scalar_one_or_none()
    return FirmConsumption(
        mode=get_settings().commercial_quota_mode,
        scope=_consumption(session, subscription, visible=True) if subscription else None,
    )
