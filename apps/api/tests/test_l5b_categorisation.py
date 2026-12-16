"""L5b : suggestion du compte de contrepartie d'un mouvement de trésorerie.

La proposition vient des mouvements passés du dossier (choix déjà faits à la main),
sans modèle de langage ; elle est expliquée et jamais appliquée. Les tests vérifient
le pliage des libellés, le classement, le sens (entrée / sortie), l'exclusion des
comptes inutilisables, l'isolation et l'absence d'écriture.
"""

from collections.abc import Callable

from fastapi.testclient import TestClient

from kora.treasury.suggestions import similarity, tokens
from tests.conftest import CompanyFixture
from tests.ledger_helpers import account_id as gl_account_id_of
from tests.test_treasury import Treasury, _banque_body

MakeCompany = Callable[..., CompanyFixture]


def test_libelles_plies_sans_accents_ni_nombres_ni_mots_outils() -> None:
    assert tokens("Facture ÉLECTRICITÉ EDG n° 2026-03 pour le siège") == frozenset(
        {"facture", "electricite", "edg", "siege"}
    )
    assert tokens("12 / 03") == frozenset()
    assert similarity(tokens("Loyer bureau mars"), tokens("Loyer bureau avril")) == 50
    assert similarity(tokens("Loyer bureau"), tokens("loyer BUREAU")) == 100
    assert similarity(frozenset(), frozenset()) == 0


class _Dossier:
    def __init__(self, client: TestClient, company: CompanyFixture) -> None:
        self.client = client
        self.company = company
        self.treasury = Treasury(client, company)
        self.base = f"/api/v1/companies/{company.id}"
        self.bank = self.treasury.create_account(_banque_body(client, company)).json()["id"]

    def gl(self, number: str) -> str:
        return gl_account_id_of(self.client, self.base, self.company.headers, number)

    def move(self, kind: str, label: str, counterpart: str, day: str = "2026-03-10") -> None:
        response = self.treasury.movement(
            self.bank,
            {
                "kind": kind,
                "amount": "100000",
                "movement_date": day,
                "label": label,
                "counterpart_account_id": self.gl(counterpart),
            },
        )
        assert response.status_code == 201, response.text

    def suggest(self, label: str, kind: str, headers: dict[str, str] | None = None) -> dict:  # type: ignore[type-arg]
        response = self.client.get(
            f"{self.base}/treasury/counterpart-suggestions",
            headers=headers or self.company.headers,
            params={"label": label, "kind": kind},
        )
        assert response.status_code == 200, response.text
        return response.json()  # type: ignore[no-any-return]


def test_propose_le_compte_des_mouvements_semblables_avec_explication(
    client: TestClient, make_company: MakeCompany
) -> None:
    d = _Dossier(client, make_company())
    d.move("RETRAIT", "Loyer bureau janvier", "622", "2026-01-05")
    d.move("RETRAIT", "Loyer bureau février", "622", "2026-02-05")
    d.move("RETRAIT", "Loyer bureau mars", "658", "2026-03-05")
    d.move("RETRAIT", "Règlement fournisseur Sotelgui", "401", "2026-03-06")

    result = d.suggest("LOYER Bureau avril", "RETRAIT")
    assert result["min_similarity"] == 50
    assert [(s["account_number"], s["uses"]) for s in result["items"]] == [("622", 2), ("658", 1)]
    first = result["items"][0]
    assert first["account_label"] == "Locations et charges locatives"
    assert first["similarity"] == 50
    # Exemple le plus récent à ressemblance égale.
    assert first["example_label"] == "Loyer bureau février"
    assert first["example_date"] == "2026-02-05"


def test_le_sens_du_mouvement_est_respecte(client: TestClient, make_company: MakeCompany) -> None:
    d = _Dossier(client, make_company())
    d.move("DEPOT", "Versement espèces ventes boutique", "701")
    d.move("FRAIS", "Frais tenue de compte", "631")

    # Un retrait ne reprend pas la contrepartie d'une entrée de fonds…
    assert d.suggest("Versement espèces ventes boutique", "RETRAIT")["items"] == []
    entree = d.suggest("versement especes ventes", "DEPOT")["items"]
    assert [s["account_number"] for s in entree] == ["701"]
    # …et les frais partagent l'historique des sorties.
    assert [s["account_number"] for s in d.suggest("Frais tenue compte", "RETRAIT")["items"]] == [
        "631"
    ]


def test_aucune_proposition_sans_ressemblance_suffisante(
    client: TestClient, make_company: MakeCompany
) -> None:
    d = _Dossier(client, make_company())
    d.move("RETRAIT", "Loyer bureau janvier 2026", "622")
    assert d.suggest("Achat carburant", "RETRAIT")["items"] == []
    # Un libellé sans mot significatif ne propose rien.
    assert d.suggest("12/03", "RETRAIT")["items"] == []


def test_compte_desactive_ecarte_et_rien_n_est_ecrit(
    client: TestClient, make_company: MakeCompany
) -> None:
    d = _Dossier(client, make_company())
    d.move("RETRAIT", "Loyer bureau janvier", "622")
    before = client.get(f"{d.base}/treasury/accounts/{d.bank}/movements", headers=d.company.headers)
    assert d.suggest("Loyer bureau", "RETRAIT")["items"][0]["account_number"] == "622"

    disabled = client.patch(
        f"{d.base}/accounts/{d.gl('622')}", headers=d.company.headers, json={"is_active": False}
    )
    assert disabled.status_code == 200, disabled.text
    assert d.suggest("Loyer bureau", "RETRAIT")["items"] == []
    after = client.get(f"{d.base}/treasury/accounts/{d.bank}/movements", headers=d.company.headers)
    assert after.json()["total"] == before.json()["total"] == 1


def test_historique_d_un_autre_dossier_invisible_et_lecture_autorisee(
    client: TestClient, make_company: MakeCompany, make_user: Callable[..., object]
) -> None:
    mine = _Dossier(client, make_company())
    other = _Dossier(client, make_company())
    other.move("RETRAIT", "Loyer bureau janvier", "622")
    assert mine.suggest("Loyer bureau", "RETRAIT")["items"] == []

    lecteur = make_user()
    added = client.post(
        f"{other.base}/members",
        headers=other.company.headers,
        json={"email": lecteur.email, "role": "PME_LECTEUR"},  # type: ignore[attr-defined]
    )
    assert added.status_code == 201, added.text
    headers = lecteur.headers(client)  # type: ignore[attr-defined]
    items = other.suggest("Loyer bureau", "RETRAIT", headers=headers)["items"]
    assert [s["account_number"] for s in items] == ["622"]


def test_parametres_controles(client: TestClient, make_company: MakeCompany) -> None:
    company = make_company()
    url = f"/api/v1/companies/{company.id}/treasury/counterpart-suggestions"
    assert client.get(url, headers=company.headers, params={"label": "x"}).status_code == 422
    assert (
        client.get(
            url, headers=company.headers, params={"label": "Loyer", "kind": "VIREMENT_INTERNE"}
        ).status_code
        == 422
    )
    assert (
        client.get(url, headers=company.headers, params={"label": "", "kind": "DEPOT"}).status_code
        == 422
    )
