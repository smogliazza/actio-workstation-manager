// What is installed here, and capture of a profile from it.
"use strict";
import { api, button, check, checked, el, say } from "./ui.js";

export async function environmentView(view, params, open) {
  const env = await api("environment");
  const name = el("input", { placeholder: "New profile name", maxLength: 80, ariaLabel: "New profile name" });
  const picks = el("div", { className: "grid" }, ...env.components
    .filter(c => c.status === "installed")
    .map(c => check(c.component, `${c.component} ${c.version} · ${c.ownership}${c.method !== "apt" ? ` · ${c.method}` : ""}`)));
  view.append(
    el("p", {}, `${env.platform.distribution} ${env.platform.release} (${env.platform.architecture})`),
    el("h2", {}, "Capture: choose what goes into a new profile"), picks,
    el("div", { className: "row" }, name, button("Save selection", async () => {
      const result = await api("capture", { name: name.value, components: checked(picks) });
      await open("Profiles", { profile: result.saved });
      say(`Saved “${result.saved}”.`);
    }, { className: "primary" })),
    el("details", {}, el("summary", {}, `${env.unrecognized.length} explicitly installed packages are not in the catalog (not exportable)`),
      el("div", { className: "grid" }, ...env.unrecognized.map(u => el("div", {}, u)))));
}
