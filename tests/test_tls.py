"""TLS : certificat prive refuse avec explication (sans nouvelle tentative inutile), CA d'entreprise acceptee, jamais de contournement."""
import json
import shutil
import ssl
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import requests
import responses

from api.client import SysonClient, explain_tls_error
from api.errors import SysonConnectionError
from config.settings import Settings

API = "https://syson.test/api/rest"


def client(**kw):
    c = SysonClient(Settings(base_url="https://syson.test", timeout=2, backoff=0, **kw))
    c._sleep = lambda s: None
    return c


@pytest.mark.parametrize("detail,expected,must_warn", [
    ("certificate verify failed: self-signed certificate in certificate chain", "REQUESTS_CA_BUNDLE", True),
    ("unable to get local issuer certificate", "REQUESTS_CA_BUNDLE", True),
    ("Hostname mismatch, certificate is not valid for 'x'", "nom", False),
    ("certificate has expired", "expire", False),
])
def test_tls_errors_get_a_specific_actionable_message(detail, expected, must_warn):
    msg = explain_tls_error(detail)
    assert expected in msg
    assert ("Ne desactivez pas" in msg) == must_warn                          # le conseil n'apparait que ou il est pertinent
    assert "REQUESTS_CA_BUNDLE" not in msg or must_warn                       # pas de fausse piste pour un nom errone


def test_no_message_ever_suggests_disabling_verification():
    for detail in ("self-signed", "hostname mismatch", "expired", "??"):
        low = explain_tls_error(detail).lower()
        assert "verify=false" not in low and "trusted-host" not in low and "insecure" not in low


@responses.activate
def test_certificate_errors_fail_immediately_without_retries():
    responses.get(API + "/projects", body=requests.exceptions.SSLError("CERTIFICATE_VERIFY_FAILED self-signed certificate"))
    c = client(retries=3)
    with pytest.raises(SysonConnectionError, match="REQUESTS_CA_BUNDLE") as e:
        c.list_projects()
    assert c.network_calls == 1 and "TLS" in str(e.value)


@responses.activate
def test_timeouts_and_connection_errors_are_still_retried_after_the_new_clauses():
    responses.get(API + "/projects", body=requests.Timeout())
    responses.get(API + "/projects", body=requests.ConnectionError())
    responses.get(API + "/projects", json=[{"@id": "p"}])
    c = client(retries=3)
    assert c.list_projects() == [{"@id": "p"}] and c.network_calls == 3


@responses.activate
def test_malformed_url_and_invalid_ca_path_become_clear_errors():
    responses.get(API + "/projects", body=requests.exceptions.MissingSchema("No scheme supplied"))
    with pytest.raises(SysonConnectionError, match="http://"):
        client().list_projects()
    responses.replace(responses.GET, API + "/projects",
                      body=OSError("Could not find a suitable TLS CA certificate bundle, invalid path: x.pem"))
    with pytest.raises(SysonConnectionError, match="REQUESTS_CA_BUNDLE"):
        client().list_projects()


# ------------------------------------------------------------------ vrai serveur HTTPS avec une autorite privee
@pytest.fixture
def private_ca_server(tmp_path):
    if shutil.which("openssl") is None:
        pytest.skip("openssl indisponible")
    run = lambda *a: subprocess.run(a, cwd=tmp_path, check=True, capture_output=True)  # noqa: E731
    run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.pem", "-days", "2",
        "-subj", "/CN=CA Test Entreprise", "-addext", "basicConstraints=critical,CA:TRUE",
        "-addext", "keyUsage=critical,keyCertSign,cRLSign")
    run("openssl", "req", "-newkey", "rsa:2048", "-nodes", "-keyout", "srv.key", "-out", "srv.csr", "-subj", "/CN=127.0.0.1")
    (tmp_path / "ext.cnf").write_text("subjectAltName=IP:127.0.0.1\n"
                                      "basicConstraints=CA:FALSE\n"
                                      "keyUsage=critical,digitalSignature,keyEncipherment\n"
                                      "extendedKeyUsage=serverAuth\n")
    run("openssl", "x509", "-req", "-in", "srv.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-out",
        "srv.pem", "-days", "2", "-extfile", "ext.cnf")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):  # noqa: N802
            body = json.dumps([{"@id": "p1", "name": "Demo TLS"}]).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(tmp_path / "srv.pem", tmp_path / "srv.key")
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"https://127.0.0.1:{srv.server_address[1]}", tmp_path / "ca.pem"
    srv.shutdown()
    srv.server_close()


def test_private_ca_is_refused_with_advice_then_accepted_once_the_ca_is_provided(private_ca_server, monkeypatch):
    url, ca = private_ca_server
    for var in ("REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
        monkeypatch.delenv(var, raising=False)
    c = SysonClient(Settings(base_url=url, timeout=5, retries=2))
    with pytest.raises(SysonConnectionError, match="REQUESTS_CA_BUNDLE"):
        c.list_projects()
    assert c.network_calls == 1                                               # pas de nouvelle tentative inutile
    monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(ca))                         # procedure documentee pour un certificat d'entreprise
    assert SysonClient(Settings(base_url=url, timeout=5)).list_projects()[0]["name"] == "Demo TLS"
    monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(ca) + ".absent")
    with pytest.raises(SysonConnectionError, match="Configuration reseau invalide"):
        SysonClient(Settings(base_url=url, timeout=5)).list_projects()
