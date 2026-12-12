"""Assistant de migration de bout en bout par l'API : dépôt, simulation, brouillons,
annulation, profils, isolation et rejeu."""

import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from kora.db.tenant import bind_tenant
from kora.models.audit import AuditEvent
from kora.models.identity import CompanyMembership
from kora.models.imports import ImportBatch, ImportMappingRun, ImportProfile
from kora.models.ledger import EntryStatus, Journal, JournalEntry, JournalLine
from kora.storage import objects
from kora.tenancy.roles import Role
from tests.conftest import CompanyFixture, UserFixture
from tests.test_import_source import _excel_date, _xlsx

MakeCompany = Callable[..., CompanyFixture]
MakeUser = Callable[..., UserFixture]

ENTETES = ["Code jnl", "N° pièce", "Date pièce", "Compte gén.", "Intitulé", "Débit", "Crédit"]
JOURNAL = (
    "Journal des ventes - mars\n\n" + ";".join(ENTETES) + "\n"
    "VTE;F-1;15/03/2026;57100000;Encaissement comptoir;1 180 000,00;\n"
    "VTE;F-1;15/03/2026;701;Riz local;;1 180 000,00\n"
    "VTE;F-2;20/03/2026;411DIALLO;Facture Diallo;500 000,00;\n"
    "VTE;F-2;20/03/2026;701;Facture Diallo;;500 000,00\n"
).encode("cp1252")
CHAMPS = ["journal", "entry", "date", "account", "label", "debit", "credit"]


@pytest.fixture
def storage(monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    blobs: dict[str, bytes] = {}

    def put(key: str, sealed: objects.SealedObject) -> None:
        assert key not in blobs
        blobs[key] = sealed.blob

    monkeypatch.setattr(objects, "put", put)
    monkeypatch.setattr(objects, "get", lambda key, *, max_bytes=None: blobs[key])
    monkeypatch.setattr(objects, "delete", lambda key: blobs.pop(key, None))
    return blobs


class Assistant:
    """Client de l'assistant pour un dossier."""

    def __init__(self, client: TestClient, company: CompanyFixture) -> None:
        self.client = client
        self.company = company
        self.racine = f"/api/v1/companies/{company.id}/accounting-import-assistant"
        self.imports = f"/api/v1/companies/{company.id}/accounting-imports"

    def post(self, url: str, body: Any = None, **options: Any) -> Any:
        return self.client.post(url, headers=self.company.headers, json=body, **options)

    def deposer(self, contenu: bytes = JOURNAL, file_format: str = "csv") -> str:
        reponse = self.client.post(
            f"{self.racine}/sources",
            params={"file_format": file_format},
            headers=self.company.headers,
            content=contenu,
        )
        assert reponse.status_code == 200, reponse.text
        return str(reponse.json()["id"])

    def simuler(self, source: str, config: dict[str, Any], **corps: Any) -> Any:
        reponse = self.post(
            f"{self.racine}/sources/{source}/simulation", {"config": config, **corps}
        )
        assert reponse.status_code == 200, reponse.text
        return reponse.json()

    def preparer(self, source: str, config: dict[str, Any], **corps: Any) -> Any:
        return self.post(f"{self.racine}/sources/{source}/mapping", {"config": config, **corps})

    def confirmer(self, batch: str) -> Any:
        return self.post(f"{self.imports}/{batch}/confirm")


@pytest.fixture
def assistant(
    client: TestClient, make_company: MakeCompany, storage: dict[str, bytes]
) -> Assistant:
    return Assistant(client, make_company())


def _config(**champs: Any) -> dict[str, Any]:
    return {
        "kind": "journal",
        "read": {"encoding": "cp1252", "delimiter": ";", "header_row": 3},
        "columns": {champ: {"index": n, "header": ENTETES[n]} for n, champ in enumerate(CHAMPS)},
        "date_format": "DD/MM/YYYY",
        "amount_mode": "debit_credit",
        "decimal_separator": ",",
        "thousands_separator": "space",
        "accounts": {"57100000": "571", "411DIALLO": "411"},
        "journals": {"VTE": "VT"},
        **champs,
    }


def _compter(db: Session, company: CompanyFixture, modele: Any) -> int:
    bind_tenant(db, company.id)
    return int(db.scalar(select(func.count()).select_from(modele)) or 0)


def test_parcours_complet_fichier_quelconque_vers_brouillons(
    db: Session, assistant: Assistant, storage: dict[str, bytes]
) -> None:
    company = assistant.company
    source = assistant.deposer()
    lecture = assistant.post(
        f"{assistant.racine}/sources/{source}/inspection", {"kind": "journal"}
    ).json()
    assert (lecture["encoding"], lecture["encoding_certain"]) == ("cp1252", False)
    assert (lecture["delimiter"], lecture["header_row"], lecture["rows"]) == (";", 3, 4)
    # « Compte gén. » et « Intitulé » : seul ce qui est reconnu exactement est proposé.
    assert lecture["proposed_columns"] == {
        "journal": 0,
        "entry": 1,
        "date": 2,
        "label": 4,
        "debit": 5,
        "credit": 6,
    }
    assert lecture["columns"][2]["date_formats"] == ["DD/MM/YYYY"]
    assert lecture["columns"][5]["amount_formats"] == [
        {"decimal_separator": ",", "thousands_separator": "space"}
    ]

    brut = assistant.simuler(source, _config(accounts={}, journals={}))
    assert not brut["ready"]
    assert brut["unresolved"] == 3
    assert {m["source"]: m["suggestion"] for m in brut["accounts"] if not m["target"]} == {
        "411DIALLO": "411",
        "57100000": "571",
    }

    simulation = assistant.simuler(source, _config())
    assert simulation["ready"], simulation
    assert simulation["entries"] == 2
    for champ in ("source_debit", "source_credit", "target_debit", "target_credit"):
        assert simulation[champ] == "1680000"
    assert (simulation["gap_debit"], simulation["imbalance"]) == ("0", "0")
    assert _compter(db, company, JournalEntry) == 0

    reponse = assistant.preparer(source, _config())
    assert reponse.status_code == 200, reponse.text
    batch = reponse.json()["id"]
    # Le fichier d'origine a quitté le stockage ; sa trace porte son empreinte.
    assert list(storage) == [f"imports/{company.id}/{batch}"]
    precontrole = assistant.post(f"{assistant.imports}/{batch}/precheck").json()
    assert precontrole["valid"]
    assert _compter(db, company, JournalEntry) == 0

    confirmation = assistant.confirmer(batch)
    assert confirmation.status_code == 200, confirmation.text
    assert confirmation.json()["debit"] == "1680000"
    db.rollback()
    bind_tenant(db, company.id)
    ecritures = db.scalars(select(JournalEntry).order_by(JournalEntry.entry_date)).all()
    assert [(e.status, e.number, e.reference) for e in ecritures] == [
        (EntryStatus.DRAFT, None, "F-1"),
        (EntryStatus.DRAFT, None, "F-2"),
    ]
    libelles = db.scalars(
        select(JournalLine.label)
        .where(JournalLine.entry_id == ecritures[0].id)
        .order_by(JournalLine.line_no)
    ).all()
    assert list(libelles) == ["Encaissement comptoir", "Riz local"]

    traces = assistant.client.get(f"{assistant.racine}/runs", headers=company.headers).json()
    assert len(traces) == 1
    assert traces[0]["confirmed_at"] is not None
    assert traces[0]["cancelled_at"] is None
    audit = db.execute(select(AuditEvent).where(AuditEvent.action == "import.mapped")).scalar_one()
    assert audit.payload["fichier_source_sha256"] == traces[0]["source_sha256"]


def test_rejeu_et_doublon_du_meme_fichier(db: Session, assistant: Assistant) -> None:
    source = assistant.deposer()
    assert assistant.deposer() == source  # même fichier, même dépôt
    batch = assistant.preparer(source, _config()).json()["id"]
    # Réponse perdue : le même envoi rend le même batch, d'autres réglages sont refusés.
    assert assistant.preparer(source, _config()).json()["id"] == batch
    assert (
        assistant.preparer(source, _config(fixed_journal=None, ignore_zero_rows=True)).status_code
        == 409
    )
    assert _compter(db, assistant.company, ImportMappingRun) == 1
    assert assistant.confirmer(batch).status_code == 200
    assert assistant.confirmer(batch).status_code == 409

    # Le même fichier revient plus tard : signalé, puis refusé à l'identique.
    encore = assistant.deposer()
    assert encore != source
    simulation = assistant.simuler(encore, _config())
    assert simulation["ready"]
    assert len(simulation["previous_imports"]) == 1
    assert [w["code"] for w in simulation["warnings"]] == ["probable_existing_entry"] * 2
    sans_accord = assistant.preparer(encore, _config())
    assert sans_accord.status_code == 409
    assert "doublons" in sans_accord.json()["detail"]
    identique = assistant.preparer(encore, _config(), acknowledge_warnings=True)
    assert identique.status_code == 409
    assert _compter(db, assistant.company, JournalEntry) == 2


def test_deux_envois_simultanes_un_seul_depot(db: Session, assistant: Assistant) -> None:
    source = assistant.deposer()
    with ThreadPoolExecutor(2) as pool:
        reponses = list(pool.map(lambda _: assistant.preparer(source, _config()), range(2)))
    assert {r.status_code for r in reponses} <= {200, 404}
    assert any(r.status_code == 200 for r in reponses)
    assert _compter(db, assistant.company, ImportMappingRun) == 1
    assert _compter(db, assistant.company, ImportBatch) == 1


def test_annulation_supprime_les_brouillons_et_garde_la_trace(
    db: Session, assistant: Assistant, storage: dict[str, bytes]
) -> None:
    batch = assistant.preparer(assistant.deposer(), _config()).json()["id"]
    assert assistant.confirmer(batch).status_code == 200
    annulation = assistant.post(f"{assistant.imports}/{batch}/cancel")
    assert annulation.status_code == 200, annulation.text
    assert annulation.json()["entries_removed"] == 2
    assert _compter(db, assistant.company, JournalEntry) == 0
    assert storage == {}
    trace = assistant.client.get(
        f"{assistant.racine}/runs", headers=assistant.company.headers
    ).json()[0]
    assert trace["cancelled_at"] is not None
    # Une migration annulée n'est plus un doublon : la reprise repart proprement.
    reprise = assistant.deposer()
    assert assistant.simuler(reprise, _config())["previous_imports"] == []
    assert assistant.preparer(reprise, _config()).status_code == 200


def test_fichier_source_jamais_confirmable_directement(assistant: Assistant) -> None:
    source = assistant.deposer()
    assert assistant.post(f"{assistant.imports}/{source}/precheck").status_code == 422
    assert assistant.confirmer(source).status_code == 422
    # Le format interne n'est pas ouvert au dépôt direct.
    for interne in ("mapped", "raw-csv"):
        reponse = assistant.client.post(
            assistant.imports,
            params={"file_format": interne, "source_currency": "GNF"},
            headers=assistant.company.headers,
            content=b"x",
        )
        assert reponse.status_code == 422
    # Abandon : le circuit d'annulation existant libère le dépôt.
    assert assistant.post(f"{assistant.imports}/{source}/cancel").status_code == 200
    assert (
        assistant.post(
            f"{assistant.racine}/sources/{source}/inspection", {"kind": "journal"}
        ).status_code
        == 404
    )


def test_simulation_en_anomalie_ne_depose_rien(db: Session, assistant: Assistant) -> None:
    contenu = JOURNAL.replace(b"1 180 000,00;\n", b"1 180 000,50;\n")
    source = assistant.deposer(contenu)
    simulation = assistant.simuler(source, _config())
    assert not simulation["ready"]
    assert simulation["issues"] == [{"row": 4, "code": "fractional_amount"}]
    assert "Encaissement" not in str(simulation)
    reponse = assistant.preparer(source, _config())
    assert reponse.status_code == 422
    assert reponse.json()["errors"] == ["ligne 4 : fractional_amount"]
    assert _compter(db, assistant.company, ImportMappingRun) == 0


def test_ecritures_desequilibrees_avec_ecart(assistant: Assistant) -> None:
    source = assistant.deposer(JOURNAL.replace(b";;500 000,00\n", b";;400 000,00\n"))
    simulation = assistant.simuler(source, _config())
    assert simulation["unbalanced_entries"] == [{"row": 6, "difference": "100000"}]
    assert simulation["imbalance"] == "100000"
    assert [i["code"] for i in simulation["issues"]] == ["unbalanced_entry"]


# --- Balance d'ouverture

BALANCE = "Compte;Intitulé;Solde débiteur;Solde créditeur\n101;Capital;;1000000\n571;Caisse;{};\n"


def _balance_config(**champs: Any) -> dict[str, Any]:
    entetes = ["Compte", "Intitulé", "Solde débiteur", "Solde créditeur"]
    return {
        "kind": "opening_balance",
        "read": {"encoding": "utf-8", "delimiter": ";", "header_row": 1},
        "columns": {
            champ: {"index": n, "header": entetes[n]}
            for n, champ in enumerate(["account", "label", "debit", "credit"])
        },
        "amount_mode": "debit_credit",
        "decimal_separator": "none",
        "thousands_separator": "none",
        **champs,
    }


def _ouverture(assistant: Assistant, journal: str = "AN") -> dict[str, str]:
    exercices = assistant.client.get(
        f"/api/v1/companies/{assistant.company.id}/fiscal-years",
        headers=assistant.company.headers,
    ).json()
    return {
        "fiscal_year_id": exercices[0]["id"],
        "journal": journal,
        "label": "Balance d'ouverture 2026",
    }


def test_balance_d_ouverture_en_un_brouillon_validable(db: Session, assistant: Assistant) -> None:
    source = assistant.deposer(BALANCE.format(1000000).encode())
    ouverture = _ouverture(assistant)
    simulation = assistant.simuler(source, _balance_config(), opening=ouverture)
    assert simulation["ready"], simulation
    batch = assistant.preparer(source, _balance_config(), opening=ouverture).json()["id"]
    assert assistant.confirmer(batch).status_code == 200
    bind_tenant(db, assistant.company.id)
    ecriture, journal = db.execute(
        select(JournalEntry, Journal).join(Journal, Journal.id == JournalEntry.journal_id)
    ).one()
    assert (journal.code, ecriture.entry_date.isoformat(), ecriture.status) == (
        "AN",
        "2026-01-01",
        EntryStatus.DRAFT,
    )
    # Les règles d'à-nouveaux existantes acceptent la validation, faite par l'utilisateur.
    validation = assistant.post(
        f"/api/v1/companies/{assistant.company.id}/entries/{ecriture.id}/post"
    )
    assert validation.status_code == 200, validation.text

    # Une seconde balance est signalée tant que la première n'est pas contre-passée.
    autre = assistant.deposer(BALANCE.format(1000000).encode() + b"\n")
    simulation = assistant.simuler(autre, _balance_config(), opening=ouverture)
    assert "opening_entry_exists" in [w["code"] for w in simulation["warnings"]]


def test_balance_desequilibree_refusee_avec_l_ecart_exact(assistant: Assistant) -> None:
    source = assistant.deposer(BALANCE.format(999999).encode())
    ouverture = _ouverture(assistant)
    simulation = assistant.simuler(source, _balance_config(), opening=ouverture)
    assert not simulation["ready"]
    assert simulation["imbalance"] == "-1"
    reponse = assistant.preparer(source, _balance_config(), opening=ouverture)
    assert reponse.status_code == 422
    assert "écart -1 GNF" in reponse.json()["detail"]


def test_balance_exige_un_journal_d_a_nouveaux(assistant: Assistant) -> None:
    source = assistant.deposer(BALANCE.format(1000000).encode())
    url = f"{assistant.racine}/sources/{source}/simulation"
    for ouverture in (None, _ouverture(assistant, "OD")):
        reponse = assistant.post(url, {"config": _balance_config(), "opening": ouverture})
        assert reponse.status_code == 422
    inconnu = _ouverture(assistant) | {"fiscal_year_id": str(uuid.uuid4())}
    reponse = assistant.post(url, {"config": _balance_config(), "opening": inconnu})
    assert reponse.status_code == 404


def test_journal_d_a_nouveaux_mal_date_signale(assistant: Assistant) -> None:
    source = assistant.deposer()
    simulation = assistant.simuler(source, _config(journals={"VTE": "AN"}))
    assert [w["code"] for w in simulation["warnings"]] == ["opening_journal_date"] * 2


# --- Profils


def test_profils_versionnes_et_audites(db: Session, assistant: Assistant) -> None:
    company = assistant.company
    url = f"{assistant.racine}/profiles"
    cree = assistant.post(url, {"name": " Ancien logiciel ", "config": _config()})
    assert cree.status_code == 201, cree.text
    profil = cree.json()
    assert (profil["name"], profil["version"]) == ("Ancien logiciel", 1)
    assert profil["config"]["accounts"]["57100000"] == "571"
    assert assistant.post(url, {"name": "Ancien logiciel", "config": _config()}).status_code == 409

    modifie = assistant.client.put(
        f"{url}/{profil['id']}",
        headers=company.headers,
        json={"name": "Ancien", "config": _config(ignore_zero_rows=True), "expected_version": 1},
    )
    assert modifie.status_code == 200, modifie.text
    assert modifie.json()["version"] == 2
    perime = assistant.client.put(
        f"{url}/{profil['id']}",
        headers=company.headers,
        json={"name": "Ancien", "config": _config(), "expected_version": 1},
    )
    assert perime.status_code == 409

    corps = {"profile_id": profil["id"]}
    assert assistant.preparer(assistant.deposer(), _config(), **corps).status_code == 200
    supprime = assistant.client.delete(f"{url}/{profil['id']}", headers=company.headers)
    assert supprime.status_code == 204
    assert assistant.client.get(url, headers=company.headers).json() == []
    bind_tenant(db, company.id)
    trace = db.scalars(select(ImportMappingRun)).one()
    assert (str(trace.profile_id), trace.profile_version) == (profil["id"], 2)
    assert trace.config["mapping"]["journals"] == {"VTE": "VT"}
    actions = db.scalars(
        select(AuditEvent.action)
        .where(AuditEvent.entity_type == "accounting_import_profile")
        .order_by(AuditEvent.id)
    ).all()
    assert sorted(actions) == [
        "import_profile.created",
        "import_profile.deleted",
        "import_profile.updated",
    ]


# --- Droits et isolation


def test_lecteur_refuse_partout(
    db: Session, client: TestClient, assistant: Assistant, make_user: MakeUser
) -> None:
    source = assistant.deposer()
    lecteur = make_user()
    db.add(
        CompanyMembership(
            company_id=assistant.company.id, user_id=lecteur.id, role=Role.PME_LECTEUR
        )
    )
    db.commit()
    entetes = lecteur.headers(client)
    for methode, chemin, corps in (
        ("POST", "/sources?file_format=csv", None),
        ("POST", f"/sources/{source}/inspection", {"kind": "journal"}),
        ("POST", f"/sources/{source}/simulation", {"config": _config()}),
        ("POST", f"/sources/{source}/mapping", {"config": _config()}),
        ("GET", "/runs", None),
        ("GET", "/profiles", None),
        ("POST", "/profiles", {"name": "x", "config": _config()}),
    ):
        reponse = client.request(methode, assistant.racine + chemin, headers=entetes, json=corps)
        assert reponse.status_code == 403, f"{methode} {chemin}"


def test_isolation_entre_dossiers(
    db: Session, client: TestClient, assistant: Assistant, make_company: MakeCompany
) -> None:
    source = assistant.deposer()
    profil = assistant.post(
        f"{assistant.racine}/profiles", {"name": "Privé", "config": _config()}
    ).json()["id"]
    autre = Assistant(client, make_company())
    # Identifiants d'un autre dossier, via son propre dossier.
    assert (
        autre.post(f"{autre.racine}/sources/{source}/simulation", {"config": _config()}).status_code
        == 404
    )
    assert autre.preparer(source, _config()).status_code == 404
    assert (
        client.delete(
            f"{autre.racine}/profiles/{profil}", headers=autre.company.headers
        ).status_code
        == 404
    )
    sien = autre.deposer()
    assert autre.preparer(sien, _config(), profile_id=profil).status_code == 404
    # RLS : sans filtre applicatif, rien ne fuit non plus.
    assert _compter(db, autre.company, ImportProfile) == 0
    assert _compter(db, assistant.company, ImportProfile) == 1


def test_trace_non_falsifiable_par_le_role_applicatif(db: Session, assistant: Assistant) -> None:
    assert assistant.preparer(assistant.deposer(), _config()).status_code == 200
    for requete in (
        text("UPDATE accounting_import_mapping_runs SET source_sha256 = repeat('0', 64)"),
        text("DELETE FROM accounting_import_mapping_runs"),
    ):
        bind_tenant(db, assistant.company.id)
        with pytest.raises(ProgrammingError, match="permission denied"):
            db.execute(requete)
        db.rollback()


def test_classeur_xlsx_de_bout_en_bout(assistant: Assistant) -> None:
    contenu = _xlsx(
        [*ENTETES],
        ["VTE", 1, _excel_date(2026, 3, 15), 57100000, "Vente", 1500000, None],
        ["VTE", 1, _excel_date(2026, 3, 15), 701, "Vente", None, 1500000],
    )
    source = assistant.deposer(contenu, "xlsx")
    config = _config(read={"header_row": 1})
    simulation = assistant.simuler(source, config)
    assert simulation["ready"], simulation
    batch = assistant.preparer(source, config).json()["id"]
    assert assistant.confirmer(batch).json()["entries"] == 1


def test_base_refuse_un_profil_hors_contexte(owner_engine: Engine) -> None:
    with owner_engine.connect() as connection:
        forcee = connection.execute(
            text(
                "SELECT count(*) FROM pg_class WHERE relrowsecurity AND relforcerowsecurity "
                "AND relname IN ('accounting_import_profiles', 'accounting_import_mapping_runs')"
            )
        ).scalar_one()
    assert forcee == 2
