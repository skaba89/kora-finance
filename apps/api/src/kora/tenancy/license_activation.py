"""Activation (conversion essai → payé) auditée des licences commerciales.

Le début payé d'un client qui a essayé l'outil : la période existante change
de nature sans déplacer ses dates, donc sans créer de chevauchement ni de
paiement. Irréversible : une période payée ne redevient jamais un essai
(le renouvellement couvre la suite du cycle commercial).
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, NotFoundError
from kora.models.licenses import CommercialLicensePeriod
from kora.tenancy.license_suspension import clean_reason
from kora.tenancy.licenses import LicenseKind
from kora.tenancy.module_admin import bind_module_client


def activate_license(
    session: Session,
    *,
    actor_id: uuid.UUID,
    company_id: uuid.UUID,
    license_id: uuid.UUID,
    reason: str,
) -> bool:
    """Convertit une période d'essai en période payée, sous RLS, verrou et audit atomique.

    L'appelant possède la transaction et utilise une session dédiée.
    Une licence déjà payée est un succès sans effet ni audit (`False`), comme
    une demande déjà satisfaite. Une licence suspendue doit être réactivée
    d'abord : les deux interventions restent distinctes dans le journal.
    Aucun changement de dates, d'offre, de modules, ni de paiement constaté.
    """
    cleaned_reason = clean_reason(reason)
    bind_module_client(session, actor_id, company_id)
    row = session.scalar(
        select(CommercialLicensePeriod)
        .where(
            CommercialLicensePeriod.id == license_id,
            CommercialLicensePeriod.tenant_id == company_id,
        )
        .with_for_update(of=CommercialLicensePeriod)
        # Relit la ligne verrouillée : un objet déjà chargé ne doit pas masquer
        # une suspension validée entre-temps par une autre transaction.
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise NotFoundError("Licence introuvable dans ce dossier.")
    kind = LicenseKind(row.kind)
    if kind == LicenseKind.PAID:
        return False
    if row.suspended:
        raise BusinessRuleError("Une licence suspendue doit être réactivée avant activation.")
    row.kind = LicenseKind.PAID.value
    session.flush()
    record_event(
        session,
        action="commercial.license_activated",
        entity_type="commercial_license",
        entity_id=license_id,
        actor_user_id=actor_id,
        payload={
            "previous_kind": kind.value,
            "kind": LicenseKind.PAID.value,
            "reason": cleaned_reason,
        },
    )
    return True
