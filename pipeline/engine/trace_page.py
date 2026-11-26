"""The trace sheets as one self-contained HTML page (trace_sheets.py writes it; no network, no library).

The page holds KiCad's own drawing of every schematic page once (black ink, as symbols), the wire geometry with the
net of every wire, and the review items. The browser draws the highlighter under the ink, so the ink stays sharp.
It opens from the file system, prints one sheet per item and page (Ctrl+P), and keeps ticks and notes in the browser.
"""
import json
import re

import netnames as NN

PAGE = r"""<meta charset="utf-8">
<title>__TITLE__</title>
<meta name="claude:viewport-fit-sides" content="cover">
<style>
:root {
  --bg: #f1efe9; --panel: #fbfaf7; --fg: #1d1c19; --muted: #6a665d; --line: #d8d3c7; --accent: #1f5f99;
  --paper: #fffefb; --ink-chip: #ebe8df; --ok: #1f7a3d; --okbg: #e6f4ea; --warn: #9a5b00; --warnbg: #fdf1dc;
  --bad: #b3261e; --badbg: #fbe9e7; --sel: #e3edf7;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg: #15161a; --panel: #1d1f24; --fg: #e9e6e0; --muted: #a09b90; --line: #363840; --accent: #86b7e8;
  --paper: #f3f0e8; --ink-chip: #2a2c33; --ok: #7fd49a; --okbg: #1c3325; --warn: #f0b563; --warnbg: #3a2e17;
  --bad: #ff9a8f; --badbg: #3d1f1c; --sel: #24323f; color-scheme: dark } }
:root[data-theme="dark"] {
  --bg: #15161a; --panel: #1d1f24; --fg: #e9e6e0; --muted: #a09b90; --line: #363840; --accent: #86b7e8;
  --paper: #f3f0e8; --ink-chip: #2a2c33; --ok: #7fd49a; --okbg: #1c3325; --warn: #f0b563; --warnbg: #3a2e17;
  --bad: #ff9a8f; --badbg: #3d1f1c; --sel: #24323f; color-scheme: dark }
* { box-sizing: border-box }
body { background: var(--bg); color: var(--fg); font: 14px/1.45 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif }
code, .mono { font-family: ui-monospace, "SF Mono", "Cascadia Mono", Menlo, Consolas, monospace; font-size: .93em }
button, select, input, textarea { font: inherit; color: inherit }
.app { display: grid; grid-template-columns: 292px minmax(0, 1fr); gap: 0 20px; align-items: start;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)) }
.side { position: sticky; top: 0; max-height: 100vh; overflow: auto; padding-block: 16px 24px }
.main { min-width: 0; padding-block: 16px 40px }
.brand { font-size: 12px; letter-spacing: .08em; text-transform: uppercase; color: var(--muted) }
h1 { font-size: 19px; line-height: 1.25; margin: 2px 0 2px; text-wrap: balance }
.sub { color: var(--muted); font-size: 13px; margin: 0 0 10px }
.prog { display: flex; align-items: center; gap: 8px; font-size: 12.5px; color: var(--muted); margin: 0 0 12px }
.bar { flex: 1; height: 6px; border-radius: 3px; background: var(--ink-chip); overflow: hidden }
.bar i { display: block; height: 100%; width: 0; background: var(--ok) }
.grp { font-size: 11.5px; letter-spacing: .07em; text-transform: uppercase; color: var(--muted); margin: 14px 0 4px }
.nav button { display: grid; grid-template-columns: 16px 34px minmax(0, 1fr) auto; gap: 4px; align-items: baseline; width: 100%;
  text-align: left; border: 0; background: none; padding: 5px 6px; border-radius: 6px; cursor: pointer }
.nav button:hover { background: var(--ink-chip) }
.nav button[aria-current="true"] { background: var(--sel); font-weight: 600 }
.nav .tick { color: var(--ok); font-size: 12px }
.nav .id { color: var(--muted); font-variant-numeric: tabular-nums; font-size: 12.5px }
.nav .ttl { overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
.badge { font-size: 11px; padding: 0 6px; border-radius: 9px; background: var(--warnbg); color: var(--warn); font-weight: 600 }
.pick { display: none; margin: 0 0 12px }
.pick select { width: 100%; padding: 8px; border: 1px solid var(--line); border-radius: 8px; background: var(--panel) }
.head { display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: flex-start; justify-content: space-between }
.head h2 { font-size: 22px; line-height: 1.2; margin: 0; text-wrap: balance }
.head .id { color: var(--muted); font-weight: 500; margin-right: 6px }
.ask { margin: 6px 0 10px; max-width: 78ch }
.ask b { font-weight: 600 }
.done { display: inline-flex; gap: 8px; align-items: center; padding: 6px 12px; border: 1px solid var(--line); border-radius: 8px;
  background: var(--panel); cursor: pointer; user-select: none; white-space: nowrap }
.done input { width: 16px; height: 16px; accent-color: var(--ok) }
.legend { display: flex; flex-wrap: wrap; gap: 4px 12px; margin: 0 0 8px; font-size: 12.5px }
.legend span { display: inline-flex; align-items: center; gap: 5px }
.sw { width: 18px; height: 8px; border-radius: 3px; display: inline-block; opacity: .75 }
.tools { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 0 0 6px }
.tabs { display: flex; flex-wrap: wrap; gap: 4px; flex: 1 1 340px }
.tabs button, .tools .z { border: 1px solid var(--line); background: var(--panel); border-radius: 7px; padding: 4px 10px; cursor: pointer }
.tabs button.has { border-color: var(--accent) }
.tabs button.has::after { content: ""; display: inline-block; width: 6px; height: 6px; border-radius: 50%; background: var(--accent); margin-left: 6px; vertical-align: middle }
.tabs button[aria-pressed="true"] { background: var(--accent); color: var(--bg); border-color: var(--accent) }
.tabs button[aria-pressed="true"]::after { background: var(--bg) }
.tabs button:not(.has) { color: var(--muted) }
.sheet { background: var(--paper); border: 1px solid var(--line); border-radius: 8px; overflow: auto; max-height: 76vh; min-height: 180px; cursor: grab }
.sheet svg { display: block; height: auto; margin: 0 auto }
.sheet .hit line { stroke: transparent; stroke-width: 2.4; pointer-events: stroke; cursor: pointer }
.info { min-height: 22px; margin: 6px 0 14px; font-size: 13px; color: var(--muted) }
.info b { color: var(--fg) }
.info button { border: 0; background: none; color: var(--accent); cursor: pointer; padding: 0 4px; text-decoration: underline }
.cols { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 0 28px }
dl.rows { margin: 0 }
dl.rows dt { font-size: 12px; letter-spacing: .04em; text-transform: uppercase; color: var(--muted); margin-top: 10px }
dl.rows dd { margin: 2px 0 0 }
.chip { display: inline-block; background: var(--ink-chip); border-radius: 5px; padding: 1px 6px; margin: 2px 4px 2px 0; font-size: 12.5px }
.facts { color: var(--muted); font-size: 13px; margin: 8px 0 0; padding-left: 18px }
.flags { background: var(--warnbg); color: var(--warn); border-radius: 8px; padding: 8px 12px; margin: 12px 0 }
.flags h3 { font-size: 12px; letter-spacing: .06em; text-transform: uppercase; margin: 0 0 4px }
.flags ul { margin: 0; padding-left: 18px; color: var(--fg) }
.none { color: var(--muted); font-size: 13px; margin: 12px 0 }
.tw { overflow-x: auto; margin: 8px 0 0 }
table { border-collapse: collapse; width: 100%; font-size: 13px }
th { text-align: left; font-size: 11.5px; letter-spacing: .05em; text-transform: uppercase; color: var(--muted); font-weight: 600;
  border-bottom: 1px solid var(--line); padding: 5px 8px }
td { border-bottom: 1px solid var(--line); padding: 6px 8px; vertical-align: top }
tr.pickable { cursor: pointer }
tr.pickable:hover td { background: var(--ink-chip) }
tr.on td { background: var(--sel) }
td.net { white-space: nowrap; font-weight: 600 }
.note { margin: 14px 0 0; display: grid; gap: 4px; max-width: 78ch }
.note label { font-size: 12px; color: var(--muted) }
.note textarea { width: 100%; min-height: 44px; border: 1px solid var(--line); border-radius: 8px; background: var(--panel); padding: 6px 8px; resize: vertical }
.cmp { display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 8fr); gap: 14px; margin: 4px 0 6px }
.cmp .sheet { max-height: 64vh; margin-bottom: 8px; cursor: default }
.cmp .sheet svg { min-width: 560px }
.pane { margin: 0; min-width: 0 }
.pane figcaption { font-size: 12px; letter-spacing: .04em; text-transform: uppercase; color: var(--muted); margin-bottom: 4px }
.pane img { display: block; max-width: 100%; max-height: 420px; background: #fff; border: 1px solid var(--line); border-radius: 8px; margin-bottom: 8px }
.miss { border: 1px dashed var(--line); border-radius: 8px; padding: 14px; color: var(--muted); background: var(--panel); margin-bottom: 8px }
.st { display: inline-block; font-size: 11.5px; font-weight: 600; border-radius: 9px; padding: 0 7px; white-space: nowrap }
.st.same { background: var(--okbg); color: var(--ok) } .st.differs { background: var(--warnbg); color: var(--warn) }
.st.look { background: var(--badbg); color: var(--bad) } .st.read { background: var(--ink-chip); color: var(--muted) }
.chk { display: block; font-size: 12.5px; color: var(--muted) } .chk.no { color: var(--bad) }
.why { display: block; margin-top: 2px }
details { margin: 10px 0 }
summary { cursor: pointer; color: var(--accent) }
.out { margin-top: 18px; border-top: 1px solid var(--line); padding-top: 12px }
.out button { border: 1px solid var(--line); background: var(--panel); border-radius: 7px; padding: 5px 12px; cursor: pointer; margin-right: 6px }
.out textarea { width: 100%; min-height: 110px; margin-top: 8px; border: 1px solid var(--line); border-radius: 8px; background: var(--panel); padding: 8px }
.print { display: none }
@media (max-width: 860px) {
  .app { display: block } .side { position: static; max-height: none; padding-bottom: 0 } .nav { display: none }
  .pick { display: block } .head h2 { font-size: 19px } .sheet { max-height: 62vh } .cmp { grid-template-columns: minmax(0, 1fr) }
}
@media print {
  @page { size: A4 landscape; margin: 9mm }
  body { background: #fff; color: #000; font-size: 10pt }
  .app { display: none } .print { display: block }
  .print section { break-after: page; break-inside: avoid }
  .print h2 { font-size: 13pt; margin: 0 0 2mm } .print .ask { margin: 0 0 2mm; max-width: none }
  .print svg { width: 100%; max-height: 150mm; height: auto; display: block; border: .2mm solid #999 }
  .print .cols { grid-template-columns: 1fr 1fr 1fr } .print table { font-size: 8.5pt }
  .print .pane img { max-height: 80mm } .chip { background: none; border: .2mm solid #bbb }
  .flags { background: none; border: .3mm solid #999; color: #000 }
}
</style>

<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>__INK__</defs></svg>

<div class="app">
  <aside class="side">
    <div class="brand">Trace sheets</div>
    <h1 id="bt"></h1>
    <p class="sub" id="bs"></p>
    <div class="prog"><span id="pn"></span><div class="bar"><i id="pb"></i></div></div>
    <div class="pick"><select id="pick" aria-label="Review item"></select></div>
    <nav class="nav" id="nav" aria-label="Review items"></nav>
  </aside>
  <main class="main" id="main"></main>
</div>
<div class="print" id="print"></div>
<script type="application/json" id="data">__DATA__</script>
<script>
(function () {
"use strict";
const D = JSON.parse(document.getElementById("data").textContent);
const NS = "http://www.w3.org/2000/svg";
const KEY = "trace:" + D.board + ":" + D.rev;
const $ = (s, r) => (r || document).querySelector(s);
function h(tag, attrs) {
  const e = document.createElement(tag);
  for (const k in (attrs || {})) {
    if (k === "text") e.textContent = attrs[k]; else if (k.slice(0, 2) === "on") e.addEventListener(k.slice(2), attrs[k]);
    else if (attrs[k] !== false && attrs[k] != null) e.setAttribute(k, attrs[k]);
  }
  for (let i = 2; i < arguments.length; i++) { const c = arguments[i]; if (c != null) e.append(c); }
  return e;
}
function s(tag, attrs) { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); return e; }
let store = { ticks: {}, notes: {} };
try { const v = JSON.parse(localStorage.getItem(KEY) || "null"); if (v && v.ticks) store = v; } catch (e) {}
function save() { try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) {} }

// every entry of the list: the overview, the trace items, the IC comparisons
const ALL = [];
const overview = { id: "", key: "overview", kind: "overview", title: "All supply rails and ground", pages: D.pages.map(p => p.name),
  ask: "the whole power tree at a glance: each rail in its own colour, ground in green", nets: [], colours: {}, flags: [] };
D.items.forEach(it => { if (it.kind === "rail" || it.kind === "gnd") { overview.nets = overview.nets.concat(it.nets); Object.assign(overview.colours, it.colours); } });
ALL.push(overview);
D.items.forEach(it => ALL.push(it));
D.ics.forEach(ic => ALL.push(Object.assign(ic, { kind: "ic", key: "ic:" + ic.ref, title: ic.ref + " " + ic.value + " against its datasheet",
  ask: "every pin has what the datasheet's application circuit shows on it, and every difference has a reason you accept",
  pages: ic.views.map(v => v[0]), colours: Object.fromEntries(ic.nets.map(n => [n, D.netCol[n]])) })));
const NUMBERED = ALL.filter(it => it.id);
const GROUPS = [["Power", it => ["overview", "rail", "gnd"].includes(it.kind)], ["Buses and ports", it => ["bus", "none"].includes(it.kind)],
  ["Signals, page by page", it => it.kind === "page"], ["Left open", it => it.kind === "open"], ["Major ICs against the datasheet", it => it.kind === "ic"]];
const state = { item: ALL[0], page: 0, solo: null, zoom: 1, icRow: null, view: null };   // view: null = frame the lit wires
const pageIdx = name => D.pages.findIndex(p => p.name === name);
const flagCount = it => (it.flags || []).length;

function colourMap(it) {
  const m = new Map();
  if (state.solo != null) { m.set(state.solo, (it.colours && it.colours[state.solo]) || D.netCol[state.solo]); return m; }
  (it.nets || []).forEach(n => m.set(n, (it.colours && it.colours[n]) || D.netCol[n]));
  return m;
}
function litBox(pg, m) {
  let b = null;
  const add = (x, y) => { b = b ? [Math.min(b[0], x), Math.min(b[1], y), Math.max(b[2], x), Math.max(b[3], y)] : [x, y, x, y]; };
  pg.segs.concat(pg.stubs).forEach(w => { if (m.has(w[4])) { add(w[0], w[1]); add(w[2], w[3]); } });
  return b;
}
function sheet(pg, m, box, opts) {
  opts = opts || {};
  const vb = box || pg.box, pi = D.pages.indexOf(pg);
  const svg = s("svg", { viewBox: [vb[0], vb[1], vb[2] - vb[0], vb[3] - vb[1]].join(" "), role: "img",
    "aria-label": "Schematic page " + pg.name + " with the chosen nets highlighted" });
  svg.append(s("rect", { x: vb[0], y: vb[1], width: vb[2] - vb[0], height: vb[3] - vb[1], fill: "#fffefb" }));
  const g = s("g", { "stroke-linecap": "round", fill: "none", "stroke-width": opts.thin ? 1.3 : 1.7, opacity: .58 });
  pg.segs.concat(pg.stubs).forEach(w => { if (m.has(w[4])) g.append(s("line", { x1: w[0], y1: w[1], x2: w[2], y2: w[3], stroke: m.get(w[4]) })); });
  pg.dots.forEach(d => { if (m.has(d[2])) g.append(s("circle", { cx: d[0], cy: d[1], r: 1.5, fill: m.get(d[2]), stroke: "none" })); });
  if (opts.rings) pg.stubs.forEach(w => { if (m.has(w[4])) g.append(s("circle", { cx: w[0], cy: w[1], r: 2.1, stroke: "#d9480f", "stroke-width": .7 })); });
  svg.append(g);
  svg.append(s("use", { href: "#ink-" + pi }));
  if (opts.hit) {
    const hit = s("g", { class: "hit" });
    pg.segs.concat(pg.stubs).forEach(w => { if (w[4] != null) { const l = s("line", { x1: w[0], y1: w[1], x2: w[2], y2: w[3] }); l.dataset.n = w[4]; hit.append(l); } });
    hit.addEventListener("click", e => { const n = e.target.dataset && e.target.dataset.n; if (n != null) opts.hit(+n); });
    svg.append(hit);
  }
  return svg;
}
function chips(list) { const f = document.createDocumentFragment(); list.forEach(t => f.append(h("span", { class: "chip", text: t }))); return f; }
function flagBox(flags, title) {
  if (!flags || !flags.length) return null;
  const ul = h("ul"); flags.forEach(f => ul.append(h("li", { text: f })));
  return h("div", { class: "flags" }, h("h3", { text: title || "Look at" }), ul);
}
function netRows(it, pickable) {
  const tb = h("tbody");
  it.lines.forEach(ln => {
    const tr = h("tr", { class: (pickable ? "pickable" : "") + (state.solo === ln.net ? " on" : "") },
      h("td", { class: "net mono", text: ln.name }), h("td", null, chips(ln.main)), h("td", null, chips(ln.hang.concat(ln.tps.map(t => "test point " + t)))));
    if (pickable) tr.addEventListener("click", () => { state.solo = state.solo === ln.net ? null : ln.net; state.view = null; goLit(it); render(); });
    tb.append(tr);
  });
  return h("div", { class: "tw" }, h("table", null, h("thead", null, h("tr", null, h("th", { text: "Net" }), h("th", { text: "Pins" }), h("th", { text: "Also on it" }))), tb));
}
function detail(it, pickable) {
  const f = document.createDocumentFragment();
  if (it.rows && it.rows.length && it.kind !== "ic") {
    const dl = h("dl", { class: "rows cols" });
    it.rows.forEach(r => dl.append(h("div", null, h("dt", { text: r[0] }), h("dd", null, chips(r[1])))));
    f.append(dl);
  }
  if (it.lines && it.lines.length) f.append(netRows(it, pickable));
  if (it.facts && it.facts.length) { const ul = h("ul", { class: "facts" }); it.facts.forEach(t => ul.append(h("li", { text: t }))); f.append(h("details", null, h("summary", { text: "The board's own rail table says" }), ul)); }
  const fb = flagBox(it.flags); if (fb) f.append(fb);
  if (it.kind === "overview") { const fb2 = flagBox(D.flags, "Look at (whole board)"); if (fb2) f.append(fb2); }
  return f;
}
function legend(it) {
  const names = Object.keys(it.colours || {});
  if (it.kind !== "overview" || !names.length) return null;
  const d = h("div", { class: "legend" });
  names.forEach(n => { const sw = h("i", { class: "sw" }); sw.style.background = it.colours[n]; d.append(h("span", null, sw, D.nets[n])); });
  return d;
}
function icTable(ic, pickable) {
  const tb = h("tbody");
  ic.rows.forEach((r, i) => {
    const res = h("td", null, h("span", { class: "st " + r.status, text: D.status[r.status] }));
    r.checks.forEach(c => res.append(h("span", { class: "chk" + (c.ok ? "" : " no"), text: (c.ok ? "✓ " : "✗ ") + c.text })));
    if (r.why) res.append(h("span", { class: "why", text: "Why: " + r.why }));
    if (r.note) res.append(h("span", { class: "why", text: r.note }));
    const tr = h("tr", { class: (pickable ? "pickable" : "") + (state.icRow === i ? " on" : "") },
      h("td", { class: "mono", text: r.pin }), h("td", { class: "net mono", text: r.name }),
      h("td", null, h("b", { class: "mono", text: r.net }), h("div", { text: r.on })), h("td", { text: r.says || "(no row in scripts/typical.py)" }), res);
    if (pickable) tr.addEventListener("click", () => {
      const n = ic.netOf[i];
      if (state.icRow === i) { state.icRow = null; state.solo = null; } else { state.icRow = i; state.solo = n == null ? null : n; }
      render();
    });
    tb.append(tr);
  });
  return h("div", { class: "tw" }, h("table", null, h("thead", null, h("tr", null, h("th", { text: "Pin" }), h("th", { text: "Name" }),
    h("th", { text: "On this board" }), h("th", { text: "The datasheet shows" }), h("th", { text: "Result" }))), tb));
}
function icBody(ic, live) {
  const f = document.createDocumentFragment();
  const left = h("figure", { class: "pane" }, h("figcaption", { text: "Datasheet: " + (ic.doc || "not given") }));
  if (!ic.figures.length) left.append(h("div", { class: "miss", text: ic.doc ? "No figure is named for this part." : "No comparison has been written for this part yet." }));
  ic.figures.forEach(fg => {
    const cap = fg.name + ", page " + fg.page;
    const miss = () => h("div", { class: "miss", text: "Figure not clipped on this machine" + (fg.miss ? " (" + fg.miss + ")" : "") + ". Open " + ic.doc + (ic.url ? " (" + ic.url + ")" : "") + " at " + cap + "." });
    if (fg.img) { const img = h("img", { src: fg.img, alt: cap, loading: "lazy" }); img.addEventListener("error", () => img.replaceWith(miss())); left.append(img); }
    else left.append(miss());
    left.append(h("div", { class: "sub", text: cap }));
  });
  const right = h("figure", { class: "pane" });
  ic.views.forEach(v => {
    const pg = D.pages[pageIdx(v[0])];
    right.append(h("figcaption", { text: "This board: page " + v[0] }));
    const box = h("div", { class: "sheet" }); const svg = sheet(pg, colourMap(ic), v[1], { thin: true }); svg.style.width = "100%"; box.append(svg); right.append(box);
  });
  f.append(h("div", { class: "cmp" }, left, right));
  f.append(icTable(ic, live));
  if (ic.io.length) f.append(h("details", null, h("summary", { text: ic.io.length + " plain I/O pins: traced on the sheets, not part of the application circuit" }),
    h("p", null, chips(ic.io.map(r => r.pin + " " + r.name + ": " + r.net)))));
  if (ic.notes.length) { const ul = h("ul", { class: "facts" }); ic.notes.forEach(t => ul.append(h("li", { text: t }))); f.append(ul); }
  const fb = flagBox(ic.flags); if (fb) f.append(fb);
  return f;
}
function goLit(it) {      // move to a page that shows what is lit
  const m = colourMap(it);
  if (!litBox(D.pages[state.page], m)) { const i = D.pages.findIndex(p => litBox(p, m)); if (i >= 0) state.page = i; }
}
function progress() {
  const n = NUMBERED.filter(it => store.ticks[it.id]).length;
  $("#pn").textContent = n + " of " + NUMBERED.length + " checked";
  $("#pb").style.width = (100 * n / NUMBERED.length) + "%";
}
function nav() {
  const nv = $("#nav"), pick = $("#pick");
  nv.textContent = ""; pick.textContent = "";
  GROUPS.forEach(g => {
    const its = ALL.filter(g[1]); if (!its.length) return;
    nv.append(h("div", { class: "grp", text: g[0] }));
    const og = h("optgroup", { label: g[0] });
    its.forEach(it => {
      const b = h("button", { type: "button", "aria-current": state.item === it ? "true" : false, onclick: () => choose(it) },
        h("span", { class: "tick", text: store.ticks[it.id] ? "✓" : "" }), h("span", { class: "id", text: it.id }),
        h("span", { class: "ttl", text: it.title, title: it.title }), flagCount(it) ? h("span", { class: "badge", text: String(flagCount(it)) }) : null);
      nv.append(b);
      const o = h("option", { value: it.key, text: (store.ticks[it.id] ? "✓ " : "") + (it.id ? it.id + " " : "") + it.title }); o.selected = state.item === it; og.append(o);
    });
    pick.append(og);
  });
  progress();
}
function choose(it) {
  state.item = it; state.solo = null; state.icRow = null; state.zoom = 1; state.view = null;
  if (it.pages && it.pages.length && !it.pages.includes(D.pages[state.page].name)) state.page = pageIdx(it.pages[0]);
  try { history.replaceState(null, "", "#" + (it.id || "power")); } catch (e) {}
  render(); window.scrollTo(0, 0);
}
function fit(box, svg, vb) {       // zoom 1 shows the whole page
  const w = box.clientWidth - 2, hmax = Math.max(260, Math.min(window.innerHeight * .76, 1400)) - 4;
  const base = Math.min(w, hmax * (vb[2] - vb[0]) / (vb[3] - vb[1]));
  svg.style.width = Math.round(base * state.zoom) + "px";
}
function frame(box, svg, vb, b) {  // zoom and scroll so the box b (sheet mm) fills the view
  const w = box.clientWidth - 2, hmax = Math.max(260, Math.min(window.innerHeight * .76, 1400)) - 4;
  const base = Math.min(w, hmax * (vb[2] - vb[0]) / (vb[3] - vb[1])) / (vb[2] - vb[0]);     // px per mm at zoom 1
  const k = Math.min(w / (b[2] - b[0] + 36), hmax / (b[3] - b[1] + 30), 7.5);              // px per mm wanted, at most text-reading size
  state.zoom = Math.max(1, k / base);
  fit(box, svg, vb);
  const px = svg.clientWidth / (vb[2] - vb[0]);
  box.scrollLeft = ((b[0] + b[2]) / 2 - vb[0]) * px - box.clientWidth / 2; box.scrollTop = ((b[1] + b[3]) / 2 - vb[1]) * px - box.clientHeight / 2;
}
function pan(box) {                // drag the sheet; a drag is not a click on a wire
  let from = null, moved = false;
  box.addEventListener("pointerdown", e => { if (e.button === 0 && e.pointerType === "mouse") { from = [e.clientX, e.clientY, box.scrollLeft, box.scrollTop]; moved = false; } });
  box.addEventListener("pointermove", e => { if (!from) return; const dx = e.clientX - from[0], dy = e.clientY - from[1];
    if (Math.abs(dx) + Math.abs(dy) > 5) { moved = true; box.style.cursor = "grabbing"; }
    if (moved) { box.scrollLeft = from[2] - dx; box.scrollTop = from[3] - dy; } });
  const end = () => { from = null; box.style.cursor = ""; };
  box.addEventListener("pointerup", end); box.addEventListener("pointerleave", end);
  box.addEventListener("click", e => { if (moved) { e.stopPropagation(); moved = false; } }, true);
  box.addEventListener("scroll", () => { state.view = { zoom: state.zoom, sl: box.scrollLeft, st: box.scrollTop }; });
}
function render() {
  const it = state.item, main = $("#main");
  main.textContent = "";
  const head = h("div", { class: "head" }, h("h2", null, it.id ? h("span", { class: "id", text: it.id }) : null, it.title));
  if (it.id) {
    const cb = h("input", { type: "checkbox" }); cb.checked = !!store.ticks[it.id];
    cb.addEventListener("change", () => { store.ticks[it.id] = cb.checked; save(); nav(); });
    head.append(h("label", { class: "done" }, cb, "Checked"));
  }
  main.append(head, h("p", { class: "ask" }, h("b", { text: "Check: " }), it.ask + "."));
  const lg = legend(it); if (lg) main.append(lg);
  if (it.kind === "ic") main.append(icBody(it, true));
  else if (it.kind === "none") main.append(h("p", { class: "none", text: "Nothing to light: no net on this board looks like one of these. If the board should have one, it is missing or under a name the tool does not know (add it to TRACE_GROUPS in board.py)." }));
  else {
    const pg = D.pages[state.page], m = colourMap(it);
    const tabs = h("div", { class: "tabs", role: "group", "aria-label": "Schematic page" });
    D.pages.forEach((p, i) => tabs.append(h("button", { type: "button", class: litBox(p, m) ? "has" : "", "aria-pressed": i === state.page ? "true" : "false",
      title: D.pageTitles[p.name] || "", text: p.name || "root", onclick: () => { state.page = i; state.zoom = 1; state.view = null; render(); } })));
    const box = h("div", { class: "sheet" });
    let vb = pg.box;
    const z = (label, title, fn) => h("button", { type: "button", class: "z", title: title, "aria-label": title, text: label, onclick: fn });
    const tools = h("div", { class: "tools" }, tabs,
      z("−", "Zoom out", () => zoomBy(1 / 1.4)), z("+", "Zoom in", () => zoomBy(1.4)),
      z("Whole page", "Show the whole page", () => { state.zoom = 1; fit(box, svg, vb); state.view = { zoom: 1, sl: 0, st: 0 }; }),
      z("Find lit", "Zoom to the lit wires", () => { const b = litBox(pg, m); if (b) frame(box, svg, vb, b); }));
    const zoomBy = f => {          // keep the middle of the view where it is
      const cx = (box.scrollLeft + box.clientWidth / 2) / svg.clientWidth, cy = (box.scrollTop + box.clientHeight / 2) / svg.clientHeight;
      state.zoom = Math.max(.6, Math.min(14, state.zoom * f)); fit(box, svg, vb);
      box.scrollLeft = cx * svg.clientWidth - box.clientWidth / 2; box.scrollTop = cy * svg.clientHeight - box.clientHeight / 2;
      state.view = { zoom: state.zoom, sl: box.scrollLeft, st: box.scrollTop };
    };
    const info = h("div", { class: "info" });
    const say = n => {
      info.textContent = "";
      if (n == null) { info.append(litBox(pg, m) ? "Click any wire to see its net." : "Nothing of this item is on this page. The pages marked with a dot have it."); return; }
      info.append(h("b", { class: "mono", text: D.nets[n] }), " (" + D.netCls[n] + "): " + D.netPins[n] + " ",
        h("button", { type: "button", text: state.solo === n ? "show the whole item" : "light only this net", onclick: () => { state.solo = state.solo === n ? null : n; render(); } }));
    };
    const svg = sheet(pg, m, vb, { hit: say, rings: it.kind === "open" });
    box.append(svg);
    main.append(tools, box, info);
    say(state.solo);
    pan(box);
    const keep = state.view;
    requestAnimationFrame(() => {
      const b = litBox(pg, m);
      if (keep) { state.zoom = keep.zoom; fit(box, svg, vb); box.scrollLeft = keep.sl; box.scrollTop = keep.st; }
      else if (b && it.kind !== "overview") frame(box, svg, vb, b);
      else fit(box, svg, vb);
    });
    main.append(detail(it, true));
  }
  if (it.id) {
    const ta = h("textarea", { id: "nt", placeholder: "Anything wrong or unclear on this item" }); ta.value = store.notes[it.id] || "";
    ta.addEventListener("input", () => { store.notes[it.id] = ta.value; save(); });
    main.append(h("div", { class: "note" }, h("label", { for: "nt", text: "Your note on " + it.id }), ta));
  }
  const out = h("div", { class: "out" });
  const res = h("textarea", { readonly: "", hidden: "", "aria-label": "Review result as text" });
  out.append(h("button", { type: "button", text: "Copy my result as text", onclick: e => {
    const lines = [D.board + " rev " + D.rev + " trace sheets: " + NUMBERED.filter(x => store.ticks[x.id]).length + " of " + NUMBERED.length + " checked"];
    const ok = NUMBERED.filter(x => store.ticks[x.id]).map(x => x.id), open = NUMBERED.filter(x => !store.ticks[x.id]).map(x => x.id);
    if (ok.length) lines.push("OK: " + ok.join(", "));
    if (open.length) lines.push("Not checked yet: " + open.join(", "));
    NUMBERED.forEach(x => { if ((store.notes[x.id] || "").trim()) lines.push(x.id + " " + x.title + ": " + store.notes[x.id].trim()); });
    const look = NUMBERED.filter(x => flagCount(x)).map(x => x.id);
    if (look.length || D.flags.length) lines.push("The tool's own look-at lines: " + (look.join(", ") || "none on an item") + (D.flags.length ? "; " + D.flags.length + " for the whole board" : ""));
    res.value = lines.join("\n"); res.hidden = false;
    const done = () => { e.target.textContent = "Copied"; setTimeout(() => { e.target.textContent = "Copy my result as text"; }, 1500); };
    try { navigator.clipboard.writeText(res.value).then(done, () => res.select()); } catch (err) { res.select(); }
  } }));
  if (location.protocol === "file:") {      // a page inside another site's frame cannot open the print dialog
    out.append(h("button", { type: "button", text: "Print this item", onclick: () => { printAll = false; window.print(); } }));
    out.append(h("button", { type: "button", text: "Print every item", onclick: () => { printAll = true; window.print(); } }));
  }
  out.append(res);
  main.append(out);
  nav();
}
// printing: one sheet per page the item is on, framed on the lit wires, then what it reaches. Ctrl+P prints the item
// on screen; "Print every item" prints them all.
let printAll = false;
function printBox(pg, m) {
  const b = litBox(pg, m), v = pg.box;
  if (!b) return v;
  const c = [Math.max(v[0], b[0] - 28), Math.max(v[1], b[1] - 22), Math.min(v[2], b[2] + 28), Math.min(v[3], b[3] + 22)];
  const want = 277 / 150, w = c[2] - c[0], hh = c[3] - c[1];          // fill an A4 landscape sheet: widen or heighten the frame
  if (w / hh < want) { const add = (hh * want - w) / 2; c[0] = Math.max(v[0], c[0] - add); c[2] = Math.min(v[2], c[2] + add); }
  else { const add = (w / want - hh) / 2; c[1] = Math.max(v[1], c[1] - add); c[3] = Math.min(v[3], c[3] + add); }
  const small = 150 - (c[2] - c[0]);                                  // never closer than about life size on the sheet
  if (small > 0) { c[0] = Math.max(v[0], c[0] - small / 2); c[2] = Math.min(v[2], c[2] + small / 2); c[1] = Math.max(v[1], c[1] - small / 2 / want); c[3] = Math.min(v[3], c[3] + small / 2 / want); }
  return (c[2] - c[0]) * (c[3] - c[1]) > .6 * (v[2] - v[0]) * (v[3] - v[1]) ? v : c;
}
window.addEventListener("beforeprint", () => {
  const P = $("#print"); P.textContent = "";
  const keep = { solo: state.solo, row: state.icRow }; state.solo = null; state.icRow = null;
  (printAll ? NUMBERED : [state.item]).forEach(it => {
    if (it.kind === "ic") { P.append(h("section", null, h("h2", { text: it.id + " " + it.title }), h("p", { class: "ask", text: "Check: " + it.ask + "." }), icBody(it, false))); return; }
    const m = colourMap(it), pgs = D.pages.filter(p => litBox(p, m));
    if (!pgs.length) { P.append(h("section", null, h("h2", { text: it.id + " " + it.title }), h("p", { class: "ask", text: "Check: " + it.ask + "." }), detail(it, false))); return; }
    pgs.forEach((pg, i) => {
      const sec = h("section", null, h("h2", { text: it.id + " " + it.title + ", page " + (pg.name || "root") + " (" + (i + 1) + " of " + pgs.length + ")" }),
        h("p", { class: "ask", text: "Check: " + it.ask + "." }), sheet(pg, m, printBox(pg, m), { rings: it.kind === "open" }));
      P.append(sec);
    });
    P.append(h("section", null, h("h2", { text: it.id + " " + it.title + ": what it reaches" }), detail(it, false)));
  });
  state.solo = keep.solo; state.icRow = keep.row;
});
window.addEventListener("afterprint", () => { $("#print").textContent = ""; printAll = false; });
$("#pick").addEventListener("change", e => { const it = ALL.find(x => x.key === e.target.value); if (it) choose(it); });
window.addEventListener("resize", () => { const b = $(".main > .sheet"), v = b && b.querySelector("svg"); if (v) fit(b, v, D.pages[state.page].box); });
$("#bt").textContent = D.title;
$("#bs").textContent = D.board + " rev " + D.rev + ": " + D.nets.length + " nets on " + D.pages.length + " schematic pages";
const fromHash = () => ALL.find(x => x.id && x.id === (location.hash || "").slice(1)) || ALL[0];
window.addEventListener("hashchange", () => { const it = fromHash(); if (it !== state.item) choose(it); });
state.item = fromHash();
if (state.item.pages && state.item.pages.length) state.page = Math.max(0, pageIdx(state.item.pages[0]));
render();
})();
</script>
"""


# SVG markup, not net names (test_netnames scans every re.sub for a hand-rolled '/NAME'): compiled once, here
_HEAD = re.compile(r"<title>.*?</title>|<desc>.*?</desc>", re.S)
_TEXT = re.compile(r'(<g class="stroked-text">)(.*?)</g>', re.S)
_PATH_D = re.compile(r'<path d="([^"]*)"')
_PATH = re.compile(r'<path d="([^"]*)"\s*/>')
_FINE = re.compile(r"(\d+\.\d\d)\d+")
_BLANK = re.compile(r"\n\s*")


def _ink(svg):
    """The drawing inside KiCad's SVG file, as markup that can sit in a <g>: no prolog, title or description, and the
    one-stroke-a-path text merged so the page stays small."""
    body = svg[svg.index(">", svg.index("<svg")) + 1:svg.rindex("</svg>")]
    body = _HEAD.sub("", body)

    def merge(m):
        d = " ".join(x.replace("\n", " ").strip() for x in _PATH_D.findall(m.group(2)))
        return m.group(1) + (f'<path d="{d}"/>' if d else "") + "</g>"
    body = _TEXT.sub(merge, body)
    body = _PATH.sub(lambda m: '<path d="' + " ".join(m.group(1).split()) + '"/>', body)
    body = _FINE.sub(r"\1", body)                                 # 0.01 mm is finer than any screen or printer
    return _BLANK.sub("\n", body).strip()


def render(doc, pages, svgs):
    """The page for trace_sheets.build()'s doc, the page geometry and {page name: KiCad SVG}."""
    import typical_app
    names = sorted(doc["nets"])
    idx = {n: i for i, n in enumerate(names)}
    bare = NN.bare
    col = {}
    for it in doc["items"]:
        for n, c in it.get("colours", {}).items():
            col.setdefault(n, c)
    items = []
    for it in doc["items"]:
        one = {k: it[k] for k in ("id", "key", "kind", "title", "ask", "pages", "flags", "facts")}
        one["nets"] = [idx[n] for n in it["nets"]]
        one["colours"] = {idx[n]: c for n, c in it.get("colours", {}).items()}
        one["rows"] = [[a, b] for a, b in it.get("rows", [])]
        one["lines"] = [dict(net=idx[ln["net"]], name=ln["name"], main=ln["main"], hang=ln["hang"], tps=ln["tps"]) for ln in it.get("lines", [])]
        items.append(one)
    ics = []
    for ic in doc["ics"]["ics"]:
        one = dict(ic)
        one["nets"] = [idx[n] for n in ic["nets"]]
        one["netOf"] = [idx.get(r.get("full")) for r in ic["rows"]]
        ics.append(one)
    pg_out = []
    for g in pages:
        pg_out.append(dict(name=g["name"], box=g["box"],
                           segs=[[s[0], s[1], s[2], s[3], idx.get(s[4])] for s in g["segs"]],
                           stubs=[[s[0], s[1], s[2], s[3], idx.get(s[4])] for s in g["stubs"]],
                           dots=[[d[0], d[1], idx.get(d[2])] for d in g["dots"]]))
    pins = []
    for n in names:
        p = doc["nets"][n]["pins"]
        pins.append(", ".join(f"{r}.{q}" + (f" {nm}" if nm else "") for r, q, nm in p[:14]) + (f" and {len(p) - 14} more" if len(p) > 14 else ""))
    data = dict(board=doc["board"], rev=doc["rev"], title=doc["title"], items=items, ics=ics, flags=doc["flags"],
                nets=[bare(n) if not n.startswith("unconnected-") else n for n in names],
                netCls=[doc["nets"][n]["cls"] for n in names], netPins=pins,
                netCol=[col.get(n, "#0b7285") for n in names], pages=pg_out, pageTitles=doc.get("page_titles", {}),
                status=typical_app.STATUS)
    ink = "\n".join(f'<g id="ink-{i}">{_ink(svgs[g["name"]])}</g>' for i, g in enumerate(pages))
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    return (PAGE.replace("__TITLE__", f"{doc['board']} trace sheets").replace("__INK__", ink).replace("__DATA__", blob))
