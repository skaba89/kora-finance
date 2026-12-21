"""Choix du moteur des sorties structurées (A02).

Point d'entrée unique des lots 7B à 7F : `structured()` garde la signature et les codes
d'erreur stables de `claude.structured()` (`ClaudeError.code`), quel que soit le moteur.
Le mode se règle par `KORA_AI_STRUCTURED_PROVIDER` :

- `claude` (défaut, comportement historique) : API Claude, soumise à
  `KORA_AI_CLAUDE_ENABLED` et à sa clé ;
- `dsig` : modèle local via la passerelle DSIG, aucun appel à un fournisseur externe ;
- `disabled` : coupe-circuit global, aucune génération.

Le module « Assistant IA » du dossier reste exigé en plus, par les appelants.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from kora.ai import claude, dsig_structured
from kora.core.config import get_settings

if TYPE_CHECKING:
    from kora.core.config import Settings

# Valeur par défaut de `claude.structured()`.
DEFAULT_MAX_TOKENS = 4096


def enabled(settings: Settings) -> bool:
    """Le service génératif est ouvert : les demandes peuvent être acceptées."""
    mode = settings.ai_structured_provider
    if mode == "claude":
        return settings.ai_claude_enabled
    # La configuration du mode dsig (URL, clé) est vérifiée au démarrage.
    return mode == "dsig"


def ready(settings: Settings) -> bool:
    """Le service peut réellement appeler son moteur (clé présente)."""
    mode = settings.ai_structured_provider
    if mode == "claude":
        return settings.ai_claude_enabled and settings.anthropic_api_key is not None
    return mode == "dsig" and settings.ai_dsig_structured_key is not None


def structured[T: BaseModel](
    *,
    system: str,
    user: str,
    schema: type[T],
    max_tokens: int = DEFAULT_MAX_TOKENS,
    timeout_seconds: int | None = None,
) -> claude.Structured[T]:
    """Un appel, une réponse conforme à `schema`, ou `ClaudeError` (code stable)."""
    mode = get_settings().ai_structured_provider
    if mode == "disabled":
        raise claude.ClaudeError("disabled")
    # Seuls les arguments fournis par l'appelant sont transmis : les appels restent
    # identiques à ceux faits auparavant directement à `claude.structured()`.
    options: dict[str, Any] = {}
    if max_tokens != DEFAULT_MAX_TOKENS:
        options["max_tokens"] = max_tokens
    if timeout_seconds is not None:
        options["timeout_seconds"] = timeout_seconds
    engine = dsig_structured.structured if mode == "dsig" else claude.structured
    return engine(system=system, user=user, schema=schema, **options)
