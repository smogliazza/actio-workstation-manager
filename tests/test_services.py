"""Domain types and use-case modules (docs/decisions/0024); one observation per use case (audit finding B15)."""

from __future__ import annotations

import dataclasses
from collections import Counter

import pytest

from workstation_manager.adapters import Unreachable
from workstation_manager.catalog import Selected
from workstation_manager.domain import INSTALLED_BY_US, PREEXISTING, OwnershipRecord, Plan
from workstation_manager.services.inspection import Snapshot, ownership


class Calls:
    """Counts the commands a runner receives, by program and first argument."""

    def __init__(self, system) -> None:
        self.counts: Counter[str] = Counter()
        original = system.run

        def run(argv):
            self.counts[argv[0] if argv[0] == "dpkg-query" else " ".join(argv[:2])] += 1
            return original(argv)

        system.run = run


def test_plan_observes_each_package_once(service, system):
    system.installed["curl"] = "1.0-1"
    service.create_profile("p", [], ["git", "curl", "jq", "tree"])
    calls = Calls(system)
    service.build_plan("p")
    assert calls.counts == {"dpkg-query": 1, "apt-cache policy": 1, "apt-get --simulate": 1}


def test_apply_observes_before_once_and_after_once(service, system):
    service.create_profile("p", [], ["git", "jq"])
    plan = service.build_plan("p")
    calls = Calls(system)
    service.apply(plan.plan_id)
    # One observation for the recheck (also the "before" of the history), one after installing.
    assert calls.counts == {"dpkg-query": 2, "apt-cache policy": 1, "apt-get --simulate": 1}
    ops = service.store.history()[0]["operations"]
    assert [(o["package"], o["version_before"], o["version_after"]) for o in ops] == [
        ("git", "", "1.0-1"),
        ("jq", "", "1.0-1"),
    ]


def test_diff_observes_once_and_skips_unused_mechanisms(service, system):
    service.create_profile("p", [], ["git"])
    calls = Calls(system)
    service.diff("p")
    assert calls.counts == {"dpkg-query": 1}


def test_snapshot_reuses_candidates_comparisons_and_unreachable_errors(service, system):
    snap = Snapshot(service.context)
    calls = Calls(system)
    assert snap.candidate("apt", "git") == snap.candidate("apt", "git") == "1.0-1"
    assert snap.satisfies("2.43.0-1", [">=2.40"]) and snap.satisfies("2.43.0-1", [">=2.40"])
    assert calls.counts == {"apt-cache policy": 1, "dpkg --compare-versions": 1}

    class Offline:
        method = "apt"
        asked = 0

        def candidate(self, package):
            self.asked += 1
            raise Unreachable("no network")

    offline = Offline()
    service.context.adapters["apt"] = offline  # type: ignore[assignment]
    snap = Snapshot(service.context)
    for _ in range(2):
        with pytest.raises(Unreachable, match="no network"):
            snap.candidate("apt", "jq")
    assert offline.asked == 1


def test_snapshot_refresh_sees_changes(service, system):
    item = Selected(service.catalog.components["git"], service.catalog.components["git"].install[0], ())
    snap = Snapshot(service.context)
    assert snap.states([item])["apt", "git"].status == "missing"
    system.installed["git"] = "1.0-1"
    assert snap.states([item])["apt", "git"].status == "missing"  # same use case, same observation
    assert snap.refresh("apt", ["git"])["git"].version == "1.0-1"
    assert snap.state("apt", "git").status == "installed"


def test_ownership_is_typed_and_plans_are_immutable(service, system):
    system.installed["curl"] = "1.0-1"
    service.create_profile("p", [], ["git", "curl"])
    plan = service.build_plan("p")
    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.digest = "x"  # type: ignore[misc]
    assert isinstance(plan, Plan)
    service.apply(plan.plan_id)
    records = ownership(service.store)
    assert records["apt", "git"] == OwnershipRecord("git", "apt", "git", INSTALLED_BY_US, "1.0-1")
    assert records["apt", "curl"].ownership == PREEXISTING and records["apt", "curl"].key == ("apt", "curl")


def test_facade_exposes_the_shared_context(service):
    assert service.store is service.context.store and service.adapters is service.context.adapters
    assert service.catalog is service.context.catalog and service.home == service.context.home
