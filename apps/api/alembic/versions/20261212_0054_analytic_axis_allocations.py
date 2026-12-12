"""Ventilation analytique multi-axes : valeurs, modèles, versions et parts (P07-C).

Chaque couple (ligne validée, axe) possède sa propre suite de versions en ajout
seul : version 1 = ventilation initiale (sans motif), suivantes = corrections
motivées. Les axes sont indépendants : chacun réconcilie exactement le montant
signé de la ligne (débit - crédit). Un déclencheur de contrainte différé le
vérifie en fin de transaction. Ni le grand livre ni la ventilation par centre
(`analytic_allocations`) ne sont touchés. Le runtime n'a ni UPDATE ni DELETE.

Révision : 0054
Parente  : 0053
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0054"
down_revision: str | None = "0053"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "analytic_axis_values",
    "analytic_axis_templates",
    "analytic_axis_template_weights",
    "analytic_axis_allocations",
    "analytic_axis_shares",
)


def _tenant_fk() -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(["tenant_id"], ["companies.id"], ondelete="RESTRICT")


def _axis_fk() -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["tenant_id", "axis_id"],
        ["analytic_axes.tenant_id", "analytic_axes.id"],
        ondelete="RESTRICT",
    )


def _same_axis_fk(column: str, table: str) -> sa.ForeignKeyConstraint:
    """La ressource référencée appartient au même dossier ET au même axe."""
    return sa.ForeignKeyConstraint(
        ["tenant_id", "axis_id", column],
        [f"{table}.tenant_id", f"{table}.axis_id", f"{table}.id"],
        ondelete="RESTRICT",
    )


def _created_at() -> sa.Column[object]:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "analytic_axis_values",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("axis_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analytic_axis_values")),
        _tenant_fk(),
        _axis_fk(),
        sa.UniqueConstraint("tenant_id", "axis_id", "code"),
        sa.UniqueConstraint("tenant_id", "axis_id", "id"),
        sa.CheckConstraint("length(trim(code)) > 0", name="code_present"),
        sa.CheckConstraint("length(trim(label)) > 0", name="label_present"),
    )
    op.create_table(
        "analytic_axis_templates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("axis_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analytic_axis_templates")),
        _tenant_fk(),
        _axis_fk(),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("tenant_id", "axis_id", "name"),
        sa.UniqueConstraint("tenant_id", "axis_id", "id"),
        sa.CheckConstraint("length(trim(name)) > 0", name="name_present"),
    )
    op.create_table(
        "analytic_axis_template_weights",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("axis_id", sa.Uuid(), nullable=False),
        sa.Column("template_id", sa.Uuid(), nullable=False),
        sa.Column("value_id", sa.Uuid(), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint(
            "template_id", "value_id", name=op.f("pk_analytic_axis_template_weights")
        ),
        _tenant_fk(),
        _same_axis_fk("template_id", "analytic_axis_templates"),
        _same_axis_fk("value_id", "analytic_axis_values"),
        sa.CheckConstraint("weight BETWEEN 1 AND 1000000", name="weight_range"),
    )
    op.create_table(
        "analytic_axis_allocations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("axis_id", sa.Uuid(), nullable=False),
        sa.Column("line_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column("template_id", sa.Uuid(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analytic_axis_allocations")),
        _tenant_fk(),
        _axis_fk(),
        _same_axis_fk("template_id", "analytic_axis_templates"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "line_id"],
            ["journal_lines.tenant_id", "journal_lines.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "axis_id", "line_id", "version"),
        sa.UniqueConstraint("tenant_id", "axis_id", "id"),
        sa.CheckConstraint("version >= 1", name="version_positive"),
        # Initiale sans motif ; toute correction est motivée.
        sa.CheckConstraint(
            "(version = 1 AND reason IS NULL) OR "
            "(version > 1 AND reason IS NOT NULL AND length(btrim(reason)) >= 3)",
            name="reason_for_corrections",
        ),
    )
    op.create_table(
        "analytic_axis_shares",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("axis_id", sa.Uuid(), nullable=False),
        sa.Column("allocation_id", sa.Uuid(), nullable=False),
        sa.Column("value_id", sa.Uuid(), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("allocation_id", "value_id", name=op.f("pk_analytic_axis_shares")),
        _tenant_fk(),
        _same_axis_fk("allocation_id", "analytic_axis_allocations"),
        _same_axis_fk("value_id", "analytic_axis_values"),
        sa.CheckConstraint("weight BETWEEN 1 AND 1000000", name="weight_range"),
    )
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = kora_current_tenant()) "
            "WITH CHECK (tenant_id = kora_current_tenant())"
        )
        op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON {table} FROM kora_app")
        op.execute(f"GRANT SELECT, INSERT ON {table} TO kora_app")

    # Contrôle en fin de transaction : ligne validée de classe 6 ou 7, versions
    # contiguës, au moins une part, somme des parts = débit - crédit. Le signe de
    # chaque part suit celui de la ligne : deux parts opposées ajoutées après coup
    # ne peuvent pas déplacer un montant à somme constante.
    op.execute(
        """
        CREATE FUNCTION kora_check_analytic_axis_allocation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE
            target uuid;
            allocation record;
            expected bigint;
            share_count integer;
            total numeric;
            wrong_sign integer;
        BEGIN
            IF TG_TABLE_NAME = 'analytic_axis_allocations' THEN
                IF TG_OP = 'DELETE' THEN target := OLD.id; ELSE target := NEW.id; END IF;
            ELSE
                IF TG_OP = 'DELETE' THEN
                    target := OLD.allocation_id;
                ELSE
                    target := NEW.allocation_id;
                END IF;
            END IF;
            SELECT * INTO allocation FROM analytic_axis_allocations WHERE id = target;
            IF NOT FOUND THEN
                RETURN NULL;
            END IF;
            SELECT l.debit - l.credit INTO expected
              FROM journal_lines l
              JOIN journal_entries e ON e.id = l.entry_id
              JOIN accounts a ON a.id = l.account_id
             WHERE l.id = allocation.line_id AND e.status = 'POSTED'
               AND left(a.number, 1) IN ('6', '7');
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Ventilation % : ligne non validée ou hors classes 6 et 7', target
                    USING ERRCODE = 'check_violation';
            END IF;
            IF allocation.version > 1 AND NOT EXISTS (
                SELECT 1 FROM analytic_axis_allocations p
                 WHERE p.tenant_id = allocation.tenant_id AND p.axis_id = allocation.axis_id
                   AND p.line_id = allocation.line_id AND p.version = allocation.version - 1
            ) THEN
                RAISE EXCEPTION 'Ventilation % : version % sans version précédente',
                    target, allocation.version USING ERRCODE = 'check_violation';
            END IF;
            SELECT count(*), coalesce(sum(s.amount), 0),
                   count(*) FILTER (WHERE s.amount <> 0 AND sign(s.amount) <> sign(expected))
              INTO share_count, total, wrong_sign
              FROM analytic_axis_shares s
             WHERE s.allocation_id = target;
            IF share_count = 0 OR total <> expected OR wrong_sign > 0 THEN
                RAISE EXCEPTION
                    'Ventilation % non réconciliée (% parts, somme %, attendu %, % de signe opposé)',
                    target, share_count, total, expected, wrong_sign
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NULL;
        END
        $$
        """
    )
    for table in ("analytic_axis_allocations", "analytic_axis_shares"):
        op.execute(
            f"CREATE CONSTRAINT TRIGGER {table}_reconciled "
            f"AFTER INSERT OR UPDATE OR DELETE ON {table} "
            "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW "
            "EXECUTE FUNCTION kora_check_analytic_axis_allocation()"
        )


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
    op.execute("DROP FUNCTION kora_check_analytic_axis_allocation()")
