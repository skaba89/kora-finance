"""Rôles métier du dossier (31-12) : invariants de la matrice, sans base de données.

Le test de bout en bout de chaque permission est `test_permissions.py`
(`test_matrice_des_permissions`, paramétré sur tous les rôles de dossier)."""

import pytest
from fastapi.routing import APIRoute

from kora.api.v1 import sales
from kora.email.templates import ROLE_LABELS
from kora.tenancy import deps
from kora.tenancy.permissions import ROLE_PERMISSIONS, Permission
from kora.tenancy.roles import COMPANY_ROLES, Role

METIER = (
    Role.PME_COMMERCIAL,
    Role.PME_ACHETEUR,
    Role.PME_APPROBATEUR,
    Role.PME_CAISSIER,
    Role.PME_RH,
)
JAMAIS = {
    Permission.MEMBERS_MANAGE,
    Permission.AUDIT_READ,
    Permission.ENTRIES_WRITE,
    Permission.ENTRIES_POST,
    Permission.FISCAL_YEARS_MANAGE,
    Permission.FISCAL_YEARS_CLOSE,
    Permission.ACCOUNTS_MANAGE,
    Permission.TAXES_MANAGE,
    Permission.COMPANY_UPDATE,
    Permission.FUNDING_SHARE,
}


def test_roles_metier_attribuables_sur_un_dossier() -> None:
    assert set(METIER) <= set(COMPANY_ROLES)


@pytest.mark.parametrize("role", METIER)
def test_role_metier_sans_droit_sensible(role: Role) -> None:
    granted = ROLE_PERMISSIONS[role]
    assert Permission.COMPANY_READ in granted
    assert granted & JAMAIS == set()


def test_commercial_peut_utiliser_l_ia_des_ventes_et_des_tiers() -> None:
    granted = ROLE_PERMISSIONS[Role.PME_COMMERCIAL]
    assert {Permission.SALES_MANAGE, Permission.PARTNERS_MANAGE} <= granted
    assert not granted & {Permission.PURCHASES_READ, Permission.PAYROLL_READ}


def test_separation_des_taches_achats() -> None:
    acheteur = ROLE_PERMISSIONS[Role.PME_ACHETEUR]
    approbateur = ROLE_PERMISSIONS[Role.PME_APPROBATEUR]
    assert Permission.PURCHASES_MANAGE in acheteur
    assert Permission.PURCHASES_APPROVE not in acheteur
    assert Permission.PURCHASES_APPROVE in approbateur
    assert Permission.PURCHASES_MANAGE not in approbateur
    assert Permission.PARTNERS_MANAGE not in approbateur


def test_caissier_sans_creation_de_factures() -> None:
    granted = ROLE_PERMISSIONS[Role.PME_CAISSIER]
    assert Permission.TREASURY_MANAGE in granted
    assert Permission.SALES_COLLECT in granted  # encaisse (décision du 31-12)
    assert not granted & {Permission.SALES_MANAGE, Permission.PURCHASES_MANAGE}
    assert Permission.PAYROLL_READ not in granted


def test_rh_limite_a_la_paie() -> None:
    assert ROLE_PERMISSIONS[Role.PME_RH] == {
        Permission.COMPANY_READ,
        Permission.PAYROLL_READ,
        Permission.PAYROLL_MANAGE,
    }


def test_paie_reservee_aux_roles_habilites() -> None:
    lecteurs_paie = {r for r in COMPANY_ROLES if Permission.PAYROLL_READ in ROLE_PERMISSIONS[r]}
    assert lecteurs_paie == {Role.PME_DIRIGEANT, Role.PME_COMPTABLE, Role.PME_RH}


@pytest.mark.parametrize("locale", ["fr", "en"])
def test_libelle_d_invitation_pour_chaque_role_de_dossier(locale: str) -> None:
    labels = ROLE_LABELS[locale]
    assert {str(r) for r in COMPANY_ROLES} <= set(labels)


def test_encaissement_accorde_aux_seuls_roles_habilites() -> None:
    encaisseurs = {r for r in Role if Permission.SALES_COLLECT in ROLE_PERMISSIONS[r]}
    assert encaisseurs == {
        Role.PME_DIRIGEANT,
        Role.CABINET_ADMIN,
        Role.PME_COMPTABLE,
        Role.CABINET_COLLABORATEUR,
        Role.PME_COMMERCIAL,
        Role.PME_CAISSIER,
    }


def test_les_routes_d_encaissement_exigent_sales_collect() -> None:
    attendu = {
        ("POST", "/companies/{company_id}/payments"),
        ("DELETE", "/companies/{company_id}/payments/{payment_id}"),
        ("POST", "/companies/{company_id}/payments/{payment_id}/allocations"),
        ("POST", "/companies/{company_id}/payments/{payment_id}/refund"),
        ("DELETE", "/companies/{company_id}/payment-refunds/{refund_id}"),
    }
    collect = set()
    for route in sales.router.routes:
        assert isinstance(route, APIRoute)
        params = route.endpoint.__annotations__
        if params.get("tenant") is deps.SalesCollect:
            collect |= {(m, route.path) for m in route.methods or ()}
    assert collect == attendu
