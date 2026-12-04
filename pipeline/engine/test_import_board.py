"""Tests for import_board.py (a board begun elsewhere) and the pieces it leans on. The stand-in for someone else's
project is this playbook's own example board (pipeline/examples/demo5v: a paged schematic, four layers, routed, with
zones), copied to a scratch folder; nothing is written into the example or into the board the tests run for.

  names      their net names become pipeline names, unique whatever the case; field names for order codes
  copy       a zip that reaches outside its folder is refused; the folder given is never written to; a second,
             different upload is refused
  review     the review of the stand-in: parts, parity, routed share, a recommended level
  recommend  the mechanical recommendation on made-up findings (no reference numbers, schematic and board apart, a
             placement the house rules refuse, clean)
  apply      the circuit carried: every part with its own reference, every net pin for pin; the placement; the gates
             refuse a second import once gate P is built
  copper     their copper laid on a bare placement of the same board: every track, via and zone, nets found through
             the pads; a moved part's nets stay behind
  refs       design_lib.add(ref=) keeps a reference and the numbering carries on after it
    python pipeline/pcb.py <board> test test_import_board      (KiCad's python; about a minute)"""
import glob
import hashlib
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.dirname(HERE)
DEMO = os.path.join(PIPE, "examples", "demo5v")
sys.path.insert(0, HERE)
FAILS = []


def ok(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def refuses(fn, word, what):
    try:
        fn()
    except SystemExit as e:
        ok(word in str(e), f"{what} (refused: {str(e)[:70]})")
    else:
        ok(False, f"{what} (not refused)")


def tree_hash(d):
    h = hashlib.sha256()
    for root, _, files in sorted(os.walk(d)):
        for f in sorted(files):
            p = os.path.join(root, f)
            h.update(os.path.relpath(p, d).encode() + open(p, "rb").read())
    return h.hexdigest()


def their_project(dst):
    """The example board's KiCad project alone, as someone would hand it over."""
    os.makedirs(dst)
    for f in glob.glob(os.path.join(DEMO, "demo5v*.kicad_sch")) + [os.path.join(DEMO, x) for x in (
            "demo5v.kicad_pro", "demo5v.kicad_pcb", "demo5v.kicad_dru", "demo5v.kicad_sym", "fp-lib-table",
            "sym-lib-table")]:
        shutil.copy2(f, dst)
    shutil.copytree(os.path.join(DEMO, "demo5v.pretty"), os.path.join(dst, "demo5v.pretty"))
    return dst


def load(board):
    """import_board bound to a scratch board folder."""
    os.environ["PCB_PROJECT"] = board
    import import_board
    return importlib.reload(import_board)


def test_names(IB):
    m = IB.net_map({"/SDA": [], "/sub/SDA": [], "GND": [], "Net-(R1-Pad2)": [], "unconnected-(U1-Pad3)": [],
                    "/Sda": [], "/a b{slash}c": []})
    ok(m["/SDA"] == "SDA" and m["/sub/SDA"] == "sub_SDA" and m["GND"] == "GND", "names: local and sheet nets lose their slashes")
    ok(m["Net-(R1-Pad2)"] == "N_R1-Pad2" and m["unconnected-(U1-Pad3)"] is None, "names: unnamed nets, and no net for an open pin")
    ok(len({v.lower() for v in m.values() if v}) == len([v for v in m.values() if v]), "names: unique whatever the case")
    ok(m["/a b{slash}c"] == "a_b_c", "names: only pipeline characters")
    ok(IB.field({"LCSC Part #": "C123", "Mfr. Part #": " X1 "}, IB.LCSC_KEYS) == "C123" and
       IB.field({"MPN": "~", "Manufacturer Part Number": "ABC"}, IB.MPN_KEYS) == "ABC", "names: order-code field aliases")


def test_copy(IB, tmp):
    bad = os.path.join(tmp, "bad.zip")
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../outside.txt", "x")
    refuses(lambda: IB.unzip(bad, os.path.join(tmp, "unz")), "outside", "copy: a zip member that leaves the folder")
    d = os.path.join(tmp, "walk")
    os.makedirs(os.path.join(d, "p-backups"))
    for f in ("a.kicad_pcb", "~a.kicad_pcb.lck", "fp-info-cache", "p-backups/x.zip"):
        open(os.path.join(d, f), "w").write("x")
    ok(IB.walk(d) == ["a.kicad_pcb"], "copy: backups, lock files and caches are not part of a project")
    refuses(lambda: IB.find_project(d), "no KiCad 6", "copy: a folder with no project")


def test_recommend(IB):
    def rv(**kw):
        base = dict(netlist_failed=False, versions={}, circuit=dict(parts=40, unannotated=[], no_footprint=[],
                    with_lcsc=40, erc=dict(errors=0)),
                    board=dict(outline=dict(closed=True), placed_inside=40, footprints=40,
                               parity=dict(missing=[], pad_mismatch=[], board_only=[]),
                               copper=dict(tracks=200, arcs=0, vias=30, zones=2), ratsnest=dict(routed=0.6)),
                    house_drc=dict(by_gate=dict(A=0, B=0, open=20, silk=0, parity=0)))
        for k, v in kw.items():
            cur = base
            *path, last = k.split("__")
            for q in path:
                cur = cur[q]
            cur[last] = v
        return base
    ok(IB.recommend(rv())[0] == "copper", "recommend: a clean half-routed board keeps its copper")
    ok(IB.recommend(rv(circuit__unannotated=["R?"]))[0] == "redraw", "recommend: parts with no reference number: redraw")
    ok(IB.recommend(rv(board__parity__pad_mismatch=["U1.3: schematic A, board B"]))[0] == "circuit",
       "recommend: schematic and board apart: the circuit only")
    lv, why, block = IB.recommend(rv(house_drc__by_gate=dict(A=20, B=0, open=20, silk=0, parity=0)))
    ok(lv == "placement" and "move" in block["copper"], "recommend: a placement the house rules refuse loses its copper")
    ok(IB.recommend(rv(house_drc__by_gate=dict(A=0, B=120, open=0, silk=0, parity=0)))[0] == "placement",
       "recommend: copper that mostly fails the house rules is routed again")
    lv, why, _ = IB.recommend(rv(house_drc__by_gate=dict(A=0, B=3, open=0, silk=0, parity=0), circuit__with_lcsc=0))
    ok(lv == "copper" and any("gate B" in w for w in why) and any("stock" in w for w in why),
       "recommend: a few copper errors and no order codes are named as what the gates will stop on")
    ok(IB.recommend(rv(board=None))[0] == "circuit", "recommend: a schematic with no board")


def test_refs():
    import design_lib as DL
    saved = (dict(DL.PARTS), dict(DL.ROLE), {k: list(v) for k, v in DL.GROUPS.items()}, dict(DL._cnt))
    DL.PARTS.clear(); DL.ROLE.clear(); DL.GROUPS.clear(); DL._cnt.clear()
    try:
        a = DL.add("R", "r7", "Device:R", "1k", DL.R0402, {"1": "A", "2": "B"}, ref="R7")
        b = DL.R("r_next", "1k", "A", "B")
        c = DL.add("R", "r3", "Device:R", "1k", DL.R0402, {"1": "A", "2": "B"}, ref="R3")
        ok((a, b, c) == ("R7", "R8", "R3"), "refs: a kept reference, the next part numbered after the highest, a gap filled by name")
        try:
            DL.add("R", "r_dup", "Device:R", "1k", DL.R0402, {"1": "A", "2": "B"}, ref="R7")
            ok(False, "refs: a reference used twice is refused")
        except AssertionError:
            ok(True, "refs: a reference used twice is refused")
    finally:
        DL.PARTS.clear(); DL.PARTS.update(saved[0]); DL.ROLE.clear(); DL.ROLE.update(saved[1])
        DL.GROUPS.clear(); DL.GROUPS.update(saved[2]); DL._cnt.clear(); DL._cnt.update(saved[3])


def test_board(tmp):
    """Review, apply and copper on the stand-in project."""
    import pcbnew
    theirs = their_project(os.path.join(tmp, "theirs"))
    before = tree_hash(theirs)
    board = os.path.join(tmp, "repo", "hardware", "tb")
    sys.path.insert(0, PIPE)
    import new_board
    new_board.main([board, "--begun-elsewhere"])
    ok("BEGUN_ELSEWHERE = True" in open(os.path.join(board, "board.py")).read(), "new_board --begun-elsewhere marks the board")
    r = subprocess.run([sys.executable, os.path.join(PIPE, "pcb.py"), board, "next"], capture_output=True, text=True,
                       env=dict(os.environ, PCB_PROJECT=""))
    ok("gate-s" in r.stdout or "SCOPE" in r.stdout, "next: the scope comes first on a board begun elsewhere")
    IB = load(board)
    refuses(lambda: IB.take_copy(os.path.join(board, "scripts")), "inside", "copy: a path inside the board folder")
    IB.review(theirs, render=False)
    rv = json.load(open(os.path.join(board, "import", "review.json")))
    ok(tree_hash(theirs) == before, "review: the folder given is byte for byte as it was")
    ok(not os.path.exists(os.path.join(board, "import", "work")), "review: the scratch copy is removed")
    ok(rv["circuit"]["parts"] == 151 and rv["board"]["footprints"] == 154 and not rv["board"]["parity"]["pad_mismatch"],
       f"review: 151 parts, 154 footprints, schematic and board agree (got {rv['circuit']['parts']}, {rv['board']['footprints']})")
    ok(rv["board"]["ratsnest"]["routed"] == 1.0 and rv["level"] == "copper",
       f"review: a routed board is recommended at copper (routed {rv['board']['ratsnest']['routed']}, {rv['level']})")
    ok(rv["house_drc"]["by_gate"]["A"] == 0 and rv["house_drc"]["by_gate"]["B"] == 0, "review: the example passes the house rules")
    ok(not os.path.exists(os.path.join(board, "scripts", "design.py")) or
       IB.MARK not in open(os.path.join(board, "scripts", "design.py")).read(), "review: no source file is written")
    r = subprocess.run([sys.executable, os.path.join(PIPE, "pcb.py"), board, "next"], capture_output=True, text=True,
                       env=dict(os.environ, PCB_PROJECT=""))
    ok("gate-s" in r.stdout, "next: still the scope while gate S is not approved")
    other = their_project(os.path.join(tmp, "theirs2"))
    open(os.path.join(other, "extra.txt"), "w").write("x")
    refuses(lambda: IB.take_copy(other), "different upload", "copy: a second, different upload")
    # ---- apply
    IB.apply("copper")
    src = os.path.join(board, "scripts")
    out = subprocess.run([sys.executable, "-c", "import json, design as D; print(json.dumps({r: p['pins'] for r, p in D.PARTS.items()}))"],
                         capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=os.pathsep.join([src, HERE])))
    ok(out.returncode == 0, "apply: scripts/design.py loads" + (": " + out.stderr[-200:] if out.returncode else ""))
    parts = json.loads(out.stdout) if out.returncode == 0 else {}
    comps, nets = IB.read_netlist(os.path.join(board, "import", "their.net"))
    nmap = IB.net_map(nets)
    ok(set(comps) == set(parts) and len(parts) == 151, f"apply: every part keeps its own reference ({len(parts)}; missing {sorted(set(comps) - set(parts))[:5]})")
    pairs = {(nmap[raw], parts.get(r, {}).get(p)) for r, c in comps.items() for p, raw in c["pins"].items()}
    ok(len({a for a, _ in pairs}) == len(pairs) == len({b for _, b in pairs}),
       f"apply: every pin on the net their schematic had it on, one net here for each of theirs ({len(pairs)} nets)")
    place = {}
    exec(compile(open(os.path.join(src, "placement.py")).read().split("def ORDER")[0], "placement", "exec"), place)
    ok(len(place["PLACE"]) == 154 and place["COPPER_LAYERS"] == 4 and (place["W"], place["H"]) == (70.0, 45.0),
       "apply: every placed part is a PLACE row, on their outline and layer count")
    bt = open(os.path.join(board, "board.py")).read()
    ok("IMPORTED_COPPER = True" in bt and "FANOUT_AT_PLACEMENT = False" in bt, "apply: board.py says gate B starts from their copper")
    IB.apply("placement")
    bt = open(os.path.join(board, "board.py")).read()
    ok("IMPORTED_COPPER" not in bt and bt.count("# ---- end imported") == 1, "apply: a second apply replaces the first's settings")
    IB.apply("copper")
    os.makedirs(os.path.join(board, "gateP"))
    open(os.path.join(board, "gateP", "gateP.sha256"), "w").write("approval x\n")
    refuses(lambda: IB.apply("circuit"), "gateP/ is built", "apply: refused once gate P is built")
    shutil.rmtree(os.path.join(board, "gateP"))
    # ---- copper: their copper onto the example's own bare placement (the same parts and pads, no tracks)
    live = os.path.join(board, "tb.kicad_pcb")
    shutil.copyfile(os.path.join(DEMO, "gateA", "demo5v_placement.kicad_pcb"), live)
    tb = pcbnew.LoadBoard(os.path.join(theirs, "demo5v.kicad_pcb"))
    n_tr = sum(1 for t in tb.GetTracks() if t.GetClass() != "PCB_VIA")
    n_via = sum(1 for t in tb.GetTracks() if t.GetClass() == "PCB_VIA")
    n_z = sum(1 for z in tb.Zones() if not z.GetIsRuleArea())
    IB.copper(os.path.join(tmp, "copper.json"))
    res = json.load(open(os.path.join(tmp, "copper.json")))
    c = res["carried"]
    ok(c["tracks"] + c["arcs"] == n_tr and c["vias"] == n_via and c["zones"] == n_z and not res["left_behind"],
       f"copper: every track, via and zone laid ({c['tracks'] + c['arcs']}/{n_tr}, {c['vias']}/{n_via}, {c['zones']}/{n_z}; {sorted(set(res['why'].values()))[:3]})")
    b = pcbnew.LoadBoard(live)
    b.BuildConnectivity()
    ok(b.GetConnectivity().GetUnconnectedCount(False) == 0, "copper: the board is as connected as theirs (nothing open)")
    ok(all(t.IsLocked() for t in b.GetTracks()), "copper: every carried item is locked")
    # a part moved since their placement: its nets' copper stays behind, the rest is laid
    shutil.copyfile(os.path.join(DEMO, "gateA", "demo5v_placement.kicad_pcb"), live)
    b = pcbnew.LoadBoard(live)
    fp = b.FindFootprintByReference("R1")
    moved_nets = {p.GetNetname() for p in fp.Pads() if p.GetNetname()}
    fp.Move(pcbnew.VECTOR2I(pcbnew.FromMM(1.0), 0))
    pcbnew.SaveBoard(live, b)
    IB.copper(os.path.join(tmp, "copper2.json"))
    res = json.load(open(os.path.join(tmp, "copper2.json")))
    ok(res["left_behind"] and all("moved" in w and "R1" in w for w in res["why"].values()) and
       sum(res["carried"].values()) < n_tr + n_via + n_z,
       f"copper: a moved part's nets keep no copper ({len(res['left_behind'])} nets left, R1 named; {len(moved_nets)} nets on R1)")


def main():
    tmp = tempfile.mkdtemp(prefix="import_test_")
    keep = os.environ.get("PCB_PROJECT")
    try:
        IB = load(os.path.join(tmp, "none"))
        test_names(IB)
        test_copy(IB, tmp)
        test_recommend(IB)
        test_refs()
        test_board(tmp)
    finally:
        if keep is not None:
            os.environ["PCB_PROJECT"] = keep
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"import_board tests: {'PASS' if not FAILS else 'FAIL'} ({len(FAILS)} failing)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
