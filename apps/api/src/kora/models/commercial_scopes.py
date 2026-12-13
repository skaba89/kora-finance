"""Périmètres commerciaux persistés (P05-C) : tables plateforme, sans RLS.

Elles décrivent ce que DSIG a convenu avec un cabinet ou une entreprise ; elles
n'ouvrent aucun droit sur un dossier. La colonne s'appelle `company_id` (et non
`tenant_id`) parce que la ligne appartient à la plateforme, pas au dossier.
"""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, uuid_pk

_PERIOD = "daterange(starts_on, ends_on, '[)')"


class CommercialScopeSubscription(Base):
    """Abonnement d'un cabinet ou d'une entreprise à une version d'offre."""

    __tablename__ = "commercial_scope_subscriptions"

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(16))
    firm_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("firms.id"))
    company_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("companies.id"))
    offer_code: Mapped[str] = mapped_column(String(64))
    offer_version: Mapped[int] = mapped_column()
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)  # exclue, comme les licences
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["offer_code", "offer_version"],
            ["commercial_offer_versions.code", "commercial_offer_versions.version"],
            name="fk_commercial_scope_subscriptions_offer",
        ),
        CheckConstraint(
            "(kind = 'firm' AND firm_id IS NOT NULL AND company_id IS NULL)"
            " OR (kind = 'company' AND company_id IS NOT NULL AND firm_id IS NULL)",
            name="holder_consistent",
        ),
        CheckConstraint("ends_on > starts_on", name="dates_ordered"),
        ExcludeConstraint(
            ("firm_id", "="),
            (text(_PERIOD), "&&"),
            name="commercial_scope_subscriptions_firm_no_overlap",
            using="gist",
            where=text("closed_at IS NULL"),
        ),
        ExcludeConstraint(
            ("company_id", "="),
            (text(_PERIOD), "&&"),
            name="commercial_scope_subscriptions_company_no_overlap",
            using="gist",
            where=text("closed_at IS NULL"),
        ),
    )


class CommercialScopeAttachment(Base):
    """Rattachement explicite d'un dossier ; la ligne est conservée après détachement."""

    __tablename__ = "commercial_scope_attachments"

    id: Mapped[uuid.UUID] = uuid_pk()
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "commercial_scope_subscriptions.id", name="fk_commercial_scope_attachments_subscription"
        ),
        index=True,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"))
    attached_at: Mapped[datetime] = created_at_column()
    attached_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    detached_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    detached_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint(
            "(detached_at IS NULL) = (detached_by_user_id IS NULL)", name="detachment_consistent"
        ),
        Index(
            "uq_commercial_scope_attachments_active_company",
            "company_id",
            unique=True,
            postgresql_where=text("detached_at IS NULL"),
        ),
    )


class CommercialScopeEvent(Base):
    """Historique en ajout seul : qui, quand, motif."""

    __tablename__ = "commercial_scope_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "commercial_scope_subscriptions.id", name="fk_commercial_scope_events_subscription"
        )
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("companies.id"))
    action: Mapped[str] = mapped_column(String(64))
    actor_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str | None] = mapped_column(String(500))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (Index("ix_commercial_scope_events_subscription_id", "subscription_id", "id"),)
