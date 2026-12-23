"""Loopback-only teaching server; no public deployment or arbitrary file API."""
import json
import secrets
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .lab import LabError
from .model import ModelError

WEB = Path(__file__).resolve().parent.parent / "web"
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8")}


def make_server(lab, port=8765):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.lab = lab
    server.csrf_token = secrets.token_urlsafe(32)
    server.allowed_hosts = {f"127.0.0.1:{server.server_port}", f"localhost:{server.server_port}"}
    return server


class Handler(BaseHTTPRequestHandler):
    server_version = "AgentGuard/1.0"

    def setup(self):
        super().setup()
        self.connection.settimeout(200)

    def log_message(self, fmt, *args):
        # Keep ticket text and request bodies out of console logs.
        pass

    def send(self, status, body, content_type="application/json; charset=utf-8", attachment=False):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if attachment:
            self.send_header("Content-Disposition", 'attachment; filename="agentguard-runs.json"')
        self.end_headers()
        self.wfile.write(data)

    def check_origin(self, mutation=False):
        host = self.headers.get("Host", "")
        if host not in self.server.allowed_hosts:
            self.send(403, {"error": "Unrecognized Host. Use the printed localhost address."})
            return False
        origin = self.headers.get("Origin")
        if origin is not None and origin != "http://" + host:
            self.send(403, {"error": "Cross-origin request refused."})
            return False
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            self.send(403, {"error": "Cross-site request refused."})
            return False
        if mutation and not secrets.compare_digest(self.headers.get("X-AgentGuard-Token", ""), self.server.csrf_token):
            self.send(403, {"error": "Missing or expired browser token. Reload the page."})
            return False
        return True

    def do_GET(self):
        if not self.check_origin():
            return
        path = urlsplit(self.path).path
        if path in ASSETS:
            filename, mime = ASSETS[path]
            self.send(200, (WEB / filename).read_bytes(), mime)
        elif path == "/api/state":
            self.send(200, {**self.server.lab.state(), "csrf_token": self.server.csrf_token})
        elif path == "/api/health":
            self.send(200, self.server.lab.ollama.health())
        elif path == "/api/export":
            self.send(200, self.server.lab.export(), attachment=True)
        else:
            self.send(404, {"error": "Not found."})

    def do_POST(self):
        if not self.check_origin(mutation=True):
            return
        try:
            if self.headers.get_content_type() != "application/json":
                raise LabError("Expected application/json.")
            if self.headers.get("Transfer-Encoding"):
                raise LabError("Chunked requests are not supported.")
            length = int(self.headers.get("Content-Length", "0"))
            if length < 2 or length > 65536:
                raise LabError("Request must be 2–65536 bytes.")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise LabError("Expected a JSON object.")
            path = urlsplit(self.path).path
            if path == "/api/run":
                if set(data) != {"source", "scenario", "task", "selected", "document"} or any(type(v) is not str for v in data.values()):
                    raise LabError("Expected source, scenario, task, selected and document strings only.")
                result = self.server.lab.run(**data)
            elif path == "/api/approval":
                if set(data) != {"approval_id", "decision"}:
                    raise LabError("Expected approval_id and decision only.")
                result = self.server.lab.approve(**data)
            elif path == "/api/reset":
                if data:
                    raise LabError("Reset expects an empty object.")
                self.server.lab.reset()
                result = {"reset": True}
            else:
                self.send(404, {"error": "Not found."})
                return
            self.send(200, result)
        except ModelError as exc:
            self.send(502, {"error": str(exc)})
        except (LabError, ValueError, TypeError, socket.timeout) as exc:
            self.send(400, {"error": str(exc)})

