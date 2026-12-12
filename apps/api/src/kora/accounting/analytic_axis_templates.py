"""Modèles de ventilation réutilisables par axe (nom, poids par valeur).

Un modèle ne contient aucun montant : appliqué à une ligne, il fournit les poids et
la ventilation est calculée et versionnée comme une ventilation directe. Modifier les
ventilations passées n'est donc jamais un effet de bord d'un modèle.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from kora.accounting.analytic_axis_access import authorize, check_page, check_weights, get_axis
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, NotFoundError
from kora.models.analytics import (
    AnalyticAxisTemplate,
    AnalyticAxisTemplateWeight,
    AnalyticAxisValue,
)
from kora.models.identity import User
from kora.tenancy.permissions import Permission


@dataclass(frozen=True)
class AxisTemplate:
    id: uuid.UUID
    name: str
    weights: dict[uuid.UUID, int]


def list_templates(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    axis_id: uuid.UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[AxisTemplate]:
    authorize(session, user, company_id, Permission.ENTRIES_READ)
    check_page(limit, offset)
    get_axis(session, company_id, axis_id)
    templates = list(
        session.scalars(
            select(AnalyticAxisTemplate)
            .where(
                AnalyticAxisTemplate.tenant_id == company_id,
                AnalyticAxisTemplate.axis_id == axis_id,
            )
            .order_by(AnalyticAxisTemplate.name, AnalyticAxisTemplate.id)
            .limit(limit)
            .offset(offset)
        )
    )
    weights: dict[uuid.UUID, dict[uuid.UUID, int]] = {t.id: {} for t in templates}
    for row in session.scalars(
        select(AnalyticAxisTemplateWeight)
        .join(AnalyticAxisValue, AnalyticAxisValue.id == AnalyticAxisTemplateWeight.value_id)
        .where(
            AnalyticAxisTemplateWeight.tenant_id == company_id,
            AnalyticAxisValue.tenant_id == company_id,
            AnalyticAxisTemplateWeight.template_id.in_(weights),
        )
        .order_by(AnalyticAxisValue.code)  # ordre lisible et stable, jamais celui des UUID
    ):
        weights[row.template_id][row.value_id] = row.weight
    return [AxisTemplate(t.id, t.name, weights[t.id]) for t in templates]


def template_weights(
    session: Session, company_id: uuid.UUID, axis_id: uuid.UUID, template_id: uuid.UUID
) -> dict[uuid.UUID, int]:
    """Poids d'un modèle de cet axe ; session déjà autorisée et liée au dossier."""
    rows = session.execute(
        select(AnalyticAxisTemplateWeight.value_id, AnalyticAxisTemplateWeight.weight).where(
            AnalyticAxisTemplateWeight.tenant_id == company_id,
            AnalyticAxisTemplateWeight.axis_id == axis_id,
            AnalyticAxisTemplateWeight.template_id == template_id,
        )
    ).all()
    if not rows:
        raise NotFoundError("Modèle de ventilation introuvable sur cet axe.")
    return {value_id: weight for value_id, weight in rows}


def create_template(
    session: Session,
    user: User,
    company_id: uuid.UUID,
    axis_id: uuid.UUID,
    *,
    name: str,
    weights: Mapping[uuid.UUID, int],
) -> uuid.UUID:
    """Création et audit dans la transaction de l'appelant."""
    authorize(session, user, company_id, Permission.ENTRIES_WRITE)
    axis = get_axis(session, company_id, axis_id, active=True)
    name = " ".join(name.split())
    if not 1 <= len(name) <= 120 or "\x00" in name:
        raise BusinessRuleError("Nom de modèle invalide.")
    check_weights(session, company_id, axis_id, weights)
    template_id = uuid.uuid4()
    inserted = session.scalar(
        insert(AnalyticAxisTemplate)
        .values(
            id=template_id,
            tenant_id=company_id,
            axis_id=axis_id,
            name=name,
            created_by_user_id=user.id,
        )
        .on_conflict_do_nothing(index_elements=["tenant_id", "axis_id", "name"])
        .returning(AnalyticAxisTemplate.id)
    )
    if inserted is None:
        raise ConflictError("Nom de modèle déjà utilisé sur cet axe.")
    for value_id, weight in weights.items():
        session.add(
            AnalyticAxisTemplateWeight(
                tenant_id=company_id,
                axis_id=axis_id,
                template_id=template_id,
                value_id=value_id,
                weight=weight,
            )
        )
    session.flush()
    record_event(
        session,
        action="analytic_axis_template.created",
        entity_type="analytic_axis_template",
        entity_id=template_id,
        actor_user_id=user.id,
        payload={
            "axis": axis.code,
            "name": name,
            "weights": {str(k): v for k, v in sorted(weights.items())},
        },
    )
    return template_id
