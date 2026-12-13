"""Archivage et réactivation d'un dossier (P05-C).

Archiver ne supprime rien : le dossier reste consultable et exportable, il ne compte
plus dans le quota et toute écriture métier y est refusée par la garde centrale
(`tenancy/deps.py` pour l'API, `bind_active_dossier` pour le worker).

Exception : la purge des imports expirés (`scan_import_maintenance`, `maintain_imports`,
`reconcile_import_objects`) continue sur un dossier archivé. C'est une purge de rétention
de fichiers source temporaires et sensibles, jamais d'écritures comptables : l'archivage
ne doit pas prolonger leur conservation au-delà de `expires_at`.

Limite connue : une requête d'écriture qui a passé la garde juste avant que l'archivage
soit validé peut aboutir ; elle équivaut à une écriture faite juste avant l'archivage.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.audit.service import record_event
from kora.core.errors import ConflictError
from kora.db.tenant import bind_tenant
from kora.models.common import utcnow
from kora.models.identity import Company
from kora.tenancy.license_suspension import clean_reason
from kora.tenancy.scope_store import (
    dossier_quota_error,
    find_overrun,
    lock_scope_then_company,
    record_scope_event,
)


class ArchivedDossierError(ConflictError):
    code = "dossier_archive"


def is_archived(session: Session, company_id: uuid.UUID) -> bool:
    """Lit la colonne seule : jamais un objet déjà chargé dans la session."""
    return session.scalar(select(Company.archived_at).where(Company.id == company_id)) is not None


def ensure_not_archived(session: Session, company_id: uuid.UUID) -> None:
    if is_archived(session, company_id):
        raise ArchivedDossierError(
            "Ce dossier est archivé : il est en lecture seule. Réactivez-le pour le modifier."
        )


def bind_active_dossier(session: Session, company_id: uuid.UUID) -> bool:
    """Garde du worker : lie le tenant, ou renvoie faux si le dossier est archivé."""
    bind_tenant(session, company_id)
    return not is_archived(session, company_id)


def archive_company(
    session: Session,
    *,
    company_id: uuid.UUID,
    actor_id: uuid.UUID,
    reason: str,
    ip_address: str | None,
) -> Company:
    cleaned = clean_reason(reason)
    subscription, company = lock_scope_then_company(session, company_id)
    if company.archived_at is not None:
        raise ArchivedDossierError("Ce dossier est déjà archivé.")
    company.archived_at = utcnow()
    company.archived_by_user_id = actor_id
    company.archive_reason = cleaned
    session.flush()
    if subscription is not None:
        record_scope_event(
            session,
            subscription.id,
            action="dossier_archived",
            actor_id=actor_id,
            company_id=company_id,
        )
    bind_tenant(session, company_id)
    record_event(
        session,
        action="company.archived",
        entity_type="company",
        entity_id=company_id,
        actor_user_id=actor_id,
        ip_address=ip_address,
        payload={"reason": cleaned},
    )
    session.commit()
    return company


def reactivate_company(
    session: Session,
    *,
    company_id: uuid.UUID,
    actor_id: uuid.UUID,
    reason: str,
    ip_address: str | None,
) -> Company:
    """Rend le dossier modifiable, après contrôle du quota de son périmètre."""
    cleaned = clean_reason(reason)
    subscription, company = lock_scope_then_company(session, company_id)
    if company.archived_at is None:
        raise ConflictError("Ce dossier n'est pas archivé.")
    bind_tenant(session, company_id)
    overrun = find_overrun(session, subscription, "reactivation") if subscription else None
    if subscription is not None and overrun is not None:
        refused = overrun.mode == "enforce"
        record_scope_event(
            session,
            subscription.id,
            action="quota_refused" if refused else "quota_exceeded_observed",
            actor_id=actor_id,
            company_id=company_id,
            payload=overrun.payload(),
        )
        # Chaîne du dossier, lisible par le client : aucun chiffre du périmètre, qui
        # peut être celui de son cabinet. Les chiffres sont dans l'historique plateforme.
        record_event(
            session,
            action="quota.dossiers.refused" if refused else "quota.dossiers.exceeded_observed",
            entity_type="company",
            entity_id=company_id,
            actor_user_id=actor_id,
            ip_address=ip_address,
            payload={"operation": overrun.operation, "mode": overrun.mode},
        )
        if refused:
            session.commit()
            raise dossier_quota_error()
    previous = company.archive_reason
    company.archived_at = None
    company.archived_by_user_id = None
    company.archive_reason = None
    session.flush()
    if subscription is not None:
        record_scope_event(
            session,
            subscription.id,
            action="dossier_reactivated",
            actor_id=actor_id,
            company_id=company_id,
        )
    record_event(
        session,
        action="company.reactivated",
        entity_type="company",
        entity_id=company_id,
        actor_user_id=actor_id,
        ip_address=ip_address,
        payload={"reason": cleaned, "archive_reason": previous},
    )
    session.commit()
    return company
