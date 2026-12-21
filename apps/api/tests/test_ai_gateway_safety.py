"""Non-régression OCR : réponse distante non fiable et redirections HTTP."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from kora.ai import gateway

KEY = "kora-test-cle-passerelle-" + "k" * 32
PDF = b"%PDF-1.7\nfacture fictive\n%%EOF"


def _code(action: Callable[..., gateway.Extraction], *args: Any) -> str:
    try:
        action(*args)
    except gateway.GatewayError as exc:
        return exc.code
    raise AssertionError("Une réponse distante invalide a été acceptée.")


def _page(**fields: Any) -> dict[str, Any]:
    return {"number": 1, "text": "Total 150 000 GNF", "method": "tesseract", **fields}


def _parse(pages: Any) -> gateway.Extraction:
    return gateway.parse_extraction(json.dumps({"pages": pages}).encode())


def test_confiances_non_finies_hors_intervalle_ou_non_numeriques_refusees() -> None:
    confidences: tuple[Any, ...] = (
        float("nan"),
        float("inf"),
        -float("inf"),
        -0.01,
        100.01,
        10**400,
        True,
        "90",
        [],
        {},
    )
    for confidence in confidences:
        assert _code(_parse, [_page(confidence=confidence)]) == "invalid_response"


def test_pages_et_champs_invalides_refuses() -> None:
    malformed: tuple[Any, ...] = (
        [],
        {},
        "texte",
        None,
        [None],
        [_page(text=123)],
        [_page(text=None)],
        [_page(text={"amount": 10})],
        [_page(method="")],
        [_page(method=123)],
        [_page(method=None)],
        [_page(method="unknown")],
        [_page(number=0)],
        [_page(number=True)],
        [_page(number="1")],
    )
    for pages in malformed:
        assert _code(_parse, pages) == "invalid_response"


def test_ocr_valide_conserve_texte_confiance_et_methodes() -> None:
    result = _parse(
        [
            _page(confidence=91.4),
            _page(number=2, text="Suite", confidence=80.2),
            _page(number=3, text="Texte natif", method="text_layer", confidence=None),
        ]
    )
    assert result.text == "Total 150 000 GNF\n\nSuite\n\nTexte natif"
    assert result.pages == 3
    assert result.method == "tesseract+text_layer"
    assert result.confidence_pct == 86
    assert _parse([_page(confidence=0)]).confidence_pct == 0
    assert _parse([_page(confidence=100)]).confidence_pct == 100
    assert _parse([_page(method="text_layer")]).confidence_pct is None


@contextmanager
def _server(handler: type[BaseHTTPRequestHandler]) -> Iterator[str]:
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_address[1]}"
        finally:
            server.shutdown()
            thread.join()


class _QuietHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args: object) -> None:
        return


def test_redirections_ne_transmettent_ni_cle_ni_piece() -> None:
    received: list[tuple[str | None, bytes]] = []

    class Destination(_QuietHandler):
        def do_GET(self) -> None:
            received.append((self.headers.get("Authorization"), b""))
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            received.append((self.headers.get("Authorization"), body))
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

    with _server(Destination) as target:

        def redirect_handler(code: int) -> type[BaseHTTPRequestHandler]:
            class Redirect(_QuietHandler):
                def do_POST(self) -> None:
                    self.rfile.read(int(self.headers["Content-Length"]))
                    self.send_response(code)
                    self.send_header("Location", target + "/autre-service")
                    self.send_header("Content-Length", "0")
                    self.end_headers()

            return Redirect

        for status in (301, 302, 303, 307, 308):
            with _server(redirect_handler(status)) as source:
                code = _code(gateway.extract, source, KEY, 5, PDF, "application/pdf")
                assert not received, f"Redirection HTTP {status} suivie."
                assert code == "unavailable"


def test_requete_http_legitime_reste_fonctionnelle() -> None:
    received: list[tuple[str | None, bytes]] = []
    response = json.dumps({"pages": [_page(confidence=87)]}).encode()

    class Direct(_QuietHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            received.append((self.headers.get("Authorization"), body))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

    with _server(Direct) as source:
        result = gateway.extract(source, KEY, 5, PDF, "application/pdf")
    assert result.confidence_pct == 87
    assert len(received) == 1
    assert received[0][0] == f"Bearer {KEY}"
    assert PDF in received[0][1]
