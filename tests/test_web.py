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
    assert call(url, "/api/state", {})[0] == 403
    assert call(url, "/api/state", {"X-WS-Token": "tok", "Host": "evil.example"})[0] == 403
    assert call(url, "/api/state", {"X-WS-Token": "tok"})[0] == 200


def test_there_is_no_apply_endpoint(url):
    status, data = call(url, "/api/apply", {"X-WS-Token": "tok"})
    assert status == 400 and data["error"] == "bad_request"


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
    assert call(url, "/api/state", token, b"not json")[0] == 400
    assert call(url, "/api/state", token, b"[1, 2]")[0] == 400
    assert call(url, "/state", token)[0] == 400
    status, data = call(url, "/api/state", {**token, "Content-Length": str(10**9)}, b"{}")
    assert status == 400 and data["error"] == "limit_exceeded"


def test_actions_through_the_api(url, system):
    token = {"X-WS-Token": "tok"}

    def api(action, **body):
        return call(url, "/api/" + action, token, json.dumps(body).encode())

    status, state = api("state")
    assert status == 200 and {s["id"] for s in state["stacks"]} >= {"cli-essentials"}
    assert api("create", name="w", stacks=[], components=["git"], include=[]) == (200, {"saved": "w"})
    assert api("create", name="x", stacks="git", components=[], include=[])[1]["error"] == "bad_request"
    status, plan = api("plan", name="w")
    assert status == 200 and plan["operations"][0]["package"] == "git" and not system.streamed
    assert api("diff", name="w")[1]["findings"][0]["code"] == "missing"
    status, exported = api("export", name="w", format="json", resolution=False)
    assert status == 200 and json.loads(exported["text"])["metadata"]["name"] == "w"
    assert exported["omitted"] == []
    text = exported["text"].replace('"name": "w"', '"name": "v"')
    status, preview = api("inspect", text=text, format="json")
    assert status == 200 and "saved" not in preview and preview["components"][0]["component"] == "git"
    assert api("import", text=text, format="json")[1]["saved"] == "v"
    assert api("import", text="schema_version: 9", format="yaml")[1]["error"] == "unsupported_schema_version"
    system.installed["git"] = "1.0-1"
    status, environment = api("environment")
    assert status == 200 and environment["components"][0]["component"] == "git"
    assert api("capture", name="c", components=["git"]) == (200, {"saved": "c"})
