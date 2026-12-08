"""API v1. `ROUTERS` est le registre de tous les routeurs exposés sous /api/v1 :
`main.py` l'inclut et les tests d'isolation le parcourent."""

from fastapi import APIRouter

from kora.api.v1 import (
    accounting,
    analytics,
    assets,
    attachments,
    auth,
    billing,
    cashflow,
    closing,
    companies,
    dashboard,
    exports,
    firms,
    guided,
    imports,
    invitations,
    ledger,
    lettering,
    mfa,
    modules,
    partners,
    prospects,
    purchases,
    reports,
    sales,
    statements,
    treasury,
)

PREFIX = "/api/v1"

ROUTERS: tuple[APIRouter, ...] = (
    auth.router,
    mfa.router,
    modules.router,
    prospects.router,
    billing.router,
    companies.router,
    accounting.router,
    ledger.router,
    guided.router,
    imports.router,
    attachments.router,
    reports.router,
    dashboard.router,
    lettering.router,
    closing.router,
    statements.router,
    cashflow.router,
    exports.router,
    assets.router,
    analytics.router,
    firms.router,
    invitations.router,
    treasury.router,
    partners.router,
    sales.router,
    purchases.router,
)
