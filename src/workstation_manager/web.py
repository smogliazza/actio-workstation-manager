"""Local web interface. Loopback only, token protected, and it cannot apply changes."""

from __future__ import annotations

import json
import secrets
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from . import document as doc
from .errors import WorkstationError
from .service import Service

PAGE = Path(__file__).parent / "data" / "gui.html"
MAX_BODY = doc.MAX_BYTES * 2


def _strings(value: Any) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise WorkstationError("bad_request", "expected a list of strings")
    return value


def _preview(service: Service, profile: doc.Profile) -> dict[str, Any]:
    selection, rows = service.preview(profile)
    return {"name": profile.metadata.name, "components": rows, "findings": [asdict(f) for f in selection.findings]}


def handle(service: Service, action: str, body: dict[str, Any]) -> dict[str, Any]:
    if action == "state":
        return {
            "stacks": [s.model_dump(mode="json") for s in service.catalog.stacks.values()],
            "components": [
                {"id": c.id, "name": c.name, "category": c.category, "dependencies": c.dependencies}
                for c in service.catalog.components.values()
            ],
            "profiles": service.store.profile_names(),
            "history": service.store.history(10),
        }
    if action == "environment":
        return service.inspect()
    name = str(body.get("name", ""))
    if action == "create":
        saved = service.create_profile(
            name, _strings(body.get("stacks")), _strings(body.get("components")), _strings(body.get("include"))
        )
        return {"saved": saved}
    if action == "capture":
        return {"saved": service.capture(name, _strings(body.get("components")))}
    if action in ("inspect", "import"):
        fmt = "json" if body.get("format") == "json" else "yaml"
        profile = doc.parse_profile(str(body.get("text", "")).encode(), fmt)
        result = _preview(service, profile)
        if action == "import":
            result["saved"] = service.save_profile(profile)
        return result
    if action == "export":
        fmt = "json" if body.get("format") == "json" else "yaml"
        profile, omitted = service.export_with_omissions(
            name, bool(body.get("resolution", True)), body.get("include_personal") is True
        )
        return {
            "text": doc.dump_profile(profile, fmt),
            "sensitive": doc.sensitive_findings(profile),
            "omitted": omitted,
        }
    if action == "plan":
        return service.build_plan(name).to_dict()
    if action == "diff":
        return {"findings": [asdict(f) for f in service.diff(name)]}
    raise WorkstationError("bad_request", f"unknown action {action}")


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
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                "connect-src 'self'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(content)

        def _json(self, status: int, data: dict[str, Any]) -> None:
            self._send(status, json.dumps(data).encode(), "application/json")

        def _local(self) -> bool:
            # Rejects DNS rebinding: the browser must have addressed the loopback name itself.
            own = self.connection.getsockname()[1]
            return self.headers.get("Host") in (f"127.0.0.1:{own}", f"localhost:{own}")

        def do_GET(self) -> None:
            if not self._local() or self.path != "/":
                self._json(404, {"error": "not_found"})
                return
            self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")

        def do_POST(self) -> None:
            given = self.headers.get("X-WS-Token", "")
            if not self._local() or not secrets.compare_digest(given.encode(), token.encode()):
                self._json(403, {"error": "forbidden", "message": "open the link printed by 'workstation gui'"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 <= length <= MAX_BODY:
                    raise WorkstationError("limit_exceeded", "request too large")
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict) or not self.path.startswith("/api/"):
                    raise WorkstationError("bad_request", "invalid request")
                self._json(200, handle(service, self.path[5:], body))
            except WorkstationError as exc:
                self._json(400, {"error": exc.code, "message": exc.message})
            except ValueError:
                self._json(400, {"error": "bad_request", "message": "invalid request"})

    return HTTPServer(("127.0.0.1", port), Handler)


def serve(service: Service, port: int) -> None:
    token = secrets.token_urlsafe(32)
    try:
        server = make_server(service, port, token)
    except OSError as exc:
        raise WorkstationError(
            "port_unavailable", f"cannot listen on 127.0.0.1:{port}: {exc.strerror}. Try another --port."
        ) from exc
    with server:
        print(f"Open http://127.0.0.1:{server.server_address[1]}/#{token}\nCtrl+C stops it.", flush=True)
        server.serve_forever()
