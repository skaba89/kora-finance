"""Périmètres commerciaux persistés : verrous, comptage et contrôle du quota (P05-C).

Ordre de verrouillage UNIQUE, à respecter par toute opération qui change le nombre de
dossiers actifs d'un périmètre ou l'état d'archivage d'un dossier :

1. l'abonnement de périmètre (`commercial_scope_subscriptions`, FOR UPDATE) ;
2. la société (`companies`, FOR UPDATE) ;
3. la tête de la chaîne d'audit (`record_event`, une seule chaîne par opération).

Les verrous antérieurs au lot (quota de collaborateurs, dirigeants, modules,
facturation) prennent la société puis l'audit : ils sont un suffixe de cet ordre, donc
sans interblocage possible. Un abonnement n'est jamais verrouillé après une société ;
insérer une ligne qui le référence (clé étrangère) compte comme un verrou.

Le comptage est fait APRÈS l'obtention du verrou de l'abonnement, dans une nouvelle
requête : en READ COMMITTED, elle voit tout ce que la transaction précédente a validé.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.core.errors import ConflictError, NotFoundError, ServiceUnavailableError
from kora.db.tenant import bind_tenant
from kora.models.commercial_scopes import (
    CommercialScopeAttachment,
    CommercialScopeEvent,
    CommercialScopeSubscription,
)
from kora.models.common import utcnow
from kora.models.identity import Company
from kora.models.offers import CommercialOfferVersion
from kora.tenancy.quota_policy import QuotaPolicy, permits_creation

Operation = Literal["creation", "attachment", "reactivation"]

_LOCK_NOT_AVAILABLE = "55P03"
_UNIQUE_VIOLATION = "23505"


class DossierQuotaError(ConflictError):
    code = "quota_dossiers"


def dossier_quota_error() -> DossierQuotaError:
    # Aucun chiffre : le dirigeant d'un dossier client n'a pas à connaître la
    # consommation de son cabinet.
    return DossierQuotaError(
        "Le plafond de dossiers actifs de l'offre est atteint. Archivez un dossier ou "
        "contactez DSIG Consulting pour faire évoluer l'offre."
    )


@dataclass(frozen=True, slots=True)
class Overrun:
    """Dépassement constaté sous verrou, avant l'opération."""

    operation: Operation
    used: int
    limit: int
    mode: str

    def payload(self) -> dict[str, Any]:
        return {
            "operation": self.operation,
            "used": self.used,
            "limit": self.limit,
            "mode": self.mode,
        }


def _lock(
    session: Session, query: Select[CommercialScopeSubscription]
) -> CommercialScopeSubscription | None:
    try:
        return session.execute(
            # La ligne est relue après l'attente du verrou (offre changée, clôture…).
            query.with_for_update(of=CommercialScopeSubscription).execution_options(
                populate_existing=True
            )
        ).scalar_one_or_none()
    except OperationalError as exc:
        if getattr(exc.orig, "sqlstate", None) != _LOCK_NOT_AVAILABLE:
            raise
        session.rollback()
        raise ServiceUnavailableError(
            "D'autres opérations sont en cours sur cet abonnement. Réessayez dans un instant."
        ) from exc


def lock_subscription(session: Session, subscription_id: uuid.UUID) -> CommercialScopeSubscription:
    row = _lock(
        session,
        select(CommercialScopeSubscription).where(
            CommercialScopeSubscription.id == subscription_id
        ),
    )
    if row is None:
        raise NotFoundError("Abonnement de périmètre introuvable.")
    return row


def lock_current_firm_subscription(
    session: Session, firm_id: uuid.UUID, today: date
) -> CommercialScopeSubscription | None:
    """Abonnement en vigueur du cabinet (au plus un : contrainte d'exclusion)."""
    return _lock(
        session,
        select(CommercialScopeSubscription).where(
            CommercialScopeSubscription.firm_id == firm_id,
            CommercialScopeSubscription.closed_at.is_(None),
            CommercialScopeSubscription.starts_on <= today,
            CommercialScopeSubscription.ends_on > today,
        ),
    )


def active_attachment(session: Session, company_id: uuid.UUID) -> CommercialScopeAttachment | None:
    return session.execute(
        select(CommercialScopeAttachment)
        .where(
            CommercialScopeAttachment.company_id == company_id,
            CommercialScopeAttachment.detached_at.is_(None),
        )
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()


def lock_company(session: Session, company_id: uuid.UUID) -> Company:
    company = session.execute(
        select(Company)
        .where(Company.id == company_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if company is None:
        raise NotFoundError("Dossier introuvable.")
    return company


def lock_scope_then_company(
    session: Session, company_id: uuid.UUID
) -> tuple[CommercialScopeSubscription | None, Company]:
    """Verrouille le périmètre du dossier (s'il en a un) puis le dossier."""
    attachment = active_attachment(session, company_id)
    subscription = lock_subscription(session, attachment.subscription_id) if attachment else None
    company = lock_company(session, company_id)
    # Le rattachement a pu changer avant l'obtention des deux verrous ; une fois la
    # société verrouillée, plus aucun rattachement ne peut être ajouté.
    current = active_attachment(session, company_id)
    if (current.subscription_id if current else None) != (
        subscription.id if subscription else None
    ):
        raise ConflictError("Le rattachement commercial vient de changer. Réessayez.")
    return subscription, company


def offer_policy(session: Session, code: str, version: int) -> QuotaPolicy:
    offer = session.get_one(CommercialOfferVersion, (code, version))
    return QuotaPolicy(active_dossiers=offer.active_dossiers, collaborators=offer.collaborators)


def count_attached_active(session: Session, subscription_id: uuid.UUID) -> int:
    """Dossiers rattachés et non archivés."""
    return session.execute(
        select(func.count())
        .select_from(CommercialScopeAttachment)
        .join(Company, Company.id == CommercialScopeAttachment.company_id)
        .where(
            CommercialScopeAttachment.subscription_id == subscription_id,
            CommercialScopeAttachment.detached_at.is_(None),
            Company.archived_at.is_(None),
        )
    ).scalar_one()


def find_overrun(
    session: Session, subscription: CommercialScopeSubscription, operation: Operation
) -> Overrun | None:
    """À appeler avec l'abonnement verrouillé, avant d'ajouter un dossier actif.

    Un abonnement clos ou échu n'impose aucun plafond, comme une licence échue."""
    mode = get_settings().commercial_quota_mode
    if (
        mode == "off"
        or subscription.closed_at is not None
        or subscription.ends_on <= utcnow().date()
    ):
        return None
    limit = offer_policy(
        session, subscription.offer_code, subscription.offer_version
    ).active_dossiers
    if limit is None:
        return None
    used = count_attached_active(session, subscription.id)
    if permits_creation(used=used, limit=limit):
        return None
    return Overrun(operation=operation, used=used, limit=limit, mode=mode)


def record_scope_event(
    session: Session,
    subscription_id: uuid.UUID,
    *,
    action: str,
    actor_id: uuid.UUID,
    company_id: uuid.UUID | None = None,
    reason: str | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    """Historique du périmètre ; l'abonnement est déjà verrouillé par l'appelant."""
    session.add(
        CommercialScopeEvent(
            subscription_id=subscription_id,
            company_id=company_id,
            action=action,
            actor_user_id=actor_id,
            reason=reason,
            payload=payload or {},
        )
    )
    session.flush()


def insert_attachment(
    session: Session,
    subscription: CommercialScopeSubscription,
    *,
    company_id: uuid.UUID,
    actor_id: uuid.UUID,
    origin: Literal["creation", "attachment"],
    reason: str | None,
    overrun: Overrun | None,
    ip_address: str | None,
) -> None:
    """Rattache un dossier ; abonnement verrouillé, tenant du dossier lié.

    La chaîne d'audit du dossier est lisible par le client : elle ne reçoit ni les
    chiffres ni le motif, conservés dans l'historique plateforme du périmètre."""
    try:
        with session.begin_nested():
            session.add(
                CommercialScopeAttachment(
                    subscription_id=subscription.id,
                    company_id=company_id,
                    attached_by_user_id=actor_id,
                )
            )
            session.flush()
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) != _UNIQUE_VIOLATION:
            raise
        raise ConflictError("Ce dossier est déjà rattaché à un périmètre commercial.") from exc
    if overrun is not None:
        record_scope_event(
            session,
            subscription.id,
            action="quota_exceeded_observed",
            actor_id=actor_id,
            company_id=company_id,
            payload=overrun.payload(),
        )
        record_event(
            session,
            action="quota.dossiers.exceeded_observed",
            entity_type="company",
            entity_id=company_id,
            actor_user_id=actor_id,
            ip_address=ip_address,
            payload={"operation": overrun.operation, "mode": overrun.mode},
        )
    record_scope_event(
        session,
        subscription.id,
        action="dossier_attached",
        actor_id=actor_id,
        company_id=company_id,
        reason=reason,
        payload={"origin": origin},
    )
    record_event(
        session,
        action="commercial.scope_attached",
        entity_type="commercial_scope",
        entity_id=subscription.id,
        actor_user_id=actor_id,
        ip_address=ip_address,
        payload={"kind": subscription.kind, "origin": origin},
    )


def check_creation_in_firm(
    session: Session, firm_id: uuid.UUID, *, actor_id: uuid.UUID, ip_address: str | None
) -> tuple[CommercialScopeSubscription | None, Overrun | None]:
    """Premier geste d'une création de dossier de cabinet, avant toute écriture.

    L'abonnement en vigueur du cabinet reste verrouillé jusqu'au commit de l'appelant :
    deux créations ne peuvent pas compter le même état. En ``enforce``, le refus valide
    sa trace puis lève l'erreur ; rien d'autre n'a été écrit."""
    subscription = lock_current_firm_subscription(session, firm_id, utcnow().date())
    if subscription is None:
        return None, None
    overrun = find_overrun(session, subscription, "creation")
    if overrun is None or overrun.mode != "enforce":
        return subscription, overrun
    record_scope_event(
        session,
        subscription.id,
        action="quota_refused",
        actor_id=actor_id,
        payload=overrun.payload(),
    )
    bind_tenant(session, None)
    record_event(
        session,
        action="quota.dossiers.refused",
        entity_type="commercial_scope",
        entity_id=subscription.id,
        actor_user_id=actor_id,
        ip_address=ip_address,
        payload=overrun.payload(),
    )
    session.commit()
    raise dossier_quota_error()
