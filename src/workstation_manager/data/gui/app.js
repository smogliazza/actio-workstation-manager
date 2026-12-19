// Tabs and navigation. Each view module exports a function (view, params) that fills `view`.
"use strict";
import { $, el, run, say, hasKey, KEY_HELP } from "./ui.js";
import { catalogView } from "./catalog.js";
import { profilesView } from "./profiles.js";
import { planView } from "./plan.js";
import { transferView } from "./transfer.js";
import { environmentView } from "./environment.js";
import { runsView } from "./runs.js";
import { diagnosticsView } from "./diagnostics.js";

const views = {
  Catalog: catalogView,
  Profiles: profilesView,
  Plan: planView,
  "Import / Export": transferView,
  Environment: environmentView,
  Runs: runsView,
  Diagnostics: diagnosticsView,
};

export function open(name, params = {}) {
  [...$("tabs").children].forEach(b => {
    const on = b.textContent === name;
    b.classList.toggle("on", on);
    b.setAttribute("aria-current", on ? "page" : "false");
  });
  const view = el("div");
  $("view").replaceChildren(view);
  $("view").setAttribute("aria-label", name);
  return run(() => views[name](view, params, open))();
}

// Choosing a section moves keyboard and screen-reader focus to its content.
const choose = name => open(name).then(() => $("view").focus());
if (hasKey()) {
  $("tabs").append(...Object.keys(views).map(n => el("button", { type: "button", onclick: () => choose(n) }, n)));
  open("Profiles");
} else {
  say(KEY_HELP, "error");  // without the key every request is refused: say why instead of showing empty sections
}
