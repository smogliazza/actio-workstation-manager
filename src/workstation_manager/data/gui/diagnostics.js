// Health checks and the diagnostic report, the same as `workstation doctor` and `doctor --report`.
"use strict";
import { api, button, download, el, findings, say } from "./ui.js";

export async function diagnosticsView(view) {
  const result = await api("doctor");
  view.append(el("h2", {}, "Health checks"),
    result.findings.length ? findings(result.findings) : el("p", {}, "No problems found."),
    el("h2", {}, "Diagnostic report"),
    el("p", {}, "A JSON file for asking for help: versions, findings, recent runs and log tails. Your user name, " +
      "host name, home folder, e-mail addresses and anything that looks like a secret are removed; read it before sharing."),
    el("div", { className: "row" }, button("Download report", async () => {
      const { text } = await api("report");
      download(text, "workstation-report.json");
      say("Report downloaded.");
    })));
}
