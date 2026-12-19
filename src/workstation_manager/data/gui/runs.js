// Runs recorded by `workstation apply` and `workstation remove` in a terminal: each operation, the log, and live
// progress while a run is in progress (the page asks again every two seconds).
"use strict";
import { api, el, table } from "./ui.js";

const POLL_MS = 2000;
let timer = null;

function stop() { clearTimeout(timer); timer = null; }

const state = (r, busy) => r.outcome === "running" && !busy ? "interrupted" : r.outcome;
const kind = s => s === "success" ? "" : s === "running" ? "warning" : "error";

export async function runsView(view, params) {
  stop();
  const list = el("div", { className: "list", ariaLabel: "Runs" });
  const detail = el("section", { ariaLabel: "Run details" });
  let selected = params.run || 0;

  async function refresh() {
    const { runs, busy } = await api("history", { limit: 50 });
    if (!view.isConnected) return stop();
    if (!runs.length) {
      view.replaceChildren(el("p", {}, "Nothing has been applied or removed yet. Plans are applied in a terminal with " +
        "the command the Plan tab shows; their progress appears here."));
      return;
    }
    selected ||= runs[0].run;
    list.replaceChildren(...runs.map(r => el("button", { type: "button", "data-run": String(r.run),
      ariaCurrent: String(r.run === selected), onclick: () => { selected = r.run; show(); } },
    `${r.action} ${r.detail} `, el("span", { className: kind(state(r, busy)) }, state(r, busy)),
    el("div", { className: "muted" }, r.at))));
    await show();
  }

  async function show() {
    stop();
    const { run, busy, log, log_truncated: truncated } = await api("run", { run: selected, lines: 400 });
    if (!view.isConnected) return;
    for (const b of list.children) b.setAttribute("aria-current", String(b.dataset.run === String(selected)));
    const status = state(run, busy);
    const pre = el("pre", { ariaLabel: "Log" }, log === null ? "No log for this run." : log.join("\n") || "(empty)");
    detail.replaceChildren(el("div", { className: "card" },
      el("h2", {}, `${run.action} ${run.detail}`),
      el("p", {}, `Run ${run.run} · ${run.at} · `, el("span", { className: kind(status) }, status),
        status === "running" ? " · following the log…" : ""),
      status === "interrupted" ? el("p", { className: "warning" },
        "This run stopped before it finished (the program was interrupted). Check the log, then plan again.") : null,
      run.operations.length ? table(["Operation", "Component", "Method", "Package", "Before", "After", "Outcome"],
        run.operations.map(o => [o.action, o.component, o.method, o.package, o.version_before, o.version_after,
          el("span", { className: kind(o.outcome) }, o.outcome)])) : el("p", { className: "muted" }, "No operations recorded."),
      el("h3", {}, "Log"), truncated ? el("p", { className: "muted" }, "Showing the last lines.") : null, pre));
    pre.scrollTop = pre.scrollHeight;
    if (status === "running") timer = setTimeout(refresh, POLL_MS);
  }

  view.append(el("div", { className: "split" }, list, detail));
  await refresh();
}
