"""Supervision du moteur IA (A12) : historique des sondes de la passerelle.

`ai_engine_probes` : une ligne par sonde `GET /readyz` (état, durée), avec l'alerte
envoyée aux administrateurs plateforme sur les lignes de bascule (DOWN / UP). Donnée
plateforme, sans `tenant_id` ni RLS (comme `demo_requests`) ; aucune URL, clé ni
message d'erreur brut. Le rôle applicatif purge lui-même au-delà de 30 jours.

Révision : 0081
Parente  : 0080
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0081"
down_revision: str | None = "0080"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_engine_probes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("probed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("alert", sa.String(length=8), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_engine_probes")),
        sa.CheckConstraint(
            "status IN ('ready', 'not_ready', 'unreachable')",
            name=op.f("ck_ai_engine_probes_status_valid"),
        ),
        sa.CheckConstraint("latency_ms >= 0", name=op.f("ck_ai_engine_probes_latency_positive")),
        sa.CheckConstraint(
            "alert IS NULL OR alert IN ('DOWN', 'UP')",
            name=op.f("ck_ai_engine_probes_alert_valid"),
        ),
    )
    op.create_index("ix_ai_engine_probes_probed_at", "ai_engine_probes", ["probed_at"])
    # Historique purgé par Kora (DELETE conservé) ; jamais vidé d'un coup.
    op.execute("REVOKE TRUNCATE ON ai_engine_probes FROM kora_app")


def downgrade() -> None:
    op.drop_index("ix_ai_engine_probes_probed_at", table_name="ai_engine_probes")
    op.drop_table("ai_engine_probes")
