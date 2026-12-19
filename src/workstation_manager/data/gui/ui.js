// Shared helpers. Every value from files, the catalog or the system is inserted with textContent or as an
// attribute value: nothing is ever parsed as HTML.
"use strict";

const token = location.hash.slice(1);
export const KEY_HELP = "This page needs the key from the terminal: open the whole link that 'workstation gui' printed " +
  "last, including the part after #. Each start of 'workstation gui' makes a new key, so links from earlier runs stop working.";
export const hasKey = () => token.length > 0;

const ATTRIBUTES = new Set(["for", "role", "list", "scope"]);

export const $ = id => document.getElementById(id);

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("aria") || key.startsWith("data-") || ATTRIBUTES.has(key)) node.setAttribute(
      key.startsWith("aria") ? "aria-" + key.slice(4).toLowerCase() : key, value);
    else node[key] = value;
  }
  node.append(...children.filter(c => c !== null && c !== undefined && c !== false));
  return node;
}

export function say(text, kind = "") {
  const box = $("message");
  // Errors interrupt a screen reader (alert); progress and results wait for a pause (status).
  box.setAttribute("role", kind === "error" ? "alert" : "status");
  box.setAttribute("aria-live", kind === "error" ? "assertive" : "polite");
  box.textContent = text;
  box.className = kind;
}

export async function api(action, body = {}) {
  const response = await fetch("/api/v1/" + action, {
    method: "POST", headers: { "X-WS-Token": token, "Content-Type": "application/json" }, body: JSON.stringify(body)
  });
  const data = await response.json();
  if (response.status === 403) throw new Error(KEY_HELP);
  if (!response.ok) throw new Error(`[${data.error}] ${data.message || ""}`);
  return data;
}

export const run = fn => async (...args) => {
  say("Working…");
  try { await fn(...args); if ($("message").textContent === "Working…") say(""); }
  catch (e) { say(e.message, "error"); }
};

export const button = (label, fn, props = {}) => el("button", { type: "button", onclick: run(fn), ...props }, label);

export const table = (heads, rows) => el("table", {},
  el("thead", {}, el("tr", {}, ...heads.map(h => el("th", { scope: "col" }, h)))),
  el("tbody", {}, ...rows.map(r => el("tr", {}, ...r.map(c => el("td", {}, c instanceof Node ? c : String(c ?? "")))))));

export const findings = list => el("div", {}, ...list.map(f =>
  el("div", { className: f.severity }, `${f.severity === "error" ? "Error" : "Warning"} [${f.code}] ${f.message}`,
    f.remedy ? el("div", { className: "muted" }, "Fix: ", el("code", {}, f.remedy)) : null)));

export function check(value, label, checked = false) {
  const box = el("input", { type: "checkbox", value, checked });
  return el("label", {}, box, " " + label);
}

export const checked = container => [...container.querySelectorAll("input[type=checkbox]:checked")].map(i => i.value);

export const badge = (text, kind = "") => el("span", { className: `badge ${kind}` }, text);

export async function profileSelect(selected = "") {
  const { profiles } = await api("profiles");
  const select = el("select", { ariaLabel: "Profile" }, ...profiles.map(p => el("option", { value: p }, p)));
  if (profiles.includes(selected)) select.value = selected;
  return select;
}

export function download(text, filename) {
  const link = el("a", { href: URL.createObjectURL(new Blob([text])), download: filename });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
}

// The catalog is the same for the whole session; it is loaded once.
let catalogPromise = null;
export function catalog() {
  catalogPromise ??= api("catalog").then(data => ({
    ...data, byId: new Map(data.components.map(c => [c.id, c])), stackById: new Map(data.stacks.map(s => [s.id, s]))
  }));
  return catalogPromise;
}
