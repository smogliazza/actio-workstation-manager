// Plan review: what would change, grouped, what runs as root, what is deferred or blocked, and the command to apply
// it in a terminal. The page cannot apply (decision 0039).
"use strict";
import { api, badge, button, el, findings, profileSelect, say, table } from "./ui.js";

export async function planView(view, params) {
  const select = await profileSelect(params.profile);
  const out = el("div");
  if (!select.options.length) {
    view.append(el("p", {}, "No saved profile yet. Create one in the Profiles tab."));
    return;
  }
  const prune = el("input", { type: "checkbox" });
  const plan = async () =>
    out.replaceChildren(planReport(await api("plan", { name: select.value, prune: prune.checked })));
  const drift = async () => {
    const result = await api("diff", { name: select.value });
    out.replaceChildren(el("h2", {}, "Drift"), result.findings.length ? findings(result.findings)
      : el("p", {}, "No drift: this machine matches the profile."));
  };
  view.append(el("div", { className: "row" }, select,
    el("label", {}, prune, " Also remove what is no longer requested"),
    button("Plan", plan, { className: "primary" }), button("Check drift", drift)), out);
  if (params.profile) await plan();
}

export function planReport(plan) {
  const requested = new Map(plan.operations.map(o => [`${o.method}:${o.package}`, o]));
  const pruned = new Map(plan.removals.map(o => [`${o.method}:${o.package}`, o]));
  const packages = plan.changes.map(c => {
    const key = `${c.method}:${c.package}`, op = requested.get(key), gone = pruned.get(key);
    const why = gone ? `${gone.component} (no longer requested)`
      : op ? op.component + (op.source !== "bundled" ? ` (custom: ${op.source})` : "")
      : el("span", { className: "muted" }, "dependency");
    return [c.action, c.method, el("code", {}, c.package), c.version, why];
  });
  const settings = plan.settings.map(s => [s.module, el("code", {}, s.key), s.before, s.after,
    s.sensitivity === "public" ? "" : badge(s.sensitivity, s.sensitivity)]);
  const nothing = !plan.changes.length && !plan.settings.length && !plan.adopt.length && !plan.settings_adopt.length &&
    !plan.restores.length;
  const command = el("code", { className: "mono" }, plan.apply_command);
  const copy = button("Copy command", async () => {
    await navigator.clipboard.writeText(plan.apply_command);
    say("Copied. Paste it in a terminal; sudo asks for your password there.");
  });
  return el("div", {},
    el("h2", {}, `Plan for “${plan.profile}”`, plan.plan_id ? el("span", { className: "muted" }, ` · ${plan.plan_id}`) : null),
    findings(plan.findings),
    plan.blocked ? el("p", { className: "error" }, "This plan is blocked: fix the errors above, then plan again.") : null,
    packages.length ? el("div", {}, el("h3", {}, "Packages"), table(["Action", "Method", "Package", "Version", "For"], packages)) : null,
    settings.length ? el("div", {}, el("h3", {}, "Settings"), table(["Module", "Setting", "Now", "After", ""], settings)) : null,
    plan.restores.length ? el("p", {}, `Settings Workstation Manager changed are restored for: ${plan.restores.join(", ")}.`) : null,
    plan.adopt.length || plan.settings_adopt.length ? el("div", {}, el("h3", {}, "Already as wanted"),
      el("p", { className: "muted" }, "Apply records these as preexisting: they are never removed or restored by Workstation Manager."),
      el("p", {}, [...plan.adopt.map(o => `${o.component} ${o.version}`),
        ...plan.settings_adopt.map(s => `${s.module} ${s.key}`)].join(", "))) : null,
    plan.deferred.length ? el("div", {}, el("h3", {}, "Deferred"), ...plan.deferred.map(d => el("p", { className: "warning" }, d))) : null,
    plan.privileged.length ? el("p", {}, badge("root", "root"), ` Runs as root through sudo: ${plan.privileged.join(", ")}.`) : null,
    plan.blocked ? null : nothing ? el("p", {}, "Nothing to change: this machine already matches the profile.")
      : el("div", { className: "card" }, el("p", {}, "To apply, run this in a terminal:"),
        el("div", { className: "row" }, command, copy),
        el("p", { className: "muted" }, "It checks the system again first and refuses if anything changed since this plan.")));
}
