// Runs recorded by apply and remove, newest first, with each operation.
"use strict";
import { api, el, table } from "./ui.js";

export async function historyView(view) {
  const { runs } = await api("history", { limit: 50 });
  if (!runs.length) { view.append(el("p", {}, "Nothing has been applied or removed yet.")); return; }
  view.append(...runs.map(r => el("div", { className: "card" },
    el("p", {}, el("strong", {}, `${r.action} ${r.detail}`), ` · ${r.at} · `, el("span", {
      className: r.outcome === "success" ? "" : r.outcome === "running" ? "warning" : "error" }, r.outcome)),
    r.operations.length ? table(["Operation", "Method", "Package", "Before", "After", "Outcome"],
      r.operations.map(o => [o.action, o.method, o.package, o.version_before, o.version_after, o.outcome])) : null)));
}
