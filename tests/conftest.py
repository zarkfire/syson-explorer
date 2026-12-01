"""Faux serveur SysON local (HTTP reel) pour tester le client, la sonde et le CLI sans instance."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

FIXTURE = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"


class _Handler(BaseHTTPRequestHandler):
    elements: list = []

    def log_message(self, *args):
        pass

    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0]
        routes = {
            "/api/rest/projects": [{"@id": "p1", "name": "Demo"}],
            "/api/rest/projects/p1/commits": [{"@id": "p1"}],
            "/api/rest/projects/p1/commits/p1/elements": self.elements,
        }
        body = routes.get(path)
        code = 200 if body is not None else 404
        data = json.dumps(body if body is not None else {"error": "not found"}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def fake_syson():
    """URL de base d'un faux SysON servant le modele synthetique."""
    _Handler.elements = json.loads(FIXTURE.read_text())
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()
