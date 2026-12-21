"""A02 : sorties structurées par la passerelle DSIG (modèle local) et choix du moteur.

La passerelle est simulée par un vrai serveur HTTP local : on vérifie ce que Kora envoie,
comment il interprète chaque réponse et qu'il ne répare ni ne tronque rien. La qualité
d'un modèle réel relève de la qualification A11, pas de ces tests.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from kora.ai import claude, drafting, dsig_manifest, dsig_structured, provider
from kora.core.config import Settings, get_settings

PIECE_ID, PIECE_VERSION = dsig_structured.SCHEMAS["kora.ai.drafting.PieceExtraction"]

KEY = "kora-test-cle-dsig-structured-" + "s" * 32
READING_KEY = "kora-test-cle-lecture-" + "l" * 32
VALUE = {
    "document_kind": "paid_receipt",
    "supplier_name": None,
    "document_number": None,
    "document_date": "2026-12-21",
    "total_ttc": "150000",
    "total_ht": None,
    "total_vat": None,
    "nature_code": None,
    "confidence": "medium",
    "explanation": "Ticket de caisse.",
}
ROOT = Path(__file__).resolve().parents[3]


class Gateway:
    """Réponses programmées, requêtes enregistrées (en-têtes et corps)."""

    def __init__(self) -> None:
        self.responses: list[tuple[int, dict[str, Any] | None, dict[str, str]]] = []
        self.requests: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    def ok(self, data: dict[str, Any] | None = None, **overrides: Any) -> None:
        body = {
            "model": "qwen3:4b-q4_K_M",
            "schema_id": PIECE_ID,
            "schema_version": PIECE_VERSION,
            "data": VALUE if data is None else data,
            "request_id": "req-1",
            "usage": {"prompt_tokens": 400, "completion_tokens": 80, "duration_ms": 9000},
        } | overrides
        self.responses.append((200, body, {}))

    def error(self, status: int, code: str, headers: dict[str, str] | None = None) -> None:
        body = {"error": {"code": code, "message": code, "request_id": "req-x"}}
        self.responses.append((status, body, headers or {}))


@pytest.fixture
def gateway(monkeypatch: pytest.MonkeyPatch) -> Iterator[Gateway]:
    state = Gateway()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            state.requests.append(
                (self.path, dict(self.headers.items()), json.loads(self.rfile.read(length)))
            )
            status, body, headers = state.responses.pop(0)
            payload = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args: Any) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_structured_provider", "dsig")
    monkeypatch.setattr(settings, "ai_gateway_url", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setattr(settings, "ai_gateway_key", SecretStr(READING_KEY))
    monkeypatch.setattr(settings, "ai_dsig_structured_key", SecretStr(KEY))
    monkeypatch.setattr(dsig_structured, "breaker", dsig_structured._Breaker())
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()


def _call(**overrides: Any) -> claude.Structured[drafting.PieceExtraction]:
    kwargs: dict[str, Any] = {
        "system": drafting.SYSTEM,
        "user": "Ticket 150 000 GNF",
        "schema": drafting.PieceExtraction,
    } | overrides
    return provider.structured(**kwargs)


def _code(**overrides: Any) -> str:
    with pytest.raises(claude.ClaudeError) as exc:
        _call(**overrides)
    return exc.value.code


def test_appel_reussi_envoie_le_contrat_et_la_cle_dediee(gateway: Gateway) -> None:
    gateway.ok()
    result = _call(max_tokens=4096)
    assert result.value == drafting.PieceExtraction.model_validate(VALUE)
    assert (result.model, result.input_tokens, result.output_tokens) == (
        "qwen3:4b-q4_K_M",
        400,
        80,
    )
    path, headers, body = gateway.requests[0]
    assert path == "/v1/structured"
    # Clé dédiée au scope `structured`, jamais la clé de lecture des pièces.
    assert headers["Authorization"] == f"Bearer {KEY}"
    assert (body["schema_id"], body["schema_version"]) == ("kora.piece_extraction", 2)
    assert body["instructions"] == drafting.SYSTEM
    assert body["messages"] == [{"role": "user", "content": "Ticket 150 000 GNF"}]
    # Plafond Kora (1024 par défaut) appliqué à la demande historique de 4096.
    assert body["max_tokens"] == 1024
    assert body["json_schema"] == dsig_structured.json_schema(drafting.PieceExtraction)
    assert body["json_schema"]["additionalProperties"] is False


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (401, "unauthorized", "misconfigured"),
        (403, "forbidden", "misconfigured"),
        (400, "schema_not_allowed", "misconfigured"),
        (400, "schema_mismatch", "misconfigured"),
        (400, "instructions_mismatch", "misconfigured"),
        (400, "model_not_allowed", "misconfigured"),
        (422, "output_invalid", "invalid_response"),
        (422, "output_truncated", "truncated"),
        (422, "validation_error", "invalid_request"),
        (429, "quota_exceeded", "quota"),
        (503, "no_model_available", "unavailable"),
        (503, "model_unavailable", "unavailable"),
        (500, "error", "unavailable"),
    ],
)
def test_codes_d_erreur_stables(gateway: Gateway, status: int, code: str, expected: str) -> None:
    gateway.error(status, code)
    assert _code() == expected
    assert len(gateway.requests) == 1  # aucun réessai


def test_un_seul_reessai_sur_file_pleine(gateway: Gateway) -> None:
    gateway.error(429, "busy", {"Retry-After": "0"})
    gateway.ok()
    assert _call().value.total_ttc == "150000"
    assert len(gateway.requests) == 2


def test_pas_de_deuxieme_reessai(gateway: Gateway) -> None:
    gateway.error(429, "busy", {"Retry-After": "0"})
    gateway.error(429, "busy", {"Retry-After": "0"})
    assert _code() == "busy"
    assert len(gateway.requests) == 2


def test_attente_trop_longue_pas_de_reessai(gateway: Gateway) -> None:
    gateway.error(429, "busy", {"Retry-After": "30"})
    assert _code() == "busy"
    assert len(gateway.requests) == 1


def test_redirection_non_suivie(gateway: Gateway) -> None:
    gateway.responses.append((307, None, {"Location": "https://ailleurs.example/v1/structured"}))
    assert _code() == "unavailable"
    assert len(gateway.requests) == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"schema_id": "kora.autre"},
        {"schema_version": PIECE_VERSION + 1},
        {"model": ""},
        {"usage": {"prompt_tokens": "400", "completion_tokens": 80}},
    ],
)
def test_reponse_incoherente_refusee(gateway: Gateway, overrides: dict[str, Any]) -> None:
    gateway.ok(**overrides)
    assert _code() == "invalid_response"


@pytest.mark.parametrize(
    "data",
    [
        VALUE | {"confidence": "certaine"},
        VALUE | {"document_kind": None},
        {k: v for k, v in VALUE.items() if k != "explanation"},
    ],
)
def test_valeur_hors_schema_refusee_sans_reparation(gateway: Gateway, data: dict[str, Any]) -> None:
    gateway.ok(data=data)
    assert _code() == "invalid_response"


def test_texte_trop_long_refuse_jamais_coupe(gateway: Gateway) -> None:
    assert _code(user="x" * (dsig_structured.MAX_MESSAGE_CHARS + 1)) == "too_long"
    assert _code(system="x" * (dsig_structured.MAX_INSTRUCTIONS_CHARS + 1)) == "too_long"
    assert gateway.requests == []


def test_schema_non_declare_refuse_avant_envoi(gateway: Gateway) -> None:
    class Libre(drafting.PieceExtraction):
        pass

    assert _code(schema=Libre) == "misconfigured"
    assert gateway.requests == []


def test_disjoncteur_apres_trois_pannes(gateway: Gateway) -> None:
    for _ in range(3):
        gateway.error(503, "model_unavailable")
        assert _code() == "unavailable"
    assert _code() == "unavailable"
    assert len(gateway.requests) == 3  # le quatrième appel ne part pas


def test_passerelle_injoignable(gateway: Gateway, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_gateway_url", "http://127.0.0.1:9")
    assert _code() == "unavailable"


def test_mode_disabled_coupe_tout(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_structured_provider", "disabled")
    monkeypatch.setattr(settings, "ai_claude_enabled", True)
    monkeypatch.setattr(settings, "anthropic_api_key", SecretStr("k" * 40))
    called: list[bool] = []
    monkeypatch.setattr(claude, "structured", lambda **_: called.append(True))
    assert not provider.enabled(settings)
    assert not provider.ready(settings)
    assert _code() == "disabled"
    assert called == []


def test_mode_dsig_n_appelle_jamais_claude(
    gateway: Gateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(claude, "structured", lambda **_: pytest.fail("appel Claude"))
    gateway.ok()
    assert provider.enabled(get_settings())
    assert provider.ready(get_settings())
    _call()


def test_mode_claude_inchange(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_structured_provider", "claude")
    monkeypatch.setattr(settings, "ai_claude_enabled", False)
    assert not provider.enabled(settings)
    monkeypatch.setattr(settings, "ai_claude_enabled", True)
    assert provider.enabled(settings)
    assert not provider.ready(settings)
    monkeypatch.setattr(settings, "anthropic_api_key", SecretStr("k" * 40))
    assert provider.ready(settings)
    sentinel = object()
    monkeypatch.setattr(claude, "structured", lambda **_: sentinel)
    assert provider.structured(system="s", user="u", schema=drafting.PieceExtraction) is sentinel


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"ai_structured_provider": "dsig"}, "KORA_AI_GATEWAY_URL"),
        (
            {"ai_structured_provider": "dsig", "ai_gateway_url": "https://ia.example"},
            "KORA_AI_DSIG_STRUCTURED_KEY",
        ),
        (
            {
                "ai_structured_provider": "dsig",
                "ai_gateway_url": "https://ia.example",
                "ai_dsig_structured_key": "court",
            },
            "KORA_AI_DSIG_STRUCTURED_KEY",
        ),
    ],
)
def test_configuration_dsig_verifiee_au_demarrage(values: dict[str, Any], message: str) -> None:
    base = get_settings().model_dump()
    with pytest.raises(ValueError, match=message):
        Settings.model_validate(base | {"ai_gateway_url": ""} | values)


# Sous-ensemble admis par la passerelle (docs/STRUCTURED-V1.md du dépôt DSIG).
_KEYWORDS = {
    "type", "properties", "required", "additionalProperties", "items", "enum", "const",
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "minLength", "maxLength",
    "minItems", "maxItems", "anyOf", "$ref", "title", "description", "default", "format",
}  # fmt: skip


def _check(node: Any) -> None:
    assert isinstance(node, dict)
    assert set(node) <= _KEYWORDS, set(node) - _KEYWORDS
    if node.get("type") == "object":
        assert node["additionalProperties"] is False
        for child in node.get("properties", {}).values():
            _check(child)
    for option in node.get("anyOf", []):
        _check(option)
    if "items" in node:
        _check(node["items"])
    if "$ref" in node:
        assert node["$ref"].startswith("#/$defs/")
    assert node.get("format") in (None, "date")


@pytest.mark.parametrize("task", dsig_manifest.TASKS, ids=lambda t: t[0].__name__)
def test_schemas_kora_dans_le_sous_ensemble_de_la_passerelle(task: Any) -> None:
    schema = dsig_structured.json_schema(task[0])
    _check({k: v for k, v in schema.items() if k != "$defs"})
    for node in schema.get("$defs", {}).values():
        _check(node)
    assert len(task[1]) <= dsig_structured.MAX_INSTRUCTIONS_CHARS


def test_toutes_les_taches_declarees() -> None:
    declared = {f"{s.__module__}.{s.__qualname__}" for s, _ in dsig_manifest.TASKS}
    assert declared == set(dsig_structured.SCHEMAS)


def test_registre_committe_a_jour() -> None:
    """Changer un schéma ou une consigne exige une nouvelle version (`make ai-dsig-registry`)."""
    committed = (ROOT / "docs/ai/REGISTRE_DSIG_STRUCTURED.json").read_text(encoding="utf-8")
    assert committed == dsig_manifest.render()


def test_mode_claude_transmet_seulement_les_arguments_fournis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Les appelants historiques (et leurs doubles de test) ne reçoivent rien de plus."""
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_structured_provider", "claude")
    received: list[dict[str, Any]] = []

    def historique(*, system: str, user: str, schema: Any) -> str:
        received.append({"system": system, "user": user, "schema": schema})
        return "ok"

    monkeypatch.setattr(claude, "structured", historique)
    result: Any = provider.structured(system="s", user="u", schema=drafting.PieceExtraction)
    assert result == "ok"
    assert received == [{"system": "s", "user": "u", "schema": drafting.PieceExtraction}]
    seen: list[dict[str, Any]] = []
    monkeypatch.setattr(claude, "structured", lambda **kw: seen.append(kw))
    provider.structured(
        system="s", user="u", schema=drafting.PieceExtraction, max_tokens=2000, timeout_seconds=300
    )
    assert seen[0]["max_tokens"] == 2000
    assert seen[0]["timeout_seconds"] == 300
