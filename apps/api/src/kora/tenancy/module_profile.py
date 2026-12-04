"""Application atomique d'un profil explicite, sans attribution de licence."""

import uuid
from collections.abc import Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.core.errors import BusinessRuleError, ConflictError, NotFoundError
from kora.models.identity import Company
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import module_configuration, set_module_override
from kora.tenancy.modules import CATALOG, Module, ModuleStatus, resolve_modules


def apply_module_profile(
    session: Session,
    company_id: uuid.UUID,
    *,
    actor_id: uuid.UUID,
    selected: frozenset[Module],
    expected_revisions: Mapping[Module, int],
) -> dict[Module, int]:
    """Transaction appartenant à l'appelant ; aucun commit interne.

    Le verrou commun aux mutations individuelles protège la comparaison
    de toutes les révisions avant toute modification.
    """
    bind_module_client(session, actor_id, company_id)
    if not selected.issubset(CATALOG) or any(not CATALOG[m].released for m in selected):
        raise BusinessRuleError("Module non disponible.")
    states = resolve_modules({m: m in selected for m in Module})
    if any(states[m] != ModuleStatus.ENABLED for m in selected):
        raise BusinessRuleError("Les prérequis doivent être inclus.")
    if set(expected_revisions) != set(CATALOG):
        raise BusinessRuleError("Toutes les révisions sont requises.")
    if any(type(v) is not int or not 0 <= v < 2147483647 for v in expected_revisions.values()):
        raise BusinessRuleError("Révision invalide.")
    company = session.scalar(select(Company.id).where(Company.id == company_id).with_for_update())
    if company is None:
        raise NotFoundError("Dossier introuvable.")
    rows = module_configuration(session, company_id)
    if any(row.revision != expected_revisions[row.module] for row in rows):
        raise ConflictError("Configuration modifiée ; actualisez avant de réessayer.")
    revisions = dict(expected_revisions)
    with session.begin_nested():
        for row in rows:
            if not row.released:
                continue
            desired = row.module in selected
            current = row.configured_enabled
            if (row.default_enabled if current is None else current) == desired:
                continue
            revisions[row.module] = set_module_override(
                session,
                company_id,
                actor_id=actor_id,
                module=row.module,
                enabled=desired,
                expected_revision=row.revision,
            )
    return revisions
