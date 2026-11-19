"""Gate B summary: a full DRC of the board (kicad-cli, under the frozen gate A rules) and a DRC of a copy that keeps only
the power, scripted and gate-B-routed nets (power_patch.drc_nets), both run here on the board this summary hashes, so
gateB/summary.json cannot describe another board (list 11 item 16: the DRC used to be a separate step that wrote
gateB/drc_power.json). Errors by type (with items) and unconnected items on power/ground nets vs signals.
Exit 1 on any DRC error, any unconnected power/ground net (list 6 item 17: it only printed, so run_gate_b.sh went on
past a broken power stage), any open scripted RF, crystal or switch-node net (route_scripted.RULES; list 7 item 10.5),
any open net gate B itself routes on cs_io (placement.GATE_B_SIGNALS: the UART crystal and the VE side's UART lines,
list 10 item 9) or any dangling via or track (list 10 item 11: dangling.py removes them first). Other signals are
routed after gate B, so their unconnected items are reported, not failed. It also fails on any connection_width,
isolated_copper or copper_sliver warning (list 11 item 17: every copper item on the board at gate B is gate B copper;
the .kicad_pro's severities are left as they are). gateB/summary.json carries the counts, the result and the board's
approval hash (gate_b_record.py).

kicad-cli lists at most 499 unconnected items, and at gate B ~480 signals are open: the power and scripted nets are
counted from gateB/drc_power_nets.json, the DRC of the copy with only those nets on their nets. Both reports are deleted
first and a non-zero kicad-cli exit or a missing report stops the summary; it runs under KiCad's python only (no
fallback to an old file)."""
import collections
import json
import os
import re
import sys
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import netclasses  # noqa: E402
import netnames as NN  # noqa: E402
import placement as PL  # noqa: E402
import route_scripted as RS  # noqa: E402  (its net lists import without pcbnew)

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


TWO_LAYER = getattr(PL, "COPPER_LAYERS", None) in (2, 4)   # cs_io (run_gate_b_io.sh, list 9 item 7; 4 layers from list 14)


def power_nets():
    """The Power and HighCurrent classes, plus the extra rails placement.py or board.py name (GATE_B_POWER_EXTRA,
    POWER_NETS_EXTRA)."""
    base = {NN.bare(n) for n in PL.NETCLASSES.get("HighCurrent", {}).get("nets", []) + PL.NETCLASSES.get("Power", {}).get("nets", [])}
    extra = list(getattr(PL, "GATE_B_POWER_EXTRA", ())) + list(BC.get("GATE_B_POWER_EXTRA", ())) + \
        list(BC.get("POWER_NETS_EXTRA", ()))     # the rails gate B routes as power (power_patch.POWER) count as power here
    return base | {NN.bare(n) for n in extra}   # board.py: the summary's extra power nets


def fanout_uuids(pcb):
    """UUIDs of the items in the board's FANOUT group (text scan: this summary runs without loading the board)."""
    txt = open(pcb, encoding="utf-8").read()
    m = re.search(r'\(group "FANOUT"(.*?)\(members((?:\s+"[^"]+")*)\s*\)', txt, re.S)
    return set(re.findall(r'"([0-9a-f-]{36})"', m.group(2))) if m else set()


def main():
    POWER = power_nets()
    have = netclasses.netlist_nets()
    NN.require_names(POWER, have, "power net")   # bare names on both sides (list 5 item 7)
    SCRIPTED = RS.scripted_nets(have) if TWO_LAYER else RS.scripted_nets()   # cs_io has none of them
    NN.require_names(SCRIPTED, have, "scripted net")
    GBSIG = {NN.bare(n) for n in getattr(PL, "GATE_B_SIGNALS", ())} - POWER - SCRIPTED
    NN.require_names(GBSIG, have, "gate B signal net")
    try:
        import power_patch as PP            # KiCad's python: the DRC of a copy with only these nets on their nets
    except ImportError:
        raise SystemExit("gate_b_summary runs under KiCad's python (it runs both DRCs itself; list 11 item 16)")
    import subprocess
    import toolpaths
    pcb = os.path.join(PRJ, f"{BC.NAME}.kicad_pcb")
    full_json = os.path.join(PRJ, "gateB", "drc_power.json")
    nets_json = os.path.join(PRJ, "gateB", "drc_power_nets.json")
    for f in (full_json, nets_json, os.path.join(PRJ, "gateB", "summary.json")):
        if os.path.exists(f):
            os.remove(f)
    r = subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--format", "json", "--severity-all", "-o", full_json, pcb],
                       capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(full_json):
        raise SystemExit(f"gate B summary: kicad-cli DRC failed (exit {r.returncode}): {(r.stdout + r.stderr)[-400:]}")
    j = json.load(open(full_json, encoding="utf-8"))
    errs = [v for v in j["violations"] if v["severity"] == "error"]
    WARN = ("connection_width", "isolated_copper", "copper_sliver")
    import re as _re
    def _nets(v):
        return {NN.bare(m.group(1)) for i in v["items"] for m in [_re.search(r"\[([^\]]*)\]", i["description"])] if m}
    acc = getattr(PL, "ACCEPTED_WARNINGS", [])
    accepted, warns = [], []
    for v in j["violations"]:
        if v["type"] not in WARN or v["severity"] == "error":
            continue
        e = PL.accepted_warning(v, _nets(v)) if acc else None
        (accepted if e else warns).append((v, e))
    warns = [v for v, _ in warns]
    # list 12 item 20: an entry with a count ceiling ('max') covers at most that many warnings; the rest fail
    over = []
    for e in {id(e): e for _, e in accepted}.values():
        n = sum(1 for _, f in accepted if f is e)
        if e.get("max") is not None and n > e["max"]:
            over.append(f"{e['type']} {'/'.join(e['nets'])}: {n} warnings, at most {e['max']} accepted")
    fan = fanout_uuids(pcb)       # IC fan-out (fanout_ic.py, gate A) waits for the router: not dangling gate B copper
    import pre_links              # so does a signal net's pre-via (placement.PRE_VIAS; pre_links.signal_vias)
    sv = pre_links.signal_vias(POWER)

    def _sig_via(v):
        i = v["items"][0] if v["items"] else None
        m = _re.search(r"\[([^\]]*)\]", i["description"]) if i else None
        return bool(v["type"] == "via_dangling" and m and pre_links.is_signal_via(sv, m.group(1), i["pos"]["x"], i["pos"]["y"]))
    dang = [v for v in j["violations"] if v["type"] in ("via_dangling", "track_dangling")
            and not all(i.get("uuid") in fan for i in v["items"][:1]) and not _sig_via(v)]
    print("DRC errors:", dict(collections.Counter(v["type"] for v in errs)))
    for v in errs[:30]:
        print("  ", v["type"], " / ".join(i["description"][:64] for i in v["items"]))

    def count(jj):
        c = collections.Counter()
        for u in jj.get("unconnected_items", []):
            m = re.search(r"\[([^\]]*)\]", u["items"][0]["description"])
            c[NN.bare(m.group(1) if m else "?")] += 1
        return c
    un = count(j)
    jn = PP.drc_nets(pcb, POWER | SCRIPTED | GBSIG, nets_json)      # stops on a kicad-cli failure (list 11 item 16)
    capped = len(j.get("unconnected_items", [])) >= 499
    if len(jn.get("unconnected_items", [])) >= 499:
        raise SystemExit("gate B summary: the power/scripted DRC list itself reached kicad-cli's 499-item cap")
    pick = count(jn)
    pw = {k: v for k, v in pick.items() if k in POWER}
    sc = {k: v for k, v in pick.items() if k in SCRIPTED}
    gs = {k: v for k, v in pick.items() if k in GBSIG}
    print(f"unconnected: power/ground {sum(pw.values())}, scripted RF/crystal/switch-node {sum(sc.values())}, other signals "
          f"{sum(v for k, v in un.items() if k not in POWER and k not in SCRIPTED and k not in GBSIG)}"
          f"{'+ (list capped at 499)' if capped else ''} (routed after gate B)"
          + (f", gate-B-routed signals {sum(gs.values())}" if GBSIG else "") + f"; dangling vias/tracks {len(dang)}")
    print("  power:", sorted(pw.items(), key=lambda kv: -kv[1]))
    print(f"gate B copper warnings (connection_width, isolated_copper, copper_sliver): {len(warns)}",
          dict(collections.Counter(v["type"] for v in warns)),
          f"; {len(accepted)} accepted with their reasons (placement.ACCEPTED_WARNINGS)")
    def pos(v):                                       # a copper_sliver can come with no items
        return [round(v["items"][0]["pos"]["x"], 3), round(v["items"][0]["pos"]["y"], 3)] if v["items"] else v.get("pos")
    for v in warns[:40]:
        print("  warning:", v["type"], " / ".join(i["description"][:60] for i in v["items"]) or v.get("description", ""),
              pos(v))
    # a connection_width warning's place above is its items' positions, and a zone's is its outline's first corner, not
    # the neck (cs_probe gate B run 19, 2026-11-05: (196.3, 27.7) for a neck at (45.25, 45.00)): necks.py finds the
    # necks the way KiCad's test does, printed only (summary.json keeps what DRC gave)
    if any(v["type"] == "connection_width" for v in warns):
        import necks as NK
        from kio import load_board
        bd = load_board(pcb)
        for _v, n, lay, (d, mid, a, c) in NK.for_violations(bd, pcb, warns)[:20]:
            print(f"  neck: {n} on {bd.GetLayerName(lay)}, {d:.4f} mm at ({mid[0]:.3f}, {mid[1]:.3f}) KiCad mm, between "
                  f"({a[0]:.3f}, {a[1]:.3f}) and ({c[0]:.3f}, {c[1]:.3f}) (necks.py)")
    print("  scripted:", sorted(sc.items(), key=lambda kv: -kv[1]))
    if GBSIG:
        print("  gate-B-routed signals:", sorted(gs.items(), key=lambda kv: -kv[1]))
    for v in dang[:10]:
        print("  dangling:", v["type"], v["items"][0]["description"][:80])
    import canon
    ok = not (errs or pw or sc or gs or dang or warns or over)
    for o in over:
        print("  accepted-warning ceiling exceeded:", o)
    json.dump(dict(approval_sha256=canon.approval_hash(pcb), ok=ok, drc_errors=len(errs), power_open=sum(pw.values()),
                   scripted_open=sum(sc.values()), gate_b_signal_open=sum(gs.values()), dangling=len(dang),
                   warnings_gate_b=len(warns), warnings=collections.Counter(v["type"] for v in warns),
                   warnings_accepted=[dict(type=v["type"], items=[i["description"] for i in v["items"]], reason=e["reason"])
                                      for v, e in accepted],
                   warnings_accepted_count=len(accepted), accepted_ceiling_exceeded=over,
                   # list 12 item 21: the DRC reports this summary was made from (LF-normalised, as a checkout has them)
                   drc_power_sha256=canon.raw_sha(full_json), drc_power_nets_sha256=canon.raw_sha(nets_json),
                   warning_items=[dict(type=v["type"], items=[i["description"] for i in v["items"]], pos=pos(v),
                                       description=v.get("description", "")) for v in warns],
                   errors=collections.Counter(v["type"] for v in errs), power_unconnected=pw, scripted_open_items=sc,
                   gate_b_signal_open_items=gs, gate_b_signals=sorted(GBSIG)),
              open(os.path.join(PRJ, "gateB", "summary.json"), "w", encoding="utf-8", newline="\n"), indent=1)
    if not ok:
        raise SystemExit(f"gate B summary FAILED: {len(over)} accepted-warning ceiling(s) exceeded, {len(errs)} DRC error(s), "
                         f"{sum(pw.values())} unconnected power/ground "
                         f"item(s), {sum(sc.values())} open scripted RF/crystal/switch-node item(s), "
                         f"{sum(gs.values())} open gate-B-routed signal item(s), {len(dang)} dangling via(s)/track(s), "
                         f"{len(warns)} gate B copper warning(s)")


if __name__ == "__main__":
    main()
