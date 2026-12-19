// Import and export of profile files. Imported text is data: the server parses and validates it, nothing runs.
// Import can keep only part of a profile and leave out what this machine cannot use (decision 0044).
"use strict";
import { api, button, check, download, el, findings, profileSelect, say, table } from "./ui.js";

const PROBLEM = kind => !["ok", "deferred"].includes(kind);
const ids = input => input.value.split(/[\s,]+/).filter(Boolean);

export async function transferView(view) {
  const select = await profileSelect();
  const format = el("select", { ariaLabel: "Format" }, el("option", {}, "yaml"), el("option", {}, "json"));
  const snapshot = check("resolution", "include installed versions", true);
  const personal = check("personal", "include personal values (Git name and e-mail)");
  const text = el("textarea", { placeholder: "Paste a profile here, or open a file", spellcheck: false, ariaLabel: "Profile text" });
  const file = el("input", { type: "file", accept: ".yaml,.yml,.json", ariaLabel: "Open a profile file" });
  const only = el("input", { placeholder: "Only these stacks or components", ariaLabel: "Only" });
  const exclude = el("input", { placeholder: "Leave out these", ariaLabel: "Leave out" });
  const noSettings = check("without_settings", "leave out settings");
  const dropIncompatible = check("drop_incompatible", "leave out what this machine cannot install");
  const out = el("div");
  file.onchange = async () => {
    const picked = file.files[0];
    if (!picked) return;
    if (picked.size > 262144) { say("The file is larger than 256 KiB.", "error"); return; }
    text.value = await picked.text();
    format.value = picked.name.endsWith(".json") ? "json" : "yaml";
  };
  const show = async action => {
    const result = await api(action, {
      text: text.value, format: format.value, only: ids(only), exclude: ids(exclude),
      without_settings: noSettings.firstChild.checked, drop_incompatible: dropIncompatible.firstChild.checked
    });
    const problems = result.compatibility.filter(c => PROBLEM(c.kind));
    out.replaceChildren(
      table(["Component", "Method", "Status", "Installed", "Why", "Catalog"],
        result.components.map(c => [c.component, c.method, c.status, c.installed, c.reason, c.source])),
      problems.length ? el("h3", {}, "Compatibility with this machine") : null,
      problems.length ? table(["Component", "Problem", "Detail"], problems.map(c => [c.component, c.kind, c.detail])) : null,
      result.left_out.length ? el("h3", {}, "Left out") : null,
      result.left_out.length ? table(["What", "Why"], result.left_out.map(l => [l.what, l.why])) : null,
      findings(result.findings));
    if (result.saved) say(`Saved “${result.saved}”. Nothing on this machine was changed.`);
  };
  const compare = async () => {
    const result = await api("compare", { name: select.value, text: text.value, format: format.value });
    out.replaceChildren(result.same
      ? el("p", {}, `Same intent as “${select.value}”.`)
      : table(["Where", `“${select.value}”`, "This document"], result.differences.map(d => [d.where, d.left, d.right])));
  };
  const exportProfile = async () => {
    const result = await api("export", { name: select.value, format: format.value,
      resolution: snapshot.firstChild.checked, include_personal: personal.firstChild.checked });
    if (result.sensitive.length &&
        !confirm(`The name or description may contain: ${result.sensitive.join(", ")}. Export anyway?`)) return;
    text.value = result.text;
    download(result.text, `${select.value}.${format.value}`);
    say(result.omitted.length ? `Left out of the file (personal or secret): ${result.omitted.join(", ")}.` : "Exported.");
  };
  const saved = select.options.length > 0;
  view.append(el("h2", {}, "Export"),
    saved ? el("div", { className: "row" }, select, format, snapshot, personal, button("Export", exportProfile))
      : el("p", { className: "muted" }, "No saved profile yet."),
    el("h2", {}, "Import"), el("div", { className: "row" }, file),
    el("div", { className: "row" }, only, exclude, noSettings, dropIncompatible),
    el("div", { className: "row" },
      button("Preview", () => show("inspect")), button("Import", () => show("import"), { className: "primary" }),
      saved ? button("Compare with the selected profile", compare) : null),
    text, out);
}
