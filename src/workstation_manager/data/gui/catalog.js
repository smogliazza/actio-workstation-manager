// Catalog browser: search, filter by category, and the details of a component, including why it would be pulled
// in (its dependencies and the components that depend on it) and what it installs as root.
"use strict";
import { api, badge, catalog, el, table } from "./ui.js";

export async function catalogView(view, params) {
  const data = await catalog();
  const search = el("input", { type: "search", placeholder: "Search components", ariaLabel: "Search components" });
  const categories = [...new Set(data.components.map(c => c.category))].sort();
  const category = el("select", { ariaLabel: "Category" }, el("option", { value: "" }, "All categories"),
    ...categories.map(c => el("option", { value: c }, c)));
  const list = el("div", { className: "list", role: "listbox", ariaLabel: "Components" });
  const details = el("section", { ariaLabel: "Component details" });
  let current = params.component || "";

  function show(id) {
    current = id;
    for (const b of list.children) b.setAttribute("aria-current", b.dataset.id === id ? "true" : "false");
    details.replaceChildren(componentDetails(data, data.byId.get(id), show));
  }

  function fill() {
    const words = search.value.toLowerCase().split(/\s+/).filter(Boolean);
    const shown = data.components
      .filter(c => !category.value || c.category === category.value)
      .filter(c => words.every(w => `${c.id} ${c.name} ${c.category}`.toLowerCase().includes(w)))
      .sort((a, b) => a.name.localeCompare(b.name));
    list.replaceChildren(...shown.map(c => el("button", {
      type: "button", "data-id": c.id, role: "option", onclick: () => show(c.id)
    }, c.name, el("span", { className: "muted" }, ` · ${c.category}`))));
    if (!shown.length) list.append(el("p", { className: "muted" }, " No component matches."));
  }
  search.oninput = fill;
  category.onchange = fill;
  fill();
  view.append(el("p", { className: "muted" }, `${data.components.length} components and ${data.stacks.length} stacks` +
    ` for ${data.platform}.`), el("div", { className: "row" }, search, category),
  el("div", { className: "split" }, list, details), sourcesSection(await api("sources")));
  show(current && data.byId.has(current) ? current : data.components[0].id);
}

function links(ids, show) {
  if (!ids.length) return el("span", { className: "muted" }, "none");
  return el("span", {}, ...ids.flatMap((id, i) => [i ? ", " : "", el("a", {
    href: "#", onclick: e => { e.preventDefault(); show(id); } }, id)]));
}

export function componentDetails(data, c, show) {
  const methods = table(["Method", "Package", "From", "Runs as", "Remove keeps"], c.install.map((i, n) => [
    i.method + (n === 0 ? " (default)" : ""), el("code", {}, i.package), i.source,
    i.privileges === "root" ? badge("root (sudo)", "root") : "your user", i.removal.replaceAll("-", " ")]));
  const parameters = c.parameters.length ? table(["Parameter", "Type", "Description", ""], c.parameters.map(p => [
    el("code", {}, p.name), p.type + (p.values.length ? `: ${p.values.join(" | ")}` : ""), p.description,
    p.sensitivity === "public" ? "" : badge(p.sensitivity, p.sensitivity)])) : el("p", { className: "muted" },
    "No settings.");
  const homepage = c.homepage && c.homepage.startsWith("https://")
    ? el("a", { href: c.homepage, rel: "noopener noreferrer", target: "_blank" }, c.homepage) : null;
  return el("div", { className: "card" },
    el("h2", {}, c.name, " ", el("code", { className: "muted" }, c.id)),
    !c.supported ? el("p", { className: "warning" }, `Not listed for ${data.platform}.`) : null,
    el("p", {}, `Category: ${c.category}. License: ${c.license || "see the package's copyright file"}`,
      c.proprietary ? badge("proprietary", "personal") : null, sourceBadge(c.source)),
    c.root_refused.length ? el("p", { className: "warning" }, `Plans refuse its root parts (${c.root_refused.join(", ")}): ` +
      "its catalog source was added without --allow-root.") : null,
    homepage ? el("p", {}, "Homepage: ", homepage) : null,
    el("h3", {}, "How it is installed"), methods,
    el("h3", {}, "Dependencies"),
    el("p", {}, "Needs: ", links(c.dependencies, show)),
    el("p", {}, "Needed by: ", links(c.required_by, show)),
    c.conflicts.length ? el("p", {}, "Conflicts with: ", links(c.conflicts, show)) : null,
    el("p", {}, "In stacks: ", c.stacks.length ? c.stacks.map(s => `${s.stack} (${s.role})`).join(", ")
      : el("span", { className: "muted" }, "none")),
    el("h3", {}, "Settings"), parameters);
}

function sourceBadge(source) {
  if (source === "bundled") return null;
  return source.startsWith("remote:") ? badge(`catalog source: ${source.slice(7)}`) : badge(`custom: ${source}`);
}

// Read only: adding a source, updating it and granting root are trust decisions made in the terminal.
function sourcesSection(data) {
  const rows = data.sources.map(s => [s.name, el("code", {}, s.commit.slice(0, 12)),
    s.allow_root ? "root allowed" : "user only", s.url, `${s.files} file(s)`, s.updated]);
  return el("details", { open: data.problems.length > 0 },
    el("summary", {}, `Catalog sources: ${data.sources.length}`),
    ...data.problems.map(p => el("p", { className: "warning" }, p.message)),
    data.sources.length
      ? table(["Name", "Commit", "Trust", "Repository", "Files", "Updated"], rows)
      : el("p", { className: "muted" }, "None."),
    el("p", { className: "muted" }, "Add, update or remove sources in a terminal: workstation source --help"));
}
