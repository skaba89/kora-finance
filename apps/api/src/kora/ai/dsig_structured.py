"""Client de la sortie structurée DSIG : `POST /v1/structured` (A02, modèle local).

Même contrat que `claude.structured()` : une valeur conforme au schéma Pydantic, ou
`ClaudeError` avec un code stable. Rien n'est réparé ni tronqué :

- le schéma JSON et la consigne système sont envoyés tels quels ; la passerelle les admet
  seulement si leurs empreintes figurent dans son registre pour le tenant Kora
  (`SCHEMAS` ci-dessous donne l'identifiant et la version ; le manifeste
  `docs/ai/SCHEMAS_DSIG.json` est vérifié par un test) ;
- un texte trop long pour le contrat est refusé (`too_long`), jamais coupé ;
- la réponse est revalidée par Pydantic, et son identifiant de schéma contrôlé.

Bibliothèque standard uniquement ; aucune redirection suivie (la clé ne part que vers
l'URL configurée) ; ni la clé ni le contenu ne sont journalisés. Un disjoncteur évite de
marteler une passerelle en panne ; un seul réessai, sur 429 court, avant tout calcul.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.request
from typing import Any, override

from pydantic import BaseModel, ValidationError

from kora.ai.claude import ClaudeError, Structured
from kora.ai.tls import gateway_opener
from kora.core.config import get_settings

logger = logging.getLogger(__name__)

# Identifiant et version de chaque schéma, par nom qualifié de la classe Pydantic.
# Toute modification du schéma OU de la consigne exige une nouvelle version, l'entrée
# correspondante du registre de la passerelle et la mise à jour du manifeste.
SCHEMAS: dict[str, tuple[str, int]] = {
    "kora.ai.drafting.PieceExtraction": ("kora.piece_extraction", 2),
    "kora.ai.categorizing.StatementCategories": ("kora.statement_categories", 1),
    "kora.ai.questions.QuestionPlan": ("kora.question_plan", 1),
    "kora.ai.review_commentary.ReviewCommentary": ("kora.review_commentary", 1),
    "kora.ai.reminder_drafting.ReminderDrafts": ("kora.reminder_drafts", 1),
    "kora.ai.guided_drafting.GuidedDraft": ("kora.guided_draft", 3),
    "kora.ai.sales_drafting.SalesDraft": ("kora.sales_draft", 2),
    "kora.ai.partner_drafting.PartnerDraft": ("kora.tier_draft", 1),
    "kora.ai.doc_answering.DocAnswer": ("kora.doc_answer", 1),
}

# Bornes du contrat v1 de la passerelle (docs/STRUCTURED-V1.md du dépôt DSIG).
MAX_INSTRUCTIONS_CHARS = 8_000
MAX_MESSAGE_CHARS = 12_000
MAX_RESPONSE_BYTES = 256 * 1024
MAX_RETRY_AFTER_SECONDS = 10

BREAKER_THRESHOLD = 3
BREAKER_COOLDOWN_SECONDS = 60.0


class _Breaker:
    """Après 3 pannes consécutives, plus aucun appel pendant 60 s (par processus)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._failures = 0
        self._open_until = 0.0

    def allows(self) -> bool:
        with self._lock:
            return time.monotonic() >= self._open_until

    def success(self) -> None:
        with self._lock:
            self._failures = 0
            self._open_until = 0.0

    def failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= BREAKER_THRESHOLD:
                self._open_until = time.monotonic() + BREAKER_COOLDOWN_SECONDS
                self._failures = 0


breaker = _Breaker()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """La clé et le contenu ne partent que vers l'URL configurée."""

    @override
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        return None


def schema_ref(schema: type[BaseModel]) -> tuple[str, int]:
    ref = SCHEMAS.get(f"{schema.__module__}.{schema.__qualname__}")
    if ref is None:
        # Schéma non déclaré : erreur de programmation, jamais envoyée à la passerelle.
        raise ClaudeError("misconfigured")
    return ref


def json_schema(schema: type[BaseModel]) -> dict[str, Any]:
    """Schéma JSON de la classe, objets fermés (`additionalProperties: false`)."""
    document = schema.model_json_schema()
    _close_objects(document)
    return document


def _close_objects(node: Any) -> None:
    if isinstance(node, dict):
        if node.get("type") == "object":
            node.setdefault("additionalProperties", False)
        for value in node.values():
            _close_objects(value)
    elif isinstance(node, list):
        for value in node:
            _close_objects(value)


def _error_code(status: int, body: bytes) -> str:
    try:
        code = str((json.loads(body).get("error") or {}).get("code") or "")
    except (ValueError, AttributeError):
        code = ""
    if status in (401, 403) or code in {
        "schema_not_allowed",
        "schema_mismatch",
        "instructions_mismatch",
        "schema_unsupported",
        "model_not_allowed",
    }:
        # Clé, scope ou registre de la passerelle à aligner : configuration à corriger.
        return "misconfigured"
    if status == 422:
        return {"output_truncated": "truncated", "output_invalid": "invalid_response"}.get(
            code, "invalid_request"
        )
    if status == 429:
        return "quota" if code == "quota_exceeded" else "busy"
    if status in (400, 413):
        return "invalid_request"
    return "unavailable"


def _retry_after(headers: Any) -> float | None:
    try:
        value = float(headers.get("Retry-After", ""))
    except (TypeError, ValueError, AttributeError):
        return None
    return value if 0 <= value <= MAX_RETRY_AFTER_SECONDS else None


def _post(url: str, key: str, body: bytes, timeout: float) -> tuple[int, bytes, Any]:
    request = urllib.request.Request(  # noqa: S310  (schéma vérifié par la configuration)
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    opener = gateway_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status, response.read(MAX_RESPONSE_BYTES + 1), response.headers
    except urllib.error.HTTPError as exc:
        payload = exc.read(64 * 1024)
        headers = exc.headers
        exc.close()
        return exc.code, payload, headers


def structured[T: BaseModel](
    *,
    system: str,
    user: str,
    schema: type[T],
    max_tokens: int = 4096,
    timeout_seconds: int | None = None,
) -> Structured[T]:
    settings = get_settings()
    if not settings.ai_gateway_url.startswith(("https://", "http://")) or (
        settings.ai_dsig_structured_key is None
    ):
        raise ClaudeError("disabled")
    schema_id, version = schema_ref(schema)
    if len(system) > MAX_INSTRUCTIONS_CHARS or len(user) > MAX_MESSAGE_CHARS:
        raise ClaudeError("too_long")
    if not breaker.allows():
        raise ClaudeError("unavailable")
    body = json.dumps(
        {
            "schema_id": schema_id,
            "schema_version": version,
            "instructions": system,
            "json_schema": json_schema(schema),
            "messages": [{"role": "user", "content": user}],
            "max_tokens": min(max_tokens, settings.ai_dsig_structured_max_tokens),
        },
        ensure_ascii=False,
    ).encode("utf-8")
    url = settings.ai_gateway_url + "/v1/structured"
    key = settings.ai_dsig_structured_key.get_secret_value()
    timeout = float(timeout_seconds or settings.ai_dsig_structured_timeout_seconds)
    for attempt in (1, 2):
        try:
            status, payload, headers = _post(url, key, body, timeout)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            breaker.failure()
            logger.warning("Passerelle IA injoignable : %s", type(exc).__name__)
            raise ClaudeError("unavailable") from None
        request_id = headers.get("X-Request-ID", "-") if headers is not None else "-"
        if status == 200:
            break
        code = _error_code(status, payload)
        delay = _retry_after(headers) if code == "busy" and attempt == 1 else None
        if delay is not None:
            # Refus avant tout calcul (file pleine, cadence) : un seul réessai court.
            time.sleep(delay)
            continue
        if code == "unavailable":
            breaker.failure()
        (logger.error if code == "misconfigured" else logger.warning)(
            "Passerelle IA : sortie structurée refusée",
            extra={"statut": status, "code": code, "requete": request_id},
        )
        raise ClaudeError(code)
    breaker.success()
    return _result(payload, schema, schema_id, version)


def _result[T: BaseModel](
    payload: bytes, schema: type[T], schema_id: str, version: int
) -> Structured[T]:
    if len(payload) > MAX_RESPONSE_BYTES:
        raise ClaudeError("invalid_response")
    try:
        data = json.loads(payload)
        if (
            not isinstance(data, dict)
            or data.get("schema_id") != schema_id
            or data.get("schema_version") != version
            or not isinstance(data.get("data"), dict)
        ):
            raise ClaudeError("invalid_response")
        value = schema.model_validate(data["data"], strict=False)
        usage = data.get("usage") or {}
        prompt_tokens = usage.get("prompt_tokens") or 0
        completion_tokens = usage.get("completion_tokens") or 0
        if type(prompt_tokens) is not int or type(completion_tokens) is not int:
            raise ClaudeError("invalid_response")
        model = data.get("model")
        if not isinstance(model, str) or not model:
            raise ClaudeError("invalid_response")
    except (ValueError, RecursionError, AttributeError, ValidationError):
        raise ClaudeError("invalid_response") from None
    return Structured(
        value=value,
        model=model[:64],
        input_tokens=max(0, prompt_tokens),
        output_tokens=max(0, completion_tokens),
    )
