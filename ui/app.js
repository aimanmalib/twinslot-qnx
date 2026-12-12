// SPDX-License-Identifier: Apache-2.0
// twinslot update replay: reads committed result files (JSON lines) and draws them.
// Texts live in strings.json, result file paths and the play pace in sources.json.
"use strict";

const $ = (id) => document.getElementById(id);
const ui = { strings: {}, lang: "en", sources: [], source: null, data: {}, trial: "ok", k: 1, timer: null, pace: 900 };

function t(key, vars) {
  const table = ui.strings[ui.lang] || {};
  let s = table[key] ?? ui.strings.en?.[key] ?? key;
  for (const [name, value] of Object.entries(vars || {})) s = s.split("{" + name + "}").join(String(value));
  return s;
}

function el(tag, attrs, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else node.setAttribute(k, v);
  }
  for (const kid of kids) if (kid != null) node.append(kid);
  return node;
}

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "ic");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", "#i-" + name);
  svg.append(use);
  return svg;
}

async function fetchText(path) {
  const r = await fetch(path, { cache: "no-store" });
  if (!r.ok) throw Object.assign(new Error(path), { missing: r.status === 404 });
  return r.text();
}

const jsonl = (text) => text.split("\n").filter((l) => l.trim()).map((l) => JSON.parse(l));

async function loadSource(src) {
  const data = { files: [] };
  for (const key of ["attacks", "crashcut", "attacker"]) {
    try {
      const text = await fetchText(src[key]);
      data[key] = key === "attacker" ? JSON.parse(text) : jsonl(text);
      data.files.push(src[key].replace(/^\.\.\//, ""));
    } catch (e) {
      if (!e.missing) throw e;
      data[key] = null;
    }
  }
  return data;
}

// ---- crash-cut replay -------------------------------------------------------

function parseTrial(rows, trial) {
  const trace = [];
  let inside = false;
  for (const r of rows) {
    if (r.event === "trace") inside = r.trial === trial;
    else if (inside && r.event !== "cut" && r.event !== "run") trace.push(r);
  }
  const cuts = rows.filter((r) => r.event === "cut" && r.trial === trial);
  return { trace, cuts };
}

function versions(trace) {
  const v = { active: "a", spare: "b", oldV: "?", newV: "?" };
  for (const r of trace) {
    let m;
    if (r.step === "check" && (m = /version (\d+)/.exec(r.detail))) v.newV = m[1];
    if (r.step === "copy" && (m = /slot ([a-z])/.exec(r.detail))) v.spare = m[1];
    if (r.step === "outcome" && (m = /slot ([a-z]) runs version (\d+)/.exec(r.detail)) && m[1] !== v.spare) v.oldV = m[2];
  }
  if (v.oldV === "?" && /^\d+$/.test(v.newV)) v.oldV = String(Number(v.newV) - 1);
  v.active = v.spare === "a" ? "b" : "a";
  return v;
}

// Slot pictures at the moment of the kill: replay the uncut trace up to point k.
function slotsAt(trace, k, v) {
  let status = "s_idle", active = v.active, trialSeen = false, switched = null;
  for (const r of trace) {
    if (r.event === "point") {
      const s = r.step;
      if (s === "clear") status = "s_clear";
      else if (s === "copy") status = "s_copy";
      else if (s === "re-hash") status = "s_rehash";
      else if (s === "place") status = "s_place";
      else if (s === "write" && /\.json$/.test(r.what)) status = "s_meta";
      else if (s === "write" && r.what === "state" && trialSeen && !switched) status = "s_switch";
      if (r.k === k) break;
    } else if (r.event === "step") {
      if (r.step === "pending") status = "s_pending";
      if (r.step === "trial") { status = "s_trial"; trialSeen = true; }
      const m = r.step === "switch" && /slot ([a-z]) active/.exec(r.detail);
      if (m) { switched = m[1]; active = m[1]; }
    }
  }
  return describe(v, active, switched && switched !== v.spare ? "s_failed" : status);
}

// The old slot holds the old version; the new (spare) slot shows how far the install got.
function describe(v, active, spareStatus) {
  return [v.active, v.spare].sort().map((id) => {
    const running = id === active, isNew = id === v.spare;
    let text, state;
    if (running) { text = t("version", { v: isNew ? v.newV : v.oldV }); state = "run"; }
    else if (isNew) { text = t(spareStatus, { v: v.newV }); state = spareStatus.slice(2); }
    else { text = t("s_old", { v: v.oldV }); state = "old"; }
    return { id, running, text, state };
  });
}

function slotsAfter(cut, v) {
  const m = /(COMMITTED|ROLLED-BACK), version (\d+)/.exec(cut.after) || [];
  if (m[1] === "COMMITTED") return { list: describe(v, v.spare, "s_idle"), end: t("end_committed", { v: m[2] }) };
  if (m[1] === "ROLLED-BACK") return { list: describe(v, v.active, "s_failed"), end: t("end_rolled", { v: m[2] }) };
  return { list: [], end: cut.after };
}

function drawSlots(box, list) {
  box.replaceChildren(...list.map((s) =>
    el("div", { class: "slot", "data-state": s.state, "data-running": String(s.running) },
      el("span", { class: "slot-id", text: t("slot", { id: s.id.toUpperCase() }) }),
      el("span", { class: "slot-role", text: s.running ? t("active") : t("spare") }),
      el("span", { class: "slot-text", text: s.text }),
      el("span", { class: "fill", "aria-hidden": "true" }))));
}

function drawCut() {
  const rows = ui.data.crashcut;
  $("cut-missing").hidden = !!rows;
  $("cut-body").hidden = !rows;
  if (!rows) { $("cut-missing").textContent = t("missing", { file: ui.source.crashcut.replace(/^\.\.\//, "") }); return; }
  const { trace, cuts } = parseTrial(rows, ui.trial);
  if (!cuts.length) return;
  ui.k = Math.min(Math.max(ui.k, 1), cuts.length);
  const v = versions(trace);
  const cut = cuts[ui.k - 1];

  const rail = $("rail");
  if (rail.childElementCount !== cuts.length || rail.dataset.trial !== ui.trial) {
    rail.dataset.trial = ui.trial;
    rail.replaceChildren(...cuts.map((c) => {
      const b = el("button", { type: "button", class: "tick", "data-k": String(c.k), "data-pass": String(c.pass),
        "aria-label": t("killed_at", { k: c.k }) + ": " + c.step + ": " + c.what });
      b.append(el("span", { class: "tick-n num", text: String(c.k) }));
      b.addEventListener("click", () => { stop(); ui.k = c.k; drawCut(); });
      return el("li", {}, b);
    }));
  }
  for (const b of rail.querySelectorAll(".tick")) {
    const on = Number(b.dataset.k) === ui.k;
    b.setAttribute("aria-current", on ? "step" : "false");
    b.dataset.done = String(Number(b.dataset.k) < ui.k);
  }
  $("k-out").textContent = ui.k + " / " + cuts.length;
  $("killed-at").textContent = t("killed_at", { k: ui.k });
  $("step-name").textContent = cut.step + ": " + cut.what;
  drawSlots($("slots-before"), slotsAt(trace, ui.k, v));
  const after = slotsAfter(cut, v);
  drawSlots($("slots-after"), after.list);
  const verdict = $("verdict");
  verdict.replaceChildren(icon(cut.pass ? "ok" : "no"), el("span", { text: (cut.pass ? t("recovered") : t("not_recovered")) + ". " + after.end }));
  verdict.dataset.pass = String(cut.pass);
  $("how").textContent = /next check/.test(cut.after) ? t("how_next") : t("how_resume");
  const all = rows.filter((r) => r.event === "cut");
  $("cut-total").textContent = t("cut_total", { passed: all.filter((r) => r.pass).length, total: all.length });
  $("prev").disabled = ui.k <= 1;
  $("next").disabled = ui.k >= cuts.length;
}

function stop() {
  clearInterval(ui.timer);
  ui.timer = null;
  $("play").setAttribute("aria-pressed", "false");
  $("play").querySelector("span").textContent = t("play");
}

function play() {
  if (ui.timer) return stop();
  const n = $("rail").childElementCount;
  if (ui.k >= n) ui.k = 0;
  $("play").setAttribute("aria-pressed", "true");
  $("play").querySelector("span").textContent = t("pause");
  const tick = () => { ui.k += 1; drawCut(); if (ui.k >= n) stop(); };
  tick();
  ui.timer = setInterval(tick, ui.pace);
}

// ---- attacks and attacker ---------------------------------------------------

function drawAttacks() {
  const rows = ui.data.attacks;
  $("attacks-missing").hidden = !!rows;
  $("attacks-body").hidden = !rows;
  if (!rows) { $("attacks-missing").textContent = t("missing", { file: ui.source.attacks.replace(/^\.\.\//, "") }); return; }
  const out = [];
  let passed = 0, total = 0;
  rows.forEach((r, i) => {
    if (r.event !== "scenario") return;
    const v = rows[i + 1] && rows[i + 1].event === "verify" ? rows[i + 1] : { verdict: "?", reason: "", detail: "" };
    total += 1;
    if (r.pass) passed += 1;
    const accepted = v.verdict === "ACCEPTED";
    out.push(el("tr", { "data-pass": String(r.pass) },
      el("th", { scope: "row" }, el("span", { class: "sc", text: t("sc_" + r.name) }), el("code", { text: r.name })),
      el("td", {}, el("span", { class: "chip", "data-verdict": accepted ? "accepted" : "rejected" },
        icon(accepted ? "ok" : "no"), el("span", { text: v.verdict })),
        el("span", { class: "vs" }, icon(r.pass ? "ok" : "no"), el("span", { text: r.pass ? t("match") : t("mismatch") }))),
      el("td", {}, el("span", { class: "reason", text: accepted ? t("r_none") : t("r_" + v.reason) }),
        el("code", { class: "detail", text: v.detail }))));
  });
  $("attacks-rows").replaceChildren(...out);
  $("attacks-total").textContent = t("attacks_total", { passed, total });
}

function drawAttacker() {
  const rep = ui.data.attacker;
  $("attacker-missing").hidden = !!rep;
  $("attacker-body").hidden = !rep;
  $("attacker-p").textContent = t("attacker_p", { ops: rep ? Object.keys(rep.by_operation || {}).length : "?" });
  if (!rep) { $("attacker-missing").textContent = t("missing", { file: ui.source.attacker.replace(/^\.\.\//, "") }); return; }
  $("attacker-total").textContent = t("attacker_total", { packages: rep.packages, accepted: rep.mutated_accepted });
  $("attacker-meta").textContent = t("attacker_control", { verdict: rep.control }) + ". " + t("attacker_seed", { seed: rep.seed, generator: rep.generator }) + ".";
  const reasons = Object.entries(rep.by_reason || {}).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const max = Math.max(1, ...reasons.map(([, n]) => n));
  $("attacker-bars").replaceChildren(...reasons.map(([reason, n]) =>
    el("li", { style: "--w:" + (n / max).toFixed(4) },
      el("span", { class: "bar-l", text: t("r_" + reason) }),
      el("span", { class: "bar", "aria-hidden": "true" }),
      el("span", { class: "bar-n num", text: String(n) }))));
}

// ---- page ------------------------------------------------------------------

function applyStrings() {
  document.documentElement.lang = ui.lang;
  document.title = t("doc_title");
  for (const n of document.querySelectorAll("[data-i18n]")) n.textContent = t(n.dataset.i18n);
  for (const n of document.querySelectorAll("[data-i18n-label]")) n.setAttribute("aria-label", t(n.dataset.i18nLabel));
  for (const b of document.querySelectorAll("[data-lang]")) b.setAttribute("aria-pressed", String(b.dataset.lang === ui.lang));
  for (const b of document.querySelectorAll("[data-src]")) b.textContent = t(ui.sources.find((s) => s.id === b.dataset.src).label);
  if (ui.timer) $("play").querySelector("span").textContent = t("pause");
}

function drawProvenance() {
  const run = (ui.data.crashcut || ui.data.attacks || []).find((r) => r.event === "run");
  const parts = [];
  if (ui.data.files.length) parts.push(t("source_from", { files: ui.data.files.join(", ") }));
  if (run && run.system) parts.push(t("source_system", { system: run.system }));
  $("provenance").textContent = parts.join(". ");
}

function drawAll() {
  applyStrings();
  drawProvenance();
  drawCut();
  drawAttacks();
  drawAttacker();
}

async function selectSource(id) {
  stop();
  ui.source = ui.sources.find((s) => s.id === id) || ui.sources[0];
  for (const b of document.querySelectorAll("[data-src]")) b.setAttribute("aria-pressed", String(b.dataset.src === ui.source.id));
  ui.data = await loadSource(ui.source);
  ui.k = 1;
  $("rail").replaceChildren();
  drawAll();
}

async function main() {
  try {
    const [strings, conf] = await Promise.all([fetchText("strings.json"), fetchText("sources.json")]);
    ui.strings = JSON.parse(strings);
    const c = JSON.parse(conf);
    ui.sources = c.sources;
    ui.pace = c.play_step_ms || ui.pace;
  } catch (e) {
    $("load-error").hidden = false;
    return;
  }
  const saved = localStorage.getItem("twinslot-lang");
  ui.lang = saved && ui.strings[saved] ? saved : (navigator.language || "").startsWith("ms") ? "ms" : "en";
  const group = $("sources");
  for (const s of ui.sources) {
    const b = el("button", { type: "button", "data-src": s.id, "aria-pressed": "false" });
    b.addEventListener("click", () => selectSource(s.id));
    group.append(b);
  }
  for (const b of document.querySelectorAll("[data-lang]")) b.addEventListener("click", () => {
    ui.lang = b.dataset.lang;
    localStorage.setItem("twinslot-lang", ui.lang);
    $("rail").replaceChildren();
    drawAll();
  });
  for (const b of document.querySelectorAll("[data-trial]")) b.addEventListener("click", () => {
    stop();
    ui.trial = b.dataset.trial;
    for (const o of document.querySelectorAll("[data-trial]")) o.setAttribute("aria-pressed", String(o === b));
    drawCut();
  });
  $("prev").addEventListener("click", () => { stop(); ui.k -= 1; drawCut(); });
  $("next").addEventListener("click", () => { stop(); ui.k += 1; drawCut(); });
  $("play").addEventListener("click", play);
  $("rail").addEventListener("keydown", (e) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    stop();
    ui.k += e.key === "ArrowRight" ? 1 : -1;
    drawCut();
    const on = $("rail").querySelector('[aria-current="step"]');
    if (on) on.focus();
  });
  const wanted = new URLSearchParams(location.search).get("run");
  await selectSource(wanted || ui.sources[0].id);
  const k = Number(new URLSearchParams(location.search).get("k"));
  if (k) { ui.k = k; drawCut(); }
  const trial = new URLSearchParams(location.search).get("trial");
  if (trial) document.querySelector(`[data-trial="${trial}"]`)?.click();
}

main().catch((e) => {
  $("load-error").hidden = false;
  console.error(e);
});
