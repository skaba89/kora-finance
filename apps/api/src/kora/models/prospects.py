"""Demandes de démonstration (L15b) : données plateforme, hors dossiers clients.

Table sans `tenant_id` (donc sans RLS), comme les tables d'identité : seule
l'administration plateforme la lit, par un service testé. Aucune suppression
par le runtime (privilège DELETE retiré) : la purge relève d'une procédure de
conservation à faire valider (données personnelles de prospects).
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, uuid_pk


class DemoRequestStatus(StrEnum):
    NEW = "NEW"
    CONTACTED = "CONTACTED"
    QUALIFIED = "QUALIFIED"
    CLOSED = "CLOSED"


class DemoRequest(Base):
    """Demande de démonstration reçue du site public, avec consentement daté et suivi de statut."""

    __tablename__ = "demo_requests"

    id: Mapped[uuid.UUID] = uuid_pk()
    full_name: Mapped[str] = mapped_column(String(120))
    company: Mapped[str] = mapped_column(String(160))
    job_title: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(32))
    sector: Mapped[str] = mapped_column(String(32))
    company_size: Mapped[str] = mapped_column(String(16))
    need: Mapped[str | None] = mapped_column(Text)
    locale: Mapped[str] = mapped_column(String(2))
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), server_default=DemoRequestStatus.NEW.value)
    status_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        Index("ix_demo_requests_created_at", "created_at"),
        CheckConstraint("length(btrim(full_name)) > 0", name="full_name_present"),
        CheckConstraint("length(btrim(company)) > 0", name="company_present"),
        CheckConstraint("position('@' in email) > 1", name="email_shape"),
        CheckConstraint("need IS NULL OR length(need) <= 2000", name="need_length"),
        CheckConstraint("locale IN ('fr', 'en')", name="locale_valid"),
        CheckConstraint(
            "status IN ('NEW', 'CONTACTED', 'QUALIFIED', 'CLOSED')", name="status_valid"
        ),
    )
