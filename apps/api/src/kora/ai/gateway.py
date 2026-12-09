"""Client de la passerelle IA DSIG : `POST /v1/documents/extract` (OCR local).

Bibliothèque standard uniquement (aucune dépendance ajoutée) : corps multipart
construit ici, comme le dépôt évite déjà toute dépendance multipart. La clé n'est
jamais journalisée ; le contenu de la pièce non plus.
"""

from __future__ import annotations

import json
import logging
import secrets
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

# Réponse OCR d'une pièce : quelques centaines de Ko au plus ; au-delà, refus.
MAX_RESPONSE_BYTES = 5 * 1024 * 1024

_EXTENSIONS = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


class GatewayError(Exception):
    """Échec de lecture. `code` est stocké tel quel dans la lecture (error_code)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Extraction:
    text: str
    pages: int
    confidence_pct: int | None
    method: str


def encode_multipart(content: bytes, content_type: str) -> tuple[bytes, str]:
    """Corps multipart/form-data d'un seul champ `file`. Le nom envoyé est générique :
    le nom choisi par l'utilisateur ne quitte pas Kora."""
    boundary = "kora-" + secrets.token_hex(16)
    filename = "piece" + _EXTENSIONS.get(content_type, "")
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("ascii")
    return head + content + f"\r\n--{boundary}--\r\n".encode("ascii"), boundary


def _error_code(status: int, body: bytes) -> str:
    try:
        code = str((json.loads(body).get("error") or {}).get("code") or "")
    except (ValueError, AttributeError):
        code = ""
    if status in (401, 403):
        return "misconfigured"
    if status == 429:
        return "quota" if code == "quota_exceeded" else "busy"
    if status == 413:
        return "too_large"
    if status == 422:
        return "unreadable"
    return "unavailable"


def parse_extraction(body: bytes) -> Extraction:
    try:
        data: dict[str, Any] = json.loads(body)
        pages = data["pages"]
        texts = [str(p.get("text") or "") for p in pages]
        scores = [float(p["confidence"]) for p in pages if p.get("confidence") is not None]
        methods = sorted({str(p.get("method") or "") for p in pages} - {""})
    except (ValueError, KeyError, TypeError, AttributeError):
        raise GatewayError("invalid_response") from None
    # Confiance moyenne arrondie à l'entier (pourcentage) : jamais stockée en flottant.
    confidence = round(sum(scores) / len(scores)) if scores else None
    return Extraction(
        text="\n\n".join(texts).strip(),
        pages=len(pages),
        confidence_pct=None if confidence is None else max(0, min(100, confidence)),
        method="+".join(methods) or "inconnu",
    )


def extract(
    base_url: str, key: str, timeout: float, content: bytes, content_type: str
) -> Extraction:
    if not base_url.startswith(("https://", "http://")):
        raise GatewayError("misconfigured")
    body, boundary = encode_multipart(content, content_type)
    request = urllib.request.Request(  # noqa: S310  (schéma http/https vérifié ci-dessus)
        base_url + "/v1/documents/extract",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            status = response.status
            payload = response.read(MAX_RESPONSE_BYTES + 1)
            request_id = response.headers.get("X-Request-ID", "-")
    except urllib.error.HTTPError as exc:
        status = exc.code
        payload = exc.read(64 * 1024)
        request_id = exc.headers.get("X-Request-ID", "-") if exc.headers else "-"
        exc.close()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        logger.warning("Passerelle IA injoignable : %s", type(exc).__name__)
        raise GatewayError("unavailable") from None
    if status != 200:
        code = _error_code(status, payload)
        log = logger.error if code == "misconfigured" else logger.warning
        log(
            "Passerelle IA : lecture refusée",
            extra={"statut": status, "code": code, "requete": request_id},
        )
        raise GatewayError(code)
    if len(payload) > MAX_RESPONSE_BYTES:
        raise GatewayError("invalid_response")
    return parse_extraction(payload)
