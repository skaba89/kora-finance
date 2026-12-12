"""Profils de correspondance réutilisables, propres à un dossier et audités."""

import hashlib
import json
import uuid

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from kora.accounting.entries import Actor
from kora.accounting.import_mapping import MappingConfig
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, NotFoundError
from kora.models.identity import Company
from kora.models.imports import ImportProfile

MAX_PROFILES = 50


def _audit(session: Session, actor: Actor, action: str, profile: ImportProfile) -> None:
    canonical = json.dumps(profile.config, sort_keys=True, ensure_ascii=False)
    record_event(
        session,
        action=action,
        entity_type="accounting_import_profile",
        entity_id=profile.id,
        payload={
            "nom": profile.name,
            "type": profile.kind,
            "version": profile.version,
            "configuration_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
        },
        actor_user_id=actor.user_id,
        ip_address=actor.ctx.ip_address,
    )


def _name(name: str) -> str:
    cleaned = name.strip()
    if not cleaned or not cleaned.isprintable():
        raise BusinessRuleError("Donnez un nom au profil de correspondance.")
    return cleaned


def _flush(session: Session) -> None:
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise ConflictError("Un profil porte déjà ce nom dans ce dossier.") from exc


def list_profiles(session: Session, company_id: uuid.UUID) -> list[ImportProfile]:
    return list(
        session.scalars(
            select(ImportProfile)
            .where(ImportProfile.tenant_id == company_id)
            .order_by(ImportProfile.name)
        )
    )


def readable_config(profile: ImportProfile) -> MappingConfig | None:
    """Réglages relus par le schéma courant ; None si le profil date d'un schéma révolu."""
    try:
        return MappingConfig.model_validate(profile.config)
    except ValidationError:
        return None


def create_profile(
    session: Session, actor: Actor, *, name: str, config: MappingConfig
) -> ImportProfile:
    # Verrou du dossier : le plafond tient face à deux créations simultanées.
    session.execute(select(Company.id).where(Company.id == actor.company_id).with_for_update())
    count = session.scalar(
        select(func.count(ImportProfile.id)).where(ImportProfile.tenant_id == actor.company_id)
    )
    if (count or 0) >= MAX_PROFILES:
        raise ConflictError(f"Un dossier conserve au plus {MAX_PROFILES} profils.")
    profile = ImportProfile(
        id=uuid.uuid4(),
        tenant_id=actor.company_id,
        name=_name(name),
        kind=config.kind,
        version=1,
        config=config.model_dump(mode="json"),
        created_by_user_id=actor.user_id,
        updated_by_user_id=actor.user_id,
    )
    session.add(profile)
    _flush(session)
    _audit(session, actor, "import_profile.created", profile)
    session.commit()
    return profile


def _locked(session: Session, actor: Actor, profile_id: uuid.UUID) -> ImportProfile:
    profile = session.scalar(
        select(ImportProfile)
        .where(ImportProfile.tenant_id == actor.company_id, ImportProfile.id == profile_id)
        .with_for_update()
    )
    if profile is None:
        raise NotFoundError("Profil de correspondance introuvable.")
    return profile


def update_profile(
    session: Session,
    actor: Actor,
    profile_id: uuid.UUID,
    *,
    name: str,
    config: MappingConfig,
    expected_version: int,
) -> ImportProfile:
    profile = _locked(session, actor, profile_id)
    if profile.version != expected_version:
        raise ConflictError("Ce profil a été modifié entre-temps : rechargez la page.")
    if profile.kind != config.kind:
        raise BusinessRuleError("Le type d'import d'un profil ne change pas.")
    profile.name = _name(name)
    profile.config = config.model_dump(mode="json")
    profile.version += 1
    profile.updated_by_user_id = actor.user_id
    _flush(session)
    _audit(session, actor, "import_profile.updated", profile)
    session.commit()
    return profile


def delete_profile(session: Session, actor: Actor, profile_id: uuid.UUID) -> None:
    """Les migrations passées gardent leur copie des réglages : aucune trace perdue."""
    profile = _locked(session, actor, profile_id)
    _audit(session, actor, "import_profile.deleted", profile)
    session.delete(profile)
    session.commit()
