"""Assistant IA 7A — client de la passerelle IA DSIG et suggestions (sans base).

Le client est éprouvé contre un vrai serveur HTTP local (bibliothèque standard),
pas contre un double du transport : en-têtes, corps multipart et codes d'erreur
sont ceux qui passeront sur le réseau.
"""

import ast
import json
import logging
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from kora.ai import gateway, suggestions

KEY = "kora-test-cle-passerelle-" + "k" * 32
PDF = b"%PDF-1.7\nfacture confidentielle\n%%EOF\n"


class _Recorded:
    def __init__(self) -> None:
        self.requests: list[tuple[dict[str, str], bytes]] = []
        self.reply: tuple[int, dict[str, Any] | bytes] = (200, {})


@pytest.fixture
def serveur() -> Iterator[tuple[str, _Recorded]]:
    recorded = _Recorded()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers["Content-Length"])
            recorded.requests.append((dict(self.headers), self.rfile.read(length)))
            status, body = recorded.reply
            raw = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("X-Request-ID", "req-kora-0001")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *_args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", recorded
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _pages(*pages: tuple[str, float | None, str]) -> dict[str, Any]:
    return {
        "mime_type": "application/pdf",
        "pages": [
            {"number": i + 1, "text": t, "confidence": c, "method": m}
            for i, (t, c, m) in enumerate(pages)
        ],
    }


def _extract(url: str) -> gateway.Extraction:
    return gateway.extract(url, KEY, 5, PDF, "application/pdf")


# --- Client de la passerelle -----------------------------------------------------


def test_lecture_reussie_envoie_cle_et_pdf_sans_nom_de_fichier_utilisateur(
    serveur: tuple[str, _Recorded],
) -> None:
    url, recorded = serveur
    recorded.reply = (
        200,
        _pages(("Total 1 500 000 GNF", 91.4, "tesseract"), ("p2", 80.2, "tesseract")),
    )

    extraction = _extract(url)

    assert extraction.text == "Total 1 500 000 GNF\n\np2"
    assert extraction.pages == 2
    assert extraction.confidence_pct == 86  # moyenne arrondie, entier
    assert extraction.method == "tesseract"
    headers, body = recorded.requests[0]
    assert headers["Authorization"] == f"Bearer {KEY}"
    assert headers["Content-Type"].startswith("multipart/form-data; boundary=kora-")
    assert b'name="file"; filename="piece.pdf"' in body
    assert PDF in body


def test_pdf_texte_sans_confiance_ocr(serveur: tuple[str, _Recorded]) -> None:
    url, recorded = serveur
    recorded.reply = (200, _pages(("texte", None, "text_layer")))
    assert _extract(url).confidence_pct is None


@pytest.mark.parametrize(
    ("status", "body", "code"),
    [
        (401, {"error": {"code": "unauthorized"}}, "misconfigured"),
        (403, {"error": {"code": "forbidden"}}, "misconfigured"),
        (429, {"error": {"code": "quota_exceeded"}}, "quota"),
        (429, {"error": {"code": "busy"}}, "busy"),
        (413, {"error": {"code": "file_too_large"}}, "too_large"),
        (422, {"error": {"code": "unsupported_type"}}, "unreadable"),
        (500, b"<html>erreur</html>", "unavailable"),
        (503, {"error": {"code": "no_model_available"}}, "unavailable"),
        (200, b"pas du json", "invalid_response"),
        (200, {"pages": "pas une liste"}, "invalid_response"),
    ],
)
def test_chaque_echec_donne_un_code_explicite(
    serveur: tuple[str, _Recorded], status: int, body: dict[str, Any] | bytes, code: str
) -> None:
    url, recorded = serveur
    recorded.reply = (status, body)
    with pytest.raises(gateway.GatewayError) as exc:
        _extract(url)
    assert exc.value.code == code


def test_passerelle_injoignable() -> None:
    with pytest.raises(gateway.GatewayError) as exc:
        gateway.extract("http://127.0.0.1:9", KEY, 2, PDF, "application/pdf")
    assert exc.value.code == "unavailable"


def test_schema_non_http_refuse_sans_appel() -> None:
    with pytest.raises(gateway.GatewayError) as exc:
        gateway.extract("file:///etc/passwd", KEY, 2, PDF, "application/pdf")
    assert exc.value.code == "misconfigured"


def test_la_cle_et_le_contenu_ne_sont_jamais_journalises(
    serveur: tuple[str, _Recorded], caplog: pytest.LogCaptureFixture
) -> None:
    url, recorded = serveur
    recorded.reply = (401, {"error": {"code": "unauthorized"}})
    with caplog.at_level(logging.DEBUG), pytest.raises(gateway.GatewayError):
        _extract(url)
    assert caplog.records, "le refus de clé doit être journalisé"
    journal = caplog.text + "".join(str(r.__dict__) for r in caplog.records)
    assert KEY not in journal
    assert "confidentielle" not in journal
    assert "req-kora-0001" in journal  # corrélation conservée


# --- Suggestions -------------------------------------------------------------------


FACTURE = """SOCIÉTÉ MINIÈRE DE BOKÉ — Facture N° 2026-0042
Date : 05/12/2026   Échéance : 2026-12-31
Tél : 622 12 34 56
Désignation        Qté   Prix unitaire
Gasoil             100   12 500
Sous-total HT                1 250 000
TVA 18 %                       225 000
Net à payer : 1 475 000 GNF
"""


def test_dates_valides_dans_l_ordre_du_document() -> None:
    assert suggestions.extract_dates(FACTURE) == ["2026-12-05", "2026-12-31"]


def test_dates_impossibles_ecartees() -> None:
    assert suggestions.extract_dates("le 31/02/2026 ou le 2026-13-01") == []


def test_montant_a_payer_en_premier_puis_les_plus_grands() -> None:
    amounts = suggestions.extract_amounts(FACTURE)
    assert amounts[0] == "1475000"
    assert amounts[1:] == ["1250000", "225000", "12500"]


def test_ni_telephone_ni_numero_de_facture_ni_date_ne_deviennent_des_montants() -> None:
    amounts = suggestions.extract_amounts(FACTURE)
    for faux in ("622", "2026", "0042", "42", "100", "18", "05122026"):
        assert faux not in amounts


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("Montant : 1.500.000", ["1500000"]),
        ("Total 750000 FG", ["750000"]),
        ("Total 1 500 000,00 GNF", ["1500000"]),
        ("Total 1\u202f500\u202f000", ["1500000"]),  # espace fine insécable (fr-FR)
        ("Total 1\u00a0500\u00a0000", ["1500000"]),
        ("Prix 12,50 EUR", []),  # partie décimale non nulle : pas un montant GNF
        ("Référence 123456789", []),  # nombre nu sans devise ni groupes : écarté
    ],
)
def test_formats_de_montants(texte: str, attendu: list[str]) -> None:
    assert suggestions.extract_amounts(texte) == attendu


def test_montants_toujours_des_chaines_de_chiffres_et_bornes() -> None:
    texte = " ".join(f"total {n} 000 000 GNF" for n in range(1, 20))
    amounts = suggestions.extract_amounts(texte)
    assert len(amounts) == suggestions.MAX_AMOUNTS
    assert all(isinstance(a, str) and a.isdigit() for a in amounts)


def test_texte_vide() -> None:
    assert suggestions.suggest("") == {"dates": [], "amounts": [], "accounts": []}


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("Facture client du 05/12/2026", ["41"]),
        ("Facture fournisseur du 05/12/2026", ["40"]),
        ("Règlement fournisseur", ["40"]),
        ("Loyer mensuel du local", ["622"]),
        ("Salaire et rémunération du personnel", ["66"]),
        ("Virement bancaire reçu", ["52"]),
        ("Retrait caisse en espèces", ["57"]),
        ("TVA 18 %", ["443", "445"]),
        ("Facture + TVA collectée", ["443", "445"]),
        ("Aucun mot comptable ici", []),
    ],
)
def test_comptes_par_mots_cles(texte: str, attendu: list[str]) -> None:
    assert suggestions.extract_accounts(texte) == attendu


def test_comptes_sur_facture_type_et_borne() -> None:
    assert suggestions.extract_accounts(FACTURE) == ["443", "445"]
    texte = " ".join(
        [
            "loyer",
            "salaire",
            "fournisseur",
            "client",
            "banque",
            "caisse",
            "TVA",
            "facture",
            "virement",
        ]
    )
    codes = suggestions.extract_accounts(texte)
    assert len(codes) == suggestions.MAX_ACCOUNTS
    assert all(isinstance(c, str) and c.isdigit() for c in codes)


def test_suggest_inclut_les_trois_cles() -> None:
    result = suggestions.suggest(FACTURE)
    assert set(result) == {"dates", "amounts", "accounts"}
    assert result["accounts"] == ["443", "445"]


# --- Règle de la phase 7 : l'IA propose, l'humain décide --------------------------


def test_le_paquet_ia_n_importe_rien_qui_ecrit_en_comptabilite() -> None:
    """Garde-fou statique : aucun module de `kora.ai` n'importe la saisie, la
    validation, la saisie guidée ou les modèles d'écritures. Le parcours complet
    (aucune écriture créée ni modifiée) est vérifié dans test_ai_lecture_pieces.py."""
    interdits = ("kora.accounting", "kora.models.ledger", "kora.sales", "kora.purchases")
    paquet = Path(gateway.__file__).parent
    for module in sorted(paquet.glob("*.py")):
        tree = ast.parse(module.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                assert not name.startswith(interdits), f"{module.name} importe {name}"


def test_comptes_suggeres_existent_dans_le_plan_syscohada_de_kora() -> None:
    """Chaque préfixe proposé est un compte du plan préchargé : l'heuristique ne doit
    pas contredire le référentiel (ex. 61 = Transports, le loyer relève de 622)."""
    plan = (
        Path(suggestions.__file__).parents[1] / "accounting" / "data" / "syscohada_revise_2017.csv"
    ).read_text(encoding="utf-8")
    numeros = {ligne.split(";", 1)[0] for ligne in plan.splitlines()[1:] if ligne}
    for _, codes in suggestions._ACCOUNT_RULES:
        for code in codes:
            assert code in numeros, code
