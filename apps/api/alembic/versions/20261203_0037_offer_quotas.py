"""Plafonds commerciaux facultatifs sur les versions d'offre."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("commercial_offer_versions", sa.Column("active_dossiers", sa.Integer()))
    op.add_column("commercial_offer_versions", sa.Column("collaborators", sa.Integer()))
    op.create_check_constraint(
        op.f("ck_commercial_offer_versions_active_dossiers_nonnegative"),
        "commercial_offer_versions",
        "active_dossiers >= 0",
    )
    op.create_check_constraint(
        op.f("ck_commercial_offer_versions_collaborators_nonnegative"),
        "commercial_offer_versions",
        "collaborators >= 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_commercial_offer_versions_collaborators_nonnegative"),
        "commercial_offer_versions",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_commercial_offer_versions_active_dossiers_nonnegative"),
        "commercial_offer_versions",
        type_="check",
    )
    op.drop_column("commercial_offer_versions", "collaborators")
    op.drop_column("commercial_offer_versions", "active_dossiers")
