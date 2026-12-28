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
from typing import Any, override

from kora.ai.tls import gateway_opener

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


def _parse_page(page: object) -> tuple[str, float | None, str]:
    """Valide les champs du contrat DSIG utilisés par Kora, sans coercition."""
    if not isinstance(page, dict):
        raise GatewayError("invalid_response")
    number = page.get("number")
    text = page.get("text")
    method = page.get("method")
    score = page.get("confidence")
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise GatewayError("invalid_response")
    if not isinstance(text, str) or not isinstance(method, str):
        raise GatewayError("invalid_response")
    if method not in ("text_layer", "tesseract", "paddleocr", "office"):
        raise GatewayError("invalid_response")
    if score is not None:
        # bool est un sous-type de int ; NaN et inf ne sont pas des confiances.
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            raise GatewayError("invalid_response")
        if not 0 <= score <= 100:
            raise GatewayError("invalid_response")
    return text, float(score) if score is not None else None, method


def parse_extraction(body: bytes) -> Extraction:
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        raise GatewayError("invalid_response") from None
    if not isinstance(data, dict):
        raise GatewayError("invalid_response")
    pages = data.get("pages")
    if not isinstance(pages, list) or not pages:
        raise GatewayError("invalid_response")
    parsed = [_parse_page(page) for page in pages]
    texts = [text for text, _, _ in parsed]
    scores = [score for _, score, _ in parsed if score is not None]
    methods = sorted({method for _, _, method in parsed})
    # Confiance moyenne arrondie à l'entier (pourcentage) : jamais stockée en flottant.
    confidence = round(sum(scores) / len(scores)) if scores else None
    return Extraction(
        text="\n\n".join(texts).strip(),
        pages=len(pages),
        confidence_pct=confidence,
        method="+".join(methods),
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Le service configuré est le seul destinataire de la clé et de la pièce."""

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
        # Le handler standard convertit ce refus en HTTPError (3xx).
        return None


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
        opener = gateway_opener(_NoRedirect())
        with opener.open(request, timeout=timeout) as response:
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
