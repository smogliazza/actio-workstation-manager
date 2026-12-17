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
