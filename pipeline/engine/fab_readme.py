"""fab/README.md for one board (list 14): what the package holds, the order-day settings it assumes, the gate hashes it
was made from, the final DRC, and anything pending. Run by the fab stage (pipeline/pcb.py <board> fab) after the files
are made. The board's order-day settings and consigned parts come from its board.py (FAB_SETTINGS, FAB_CONSIGNED).

    python fab_readme.py <board dir> [<board name>]"""
import collections
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
BD = NAME = FAB = CFG = None    # set by main() from the command line (an import does nothing)


def gate(kind):
    p = {"A": os.path.join(BD, "gateA", f"{NAME}_placement.sha256"), "B": os.path.join(BD, "gateB", f"{NAME}_power.sha256"),
         "R": os.path.join(BD, "gateR", "gateR.sha256")}[kind]
    if not os.path.exists(p):
        return "-"
    for ln in open(p, encoding="utf-8"):
        if ln.startswith("approval"):
            return ln.split()[1]
    return "-"


def approved(kind, h):
    try:
        j = json.load(open(os.path.join(BD, "APPROVALS.json"), encoding="utf-8"))
    except OSError:
        return False
    return any(e.get("gate", "").startswith(kind) and e.get("status") == "approved" and e.get("approval_sha256") == h
               for e in j.get("approvals", []))


def package_record(rec, name, board_sha, zips):
    """fab/gates.json: the finish record (route/gates.json) as the package carries it, naming the Gerber zip the fab
    stage made from the board. rec is that record, board_sha the board file's SHA-256 now, zips {file name: SHA-256}.
    Returns (record, problem). Zip entries from an earlier package are dropped; the new zip is named only when the
    board is the very file the gates passed on, and otherwise problem says so (the package is then not ready to
    order). The finish stage runs before the zip exists, so its own record names only the design files."""
    rec = json.loads(json.dumps(rec))
    hs = rec.setdefault("sha256", {})
    for k in [k for k in hs if k.startswith("fab/")]:
        del hs[k]
    was = hs.get(f"{name}.kicad_pcb")
    if not was or was != board_sha:
        return rec, (f"the board changed after the finish gates ({(was or '-')[:8]} in route/gates.json, "
                     f"{(board_sha or '-')[:8]} now): run finish again")
    for z, h in sorted(zips.items()):
        hs[f"fab/jlc/{z}"] = h
    return rec, None


def main():
    global BD, NAME, FAB, CFG
    import board_cfg
    BD = os.path.abspath(sys.argv[1])
    CFG = board_cfg.load(BD)
    NAME = sys.argv[2] if len(sys.argv) > 2 else CFG.name
    owner = CFG.get("OWNER", "the owner")
    FAB = os.path.join(BD, "fab")
    out = [f"# {NAME} rev {CFG.rev} fab package", ""]
    pend = os.path.join(BD, "route", "PENDING.txt")
    ha, hb = gate("A"), gate("B")
    pending = []
    if os.path.exists(pend):
        pending.append(open(pend, encoding="utf-8").read().strip())
    if not approved("B", hb):
        pending.append(f"gate B copy {hb[:12]} is not approved yet")
    if pending:
        out += [f"**PENDING {owner}'s gate B re-approval: do not order from this package until it is approved.** " +
                "; ".join(pending) + ".", ""]
    try:                                      # list 15: open links left for hand-finishing make it a draft package
        d = json.load(open(os.path.join(FAB, "drc_final.json"), encoding="utf-8"))
        n_open = len(d["unconnected_items"])
    except (OSError, KeyError, ValueError):
        n_open = None
    if n_open:
        out += [f"**NOT READY TO ORDER: {n_open} connection(s) still open; finish them by hand "
                f"(`{os.path.relpath(os.path.join(BD, 'HAND_FINISH.md'), FAB)}`), then rerun the finish and fab stages.**",
                ""]
    out += [f"Only {owner} orders. Nothing here has been uploaded or ordered.", "",
            "## Made from", "",
            f"- Board: `{NAME}.kicad_pcb` (routed), gate A `{ha}`" + (" (approved)" if approved("A", ha) else " (NOT approved)"),
            f"- Gate B copy: `{hb}`" + (" (approved)" if approved("B", hb) else " (pending)")]
    hr = gate("R") if os.path.exists(os.path.join(BD, "gateR", "gateR.sha256")) else ""
    if hr:
        out.append(f"- Gate R (final copper): `{hr}`" + (" (approved)" if approved("R", hr) else " (NOT approved)"))
    out.append("")
    try:
        j = json.load(open(os.path.join(FAB, "drc_final.json"), encoding="utf-8"))
        err = collections.Counter(v["type"] for v in j["violations"] if v["severity"] == "error")
        out += ["## Final DRC (full, schematic parity)", "",
                f"- errors: {sum(err.values())} {dict(err) if err else ''}".rstrip(),
                f"- unconnected items: {len(j['unconnected_items'])}",
                f"- schematic parity: {sum(1 for v in j.get('schematic_parity', []) if v['severity'] == 'error')} error(s), "
                f"{sum(1 for v in j.get('schematic_parity', []) if v['severity'] != 'error')} warning(s) (footprint fields "
                f"such as MPN not copied from the symbols, fiducials not in the schematic)"]
        warn = collections.Counter(v["type"] for v in j["violations"] if v["severity"] != "error")
        out += [f"- warnings: {sum(warn.values())}" + (" (" + ", ".join(f"{k} {n}" for k, n in sorted(warn.items())) +
                "; each one is listed in `drc_final.rpt`)" if warn else ""), ""]
    except OSError:
        out += ["## Final DRC", "", "- not run", ""]
    try:
        g = json.load(open(os.path.join(FAB, "gates.json"), encoding="utf-8"))
        out += ["## Finish gates (gates.json)", ""] + [f"- {k}: {'PASS' if v else 'FAIL'}" for k, v in g["gates"].items()]
        out += [f"- board SHA-256 {g['sha256'].get(NAME + '.kicad_pcb', '')}", ""]
        if g.get("tools"):                    # gates.json "tools" (tool_versions.py): what the finish stage ran on
            import tool_versions
            out += [f"Built with {tool_versions.line(g['tools'])}.", ""]
    except OSError:
        out += ["## Finish gates", "", "- not run (the finish stage)", ""]
    out += ["## Order-day settings (JLCPCB)", ""] + [f"- {s}" for s in CFG.get("FAB_SETTINGS", [])]
    import re
    fin = re.search(r'\(copper_finish "([^"]*)"\)', open(os.path.join(BD, f"{NAME}.kicad_pcb"), encoding="utf-8").read())
    named = [s for s in CFG.get("FAB_SETTINGS", []) if re.search(r"\b(ENIG|HASL|HAL|OSP|immersion)", s, re.I)]
    if fin and named and not any(fin.group(1).lower() in s.lower() for s in named):
        # NAV54L: FAB_SETTINGS said ENIG (the scope) while stackup4.py's default wrote HAL lead-free. The Gerber zip
        # carries no job file, so only the order form sets the finish; the stack-up field is part of the gate A hash.
        out.append(f"- surface finish: as the settings above say, on the order form; the KiCad stack-up field still "
                   f"says {fin.group(1)} (the stack-up module's default), which no fab file carries")
    else:
        out.append(f"- surface finish: {fin.group(1) if fin else f'not set in the board stack-up (ask {owner})'} (the board's stack-up)")
    out += ["- CPL: Fabrication Toolkit output with \"Apply automatic translations\" ticked (the footprints' FT fields "
            "from jlc_cpl.py; `cpl_check.csv` checks every row against the part's EasyEDA pads)",
            "- run the full DRC and the stock check (stock_check.py) again on order day"]
    cons = CFG.get("FAB_CONSIGNED", [])
    out += ["", f"## Consigned parts ({owner} supplies them to JLC)", ""] + ([f"- {r}" for r in cons] or ["- none"])
    if os.path.exists(os.path.join(FAB, "SHOPPING_LIST.md")):
        out += ["", f"What {owner} buys (consigned, hand-fit, not stocked at the fab): `SHOPPING_LIST.md`, with BOM "
                "upload files for DigiKey, Mouser and LCSC."]
    bom = os.path.join(FAB, "jlc", "bom.csv")
    if os.path.exists(bom):
        rows = list(csv.DictReader(open(bom, encoding="utf-8")))
        out += ["", f"## BOM: {len(rows)} lines (jlc/bom.csv)"]
    out += ["", "## Files", ""]
    for f in sorted(os.listdir(FAB)):
        if f != "README.md":
            out.append(f"- `{f}`")
    notes = os.path.join(BD, f"FAB_NOTES_rev{CFG.rev}.md")
    if os.path.exists(notes):
        out += ["", f"Full notes: `{os.path.relpath(notes, FAB)}`."]
    open(os.path.join(FAB, "README.md"), "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
    print(f"fab README: {os.path.join(FAB, 'README.md')}" + (" (PENDING)" if pending else ""))


if __name__ == "__main__":
    main()
