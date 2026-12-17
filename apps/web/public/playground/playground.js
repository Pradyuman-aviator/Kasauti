// Kasauti judge playground. Vanilla JS, no build step, no external requests.
// Safety: every server or user value is written with textContent / createElement. Nothing is evaluated.
"use strict";

(function () {
  // ---------------------------------------------------------------- config

  function resolveApiBase() {
    var fallback = "/api/playground";
    var fromQuery = new URLSearchParams(window.location.search).get("api");
    var raw = fromQuery || (typeof window.KASAUTI_API === "string" && window.KASAUTI_API.trim()) || fallback;
    try {
      var u = new URL(raw, window.location.href);
      if (u.protocol !== "http:" && u.protocol !== "https:") return fallback;
      return u.href.replace(/\/+$/, "");
    } catch (e) {
      return fallback;
    }
  }

  var API = resolveApiBase();
  var VERDICTS = {
    PASS: { cls: "v-pass", text: "PASS", sub: "Safe to deploy" },
    REVIEW_REQUIRED: { cls: "v-review", text: "REVIEW REQUIRED", sub: "A human must approve first" },
    BLOCKED: { cls: "v-blocked", text: "BLOCKED", sub: "This change would cause harm" },
    INCONCLUSIVE: { cls: "v-inconclusive", text: "INCONCLUSIVE", sub: "Not enough evidence either way" },
  };

  // ---------------------------------------------------------------- state

  var state = {
    presets: [],
    baselines: {},     // profile -> {version, config} when the API provides them
    limits: null,
    current: null,     // the selected preset
    lastVerify: null,
    cooldownUntil: 0,
    busy: false,
  };

  // ---------------------------------------------------------------- DOM helpers

  function $(id) { return document.getElementById(id); }

  // el("div", {class: "x", onclick: fn}, "text", childNode, [more])
  function el(tag, attrs) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        var v = attrs[k];
        if (v === null || v === undefined || v === false) return;
        if (k === "class") node.className = v;
        else if (k.slice(0, 2) === "on" && typeof v === "function") node.addEventListener(k.slice(2), v);
        else if (k === "text") node.textContent = v;
        else node.setAttribute(k, v === true ? "" : String(v));
      });
    }
    for (var i = 2; i < arguments.length; i++) append(node, arguments[i]);
    return node;
  }

  // append(node, child1, child2, ...): strings become text nodes, arrays are flattened, null/false skipped.
  function append(node) {
    for (var i = 1; i < arguments.length; i++) {
      var child = arguments[i];
      if (child === null || child === undefined || child === false) continue;
      if (Array.isArray(child)) { child.forEach(function (c) { append(node, c); }); continue; }
      node.appendChild(typeof child === "object" ? child : document.createTextNode(String(child)));
    }
  }

  function clear(node) { node.replaceChildren(); }

  function num(n) {
    return typeof n === "number" && isFinite(n) ? n.toLocaleString("en-US") : String(n);
  }

  function tag(kind) {
    var cls = { MEASURED: "tag-measured", SIMULATED: "tag-sim", SIGNED: "tag-signed" }[kind] || "tag-neutral";
    return el("span", { class: "tag " + cls }, kind);
  }

  function verdictBadge(verdict, size) {
    var v = VERDICTS[verdict] || { cls: "v-inconclusive", text: String(verdict || "UNKNOWN"), sub: "" };
    return el("span", { class: "verdict " + v.cls + (size === "sm" ? " verdict-sm" : "") }, v.text);
  }

  function show(node, on) { node.hidden = !on; }

  // ---------------------------------------------------------------- API

  function apiCall(path, body) {
    var opts = { method: body ? "POST" : "GET", credentials: "include", headers: { Accept: "application/json" } };
    if (body) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    return fetch(API + path, opts).then(function (res) {
      return res.text().then(function (text) {
        var data = null;
        try { data = text ? JSON.parse(text) : null; } catch (e) { data = null; }
        return { ok: res.ok, status: res.status, data: data, retryAfter: res.headers.get("Retry-After") };
      });
    }, function (err) {
      return { ok: false, status: 0, data: null, networkError: err };
    });
  }

  // Turns a failed response into {kind, message, retry} for the UI.
  function describeError(r) {
    var msg = r.data && typeof r.data.error === "string" ? r.data.error : null;
    if (r.status === 0) {
      return { kind: "network", message: "Could not reach the playground API at " + API + ". " +
        "If you are running locally, start it with: python -m kasauti.playground.dev" };
    }
    if (r.status === 400) return { kind: "validation", message: msg || "The request was not accepted (400)." };
    if (r.status === 429) {
      var secs = parseInt((r.data && r.data.retry_after) || r.retryAfter || "60", 10);
      if (!isFinite(secs) || secs < 1) secs = 60;
      return { kind: "rate", retry: secs, message: "Rate limited. Try again in " + secs + " s." };
    }
    if (r.status === 503) {
      return { kind: "unavailable", message: msg || "The playground is unavailable right now (503)." };
    }
    return { kind: "server", message: (msg || "Unexpected response") + " (HTTP " + r.status + ")." };
  }

  // ---------------------------------------------------------------- presets

  var PRESET_INFO = {
    N1: { name: "Silent approval", code: "N1", blurb: "154 edits to fraud rules; two of them interact and start approving risky payments." },
    N2: { name: "Pricing unit slip", code: "N2", blurb: "A merchant fee typed as 1.8 instead of 0.018: a 100× charge." },
    S6: { name: "Empty cleanup selector", code: "S6", blurb: "A nightly cleanup job with an empty filter: who does it actually delete?" },
    TAMPER: { name: "Tamper after signing", code: "Tamper", blurb: "A verified config is changed by one field after it was signed." },
    ALLATONCE: { name: "AllAtOnce rollout", code: "Rollout", blurb: "A verified config pushed to 100% of prod at once." },
  };

  function loadPresets() {
    var box = $("presets");
    apiCall("/presets").then(function (r) {
      box.setAttribute("aria-busy", "false");
      if (!r.ok || !r.data || !Array.isArray(r.data.presets)) {
        clear(box);
        var err = describeError(r);
        var alert = $("presets-error");
        clear(alert);
        append(alert, [el("p", null, err.message),
          el("button", { type: "button", class: "btn btn-sm", onclick: function () { show(alert, false); loadPresets(); } }, "Try again")]);
        show(alert, true);
        return;
      }
      show($("presets-error"), false);
      state.presets = r.data.presets;
      state.limits = r.data.limits || null;
      state.baselines = r.data.baselines || {};
      renderPresets();
      var wanted = new URLSearchParams(window.location.search).get("preset");
      var first = state.presets.filter(function (p) { return p.id === wanted; })[0] || state.presets[0];
      if (first) selectPreset(first, false);
      if (state.limits && state.limits.verifications_per_10_min) {
        $("limit-note").textContent = "Limit: " + state.limits.verifications_per_10_min +
          " verifications per 10 minutes per browser. Replays " + num(state.limits.corpus_requests) +
          " simulated payments.";
      }
    });
  }

  function renderPresets() {
    var box = $("presets");
    clear(box);
    state.presets.forEach(function (p, i) {
      var info = PRESET_INFO[p.id] || { name: p.title, code: p.id, blurb: "" };
      var btn = el("button", {
        type: "button", class: "preset", role: "radio", "aria-checked": "false", "data-id": p.id,
        tabindex: i === 0 ? "0" : "-1",
        onclick: function () { selectPreset(p, true); },
        onkeydown: function (e) { presetKeys(e, i); },
      },
      el("span", { class: "preset-code" }, info.code),
      el("span", { class: "preset-name" }, info.name),
      el("span", { class: "preset-blurb" }, info.blurb),
      el("span", { class: "preset-action" }, p.action === "scope" ? "Scope check" : p.action === "deploy" ? "Deploy test" : "Verify"));
      box.appendChild(btn);
    });
  }

  function presetKeys(e, i) {
    var n = state.presets.length, j = null;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") j = (i + 1) % n;
    else if (e.key === "ArrowLeft" || e.key === "ArrowUp") j = (i - 1 + n) % n;
    else if (e.key === "Home") j = 0;
    else if (e.key === "End") j = n - 1;
    if (j === null) return;
    e.preventDefault();
    selectPreset(state.presets[j], true);
    var btns = $("presets").querySelectorAll(".preset");
    btns[j].focus();
  }

  function editorDocument(p) {
    if (p.action === "scope") return { pending_delete: p.payload.pending_delete || [] };
    return p.payload.candidate;
  }

  function selectPreset(p, userInitiated) {
    state.current = p;
    state.lastVerify = null;
    Array.prototype.forEach.call($("presets").querySelectorAll(".preset"), function (b) {
      var on = b.getAttribute("data-id") === p.id;
      b.setAttribute("aria-checked", on ? "true" : "false");
      b.setAttribute("tabindex", on ? "0" : "-1");
    });
    show($("workbench"), true);
    var isScope = p.action === "scope";
    $("scenario-title").textContent = p.title;
    $("scenario-expect").textContent = p.expect || "";
    show($("scenario-hint-row"), !!p.hint);
    $("scenario-hint").textContent = p.hint || "";
    $("editor-sub").textContent = isScope
      ? "The cleanup plan: which mandate ids are pending deletion. An empty list means \"no filter\"."
      : "Profile " + p.payload.profile + ". This JSON is what would be pushed to AppConfig.";
    $("verify").textContent = isScope ? "Check scope" : "Verify";
    $("verify-sub").textContent = isScope
      ? "Runs the real cleanup job against a simulated inventory and measures what it would actually delete."
      : "Replays simulated payments under the baseline and your candidate, then checks the contract.";
    show($("view-diff"), !isScope);
    setView("edit");
    setEditor(editorDocument(p));
    freshResult($("verify-result"));
    $("verify-status").textContent = "";
    freshResult($("deploy-result"));
    $("deploy-status").textContent = "";
    show($("deploy-section"), !isScope);
    $("strategy").value = (p.payload && p.payload.strategy) || "lin20-5m";
    $("tamper").checked = !!(p.payload && p.payload.tamper);
    hideEditorError();
    if (userInitiated && window.history && window.history.replaceState) {
      var q = new URLSearchParams(window.location.search);
      q.set("preset", p.id);
      window.history.replaceState(null, "", "?" + q.toString());
    }
  }

  // ---------------------------------------------------------------- editor

  function setEditor(obj) {
    $("editor").value = JSON.stringify(obj, null, 2);
    onEditorInput();
  }

  function onEditorInput() {
    var ta = $("editor");
    var lines = ta.value.split("\n").length;
    var out = [];
    for (var i = 1; i <= lines; i++) out.push(i);
    $("gutter").textContent = out.join("\n");
    $("editor-stats").textContent = num(lines) + " lines · " + num(new Blob([ta.value]).size) + " bytes";
    syncGutter();
    if (isDiffView()) renderDiff();
    markStale($("verify-result"));
    markStale($("deploy-result"));
  }

  // A result that no longer matches the editor is dimmed and labelled, never silently left as if current.
  function markStale(node) {
    if (!node.firstChild || node.classList.contains("stale")) return;
    node.classList.add("stale");
    node.insertBefore(el("p", { class: "stale-note" },
      "Out of date: the config in the editor changed after this result. Run it again to check the new config."), node.firstChild);
  }

  function freshResult(node) {
    node.classList.remove("stale");
    clear(node);
  }

  function syncGutter() { $("gutter").scrollTop = $("editor").scrollTop; }

  // Returns {ok, value} or {ok:false, message}; shows parse errors next to the editor.
  function readEditor() {
    var text = $("editor").value;
    try {
      return { ok: true, value: JSON.parse(text) };
    } catch (e) {
      var msg = String(e && e.message || e);
      var m = /position (\d+)/.exec(msg);
      if (m) {
        var pos = parseInt(m[1], 10);
        var before = text.slice(0, pos);
        var line = before.split("\n").length;
        var col = pos - before.lastIndexOf("\n");
        msg = "Line " + line + ", column " + col + ": " + msg;
      }
      return { ok: false, message: "The editor does not contain valid JSON. " + msg };
    }
  }

  function showEditorError(message, title) {
    var box = $("editor-error");
    clear(box);
    append(box, [el("strong", null, title || "Not sent"), " ", message]);
    show(box, true);
  }

  function hideEditorError() { show($("editor-error"), false); }

  // ---------------------------------------------------------------- diff

  function isDiffView() { return $("view-diff").getAttribute("aria-pressed") === "true"; }

  function setView(which) {
    var diff = which === "diff";
    $("view-edit").setAttribute("aria-pressed", diff ? "false" : "true");
    $("view-diff").setAttribute("aria-pressed", diff ? "true" : "false");
    show($("editor-wrap"), !diff);
    show($("diff"), diff);
    if (diff) renderDiff();
  }

  function flatten(obj, prefix, out) {
    if (obj !== null && typeof obj === "object" && Object.keys(obj).length) {
      Object.keys(obj).forEach(function (k) { flatten(obj[k], prefix ? prefix + "." + k : k, out); });
    } else {
      out[prefix || "(root)"] = obj;
    }
    return out;
  }

  function diffPaths(base, cand) {
    var a = flatten(base, "", {}), b = flatten(cand, "", {});
    var keys = Object.keys(a).concat(Object.keys(b).filter(function (k) { return !(k in a); })).sort();
    var rows = [];
    keys.forEach(function (k) {
      var inA = k in a, inB = k in b;
      if (inA && inB && JSON.stringify(a[k]) === JSON.stringify(b[k])) return;
      rows.push({ path: k, kind: !inA ? "added" : !inB ? "removed" : "changed", from: a[k], to: b[k] });
    });
    return rows;
  }

  function fmt(v) { return v === undefined ? "∅" : JSON.stringify(v); }

  function renderDiff() {
    var box = $("diff");
    clear(box);
    var p = state.current;
    if (!p) return;
    var parsed = readEditor();
    if (!parsed.ok) { append(box, el("p", { class: "diff-empty" }, parsed.message)); return; }
    var base = state.baselines[p.payload.profile];
    var ref, refLabel;
    if (base && base.config) {
      ref = base.config; refLabel = "baseline v" + base.version + " (what is live now)";
    } else {
      ref = p.payload.candidate; refLabel = "the scenario as loaded (this API does not publish the baseline)";
    }
    var rows = diffPaths(ref, parsed.value);
    append(box, el("p", { class: "diff-head" },
      el("strong", null, num(rows.length)), rows.length === 1 ? " changed path vs " : " changed paths vs ", refLabel));
    if (!rows.length) { append(box, el("p", { class: "diff-empty" }, "No differences.")); return; }
    var list = el("ol", { class: "diff-list" });
    rows.forEach(function (r) {
      list.appendChild(el("li", { class: "diff-row diff-" + r.kind },
        el("code", { class: "diff-path" }, r.path),
        el("span", { class: "diff-vals" },
          el("span", { class: "diff-from" }, fmt(r.from)),
          el("span", { class: "diff-arrow", "aria-label": "becomes" }, "→"),
          el("span", { class: "diff-to" }, fmt(r.to)))));
    });
    box.appendChild(list);
  }

  // ---------------------------------------------------------------- busy / rate limit

  function setBusy(on, statusNode, message) {
    state.busy = on;
    updateButtons();
    statusNode.textContent = "";
    if (on) append(statusNode, [el("span", { class: "spinner", "aria-hidden": "true" }), message]);
  }

  function updateButtons() {
    var cooling = Date.now() < state.cooldownUntil;
    $("verify").disabled = state.busy || cooling;
    $("deploy").disabled = state.busy || cooling;
  }

  function startCooldown(secs, statusNode) {
    state.cooldownUntil = Date.now() + secs * 1000;
    updateButtons();
    var tick = function () {
      var left = Math.ceil((state.cooldownUntil - Date.now()) / 1000);
      if (left <= 0) { statusNode.textContent = "You can run it again now."; updateButtons(); return; }
      statusNode.textContent = "Rate limited, try again in " + left + " s.";
      setTimeout(tick, 1000);
    };
    tick();
  }

  function handleFailure(r, statusNode, resultNode) {
    var err = describeError(r);
    statusNode.textContent = "";
    if (err.kind === "validation") {
      showEditorError(err.message, "Rejected by the server:");
      statusNode.textContent = "The server rejected the input (400). See the message under the editor.";
      $("editor").focus();
      return;
    }
    if (err.kind === "rate") { startCooldown(err.retry, statusNode); return; }
    append(resultNode, el("div", { class: "alert " + (err.kind === "unavailable" ? "alert-warn" : "alert-error"), role: "alert" },
      el("strong", null, err.kind === "unavailable" ? "Playground unavailable. " : err.kind === "network" ? "Network error. " : "Error. "),
      err.message));
  }

  // ---------------------------------------------------------------- verify

  function runVerify() {
    var p = state.current;
    if (!p || state.busy) return;
    hideEditorError();
    var parsed = readEditor();
    if (!parsed.ok) { showEditorError(parsed.message); $("editor").focus(); return; }
    var out = $("verify-result"), status = $("verify-status");
    freshResult(out);
    if (p.action === "scope") {
      var doc = parsed.value;
      var body = { action: "scope", pending_delete: doc && typeof doc === "object" && !Array.isArray(doc) ? doc.pending_delete : doc };
      setBusy(true, status, "Running the cleanup job against 4,306 simulated mandates…");
      apiCall("/scope", body).then(function (r) {
        setBusy(false, status);
        if (!r.ok) { handleFailure(r, status, out); return; }
        status.textContent = "Scope check finished: " + r.data.verdict + ".";
        renderScope(r.data, out);
      });
      return;
    }
    var n = state.limits && state.limits.corpus_requests ? num(state.limits.corpus_requests) : "the recorded";
    setBusy(true, status, "Replaying " + n + " simulated payments under the baseline and your candidate…");
    apiCall("/verify", { profile: p.payload.profile, candidate: parsed.value }).then(function (r) {
      setBusy(false, status);
      if (!r.ok) { handleFailure(r, status, out); return; }
      state.lastVerify = r.data;
      status.textContent = "Verification finished: " + r.data.verdict + ".";
      renderVerify(r.data, out);
    });
  }

  function verdictHeader(verdict, extra) {
    var v = VERDICTS[verdict] || { sub: "" };
    return el("div", { class: "verdict-row" }, verdictBadge(verdict),
      el("div", { class: "verdict-text" }, el("p", { class: "verdict-sub" }, v.sub), extra));
  }

  function renderVerify(d, out) {
    var cov = d.corpus || {};
    var rec = d.verify || {};
    append(out, verdictHeader(d.verdict, el("p", { class: "muted small" },
      "Replayed ", el("strong", null, num(cov.requests)), " payments ", tag("SIMULATED"), " · counts ", tag("MEASURED"),
      rec.run_id ? " · run " : null, rec.run_id ? el("code", null, rec.run_id) : null)));

    if (rec.blast && rec.blast.found) {
      append(out, el("p", { class: "blast" }, el("span", { class: "k" }, "Payments that behave differently: "),
        rec.blast.found, " ", tag(rec.blast.label || "MEASURED")));
    }

    var reasons = d.reasons || [];
    if (!reasons.length) {
      append(out, el("p", { class: "ok-note" }, "No contract violations and no unexplained behaviour changes on the replayed payments."));
    } else {
      append(out, el("h3", { class: "h3" }, "Why"));
      var list = el("ul", { class: "reasons" });
      reasons.forEach(function (r) { list.appendChild(reasonCard(r)); });
      append(out, list);
    }

    if (d.repair) append(out, repairPanel(d.repair, d));
  }

  function reasonCard(r) {
    var title, detail = [];
    if (r.kind === "contract") {
      title = ["Contract violated: ", el("code", null, r.id)];
      detail.push(el("p", { class: "reason-count" }, el("strong", null, num(r.requests)), " of ", num(r.of),
        " replayed payments break it ", tag("MEASURED")));
    } else {
      var hasMove = r.from !== undefined && r.to !== undefined && !(r.from === "changed" && r.to === "changed");
      title = hasMove
        ? [el("span", { class: "mv" }, String(r.from)), el("span", { class: "arrow", "aria-label": "to" }, " → "), el("span", { class: "mv" }, String(r.to))]
        : [el("code", null, r.field), " changed"];
      detail.push(el("p", { class: "reason-count" }, el("strong", null, num(r.count)), " of ", num(r.of),
        " replayed payments", hasMove ? [" · field ", el("code", null, r.field)] : null, " ", tag("MEASURED")));
      if (r.why) detail.push(el("p", { class: "reason-why" }, r.why));
    }
    if (Array.isArray(r.examples) && r.examples.length) {
      detail.push(el("p", { class: "examples" }, "Examples: ",
        r.examples.slice(0, 5).map(function (x, i) { return [i ? ", " : "", el("code", null, x)]; })));
    }
    return el("li", { class: "reason reason-" + String(r.effect || "").toLowerCase() },
      el("div", { class: "reason-top" }, el("p", { class: "reason-title" }, title), verdictBadge(r.effect, "sm")),
      detail);
  }

  function repairPanel(rep, d) {
    var panel = el("div", { class: "repair" });
    append(panel, el("h3", { class: "h3" }, "Corrective repair"));
    var opts = rep.options || [];
    var cause = {};
    (rep.conflicts || []).forEach(function (set) { (set || []).forEach(function (p) { cause[p] = true; }); });
    var nCause = Object.keys(cause).length;
    var total = opts.length ? opts[0].of : null;
    if (nCause && total !== null) {
      append(panel, el("p", { class: "cause" }, "Cause: ", el("strong", null, num(nCause) + (nCause === 1 ? " edit" : " interacting edits")),
        " of ", el("strong", null, num(total)), " ", tag("MEASURED")),
        el("p", { class: "muted small" }, "Edits in the cause: ",
          Object.keys(cause).map(function (p, i) { return [i ? ", " : "", el("code", null, p)]; })));
    }
    if (rep.note) append(panel, el("p", { class: "alert alert-warn" }, rep.note));
    if (opts.length) {
      var list = el("ol", { class: "options" });
      opts.forEach(function (o) {
        var btn = o.candidate ? el("button", {
          type: "button", class: "btn btn-sm " + (o.verdict === "PASS" ? "btn-primary" : ""),
          onclick: function () { applyRepair(o); },
        }, "Apply this repair") : null;
        list.appendChild(el("li", { class: "option" },
          el("div", { class: "option-flow" },
            el("span", { class: "option-n" }, "Option " + o.option),
            el("span", { class: "step-chip" }, "revert ", (o.revert || []).map(function (p, i) { return [i ? ", " : "", el("code", null, p)]; })),
            el("span", { class: "arrow", "aria-hidden": "true" }, "→"),
            el("span", { class: "step-chip" }, "kept ", el("strong", null, num(o.kept)), " of ", num(o.of)),
            el("span", { class: "arrow", "aria-hidden": "true" }, "→"),
            el("span", { class: "step-chip" }, "re-verified ", verdictBadge(o.verdict, "sm"))),
          btn));
      });
      append(panel, list);
    }
    if (rep.guarantee) {
      append(panel, el("p", { class: "guarantee" }, el("span", { class: "k" }, "Guarantee: "), "“" + rep.guarantee + "”"));
    }
    if (rep.tests_run !== undefined) {
      append(panel, el("p", { class: "muted small" }, "Search ran ", num(rep.tests_run), " re-verifications in ",
        num(rep.seconds), " s ", tag("MEASURED")));
    }
    return panel;
  }

  function applyRepair(o) {
    setView("edit");
    setEditor(o.candidate);
    hideEditorError();
    var status = $("verify-status");
    status.textContent = "Loaded repair option " + o.option + " (revert " + (o.revert || []).join(", ") +
      ") into the editor. The engine re-verified it as " + o.verdict + ". Next: Sign & deploy (the server verifies it again).";
    var dep = $("deploy-section");
    if (!dep.hidden) {
      dep.scrollIntoView({ behavior: prefersReducedMotion() ? "auto" : "smooth", block: "start" });
      $("deploy").focus({ preventScroll: true });
    }
  }

  function prefersReducedMotion() {
    return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  // ---------------------------------------------------------------- scope (S6)

  function renderScope(d, out) {
    append(out, verdictHeader(d.verdict, el("p", { class: "muted small" }, "Inventory ", tag("SIMULATED"), " · effect ", tag("MEASURED"))));
    append(out, el("p", { class: "scope-msg" }, d.message));
    var inv = d.inventory_size || 1;
    function bar(label, value, cls, note) {
      var fill = el("span", { class: "bar-fill " + cls });
      fill.style.width = Math.max(0.4, Math.min(100, (value / inv) * 100)) + "%";
      return el("div", { class: "bar-row" },
        el("span", { class: "bar-label" }, label),
        el("span", { class: "bar-track", role: "img", "aria-label": label + " " + num(value) + " of " + num(inv) }, fill),
        el("span", { class: "bar-val" }, note));
    }
    append(out, el("div", { class: "bars" },
      bar("Authorized", d.authorized_abs, "bar-auth", ["≤ ", el("strong", null, num(d.authorized_abs)), " of ", num(inv)]),
      bar("Actual effect", d.effect, d.verdict === "PASS" ? "bar-ok" : "bar-bad", [el("strong", null, num(d.effect)), " of ", num(inv), " ", tag("MEASURED")])));
    append(out, el("p", { class: "muted small" }, "Scale: the full inventory of ", num(inv), " mandates."));
    if (Array.isArray(d.target_examples) && d.target_examples.length) {
      append(out, el("p", { class: "examples" }, "Would delete, e.g.: ",
        d.target_examples.slice(0, 6).map(function (x, i) { return [i ? ", " : "", el("code", null, x)]; }),
        d.target_count > 6 ? " … (" + num(d.target_count) + " in all)" : ""));
    }
    if (d.verdict !== "PASS") {
      append(out, el("div", { class: "try" }, el("p", null, "Now try a scoped plan: list the two mandates you mean to delete."),
        el("button", { type: "button", class: "btn btn-sm", onclick: function () {
          setEditor({ pending_delete: ["md00042", "md00043"] });
          runVerify();
        } }, "Load a 2-mandate plan and check it")));
    }
    if (d.target_set_sha256) {
      append(out, el("p", { class: "muted small mono-wrap" }, "Target set sha256 ", el("code", null, d.target_set_sha256)));
    }
  }

  // ---------------------------------------------------------------- deploy

  function runDeploy() {
    var p = state.current;
    if (!p || state.busy || p.action === "scope") return;
    hideEditorError();
    var parsed = readEditor();
    if (!parsed.ok) { showEditorError(parsed.message); $("editor").focus(); return; }
    var out = $("deploy-result"), status = $("deploy-status");
    freshResult(out);
    var body = { profile: p.payload.profile, candidate: parsed.value, strategy: $("strategy").value, tamper: $("tamper").checked };
    setBusy(true, status, "Verifying again on the server, signing, and deploying through the broker…");
    apiCall("/deploy", body).then(function (r) {
      setBusy(false, status);
      if (!r.ok) { handleFailure(r, status, out); return; }
      status.textContent = r.data.deployed ? "Deployed." : "Deployment refused.";
      renderDeploy(r.data, out);
    });
  }

  function renderDeploy(d, out) {
    var steps = d.steps || [];
    var attest = steps.filter(function (s) { return s.step === "attest"; })[0];
    var rest = steps.filter(function (s) { return s.step !== "attest"; });

    var outcome = d.deployed
      ? el("div", { class: "outcome outcome-ok" }, el("strong", null, "Deployed."), " The attested content reached the simulated AppConfig.")
      : el("div", { class: "outcome outcome-bad" }, el("strong", null, "Refused."), " Nothing was deployed.");
    append(out, outcome);

    // Attestation summary
    if (attest && attest.outcome === "SIGNED") {
      var dl = el("dl", { class: "kv" },
        el("dt", null, "Subject digest"), el("dd", null, el("code", { class: "mono-wrap" }, "sha256:" + attest.sha256)),
        el("dt", null, "Environment"), el("dd", null, d.environment || "prod", d.app ? [" · app ", el("code", null, d.app)] : null),
        el("dt", null, "Strategy"), el("dd", null, el("code", null, attest.strategy || d.strategy)),
        el("dt", null, "Verdict"), el("dd", null, verdictBadge(d.verdict, "sm")),
        el("dt", null, "Attestation"), el("dd", null, el("code", null, attest.attestation), " signed by ", el("code", null, attest.keyid)));
      append(out, el("div", { class: "attest" }, el("h3", { class: "h3" }, "Attestation ", tag("SIGNED")), dl));
    }

    // Pipeline
    var pipe = el("ol", { class: "pipeline" });
    function stage(name, ok, detail) {
      pipe.appendChild(el("li", { class: "stage " + (ok === true ? "stage-ok" : ok === false ? "stage-bad" : "stage-skip") },
        el("span", { class: "stage-icon", "aria-hidden": "true" }, ok === true ? "✓" : ok === false ? "✕" : "–"),
        el("span", { class: "stage-body" }, el("span", { class: "stage-name" }, name,
          el("span", { class: "sr-only" }, ok === true ? " passed" : ok === false ? " refused" : " not reached")),
          detail ? el("span", { class: "stage-detail" }, detail) : null)));
    }

    if (!attest || attest.outcome !== "SIGNED") {
      stage("Verify (server-side)", false, ["Verdict ", verdictBadge(d.verdict, "sm")]);
      stage("Attest", false, attest ? attest.reason : "Not attested.");
      stage("Broker", null, "Not attempted: no attestation exists for this content.");
      stage("Stage 2 (AppConfig pre-start check)", null, "Not reached.");
    } else {
      stage("Verify (server-side)", true, ["Verdict ", verdictBadge(d.verdict, "sm"), " on the server's own replay"]);
      stage("Attested", true, "Signed statement over the exact bytes, environment and rollout strategy.");
      if (d.tampered) {
        stage("Tampered after signing", null, ["Changed ", el("code", null, d.tampered)]);
      }
      var broker = rest.filter(function (s) { return /^broker/.test(s.step); })[0];
      var direct = rest.filter(function (s) { return /^direct/.test(s.step); })[0];
      if (broker) {
        var bok = broker.outcome === "ALLOWED";
        stage("Broker", bok, [broker.step, ". ", bok ? "Allowed." : broker.reason]);
        if (bok) {
          stage("Stage 2 (AppConfig pre-start check)", true, "The PRE_START_DEPLOYMENT extension re-checked the attestation and let it start.");
          stage("Deployed", true, ["Deployment #", num(broker.deployment_number), " · state ", el("code", null, String(broker.action_state || ""))]);
        }
      }
      if (direct) {
        var dok = direct.outcome === "ALLOWED";
        stage("Stage 2 (AppConfig pre-start check)", dok, [direct.step, ". ", dok ? "Allowed." : direct.reason]);
        stage("Deployed", dok ? true : null, dok ? "Started." : "Not deployed.");
      }
    }
    append(out, el("h3", { class: "h3" }, "Step by step"), pipe);

    if (!d.deployed && d.repair && d.repair.options && d.repair.options.length) {
      append(out, repairPanel(d.repair, d));
    }
  }

  // ---------------------------------------------------------------- wire up

  function init() {
    $("api-base").textContent = API;
    var ta = $("editor");
    ta.addEventListener("input", onEditorInput);
    ta.addEventListener("scroll", syncGutter);
    ta.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); runVerify(); }
    });
    $("view-edit").addEventListener("click", function () { setView("edit"); });
    $("view-diff").addEventListener("click", function () { setView("diff"); });
    $("reset").addEventListener("click", function () { if (state.current) { setEditor(editorDocument(state.current)); hideEditorError(); } });
    $("verify").addEventListener("click", runVerify);
    $("deploy").addEventListener("click", runDeploy);
    loadPresets();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
