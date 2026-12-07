"use strict";
// ReliaGear merchandised (unassembled) lighting panels: UI only. Every option and every
// part number comes from /api/merch/catalog (MerchCatalog.export_options()); every BOM
// line, warning and error comes from /api/merch/bom (merch_bom.assemble_bom). The same
// file runs under Flask and under the Pyodide GitHub Pages build (client-pyodide-merch.js).

let CAT = null;
let recomputeTimer = null;
let lastResult = null;
let rowSeq = 0;
let branches = [];          // [{id, qty, series, poles, amps, suffix}]

// UI selection state; normalized against the catalog by syncAll()
const S = {
  family: "", bus_amps: null, circuits: null, main: "", end: "",
  enclosure: "nema1", front_style: "", quarter_turn: false,
  main_kit: "", main_breaker: "", subfeed_kit: "", sub1: "", sub2: "",
  main_lug_size: "", feedthru_lug_size: "",
  neutral_200: false, isolated_ground: false, service_entrance: false,
};

// display labels for the spec's enum values (engine docstring); not part numbers
const MAIN_LABELS = { lug: "Main lug", breaker: "Main breaker" };
const END_LABELS = { none: "None", subfeed: "Sub-feed breaker", feedthru: "Feed-thru lugs" };
const ENCLOSURES = [{ id: "nema1", label: "NEMA 1" }, { id: "nema3r", label: "NEMA 3R" }];
const SAME_AS_FIRST = "__same__";

const $ = (id) => document.getElementById(id);
const uniq = (a) => [...new Set(a)];
const byNum = (a, b) => a - b;
const show = (el, on) => el.classList.toggle("hide", !on);

// ---------------------------------------------------------------- bootstrap
fetch("/api/merch/catalog").then(r => r.json()).then(cat => {
  CAT = cat;
  wireInputs();
  addBranch(false);
  syncAll();
  recompute();
}).catch(err => {
  console.error(err);
  setChip("refused", "Error");
  $("bomOutput").replaceChildren(banner("error", "Could not load the catalog: " + err));
});

// ---------------------------------------------------------------- tabs
$("tabs").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-tab]");
  if (!btn) return;
  document.querySelectorAll("nav.tabs button").forEach(b => b.classList.toggle("active", b === btn));
  document.querySelectorAll(".tabpane").forEach(p => p.classList.toggle("hide", p.dataset.pane !== btn.dataset.tab));
});

// ---------------------------------------------------------------- helpers
function fill(sel, options, current, placeholder) {
  // options: [{value, label}]; returns the value actually selected
  sel.innerHTML = "";
  if (placeholder !== undefined) sel.appendChild(new Option(placeholder, ""));
  for (const o of options) sel.appendChild(new Option(o.label, String(o.value)));
  const vals = options.map(o => String(o.value));
  const v = vals.includes(String(current)) ? String(current) : (placeholder !== undefined ? "" : (vals[0] ?? ""));
  sel.value = v;
  sel.disabled = options.length === 0;
  return v;
}
const pick = (vals, cur) => (vals.map(String).includes(String(cur)) ? vals.find(v => String(v) === String(cur)) : vals[0]);
const family = () => CAT.families.find(f => f.id === S.family);
// ASU interiors ship with lugs and ground bars factory installed (p.11-20 footnote 4)
const factoryLugs = () => { const f = family(); return !!f && f.prefix === "ASU"; };

function currentInterior() {
  return CAT.interiors.find(r => r.family === S.family && r.bus_amps === S.bus_amps &&
    r.circuits === S.circuits && r.mains.includes(S.main) && r.ends.includes(S.end)) || null;
}
function kitsFor(role) {
  return CAT.kits.filter(k => k.role === role && k.family === S.family && k.bus_amps === S.bus_amps);
}
function kitLabel(k) { return `${k.code} — ${k.breaker_type} ${k.amperage} A, ${k.kit_poles}P`; }
function breakerOptions(kit) {
  return (kit ? kit.breakers : []).map(b => ({
    value: b.code,
    label: `${b.desc}, ${b.kaic} kAIC — ${b.code}` + (b.lsi_over ? ` (LSI: set pickup ≤ ${kit.max_breaker_amps} A)` : ""),
  }));
}
function kitNote(kit) {
  if (!kit) return "";
  return `${kit.code} takes ${kit.breakers_per_kit === 2 ? "two" : "one"} ${kit.breaker_type} breaker` +
    `${kit.breakers_per_kit === 2 ? "s" : ""}, ${kit.breaker_poles}-pole, up to ${kit.max_breaker_amps} A each ` +
    `(breaker not included in the kit, p.${kit.page}).`;
}

// ---------------------------------------------------------------- inputs
function wireInputs() {
  const on = (id, fn, ev = "change") => $(id).addEventListener(ev, () => { fn($(id)); syncAll(); recompute(); });
  on("family", el => { S.family = el.value; });
  on("busAmps", el => { S.bus_amps = parseInt(el.value); });
  on("circuits", el => { S.circuits = parseInt(el.value); });
  on("mainType", el => { S.main = el.value; });
  on("endType", el => { S.end = el.value; });
  on("enclosure", el => { S.enclosure = el.value; });
  on("frontStyle", el => { S.front_style = el.value; });
  on("quarterTurn", el => { S.quarter_turn = el.checked; });
  on("mainKit", el => { S.main_kit = el.value; S.main_breaker = ""; });
  on("mainBreaker", el => { S.main_breaker = el.value; });
  on("subKit", el => { S.subfeed_kit = el.value; S.sub1 = ""; S.sub2 = ""; });
  on("subBrk1", el => { S.sub1 = el.value; });
  on("subBrk2", el => { S.sub2 = el.value; });
  on("mainLugSize", el => { S.main_lug_size = el.value; });
  on("ftLugSize", el => { S.feedthru_lug_size = el.value; });
  on("neutral200", el => { S.neutral_200 = el.checked; });
  on("isoGround", el => { S.isolated_ground = el.checked; });
  on("serviceEntrance", el => { S.service_entrance = el.checked; });
  $("addBranch").addEventListener("click", () => { addBranch(true); recompute(); });
  $("copyBtn").addEventListener("click", copyBom);
  $("csvBtn").addEventListener("click", downloadCsv);
  $("printBtn").addEventListener("click", () => window.print());
}

// ---------------------------------------------------------------- cascade (catalog-driven)
function syncAll() {
  syncInterior();
  syncBoxAndFront();
  syncMainAndSub();
  syncLugsAndAccessories();
  renderBranches();
}

function syncInterior() {
  fill($("family"), CAT.families.map(f => ({ value: f.id, label: f.label })), S.family);
  S.family = $("family").value;

  const rowsF = CAT.interiors.filter(r => r.family === S.family);
  const amps = uniq(rowsF.map(r => r.bus_amps)).sort(byNum);
  S.bus_amps = pick(amps, S.bus_amps);
  fill($("busAmps"), amps.map(a => ({ value: a, label: a + " A" })), S.bus_amps);

  const rowsA = rowsF.filter(r => r.bus_amps === S.bus_amps);
  const ckts = uniq(rowsA.map(r => r.circuits)).sort(byNum);
  S.circuits = pick(ckts, S.circuits);
  fill($("circuits"), ckts.map(c => ({ value: c, label: String(c) })), S.circuits);

  const rowsC = rowsA.filter(r => r.circuits === S.circuits);
  const mainOrder = Object.keys(MAIN_LABELS);
  const mains = uniq(rowsC.flatMap(r => r.mains)).sort((a, b) => mainOrder.indexOf(a) - mainOrder.indexOf(b));
  S.main = pick(mains, S.main);
  fill($("mainType"), mains.map(m => ({ value: m, label: MAIN_LABELS[m] || m })), S.main);

  const rowsM = rowsC.filter(r => r.mains.includes(S.main));
  const endOrder = Object.keys(END_LABELS);
  const ends = uniq(rowsM.flatMap(r => r.ends)).sort((a, b) => endOrder.indexOf(a) - endOrder.indexOf(b));
  S.end = pick(ends, S.end);
  fill($("endType"), ends.map(e => ({ value: e, label: END_LABELS[e] || e })), S.end);

  const it = currentInterior(), f = family();
  $("interiorCode").value = it ? it.code : "—";
  $("boxHeight").value = it ? it.box_height + "″" : "—";
  $("interiorNote").textContent = it && f
    ? `${f.voltage}${f.kaic_note ? ", " + f.kaic_note : ""} · panel type ${f.panel_type} · ` +
      `${it.circuits} circuits · BuyLog p.${it.page}`
    : "";
}

function syncBoxAndFront() {
  const it = currentInterior();
  S.enclosure = pick(ENCLOSURES.map(e => e.id), S.enclosure);
  fill($("enclosure"), ENCLOSURES.map(e => ({ value: e.id, label: e.label })), S.enclosure);
  const box = it && CAT.boxes.find(b => b.height === it.box_height);
  $("boxCode").value = box ? box[S.enclosure] : "—";

  const nema1 = S.enclosure === "nema1";
  show($("frontStyleField"), nema1);
  show($("frontCodeField"), nema1);
  if (!nema1) show($("qtField"), false);
  const note = $("frontNote");
  note.textContent = "";
  if (!it) return;
  if (!nema1) {
    note.textContent = "Fronts are listed for NEMA 1 only (p.11-21); a NEMA 3R box has no separate front." +
      (factoryLugs() ? " ASU interiors require a quarter-turn front; the BOM flags this for confirmation." : "");
    return;
  }
  const styles = Object.entries(CAT.front_styles).map(([k, v]) => ({ value: k, label: v }));
  const keys = styles.map(s => s.value);
  if (!keys.includes(S.front_style)) S.front_style = keys.includes("standard_surface") ? "standard_surface" : keys[0];
  fill($("frontStyle"), styles, S.front_style);

  const rows = CAT.fronts.filter(r => r.height === it.box_height);
  const hasQT = rows.some(r => r.quarter_turn), hasStd = rows.some(r => !r.quarter_turn);
  const qt = $("quarterTurn");
  let effQT = false;
  if (hasQT && hasStd) {
    show($("qtField"), true);
    if (factoryLugs()) {
      qt.checked = true; qt.disabled = true; effQT = true;
      note.textContent = "ASU interiors require a quarter-turn front (p.11-20 footnote 4).";
    } else {
      qt.disabled = false; qt.checked = !!S.quarter_turn; effQT = qt.checked;
      note.textContent = "Quarter-turn front is optional at this height (p.11-21 footnote 1).";
    }
  } else {
    show($("qtField"), false);
    effQT = hasQT;
    if (hasQT) note.textContent = `${it.box_height}″ fronts are listed with a quarter-turn lock only (p.11-21 footnote 2).`;
  }
  const row = rows.find(r => r.quarter_turn === effQT) || rows[0];
  $("frontCode").value = row ? row[S.front_style] : "—";
  S._effQT = effQT;
}

function syncMainAndSub() {
  // main breaker kit + breaker
  const isBrk = S.main === "breaker";
  show($("mainBlock"), isBrk);
  show($("mainLugBlock"), !isBrk);
  show($("ftBlock"), S.end === "feedthru");
  if (isBrk) {
    const kits = kitsFor("main");
    S.main_kit = fill($("mainKit"), kits.map(k => ({ value: k.code, label: kitLabel(k) })), S.main_kit,
      kits.length ? "— select kit —" : "none listed");
    const kit = kits.find(k => k.code === S.main_kit);
    S.main_breaker = fill($("mainBreaker"), breakerOptions(kit), S.main_breaker,
      kit ? "— select breaker —" : "select a kit first");
    $("mainKitNote").textContent = kitNote(kit);
  }

  // sub-feed kit + 1 or 2 breakers
  const isSub = S.end === "subfeed";
  show($("subBlock"), isSub);
  if (isSub) {
    const kits = kitsFor("subfeed");
    S.subfeed_kit = fill($("subKit"), kits.map(k => ({ value: k.code, label: kitLabel(k) })), S.subfeed_kit,
      kits.length ? "— select kit —" : "none listed");
    const kit = kits.find(k => k.code === S.subfeed_kit);
    const opts = breakerOptions(kit);
    const two = !!kit && kit.breakers_per_kit === 2;
    $("subBrk1Label").textContent = two ? "First sub-feed breaker" : "Sub-feed breaker";
    S.sub1 = fill($("subBrk1"), opts, S.sub1, kit ? "— select breaker —" : "select a kit first");
    show($("subBrk2Field"), two);
    if (two) {
      S.sub2 = fill($("subBrk2"), [{ value: SAME_AS_FIRST, label: "Same as first" }, ...opts], S.sub2, "(none)");
    } else {
      S.sub2 = "";
    }
    $("subKitNote").textContent = kitNote(kit);
  }
}

function syncLugsAndAccessories() {
  const asu = factoryLugs();
  const needMain = S.main === "lug", needFt = S.end === "feedthru";
  const lugs = CAT.main_lug_kits.filter(r => r.amps === S.bus_amps);
  const lugOpts = lugs.map(r => ({ value: r.size, label: `${r.code} — ${r.wire_range}` }));
  const defSize = (cur) => pick(lugs.map(r => r.size), cur || "standard");

  show($("mainLugField"), !asu && needMain);
  show($("ftLugField"), !asu && needFt);
  if (!asu && needMain) S.main_lug_size = fill($("mainLugSize"), lugOpts, defSize(S.main_lug_size));
  if (!asu && needFt) S.feedthru_lug_size = fill($("ftLugSize"), lugOpts, defSize(S.feedthru_lug_size));

  const lugInfo = asu ? "Lugs come factory installed on ASU interiors (p.11-20 footnote 4)."
    : (!lugs.length ? `No lug kit is listed at ${S.bus_amps} A (p.11-24).` : "");
  $("mainLugInfo").textContent = needMain ? lugInfo : "";
  $("ftLugInfo").textContent = needFt ? lugInfo : "";

  show($("igField"), !asu);
  show($("igTitle"), !asu);
  if (asu) S.isolated_ground = false;
  $("neutral200").checked = S.neutral_200;
  $("isoGround").checked = S.isolated_ground;
  $("serviceEntrance").checked = S.service_entrance;
  $("accNote").textContent = asu ? "Ground bars come factory installed on ASU interiors; no isolated-ground kit is listed." : "";
}

// ---------------------------------------------------------------- branch breakers
function branchRowsForPanel() {
  const panel = CAT.panel_of_family[S.family];
  const f = family();
  const phases = f ? f.phases : 3;
  // a 1-phase (two-leg) panel takes 1- and 2-pole breakers; 3-phase takes up to 3 poles
  const maxPoles = phases === 1 ? 2 : phases;
  return CAT.branch.filter(r => r.panel === panel && r.poles <= maxPoles);
}
function addBranch(render) {
  branches.push({ id: ++rowSeq, qty: 1, series: "", poles: null, amps: null, suffix: "" });
  if (render) renderBranches();
}
function normalizeBranch(b) {
  // cascade series -> poles -> amps -> option, each from the catalog rows that remain
  const rows = branchRowsForPanel();
  const series = uniq(rows.map(r => r.series));
  b.series = pick(series, b.series);
  const rS = rows.filter(r => r.series === b.series);
  const poles = uniq(rS.map(r => r.poles)).sort(byNum);
  b.poles = pick(poles, b.poles);
  const rP = rS.filter(r => r.poles === b.poles);
  const amps = uniq(rP.map(r => r.amps)).sort(byNum);
  b.amps = pick(amps, b.amps);
  const row = rP.find(r => r.amps === b.amps) || null;
  const suffixes = row ? row.footnotes.map(fn => CAT.suffix_options[String(fn)]).filter(Boolean) : [];
  if (!suffixes.some(s => s.suffix === b.suffix)) b.suffix = "";
  return { rows, series, rS, poles, amps, row, suffixes };
}
function renderBranches() {
  const tb = $("branchRows");
  tb.innerHTML = "";
  branches.forEach(b => tb.appendChild(branchRowEl(b)));
  updatePoles();
}
function branchRowEl(b) {
  const tr = document.createElement("tr");
  const td = (el) => { const c = document.createElement("td"); if (el) c.appendChild(el); tr.appendChild(c); return c; };

  const qty = document.createElement("input");
  qty.type = "number"; qty.min = 1; qty.value = b.qty; qty.style.width = "64px";
  qty.addEventListener("input", () => { b.qty = Math.max(0, parseInt(qty.value || "0")); updatePoles(); recompute(); });
  td(qty);

  const sSeries = document.createElement("select"), sPoles = document.createElement("select"),
    sAmps = document.createElement("select"), sSuffix = document.createElement("select");
  [sSeries, sPoles, sAmps, sSuffix].forEach(s => td(s));
  const pill = document.createElement("span"); pill.className = "code-pill";
  td(pill);
  const x = document.createElement("button"); x.className = "icon-x"; x.textContent = "×"; x.title = "remove";
  x.addEventListener("click", () => { branches = branches.filter(r => r.id !== b.id); renderBranches(); recompute(); });
  td(x);

  function paint() {
    const n = normalizeBranch(b);
    fill(sSeries, n.series.map(s => {
      const r = n.rows.find(rr => rr.series === s);
      return { value: s, label: `${s} (${r.kaic} kAIC)` };
    }), b.series);
    fill(sPoles, n.poles.map(p => ({ value: p, label: p + "P" })), b.poles);
    fill(sAmps, n.amps.map(a => ({ value: a, label: a + " A" })), b.amps);
    fill(sSuffix, n.suffixes.map(s => ({ value: s.suffix, label: s.label })), b.suffix,
      n.suffixes.length ? "Standard" : "Standard (no options)");
    sSuffix.disabled = n.suffixes.length === 0;
    b.code = n.row ? n.row.code : "";
    pill.textContent = n.row ? n.row.code + (b.suffix || "") : "no match";
    pill.classList.toggle("bad", !n.row);
    pill.title = b.suffix ? "Suffix appended per the p.11-25 footnote rule" : (n.row ? "p." + n.row.page : "");
  }
  sSeries.addEventListener("change", () => { b.series = sSeries.value; paint(); updatePoles(); recompute(); });
  sPoles.addEventListener("change", () => { b.poles = parseInt(sPoles.value); paint(); updatePoles(); recompute(); });
  sAmps.addEventListener("change", () => { b.amps = parseInt(sAmps.value); paint(); recompute(); });
  sSuffix.addEventListener("change", () => { b.suffix = sSuffix.value; paint(); recompute(); });
  paint();
  return tr;
}
function updatePoles() {
  const it = currentInterior();
  const used = branches.reduce((s, b) => s + (b.code ? (b.qty || 0) * (b.poles || 0) : 0), 0);
  const cap = it ? it.circuits : 0;
  const el = $("polesCounter");
  el.textContent = `Poles used ${used} / ${cap} circuits`;
  el.classList.toggle("over", used > cap);
}

// ---------------------------------------------------------------- spec + recompute
function buildSpec() {
  const spec = {
    family: S.family, bus_amps: S.bus_amps, circuits: S.circuits, main: S.main, end: S.end,
    enclosure: S.enclosure,
    neutral_200: S.neutral_200, isolated_ground: S.isolated_ground, service_entrance: S.service_entrance,
    branches: branches.filter(b => b.code && b.qty > 0).map(b => ({ qty: b.qty, code: b.code, suffix: b.suffix || "" })),
  };
  if (S.enclosure === "nema1") {
    spec.front_style = S.front_style;
    spec.quarter_turn = !!S._effQT;
  }
  if (S.main === "breaker") { spec.main_kit = S.main_kit; spec.main_breaker = S.main_breaker; }
  if (S.end === "subfeed") {
    spec.subfeed_kit = S.subfeed_kit;
    const second = S.sub2 === SAME_AS_FIRST ? S.sub1 : S.sub2;
    spec.subfeed_breakers = [S.sub1, second].filter(Boolean);
  }
  if (!factoryLugs()) {
    if (S.main === "lug") spec.main_lug_size = S.main_lug_size || "standard";
    if (S.end === "feedthru") spec.feedthru_lug_size = S.feedthru_lug_size || "standard";
  }
  return spec;
}
function recompute() {
  clearTimeout(recomputeTimer);
  recomputeTimer = setTimeout(() => {
    const spec = buildSpec();
    fetch("/api/merch/bom", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(spec) })
      .then(r => r.json())
      .then(renderResult)
      .catch(err => renderResult({ status: "error", errors: [String(err)], warnings: [], lines: [], summary: {} }));
  }, 200);
}

// ---------------------------------------------------------------- render result
function setChip(cls, text) {
  const c = $("statusChip");
  c.className = "status-chip " + (cls || "");
  c.textContent = text;
}
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
function banner(kind, title, items) {
  const d = el("div", "banner " + kind);
  d.appendChild(el("div", null, title));
  if (items && items.length) {
    const ul = el("ul");
    items.forEach(t => ul.appendChild(el("li", null, t)));
    d.appendChild(ul);
  }
  return d;
}
function kvEl(k, v) {
  const d = el("div", "kv");
  d.append(el("span", null, k), el("span", null, v));
  return d;
}

function renderResult(res) {
  lastResult = res;
  renderBom(res);
  renderDrawing(res);
}

// ---------------------------------------------------------------- render BOM (SuperBox style)
function renderBom(res) {
  const out = $("bomOutput");
  out.innerHTML = "";
  const warnings = res.warnings || [], errors = res.errors || [];
  const hasLines = res.status !== "error" && (res.lines || []).length > 0;
  ["copyBtn", "csvBtn"].forEach(id => { $(id).disabled = !hasLines; });

  if (res.status === "error") {
    setChip("refused", "NEEDS INPUT");
    out.appendChild(banner("error", "No BOM — fix the following:", errors.length ? errors : ["unknown error"]));
    if (warnings.length) out.appendChild(banner("warnlist", "Warnings", warnings));
    return;
  }
  const s = res.summary || {};
  if (res.status === "warn")
    setChip("ambiguous", `OK — ${s.interior} · ${warnings.length} warning${warnings.length === 1 ? "" : "s"}`);
  else setChip("ok", "OK — " + (s.interior || ""));

  if (warnings.length)
    out.appendChild(banner("warnlist", `${warnings.length} warning${warnings.length === 1 ? "" : "s"} — confirm with ABB`, warnings));

  // BOM table: Qty / Part number / Description / Pg, notes under the description
  const tbl = el("table", "bom");
  tbl.innerHTML = '<thead><tr><th class="qty">Qty</th><th>Part number</th><th>Description</th><th class="pg">Pg</th></tr></thead>';
  const tb = el("tbody");
  for (const ln of res.lines) {
    const tr = el("tr");
    tr.appendChild(el("td", "qty", String(ln.qty)));
    const pn = el("td", "pn", ln.code);
    if (ln.derived) {
      const b = el("span", "badge-derived", "built from footnote rule");
      b.title = "This combined code is not printed in the BuyLog; it is formed by the footnote rule.";
      pn.appendChild(b);
    }
    tr.appendChild(pn);
    const d = el("td", null);
    d.appendChild(el("div", null, ln.desc + (ln.kaic != null ? ` (${ln.kaic} kAIC)` : "")));
    (ln.notes || []).forEach(n => d.appendChild(el("div", "bom-note" + (warnings.includes(n) ? " warn" : ""), n)));
    tr.appendChild(d);
    tr.appendChild(el("td", "pg", ln.page));
    tb.appendChild(tr);
  }
  tbl.appendChild(tb);
  const wrap = el("div", "table-scroll");
  wrap.appendChild(tbl);
  out.appendChild(wrap);

  // validation boxes, as on the SuperBox BOM tab
  const f = CAT.families.find(x => x.id === s.family) || {};
  const encl = (ENCLOSURES.find(e => e.id === s.enclosure) || {}).label || s.enclosure;
  const v = el("div", "validation");
  v.appendChild(vbox("Selected interior", [
    kvEl("Product", s.interior),
    kvEl("System", `${s.voltage}${f.kaic_note ? ", " + f.kaic_note : ""}`),
    kvEl("Type", `${s.panel_type} · ${s.bus_amps} A bus · ${MAIN_LABELS[s.main]} · ${END_LABELS[s.end]}`),
  ]));
  v.appendChild(vbox("Enclosure", [
    kvEl("Box", `${s.box} — ${s.box_height}″ × 20″, ${encl}`),
    kvEl("Front", s.front ? `${s.front.code} — ${s.front.style}${s.front.quarter_turn ? ", quarter-turn" : ""}` : "none (NEMA 3R)"),
  ]));
  v.appendChild(vbox("Circuits", [bar(s.poles_used || 0, s.circuits, "poles used", "circuits")]));
  v.appendChild(vbox("Ratings", [
    kvEl("Main breaker", s.main_kaic != null ? s.main_kaic + " kAIC" : "— (main lug)"),
    kvEl("Lowest branch breaker", s.branch_min_kaic != null ? s.branch_min_kaic + " kAIC" : "—"),
  ]));
  out.appendChild(v);
}

function vbox(title, children) {
  const d = el("div", "vbox");
  d.appendChild(el("h3", null, title));
  children.forEach(c => d.appendChild(c));
  return d;
}
function bar(used, cap, usedLbl, capLbl) {
  const pct = cap ? Math.min(100, Math.round(used / cap * 100)) : 0;
  const cls = used > cap ? "over" : (pct >= 85 ? "warn" : "");
  const d = el("div");
  d.innerHTML = `<div class="bar"><i class="${cls}" style="width:${pct}%"></i></div>
                 <div class="bar-label"><span>${used} ${usedLbl}</span><span>${cap} ${capLbl}</span></div>`;
  return d;
}

// ---------------------------------------------------------------- drawing tab (SuperBox style)
const SERIES_COLOR = {
  THQB: "#5b8def", THHQB: "#3f6fd1", TEY: "#8e7cc3", TEYF: "#6f5bb0",
  TEYD: "#2f9e7c", TEYH: "#e0892f", TEYL: "#d2552a",
  XT1: "#5b8def", XT4: "#2f9e7c", XT5: "#e0892f", A2: "#c2417a", default: "#7a8691",
};
const color = (k) => SERIES_COLOR[k] || SERIES_COLOR.default;
const esc = (t) => String(t == null ? "" : t).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function renderDrawing(res) {
  const out = $("drawingOutput");
  out.innerHTML = "";
  $("printBtn").disabled = res.status === "error" || !res.layout;
  if (res.status === "error" || !res.layout) {
    out.appendChild(banner("error", "No drawing — " + ((res.errors || [])[0] || "incomplete configuration")));
    return;
  }
  const s = res.summary, lay = res.layout, f = CAT.families.find(x => x.id === s.family) || {};
  const encl = (ENCLOSURES.find(e => e.id === s.enclosure) || {}).label || s.enclosure;
  const system = f.phases === 1 ? "1Ø, 3-wire" : "3Ø, 4-wire";
  const spec = (k, val) => `<div class="spec"><span>${k}</span><span>${val}</span></div>`;
  const miniBom = (lines) => `<table class="minibom"><thead><tr><th class="q">Qty</th><th>Cat #</th><th>Description</th></tr></thead>
    <tbody>${lines.map(l => `<tr><td class="q">${l.qty}</td><td class="c">${esc(l.code)}</td><td>${esc(l.desc)}</td></tr>`).join("")}</tbody></table>`;

  // ----- left: panel marks -----
  const m = lay.main, e = lay.end;
  let mainSpecs;
  if (m.kind === "breaker") {
    mainSpecs = spec("Type", "Main breaker") + spec("Breaker kit", esc(m.kit)) + spec("Catalog no.", esc(m.breaker)) +
      spec("Frame", esc(m.frame)) + spec("Amps", m.amps + " A") + spec("Poles", m.poles) +
      spec("Int. rating", m.kaic != null ? m.kaic + " kAIC" : "&mdash;") +
      spec("Terminal lug", m.lug ? esc(m.lug) : "&mdash;");
  } else {
    mainSpecs = spec("Type", "Main lugs") +
      spec("Lug kit", m.factory ? "Factory installed (ASU)" : esc(m.lug || "—")) +
      (m.wire_range ? spec("Wire range", esc(m.wire_range)) : "");
  }
  let endSpecs;
  if (e.kind === "subfeed") {
    endSpecs = spec("Type", "Sub-feed breaker") + spec("Breaker kit", esc(e.kit)) +
      e.breakers.map((b, i) => spec(e.breakers.length > 1 ? `Breaker ${i + 1}` : "Breaker",
        `${esc(b.code)} (${b.amps} A ${b.poles}P, ${b.kaic} kAIC)`)).join("");
  } else if (e.kind === "feedthru") {
    endSpecs = spec("Type", "Feed-thru lugs") + spec("Lug kit", e.factory ? "Factory installed (ASU)" : esc(e.lug || "—"));
  } else {
    endSpecs = spec("Type", "None");
  }
  const boxLines = res.lines.filter(l => l.step === 2 || l.step === 3);
  const intLines = res.lines.filter(l => l.step !== 2 && l.step !== 3);

  const marks = el("div", "marks");
  marks.innerHTML =
    `<h3>Panel marks &mdash; technical specifications</h3>` +
    spec("Panel type", `ReliaGear ${s.panel_type} (merchandised)`) +
    spec("Interior", esc(s.interior)) +
    spec("Amps", s.bus_amps + " A") +
    spec("Voltage", esc(s.voltage)) +
    spec("System", system) +
    spec("Main type", MAIN_LABELS[s.main]) +
    spec("Enclosure", encl) +
    spec("Mounting", s.front ? s.front.mounting : "&mdash;") +
    spec("Front", s.front ? `${esc(s.front.style)}${s.front.quarter_turn ? ", quarter-turn" : ""}` : "None (NEMA 3R)") +
    spec("Box (H&times;W)", `${s.box_height} &times; 20 in`) +
    `<h3>Main disconnect device</h3>` + mainSpecs +
    `<h3>Opposite end</h3>` + endSpecs +
    `<h3>Branch circuits</h3>` +
    spec("Poles used", `${s.poles_used} / ${s.circuits}`) +
    spec("Spaces", Math.max(0, s.circuits - s.poles_used)) +
    spec("Lowest branch rating", s.branch_min_kaic != null ? s.branch_min_kaic + " kAIC" : "&mdash;") +
    `<h3>Box BOM</h3>` + miniBom(boxLines) +
    `<h3>Interior BOM</h3>` + miniBom(intLines);

  // ----- right: layout diagram -----
  const diagram = el("div", "diagram");
  const mainShort = m.kind === "breaker" ? `${m.frame} ${m.amps}A MB` : "MLO";
  diagram.innerHTML =
    `<div class="title">${esc(s.interior)} &mdash; ${s.bus_amps} A ${mainShort} ${encl}</div>` +
    drawPanelSVG(lay) +
    `<div class="dims">Box ${lay.box_height}" &times; ${lay.box_width}" W &middot; ${s.poles_used}/${lay.circuits} circuits used</div>` +
    (lay.overflow.length ? `<div class="mnote warn-note">Not placed (no room on either side): ${lay.overflow.map(esc).join(", ")}</div>` : "") +
    legend(lay);

  const sheet = el("div", "sheet");
  sheet.append(marks, diagram);
  out.appendChild(sheet);
}

function legend(lay) {
  const keys = uniq([
    ...(lay.main.kind === "breaker" ? [lay.main.frame] : []),
    ...[...lay.left, ...lay.right].map(b => b.series),
    ...(lay.end.kind === "subfeed" ? lay.end.breakers.map(b => b.frame) : []),
  ].filter(Boolean));
  if (!keys.length) return "";
  return `<div class="legend">${keys.map(k => `<span><i style="background:${color(k)}"></i>${esc(k)}</span>`).join("")}</div>`;
}

function drawPanelSVG(lay) {
  const unit = 18, colW = 132, busW = 34, endH = 46;
  const LM = 58, RM = 36, TM = 14, BM = 40;
  const innerW = colW * 2 + busW;
  const hasEnd = lay.end.kind !== "none";
  const yMain = TM, yRows = yMain + endH + 10;
  const rowsH = lay.rows * unit;
  const yEnd = yRows + rowsH + 10;
  const yBot = hasEnd ? yEnd + endH : yRows + rowsH;
  const W = LM + innerW + RM, H = yBot + BM;
  const xL = LM, xBus = LM + colW, xR = LM + colW + busW;

  let s = `<rect x="${xL - 8}" y="${yMain - 6}" width="${innerW + 16}" height="${yBot - yMain + 12}" rx="3" fill="none" stroke="#c7ccd0" stroke-dasharray="4 3"/>`;

  // main section at the top
  const m = lay.main;
  if (m.kind === "breaker") {
    s += `<rect x="${xL}" y="${yMain}" width="${innerW}" height="${endH}" rx="3" fill="${color(m.frame)}" stroke="#111" stroke-width="1.5"/>
          <text x="${xL + innerW / 2}" y="${yMain + 20}" text-anchor="middle" font-size="12" font-weight="700" fill="#fff">MAIN ${esc(m.frame)} ${m.amps}A ${m.poles}P</text>
          <text x="${xL + innerW / 2}" y="${yMain + 35}" text-anchor="middle" font-size="9" fill="#fff">${esc(m.breaker)} · kit ${esc(m.kit)}</text>`;
  } else {
    s += `<rect x="${xL}" y="${yMain}" width="${innerW}" height="${endH}" rx="3" fill="#888" stroke="#111" stroke-width="1.5"/>
          <text x="${xL + innerW / 2}" y="${yMain + 20}" text-anchor="middle" font-size="12" font-weight="700" fill="#fff">MAIN LUGS ${lay.bus_amps}A</text>
          <text x="${xL + innerW / 2}" y="${yMain + 35}" text-anchor="middle" font-size="9" fill="#fff">${m.factory ? "factory installed" : esc(m.lug || "")}</text>`;
  }

  // bus strip with phase letters, and the two branch columns
  s += `<rect x="${xBus}" y="${yRows}" width="${busW}" height="${rowsH}" fill="#f1f3f5" stroke="#c7ccd0"/>`;
  s += `<rect x="${xL}" y="${yRows}" width="${colW}" height="${rowsH}" fill="#fcfcfc" stroke="#c7ccd0"/>`;
  s += `<rect x="${xR}" y="${yRows}" width="${colW}" height="${rowsH}" fill="#fcfcfc" stroke="#c7ccd0"/>`;
  for (let r = 0; r < lay.rows; r++) {
    const y = yRows + r * unit;
    if (r) {
      s += `<line x1="${xL}" y1="${y}" x2="${xL + colW}" y2="${y}" stroke="#eef1f3"/>`;
      s += `<line x1="${xR}" y1="${y}" x2="${xR + colW}" y2="${y}" stroke="#eef1f3"/>`;
    }
    s += `<text x="${xBus + busW / 2}" y="${y + 12}" text-anchor="middle" font-size="9" font-weight="700" fill="#6b7680">${lay.phase_seq[r]}</text>`;
    s += `<text x="${xL - 6}" y="${y + 12}" text-anchor="end" font-size="8" fill="#9aa3aa">${2 * r + 1}</text>`;
    s += `<text x="${xR + colW + 6}" y="${y + 12}" text-anchor="start" font-size="8" fill="#9aa3aa">${2 * r + 2}</text>`;
  }
  const used = { left: new Set(), right: new Set() };
  const block = (b, x0, side) => {
    const y = yRows + b.row * unit, h = b.poles * unit;
    for (let i = 0; i < b.poles; i++) used[side].add(b.row + i);
    const label = `${b.amps}A${b.poles > 1 ? " " + b.poles + "P" : ""}${b.suffix ? " " + b.suffix : ""}`;
    return `<rect x="${x0 + 2}" y="${y + 1}" width="${colW - 4}" height="${h - 2}" rx="2" fill="${color(b.series)}" opacity="0.92"><title>${esc(b.code)}</title></rect>
            <text x="${x0 + colW / 2}" y="${y + h / 2 + 4}" text-anchor="middle" font-size="10" font-weight="700" fill="#fff">${esc(label)}</text>`;
  };
  lay.left.forEach(b => { s += block(b, xL, "left"); });
  lay.right.forEach(b => { s += block(b, xR, "right"); });
  for (let r = 0; r < lay.rows; r++) {
    const y = yRows + r * unit + 12;
    if (!used.left.has(r)) s += `<text x="${xL + colW / 2}" y="${y}" text-anchor="middle" font-size="8" fill="#c3c8cc">space</text>`;
    if (!used.right.has(r)) s += `<text x="${xR + colW / 2}" y="${y}" text-anchor="middle" font-size="8" fill="#c3c8cc">space</text>`;
  }

  // opposite end at the bottom
  const e = lay.end;
  if (e.kind === "subfeed") {
    const brk = e.breakers.map(b => `${b.frame} ${b.amps}A ${b.poles}P`).join(" + ");
    const col = e.breakers.length ? color(e.breakers[0].frame) : SERIES_COLOR.default;
    s += `<rect x="${xL}" y="${yEnd}" width="${innerW}" height="${endH}" rx="3" fill="${col}" stroke="#111" stroke-width="1.5"/>
          <text x="${xL + innerW / 2}" y="${yEnd + 20}" text-anchor="middle" font-size="12" font-weight="700" fill="#fff">SUB-FEED ${esc(brk || "")}</text>
          <text x="${xL + innerW / 2}" y="${yEnd + 35}" text-anchor="middle" font-size="9" fill="#fff">kit ${esc(e.kit || "")}</text>`;
  } else if (e.kind === "feedthru") {
    s += `<rect x="${xL}" y="${yEnd}" width="${innerW}" height="${endH}" rx="3" fill="#888" stroke="#111" stroke-width="1.5"/>
          <text x="${xL + innerW / 2}" y="${yEnd + 20}" text-anchor="middle" font-size="12" font-weight="700" fill="#fff">FEED-THRU LUGS</text>
          <text x="${xL + innerW / 2}" y="${yEnd + 35}" text-anchor="middle" font-size="9" fill="#fff">${e.factory ? "factory installed" : esc(e.lug || "")}</text>`;
  }

  // dimension lines
  const vx = LM - 34;
  s += `<line x1="${vx}" y1="${yMain - 6}" x2="${vx}" y2="${yBot + 6}" stroke="#555" marker-start="url(#ma)" marker-end="url(#ma)"/>
        <text x="${vx - 5}" y="${(yMain + yBot) / 2}" text-anchor="middle" font-size="9" fill="#555" transform="rotate(-90 ${vx - 5} ${(yMain + yBot) / 2})">${lay.box_height}" H box</text>`;
  const hy = yBot + 26;
  s += `<line x1="${xL - 8}" y1="${hy}" x2="${xL + innerW + 8}" y2="${hy}" stroke="#555" marker-start="url(#ma)" marker-end="url(#ma)"/>
        <text x="${xL + innerW / 2}" y="${hy - 4}" text-anchor="middle" font-size="9" fill="#555">${lay.box_width}" W</text>`;

  return `<svg viewBox="0 0 ${W} ${H}" width="100%" style="max-width:${W}px" xmlns="http://www.w3.org/2000/svg">
    <defs><marker id="ma" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto">
      <path d="M0,4 L8,1 L8,7 Z" fill="#555"/></marker></defs>
    ${s}
  </svg>`;
}

// ---------------------------------------------------------------- export
function bomRows() {
  if (!lastResult || lastResult.status === "error") return [];
  return lastResult.lines.map(l => [l.step_name, l.qty, l.code, l.desc, l.page,
    (l.derived ? "[built from footnote rule] " : "") + (l.notes || []).join(" | ")]);
}
const HEAD = ["Step", "Qty", "Part number", "Description", "BuyLog page", "Notes"];
function flash(msg) { const m = $("copiedMsg"); m.textContent = msg; setTimeout(() => { m.textContent = ""; }, 2000); }
function copyBom() {
  const rows = bomRows();
  if (!rows.length) return;
  const tsv = [HEAD, ...rows].map(r => r.map(c => String(c).replace(/[\t\n]/g, " ")).join("\t")).join("\n");
  const done = () => flash("Copied");
  if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(tsv).then(done, () => fallbackCopy(tsv, done));
  else fallbackCopy(tsv, done);
}
function fallbackCopy(text, done) {
  const ta = document.createElement("textarea");
  ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
  document.body.appendChild(ta); ta.select();
  try { document.execCommand("copy"); done(); } catch (e) { flash("Copy failed"); }
  ta.remove();
}
function downloadCsv() {
  const rows = bomRows();
  if (!rows.length) return;
  const q = (c) => { const s = String(c); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
  const csv = [HEAD, ...rows].map(r => r.map(q).join(",")).join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["﻿" + csv], { type: "text/csv" }));
  a.download = `merch-bom-${(lastResult.summary && lastResult.summary.interior) || "panel"}.csv`;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
