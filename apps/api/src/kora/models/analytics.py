"""Référentiel des centres analytiques, sans modification du grand livre."""

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import uuid_pk


class AnalyticCenter(Base):
    __tablename__ = "analytic_centers"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    code: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(200))

    __table_args__ = (
        UniqueConstraint("tenant_id", "code"),
        CheckConstraint("length(trim(code)) > 0", name="code_present"),
        CheckConstraint("length(trim(label)) > 0", name="label_present"),
    )
