"""Quota commercial de collaborateurs par dossier (C01-B).

Le plafond vient de la version d'offre de la période de licence couvrant la date
du jour (même suspendue) ; sans période ou plafond (None), rien n'est limité.
Collaborateurs = membres du dossier + invitations en attente non expirées.

Modes (KORA_COMMERCIAL_QUOTA_MODE) :
- ``off`` : aucun contrôle ;
- ``observe`` (défaut) : jamais de refus ; un dépassement est tracé dans l'audit ;
- ``enforce`` : refus métier (409), tracé dans l'audit, sans autre effet.

Les ajouts concurrents d'un même dossier sont sérialisés par un verrou de ligne sur
la société (même verrou que la règle « au moins un dirigeant »).
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.core.errors import ConflictError
from kora.db.tenant import bind_tenant
from kora.models.common import utcnow
from kora.models.identity import Company, CompanyMembership, Invitation
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.quota_policy import permits_creation
from kora.tenancy.quota_query import policy_at


class CollaboratorQuotaError(ConflictError):
    code = "quota_collaborateurs"


@dataclass(frozen=True)
class CollaboratorUsage:
    used: int
    limit: int | None  # None : illimité ou aucune période de licence
    licensed: bool  # une période de licence couvre la date du jour
    mode: str


def collaborator_count(session: Session, company_id: uuid.UUID) -> int:
    """Membres + invitations en attente non expirées ; tenant déjà lié."""
    members = session.scalar(
        select(func.count())
        .select_from(CompanyMembership)
        .where(CompanyMembership.company_id == company_id)
    )
    pending = session.scalar(
        select(func.count())
        .select_from(Invitation)
        .where(
            Invitation.company_id == company_id,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > utcnow(),
        )
    )
    return int(members or 0) + int(pending or 0)


def check_collaborator_quota(
    session: Session,
    company_id: uuid.UUID,
    *,
    actor_user_id: uuid.UUID,
    ip_address: str | None,
) -> None:
    """À appeler avant toute écriture d'un ajout de membre ou d'invitation.

    En mode ``enforce``, un refus valide l'événement d'audit puis lève l'erreur :
    l'appelant n'a encore rien écrit, le refus n'a donc aucun autre effet."""
    mode = get_settings().commercial_quota_mode
    if mode == "off":
        return
    bind_tenant(session, company_id)
    session.execute(select(Company.id).where(Company.id == company_id).with_for_update())
    policy = policy_at(session, company_id, utcnow().date())
    if policy is None or policy.collaborators is None:
        return
    used = collaborator_count(session, company_id)
    if permits_creation(used=used, limit=policy.collaborators):
        return
    payload = {"used": used, "limit": policy.collaborators, "mode": mode}
    if mode == "observe":
        record_event(
            session,
            action="quota.collaborators.exceeded_observed",
            entity_type="company",
            entity_id=company_id,
            actor_user_id=actor_user_id,
            ip_address=ip_address,
            payload=payload,
        )
        return
    record_event(
        session,
        action="quota.collaborators.refused",
        entity_type="company",
        entity_id=company_id,
        actor_user_id=actor_user_id,
        ip_address=ip_address,
        payload=payload,
    )
    session.commit()
    raise CollaboratorQuotaError(
        f"Le plafond de {policy.collaborators} collaborateur(s) de l'offre est atteint "
        "pour ce dossier. Contactez DSIG Consulting pour faire évoluer l'offre."
    )


def read_collaborator_usage(
    session: Session, *, actor_id: uuid.UUID, company_id: uuid.UUID
) -> CollaboratorUsage:
    """Lecture plateforme (administrateur DSIG uniquement) de la consommation."""
    bind_module_client(session, actor_id, company_id)
    policy = policy_at(session, company_id, utcnow().date())
    return CollaboratorUsage(
        used=collaborator_count(session, company_id),
        limit=None if policy is None else policy.collaborators,
        licensed=policy is not None,
        mode=get_settings().commercial_quota_mode,
    )
