// Profile composer and editor: stacks with their optional and recommended members, components with install method,
// version constraint and typed settings. The page builds a profile document (format 2) and the server validates it
// exactly like an imported file.
"use strict";
import { api, badge, button, catalog, el, findings, say, table } from "./ui.js";

const MASK = "<secret>";

export async function profilesView(view, params, open) {
  const data = await catalog();
  const { profiles } = await api("profiles");
  const list = el("div", { className: "list", ariaLabel: "Saved profiles" });
  const editor = el("section", { ariaLabel: "Profile editor" });

  async function select(name) {
    for (const b of list.querySelectorAll("button")) b.setAttribute("aria-current", b.dataset.name === name ? "true" : "false");
    const document = name ? (await api("profile_get", { name })).document : blank(data);
    editor.replaceChildren(profileEditor(data, document, Boolean(name), open));
  }
  list.append(button("+ New profile", () => select(""), { className: "primary" }),
    ...profiles.map(p => el("button", { type: "button", "data-name": p, onclick: () => select(p).catch(e => say(e.message, "error")) }, p)));
  view.append(el("div", { className: "split" }, el("div", {}, list,
    el("p", { className: "muted" }, "Saving a profile changes nothing on this machine. Plan it to see what would change.")),
  editor));
  await select(params.profile && profiles.includes(params.profile) ? params.profile : profiles[0] || "");
}

function blank(data) {
  const [distribution, release, architecture] = data.platform.split(" ");
  return {
    schema_version: 2, kind: "profile", metadata: { name: "", description: "" },
    target: { distributions: [{ id: distribution, releases: [release] }], architectures: [architecture] },
    stacks: [], components: [],
  };
}

function profileEditor(data, original, existing, open) {
  const doc = structuredClone(original);
  doc.stacks ??= [];
  doc.components ??= [];
  const name = el("input", { value: doc.metadata.name, placeholder: "my-workstation", maxLength: 80, ariaLabel: "Profile name" });
  const description = el("input", { value: doc.metadata.description || "", maxLength: 500, size: 50,
    placeholder: "What this profile is for", ariaLabel: "Description" });
  const stacks = el("div");
  const components = el("div");
  const result = el("div");

  // -- stacks
  function drawStacks() {
    stacks.replaceChildren(...data.stacks.map(stack => {
      const ref = doc.stacks.find(s => s.id === stack.id);
      const use = el("input", { type: "checkbox", checked: Boolean(ref), ariaLabel: `Use stack ${stack.name}` });
      use.onchange = () => {
        if (use.checked) doc.stacks.push({ id: stack.id, version: stack.version, include: [], exclude: [] });
        else doc.stacks = doc.stacks.filter(s => s.id !== stack.id);
        drawStacks();
      };
      const box = el("div", { className: "card" }, el("label", {}, use, " ", el("strong", {}, stack.name),
        el("span", { className: "muted" }, ` (${stack.id})`)));
      if (ref) {
        ref.include ??= []; ref.exclude ??= [];
        if (ref.version !== stack.version) box.append(el("p", { className: "warning" },
          `This profile was made with version ${ref.version} of the stack; the catalog has ${stack.version}.`));
        box.append(el("p", {}, "Always installed: ", stack.required.join(", ") || "none"));
        const member = (id, on, toggle) => {
          const input = el("input", { type: "checkbox", checked: on });
          input.onchange = () => toggle(input.checked);
          return el("label", {}, input, " " + (data.byId.get(id)?.name || id));
        };
        if (stack.recommended.length) box.append(el("p", {}, "Recommended (untick to leave out):"),
          el("div", { className: "grid" }, ...stack.recommended.map(id => member(id, !ref.exclude.includes(id), on => {
            ref.exclude = on ? ref.exclude.filter(x => x !== id) : [...ref.exclude, id];
          }))));
        if (stack.optional.length) box.append(el("p", {}, "Optional (tick to add):"),
          el("div", { className: "grid" }, ...stack.optional.map(id => member(id, ref.include.includes(id), on => {
            ref.include = on ? [...ref.include, id] : ref.include.filter(x => x !== id);
          }))));
      }
      return box;
    }));
  }

  // -- components
  function drawComponents() {
    const rows = doc.components.map((item, index) => componentRow(data, item, () => {
      doc.components.splice(index, 1);
      drawComponents();
    }));
    const picker = el("input", { placeholder: "Add a component (type to search)", ariaLabel: "Add a component",
      list: "component-ids", size: 34 });
    const options = el("datalist", { id: "component-ids" }, ...data.components
      .filter(c => !doc.components.some(i => i.id === c.id))
      .map(c => el("option", { value: c.id }, `${c.name} (${c.category})`)));
    const add = () => {
      const id = picker.value.trim();
      if (!data.byId.has(id)) { say(`No component with id ${id}`, "error"); return; }
      doc.components.push({ id });
      drawComponents();
    };
    picker.onkeydown = e => { if (e.key === "Enter") add(); };
    components.replaceChildren(...rows, el("div", { className: "row" }, picker, options,
      el("button", { type: "button", onclick: add }, "Add")));
  }

  function current() {
    const out = structuredClone(doc);
    out.metadata = { name: name.value.trim(), description: description.value.trim() };
    out.stacks = out.stacks.map(s => ({ id: s.id, version: s.version,
      ...(s.include?.length ? { include: s.include } : {}), ...(s.exclude?.length ? { exclude: s.exclude } : {}) }));
    out.components = out.components.map(c => {
      const item = { id: c.id };
      if (c.method) item.method = c.method;
      if (c.version && c.version !== "any") item.version = c.version;
      const parameters = Object.fromEntries(Object.entries(c.parameters || {}).filter(([, v]) => v !== undefined));
      if (Object.keys(parameters).length) item.parameters = parameters;
      return item;
    });
    if (!out.metadata.description) delete out.metadata.description;
    return out;
  }

  const save = async () => {
    const document = current();
    const replace = existing && document.metadata.name === original.metadata.name;
    const { saved } = await api("profile_save", { document, replace });
    await open("Profiles", { profile: saved });
    say(`Saved “${saved}”. Nothing on this machine was changed.`);
  };
  const preview = async () => {
    const answer = await api("inspect", { text: JSON.stringify(current()), format: "json" });
    result.replaceChildren(el("h3", {}, "What this profile installs here"),
      table(["Component", "Method", "Here now", "Why"], answer.components.map(r => [
        r.component, r.method, r.status === "installed" ? `installed ${r.installed}` : r.status, r.reason])),
      findings(answer.findings));
  };
  const remove = async () => {
    if (!confirm(`Delete the saved profile “${original.metadata.name}”? No software is removed.`)) return;
    await api("profile_delete", { name: original.metadata.name });
    await open("Profiles");
    say(`Deleted “${original.metadata.name}”.`);
  };

  drawStacks();
  drawComponents();
  return el("div", {},
    el("h2", {}, existing ? `Edit “${original.metadata.name}”` : "New profile"),
    el("div", { className: "row" }, el("label", {}, "Name ", name), el("label", {}, "Description ", description)),
    el("h3", {}, "Stacks"), stacks,
    el("h3", {}, "Components"), components,
    el("div", { className: "row" }, button("Save", save, { className: "primary" }), button("Preview", preview),
      existing ? button("Plan", async () => open("Plan", { profile: original.metadata.name })) : null,
      existing ? button("Delete", remove) : null),
    result);
}

function componentRow(data, item, remove) {
  const c = data.byId.get(item.id);
  if (!c) return el("div", { className: "card error" }, `Unknown component ${item.id}`, button("Remove", remove));
  item.parameters ??= {};
  const method = el("select", { ariaLabel: `Install method for ${c.name}` },
    ...c.install.map((i, n) => el("option", { value: n === 0 ? "" : i.method }, i.method + (n === 0 ? " (default)" : ""))));
  method.value = item.method && item.method !== c.install[0].method ? item.method : "";
  method.onchange = () => { item.method = method.value || undefined; };
  const version = el("input", { value: item.version && item.version !== "any" ? item.version : "", size: 14,
    placeholder: "any version", ariaLabel: `Version constraint for ${c.name}`, title: "For example >=22,<23" });
  version.oninput = () => { item.version = version.value.trim() || undefined; };
  const settings = c.parameters.length ? el("details", { open: Object.keys(item.parameters).length > 0 },
    el("summary", {}, `Settings (${c.parameters.length})`), ...c.parameters.map(p => parameterInput(p, item))) : null;
  return el("div", { className: "card" },
    el("div", { className: "row" }, el("strong", {}, c.name), el("code", { className: "muted" }, c.id), method, version,
      el("button", { type: "button", onclick: remove, ariaLabel: `Remove ${c.name}` }, "Remove")),
    settings);
}

function parameterInput(p, item) {
  const set = value => {
    if (value === "" || value === undefined || (typeof value === "object" && !Object.keys(value).length)) delete item.parameters[p.name];
    else item.parameters[p.name] = value;
  };
  const value = item.parameters[p.name];
  const label = el("span", {}, el("code", {}, p.name), " ", p.description,
    p.sensitivity !== "public" ? badge(p.sensitivity === "secret" ? "secret: never exported" : "personal: exported only on request", p.sensitivity) : null);
  let input;
  if (p.type === "boolean") {
    input = el("select", { ariaLabel: p.name }, el("option", { value: "" }, "not set"),
      el("option", { value: "true" }, "yes"), el("option", { value: "false" }, "no"));
    input.value = value === true ? "true" : value === false ? "false" : "";
    input.onchange = () => set(input.value === "" ? undefined : input.value === "true");
  } else if (p.type === "string-map") {
    return mapInput(p, value || {}, set, label);
  } else if (p.values.length) {
    input = el("select", { ariaLabel: p.name }, el("option", { value: "" }, "not set"),
      ...p.values.map(v => el("option", { value: v }, v)));
    input.value = value ?? "";
    input.onchange = () => set(input.value);
  } else {
    input = el("input", { value: value ?? "", size: 30, maxLength: 256, ariaLabel: p.name,
      placeholder: p.default != null ? `suggested: ${p.default}` : "not set",
      type: p.sensitivity === "secret" ? "password" : "text" });
    if (value === MASK) input.title = "Stored value kept unless you type a new one";
    input.oninput = () => set(input.value);
  }
  return el("div", { className: "row" }, label, input);
}

function mapInput(p, initial, set, label) {
  const entries = Object.entries(initial);
  const rows = el("div");
  const sync = () => set(Object.fromEntries(entries.filter(([k]) => k.trim()).map(([k, v]) => [k.trim(), v])));
  function draw() {
    rows.replaceChildren(...entries.map((entry, i) => {
      const key = el("input", { value: entry[0], size: 12, placeholder: "name", ariaLabel: `${p.name} name ${i + 1}` });
      const value = el("input", { value: entry[1], size: 30, placeholder: "value", ariaLabel: `${p.name} value ${i + 1}` });
      key.oninput = () => { entry[0] = key.value; sync(); };
      value.oninput = () => { entry[1] = value.value; sync(); };
      return el("div", { className: "row" }, key, value, el("button", { type: "button", ariaLabel: `Remove ${p.name} ${i + 1}`,
        onclick: () => { entries.splice(i, 1); sync(); draw(); } }, "×"));
    }), el("button", { type: "button", onclick: () => { entries.push(["", ""]); draw(); } }, `Add ${p.name.endsWith("ses") ? p.name.slice(0, -2) : p.name.replace(/s$/, "")}`));
  }
  draw();
  return el("div", {}, label, rows);
}
