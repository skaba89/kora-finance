"""Une seule génération de modèle à la fois pour les agents (A03/A04).

Le serveur Contabo sert un modèle sur un seul processeur : deux générations en même
temps doublent la latence de chacune et peuvent dépasser les délais. Les agents prennent
donc un jeton unique dans Redis avant chaque appel de modèle (lecture d'une pièce par la
passerelle, sortie structurée) :

- jeton posé avec `SET NX` et une durée de vie (un worker mort ne le garde pas) ;
- rendu seulement par son titulaire (comparaison du jeton, script Lua) ;
- occupé, ou Redis injoignable : `RetryableAgentError("generation_busy")`, l'exécution
  est réessayée plus tard — jamais lancée sans le jeton (échec fermé).
"""

from __future__ import annotations

import logging
import secrets
from collections.abc import Iterator
from contextlib import contextmanager

from redis.exceptions import RedisError

from kora.ai.agents.executor import RetryableAgentError
from kora.core.redis import get_redis

logger = logging.getLogger(__name__)

KEY = "ai-agents:generation-slot"
_RELEASE = """
if redis.call('get', KEYS[1]) == ARGV[1] then
  return redis.call('del', KEYS[1])
end
return 0
"""


@contextmanager
def generation_slot(ttl_seconds: int) -> Iterator[None]:
    token = secrets.token_hex(16)
    try:
        acquired = get_redis().set(KEY, token, nx=True, ex=ttl_seconds)
    except RedisError:
        logger.warning("Jeton de génération indisponible (Redis) : exécution différée")
        raise RetryableAgentError("generation_busy") from None
    if not acquired:
        raise RetryableAgentError("generation_busy")
    try:
        yield
    finally:
        try:
            get_redis().eval(_RELEASE, 1, KEY, token)
        except RedisError:
            # Le jeton expirera de lui-même (durée de vie) : rien n'est bloqué durablement.
            logger.warning("Jeton de génération non rendu (Redis) : il expirera seul")
