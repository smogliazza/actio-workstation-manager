"""Profile migrations in memory (docs/decisions/0027).

The framework is exercised with a format version 0 that exists only here; the real v1 -> v2 step is tested in
test_parameters.py.
"""

from __future__ import annotations

import pytest

from workstation_manager import document as doc
from workstation_manager import migrations
from workstation_manager.errors import WorkstationError

# Test-only "version 0": the profile name sat at the top level and components were plain strings.
V0 = b"""schema_version: 0
kind: profile
name: legacy
target: {distributions: [{id: ubuntu, releases: ["26.04"]}], architectures: [amd64]}
components: [git, jq]
"""


def v0_to_v1(data: dict) -> dict:
    data["schema_version"] = 1
    data["metadata"] = {"name": data.pop("name")}
    data["components"] = [{"id": c} for c in data["components"]]
    return data


@pytest.fixture
def with_v0(monkeypatch):
    monkeypatch.setattr(migrations, "PROFILE_STEPS", {**migrations.PROFILE_STEPS, 0: v0_to_v1})


def test_older_document_is_migrated_in_memory(with_v0, tmp_path):
    path = tmp_path / "legacy.yaml"
    path.write_bytes(V0)
    profile = doc.read_profile(path)
    assert profile.schema_version == 2 and profile.metadata.name == "legacy"
    assert [c.id for c in profile.components] == ["git", "jq"]
    assert path.read_bytes() == V0  # the user's file is never rewritten


def test_migration_does_not_mutate_its_input():
    original = {"schema_version": 0, "kind": "profile", "name": "x", "components": ["git"]}
    snapshot = repr(original)
    migrated, applied = migrations.migrate_profile(original, 1, {0: v0_to_v1})
    assert applied == [0] and migrated["metadata"] == {"name": "x"} and repr(original) == snapshot


def test_current_document_is_untouched():
    data = {"schema_version": 1}
    assert migrations.migrate_profile(data, 1) == (data, [])


def test_chained_steps_run_in_order():
    steps = {
        0: lambda d: {**d, "schema_version": 1, "seen": ["0"]},
        1: lambda d: {**d, "schema_version": 2, "seen": [*d["seen"], "1"]},
    }
    migrated, applied = migrations.migrate_profile({"schema_version": 0}, 2, steps)
    assert applied == [0, 1] and migrated["seen"] == ["0", "1"]


@pytest.mark.parametrize(
    ("version", "message"),
    [(0, "no migration exists to version 2"), (3, "upgrade Workstation Manager"), (-3, "no migration exists")],
)
def test_unsupported_versions_are_refused(version, message):
    with pytest.raises(WorkstationError, match=message) as caught:
        doc.parse_profile(f"schema_version: {version}\nkind: profile\n".encode())
    assert caught.value.code == "unsupported_schema_version"


def test_a_step_must_produce_the_next_version():
    with pytest.raises(AssertionError, match="did not produce version 1"):
        migrations.migrate_profile({"schema_version": 0}, 1, {0: lambda d: d})


def test_migrated_document_is_still_validated_strictly(monkeypatch):
    steps = {**migrations.PROFILE_STEPS, 0: lambda d: {**d, "schema_version": 1, "surprise": True}}
    monkeypatch.setattr(migrations, "PROFILE_STEPS", steps)
    with pytest.raises(WorkstationError) as caught:
        doc.parse_profile(b"schema_version: 0\nkind: profile\nmetadata: {name: x}\n")
    assert caught.value.code == "schema_invalid"


def test_stored_profiles_go_through_the_same_migrations(with_v0, service):
    """Profiles in the state database are parsed like files, so older stored documents migrate on read."""
    service.store.save_profile(
        "legacy",
        '{"schema_version": 0, "kind": "profile", "name": "legacy", '
        '"target": {"distributions": [{"id": "ubuntu", "releases": ["26.04"]}], "architectures": ["amd64"]}, '
        '"components": ["git"]}',
    )
    assert service.get_profile("legacy").metadata.name == "legacy"
