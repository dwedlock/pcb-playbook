"""Gate B record (list 10 item 8): the checks gate B must pass, verified on ONE board by its approval hash. freeze-b
verifies them on the gate B board and writes gateB/gate_b_record.json; approve-b and check-b verify them again on the
frozen copy (same hash) and refuse on any failure, so a hand-run freeze-b after a failing run gives nothing approve-b
accepts. Each check reads a file the gate B run wrote, which carries the approval hash of the board it checked:

  summary       gateB/summary.json (gate_b_summary.py, which runs its own DRC on this board): 0 DRC errors, 0
                unconnected power/ground items, 0 open scripted nets, 0 open gate-B-routed signals, 0 dangling
                vias/tracks, 0 connection-width / isolated-copper / copper-sliver warnings on gate B copper but the
                accepted ones within their ceilings; every count present and an int (list 11); the hashes of the
                DRC reports it was made from (list 12)
  power_gate    gateB/power_gate.json (power_gate.py): every path ok, written by this power_gate.py with these PATHS
                (their hashes in the file, list 11)
  layer_rules   check_layer_rules.py --stack <board.LAYER_STACK> on the board itself (boards with layer roles)
  escape_check  gateB/escape_check_gate_b.json (escape_check.py --gate-b): pass, its 0.02 mm margin, and none of the
                test hooks (ESCAPE_ACCEPT_VIA, ESCAPE_MARGIN, ESCAPE_RELAX, ESCAPE_OUT) set
  ve_region     gateB/ve_region.json (ve_region_check.py): the board's isolation regions (placement.VE_SIDE,
                BARRIER_STRIP), no host copper in the VE side, none in the strip
  dangling      gateB/dangling.json (dangling.py, after lock_all): kicad-cli ran clean, nothing left (kept items count
                as left)
  keepout_boxes gateB/keepout_boxes.json (keepout_check.py): no copper in a placement keep-out box but an allowed pad's
                net, none under a screw head, no fill in a no-pour rule area, the dead pads clear; run with the board's
                own boxes and holes (list 11 item 21, list 12 items 15, 22, 26)
  report        gateB/gate_b_report.json and routing_room.json carry this board's approval hash (list 12 item 23),
                and the report lists no power via array short of its vias (power_arrays.py)
  copper_style  gateB/copper_style.json (copper_style.py, pipeline): no off-angle run, staircase, width step, skewed
                zone edge or track-and-zone duplicate on the board's rails (the owner 2026-10-14)
  gnd_reach     gateB/gnd_reach.json (gnd_reach.py --verify, pour-first boards): every GND pad without GND copper of
                its own touches a pour piece tied to ground, checked on this board (cs_cam trial 12: decap pads the
                fan-out left bare sat on untied pieces and no gate B check saw it)

  island_necks  gateB/island_necks.json (island_necks.py): no inner power island necked under board.ISLAND_NECK_MM
                (1.0 mm) between its own vias and pads (the owner 2026-10-31: cs_probe's PT_VOUT island, a TVS's GND vias)
  voltage_spacing gateB/voltage_spacing.json (voltage_spacing.py): every net board.NET_VOLTAGE puts above 15 V keeps
                the IPC-2221B Table 6-1 gap for the voltage across it, one band up beside a 2 A net (the owner 2026-11-03:
                a hot-plugged laptop charger arcs across small gaps and kills the board)

Which checks a board's gate B needs is its board.py's GATE_B_CHECKS (default: summary, power_gate, dangling,
keepout_boxes, report, copper_style, layer_rules and island_necks when board.LAYER_STACK is set, gnd_reach when board.GND_POUR_FIRST, voltage_spacing when board.NET_VOLTAGE is declared); KEEPOUT_COUNTS there pins the keep-out check to
the board's own boxes, rule areas, holes and dead pads.

    python gate_b_record.py [board.kicad_pcb]     verify and print (no record written; freeze-b writes it)"""
import datetime
import json
import os
import subprocess
import sys
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)
import canon                                    # noqa: E402



def checks():
    """The gate B checks of the board being built (board.py GATE_B_CHECKS), in order."""
    default = ("summary", "power_gate", "dangling", "keepout_boxes", "report", "copper_style") + \
        (("layer_rules", "island_necks") if BC.get("LAYER_STACK") else ()) + \
        (("gnd_reach",) if BC.get("GND_POUR_FIRST") else ()) + \
        (("voltage_spacing",) if BC.get("NET_VOLTAGE") is not None else ())
    return tuple(BC.get("GATE_B_CHECKS", default))


# list 12 item 22: the keep-out check must have run with the board's own boxes, rule areas and mounting holes; list 13
# M6: dead pads counted too. board.py KEEPOUT_COUNTS, e.g. dict(boxes=12, holes=4)
KEEPOUT_COUNTS = BC.get("KEEPOUT_COUNTS", {})


def _load(path):
    if not os.path.exists(path):
        return None
    try:
        return json.load(open(path, encoding="utf-8"))
    except ValueError:
        return None


def _hash_ok(j, h, what):
    if j is None:
        return False, f"{what} is missing"
    if j.get("approval_sha256") != h:
        return False, f"{what} was written for board {str(j.get('approval_sha256'))[:12]}, not this one ({h[:12]})"
    return True, ""


def _board_placement(board):
    """The board's own placement.py (in the board folder's scripts/), loaded by path."""
    import importlib.util
    path = os.path.join(BC.SCRIPTS, "placement.py")
    spec = importlib.util.spec_from_file_location(f"placement_of_{board}", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def check_one(name, gdir, pcb, h, board=None):
    """(ok, detail) of one check on the board `pcb` (approval hash h); gdir = the gateB folder holding the outputs."""
    board = board or BC.NAME
    if name == "layer_rules":
        stack = BC.get("LAYER_STACK")
        if not stack:
            return False, "layer_rules is a gate B check but board.py sets no LAYER_STACK"
        r = subprocess.run([sys.executable, os.path.join(HERE, "check_layer_rules.py"), pcb, "--stack", stack, "--quiet"],
                           capture_output=True, text=True)
        tail = (r.stdout + r.stderr).strip().splitlines()[-1:] or [""]
        return r.returncode == 0, f"check_layer_rules exit {r.returncode}: {tail[0][:160]}"
    if name == "report":
        # list 12 item 23: the review sheet's report sections come from these two files: they must be this board's
        bad = []
        for f in ("gate_b_report.json", "routing_room.json"):
            j = _load(os.path.join(gdir, f))
            ok, why = _hash_ok(j if isinstance(j, dict) else None, h, f)
            if not ok:
                bad.append(why)
        # a via array short of its vias (power_arrays.py): the report of a package frozen before 2026-11-15 has no
        # such section and passes as it did
        rep = _load(os.path.join(gdir, "gate_b_report.json"))
        pa = rep.get("power_arrays") if isinstance(rep, dict) else None
        if isinstance(pa, dict) and pa.get("short"):
            bad.append("power via array(s) short of their vias: " +
                       ", ".join(f"{r.get('array')} {r.get('on_board')} of {r.get('asked')}" for r in pa["short"][:6]))
        whole = f"; {pa.get('arrays')} power via arrays whole ({pa.get('asked')} vias)" if isinstance(pa, dict) else ""
        return not bad, ("gate_b_report.json and routing_room.json carry this board's hash" + whole) if not bad else "; ".join(bad)
    f = {"summary": "summary.json", "power_gate": "power_gate.json", "escape_check": "escape_check_gate_b.json",
         "ve_region": "ve_region.json", "dangling": "dangling.json", "keepout_boxes": "keepout_boxes.json",
         "copper_style": "copper_style.json", "gnd_reach": "gnd_reach.json", "island_necks": "island_necks.json",
         "voltage_spacing": "voltage_spacing.json"}[name]
    j = _load(os.path.join(gdir, f))
    ok, why = _hash_ok(j, h, f)
    if not ok:
        return False, why
    if name == "copper_style":
        n = {k: len(v) for k, v in (j.get("fail") or {}).items() if v}
        return j.get("result") == "PASS", ("tidy: no off-angle, stair, width-step, zone-edge or duplicate items"
                                           if j.get("result") == "PASS" else f"FAIL {n}")
    if name == "gnd_reach":
        still = j.get("still_unreached")
        if j.get("verified") is not True or not isinstance(still, dict):
            return False, "gnd_reach.json is not gnd_reach.py --verify's record of this board"
        return j.get("ok") is True and not still, (f"every GND pad reaches a tied pour piece ({j.get('gnd_vias')} GND vias, "
                                                    f"{j.get('gnd_tracks')} tracks)" if not still
                                                    else f"{len(still)} pad(s) unreached: {list(still)[:6]}")
    if name == "voltage_spacing":
        if not isinstance(j.get("short"), list) or not j.get("declared"):
            return False, "voltage_spacing.json lacks its short list, or board.py has no NET_VOLTAGE"
        return j.get("ok") is True, (f"{len(j.get('nets', []))} net(s) above 15 V keep their IPC-2221B spacing "
                                     f"({len(j.get('exempt', []))} at a part's own pin gap, {len(j.get('accepted', []))} accepted)"
                                     if j.get("ok") else f"{len(j['short'])} short gap(s): "
                                     f"{sorted({(r['net'], r['other']) for r in j['short']})[:6]}")
    if name == "island_necks":
        if not isinstance(j.get("necks"), list) or j.get("islands_checked") is None:
            return False, "island_necks.json lacks its necks list or island count"
        acc = j.get("accepted", 0)
        return j.get("ok") is True, (f"no power island necked under {j.get('limit_mm')} mm ({j['islands_checked']} islands; "
                                     f"{acc} accepted with their reasons)" if j.get("ok")
                                     else f"{j.get('failed')} neck(s): {[(n['net'], n['neck_mm']) for n in j['necks'] if not n.get('accepted')][:6]}")
    if name == "dangling":
        left = j.get("left")
        if not isinstance(left, list) or not isinstance(j.get("removed"), list) or j.get("cli_ok") is not True:
            return False, "dangling.json lacks its removed / left lists or kicad-cli's clean exit (list 11 item 20)"
        return not left, f"{len(j['removed'])} removed, {len(left)} left"
    if name == "summary":
        keys = ("drc_errors", "power_open", "scripted_open", "gate_b_signal_open", "dangling", "warnings_gate_b")
        # list 11 item 20: every count present and an int (a missing key or a None read as clean before)
        bad = {k: j.get(k, "missing") for k in keys if type(j.get(k)) is not int or j.get(k) != 0}
        # list 12 items 20-21: the accepted warnings within their ceilings, and the DRC reports it was made from
        if j.get("accepted_ceiling_exceeded"):
            bad["accepted_ceiling_exceeded"] = j["accepted_ceiling_exceeded"]
        for k, f in (("drc_power_sha256", "drc_power.json"), ("drc_power_nets_sha256", "drc_power_nets.json")):
            fp = os.path.join(gdir, f)
            if not j.get(k) or not os.path.exists(fp) or canon.raw_sha(fp) != j[k]:
                bad[k] = "missing or not the DRC report on disk"
        return not bad and j.get("ok") is True, (f"0 DRC errors, 0 power/ground, scripted or gate-B signal opens, 0 "
                                                 f"dangling, 0 gate B copper warnings ({j.get('warnings_accepted_count', 0)} "
                                                 f"accepted with their reasons)" if not bad else f"not clean: {bad}")
    if name == "power_gate":
        import power_gate as PG
        if j.get("paths_sha256") != PG.paths_sha(board) or j.get("script_sha256") != PG.file_sha(PG.__file__):
            return False, "power_gate.json is from other paths or another power_gate.py (list 11 item 19): rerun it"
        bad = [p["path"] for p in j.get("paths", []) if not p.get("ok")]
        n_want = len(PG.PATHS[board])                   # list 12 item 22: every path of the board's PATHS was solved
        if len(j.get("paths", [])) != n_want:
            return False, f"power_gate.json has {len(j.get('paths', []))} paths, PATHS[{board}] has {n_want}"
        acc = j.get("accepted_vias", 0)
        return bool(j.get("ok")) and not bad and bool(j.get("paths")), \
            (f"{len(j['paths'])} paths ok; {acc} via{'s' if acc != 1 else ''} ACCEPTED over its rule" if not bad
             else f"{len(bad)} path(s) FAIL: {bad[:4]}")
    if name == "escape_check":
        if j.get("escape_accept_via_override") or j.get("env_overrides"):
            return False, f"run with an escape-check test hook set: {j.get('env_overrides') or 'ESCAPE_ACCEPT_VIA'}"
        if "env_overrides" not in j or (j.get("rules") or {}).get("margin_mm") != 0.02:
            return False, "escape check not run with its 0.02 mm margin and no test hooks (list 11 item 20)"
        return j.get("pass") is True and j.get("gate_b") is True, "pass" if j.get("pass") else f"FAIL: {j.get('failed', [])[:3]}"
    if name == "ve_region":
        PL = _board_placement(board)                    # list 12 item 22: run with today's region polygons
        # one region per layer of placement.VE_SIDE and BARRIER_STRIP (the 2-layer board's four; 4 layers: eight, list 15)
        regs = {f"VE side {k}.Cu" for k in getattr(PL, "VE_SIDE", {})} | \
            {f"barrier strip {k}.Cu" for k in getattr(PL, "BARRIER_STRIP", {})}
        if j.get("board") != board or not regs or set(j.get("regions") or ()) != regs:
            return False, f"ve_region.json is not {board}'s region check ({len(regs)} regions): {j.get('board')} {j.get('regions')}"
        if j.get("regions_sha256") != canon.ve_regions_sha(PL):
            return False, "ve_region.json was made with other VE region polygons (placement.VE_SIDE / BARRIER_STRIP)"
        return j.get("ok") is True, ("no host copper in the VE side or strip" if j.get("ok")
                                     else f"{len(j.get('violations', []))} violation(s)")
    if name == "keepout_boxes":
        PL = _board_placement(board)
        want = KEEPOUT_COUNTS
        wrong = {k: (j.get(k), v) for k, v in want.items() if j.get(k) != v}
        if wrong or j.get("keepout_boxes_sha256") != canon.keepout_boxes_sha(PL):
            return False, f"keepout_boxes.json was not run with this board's boxes and holes: {wrong or 'KEEPOUT_BOXES hash'}"
        return j.get("ok") is True and isinstance(j.get("violations"), list), \
            (f"no copper in a keep-out box but an allowed pad's net ({j.get('boxes')} boxes, {j.get('rule_areas')} rule "
             f"areas), none under a screw head ({j.get('holes')} holes), no fill in a no-pour area, dead pads clear"
             if j.get("ok") else f"{len(j.get('violations') or [])} box, {len(j.get('head_violations') or [])} head, "
             f"{len(j.get('pour_rule_violations') or [])} no-pour and {len(j.get('dead_pad_violations') or [])} dead-pad item(s)")
    return False, f"unknown check {name}"


def verify(board, pcb, gdir):
    """Every gate B check of `board` (the board being built) on the board file `pcb`, from the outputs in `gdir` (the
    board's gateB folder). Returns the record dict (ok = all)."""
    h = canon.approval_hash(pcb)
    out = {}
    for name in checks():
        ok, detail = check_one(name, gdir, pcb, h, board)
        out[name] = dict(ok=bool(ok), detail=detail)
    return dict(board=board, approval_sha256=h, checks=out, ok=all(c["ok"] for c in out.values()))


def write(rec, gdir):
    rec = dict(rec, written=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"))
    open(os.path.join(gdir, "gate_b_record.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(rec, indent=1) + "\n")


def show(rec):
    lines = [f"gate B record for {rec['board']} ({rec['approval_sha256'][:12]}): {'PASS' if rec['ok'] else 'FAIL'}"]
    lines += [f"  {'ok  ' if c['ok'] else 'FAIL'} {n:13s} {c['detail']}" for n, c in rec["checks"].items()]
    return "\n".join(lines)


if __name__ == "__main__":
    prj = BC.PRJ
    bname = BC.NAME
    r = verify(bname, sys.argv[1] if len(sys.argv) > 1 else os.path.join(prj, f"{bname}.kicad_pcb"), os.path.join(prj, "gateB"))
    print(show(r))
    sys.exit(0 if r["ok"] else 1)
