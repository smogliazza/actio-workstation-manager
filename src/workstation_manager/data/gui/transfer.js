// Import and export of profile files. Imported text is data: the server parses and validates it, nothing runs.
"use strict";
import { api, button, check, download, el, findings, profileSelect, say, table } from "./ui.js";

export async function transferView(view) {
  const select = await profileSelect();
  const format = el("select", { ariaLabel: "Format" }, el("option", {}, "yaml"), el("option", {}, "json"));
  const snapshot = check("resolution", "include installed versions", true);
  const personal = check("personal", "include personal values (Git name and e-mail)");
  const text = el("textarea", { placeholder: "Paste a profile here, or open a file", spellcheck: false, ariaLabel: "Profile text" });
  const file = el("input", { type: "file", accept: ".yaml,.yml,.json", ariaLabel: "Open a profile file" });
  const out = el("div");
  file.onchange = async () => {
    const picked = file.files[0];
    if (!picked) return;
    if (picked.size > 262144) { say("The file is larger than 256 KiB.", "error"); return; }
    text.value = await picked.text();
    format.value = picked.name.endsWith(".json") ? "json" : "yaml";
  };
  const show = async action => {
    const result = await api(action, { text: text.value, format: format.value });
    out.replaceChildren(
      table(["Component", "Method", "Status", "Installed", "Why", "Catalog"],
        result.components.map(c => [c.component, c.method, c.status, c.installed, c.reason, c.source])),
      findings(result.findings));
    if (result.saved) say(`Saved “${result.saved}”. Nothing on this machine was changed.`);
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
  view.append(el("h2", {}, "Export"),
    select.options.length ? el("div", { className: "row" }, select, format, snapshot, personal, button("Export", exportProfile))
      : el("p", { className: "muted" }, "No saved profile yet."),
    el("h2", {}, "Import"), el("div", { className: "row" }, file,
      button("Preview", () => show("inspect")), button("Import", () => show("import"), { className: "primary" })),
    text, out);
}
