import json
import threading
import urllib.error
import urllib.request

import pytest

from workstation_manager.web import make_server


@pytest.fixture
def url(service):
    server = make_server(service, 0, "tok")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def call(url, path, headers, body=b"{}"):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(urllib.request.Request(url + path, body, headers, method="POST"), timeout=5) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


def test_token_and_host_are_required(url):
    assert call(url, "/api/v1/profiles", {})[0] == 403
    assert call(url, "/api/v1/profiles", {"X-WS-Token": "tok", "Host": "evil.example"})[0] == 403
    assert call(url, "/api/v1/profiles", {"X-WS-Token": "wrong"})[0] == 403
    assert call(url, "/api/v1/profiles", {"X-WS-Token": "tok"}) == (200, {"profiles": []})


def test_there_is_no_apply_or_remove_action(url):
    for action in ("apply", "remove", "state"):
        status, data = call(url, f"/api/v1/{action}", {"X-WS-Token": "tok"})
        assert status == 404 and data["error"] == "not_found"


def test_unversioned_api_is_gone(url):
    assert call(url, "/api/profiles", {"X-WS-Token": "tok"})[0] == 404


def raw(url, method, path, headers, body=None):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(urllib.request.Request(url + path, body, headers, method=method), timeout=5) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


def test_page_is_served_with_restrictive_headers(url):
    status, headers, body = raw(url, "GET", "/", {})
    assert status == 200 and b"<title>Workstation Manager</title>" in body
    assert "default-src 'none'" in headers["Content-Security-Policy"] and headers["Cache-Control"] == "no-store"
    assert raw(url, "GET", "/other", {})[0] == 404


def test_malformed_and_oversized_requests(url):
    token = {"X-WS-Token": "tok"}
    assert call(url, "/api/v1/profiles", token, b"not json")[0] == 400
    assert call(url, "/api/v1/profiles", token, b"[1, 2]")[0] == 400
    assert call(url, "/api/v1/profiles", token, b'{"unexpected": 1}')[0] == 400
    assert call(url, "/state", token)[0] == 404
    status, data = call(url, "/api/v1/profiles", {**token, "Content-Length": str(10**9)}, b"{}")
    assert status == 400 and data["error"] == "limit_exceeded"


def test_an_action_through_http(url, system):
    token = {"X-WS-Token": "tok"}
    body = json.dumps({"name": "w", "components": ["git"]}).encode()
    assert call(url, "/api/v1/create", token, body) == (200, {"saved": "w"})
    status, plan = call(url, "/api/v1/plan", token, b'{"name": "w"}')
    assert status == 200 and plan["apply_command"] == f"workstation apply {plan['plan_id']}"
    assert not system.streamed


def test_gui_opens_the_browser_unless_told_not_to(service, monkeypatch, capsys):
    from http.server import HTTPServer

    from workstation_manager import web

    opened: list[str] = []
    monkeypatch.setattr(web, "no_browser_reason", lambda: None)
    monkeypatch.setattr(HTTPServer, "serve_forever", lambda self: None)
    monkeypatch.setattr(web.webbrowser, "open", lambda url: opened.append(url) or True)
    web.serve(service, 0)
    out = capsys.readouterr().out
    assert len(opened) == 1 and opened[0] in out and opened[0].startswith("http://127.0.0.1:")
    assert "#" in opened[0] and "do not share it" in out
    web.serve(service, 0, browser=False)
    assert len(opened) == 1
    monkeypatch.setattr(web.webbrowser, "open", lambda url: False)
    web.serve(service, 0)
    assert "open the link yourself" in capsys.readouterr().out


def test_unexpected_errors_reveal_nothing(service, url, monkeypatch, capsys):
    def boom(*args, **kwargs):
        raise RuntimeError("secret detail /home/someone")

    monkeypatch.setattr("workstation_manager.api.handle", boom)
    status, data = call(url, "/api/v1/profiles", {"X-WS-Token": "tok"})
    assert status == 500 and data["error"] == "internal_error" and "secret" not in json.dumps(data)
    assert "secret" not in capsys.readouterr().err
    headers = raw(url, "GET", "/", {})[1]
    assert headers["Referrer-Policy"] == "no-referrer" and headers["Cross-Origin-Opener-Policy"] == "same-origin"


def test_no_browser_is_attempted_on_wsl_or_without_a_desktop(service, monkeypatch, capsys):
    from http.server import HTTPServer

    from workstation_manager import web

    monkeypatch.setattr(HTTPServer, "serve_forever", lambda self: None)
    monkeypatch.setattr(web.webbrowser, "open", lambda url: pytest.fail("a browser was started"))
    monkeypatch.setattr(web, "no_browser_reason", lambda: "WSL: open the link in your Windows browser.")
    web.serve(service, 0)
    assert "Windows browser" in capsys.readouterr().out
    monkeypatch.undo()
    monkeypatch.setattr(web.Path, "read_text", lambda self, *a, **k: "Linux version 6.6 (gcc) #1 SMP")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert "graphical session" in (web.no_browser_reason() or "")
    monkeypatch.setenv("DISPLAY", ":0")
    assert web.no_browser_reason() is None
    monkeypatch.setattr(web.Path, "read_text", lambda self, *a, **k: "Linux version 6.18-microsoft-standard-WSL2")
    assert "WSL" in (web.no_browser_reason() or "")


def test_a_dropped_connection_prints_no_traceback(url, capsys):
    import socket

    host, port = url.removeprefix("http://").split(":")
    for _ in range(3):
        sock = socket.create_connection((host, int(port)))
        sock.sendall(f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n\r\n".encode())
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\x01\x00\x00\x00\x00\x00\x00\x00")
        sock.close()  # reset at once, before the page is sent
    assert raw(url, "GET", "/", {})[0] == 200
    assert "Traceback" not in capsys.readouterr().err
