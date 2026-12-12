"""Administration plateforme des périmètres commerciaux (P05-C).

Réservée à l'administrateur DSIG (2FA selon la configuration). Aucune donnée
comptable n'est lue, aucun droit n'est créé sur un dossier. Un changement d'offre est
toujours permis : s'il laisse une consommation au-dessus du plafond, rien n'est bloqué
ni supprimé, l'alerte est renvoyée et tracée.

Ordre de verrouillage : voir `scope_store`.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.core.errors import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from kora.db.tenant import bind_tenant, current_tenant
from kora.models.commercial_scopes import (
    CommercialScopeAttachment,
    CommercialScopeEvent,
    CommercialScopeSubscription,
)
from kora.models.common import utcnow
from kora.models.identity import Company, Firm, User
from kora.models.offers import CommercialOfferVersion
from kora.tenancy.commercial_scope import ScopeKind
from kora.tenancy.license_suspension import clean_reason
from kora.tenancy.module_config import require_platform_admin
from kora.tenancy.quota_policy import QuotaPolicy
from kora.tenancy.quota_usage import Usage, usage_of
from kora.tenancy.scope_store import (
    active_attachment,
    count_attached_active,
    dossier_quota_error,
    find_overrun,
    insert_attachment,
    lock_company,
    lock_subscription,
    offer_policy,
    record_scope_event,
)
from kora.tenancy.scope_usage import scope_collaborators

_EXCLUSION_VIOLATION = "23P01"
_MAX_SEARCH = 100


@dataclass(frozen=True, slots=True)
class ScopeView:
    id: uuid.UUID
    kind: ScopeKind
    holder_id: uuid.UUID
    holder_name: str
    offer_code: str
    offer_version: int
    starts_on: date
    ends_on: date
    status: str  # scheduled | active | expired | closed
    mode: str
    dossiers: Usage
    collaborators: Usage


@dataclass(frozen=True, slots=True)
class AttachedDossier:
    company_id: uuid.UUID
    legal_name: str
    attached_at: datetime
    archived_at: datetime | None


@dataclass(frozen=True, slots=True)
class ScopeEventView:
    id: int
    occurred_at: datetime
    action: str
    actor_name: str
    company_name: str | None
    reason: str | None
    payload: dict[str, object]


@dataclass(frozen=True, slots=True)
class Named:
    id: uuid.UUID
    name: str


def _platform(session: Session, actor_id: uuid.UUID) -> None:
    if current_tenant(session) is not None:
        raise ForbiddenError("Contexte plateforme obligatoire.")
    require_platform_admin(session, actor_id)


def scope_status(subscription: CommercialScopeSubscription, day: date) -> str:
    if subscription.closed_at is not None:
        return "closed"
    if day < subscription.starts_on:
        return "scheduled"
    return "expired" if day >= subscription.ends_on else "active"


def _view(session: Session, row: CommercialScopeSubscription, holder_name: str) -> ScopeView:
    policy = offer_policy(session, row.offer_code, row.offer_version)
    holder_id = row.firm_id or row.company_id
    assert holder_id is not None  # noqa: S101 (contrainte holder_consistent)
    return ScopeView(
        id=row.id,
        kind=ScopeKind(row.kind),
        holder_id=holder_id,
        holder_name=holder_name,
        offer_code=row.offer_code,
        offer_version=row.offer_version,
        starts_on=row.starts_on,
        ends_on=row.ends_on,
        status=scope_status(row, utcnow().date()),
        mode=get_settings().commercial_quota_mode,
        dossiers=usage_of(count_attached_active(session, row.id), policy.active_dossiers),
        collaborators=usage_of(scope_collaborators(session, row), policy.collaborators),
    )


_HOLDER = aliased(Company)
_HOLDER_NAME = func.coalesce(Firm.name, _HOLDER.legal_name)


def _with_holder() -> Select[CommercialScopeSubscription, str]:
    return (
        select(CommercialScopeSubscription, _HOLDER_NAME)
        .outerjoin(Firm, Firm.id == CommercialScopeSubscription.firm_id)
        .outerjoin(_HOLDER, _HOLDER.id == CommercialScopeSubscription.company_id)
    )


def _exceeded() -> ColumnElement[bool]:
    active = (
        select(func.count())
        .select_from(CommercialScopeAttachment)
        .join(Company, Company.id == CommercialScopeAttachment.company_id)
        .where(
            CommercialScopeAttachment.subscription_id == CommercialScopeSubscription.id,
            CommercialScopeAttachment.detached_at.is_(None),
            Company.archived_at.is_(None),
        )
        .correlate(CommercialScopeSubscription)
        .scalar_subquery()
    )
    limit = (
        select(CommercialOfferVersion.active_dossiers)
        .where(
            CommercialOfferVersion.code == CommercialScopeSubscription.offer_code,
            CommercialOfferVersion.version == CommercialScopeSubscription.offer_version,
        )
        .correlate(CommercialScopeSubscription)
        .scalar_subquery()
    )
    return active > limit  # plafond NULL : jamais en dépassement


def list_scopes(
    session: Session, *, actor_id: uuid.UUID, exceeded_only: bool, limit: int, offset: int
) -> tuple[list[ScopeView], int]:
    _platform(session, actor_id)
    query = _with_holder()
    if exceeded_only:
        query = query.where(CommercialScopeSubscription.closed_at.is_(None), _exceeded())
    total = session.execute(
        select(func.count()).select_from(
            query.with_only_columns(CommercialScopeSubscription.id).subquery()
        )
    ).scalar_one()
    rows = session.execute(
        query.order_by(
            CommercialScopeSubscription.closed_at.is_not(None),
            _HOLDER_NAME,
            CommercialScopeSubscription.starts_on.desc(),
            CommercialScopeSubscription.id,
        )
        .limit(limit)
        .offset(offset)
    ).all()
    return [_view(session, row, name) for row, name in rows], total


def read_scope(
    session: Session, *, actor_id: uuid.UUID, subscription_id: uuid.UUID
) -> tuple[ScopeView, list[AttachedDossier]]:
    _platform(session, actor_id)
    return _scope_view(session, subscription_id), _attached(session, subscription_id)


def _scope_view(session: Session, subscription_id: uuid.UUID) -> ScopeView:
    row = session.execute(
        _with_holder().where(CommercialScopeSubscription.id == subscription_id)
    ).one_or_none()
    if row is None:
        raise NotFoundError("Abonnement de périmètre introuvable.")
    return _view(session, row[0], row[1])


def _attached(session: Session, subscription_id: uuid.UUID) -> list[AttachedDossier]:
    rows = session.execute(
        select(
            Company.id,
            Company.legal_name,
            CommercialScopeAttachment.attached_at,
            Company.archived_at,
        )
        .join(CommercialScopeAttachment, CommercialScopeAttachment.company_id == Company.id)
        .where(
            CommercialScopeAttachment.subscription_id == subscription_id,
            CommercialScopeAttachment.detached_at.is_(None),
        )
        .order_by(Company.legal_name, Company.id)
    ).all()
    return [AttachedDossier(*row) for row in rows]


def list_scope_events(
    session: Session, *, actor_id: uuid.UUID, subscription_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[ScopeEventView], int]:
    _platform(session, actor_id)
    if session.get(CommercialScopeSubscription, subscription_id) is None:
        raise NotFoundError("Abonnement de périmètre introuvable.")
    condition = CommercialScopeEvent.subscription_id == subscription_id
    total = session.execute(
        select(func.count()).select_from(CommercialScopeEvent).where(condition)
    ).scalar_one()
    rows = session.execute(
        select(CommercialScopeEvent, User.full_name, Company.legal_name)
        .join(User, User.id == CommercialScopeEvent.actor_user_id)
        .outerjoin(Company, Company.id == CommercialScopeEvent.company_id)
        .where(condition)
        .order_by(CommercialScopeEvent.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [
        ScopeEventView(
            id=event.id,
            occurred_at=event.occurred_at,
            action=event.action,
            actor_name=actor,
            company_name=company,
            reason=event.reason,
            payload=event.payload,
        )
        for event, actor, company in rows
    ], total


def list_offers(session: Session, *, actor_id: uuid.UUID) -> list[CommercialOfferVersion]:
    _platform(session, actor_id)
    return list(
        session.scalars(
            select(CommercialOfferVersion).order_by(
                CommercialOfferVersion.code, CommercialOfferVersion.version.desc()
            )
        )
    )


def search_holders(
    session: Session, *, actor_id: uuid.UUID, kind: ScopeKind, search: str
) -> list[Named]:
    """Cabinets ou entreprises pouvant porter un abonnement : identifiant et nom seuls."""
    _platform(session, actor_id)
    if kind is ScopeKind.FIRM:
        firms = select(Firm.id, Firm.name).where(Firm.name.icontains(search, autoescape=True))
        rows = session.execute(firms.order_by(Firm.name, Firm.id).limit(_MAX_SEARCH)).all()
    else:
        companies = select(Company.id, Company.legal_name).where(
            Company.legal_name.icontains(search, autoescape=True)
        )
        rows = session.execute(
            companies.order_by(Company.legal_name, Company.id).limit(_MAX_SEARCH)
        ).all()
    return [Named(row[0], row[1]) for row in rows]


def list_candidates(
    session: Session, *, actor_id: uuid.UUID, subscription_id: uuid.UUID, search: str
) -> list[Named]:
    """Dossiers sans périmètre actif. Cabinet : ses dossiers seulement ; entreprise : le
    choix reste à l'administrateur, rien n'est déduit des accès des utilisateurs."""
    _platform(session, actor_id)
    subscription = session.get(CommercialScopeSubscription, subscription_id)
    if subscription is None:
        raise NotFoundError("Abonnement de périmètre introuvable.")
    query = select(Company.id, Company.legal_name).where(
        Company.legal_name.icontains(search, autoescape=True),
        ~select(CommercialScopeAttachment.id)
        .where(
            CommercialScopeAttachment.company_id == Company.id,
            CommercialScopeAttachment.detached_at.is_(None),
        )
        .exists(),
    )
    if subscription.firm_id is not None:
        query = query.where(Company.firm_id == subscription.firm_id)
    else:
        query = query.order_by(Company.id != subscription.company_id)  # le titulaire d'abord
    rows = session.execute(query.order_by(Company.legal_name, Company.id).limit(_MAX_SEARCH)).all()
    return [Named(row[0], row[1]) for row in rows]


# --- Écritures : chaque opération valide elle-même sa transaction


def _published(session: Session, code: str, version: int) -> QuotaPolicy:
    if session.get(CommercialOfferVersion, (code, version)) is None:
        raise NotFoundError("Version d'offre non publiée.")
    return offer_policy(session, code, version)


def _platform_audit(
    session: Session,
    *,
    action: str,
    subscription_id: uuid.UUID,
    actor_id: uuid.UUID,
    ip_address: str | None,
    payload: dict[str, object],
) -> None:
    record_event(
        session,
        action=action,
        entity_type="commercial_scope",
        entity_id=subscription_id,
        actor_user_id=actor_id,
        ip_address=ip_address,
        payload=payload,
    )


def open_scope(
    session: Session,
    *,
    actor_id: uuid.UUID,
    ip_address: str | None,
    kind: ScopeKind,
    holder_id: uuid.UUID,
    offer_code: str,
    offer_version: int,
    starts_on: date,
    ends_on: date,
    reason: str,
) -> ScopeView:
    """Ouvre un abonnement ; aucun dossier n'est rattaché d'office."""
    cleaned = clean_reason(reason)
    _platform(session, actor_id)
    if ends_on <= starts_on:
        raise BusinessRuleError("La fin doit être postérieure au début.")
    _published(session, offer_code, offer_version)
    if kind is ScopeKind.FIRM:
        holder_found = session.get(Firm, holder_id) is not None
    else:
        holder_found = session.get(Company, holder_id) is not None
    if not holder_found:
        raise NotFoundError("Titulaire introuvable.")
    row = CommercialScopeSubscription(
        id=uuid.uuid4(),
        kind=kind.value,
        firm_id=holder_id if kind is ScopeKind.FIRM else None,
        company_id=holder_id if kind is ScopeKind.COMPANY else None,
        offer_code=offer_code,
        offer_version=offer_version,
        starts_on=starts_on,
        ends_on=ends_on,
        created_by_user_id=actor_id,
    )
    _flush_period(session, row, new=True)
    payload: dict[str, object] = {
        "kind": kind.value,
        "holder_id": str(holder_id),
        "offer_code": offer_code,
        "offer_version": offer_version,
        "starts_on": starts_on.isoformat(),
        "ends_on": ends_on.isoformat(),
    }
    record_scope_event(
        session,
        row.id,
        action="opened",
        actor_id=actor_id,
        reason=cleaned,
        payload=payload,
    )
    _platform_audit(
        session,
        action="commercial.scope_opened",
        subscription_id=row.id,
        actor_id=actor_id,
        ip_address=ip_address,
        payload={**payload, "reason": cleaned},
    )
    session.commit()
    return _scope_view(session, row.id)


def _flush_period(session: Session, row: CommercialScopeSubscription, *, new: bool) -> None:
    try:
        with session.begin_nested():
            if new:
                session.add(row)
            session.flush()
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) != _EXCLUSION_VIOLATION:
            raise
        session.rollback()
        raise ConflictError("Un autre abonnement du titulaire couvre déjà ces dates.") from exc


def _locked_open(session: Session, subscription_id: uuid.UUID) -> CommercialScopeSubscription:
    row = lock_subscription(session, subscription_id)
    if row.closed_at is not None:
        raise ConflictError("Cet abonnement est clos.")
    return row


def change_offer(
    session: Session,
    *,
    actor_id: uuid.UUID,
    ip_address: str | None,
    subscription_id: uuid.UUID,
    offer_code: str,
    offer_version: int,
    expected_offer_code: str,
    expected_offer_version: int,
    reason: str,
) -> ScopeView:
    """Toujours permis, même si la consommation dépasse le nouveau plafond (alerte)."""
    cleaned = clean_reason(reason)
    _platform(session, actor_id)
    policy = _published(session, offer_code, offer_version)
    row = _locked_open(session, subscription_id)
    if (row.offer_code, row.offer_version) != (expected_offer_code, expected_offer_version):
        raise ConflictError("L'offre a changé entre-temps ; actualisez avant de réessayer.")
    if (offer_code, offer_version) == (row.offer_code, row.offer_version):
        raise BusinessRuleError("Cette version d'offre est déjà appliquée.")
    used = count_attached_active(session, row.id)
    payload: dict[str, object] = {
        "previous_offer_code": row.offer_code,
        "previous_offer_version": row.offer_version,
        "offer_code": offer_code,
        "offer_version": offer_version,
        "used": used,
        "limit": policy.active_dossiers,
        "exceeded": policy.active_dossiers is not None and used > policy.active_dossiers,
        "mode": get_settings().commercial_quota_mode,
    }
    row.offer_code = offer_code
    row.offer_version = offer_version
    session.flush()
    record_scope_event(
        session, row.id, action="offer_changed", actor_id=actor_id, reason=cleaned, payload=payload
    )
    _platform_audit(
        session,
        action="commercial.scope_offer_changed",
        subscription_id=row.id,
        actor_id=actor_id,
        ip_address=ip_address,
        payload={**payload, "reason": cleaned},
    )
    session.commit()
    return _scope_view(session, row.id)


def change_end_date(
    session: Session,
    *,
    actor_id: uuid.UUID,
    ip_address: str | None,
    subscription_id: uuid.UUID,
    ends_on: date,
    reason: str,
) -> ScopeView:
    """Prolonge ou raccourcit l'abonnement ; les rattachements sont conservés."""
    cleaned = clean_reason(reason)
    _platform(session, actor_id)
    row = _locked_open(session, subscription_id)
    if ends_on <= row.starts_on:
        raise BusinessRuleError("La fin doit être postérieure au début.")
    if ends_on == row.ends_on:
        raise BusinessRuleError("Cette date de fin est déjà appliquée.")
    payload: dict[str, object] = {
        "previous_ends_on": row.ends_on.isoformat(),
        "ends_on": ends_on.isoformat(),
    }
    row.ends_on = ends_on
    _flush_period(session, row, new=False)
    record_scope_event(
        session,
        row.id,
        action="end_date_changed",
        actor_id=actor_id,
        reason=cleaned,
        payload=payload,
    )
    _platform_audit(
        session,
        action="commercial.scope_end_date_changed",
        subscription_id=row.id,
        actor_id=actor_id,
        ip_address=ip_address,
        payload={**payload, "reason": cleaned},
    )
    session.commit()
    return _scope_view(session, row.id)


def close_scope(
    session: Session,
    *,
    actor_id: uuid.UUID,
    ip_address: str | None,
    subscription_id: uuid.UUID,
    reason: str,
) -> ScopeView:
    """Clôt l'abonnement et détache ses dossiers, sans aucun effet sur leurs données."""
    cleaned = clean_reason(reason)
    _platform(session, actor_id)
    row = _locked_open(session, subscription_id)
    now = utcnow()
    attachments = session.scalars(
        select(CommercialScopeAttachment).where(
            CommercialScopeAttachment.subscription_id == row.id,
            CommercialScopeAttachment.detached_at.is_(None),
        )
    ).all()
    for attachment in attachments:
        attachment.detached_at = now
        attachment.detached_by_user_id = actor_id
    row.closed_at = now
    session.flush()
    payload: dict[str, object] = {
        "detached_company_ids": [str(attachment.company_id) for attachment in attachments]
    }
    record_scope_event(
        session, row.id, action="closed", actor_id=actor_id, reason=cleaned, payload=payload
    )
    _platform_audit(
        session,
        action="commercial.scope_closed",
        subscription_id=row.id,
        actor_id=actor_id,
        ip_address=ip_address,
        payload={**payload, "reason": cleaned},
    )
    session.commit()
    return _scope_view(session, row.id)


def attach_dossier(
    session: Session,
    *,
    actor_id: uuid.UUID,
    ip_address: str | None,
    subscription_id: uuid.UUID,
    company_id: uuid.UUID,
    reason: str,
) -> ScopeView:
    cleaned = clean_reason(reason)
    _platform(session, actor_id)
    row = _locked_open(session, subscription_id)
    if row.ends_on <= utcnow().date():
        raise BusinessRuleError("Cet abonnement est échu : prolongez-le avant de rattacher.")
    company = lock_company(session, company_id)
    if row.firm_id is not None and company.firm_id != row.firm_id:
        raise BusinessRuleError("Ce dossier n'est pas géré par ce cabinet.")
    if active_attachment(session, company_id) is not None:
        raise ConflictError("Ce dossier est déjà rattaché à un périmètre commercial.")
    # Un dossier archivé ne consomme rien : le contrôle aura lieu à sa réactivation.
    overrun = find_overrun(session, row, "attachment") if company.archived_at is None else None
    bind_tenant(session, company_id)
    if overrun is not None and overrun.mode == "enforce":
        record_scope_event(
            session,
            row.id,
            action="quota_refused",
            actor_id=actor_id,
            company_id=company_id,
            reason=cleaned,
            payload=overrun.payload(),
        )
        record_event(
            session,
            action="quota.dossiers.refused",
            entity_type="company",
            entity_id=company_id,
            actor_user_id=actor_id,
            ip_address=ip_address,
            payload={"operation": overrun.operation, "mode": overrun.mode},
        )
        session.commit()
        raise dossier_quota_error()
    insert_attachment(
        session,
        row,
        company_id=company_id,
        actor_id=actor_id,
        origin="attachment",
        reason=cleaned,
        overrun=overrun,
        ip_address=ip_address,
    )
    session.commit()
    bind_tenant(session, None)
    return _scope_view(session, row.id)


def detach_dossier(
    session: Session,
    *,
    actor_id: uuid.UUID,
    ip_address: str | None,
    subscription_id: uuid.UUID,
    company_id: uuid.UUID,
    reason: str,
) -> ScopeView:
    """Retire le dossier du périmètre ; le rattachement passé reste dans l'historique."""
    cleaned = clean_reason(reason)
    _platform(session, actor_id)
    row = _locked_open(session, subscription_id)
    attachment = active_attachment(session, company_id)
    if attachment is None or attachment.subscription_id != row.id:
        raise NotFoundError("Ce dossier n'est pas rattaché à cet abonnement.")
    attachment.detached_at = utcnow()
    attachment.detached_by_user_id = actor_id
    session.flush()
    record_scope_event(
        session,
        row.id,
        action="dossier_detached",
        actor_id=actor_id,
        company_id=company_id,
        reason=cleaned,
    )
    bind_tenant(session, company_id)
    record_event(
        session,
        action="commercial.scope_detached",
        entity_type="commercial_scope",
        entity_id=row.id,
        actor_user_id=actor_id,
        ip_address=ip_address,
        payload={"kind": row.kind},
    )
    session.commit()
    bind_tenant(session, None)
    return _scope_view(session, row.id)
