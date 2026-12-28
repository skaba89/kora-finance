"""Lien privé chiffré vers la passerelle IA : autorité interne (`KORA_AI_GATEWAY_CA_FILE`).

Un vrai serveur https local, signé par une autorité générée pour le test : la passerelle
n'est jointe que si cette autorité est configurée, la vérification du nom d'hôte reste
active, et une autre autorité est refusée. Aucun appel réseau extérieur.
"""

import ssl
import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from pydantic import ValidationError

from kora.ai.agents.status import probe_gateway
from kora.core.config import Environment, Settings, get_settings


def _name(common: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common)])


def _authority(tmp: Path, label: str) -> tuple[ec.EllipticCurvePrivateKey, x509.Certificate]:
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(_name(label))
        .issuer_name(_name(label))
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                key_cert_sign=True,
                crl_sign=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256())
    )
    (tmp / f"{label}.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return key, cert


def _server_cert(
    tmp: Path, ca_key: ec.EllipticCurvePrivateKey, ca: x509.Certificate, host: str
) -> tuple[Path, Path]:
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(_name(host))
        .issuer_name(ca.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(IPv4Address(host))]), critical=False
        )
        .add_extension(
            x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )
    cert_path, key_path = tmp / "serveur.pem", tmp / "serveur.key"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return cert_path, key_path


class _Ready(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200 if self.path == "/readyz" else 404)
        self.end_headers()

    def log_message(self, *_args: object) -> None:
        return


@pytest.fixture
def passerelle(tmp_path: Path) -> Iterator[tuple[str, Path, Path]]:
    """Passerelle https locale ; renvoie (url, autorité qui l'a signée, autre autorité)."""
    ca_key, ca = _authority(tmp_path, "autorite-interne")
    _authority(tmp_path, "autre-autorite")
    cert_path, key_path = _server_cert(tmp_path, ca_key, ca, "127.0.0.1")
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Ready)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_path, key_path)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield (
            f"https://127.0.0.1:{server.server_address[1]}",
            tmp_path / "autorite-interne.pem",
            tmp_path / "autre-autorite.pem",
        )
    finally:
        server.shutdown()
        server.server_close()


def test_autorite_interne_configuree_passerelle_jointe(
    passerelle: tuple[str, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    url, interne, _ = passerelle
    monkeypatch.setattr(get_settings(), "ai_gateway_ca_file", str(interne))
    assert probe_gateway(url) == "ready"


def test_sans_autorite_interne_certificat_refuse(
    passerelle: tuple[str, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    url, _, _ = passerelle
    monkeypatch.setattr(get_settings(), "ai_gateway_ca_file", "")
    assert probe_gateway(url) == "unreachable"


def test_autre_autorite_refusee(
    passerelle: tuple[str, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    url, _, autre = passerelle
    monkeypatch.setattr(get_settings(), "ai_gateway_ca_file", str(autre))
    assert probe_gateway(url) == "unreachable"


def test_nom_d_hote_toujours_verifie(
    passerelle: tuple[str, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Certificat émis pour 127.0.0.1 : joint par « localhost », il est refusé."""
    url, interne, _ = passerelle
    monkeypatch.setattr(get_settings(), "ai_gateway_ca_file", str(interne))
    assert probe_gateway(url.replace("127.0.0.1", "localhost")) == "unreachable"


def test_configuration_autorite_exige_https_et_fichier(tmp_path: Path) -> None:
    pem = tmp_path / "autorite.pem"
    pem.write_text("factice")
    test = Environment.TEST
    with pytest.raises(ValidationError, match="https"):
        Settings(env=test, ai_gateway_url="http://passerelle", ai_gateway_ca_file=str(pem))
    with pytest.raises(ValidationError, match="introuvable"):
        Settings(
            env=test,
            ai_gateway_url="https://passerelle",
            ai_gateway_ca_file=str(tmp_path / "absent.pem"),
        )
    accepted = Settings(env=test, ai_gateway_url="https://passerelle", ai_gateway_ca_file=str(pem))
    assert accepted.ai_gateway_ca_file == str(pem)
