"""Local web interface: HTTP transport for the API in api.py (decision 0038).

Loopback only, a token per run, the Host header checked against DNS rebinding, and no action that changes the system
(decision 0039). This module handles HTTP only; every action is defined and validated in api.py.
"""

from __future__ import annotations

import json
import os
import secrets
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from . import api
from . import document as doc
from .errors import WorkstationError
from .service import Service

ASSETS = Path(__file__).parent / "data" / "gui"
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
}
# Only these files are served, by exact name: no path from a request reaches the file system.
FILES = {"/": "index.html", **{f"/{p.name}": p.name for p in ASSETS.iterdir() if p.suffix in (".js", ".css")}}
MAX_BODY = doc.MAX_BYTES * 2
API = f"/api/v{api.API_VERSION}/"


def make_server(service: Service, port: int, token: str) -> HTTPServer:
    class Handler(BaseHTTPRequestHandler):
        timeout = 30

        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _send(self, status: int, content: bytes, kind: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cross-Origin-Opener-Policy", "same-origin")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; "
                "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
            )
            self.end_headers()
            try:
                self.wfile.write(content)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the browser closed the connection (a reload, a closed tab): nothing to report

        def _json(self, status: int, data: dict[str, Any]) -> None:
            self._send(status, json.dumps(data).encode(), "application/json")

        def _local(self) -> bool:
            # Rejects DNS rebinding: the browser must have addressed the loopback name itself.
            own = self.connection.getsockname()[1]
            return self.headers.get("Host") in (f"127.0.0.1:{own}", f"localhost:{own}")

        def do_GET(self) -> None:
            name = FILES.get(self.path)
            if not self._local() or name is None:
                self._json(404, {"error": "not_found"})
                return
            self._send(200, (ASSETS / name).read_bytes(), TYPES[Path(name).suffix])

        def do_POST(self) -> None:
            given = self.headers.get("X-WS-Token", "")
            if not self._local() or not secrets.compare_digest(given.encode(), token.encode()):
                self._json(403, {"error": "forbidden", "message": "open the link printed by 'workstation gui'"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 <= length <= MAX_BODY:
                    raise WorkstationError("limit_exceeded", "request too large")
                if not self.path.startswith(API):
                    raise WorkstationError("not_found", "unknown path")
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise WorkstationError("bad_request", "the request body must be a JSON object")
                self._json(200, api.handle(service, self.path[len(API) :], body))
            except WorkstationError as exc:
                self._json(404 if exc.code == "not_found" else 400, {"error": exc.code, "message": exc.message})
            except ValueError:
                self._json(400, {"error": "bad_request", "message": "invalid request"})
            except Exception:  # noqa: BLE001 - never a traceback in the terminal or the response
                self._json(500, {"error": "internal_error", "message": "unexpected error; see 'workstation report'"})

    class Server(HTTPServer):
        def handle_error(self, request: Any, client_address: Any) -> None:
            # A dropped connection is normal for a browser; anything else is reported in one line, not a traceback.
            error = sys.exc_info()[1]
            if not isinstance(error, (BrokenPipeError, ConnectionResetError)):
                print(f"request failed: {type(error).__name__}", file=sys.stderr, flush=True)

    return Server(("127.0.0.1", port), Handler)


def no_browser_reason() -> str | None:
    """Why no browser should be started here, or None. Without this, Python's webbrowser runs xdg-open, which on WSL
    and on machines without a desktop prints a screen of errors and still reports success (seen on the 1.0 gate)."""
    try:
        if "microsoft" in Path("/proc/version").read_text().lower():
            return "WSL: open the link in your Windows browser (WSL forwards 127.0.0.1 to Windows)."
    except OSError:
        pass
    if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return "No graphical session here: open the link in a browser (over SSH, forward the port first)."
    return None


def serve(service: Service, port: int, browser: bool = True) -> None:
    token = secrets.token_urlsafe(32)
    try:
        server = make_server(service, port, token)
    except OSError as exc:
        raise WorkstationError(
            "port_unavailable", f"cannot listen on 127.0.0.1:{port}: {exc.strerror}. Try another --port."
        ) from exc
    with server:
        link = f"http://127.0.0.1:{server.server_address[1]}/#{token}"
        print(f"Open {link}\nThe link is your key for this session: do not share it. Ctrl+C stops it.", flush=True)
        reason = no_browser_reason() if browser else None
        if reason:
            print(reason, flush=True)
        elif browser and not webbrowser.open(link):
            print("No browser could be opened; open the link yourself.", flush=True)
        server.serve_forever()
