"""Health checks of the tools Workstation Manager relies on."""

from __future__ import annotations

from ..domain import Finding
from .context import Context


def doctor(ctx: Context) -> list[Finding]:
    findings = []
    for tool in ("apt-get", "apt-cache", "dpkg-query", "sudo"):
        if ctx.runner.run([tool, "--version"]).code != 0:
            findings.append(Finding("tool_missing", f"{tool} is not usable"))
    if audit := ctx.runner.run(["dpkg", "--audit"]).out.strip():
        findings.append(Finding("dpkg_audit", audit))
    if reason := ctx.adapters["flatpak"].unavailable_reason():
        findings.append(Finding("flatpak", f"{reason} (Flatpak support is experimental)", "warning"))
    if not any(c.supports(ctx.platform) for c in ctx.catalog.components.values()):
        findings.append(Finding("platform_untested", "no catalog entry lists this distribution release"))
    return findings
