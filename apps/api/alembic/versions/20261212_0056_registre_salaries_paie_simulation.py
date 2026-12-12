"""Registre des salariés, contrats datés et lots de paie en SIMULATION (P17).

Garanties posées par PostgreSQL, indépendantes du code applicatif :
- contrats d'un même salarié sans chevauchement (contrainte d'exclusion) ; seule la
  date de fin d'un contrat peut changer, jamais son salaire ;
- un seul lot non annulé par mois (index unique partiel) ;
- lot arrêté immuable (bulletins et éléments compris) : seule l'annulation motivée est
  permise ; aucun lot n'est supprimé ;
- montants de chaque bulletin réconciliés (contraintes CHECK).

Révision : 0056
Parente  : 0053
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0056"
down_revision: str | None = "0053"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Droits du rôle runtime : tout ce qui n'est pas listé est retiré.
GRANTS = {
    "payroll_employees": "SELECT, INSERT, UPDATE",
    "payroll_contracts": "SELECT, INSERT, UPDATE",
    "payroll_runs": "SELECT, INSERT, UPDATE",
    # Suppression limitée aux brouillons par déclencheur (recalcul d'un lot).
    "payroll_slips": "SELECT, INSERT, UPDATE, DELETE",
    "payroll_items": "SELECT, INSERT, DELETE",
}

CONTRACT_GUARD = """
CREATE FUNCTION kora_payroll_protect_contract() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Contrat % : suppression interdite', OLD.id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF (to_jsonb(NEW) - 'ends_on') IS DISTINCT FROM (to_jsonb(OLD) - 'ends_on') THEN
        RAISE EXCEPTION 'Contrat % : seule la date de fin est modifiable', OLD.id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END
$$
"""

RUN_GUARD = """
CREATE FUNCTION kora_payroll_protect_run() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Lot de paie % : suppression interdite', OLD.id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'DRAFT' THEN
            RAISE EXCEPTION 'Un lot de paie est créé en brouillon'
                USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.status = 'CANCELLED' THEN
        RAISE EXCEPTION 'Lot de paie % annulé : modification interdite', OLD.id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF (NEW.id, NEW.tenant_id, NEW.period, NEW.created_by_user_id, NEW.created_at)
        IS DISTINCT FROM (OLD.id, OLD.tenant_id, OLD.period, OLD.created_by_user_id, OLD.created_at) THEN
        RAISE EXCEPTION 'Lot de paie % : identité non modifiable', OLD.id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF OLD.status = 'FINALIZED' AND (
        NEW.status <> 'CANCELLED'
        OR NEW.finalized_at IS DISTINCT FROM OLD.finalized_at
        OR NEW.finalized_by_user_id IS DISTINCT FROM OLD.finalized_by_user_id
    ) THEN
        RAISE EXCEPTION 'Lot de paie % arrêté : seule une annulation motivée est permise', OLD.id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF OLD.status = 'DRAFT' AND NEW.status = 'FINALIZED' THEN
        IF NOT EXISTS (SELECT 1 FROM payroll_slips WHERE run_id = OLD.id) THEN
            RAISE EXCEPTION 'Lot de paie % sans bulletin', OLD.id
                USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        IF EXISTS (
            SELECT 1 FROM payroll_slips s
            LEFT JOIN payroll_items i ON i.tenant_id = s.tenant_id AND i.slip_id = s.id
            WHERE s.run_id = OLD.id
            GROUP BY s.id
            HAVING s.gains <> coalesce(sum(i.amount) FILTER (WHERE i.kind IN ('PRIME', 'INDEMNITE', 'HEURES_SUPPLEMENTAIRES')), 0)
                OR s.absences <> coalesce(sum(i.amount) FILTER (WHERE i.kind = 'ABSENCE'), 0)
                OR s.advances <> coalesce(sum(i.amount) FILTER (WHERE i.kind = 'AVANCE'), 0)
                OR s.other_deductions <> coalesce(sum(i.amount) FILTER (WHERE i.kind = 'AUTRE_RETENUE'), 0)
        ) THEN
            RAISE EXCEPTION 'Lot de paie % : éléments variables non réconciliés', OLD.id
                USING ERRCODE = 'integrity_constraint_violation';
        END IF;
    END IF;
    RETURN NEW;
END
$$
"""

# Le lot est verrouillé (FOR SHARE) : une écriture concurrente de l'arrêt du lot attend
# son commit, puis relit le statut et est refusée.
DETAIL_GUARD = """
CREATE FUNCTION kora_payroll_protect_detail() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    parent uuid;
    run_status text;
BEGIN
    IF TG_OP = 'UPDATE' AND (
        NEW.id <> OLD.id OR NEW.tenant_id <> OLD.tenant_id
        OR (to_jsonb(NEW) -> 'run_id') IS DISTINCT FROM (to_jsonb(OLD) -> 'run_id')
        OR (to_jsonb(NEW) -> 'slip_id') IS DISTINCT FROM (to_jsonb(OLD) -> 'slip_id')
    ) THEN
        RAISE EXCEPTION 'Paie : rattachement non modifiable'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF TG_TABLE_NAME = 'payroll_slips' THEN
        IF TG_OP = 'DELETE' THEN parent := OLD.run_id; ELSE parent := NEW.run_id; END IF;
    ELSIF TG_OP = 'DELETE' THEN
        SELECT run_id INTO parent FROM payroll_slips WHERE id = OLD.slip_id;
    ELSE
        SELECT run_id INTO parent FROM payroll_slips WHERE id = NEW.slip_id;
    END IF;
    SELECT status INTO run_status FROM payroll_runs WHERE id = parent FOR SHARE;
    IF run_status IS DISTINCT FROM 'DRAFT' THEN
        RAISE EXCEPTION 'Lot de paie % non modifiable (arrêté, annulé ou introuvable)', parent
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END
$$
"""


def upgrade() -> None:
    op.create_table(
        "payroll_employees",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("matricule", sa.String(length=32), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("job_title", sa.String(length=120), nullable=True),
        sa.Column("department", sa.String(length=120), nullable=True),
        sa.Column("category", sa.String(length=120), nullable=True),
        sa.Column("cnss_number", sa.String(length=40), nullable=True),
        sa.Column("hired_on", sa.Date(), nullable=False),
        sa.Column("left_on", sa.Date(), nullable=True),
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
        sa.CheckConstraint(
            "matricule ~ '^[A-Z0-9][A-Z0-9._/-]{0,31}$'",
            name=op.f("ck_payroll_employees_matricule_valid"),
        ),
        sa.CheckConstraint(
            "left_on IS NULL OR left_on >= hired_on",
            name=op.f("ck_payroll_employees_dates_ordered"),
        ),
        sa.CheckConstraint(
            "length(btrim(full_name)) > 0", name=op.f("ck_payroll_employees_full_name_present")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_payroll_employees_tenant_id_companies"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payroll_employees")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_payroll_employees_tenant_id_id")),
        sa.UniqueConstraint(
            "tenant_id", "matricule", name=op.f("uq_payroll_employees_tenant_id_matricule")
        ),
    )
    op.create_table(
        "payroll_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("period", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="DRAFT", nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finalized_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.String(length=500), nullable=True),
        sa.CheckConstraint(
            "(finalized_at IS NULL) = (finalized_by_user_id IS NULL) AND (status <> 'FINALIZED' OR finalized_at IS NOT NULL) AND (status <> 'DRAFT' OR finalized_at IS NULL)",
            name=op.f("ck_payroll_runs_finalized_consistent"),
        ),
        sa.CheckConstraint(
            "CASE WHEN status = 'CANCELLED' THEN cancelled_at IS NOT NULL AND cancelled_by_user_id IS NOT NULL AND cancel_reason IS NOT NULL AND length(btrim(cancel_reason)) >= 3 ELSE cancelled_at IS NULL AND cancelled_by_user_id IS NULL AND cancel_reason IS NULL END",
            name=op.f("ck_payroll_runs_cancelled_consistent"),
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'FINALIZED', 'CANCELLED')",
            name=op.f("ck_payroll_runs_status_known"),
        ),
        sa.CheckConstraint(
            "extract(day FROM period) = 1", name=op.f("ck_payroll_runs_period_first_day")
        ),
        sa.CheckConstraint("revision >= 1", name=op.f("ck_payroll_runs_revision_positive")),
        sa.ForeignKeyConstraint(
            ["cancelled_by_user_id"],
            ["users.id"],
            name=op.f("fk_payroll_runs_cancelled_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_payroll_runs_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["finalized_by_user_id"],
            ["users.id"],
            name=op.f("fk_payroll_runs_finalized_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_payroll_runs_tenant_id_companies"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payroll_runs")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_payroll_runs_tenant_id_id")),
    )
    op.create_index(
        "uq_payroll_runs_active_period",
        "payroll_runs",
        ["tenant_id", "period"],
        unique=True,
        postgresql_where=sa.text("status <> 'CANCELLED'"),
    )
    op.create_table(
        "payroll_contracts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("employee_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("base_salary", sa.BigInteger(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('CDI', 'CDD', 'STAGE', 'AUTRE')", name=op.f("ck_payroll_contracts_kind_known")
        ),
        sa.CheckConstraint(
            "base_salary > 0", name=op.f("ck_payroll_contracts_base_salary_positive")
        ),
        sa.CheckConstraint(
            "ends_on IS NULL OR ends_on >= starts_on",
            name=op.f("ck_payroll_contracts_dates_ordered"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_payroll_contracts_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "employee_id"],
            ["payroll_employees.tenant_id", "payroll_employees.id"],
            name=op.f("fk_payroll_contracts_tenant_id_payroll_employees"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_payroll_contracts_tenant_id_companies"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payroll_contracts")),
        sa.UniqueConstraint(
            "tenant_id",
            "employee_id",
            "id",
            name=op.f("uq_payroll_contracts_tenant_id_employee_id_id"),
        ),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_payroll_contracts_tenant_id_id")),
    )
    op.create_table(
        "payroll_slips",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("employee_id", sa.Uuid(), nullable=False),
        sa.Column("contract_id", sa.Uuid(), nullable=False),
        sa.Column("matricule", sa.String(length=32), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("job_title", sa.String(length=120), nullable=True),
        sa.Column("department", sa.String(length=120), nullable=True),
        sa.Column("category", sa.String(length=120), nullable=True),
        sa.Column("cnss_number", sa.String(length=40), nullable=True),
        sa.Column("contract_kind", sa.String(length=16), nullable=False),
        sa.Column("base_salary", sa.BigInteger(), nullable=False),
        sa.Column("gains", sa.BigInteger(), nullable=False),
        sa.Column("absences", sa.BigInteger(), nullable=False),
        sa.Column("gross", sa.BigInteger(), nullable=False),
        sa.Column("cnss_base", sa.BigInteger(), nullable=False),
        sa.Column("cnss_employee", sa.BigInteger(), nullable=False),
        sa.Column("cnss_employer", sa.BigInteger(), nullable=False),
        sa.Column("rts_base", sa.BigInteger(), nullable=False),
        sa.Column("rts", sa.BigInteger(), nullable=False),
        sa.Column("vf", sa.BigInteger(), nullable=False),
        sa.Column("net", sa.BigInteger(), nullable=False),
        sa.Column("advances", sa.BigInteger(), nullable=False),
        sa.Column("other_deductions", sa.BigInteger(), nullable=False),
        sa.Column("net_payable", sa.BigInteger(), nullable=False),
        sa.Column("employer_cost", sa.BigInteger(), nullable=False),
        sa.Column("rules", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("warnings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint(
            "jsonb_typeof(rules) = 'array' AND jsonb_array_length(rules) > 0",
            name=op.f("ck_payroll_slips_rules_present"),
        ),
        sa.CheckConstraint(
            "base_salary > 0 AND least(gains, absences, gross, cnss_base, cnss_employee, cnss_employer, rts_base, rts, vf, net, advances, other_deductions, net_payable, employer_cost) >= 0",
            name=op.f("ck_payroll_slips_amounts_positive"),
        ),
        sa.CheckConstraint(
            "employer_cost = gross + cnss_employer + vf",
            name=op.f("ck_payroll_slips_cost_reconciled"),
        ),
        sa.CheckConstraint(
            "gross = base_salary + gains - absences", name=op.f("ck_payroll_slips_gross_reconciled")
        ),
        sa.CheckConstraint(
            "net = gross - cnss_employee - rts", name=op.f("ck_payroll_slips_net_reconciled")
        ),
        sa.CheckConstraint(
            "net_payable = net - advances - other_deductions",
            name=op.f("ck_payroll_slips_net_payable_reconciled"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "employee_id", "contract_id"],
            [
                "payroll_contracts.tenant_id",
                "payroll_contracts.employee_id",
                "payroll_contracts.id",
            ],
            name=op.f("fk_payroll_slips_tenant_id_payroll_contracts"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "run_id"],
            ["payroll_runs.tenant_id", "payroll_runs.id"],
            name=op.f("fk_payroll_slips_tenant_id_payroll_runs"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_payroll_slips_tenant_id_companies"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payroll_slips")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_payroll_slips_tenant_id_id")),
        sa.UniqueConstraint(
            "tenant_id",
            "run_id",
            "employee_id",
            name=op.f("uq_payroll_slips_tenant_id_run_id_employee_id"),
        ),
    )
    op.create_table(
        "payroll_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("slip_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('PRIME', 'INDEMNITE', 'HEURES_SUPPLEMENTAIRES', 'ABSENCE', 'AVANCE', 'AUTRE_RETENUE')",
            name=op.f("ck_payroll_items_kind_known"),
        ),
        sa.CheckConstraint("amount > 0", name=op.f("ck_payroll_items_amount_positive")),
        sa.CheckConstraint("length(btrim(label)) > 0", name=op.f("ck_payroll_items_label_present")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "slip_id"],
            ["payroll_slips.tenant_id", "payroll_slips.id"],
            name=op.f("fk_payroll_items_tenant_id_payroll_slips"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["companies.id"],
            name=op.f("fk_payroll_items_tenant_id_companies"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payroll_items")),
    )
    op.create_index(
        "ix_payroll_items_tenant_id_slip_id",
        "payroll_items",
        ["tenant_id", "slip_id"],
        unique=False,
    )

    # Type d'intervalle propre (sans extension btree_gist à installer) : permet d'associer
    # l'égalité du salarié au recouvrement des dates dans une contrainte d'exclusion.
    op.execute("CREATE TYPE kora_uuidrange AS RANGE (subtype = uuid)")
    op.execute(
        "ALTER TABLE payroll_contracts ADD CONSTRAINT ex_payroll_contracts_no_overlap "
        "EXCLUDE USING gist (kora_uuidrange(employee_id, employee_id, '[]') WITH &&, "
        "daterange(starts_on, ends_on, '[]') WITH &&)"
    )
    for table, rights in GRANTS.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = kora_current_tenant()) "
            "WITH CHECK (tenant_id = kora_current_tenant())"
        )
        op.execute(f"REVOKE ALL ON {table} FROM kora_app")
        op.execute(f"GRANT {rights} ON {table} TO kora_app")
    op.execute(CONTRACT_GUARD)
    op.execute(
        "CREATE TRIGGER payroll_contracts_protect BEFORE UPDATE OR DELETE ON payroll_contracts "
        "FOR EACH ROW EXECUTE FUNCTION kora_payroll_protect_contract()"
    )
    op.execute(RUN_GUARD)
    op.execute(
        "CREATE TRIGGER payroll_runs_protect BEFORE INSERT OR UPDATE OR DELETE ON payroll_runs "
        "FOR EACH ROW EXECUTE FUNCTION kora_payroll_protect_run()"
    )
    op.execute(DETAIL_GUARD)
    for table in ("payroll_slips", "payroll_items"):
        op.execute(
            f"CREATE TRIGGER {table}_protect BEFORE INSERT OR UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION kora_payroll_protect_detail()"
        )


def downgrade() -> None:
    for table in ("payroll_items", "payroll_slips", "payroll_contracts", "payroll_runs"):
        op.drop_table(table)
    op.drop_table("payroll_employees")
    op.execute("DROP TYPE kora_uuidrange")
    op.execute("DROP FUNCTION kora_payroll_protect_detail()")
    op.execute("DROP FUNCTION kora_payroll_protect_run()")
    op.execute("DROP FUNCTION kora_payroll_protect_contract()")
