"""A real FTP and FTPS server on this computer for the tests, with a certificate created for the occasion."""

from __future__ import annotations

import datetime
import ipaddress
import threading
from pathlib import Path
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import FTPHandler, TLS_FTPHandler
from pyftpdlib.servers import FTPServer

HOST = "127.0.0.1"
USER = "user"
PASSWORD = "secret-password"


def make_certificate(path: Path) -> Path:
    """Write a self-signed certificate and its key to a file."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, HOST)])
    now = datetime.datetime.now(datetime.timezone.utc)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(HOST))]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    pem = serialization.Encoding.PEM
    private = key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    path.write_bytes(private + certificate.public_bytes(pem))
    return path


class LocalFtpServer:
    """Server of a folder of the disk; use it as a context manager.

    Args:
        folder: The home of the user.
        certificate: Certificate and key: with it the server accepts only FTPS.
        replaces_files: False to refuse a rename onto an existing file, as some servers do.
    """

    def __init__(self, folder: Path, certificate: Path | None = None, replaces_files: bool = True) -> None:
        authorizer = DummyAuthorizer()
        authorizer.add_user(USER, PASSWORD, str(folder), perm="elradfmw")
        attributes: dict[str, Any] = {"authorizer": authorizer, "auth_failed_timeout": 0}
        if certificate:
            attributes.update(certfile=str(certificate), tls_control_required=True, tls_data_required=True)
        base: Any = TLS_FTPHandler if certificate else FTPHandler
        if not replaces_files:

            def refuse_existing(handler: Any, path: str) -> Any:
                if Path(path).exists():
                    handler.respond("550 File exists.")
                    return None
                return base.ftp_RNTO(handler, path)

            attributes["ftp_RNTO"] = refuse_existing
        self._server = FTPServer((HOST, 0), type("Handler", (base,), attributes))
        self.port: int = self._server.address[1]
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def __enter__(self) -> LocalFtpServer:
        self._thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self._stopped.set()
        self._thread.join(timeout=5)

    def _serve(self) -> None:
        """Answer the clients until the end of the test."""
        while not self._stopped.is_set():
            self._server.serve_forever(timeout=0.02, blocking=False)
        self._server.close_all()
