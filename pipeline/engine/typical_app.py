"""Each major IC against its datasheet's typical application, pin by pin (the second half of the trace sheets).

A reviewer clips the datasheet's "typical application" figure beside the schematic and reads across. This builds that
page for the micros, the radios and the power ICs (regulators, converters, chargers): the datasheet figure on the
left, this board's circuit round the IC on the right, and a table with one row a pin: what is on the pin here (from
KiCad's netlist), what the datasheet shows there (typed by the designer from the datasheet, with the page), a
mechanical check where one can be written, and the reason for every difference.

The board says what the datasheet shows in scripts/typical.py:

    TYPICAL = {
        "U2": dict(
            doc="MT3608 datasheet rev 1.1", url="https://jlcpcb.com/partdetail/C84817",      # where a reader finds it
            pdf="MT3608.pdf", pdf_url="https://...",        # the file in <board>/ref/ (never committed); fetched if absent
            figures=[dict(name="Figure 1, basic application circuit", page=1, crop=(0.08, 0.65, 0.52, 0.89))],
            pins={                                           # by pin name, pin number or a pattern ("VDD*", "P[A-F]*")
                "IN": dict(says="input supply with 22 uF to ground at the pin", want=["rail", "cap>=22u"],
                           why="10 uF: USB allows about 10 uF on VBUS at plug-in"),
                "FB": [dict(says="..."), dict(says="...")],  # a list gives a pin two rows
            },
            nets={"+6V_SW": dict(says="COUT 22 uF", want=["cap>=22u"])},      # a node the figure shows that is no pin
            io=["P[A-F]*"],                                  # plain I/O pins: listed, compared on the trace sheets
            notes=["L1 is 10 uH where the figure shows 4.7 uH: inside the 4.7 to 22 uH of page 6"]),
    }
    TYPICAL_SKIP = {"U4": "a three-pin supervisor: no application circuit beyond its supply"}

want (each is checked against the netlist):
    rail | gnd | open            the pin is on a supply rail / on ground / not connected
    net:NAME                     the pin is on that net
    cap>=22u | cap<=1u           capacitance from the pin's net to ground, in all
    cap:100n                     a capacitor of that value from the net to ground
    ncap:100n>=3                 at least that many capacitors of that value to ground
    part:L                       a part of that kind on the net (R C L FB D Q F J SW Y)
    r:gnd | r:rail | r:NAME      a resistor from the net to ground / to a rail / to that net
    pin:U5.7                     that pin is on the same net

A row is "as the datasheet" when its checks pass and no reason is given, "differs" when the designer gave a reason
(why=), and "LOOK AT" when a check fails with no reason or the pin has no row at all. The owner reads every row
either way: a check only says a capacitor is there, not that the datasheet was read right.

Datasheet figures are the vendor's. They are clipped on this machine into trace/figs/ (git-ignored) from a PDF in
<board>/ref/ (git-ignored) and never go into the repository; the page names the document and the page so a reader
without the PDF can open it.
"""
import fnmatch
import importlib
import os
import re
import subprocess
import urllib.request

import board_cfg as BC
import netnames as NN

MAJOR = (r"regulator|\bLDO\b|converter|step-?(up|down)|\bbuck\b|\bboost\b|charger|\bPMIC\b|e-?fuse|hot-?swap|"
         r"ideal.diode|power.path|microcontroller|\bMCU\b|processor|\bSoC\b|radio|LoRa|Bluetooth|\bBLE\b|Wi-?Fi|"
         r"\bGNSS\b|\bGPS\b|\bNFC\b|RF transceiver|wireless module")


def _load():
    try:
        m = importlib.import_module("typical")
    except ModuleNotFoundError as e:
        if e.name != "typical":
            raise
        return {}, {}
    return dict(getattr(m, "TYPICAL", {})), dict(getattr(m, "TYPICAL_SKIP", {}))


def _T():
    import trace_sheets
    return trace_sheets


def _caps(C, net):
    """[(ref, farads)] of the capacitors from `net` to ground."""
    T = _T()
    out = []
    for p in C.nets[net]["pins"]:
        if T.kind(p["ref"]) == "C" and C.far(p["ref"], net) in C.gnd:
            out.append((p["ref"], T.farads(C.comps[p["ref"]]["value"]) or 0.0))
    return out


def check(C, net, want):
    """(ok, words) for one want on one net."""
    T = _T()
    w = want.strip()
    pins = C.nets[net]["pins"]
    if w == "rail":
        return net in C.rails, f"on a supply rail ({NN.bare(net)})" if net in C.rails else f"{NN.bare(net)} is not a supply rail"
    if w == "gnd":
        return net in C.gnd, "on ground" if net in C.gnd else f"on {NN.bare(net)}, not ground"
    if w == "open":
        ok = net.startswith("unconnected-") or len(pins) == 1
        return ok, "left open" if ok else f"connected to {NN.bare(net)}"
    if w.startswith("net:"):
        return NN.bare(net) == w[4:], f"on {NN.bare(net)}" + ("" if NN.bare(net) == w[4:] else f", not {w[4:]}")
    m = re.match(r"cap(>=|<=)(.+)$", w)
    if m:
        v, have = T.farads(m.group(2)), sum(f for _, f in _caps(C, net))
        if v is None:
            raise SystemExit(f"typical.py: cannot read the value in {want!r}")
        ok = have >= v * 0.999 if m.group(1) == ">=" else have <= v * 1.001
        return ok, f"{T.fmt_farads(have) if have else 'no capacitor'} to ground ({'at least' if m.group(1) == '>=' else 'at most'} {T.fmt_farads(v)} wanted)"
    m = re.match(r"(n?)cap:([^>]+)(?:>=(\d+))?$", w)
    if m:
        v = T.farads(m.group(2))
        if v is None:
            raise SystemExit(f"typical.py: cannot read the value in {want!r}")
        hits = [r for r, f in _caps(C, net) if abs(f - v) <= v * 0.01]
        need = int(m.group(3) or 1)
        if not hits:
            return False, f"no {T.fmt_farads(v)} capacitor to ground"
        return len(hits) >= need, (f"{len(hits)} x {T.fmt_farads(v)} to ground ({', '.join(hits[:6])})"
                                   + (f", {need} wanted" if len(hits) < need else ""))
    if w.startswith("part:"):
        k = w[5:]
        hits = sorted({p["ref"] for p in pins if T.kind(p["ref"]) == k}, key=T._nat)
        return bool(hits), (f"{', '.join(hits)} on the net" if hits else f"no {k} part on {NN.bare(net)}")
    if w.startswith("r:"):
        t = w[2:]
        hits = []
        for p in pins:
            far = C.far(p["ref"], net) if T.kind(p["ref"]) == "R" else None
            if far and ((t == "gnd" and far in C.gnd) or (t == "rail" and far in C.rails) or NN.bare(far) == t):
                hits.append(f"{p['ref']} {C.comps[p['ref']]['value']} to {NN.bare(far)}")
        return bool(hits), ", ".join(hits) if hits else f"no resistor from {NN.bare(net)} to {t if t not in ('gnd', 'rail') else ('ground' if t == 'gnd' else 'a rail')}"
    if w.startswith("pin:"):
        ok = any(f"{p['ref']}.{p['pin']}" == w[4:] for p in pins)
        return ok, f"{w[4:]} is on the net" if ok else f"{w[4:]} is not on {NN.bare(net)}"
    raise SystemExit(f"typical.py: unknown check {want!r} (see typical_app.py for the list)")


def on_net(C, net, ref):
    """What else is on a pin's net, short enough for a table cell."""
    T = _T()
    if net.startswith("unconnected-"):
        return "nothing (left open)"
    d = C.nets[net]
    if net in C.gnd:
        return "ground"
    caps = _caps(C, net)
    if net in C.rails and len(d["pins"]) > 8:
        return f"rail, {len(d['pins'])} pins" + (f"; {len(caps)} capacitors to ground, {T.fmt_farads(sum(f for _, f in caps))}" if caps else "")
    ln = T.describe_net(C, net)
    main = [x for x in ln["main"] if not x.startswith(ref + ".")]
    return "; ".join(x for x in (", ".join(main), ", ".join(ln["hang"]), ("test point " + ", ".join(ln["tps"])) if ln["tps"] else "") if x) or "nothing else"


def _entry(table, p):
    """The designer's row(s) for one pin: by name, by number, then by pattern."""
    for key in (p["name"], p["pin"]):
        if key and key in table:
            return table[key]
    for key, v in table.items():
        if any(ch in key for ch in "*?[") and (fnmatch.fnmatchcase(p["name"], key) or fnmatch.fnmatchcase(p["pin"], key)):
            return v
    return None


def _row(C, net, e):
    checks = [dict(want=w, **dict(zip(("ok", "text"), check(C, net, w)))) for w in e.get("want", [])]
    bad = [c for c in checks if not c["ok"]]
    status = "differs" if e.get("why") else "look" if bad else "same" if checks else "read"
    return dict(says=e.get("says", ""), checks=checks, why=e.get("why", ""), note=e.get("note", ""), status=status)


def _figure(ref, i, spec, fig):
    """Clip one datasheet figure into trace/figs/; (relative path or None, words when it could not be made)."""
    T = _T()
    pdf = spec.get("pdf")
    if not pdf or "page" not in fig:
        return None, "no PDF named in scripts/typical.py"
    path = os.path.join(BC.PRJ, "ref", pdf)
    if not os.path.exists(path):
        alt = os.path.join(os.environ.get("PCB_DATASHEETS", ""), pdf) if os.environ.get("PCB_DATASHEETS") else ""
        if alt and os.path.exists(alt):
            path = alt
        elif spec.get("pdf_url") and os.environ.get("TRACE_NO_FETCH") != "1":
            try:
                req = urllib.request.Request(spec["pdf_url"], headers={"User-Agent": "pcb-playbook-datasheet-fetch/0.1"})
                data = urllib.request.urlopen(req, timeout=60).read()
            except Exception as e:                           # no network, a moved file: the page says where to look
                return None, f"could not fetch the datasheet ({type(e).__name__})"
            if data[:5] != b"%PDF-":                         # lessons: an error page saved as .pdf
                return None, "the datasheet address did not return a PDF"
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
        else:
            return None, f"ref/{pdf} is not on this machine"
    try:
        info = subprocess.run(["pdfinfo", "-f", str(fig["page"]), "-l", str(fig["page"]), path], capture_output=True, text=True).stdout
        m = re.search(r"Page\s+%d size:\s+([\d.]+) x ([\d.]+)" % fig["page"], info) or re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", info)
        wpt, hpt = float(m.group(1)), float(m.group(2))
        res = 170
        x0, y0, x1, y1 = fig.get("crop", (0, 0, 1, 1))
        px = lambda v: int(round(v * res / 72.0))  # noqa: E731
        out = os.path.join(T.OUT, "figs", f"{ref}_{i + 1}")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        r = subprocess.run(["pdftoppm", "-r", str(res), "-f", str(fig["page"]), "-l", str(fig["page"]), "-singlefile", "-png",
                            "-x", str(px(x0 * wpt)), "-y", str(px(y0 * hpt)), "-W", str(px((x1 - x0) * wpt)),
                            "-H", str(px((y1 - y0) * hpt)), path, out], capture_output=True, text=True)
        if r.returncode or not os.path.exists(out + ".png"):
            return None, "pdftoppm could not clip the page"
    except (OSError, AttributeError):
        return None, "Poppler (pdfinfo, pdftoppm) is not installed"
    return f"figs/{ref}_{i + 1}.png", ""


def _views(pages, ref):
    """Where the IC is drawn: [(page, [x0, y0, x1, y1])], the box round the IC and everything wired to its pins."""
    out = []
    for g in pages:
        if ref not in g["parts"]:
            continue
        near = {st[7] for st in g["stubs"] if st[5] == ref}
        size = {}
        for st in g["stubs"]:
            size[st[7]] = size.get(st[7], 0) + 1
        refs = {st[5] for st in g["stubs"] if st[7] in near}
        hop = {st[7] for st in g["stubs"] if st[5] in refs and st[5] != ref and size[st[7]] <= 6}
        refs |= {st[5] for st in g["stubs"] if st[7] in hop}
        xs, ys = [], []
        for r in refs | {ref}:
            b = g["parts"].get(r)
            if b:
                xs += [b[0], b[2]]; ys += [b[1], b[3]]
        for s in g["segs"]:
            if s[5] in near | hop:
                xs += [s[0], s[2]]; ys += [s[1], s[3]]
        out.append((g["name"], [round(min(xs) - 12, 2), round(min(ys) - 9, 2), round(max(xs) + 12, 2), round(max(ys) + 9, 2)]))
    return out


def build(C, pages):
    """dict(ics=[...], todo=[refs with no table], skipped=[[ref, why]]) for the page and the review items."""
    T = _T()
    table, skip = _load()
    for ref in list(table) + list(skip):
        if ref not in C.comps:
            raise SystemExit(f"scripts/typical.py names {ref}, which is not on the board")
    majors = [r for r, c in C.comps.items() if T.kind(r) == "IC" and        # what the part is: its value, its symbol and
              re.search(MAJOR, f"{c['value']} {c['part']} {re.split('[:,(;]', c['desc'])[0]}", re.I)]   # the head of its note
    refs = sorted(set(majors) | set(table), key=T._nat)
    ics, todo = [], []
    for ref in refs:
        if ref in skip and ref not in table:
            continue
        c = C.comps[ref]
        spec = table.get(ref)
        pins = sorted(C.of_ref[ref], key=lambda x: T._nat(x[0]))
        it = dict(id=f"A{len(ics) + 1}", ref=ref, value=c["value"], desc=c["desc"], views=_views(pages, ref),
                  nets=sorted({n for _, n, _ in pins}), rows=[], io=[], notes=[], flags=[], figures=[], doc="", url="")
        if spec is None:
            todo.append(ref)
            it["flags"].append(f"{ref} {c['value']} is a major IC with no comparison: add it to scripts/typical.py "
                               "(or to TYPICAL_SKIP with the reason)")
            it["rows"] = [dict(pin=pin, name=p["name"], net=NN.bare(n), full=n, on=on_net(C, n, ref), says="", checks=[], why="",
                               note="", status="look") for pin, n, p in pins]
            ics.append(it)
            continue
        it.update(doc=spec.get("doc", ""), url=spec.get("url", ""), notes=list(spec.get("notes", [])))
        for i, fig in enumerate(spec.get("figures", [])):
            rel, miss = _figure(ref, i, spec, fig)
            it["figures"].append(dict(name=fig.get("name", ""), page=fig.get("page"), img=rel, miss=miss))
        io = spec.get("io", [])
        for pin, n, p in pins:
            e = _entry(spec.get("pins", {}), p)
            base = dict(pin=pin, name=p["name"], net=NN.bare(n) if not n.startswith("unconnected-") else "(open)", full=n,
                        on=on_net(C, n, ref))
            if e is None and any(fnmatch.fnmatchcase(p["name"], pat) or fnmatch.fnmatchcase(pin, pat) for pat in io):
                it["io"].append(base)
                continue
            if e is None:
                it["rows"].append(dict(base, says="", checks=[], why="", note="", status="look"))
                it["flags"].append(f"{ref}.{pin} {p['name']}: no row in scripts/typical.py")
                continue
            for one in (e if isinstance(e, list) else [e]):
                row = dict(base, **_row(C, n, one))
                it["rows"].append(row)
                if row["status"] == "look":
                    bad = "; ".join(c["text"] for c in row["checks"] if not c["ok"])
                    it["flags"].append(f"{ref}.{pin} {p['name']}: {bad} (the datasheet: {row['says']}); no reason recorded")
        for name, one in spec.get("nets", {}).items():
            hits = [n for n in C.nets if NN.bare(n) == NN.bare(name)]
            if len(hits) != 1:
                raise SystemExit(f"scripts/typical.py {ref}: net {name} is not on the board")
            for e in (one if isinstance(one, list) else [one]):
                row = dict(pin="", name="node", net=NN.bare(hits[0]), full=hits[0], on=on_net(C, hits[0], ref), **_row(C, hits[0], e))
                it["rows"].append(row)
                it["nets"] = sorted(set(it["nets"]) | {hits[0]})
                if row["status"] == "look":
                    bad = "; ".join(c["text"] for c in row["checks"] if not c["ok"])
                    it["flags"].append(f"{ref} node {name}: {bad} (the datasheet: {row['says']}); no reason recorded")
        ics.append(it)
    others = sorted((r for r in C.comps if T.kind(r) == "IC" and r not in refs), key=T._nat)
    return dict(ics=ics, todo=todo, skipped=[[r, skip[r]] for r in sorted(skip, key=T._nat) if r not in table],
                others=[[r, C.comps[r]["value"]] for r in others])


STATUS = {"same": "as the datasheet", "differs": "differs, reason given", "look": "LOOK AT", "read": "compare by eye"}


def markdown(doc):
    L = ["# Major ICs against the datasheet's typical application", ""]
    for ic in doc["ics"]:
        L.append(f"## {ic['id']} {ic['ref']} {ic['value']}")
        if ic["doc"]:
            L.append(f"Datasheet: {ic['doc']}" + (f" ({ic['url']})" if ic["url"] else "") + ". " +
                     "; ".join(f"{f['name']}, page {f['page']}" for f in ic["figures"]))
        L += ["", "| Pin | Name | On this board | The datasheet shows | Result |", "|---|---|---|---|---|"]
        for r in ic["rows"]:
            res = STATUS[r["status"]]
            if r["checks"]:
                res += ": " + "; ".join(("ok " if c["ok"] else "NOT ") + c["text"] for c in r["checks"])
            if r["why"]:
                res += ". Why: " + r["why"]
            if r["note"]:
                res += ". " + r["note"]
            L.append(f"| {r['pin']} | {r['name']} | {r['net']}: {r['on']} | {r['says']} | {res} |".replace("\n", " "))
        if ic["io"]:
            L.append("")
            L.append("I/O pins (traced on the sheets, not part of the application circuit): " +
                     ", ".join(f"{r['pin']} {r['name']} {r['net']}" for r in ic["io"]))
        for n in ic["notes"]:
            L.append(f"- Note: {n}")
        for f in ic["flags"]:
            L.append(f"- LOOK AT: {f}")
        L.append("")
    if doc["skipped"]:
        L += ["Not compared, with the reason: " + "; ".join(f"{r} ({why})" for r, why in doc["skipped"]), ""]
    if doc["others"]:
        L += ["Other ICs (not a micro, a radio or a power IC): " + ", ".join(f"{r} {v}" for r, v in doc["others"]), ""]
    return "\n".join(L)
