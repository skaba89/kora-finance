"""Assistant de migration comptable : profils de correspondance et trace des migrations.

- `accounting_import_batches` accepte trois formats internes : `raw-csv` et `raw-xlsx`
  (fichier source chiffré, jamais confirmable) et `mapped` (sortie d'une correspondance,
  contrôlée et confirmée par le circuit d'import existant) ;
- `accounting_import_profiles` : correspondances réutilisables, par dossier ;
- `accounting_import_mapping_runs` : une ligne par correspondance appliquée, conservée
  après la purge des fichiers (empreinte du fichier source, réglages exacts, totaux).
  `batch_id` et `source_batch_id` ne sont volontairement pas des clés étrangères : le
  batch disparaît au bout de 24 h, sa trace reste. Le rôle applicatif ne peut ni
  supprimer une trace, ni modifier autre chose que son issue (confirmée, annulée).

Révision : 0057
Parente  : 0053
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0057"
down_revision: str | None = "0053"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BATCHES = "accounting_import_batches"
_PROFILES = "accounting_import_profiles"
_RUNS = "accounting_import_mapping_runs"


def _replace_batch_checks(format_sql: str, size_sql: str) -> None:
    for name, sql in (("format_valid", format_sql), ("size_valid", size_sql)):
        constraint = op.f(f"ck_{_BATCHES}_{name}")
        op.drop_constraint(constraint, _BATCHES, type_="check")
        op.create_check_constraint(constraint, _BATCHES, sql)


def upgrade() -> None:
    _replace_batch_checks(
        "format IN ('csv', 'fec', 'xlsx', 'raw-csv', 'raw-xlsx', 'mapped')",
        "size_bytes > 0 AND size_bytes <= CASE WHEN format IN ('xlsx', 'raw-xlsx') "
        "THEN 16777216 ELSE 33554432 END",
    )
    op.create_table(
        _PROFILES,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{_PROFILES}")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f(f"fk_{_PROFILES}_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f(f"fk_{_PROFILES}_created_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id"],
            name=op.f(f"fk_{_PROFILES}_updated_by_user_id_users"),
        ),
        sa.UniqueConstraint("tenant_id", "id", name=op.f(f"uq_{_PROFILES}_tenant_id_id")),
        sa.UniqueConstraint("tenant_id", "name", name=op.f(f"uq_{_PROFILES}_tenant_id_name")),
        sa.CheckConstraint("length(trim(name)) > 0", name=op.f(f"ck_{_PROFILES}_name_present")),
        sa.CheckConstraint(
            "kind IN ('journal', 'opening_balance')", name=op.f(f"ck_{_PROFILES}_kind_valid")
        ),
        sa.CheckConstraint("version >= 1", name=op.f(f"ck_{_PROFILES}_version_positive")),
        sa.CheckConstraint(
            "jsonb_typeof(config) = 'object'", name=op.f(f"ck_{_PROFILES}_config_object")
        ),
    )
    op.create_table(
        _RUNS,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("source_batch_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("source_format", sa.String(length=8), nullable=False),
        sa.Column("source_sha256", sa.String(length=64), nullable=False),
        sa.Column("mapped_sha256", sa.String(length=64), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("config_sha256", sa.String(length=64), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=True),
        sa.Column("profile_version", sa.Integer(), nullable=True),
        sa.Column("source_rows", sa.Integer(), nullable=False),
        sa.Column("ignored_rows", sa.Integer(), nullable=False),
        sa.Column("entries", sa.Integer(), nullable=False),
        sa.Column("debit", sa.BigInteger(), nullable=False),
        sa.Column("credit", sa.BigInteger(), nullable=False),
        sa.Column("warnings", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{_RUNS}")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f(f"fk_{_RUNS}_tenant_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f(f"fk_{_RUNS}_created_by_user_id_users"),
        ),
        sa.UniqueConstraint(
            "tenant_id", "source_batch_id", name=op.f(f"uq_{_RUNS}_tenant_id_source_batch_id")
        ),
        sa.CheckConstraint(
            "kind IN ('journal', 'opening_balance')", name=op.f(f"ck_{_RUNS}_kind_valid")
        ),
        sa.CheckConstraint(
            "source_format IN ('raw-csv', 'raw-xlsx')",
            name=op.f(f"ck_{_RUNS}_source_format_valid"),
        ),
        sa.CheckConstraint(
            "source_sha256 ~ '^[0-9a-f]{64}$' AND mapped_sha256 ~ '^[0-9a-f]{64}$' "
            "AND config_sha256 ~ '^[0-9a-f]{64}$'",
            name=op.f(f"ck_{_RUNS}_sha256_format"),
        ),
        sa.CheckConstraint(
            "debit = credit AND debit > 0 AND entries >= 1 AND source_rows >= 1 "
            "AND ignored_rows >= 0 AND warnings >= 0",
            name=op.f(f"ck_{_RUNS}_totals_valid"),
        ),
        sa.CheckConstraint(
            "(profile_id IS NULL) = (profile_version IS NULL)",
            name=op.f(f"ck_{_RUNS}_profile_complete"),
        ),
    )
    op.create_index(f"ix_{_RUNS}_tenant_batch", _RUNS, ["tenant_id", "batch_id"])
    op.create_index(f"ix_{_RUNS}_tenant_source", _RUNS, ["tenant_id", "source_sha256"])
    for table in (_PROFILES, _RUNS):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = kora_current_tenant()) "
            "WITH CHECK (tenant_id = kora_current_tenant())"
        )
        op.execute(f"REVOKE ALL ON {table} FROM kora_app")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {_PROFILES} TO kora_app")
    op.execute(f"GRANT SELECT, INSERT, UPDATE (confirmed_at, cancelled_at) ON {_RUNS} TO kora_app")


def downgrade() -> None:
    op.drop_table(_RUNS)
    op.drop_table(_PROFILES)
    # Fichiers temporaires (24 h) que l'ancien schéma ne sait pas décrire : les objets
    # chiffrés, devenus orphelins, sont repris par la réconciliation périodique. Sous RLS
    # FORCÉE, le rôle de migration ne voit aucune ligne : elle est levée le temps de la
    # purge, dans la même transaction, puis rétablie à l'identique.
    op.execute(f"ALTER TABLE {_BATCHES} DISABLE ROW LEVEL SECURITY")
    op.execute(f"DELETE FROM {_BATCHES} WHERE format IN ('raw-csv', 'raw-xlsx', 'mapped')")
    op.execute(f"ALTER TABLE {_BATCHES} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {_BATCHES} FORCE ROW LEVEL SECURITY")
    _replace_batch_checks(
        "format IN ('csv', 'fec', 'xlsx')",
        "size_bytes > 0 AND size_bytes <= CASE WHEN format = 'xlsx' "
        "THEN 16777216 ELSE 33554432 END",
    )
