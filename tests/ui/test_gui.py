"""The GUI page in a real browser (headless Chromium through Playwright), against a real server on the fake system.

Skipped when Playwright or its browser is missing; CI installs both (job "GUI in Chromium"). Locally:
pip install -e '.[dev,ui-test]' && python -m playwright install chromium-headless-shell
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator

import pytest

from workstation_manager.web import make_server

sync_api = pytest.importorskip("playwright.sync_api")
TOKEN = "ui-test-token"


@pytest.fixture(scope="module")
def browser() -> Iterator[object]:
    with sync_api.sync_playwright() as p:
        try:
            launched = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001  # browser not installed
            pytest.skip(f"Chromium for Playwright is not installed: {exc}")
        yield launched
        launched.close()


@pytest.fixture
def gui(service, browser):
    server = make_server(service, 0, TOKEN)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    context = browser.new_context()  # type: ignore[attr-defined]
    context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
    page = context.new_page()
    requests: list[str] = []
    errors: list[str] = []
    page.on("request", lambda r: requests.append(r.url.removeprefix(base)))
    page.on("pageerror", lambda e: errors.append(str(e)))
    # HTTP errors are part of some tests; any other console error or uncaught exception fails the test.
    page.on(
        "console", lambda m: errors.append(m.text) if m.type == "error" and "Failed to load" not in m.text else None
    )
    page.goto(f"{base}/#{TOKEN}")
    yield page, requests, errors
    assert errors == [], errors
    allowed = {"/", "/app.css"}
    assert all(r in allowed or r.endswith(".js") or r.startswith("/api/v1/") for r in requests), requests
    context.close()
    server.shutdown()
    server.server_close()


def tab(page, name: str) -> None:
    page.get_by_role("navigation").get_by_role("button", name=name, exact=True).click()


def test_catalog_search_and_dependency_explanation(gui):
    page, _, _ = gui
    tab(page, "Catalog")
    page.get_by_label("Search components").fill("venv")
    page.locator("[data-id=python3-venv]").click()
    details = page.get_by_label("Component details")
    sync_api.expect(details).to_contain_text("Needs: python3")
    details.get_by_role("link", name="python3").click()
    sync_api.expect(details).to_contain_text("Needed by:")
    sync_api.expect(details).to_contain_text("python3-venv")
    tab(page, "Catalog")
    page.get_by_label("Search components").fill("git")
    page.locator("[data-id=git]").click()
    sync_api.expect(details).to_contain_text("root (sudo)")
    sync_api.expect(details).to_contain_text("personal")


def test_catalog_shows_remote_sources_and_refused_root_parts(gui, service):
    """A catalog source recorded in state (as `workstation source add` leaves it), without the root grant."""
    import hashlib

    commit = "ab" * 20
    text = (
        "schema_version: 3\ncomponents:\n- id: cowsay\n  name: Cowsay\n  category: community\n  license: GPL-3.0-only\n"
        "  platforms: [{distribution: ubuntu, releases: ['26.04']}]\n  install: [{method: apt, package: cowsay, "
        "source: ubuntu-archive, privileges: root, removal: keeps-configuration, verification: dpkg-status}]\n"
    )
    folder = service.home / "catalogs" / "community" / commit
    folder.mkdir(parents=True)
    (folder / "a.yaml").write_text(text)
    digest = hashlib.sha256(text.encode()).hexdigest()
    service.store.save_catalog_source(
        "community", "https://example.org/c.git", commit, "catalog", False, {"a.yaml": digest}
    )
    service.reload_catalog()
    page, _, _ = gui
    page.reload()
    tab(page, "Catalog")
    page.get_by_label("Search components").fill("cowsay")
    page.locator("[data-id=cowsay]").click()
    details = page.get_by_label("Component details")
    sync_api.expect(details).to_contain_text("catalog source: community@abababa")
    sync_api.expect(details).to_contain_text("Plans refuse its root parts (apt package cowsay)")
    page.get_by_text("Catalog sources: 1").click()
    sync_api.expect(page.get_by_role("main")).to_contain_text("user only")
    sync_api.expect(page.get_by_role("main")).to_contain_text("https://example.org/c.git")


def test_compose_a_profile_with_settings_preview_and_save(gui, service):
    page, _, _ = gui
    sync_api.expect(page.get_by_role("heading", name="New profile")).to_be_visible()
    page.get_by_label("Profile name").fill("dev")
    page.get_by_label("Use stack CLI essentials").check()
    page.get_by_label("Tree").uncheck()  # a recommended member left out
    page.get_by_label("Add a component").fill("git")
    page.get_by_role("button", name="Add", exact=True).click()
    page.get_by_text("Settings (4)").click()
    page.get_by_label("default_branch").fill("main")
    page.get_by_role("button", name="Add alias").click()
    page.get_by_label("aliases name 1").fill("st")
    page.get_by_label("aliases value 1").fill("status --short")
    page.get_by_label("Add a component").fill("python3-venv")
    page.get_by_label("Add a component").press("Enter")
    page.get_by_role("button", name="Preview").click()
    sync_api.expect(page.get_by_role("cell", name="needed by python3-venv")).to_be_visible()
    page.get_by_role("button", name="Save", exact=True).click()
    sync_api.expect(page.locator("#message")).to_contain_text("Saved “dev”")
    stored = service.get_profile("dev")
    assert [(s.id, s.exclude) for s in stored.stacks] == [("cli-essentials", ["tree"])]
    git = next(c for c in stored.components if c.id == "git")
    assert git.parameters == {"default_branch": "main", "aliases": {"st": "status --short"}}


def test_invalid_input_is_reported_not_saved(gui, service):
    page, _, _ = gui
    page.get_by_label("Profile name").fill("bad")
    page.get_by_label("Add a component").fill("git")
    page.get_by_role("button", name="Add", exact=True).click()
    page.get_by_label("Version constraint for Git").fill("not a version")
    page.get_by_role("button", name="Save", exact=True).click()
    sync_api.expect(page.locator("#message.error")).to_contain_text("[")
    assert service.store.profile("bad") is None


def test_plan_review_shows_command_and_root_notice(gui, service, system):
    page, _, _ = gui
    service.create_profile("w", [], ["git"])
    tab(page, "Plan")
    page.get_by_role("main").get_by_role("button", name="Plan", exact=True).click()
    sync_api.expect(page.get_by_text("To apply, run this in a terminal:")).to_be_visible()
    command = page.locator("code.mono").inner_text()
    assert command.startswith("workstation apply ") and not system.streamed
    sync_api.expect(page.get_by_text("Runs as root through sudo: APT.")).to_be_visible()
    page.get_by_role("button", name="Copy command").click()
    assert page.evaluate("navigator.clipboard.readText()") == command
    page.get_by_role("button", name="Check drift").click()
    sync_api.expect(page.get_by_text("[missing]")).to_be_visible()


def test_edit_existing_profile_and_delete(gui, service):
    page, _, _ = gui
    service.create_profile("old", [], ["jq"])
    tab(page, "Profiles")
    page.locator("[data-name=old]").click()
    page.wait_for_load_state("networkidle")
    sync_api.expect(page.get_by_role("heading", name="Edit “old”")).to_be_visible()
    page.get_by_label("Description").fill("tools")
    page.get_by_role("button", name="Save", exact=True).click()
    sync_api.expect(page.locator("#message")).to_contain_text("Saved “old”")
    assert service.get_profile("old").metadata.description == "tools"
    page.once("dialog", lambda d: d.accept())
    page.get_by_role("button", name="Delete").click()
    sync_api.expect(page.locator("#message")).to_contain_text("Deleted “old”")
    assert service.store.profile("old") is None


def test_export_and_import(gui, service):
    page, _, _ = gui
    service.create_profile("x", [], ["git"])
    tab(page, "Import / Export")
    with page.expect_download() as download:
        page.get_by_role("main").get_by_role("button", name="Export", exact=True).click()
    assert download.value.suggested_filename == "x.yaml"
    text = page.get_by_label("Profile text").input_value().replace("name: x", "name: y")
    page.get_by_label("Profile text").fill(text)
    page.get_by_role("main").get_by_role("button", name="Import", exact=True).click()
    sync_api.expect(page.locator("#message")).to_contain_text("Saved “y”")
    assert service.store.profile("y") is not None


def test_page_works_with_the_api_only(gui):
    """No inline script or style is needed (the CSP forbids them), and the page talks only to /api/v1."""
    page, requests, _ = gui
    for name in ("Catalog", "Plan", "Import / Export", "Environment", "Runs", "Diagnostics", "Profiles"):
        tab(page, name)
        page.wait_for_load_state("networkidle")
    assert any(r == "/api/v1/catalog" for r in requests)
    assert json.loads(page.evaluate("JSON.stringify(document.querySelectorAll('script:not([src])').length)")) == 0


def test_runs_follow_a_run_in_progress(gui, service):
    import fcntl

    page, _, _ = gui
    run = service.store.start_run("apply", "abc123")
    name = f"20261219T120000+0000-apply-{run}.log"
    logs = service.home / "logs"
    logs.mkdir(exist_ok=True)
    (logs / name).write_text("$ sudo apt-get install ripgrep\nUnpacking ripgrep ...\n")
    service.store.set_run_log(run, name)
    with (service.home / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # as `workstation apply` holds it
        tab(page, "Runs")
        sync_api.expect(page.get_by_text("following the log")).to_be_visible()
        sync_api.expect(page.get_by_label("Log")).to_contain_text("Unpacking ripgrep")
        with (logs / name).open("a") as log:
            log.write("Setting up ripgrep ...\n")
        service.store.record_operation(run, "ripgrep", "apt", "ripgrep", "install", "-", "15.1.0-1", "success")
        service.store.finish_run(run, "success")
    sync_api.expect(page.get_by_label("Log")).to_contain_text("Setting up ripgrep", timeout=10_000)
    sync_api.expect(page.get_by_label("Run details")).to_contain_text("success")
    sync_api.expect(page.get_by_role("cell", name="15.1.0-1")).to_be_visible()


def test_an_interrupted_run_is_called_so(gui, service):
    page, _, _ = gui
    service.store.start_run("remove", "jq")  # left "running", but nothing holds the lock
    tab(page, "Runs")
    sync_api.expect(page.get_by_text("This run stopped before it finished")).to_be_visible()
    sync_api.expect(page.get_by_text("No log for this run.")).to_be_visible()


def test_diagnostics_and_report_download(gui):
    page, _, _ = gui
    tab(page, "Diagnostics")
    sync_api.expect(page.get_by_text("No problems found.")).to_be_visible()
    with page.expect_download() as download:
        page.get_by_role("button", name="Download report").click()
    path = download.value.path()
    assert json.loads(open(path).read())["report"] == "workstation-manager diagnostics"


def test_capture_shows_a_proposal_before_saving(gui, service, system):
    for package in ("git", "curl", "jq"):
        system.installed[package] = "1.0-1"
    page, _, _ = gui
    tab(page, "Environment")
    main = page.get_by_role("main")
    for component in ("git", "curl", "jq"):
        main.get_by_label(component, exact=False).first.check()
    main.get_by_label("New profile name").fill("captured")
    main.get_by_role("button", name="Review").click()
    review = page.get_by_label("Capture review")
    sync_api.expect(review).to_contain_text("Stack cli-essentials without tree, unzip")
    sync_api.expect(review).to_contain_text("stack cli-essentials")
    assert "captured" not in service.store.profile_names()
    review.get_by_role("button", name="Save this profile").click()
    sync_api.expect(page.get_by_role("status")).to_contain_text("Saved “captured”")
    assert service.get_profile("captured").stacks[0].id == "cli-essentials"


def test_import_with_options_and_compare(gui, service):
    service.create_profile("mine", [], ["git"])
    page, _, _ = gui
    tab(page, "Import / Export")
    main = page.get_by_role("main")
    text = (
        "schema_version: 2\nkind: profile\nmetadata: {name: other}\n"
        "target: {distributions: [{id: ubuntu, releases: ['26.04']}], architectures: [amd64]}\n"
        "components: [{id: git}, {id: fish}]\n"
    )
    main.get_by_label("Profile text").fill(text)
    main.get_by_role("button", name="Compare with the selected profile").click()
    sync_api.expect(main).to_contain_text("component fish")
    main.get_by_role("button", name="Preview").click()
    sync_api.expect(main).to_contain_text("package_unavailable")
    main.get_by_label("leave out what this machine cannot install").check()
    main.get_by_role("button", name="Import", exact=True).click()
    sync_api.expect(main).to_contain_text("Left out")
    sync_api.expect(page.get_by_role("status")).to_contain_text("Saved “other”")
    assert [c.id for c in service.get_profile("other").components] == ["git"]


def test_plan_with_prune_lists_removals_and_drift_shows_fixes(gui, service, system):
    service.create_profile("p", [], ["git", "jq"])
    service.apply(service.build_plan("p").plan_id)
    service.create_profile("p", [], ["git"], replace=True)
    page, _, _ = gui
    tab(page, "Plan")
    main = page.get_by_role("main")
    main.get_by_role("button", name="Check drift").click()
    sync_api.expect(main).to_contain_text("Fix: workstation remove jq")
    main.get_by_label("Also remove what is no longer requested").check()
    main.get_by_role("button", name="Plan", exact=True).click()
    sync_api.expect(main).to_contain_text("jq (no longer requested)")
    sync_api.expect(main).to_contain_text("workstation apply")
    assert "jq" in system.installed  # the page applies nothing


UNNAMED = """() => [...document.querySelectorAll("input, select, textarea, button, a[href]")]
  .filter(e => e.offsetParent !== null || e.type === "file")
  .filter(e => {
    const by = (e.getAttribute("aria-labelledby") || "").split(" ")
      .map(i => document.getElementById(i)).filter(Boolean);
    const name = e.getAttribute("aria-label") || by.map(n => n.textContent).join(" ") || e.closest("label")?.textContent
      || (e.id && document.querySelector(`label[for="${e.id}"]`)?.textContent)
      || (["BUTTON", "A"].includes(e.tagName) ? e.textContent : "") || e.title;
    return !(name || "").trim();
  })
  .map(e => e.outerHTML.slice(0, 120))"""


def test_every_control_has_an_accessible_name_and_focus_follows_the_section(gui, service, system):
    page, _, _ = gui
    system.installed["git"] = "1:2.53.0-1"
    service.create_profile("a11y", ["cli-essentials"], ["git"])
    page.reload()
    for name in ("Catalog", "Profiles", "Plan", "Import / Export", "Environment", "Runs", "Diagnostics"):
        tab(page, name)
        sync_api.expect(page.locator("#view")).to_be_focused()
        sync_api.expect(page.get_by_role("main")).to_have_attribute("aria-label", name)
        assert page.evaluate(UNNAMED) == [], name
    tab(page, "Profiles")
    page.get_by_role("button", name="a11y").click()
    sync_api.expect(page.get_by_label("Profile name")).to_have_value("a11y")
    assert page.evaluate(UNNAMED) == []
    page.reload()
    sync_api.expect(page.get_by_label("Profile name")).to_be_visible()
    page.keyboard.press("Tab")
    sync_api.expect(page.get_by_role("link", name="Skip to content")).to_be_focused()
    page.keyboard.press("Enter")
    sync_api.expect(page.locator("#view")).to_be_focused()


def test_errors_are_announced_as_alerts(gui):
    page, _, _ = gui
    page.evaluate("import('/ui.js').then(m => m.say('boom', 'error'))")
    sync_api.expect(page.locator("#message")).to_have_attribute("role", "alert")
    page.evaluate("import('/ui.js').then(m => m.say('done'))")
    sync_api.expect(page.locator("#message")).to_have_attribute("role", "status")


def test_a_missing_or_old_key_is_explained(gui, browser):
    page, _, _ = gui
    base = page.url.split("#")[0]
    page.goto(base)
    page.reload()
    sync_api.expect(page.locator("#message")).to_contain_text("including the part after #")
    sync_api.expect(page.get_by_role("navigation").get_by_role("button")).to_have_count(0)
    page.goto(base + "#an-old-key")
    page.reload()
    sync_api.expect(page.locator("#message")).to_contain_text("links from earlier runs stop working")
