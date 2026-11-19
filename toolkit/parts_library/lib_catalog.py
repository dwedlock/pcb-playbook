"""Previews (kicad-cli SVG) and the human-readable catalog: CATALOG.md, catalog.html and ERRATA.md."""
import glob
import html
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib_common import LIB, SYM_FILE, FP_CUSTOM, FP_STOCK, PREVIEWS, BOARDS, all_parts, load_json, part_status, run, now


def render_previews(cli):
    """Regenerate every symbol and footprint preview. Old previews are removed first so renamed items do not linger."""
    sdir, fdir = os.path.join(PREVIEWS, "symbols"), os.path.join(PREVIEWS, "footprints")
    for d in (sdir, fdir):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)
    ok = True
    if os.path.exists(SYM_FILE):
        r = run([cli, "sym", "export", "svg", "-o", sdir, SYM_FILE])
        ok &= r.returncode == 0
    for pretty in (FP_CUSTOM, FP_STOCK):
        if os.path.isdir(pretty) and os.listdir(pretty):
            r = run([cli, "fp", "export", "svg", "-o", fdir, "--layers",
                     "F.Cu,B.Cu,F.SilkS,F.Fab,F.CrtYd,Edge.Cuts,Dwgs.User", "--sp", pretty])
            ok &= r.returncode == 0
    # kicad-cli stamps the render time and writes CRLF: strip both so an unchanged part gives an unchanged file in git
    for d in (sdir, fdir):
        for fn in glob.glob(os.path.join(d, "*.svg")):
            t = open(fn, encoding="utf-8", newline="").read()
            t2 = re.sub(r"(<title>SVG Image created as \S+) date [^<]*</title>", r"\1</title>", t).replace("\r\n", "\n")
            if t2 != t:
                open(fn, "w", encoding="utf-8", newline="\n").write(t2)
    return ok


def preview_for(kind, name):
    d = os.path.join(PREVIEWS, kind)
    exact = os.path.join(d, name + ".svg")
    if os.path.exists(exact):
        return os.path.relpath(exact, LIB).replace("\\", "/")
    hits = sorted(glob.glob(os.path.join(d, glob.escape(name) + "*.svg")))
    return os.path.relpath(hits[0], LIB).replace("\\", "/") if hits else None


def build():
    parts = all_parts()
    boards = load_json(BOARDS, {})
    for p in parts.values():
        p["status"] = part_status(p)
    order = sorted(parts.values(), key=lambda p: (p.get("category", ""), p.get("name", "").lower()))
    n_open = sum(1 for p in parts.values() for e in p.get("errata", []) if e.get("status") == "open")

    # ---- CATALOG.md
    L = ["# Parts catalog", "",
         f"Generated {now()} by tools/lib_catalog.py from parts/*.json. Do not edit by hand. "
         f"{len(parts)} parts, {n_open} open errata. Browse with previews: catalog.html.", "",
         "Boards: " + "; ".join(f"{b} rev {r} ({v.get('status')}, synced {v.get('synced')})" for b, revs in sorted(boards.items())
                                for r, v in sorted(revs.items())), "",
         "| Part | Category | MPN | Symbol | Footprint | 3D | Datasheet | Status | Used on |",
         "|---|---|---|---|---|---|---|---|---|"]
    for p in order:
        fp = p.get("footprint", {})
        ds = ", ".join(d["file"] + (" (auto)" if d.get("auto") else "") for d in p.get("datasheet", [])) or "-"
        used = "; ".join(f"{b['board']} {b['rev']}: {', '.join(b['refs'][:6])}{' ...' if len(b['refs']) > 6 else ''}"
                         for b in p.get("boards", [])) or "-"
        L.append(f"| {p.get('name') or p['id']} | {p.get('category', '')} | {p.get('mpn') or '-'} | "
                 f"{p['symbol']['lib']}:{p['symbol']['name']} ({p['symbol']['pins']} pins) | "
                 f"{fp.get('lib')}:{fp.get('name')} ({fp.get('pads')} pads) | {'yes' if fp.get('model3d_present') else 'NO'} | {ds} | "
                 f"{p['status']} | {used} |")
    open(os.path.join(LIB, "CATALOG.md"), "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")

    # ---- ERRATA.md
    E = ["# Errata (generated from parts/*.json; add with tools/lib_errata.py)", ""]
    rows = [(e, p) for p in order for e in p.get("errata", [])]
    if not rows:
        E.append("No errata recorded.")
    for e, p in sorted(rows, key=lambda r: (r[0].get("status") != "open", r[0]["id"])):
        E += [f"## {e['id']} [{e['status'].upper()}] {p['id']}: {e['summary']}",
              f"- Found: {e.get('date')} on {e.get('board')} rev {e.get('rev')}" + (f" by {e['found_by']}" if e.get("found_by") else ""),
              f"- Detail: {e.get('detail') or '-'}",
              f"- Fix: {e.get('fix') or '-'}" + (f" (fixed in {e['fixed_in']}, {e.get('resolved')})" if e.get("fixed_in") else ""), ""]
    open(os.path.join(LIB, "ERRATA.md"), "w", encoding="utf-8", newline="\n").write("\n".join(E) + "\n")

    # ---- catalog.html
    cards = []
    for p in order:
        fp = p.get("footprint", {})
        sp, fpp = preview_for("symbols", p["symbol"]["name"]), preview_for("footprints", fp.get("name", ""))
        errs = [e for e in p.get("errata", []) if e.get("status") == "open"]
        ds = "".join(f'<a href="datasheets/{html.escape(d["file"])}">{html.escape(d["file"])}</a>{" (auto)" if d.get("auto") else ""} '
                     for d in p.get("datasheet", [])) or "none yet"
        cards.append(f"""<article class="card {'err' if errs else ''}" data-k="{html.escape((p['id'] + ' ' + p.get('name', '') + ' ' + p.get('mpn', '') + ' ' + p.get('category', '')).lower())}">
<h2>{html.escape(p.get('name') or p['id'])}</h2>
<p class="meta">{html.escape(p.get('category', ''))} · {html.escape(p.get('mpn') or 'no MPN yet')} · <b>{html.escape(p['status'])}</b></p>
<div class="pv">{f'<img src="{sp}" alt="symbol">' if sp else '<span>no symbol preview</span>'}{f'<img src="{fpp}" alt="footprint">' if fpp else '<span>no footprint preview</span>'}</div>
<p>{html.escape(p.get('description', ''))}</p>
<p class="small">Symbol <code>{html.escape(p['symbol']['lib'])}:{html.escape(p['symbol']['name'])}</code> ({p['symbol']['pins']} pins) · Footprint <code>{html.escape(str(fp.get('lib')))}:{html.escape(fp.get('name', ''))}</code> ({fp.get('pads')} pads) · 3D {'yes' if fp.get('model3d_present') else '<b>missing</b>'}</p>
<p class="small">Datasheet: {ds}</p>
<p class="small">Used on: {html.escape('; '.join(f"{b['board']} rev {b['rev']} ({b['status']}): {', '.join(b['refs'])}" for b in p.get('boards', [])) or '-')}</p>
{''.join(f'<p class="erratum">{html.escape(e["id"])}: {html.escape(e["summary"])}</p>' for e in errs)}
</article>""")
    page = f"""<!doctype html><html><head><meta charset="utf-8"><title>Parts library</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:16px;background:#fafaf8;color:#222}}
input{{font-size:16px;padding:6px 10px;width:min(480px,100%);margin:8px 0 16px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:12px}}
.card{{background:#fff;border:1px solid #ddd;border-radius:8px;padding:10px 12px}}
.card.err{{border-color:#c33}}
.card h2{{font-size:16px;margin:0 0 4px}} .meta{{color:#666;font-size:13px;margin:0 0 6px}}
.pv{{display:flex;gap:8px;align-items:center;background:#f4f4f2;border-radius:6px;padding:6px}}
.pv img{{width:48%;height:150px;object-fit:contain;background:#fff;border-radius:4px}} .pv span{{font-size:12px;color:#999;flex:1;text-align:center}}
.small{{font-size:12px;color:#444;margin:4px 0}} .erratum{{color:#a11;font-size:13px;font-weight:600}}
code{{font-size:11px}}
</style></head><body>
<h1>Parts library</h1>
<p>{len(parts)} parts · {n_open} open errata · generated {now()} · source of truth: parts/*.json</p>
<input id="q" placeholder="Filter: name, MPN, category, footprint" oninput="for(const c of document.querySelectorAll('.card'))c.style.display=c.dataset.k.includes(this.value.toLowerCase())?'':'none'">
<div class="grid">
{''.join(cards)}
</div></body></html>"""
    open(os.path.join(LIB, "catalog.html"), "w", encoding="utf-8", newline="\n").write(page)
    return len(parts)


if __name__ == "__main__":
    from lib_common import local_config
    cfg = local_config()
    if "--previews" in sys.argv and cfg.get("kicad_cli"):
        render_previews(cfg["kicad_cli"])
    print("catalog:", build(), "parts")
