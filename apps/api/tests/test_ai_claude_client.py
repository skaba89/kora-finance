"""Client Claude (lot 7B) : paramètres envoyés, codes d'erreur stables, réponses refusées.

Aucun appel réseau : le client du SDK est remplacé par un double.
"""

from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest
from pydantic import SecretStr, ValidationError

from kora.ai import claude, drafting
from kora.core.config import get_settings

KEY = "kora-test-cle-claude-" + "c" * 32
VALUE = drafting.PieceExtraction(
    document_kind="paid_receipt",
    supplier_name=None,
    document_number=None,
    document_date=None,
    total_ttc="1000",
    total_ht=None,
    total_vat=None,
    nature_code=None,
    confidence="medium",
    explanation="Ticket de caisse.",
)


class _Messages:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}
        self.error: Exception | None = None
        self.response: Any = SimpleNamespace(
            stop_reason="end_turn",
            parsed_output=VALUE,
            model="claude-opus-5-5",
            usage=SimpleNamespace(input_tokens=900, output_tokens=120),
        )

    def parse(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        if self.error is not None:
            raise self.error
        return self.response


@pytest.fixture
def messages(monkeypatch: pytest.MonkeyPatch) -> _Messages:
    fake = _Messages()
    client = SimpleNamespace(beta=SimpleNamespace(messages=fake))
    monkeypatch.setattr(claude, "_client", lambda key, timeout: client)
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_claude_enabled", True)
    monkeypatch.setattr(settings, "anthropic_api_key", SecretStr(KEY))
    return fake


def _call() -> claude.Structured[drafting.PieceExtraction]:
    return claude.structured(system="s", user="u", schema=drafting.PieceExtraction)


def test_desactive_par_defaut_sans_appel(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(claude, "_client", lambda *a: pytest.fail("aucun client ne doit être créé"))
    with pytest.raises(claude.ClaudeError) as raised:
        _call()
    assert raised.value.code == "disabled"


def test_parametres_envoyes_et_resultat(messages: _Messages) -> None:
    result = _call()
    assert result.value == VALUE
    assert (result.model, result.input_tokens, result.output_tokens) == (
        "claude-opus-5-5",
        900,
        120,
    )
    sent = messages.kwargs
    assert sent["model"] == get_settings().ai_claude_model
    assert sent["output_format"] is drafting.PieceExtraction
    assert sent["output_config"] == {"effort": get_settings().ai_claude_effort}
    assert sent["fallbacks"] == "default"
    assert sent["betas"] == ["server-side-fallback-2026-07-01"]
    assert sent["messages"] == [{"role": "user", "content": "u"}]
    # Ni température ni réflexion désactivée : refusées par le modèle.
    assert "temperature" not in sent
    assert "thinking" not in sent


def _status_error(cls: type[anthropic.APIStatusError], code: int) -> anthropic.APIStatusError:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("erreur", response=httpx2.Response(code, request=request), body=None)


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (_status_error(anthropic.AuthenticationError, 401), "misconfigured"),
        (_status_error(anthropic.PermissionDeniedError, 403), "misconfigured"),
        (_status_error(anthropic.NotFoundError, 404), "misconfigured"),
        (_status_error(anthropic.RateLimitError, 429), "busy"),
        (_status_error(anthropic.BadRequestError, 400), "invalid_request"),
        (_status_error(anthropic.InternalServerError, 500), "unavailable"),
        (
            anthropic.APIConnectionError(
                request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
            ),
            "unavailable",
        ),
    ],
)
def test_erreurs_converties_en_codes_stables(
    messages: _Messages, error: Exception, code: str
) -> None:
    messages.error = error
    with pytest.raises(claude.ClaudeError) as raised:
        _call()
    assert raised.value.code == code
    assert KEY not in str(raised.value)


def test_reponse_hors_schema_refusee(messages: _Messages) -> None:
    try:
        drafting.PieceExtraction.model_validate({"document_kind": "autre"})
    except ValidationError as exc:
        messages.error = exc
    with pytest.raises(claude.ClaudeError) as raised:
        _call()
    assert raised.value.code == "invalid_response"


@pytest.mark.parametrize(
    ("stop_reason", "parsed", "code"),
    [
        ("refusal", None, "refused"),
        ("max_tokens", None, "truncated"),
        ("end_turn", None, "invalid_response"),
    ],
)
def test_arrets_anormaux(messages: _Messages, stop_reason: str, parsed: Any, code: str) -> None:
    messages.response.stop_reason = stop_reason
    messages.response.parsed_output = parsed
    with pytest.raises(claude.ClaudeError) as raised:
        _call()
    assert raised.value.code == code
