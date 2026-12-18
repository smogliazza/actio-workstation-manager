"""Health checks of the tools Workstation Manager relies on."""

from __future__ import annotations

from ..domain import EXPERIMENTAL, Finding
from .context import Context


def doctor(ctx: Context) -> list[Finding]:
    findings = []
    for tool in ("apt-get", "apt-cache", "dpkg-query", "sudo"):
        if ctx.runner.run([tool, "--version"]).code != 0:
            findings.append(Finding("tool_missing", f"{tool} is not usable"))
    if audit := ctx.runner.run(["dpkg", "--audit"]).out.strip():
        findings.append(Finding("dpkg_audit", audit))
    for method, adapter in ctx.adapters.items():
        if reason := adapter.unavailable_reason():
            label = adapter.capabilities.label
            suffix = f" ({label} support is experimental)" if method in EXPERIMENTAL else ""
            findings.append(Finding(method, f"{reason}{suffix}", "warning"))
    if not any(c.supports(ctx.platform) for c in ctx.catalog.components.values()):
        findings.append(Finding("platform_untested", "no catalog entry lists this distribution release"))
    return findings
