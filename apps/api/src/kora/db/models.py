"""Registre des modèles : chaque module de modèles doit être importé ici pour
qu'Alembic (autogenerate, `alembic check`) le voie."""

from kora.models import (
    accounting,
    assets,
    attachments,
    audit,
    cashflow,
    email_outbox,
    identity,
    imports,
    ledger,
    licenses,
    modules,
    offers,
    organization,
    partners,
    purchases,
    sales,
    treasury,
)

__all__ = [
    "accounting",
    "assets",
    "attachments",
    "audit",
    "cashflow",
    "email_outbox",
    "identity",
    "imports",
    "ledger",
    "licenses",
    "modules",
    "offers",
    "organization",
    "partners",
    "purchases",
    "sales",
    "treasury",
]
