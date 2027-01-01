"""Matrice rôle × permission, testée de bout en bout sur l'API (critère d'acceptation)."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from kora.models.identity import User
from kora.tenancy.module_admin import bind_module_client
from kora.tenancy.module_config import set_module_override
from kora.tenancy.modules import Module
from kora.tenancy.permissions import ROLE_PERMISSIONS, Permission, render_markdown
from kora.tenancy.roles import COMPANY_ROLES, Role
from tests.conftest import CompanyFixture, UserFixture
from tests.exercice_glissant import ANNEE, DEBUT, EXERCICE, EXERCICE_SUIVANT, jour_passe
from tests.ledger_helpers import account_id, entry_body

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]
REPO_ROOT = Path(__file__).resolve().parents[3]


@dataclass
class Scenario:
    company_id: uuid.UUID
    headers: dict[str, str]
    # Propriétaire du dossier : sert seulement aux recherches de préparation (comptes,
    # journaux, exercices), pour que les rôles métier sans lecture comptable soient
    # sondés sur la seule permission visée.
    owner: dict[str, str]


def _scenario(
    role: Role, client: TestClient, make_user: MakeUser, make_company: MakeCompany
) -> Scenario:
    if role in COMPANY_ROLES:
        # Exercice couvrant le jour présent : les sondes créent des pièces datées du jour.
        company = make_company(first_fiscal_year=EXERCICE)
        if role == Role.PME_DIRIGEANT:
            return Scenario(company.id, company.headers, company.headers)
        member = make_user()
        added = client.post(
            f"/api/v1/companies/{company.id}/members",
            headers=company.headers,
            json={"email": member.email, "role": role.value},
        )
        assert added.status_code == 201, added.text
        return Scenario(company.id, member.headers(client), company.headers)

    admin = make_user()
    admin_headers = admin.headers(client)
    firm = client.post("/api/v1/firms", headers=admin_headers, json={"name": "Cabinet Test"}).json()
    company = make_company(owner=admin, firm_id=firm["id"], first_fiscal_year=EXERCICE)
    if role == Role.CABINET_ADMIN:
        return Scenario(company.id, admin_headers, admin_headers)
    collaborator = make_user()
    membership = client.post(
        f"/api/v1/firms/{firm['id']}/members",
        headers=admin_headers,
        json={"email": collaborator.email, "role": role.value},
    ).json()
    assigned = client.post(
        f"/api/v1/firms/{firm['id']}/assignments",
        headers=admin_headers,
        json={"firm_membership_id": membership["id"], "company_id": str(company.id)},
    )
    assert assigned.status_code == 201, assigned.text
    return Scenario(company.id, collaborator.headers(client), admin_headers)


def _probe(permission: Permission, client: TestClient, s: Scenario, make_user: MakeUser) -> int:
    base = f"/api/v1/companies/{s.company_id}"
    calls: dict[Permission, Callable[[], int]] = {
        Permission.COMPANY_READ: lambda: client.get(base, headers=s.headers).status_code,
        Permission.COMPANY_UPDATE: lambda: (
            client.patch(base, headers=s.headers, json={"city": "Conakry"}).status_code
        ),
        Permission.MEMBERS_READ: lambda: (
            client.get(f"{base}/members", headers=s.headers).status_code
        ),
        Permission.MEMBERS_MANAGE: lambda: (
            client.post(
                f"{base}/members",
                headers=s.headers,
                json={"email": make_user().email, "role": "PME_LECTEUR"},
            ).status_code
        ),
        Permission.FISCAL_YEARS_READ: lambda: (
            client.get(f"{base}/fiscal-years", headers=s.headers).status_code
        ),
        Permission.FISCAL_YEARS_MANAGE: lambda: (
            client.post(
                f"{base}/fiscal-years",
                headers=s.headers,
                json=EXERCICE_SUIVANT,
            ).status_code
        ),
        Permission.ACCOUNTS_READ: lambda: (
            client.get(f"{base}/accounts", headers=s.headers).status_code
        ),
        Permission.ACCOUNTS_MANAGE: lambda: (
            client.post(
                f"{base}/accounts",
                headers=s.headers,
                json={"number": "4011001", "label": "Fournisseur test"},
            ).status_code
        ),
        Permission.TAXES_READ: lambda: (
            client.get(f"{base}/tax-rates", headers=s.headers).status_code
        ),
        Permission.TAXES_MANAGE: lambda: (
            client.post(
                f"{base}/tax-rates",
                headers=s.headers,
                json={
                    "code": "TAXE_TEST",
                    "label": "Test",
                    "kind": "AUTRE",
                    "rate_basis_points": 100,
                    "valid_from": DEBUT,
                },
            ).status_code
        ),
        Permission.AUDIT_READ: lambda: (
            client.get(f"{base}/audit-events", headers=s.headers).status_code
        ),
        Permission.JOURNALS_MANAGE: lambda: (
            client.post(
                f"{base}/journals",
                headers=s.headers,
                json={
                    "code": f"T{uuid.uuid4().hex[:6].upper()}",
                    "label": "Test",
                    "kind": "OPERATIONS_DIVERSES",
                },
            ).status_code
        ),
        Permission.ENTRIES_READ: lambda: (
            client.get(f"{base}/entries", headers=s.headers).status_code
        ),
        Permission.ENTRIES_WRITE: lambda: _create_draft(client, base, s).status_code,
        Permission.FISCAL_YEARS_CLOSE: lambda: _close_probe(client, base, s),
        Permission.LETTERING_MANAGE: lambda: (
            client.post(
                f"{base}/letterings/auto",
                headers=s.headers,
                json={"account_id": account_id(client, base, s.owner, "411")},
            ).status_code
        ),
        Permission.ENTRIES_POST: lambda: (
            client.post(
                f"{base}/entries/{_draft_id_or_random(client, base, s)}/post", headers=s.headers
            ).status_code
        ),
        Permission.TREASURY_READ: lambda: (
            client.get(f"{base}/treasury/accounts", headers=s.headers).status_code
        ),
        Permission.TREASURY_MANAGE: lambda: (
            client.post(
                f"{base}/treasury/accounts",
                headers=s.headers,
                json={
                    "name": f"Banque test {uuid.uuid4().hex[:6]}",
                    "kind": "BANQUE",
                    "gl_account_id": account_id(client, base, s.owner, "521"),
                },
            ).status_code
        ),
        Permission.PARTNERS_READ: lambda: (
            client.get(f"{base}/partners", headers=s.headers).status_code
        ),
        Permission.PARTNERS_MANAGE: lambda: (
            client.post(
                f"{base}/partners",
                headers=s.headers,
                json={"name": f"Tier test {uuid.uuid4().hex[:6]}", "is_client": True},
            ).status_code
        ),
        Permission.SALES_READ: lambda: client.get(f"{base}/sales", headers=s.headers).status_code,
        Permission.SALES_MANAGE: lambda: _sales_manage_probe(client, base, s),
        Permission.SALES_COLLECT: lambda: _sales_collect_probe(client, base, s),
        Permission.PURCHASES_READ: lambda: (
            client.get(f"{base}/purchases", headers=s.headers).status_code
        ),
        Permission.PURCHASES_MANAGE: lambda: _purchases_manage_probe(client, base, s),
        Permission.PURCHASES_APPROVE: lambda: _purchases_approve_probe(client, base, s),
        Permission.PAYROLL_READ: lambda: (
            client.get(f"{base}/payroll/employees", headers=s.headers).status_code
        ),
        Permission.PAYROLL_MANAGE: lambda: (
            client.post(
                f"{base}/payroll/employees",
                headers=s.headers,
                json={
                    "matricule": f"P-{uuid.uuid4().hex[:6]}",
                    "full_name": "Sonde de matrice",
                    "hired_on": DEBUT,
                },
            ).status_code
        ),
        Permission.FUNDING_SHARE: lambda: (
            client.get(f"{base}/funding/links", headers=s.headers).status_code
        ),
    }
    return calls[permission]()


def _enable_payroll(db: Session, admin: UserFixture, company_id: uuid.UUID) -> None:
    """P17 et L1 : modules désactivés par défaut. Actifs ici pour que la sonde mesure la
    seule permission (un module inactif répond aussi 403)."""
    db.get_one(User, admin.id).is_platform_admin = True
    db.commit()
    bind_module_client(db, admin.id, company_id)
    for module in (Module.PAYROLL, Module.FUNDING):
        set_module_override(
            db, company_id, actor_id=admin.id, module=module, enabled=True, expected_revision=0
        )
    db.commit()


def _sales_manage_probe(client: TestClient, base: str, s: Scenario) -> int:
    """Sonde de création d'une facture brouillon. Le tier est créé d'abord via l'API :
    dans la matrice, partners:manage et sales:manage sont accordées aux mêmes rôles,
    donc un 403 sur le tier est bien le 403 attendu pour sales:manage."""
    tier = client.post(
        f"{base}/partners",
        headers=s.headers,
        json={"name": f"Tier vente {uuid.uuid4().hex[:6]}", "is_client": True},
    )
    if tier.status_code != 201:
        return tier.status_code
    return client.post(
        f"{base}/sales",
        headers=s.headers,
        json={
            "doc_kind": "invoice",
            "partner_id": tier.json()["id"],
            "lines": [
                {
                    "label": "Sonde de matrice",
                    "quantity": 1000,
                    "unit_price_ht": 100,
                    "tax_exempt_reason": "Sonde hors champ de la TVA",
                }
            ],
        },
    ).status_code


def _sales_collect_probe(client: TestClient, base: str, s: Scenario) -> int:
    """Sonde d'encaissement : acompte reçu d'un client créé par le propriétaire du
    dossier (le caissier encaisse sans gérer les tiers)."""
    tier = client.post(
        f"{base}/partners",
        headers=s.owner,
        json={"name": f"Client encaissement {uuid.uuid4().hex[:6]}", "is_client": True},
    )
    assert tier.status_code == 201, tier.text
    return client.post(
        f"{base}/payments",
        headers=s.headers,
        json={
            "paid_on": jour_passe("06-15"),
            "method": "CASH",
            "amount": "1000",
            "partner_id": tier.json()["id"],
        },
    ).status_code


def _purchases_manage_probe(client: TestClient, base: str, s: Scenario) -> int:
    """Sonde de création d'une facture fournisseur brouillon. Le tier est créé
    d'abord via l'API : dans la matrice, partners:manage et purchases:manage sont
    accordées aux mêmes rôles, donc un 403 sur le fournisseur est bien le 403
    attendu pour purchases:manage."""
    fournisseur = client.post(
        f"{base}/partners",
        headers=s.headers,
        json={"name": f"Fournisseur sonde {uuid.uuid4().hex[:6]}", "is_supplier": True},
    )
    if fournisseur.status_code != 201:
        return fournisseur.status_code
    return client.post(
        f"{base}/purchases",
        headers=s.headers,
        json={
            "doc_kind": "supplier_invoice",
            "partner_id": fournisseur.json()["id"],
            "lines": [
                {
                    "label": "Sonde de matrice",
                    "quantity": 1000,
                    "unit_price_ht": 100,
                    "tax_exempt_reason": "Sonde hors champ de la TVA",
                }
            ],
        },
    ).status_code


def _purchases_approve_probe(client: TestClient, base: str, s: Scenario) -> int:
    """Sonde d'approbation d'un bon de commande soumis. Le rôle sondé prépare
    lui-même le bon (fournisseur, brouillon, soumission) quand il en a le droit ;
    sinon le propriétaire du dossier le prépare. La permission est contrôlée avant
    toute lecture : un rôle non habilité reçoit 403. Un rôle habilité qui a préparé
    le bon en est le seul approbateur dans son dossier de test : l'auto-validation
    tracée est alors permise (séparation des tâches)."""
    order_id = str(uuid.uuid4())
    fournisseur = client.post(
        f"{base}/partners",
        headers=s.headers,
        json={"name": f"Fournisseur BC {uuid.uuid4().hex[:6]}", "is_supplier": True},
    )
    # Rôle sans création (approbateur pur, séparation des tâches, ou rôle non habilité) :
    # le bon est préparé par le propriétaire du dossier, puis approuvé par le rôle sondé.
    preparer = s.headers
    if fournisseur.status_code != 201:
        preparer = s.owner
        fournisseur = client.post(
            f"{base}/partners",
            headers=preparer,
            json={"name": f"Fournisseur BC {uuid.uuid4().hex[:6]}", "is_supplier": True},
        )
    if fournisseur.status_code == 201:
        created = client.post(
            f"{base}/purchase-orders",
            headers=preparer,
            json={
                "partner_id": fournisseur.json()["id"],
                "order_date": jour_passe("06-15"),
                "lines": [
                    {
                        "label": "Sonde de matrice",
                        "quantity": 1000,
                        "unit_price_ht": "100",
                        "tax_exempt_reason": "Sonde hors champ de la TVA",
                    }
                ],
            },
        )
        if created.status_code == 201:
            submitted = client.post(
                f"{base}/purchase-orders/{created.json()['id']}/submit", headers=preparer
            )
            if submitted.status_code == 200:
                order_id = created.json()["id"]
    return client.post(
        f"{base}/purchase-orders/{order_id}/approve", headers=s.headers, json={}
    ).status_code


def _close_probe(client: TestClient, base: str, s: Scenario) -> int:
    """Clôture d'un exercice vide (dans cinq ans) dont le suivant existe."""
    for year in (ANNEE + 5, ANNEE + 6):
        client.post(
            f"{base}/fiscal-years",
            headers=s.headers,
            json={"start_date": f"{year}-01-01", "end_date": f"{year}-12-31"},
        )
    years = client.get(f"{base}/fiscal-years", headers=s.owner).json()
    target = next(
        (y["id"] for y in years if y["start_date"] == f"{ANNEE + 5}-01-01"), years[0]["id"]
    )
    return client.post(f"{base}/fiscal-years/{target}/closing", headers=s.headers).status_code


def _create_draft(client: TestClient, base: str, s: Scenario) -> Any:
    body = entry_body(
        client,
        base,
        s.owner,
        [("571", 1000, 0), ("701", 0, 1000)],
        entry_date=jour_passe("03-15"),
    )
    return client.post(f"{base}/entries", headers=s.headers, json=body)


def _draft_id_or_random(client: TestClient, base: str, s: Scenario) -> str:
    created = _create_draft(client, base, s)
    return str(created.json()["id"]) if created.status_code == 201 else str(uuid.uuid4())


TENANT_ROLES = [*COMPANY_ROLES, Role.CABINET_ADMIN, Role.CABINET_COLLABORATEUR]


@pytest.mark.parametrize("role", TENANT_ROLES)
def test_matrice_des_permissions(
    role: Role, client: TestClient, make_user: MakeUser, make_company: MakeCompany, db: Session
) -> None:
    scenario = _scenario(role, client, make_user, make_company)
    _enable_payroll(db, make_user(), scenario.company_id)
    mismatches = []
    for permission in Permission:
        status_code = _probe(permission, client, scenario, make_user)
        allowed = permission in ROLE_PERMISSIONS[role]
        if (status_code < 300) != allowed or (not allowed and status_code != 403):
            mismatches.append(
                f"{permission.value}: attendu {'autorisé' if allowed else '403'}, "
                f"obtenu {status_code}"
            )
    assert mismatches == [], f"{role.value} : {mismatches}"


@pytest.mark.parametrize("role", [Role.SUPER_ADMIN, Role.PARTENAIRE_FINANCIER])
def test_roles_sans_acces_aux_dossiers(role: Role) -> None:
    assert ROLE_PERMISSIONS[role] == frozenset()


def test_super_admin_ne_voit_pas_les_dossiers(
    client: TestClient, make_user: MakeUser, make_company: MakeCompany, db: object
) -> None:
    from kora.db.session import get_sessionmaker  # noqa: PLC0415
    from kora.models.identity import User  # noqa: PLC0415

    company = make_company()
    admin = make_user()
    with get_sessionmaker()() as session:
        user = session.get(User, admin.id)
        assert user is not None
        user.is_platform_admin = True
        session.commit()
    response = client.get(f"/api/v1/companies/{company.id}", headers=admin.headers(client))
    assert response.status_code == 404


def test_collaborateur_non_affecte_n_a_pas_acces(
    client: TestClient, make_user: MakeUser, make_company: MakeCompany
) -> None:
    admin = make_user()
    headers = admin.headers(client)
    firm = client.post("/api/v1/firms", headers=headers, json={"name": "Cabinet"}).json()
    company = make_company(owner=admin, firm_id=firm["id"])
    collaborator = make_user()
    client.post(
        f"/api/v1/firms/{firm['id']}/members",
        headers=headers,
        json={"email": collaborator.email, "role": "CABINET_COLLABORATEUR"},
    )
    response = client.get(f"/api/v1/companies/{company.id}", headers=collaborator.headers(client))
    assert response.status_code == 404


def test_documentation_des_permissions_a_jour() -> None:
    documented = (REPO_ROOT / "docs" / "PERMISSIONS.md").read_text(encoding="utf-8")
    assert documented == render_markdown(), "Lancer `make permissions-doc` et committer."


def test_affectation_refuse_membre_et_dossier_d_un_autre_cabinet(
    client: TestClient, make_user: MakeUser, make_company: MakeCompany
) -> None:
    """CAB-2 : une affectation ne peut traverser aucune frontière de cabinet."""
    admin_a, admin_b = make_user(), make_user()
    headers_a, headers_b = admin_a.headers(client), admin_b.headers(client)
    firm_a_response = client.post(
        "/api/v1/firms", headers=headers_a, json={"name": "Cabinet Alpha"}
    )
    firm_b_response = client.post("/api/v1/firms", headers=headers_b, json={"name": "Cabinet Bêta"})
    assert firm_a_response.status_code == firm_b_response.status_code == 201
    firm_a, firm_b = firm_a_response.json(), firm_b_response.json()
    company_a = make_company(owner=admin_a, firm_id=firm_a["id"])
    company_b = make_company(owner=admin_b, firm_id=firm_b["id"])

    member_a, member_b = make_user(), make_user()
    joined_a = client.post(
        f"/api/v1/firms/{firm_a['id']}/members",
        headers=headers_a,
        json={"email": member_a.email, "role": "CABINET_COLLABORATEUR"},
    )
    joined_b = client.post(
        f"/api/v1/firms/{firm_b['id']}/members",
        headers=headers_b,
        json={"email": member_b.email, "role": "CABINET_COLLABORATEUR"},
    )
    assert joined_a.status_code == joined_b.status_code == 201

    target = f"/api/v1/firms/{firm_a['id']}/assignments"
    # Le collaborateur appartient à un autre cabinet, même si le dossier est local.
    foreign_member = client.post(
        target,
        headers=headers_a,
        json={
            "firm_membership_id": joined_b.json()["id"],
            "company_id": str(company_a.id),
        },
    )
    assert foreign_member.status_code == 404
    # Le collaborateur est local, mais le dossier appartient à l'autre cabinet.
    foreign_company = client.post(
        target,
        headers=headers_a,
        json={
            "firm_membership_id": joined_a.json()["id"],
            "company_id": str(company_b.id),
        },
    )
    assert foreign_company.status_code == 404
    # Un administrateur étranger ne peut pas affecter dans ce cabinet.
    foreign_admin = client.post(
        target,
        headers=headers_b,
        json={
            "firm_membership_id": joined_a.json()["id"],
            "company_id": str(company_a.id),
        },
    )
    assert foreign_admin.status_code == 404

    # Les refus ne modifient pas le droit du collaborateur local.
    denied = client.get(f"/api/v1/companies/{company_a.id}", headers=member_a.headers(client))
    assert denied.status_code == 404
    approved = client.post(
        target,
        headers=headers_a,
        json={
            "firm_membership_id": joined_a.json()["id"],
            "company_id": str(company_a.id),
        },
    )
    assert approved.status_code == 201, approved.text
    accessible = client.get(f"/api/v1/companies/{company_a.id}", headers=member_a.headers(client))
    assert accessible.status_code == 200
    # Une affectation correcte ne donne jamais accès au dossier de B.
    cross_tenant = client.get(f"/api/v1/companies/{company_b.id}", headers=member_a.headers(client))
    assert cross_tenant.status_code == 404
