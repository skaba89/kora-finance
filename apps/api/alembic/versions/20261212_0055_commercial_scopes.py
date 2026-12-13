"""Périmètres commerciaux persistés et archivage des dossiers (P05-C).

- `companies.archived_at` (qui, motif) : un dossier archivé garde toutes ses données et
  reste consultable ; la garde d'écriture est applicative (`tenancy/deps.py`).
- `commercial_scope_subscriptions` : abonnement d'un cabinet ou d'une entreprise à une
  version d'offre, avec dates ; au plus une période ouverte à la fois par titulaire.
- `commercial_scope_attachments` : rattachement explicite d'un dossier ; au plus un
  périmètre actif par dossier (index unique partiel).
- `commercial_scope_events` : historique en ajout seul (qui, quand, motif).

Tables plateforme (pas de RLS, comme la facturation 0050) : seuls des services testés y
accèdent. Les licences par dossier (`commercial_license_periods`) ne changent pas et
aucun dossier existant n'est rattaché d'office : aucun plafond n'apparaît.

Révision : 0055
Parente  : 0057 (à rechaîner sur 0054 après la fusion de #443)
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0055"
down_revision: str | None = "0057"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SUBSCRIPTIONS = "commercial_scope_subscriptions"
_ATTACHMENTS = "commercial_scope_attachments"
_EVENTS = "commercial_scope_events"


def _now(name: str) -> sa.Column[sa.DateTime]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.add_column("companies", sa.Column("archived_at", sa.DateTime(timezone=True)))
    op.add_column("companies", sa.Column("archived_by_user_id", sa.Uuid()))
    op.add_column("companies", sa.Column("archive_reason", sa.String(500)))
    op.create_foreign_key(
        op.f("fk_companies_archived_by_user_id_users"),
        "companies",
        "users",
        ["archived_by_user_id"],
        ["id"],
    )
    op.create_check_constraint(
        op.f("ck_companies_archive_consistent"),
        "companies",
        "(archived_at IS NULL) = (archived_by_user_id IS NULL)"
        " AND (archived_at IS NULL) = (archive_reason IS NULL)",
    )

    op.create_table(
        _SUBSCRIPTIONS,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("firm_id", sa.Uuid(), nullable=True),
        sa.Column("company_id", sa.Uuid(), nullable=True),
        sa.Column("offer_code", sa.String(64), nullable=False),
        sa.Column("offer_version", sa.Integer(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        _now("created_at"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{_SUBSCRIPTIONS}")),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firms.id"], name=op.f(f"fk_{_SUBSCRIPTIONS}_firm_id_firms")
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], name=op.f(f"fk_{_SUBSCRIPTIONS}_company_id_companies")
        ),
        sa.ForeignKeyConstraint(
            ["offer_code", "offer_version"],
            ["commercial_offer_versions.code", "commercial_offer_versions.version"],
            name=op.f("fk_commercial_scope_subscriptions_offer"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f(f"fk_{_SUBSCRIPTIONS}_created_by_user_id_users"),
        ),
        sa.CheckConstraint(
            "(kind = 'firm' AND firm_id IS NOT NULL AND company_id IS NULL)"
            " OR (kind = 'company' AND company_id IS NOT NULL AND firm_id IS NULL)",
            name="holder_consistent",
        ),
        sa.CheckConstraint("ends_on > starts_on", name="dates_ordered"),
        # Un seul abonnement ouvert par titulaire et par date ; clos = hors contrainte.
        postgresql.ExcludeConstraint(
            (sa.column("firm_id"), "="),
            (sa.text("daterange(starts_on, ends_on, '[)')"), "&&"),
            name="commercial_scope_subscriptions_firm_no_overlap",
            using="gist",
            where=sa.text("closed_at IS NULL"),
        ),
        postgresql.ExcludeConstraint(
            (sa.column("company_id"), "="),
            (sa.text("daterange(starts_on, ends_on, '[)')"), "&&"),
            name="commercial_scope_subscriptions_company_no_overlap",
            using="gist",
            where=sa.text("closed_at IS NULL"),
        ),
    )

    op.create_table(
        _ATTACHMENTS,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        _now("attached_at"),
        sa.Column("attached_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("detached_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("detached_by_user_id", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{_ATTACHMENTS}")),
        sa.ForeignKeyConstraint(
            ["subscription_id"],
            [f"{_SUBSCRIPTIONS}.id"],
            name=op.f("fk_commercial_scope_attachments_subscription"),
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], name=op.f(f"fk_{_ATTACHMENTS}_company_id_companies")
        ),
        sa.ForeignKeyConstraint(
            ["attached_by_user_id"],
            ["users.id"],
            name=op.f(f"fk_{_ATTACHMENTS}_attached_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["detached_by_user_id"],
            ["users.id"],
            name=op.f(f"fk_{_ATTACHMENTS}_detached_by_user_id_users"),
        ),
        sa.CheckConstraint(
            "(detached_at IS NULL) = (detached_by_user_id IS NULL)", name="detachment_consistent"
        ),
    )
    op.create_index(f"ix_{_ATTACHMENTS}_subscription_id", _ATTACHMENTS, ["subscription_id"])
    op.create_index(
        f"uq_{_ATTACHMENTS}_active_company",
        _ATTACHMENTS,
        ["company_id"],
        unique=True,
        postgresql_where=sa.text("detached_at IS NULL"),
    )

    op.create_table(
        _EVENTS,
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("subscription_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        _now("occurred_at"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{_EVENTS}")),
        sa.ForeignKeyConstraint(
            ["subscription_id"],
            [f"{_SUBSCRIPTIONS}.id"],
            name=op.f("fk_commercial_scope_events_subscription"),
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], name=op.f(f"fk_{_EVENTS}_company_id_companies")
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"], ["users.id"], name=op.f(f"fk_{_EVENTS}_actor_user_id_users")
        ),
    )
    op.create_index(f"ix_{_EVENTS}_subscription_id", _EVENTS, ["subscription_id", "id"])

    # Privilèges du runtime : rien n'est supprimé, l'historique n'est jamais réécrit.
    op.execute("REVOKE ALL ON commercial_scope_subscriptions FROM kora_app")
    op.execute("GRANT SELECT, INSERT ON commercial_scope_subscriptions TO kora_app")
    op.execute(
        "GRANT UPDATE (offer_code, offer_version, ends_on, closed_at) "
        "ON commercial_scope_subscriptions TO kora_app"
    )
    op.execute("REVOKE ALL ON commercial_scope_attachments FROM kora_app")
    op.execute("GRANT SELECT, INSERT ON commercial_scope_attachments TO kora_app")
    op.execute(
        "GRANT UPDATE (detached_at, detached_by_user_id) ON commercial_scope_attachments TO kora_app"
    )
    op.execute("REVOKE ALL ON commercial_scope_events FROM kora_app")
    op.execute("GRANT SELECT, INSERT ON commercial_scope_events TO kora_app")


def downgrade() -> None:
    op.drop_table(_EVENTS)
    op.drop_table(_ATTACHMENTS)
    op.drop_table(_SUBSCRIPTIONS)
    op.drop_constraint(op.f("ck_companies_archive_consistent"), "companies", type_="check")
    op.drop_constraint(
        op.f("fk_companies_archived_by_user_id_users"), "companies", type_="foreignkey"
    )
    op.drop_column("companies", "archive_reason")
    op.drop_column("companies", "archived_by_user_id")
    op.drop_column("companies", "archived_at")
