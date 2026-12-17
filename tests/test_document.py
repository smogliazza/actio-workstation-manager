import json
from pathlib import Path

import jsonschema
import pytest
import yaml

from workstation_manager import document as doc
from workstation_manager.errors import WorkstationError

ROOT = Path(__file__).parent.parent
EXAMPLE = (ROOT / "examples" / "backend-developer.yaml").read_text()


@pytest.mark.parametrize(
    ("text", "code"),
    [
        (EXAMPLE + "run: rm -rf /\n", "schema_invalid"),
        (EXAMPLE.replace("schema_version: 1", "schema_version: 2"), "unsupported_schema_version"),
        (EXAMPLE.replace("schema_version: 1", 'schema_version: "1"'), "schema_invalid"),
        (EXAMPLE.replace("name: Backend Developer", "name: a\n  name: b"), "parse_error"),
        (EXAMPLE.replace("name: Backend Developer", "name: &x a\n  description: *x"), "parse_error"),
        (EXAMPLE.replace("name: Backend Developer", "name: !!python/name:os.system x"), "parse_error"),
        (EXAMPLE + "---\nkind: profile\n", "parse_error"),
        (EXAMPLE.replace("id: build-essential", "id: git-"), "schema_invalid"),
        (EXAMPLE.replace("version: any", "version: 3.10"), "schema_invalid"),
        (EXAMPLE.replace("version: any", "version: '1; reboot'"), "schema_invalid"),
        (EXAMPLE.replace("name: Backend Developer", 'name: "a\\e[2J"'), "schema_invalid"),
        ("a: " + "[" * 40 + "]" * 40, "limit_exceeded"),
        ("#" * (doc.MAX_BYTES + 1), "limit_exceeded"),
        ("- just\n- a list\n", "schema_invalid"),
        ("? [a, b]\n: 1\n", "parse_error"),
    ],
)
def test_hostile_documents_are_rejected(text, code):
    with pytest.raises(WorkstationError) as caught:
        doc.parse_profile(text.encode())
    assert caught.value.code == code


@pytest.mark.parametrize("fmt", ["yaml", "json"])
def test_round_trip(fmt):
    profile = doc.parse_profile(EXAMPLE.encode())
    assert doc.parse_profile(doc.dump_profile(profile, fmt).encode(), fmt) == profile


def test_duplicate_json_key():
    with pytest.raises(WorkstationError, match="duplicate key"):
        doc.parse_profile(b'{"schema_version": 1, "schema_version": 1}', "json")


def test_published_schema_accepts_example():
    schema = json.loads((ROOT / "schemas" / "profile-v1.schema.json").read_text())
    jsonschema.validate(yaml.safe_load(EXAMPLE), schema)


def test_export_does_not_overwrite(tmp_path):
    profile = doc.parse_profile(EXAMPLE.encode())
    target = tmp_path / "p.yaml"
    doc.write_profile(profile, target)
    assert target.stat().st_mode & 0o777 == 0o600
    with pytest.raises(WorkstationError, match="exists"):
        doc.write_profile(profile, target)
    doc.write_profile(profile, target, force=True)
    assert list(tmp_path.iterdir()) == [target]


def test_sensitive_text_is_flagged():
    text = EXAMPLE.replace("Command-line and build tools.", "'password: hunter2, me@example.org'")
    assert {"password or secret", "email address"} <= set(doc.sensitive_findings(doc.parse_profile(text.encode())))
