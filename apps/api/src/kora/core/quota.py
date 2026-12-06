"""Quotas à fenêtre fixe (Redis) : bornent le débit d'opérations coûteuses ou
abusibles — emails transactionnels, exports PDF/Excel (KF-13), invitations…

Une panne Redis lève une exception : la protection n'est jamais désactivée
silencieusement (mieux vaut refuser une opération que laisser un conteneur
saturer CPU et mémoire sans garde-fou).
"""

import logging
import time

from redis.exceptions import RedisError

from kora.core.redis import get_redis

logger = logging.getLogger(__name__)

HOUR = 3600
DAY = 24 * HOUR


def allowed(scope: str, subject: str, *, limit: int, window_seconds: int) -> bool:
    """Compte une opération ; faux si `limit` est dépassée dans la fenêtre courante."""
    key = f"quota:{scope}:{subject}:{int(time.time()) // window_seconds}"
    try:
        pipe = get_redis().pipeline()
        pipe.incr(key)
        pipe.expire(key, window_seconds * 2)
        count = int(pipe.execute()[0])
    except RedisError:
        logger.exception("Quota indisponible (Redis)", extra={"scope": scope})
        raise
    return count <= limit


def retry_after(window_seconds: int) -> str:
    return str(window_seconds - int(time.time()) % window_seconds)


# A single Redis script checks every counter before changing any of them.
_RESERVE = """
for i, key in ipairs(KEYS) do
    local used = tonumber(redis.call('GET', key) or '0')
    if used >= tonumber(ARGV[i]) then return i end
end
for _, key in ipairs(KEYS) do
    redis.call('INCR', key)
    redis.call('EXPIRE', key, ARGV[#KEYS + 1])
end
return 0
"""


def reserve_all(
    quotas: tuple[tuple[str, str, int], ...], *, window_seconds: int
) -> int:
    """Reserve all counters atomically; return 0 or the first rejected index (1-based)."""
    if window_seconds <= 0 or not quotas:
        raise ValueError("Invalid quota window or empty reservation")
    window = int(time.time()) // window_seconds
    keys = [f"quota:{scope}:{subject}:{window}" for scope, subject, _ in quotas]
    if len(set(keys)) != len(keys) or any(limit < 0 for _, _, limit in quotas):
        raise ValueError("Invalid quota reservation")
    limits = [limit for _, _, limit in quotas]
    try:
        result = get_redis().eval(_RESERVE, len(keys), *keys, *limits, window_seconds * 2)
        return int(str(result))
    except RedisError:
        logger.exception("Quota indisponible (Redis)")
        raise
