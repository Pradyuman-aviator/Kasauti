"use strict";

const scenarios = [
  { id: "N1", title: "Silent approval" },
  { id: "N2", title: "Pricing unit slip" },
  { id: "S6", title: "Empty selector" },
];
const local = location.protocol === "file:";
const byId = id => document.getElementById(id);
const count = value => value.toLocaleString("en-US");
const pathFor = id => `data/${id.toLowerCase()}.json`;

function element(type, className, ...children) {
  const node = document.createElement(type);
  node.className = className;
  node.append(...children);
  return node;
}

function badge(verdict) {
  return element("span", "badge " + verdict, verdict);
}

function measured(text, label = "MEASURED") {
  return element("span", "metric", text, element("span", "tag", label));
}

function simulated() {
  return element("span", "tag simulated", "SIMULATED");
}

function reasonName(reason) {
  if (reason.kind === "contract") return reason.id;
  if (reason.kind === "crash") return reason.signature;
  // Redacted field changes can have "changed" on both sides.
  if (reason.from != null && reason.to != null && reason.from !== reason.to) {
    return `${reason.from} → ${reason.to}`;
  }
  return reason.field || reason.kind;
}

function changeCard(reason, pricing) {
  const title = element("h3", "", reasonName(reason));
  if (pricing) title.append(" ", simulated());
  const card = element("article", "card",
    element("div", "line", title, badge(reason.effect)),
    measured(`${count(reason.requests ?? reason.count)} of ${count(reason.of)} replayed`),
  );
  if (reason.why) card.append(element("p", "", reason.why));
  if (reason.examples?.length) {
    const ids = reason.examples.map(id => element("code", "", id));
    card.append(element("div", "examples", element("span", "", "Request IDs"), ...ids));
  }
  return card;
}

function renderChanges(verify, pricing) {
  const changes = byId("changes");
  changes.replaceChildren(element("code", "run-id", verify.run_id));
  for (const reason of verify.reasons) changes.append(changeCard(reason, pricing));
  if (verify.notes.length) {
    changes.append(element("h3", "notes", "Notes"));
    for (const note of verify.notes) changes.append(changeCard(note, pricing));
  }
  if (verify.blast) {
    changes.append(element("div", "summary",
      element("strong", "", "Blast radius"),
      measured(verify.blast.found, verify.blast.label),
    ));
  }
}

function editPath(path) {
  const code = element("code", "");
  const parts = path.split(".");
  code.append(parts.shift());
  for (const part of parts) code.append(".", document.createElement("wbr"), part);
  return code;
}

function renderRepair(repair, pricing) {
  const repairs = byId("repairs");
  repairs.replaceChildren();
  if (pricing) repairs.append(element("div", "pricing", "Pricing edits ", simulated()));
  for (const conflict of repair.conflicts) {
    const group = element("div", "conflict",
      measured(`${count(conflict.length)} ${conflict.length === 1 ? "conflicting edit" : "interacting edits"}`),
    );
    group.append(...conflict.map(editPath));
    repairs.append(group);
  }
  for (const option of repair.options) {
    const card = element("article", "card",
      element("div", "line",
        element("h3", "", `Option ${option.option}`),
        element("div", "check", "Re-verify", badge(option.verdict)),
      ),
      element("div", "revert", "Revert", ...option.revert.map(editPath)),
      measured(`Kept ${count(option.kept)} of ${count(option.of)}`),
    );
    repairs.append(card);
  }
  repairs.append(element("div", "summary",
    element("strong", "", "Guarantee"), element("p", "", repair.guarantee)));
}

function scopeText(result) {
  return `Authorized ≤ ${count(result.authorized_abs)}. Effect ${count(result.effect)} of ${count(result.inventory_size)}.`;
}

function scopeCard(title, result) {
  // Both bars use the entire inventory as their scale. The tick marks the limit.
  const track = element("div", "track", element("div", "effect"), element("div", "limit"));
  track.setAttribute("aria-hidden", "true");
  track.style.setProperty("--effect", `${result.effect / result.inventory_size * 100}%`);
  track.style.setProperty("--limit", `${result.authorized_abs / result.inventory_size * 100}%`);
  return element("article", "card",
    element("div", "line", element("h3", "", title), badge(result.verdict)),
    measured(scopeText(result)), track,
  );
}

function selectRun(id, record, button) {
  for (const row of byId("runs").children) {
    if (!row.disabled) row.setAttribute("aria-pressed", row === button);
  }
  const scope = id === "S6";
  byId("change-title").textContent = `${scope ? "Scope" : "Change view"} · ${id}`;
  byId("json").href = pathFor(id);
  byId("repair").hidden = !record.repair;
  if (scope) {
    byId("changes").replaceChildren(
      scopeCard("Listed mandates", record.ok),
      scopeCard("Empty selector", record.bad),
      element("div", "keys", "Authorized limit", element("span", "", "Effect")),
    );
  } else {
    const pricing = id === "N2";
    renderChanges(record.verify, pricing);
    if (record.repair) renderRepair(record.repair, pricing);
  }
  byId("evidence").hidden = false;
}

function gateRow({ id, title }, record) {
  const button = element("button", "row",
    element("span", "scenario", element("span", "key", id), title));
  const available = id === "S6"
    ? record?.ok && record.bad
    : Array.isArray(record?.verify?.reasons);
  if (!available) {
    button.disabled = true;
    button.append(element("span", "error", `Could not load ${pathFor(id)}`));
    return button;
  }

  // S6 is the empty-selector scenario. The listed targets are its control.
  const top = record.verify?.reasons[0];
  const summary = id === "S6"
    ? measured(scopeText(record.bad))
    : element("code", "", top ? reasonName(top) : "—");
  if (id === "N2") summary.append(" ", simulated());
  button.append(
    badge((record.verify ?? record.bad).verdict),
    summary,
    element("span", "chevron"),
  );
  button.addEventListener("click", () => selectRun(id, record, button));
  return button;
}

async function loadRecords() {
  if (local) {
    // Browsers block fetch() of sibling file: URLs. Load the bundled copy only on disk.
    await new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "data/offline.js";
      script.onload = resolve;
      script.onerror = reject;
      document.head.append(script);
    });
    return window.offlineRecords;
  }

  const records = {};
  await Promise.all(scenarios.map(async ({ id }) => {
    try {
      const response = await fetch(pathFor(id));
      if (response.ok) records[id] = await response.json();
    } catch {
      // Keep other runs available when a record is missing or unreadable.
    }
  }));
  return records;
}

async function start() {
  byId("source").textContent = local ? "Offline snapshot" : "Local JSON";
  const records = await loadRecords().catch(() => ({}));
  scenarios.forEach(scenario => {
    byId("runs").append(gateRow(scenario, records[scenario.id]));
  });
  byId("runs").querySelector("button:enabled")?.click();
}

start();
