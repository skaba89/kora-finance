"""Client de l'API Claude (Anthropic) pour l'assistant IA génératif (lot 7B).

Seul point de contact avec Anthropic. Sortie structurée validée par un modèle Pydantic
(`messages.parse`) : la réponse est rejetée si elle ne respecte pas le schéma, jamais
« réparée ». Repli côté serveur en cas de refus (`fallbacks: "default"`).

Les erreurs sont converties en codes stables, stockés tels quels (`error_code`) ; ni la
clé ni le contenu envoyé ne sont journalisés.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import anthropic
from pydantic import BaseModel, ValidationError

from kora.core.config import get_settings

logger = logging.getLogger(__name__)

_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class ClaudeError(Exception):
    """Échec d'un appel. `code` est stocké tel quel dans la proposition."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Structured[T: BaseModel]:
    value: T
    model: str
    input_tokens: int
    output_tokens: int


@lru_cache(maxsize=4)
def _client(key: str, timeout: int) -> anthropic.Anthropic:
    # Deux réessais automatiques du SDK (429, 5xx, coupure) ; aucun ajout ici.
    return anthropic.Anthropic(api_key=key, timeout=float(timeout), max_retries=2)


def structured[T: BaseModel](
    *,
    system: str,
    user: str,
    schema: type[T],
    max_tokens: int = 4096,
    timeout_seconds: int | None = None,
) -> Structured[T]:
    """Un appel, une réponse conforme à `schema`, ou `ClaudeError`. `timeout_seconds`
    remplace le délai configuré pour une réponse longue (traitement en lot)."""
    settings = get_settings()
    if not settings.ai_claude_enabled or settings.anthropic_api_key is None:
        raise ClaudeError("disabled")
    client = _client(
        settings.anthropic_api_key.get_secret_value(),
        timeout_seconds or settings.ai_claude_timeout_seconds,
    )
    try:
        response = client.beta.messages.parse(
            model=settings.ai_claude_model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_format=schema,
            output_config={"effort": settings.ai_claude_effort},
            betas=[_FALLBACK_BETA],
            fallbacks="default",
        )
    except (
        anthropic.AuthenticationError,
        anthropic.PermissionDeniedError,
        anthropic.NotFoundError,
    ):
        # Clé invalide, droits insuffisants ou modèle inconnu : configuration à corriger.
        raise ClaudeError("misconfigured") from None
    except anthropic.RateLimitError:
        raise ClaudeError("busy") from None
    except anthropic.BadRequestError as exc:
        logger.warning("Requête refusée par l'API Claude", extra={"statut": exc.status_code})
        raise ClaudeError("invalid_request") from None
    except anthropic.APIStatusError as exc:
        logger.warning("API Claude en erreur", extra={"statut": exc.status_code})
        raise ClaudeError("unavailable") from None
    except anthropic.APIConnectionError:
        raise ClaudeError("unavailable") from None
    except ValidationError:
        raise ClaudeError("invalid_response") from None
    return _result(response, schema)


def _result[T: BaseModel](response: Any, schema: type[T]) -> Structured[T]:
    if response.stop_reason == "refusal":
        raise ClaudeError("refused")
    if response.stop_reason == "max_tokens":
        raise ClaudeError("truncated")
    value = response.parsed_output
    if not isinstance(value, schema):
        raise ClaudeError("invalid_response")
    usage = response.usage
    return Structured(
        value=value,
        model=str(response.model)[:64],
        input_tokens=int(usage.input_tokens or 0),
        output_tokens=int(usage.output_tokens or 0),
    )
