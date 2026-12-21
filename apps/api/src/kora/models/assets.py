"""Registre des immobilisations, indépendant des écritures comptables."""

import uuid
from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, uuid_pk


class FixedAsset(Base):
    """Immobilisation du dossier : coût d'acquisition, valeur résiduelle et nombre de périodes
    d'amortissement (montants en unités mineures)."""

    __tablename__ = "fixed_assets"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    code: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(200))
    acquired_on: Mapped[date] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3))
    cost: Mapped[int] = mapped_column(BigInteger)
    residual: Mapped[int] = mapped_column(BigInteger)
    periods: Mapped[int] = mapped_column()
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        UniqueConstraint("tenant_id", "code"),
        CheckConstraint("length(trim(code)) > 0", name="code_present"),
        CheckConstraint("length(trim(label)) > 0", name="label_present"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_valid"),
        CheckConstraint("cost >= 0 AND residual >= 0 AND residual <= cost", name="amounts_valid"),
        CheckConstraint("periods BETWEEN 1 AND 1200", name="periods_valid"),
    )
