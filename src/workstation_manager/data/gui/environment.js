// What is installed here, and capture of a profile from it: choose, review the proposal (decision 0043), save.
"use strict";
import { api, button, check, checked, el, say, table } from "./ui.js";

export async function environmentView(view, params, open) {
  const env = await api("environment");
  const name = el("input", { placeholder: "New profile name", maxLength: 80, ariaLabel: "New profile name" });
  const picks = el("div", { className: "grid" }, ...env.components
    .filter(c => c.status === "installed")
    .map(c => check(c.component, `${c.component} ${c.version} · ${c.ownership}${c.method !== "apt" ? ` · ${c.method}` : ""}`)));
  const personal = el("input", { type: "checkbox" });
  const stacks = el("input", { type: "checkbox", checked: true });
  const review = el("section", { ariaLabel: "Capture review" });

  const request = () => ({
    name: name.value, components: checked(picks), with_personal: personal.checked, stacks: stacks.checked
  });

  async function propose() {
    const sent = request();
    const proposal = await api("capture_proposal", sent);
    const doc = proposal.document;
    review.replaceChildren(
      el("h2", {}, `Review: profile “${doc.metadata.name}”`),
      // Exported documents leave out empty lists.
      (doc.stacks || []).length
        ? el("ul", {}, ...doc.stacks.map(s => el("li", {}, `Stack ${s.id}`,
          (s.include || []).length ? ` with ${s.include.join(", ")}` : "",
          (s.exclude || []).length ? ` without ${s.exclude.join(", ")}` : "")))
        : null,
      table(["Component", "Method", "Ownership", "Comes from"], proposal.components.map(c =>
        [c.component, c.method, c.ownership, c.stack ? `stack ${c.stack}` : "listed"])),
      el("h3", {}, "Settings, as they are now"),
      proposal.settings.length
        ? table(["Component", "Setting", "Value"], proposal.settings.map(s => [s.component, s.parameter, s.value]))
        : el("p", { className: "muted" }, "None."),
      ...proposal.notes.map(n => el("p", { className: "muted" }, n)),
      el("div", { className: "row" }, button("Save this profile", async () => {
        const result = await api("capture", sent);
        await open("Profiles", { profile: result.saved });
        say(`Saved “${result.saved}”. Nothing was installed.`);
      }, { className: "primary" })));
  }

  view.append(
    el("p", {}, `${env.platform.distribution} ${env.platform.release} (${env.platform.architecture})`),
    el("h2", {}, "Capture: choose what goes into a new profile"), picks,
    el("div", { className: "row" },
      el("label", {}, stacks, " Propose stacks"),
      el("label", {}, personal, " Keep personal values (name, e-mail)")),
    el("div", { className: "row" }, name, button("Review", propose, { className: "primary" })),
    review,
    el("details", {}, el("summary", {}, `${env.unrecognized.length} explicitly installed packages are not in the catalog (not exportable)`),
      el("div", { className: "grid" }, ...env.unrecognized.map(u => el("div", {}, u)))));
}
