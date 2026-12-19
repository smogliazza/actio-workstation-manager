// Tabs and navigation. Each view module exports a function (view, params) that fills `view`.
"use strict";
import { $, el, run } from "./ui.js";
import { catalogView } from "./catalog.js";
import { profilesView } from "./profiles.js";
import { planView } from "./plan.js";
import { transferView } from "./transfer.js";
import { environmentView } from "./environment.js";
import { historyView } from "./history.js";

const views = {
  Catalog: catalogView,
  Profiles: profilesView,
  Plan: planView,
  "Import / Export": transferView,
  Environment: environmentView,
  History: historyView,
};

export function open(name, params = {}) {
  [...$("tabs").children].forEach(b => {
    const on = b.textContent === name;
    b.classList.toggle("on", on);
    b.setAttribute("aria-current", on ? "page" : "false");
  });
  const view = el("div");
  $("view").replaceChildren(view);
  return run(() => views[name](view, params, open))();
}

$("tabs").append(...Object.keys(views).map(n => el("button", { type: "button", onclick: () => open(n) }, n)));
open("Profiles");
