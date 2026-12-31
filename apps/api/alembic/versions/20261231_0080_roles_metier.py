"""Rôles métier du dossier : commercial, acheteur, approbateur, caissier, RH.

Les rôles sont des chaînes contrôlées par `ck_<table>_role_valid` sur
`company_memberships` et `invitations` : la contrainte est remplacée pour accepter
les cinq nouveaux rôles. Les permissions de chaque rôle vivent dans le code
(`kora.tenancy.permissions`), pas en base.

Retour arrière : refusé tant qu'un membre ou une invitation porte un rôle métier
(il faut d'abord changer leur rôle ou retirer l'accès), pour ne jamais perdre
silencieusement un accès ni violer la contrainte restaurée.

Révision : 0080
Parente  : 0079
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0080"
down_revision: str | None = "0079"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("company_memberships", "invitations")
_BEFORE = ("PME_DIRIGEANT", "PME_COMPTABLE", "PME_LECTEUR")
_ADDED = ("PME_COMMERCIAL", "PME_ACHETEUR", "PME_APPROBATEUR", "PME_CAISSIER", "PME_RH")


def _in(values: tuple[str, ...]) -> str:
    return "role IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _replace(values: tuple[str, ...]) -> None:
    for table in _TABLES:
        op.drop_constraint(op.f(f"ck_{table}_role_valid"), table, type_="check")
        op.create_check_constraint(op.f(f"ck_{table}_role_valid"), table, _in(values))


def upgrade() -> None:
    _replace(_BEFORE + _ADDED)


_USED = {
    "company_memberships": sa.text(
        "SELECT count(*) FROM company_memberships WHERE role = ANY(:roles)"
    ),
    "invitations": sa.text("SELECT count(*) FROM invitations WHERE role = ANY(:roles)"),
}


def downgrade() -> None:
    bind = op.get_bind()
    for table in _TABLES:
        used = bind.execute(_USED[table], {"roles": list(_ADDED)}).scalar_one()
        if used:
            raise RuntimeError(
                f"Retour arrière 0080 refusé : {used} ligne(s) de {table} portent un rôle "
                "métier ; changez leur rôle avant de revenir en arrière."
            )
    _replace(_BEFORE)
