"""Tests for gates_spfr.py (gates S, P, F, R) on a made-up board folder in a scratch git repository (no KiCad needed):
the parts hash ignores order codes and catches a value change, the floorplan check catches a connector moved to
another edge or past the tolerance, approvals are refused on a placeholder, an uncommitted copy, a missing schematic
review or a stale gate under them, and a re-approved scope supersedes the gates built on it.
    python test_gates_spfr.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

NET = """(export (version "E")
 (components
  (comp (ref "U1") (value "AMS1117-3.3") (footprint "Package_TO_SOT_SMD:SOT-223-3_TabPin2")
   (property (name "MPN") (value "AMS1117-3.3")) (property (name "LCSC") (value "C6186")))
  (comp (ref "J1") (value "USB-C") (footprint "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12")
   (property (name "MPN") (value "TYPE-C-31-M-12")) (property (name "LCSC") (value "C165948")))
  (comp (ref "R1") (value "%s") (footprint "Resistor_SMD:R_0402_1005Metric")
   (property (name "MPN") (value "%s")) (property (name "LCSC") (value "C25744"))))
 (nets
  (net (code "1") (name "VBUS") (class "Power") (node (ref "J1") (pin "A4")) (node (ref "U1") (pin "3")))
  (net (code "2") (name "GND") (class "Power") (node (ref "J1") (pin "A1")) (node (ref "U1") (pin "1"))
   (node (ref "R1") (pin "2")))
  (net (code "3") (name "/LED") (node (ref "R1") (pin "1")) (node (ref "U1") (pin "2")))))
"""

PRO = {"meta": {"filename": "tb.kicad_pro"}, "net_settings": {"classes": [
    {"name": "Default", "clearance": 0.13, "track_width": 0.15, "via_diameter": 0.35, "via_drill": 0.2, "pcb_color": "x"},
    {"name": "Power", "clearance": 0.2, "track_width": 0.5, "via_diameter": 0.6, "via_drill": 0.3}]}}


def pcb(j1=(2.0, 10.0), j1_layer="F.Cu"):
    return f"""(kicad_pcb (version 20250000) (generator "pcbnew")
 (gr_rect (start 0 0) (end 30 22) (layer "Edge.Cuts") (uuid "a"))
 (footprint "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12" (layer "{j1_layer}") (at {j1[0]} {j1[1]} 90)
  (property "Reference" "J1") (property "Value" "USB-C")
  (fp_rect (start -4 -4) (end 4 4) (layer "F.CrtYd")))
 (footprint "Package_TO_SOT_SMD:SOT-223-3_TabPin2" (layer "F.Cu") (at 15 11)
  (property "Reference" "U1") (property "Value" "AMS1117-3.3")
  (fp_rect (start -4 -2) (end 4 2) (layer "F.CrtYd")))
 (footprint "Resistor_SMD:R_0402_1005Metric" (layer "F.Cu") (at 20 11)
  (property "Reference" "R1") (property "Value" "1k"))
 (footprint "MountingHole:MountingHole_2.2mm" (layer "F.Cu") (at 27 19) (property "Reference" "H1")
  (property "Value" "M2")))
"""


def outer():
    tmp = tempfile.mkdtemp(prefix="test_gates_spfr_")
    try:
        repo = os.path.join(tmp, "repo")
        bd = os.path.join(repo, "tb")
        os.makedirs(os.path.join(repo, "docs"))
        os.makedirs(bd)
        open(os.path.join(repo, "docs", "DECISIONS.md"), "w").write("| Date | Decision | By |\n|---|---|---|\n")
        open(os.path.join(bd, "board.py"), "w").write('NAME = "tb"\nOUTLINE = "30 x 22"\nGATES = "SPFABR"\nOWNER = "Owner"\n')
        open(os.path.join(bd, "SCOPE_tb.md"), "w").write("# tb scope\n\n## Must-haves\n1. A test board: yes\n\n"
                                                          "## Market review\n| a | b |\n| - | - |\n| x | y |\n\n"
                                                          "## Open questions\n-\n")
        open(os.path.join(bd, "tb.net"), "w").write(NET % ("1k", "0402WGF1001TCE"))
        json.dump(PRO, open(os.path.join(bd, "tb.kicad_pro"), "w"))
        open(os.path.join(bd, "tb.kicad_pcb"), "w").write(pcb())
        subprocess.run(["git", "-C", repo, "init", "-q"], check=True)
        env = dict(os.environ, PCB_PROJECT=bd, PCB_LIB="tb", TEST_GATES_INNER=repo, PYTHONPATH=HERE)
        r = subprocess.run([sys.executable, os.path.abspath(__file__)], env=env, capture_output=True, text=True)
        sys.stdout.write(r.stdout)
        sys.stdout.write(r.stderr[-3000:])
        return r.returncode
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def inner(repo):
    sys.path.insert(0, HERE)
    import gates_spfr as G

    fails = []

    def check(cond, what):
        print(("ok   " if cond else "FAIL ") + what)
        if not cond:
            fails.append(what)

    def refused(fn, *a, has=""):
        try:
            fn(*a)
        except SystemExit as e:
            return has in str(e)
        return False

    def commit(msg):
        subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
        subprocess.run(["git", "-C", repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", msg], check=True)

    bd = G.ME.prj
    net, pro = os.path.join(bd, "tb.net"), os.path.join(bd, "tb.kicad_pro")

    # ---- parts hash
    d = G.parts_data(net, pro)
    check(set(d["components"]) == {"U1", "J1", "R1"} and d["nets"]["VBUS"]["cls"] == "Power", "parts_data reads parts and classes")
    check(all("pcb_color" not in c for c in d["classes"]), "colours are not part of the approved classes")
    open(net, "w").write(NET % ("1k", "OTHER-MPN"))
    check(G.parts_core(G.parts_data(net, pro)) == G.parts_core(d), "an order-code (MPN) change keeps the parts hash")
    open(net, "w").write(NET % ("2k2", "0402WGF1001TCE"))
    diff = G.parts_core(G.parts_data(net, pro)) != G.parts_core(d)
    check(diff, "a value change changes the parts hash")
    open(net, "w").write(NET % ("1k", "0402WGF1001TCE"))

    # ---- floorplan data
    f = G.floorplan_data(pcb())
    j1 = f["connectors"][0]
    check(f["size"] == [30.0, 22.0] and j1["ref"] == "J1" and j1["edge"] == "L", "floorplan: outline 30 x 22, J1 on the left edge")
    check([h["ref"] for h in f["holes"]] == ["H1"] and f["courtyard_use"]["F"] > 0.1, "floorplan: holes and courtyard use")

    # ---- gate S
    check(refused(G.freeze, "P", has="gate S"), "gate P freeze refused before gate S is approved")
    hs = G.freeze("S")
    check(refused(G.approve, "S", hs, "tb gate S approved", has="no commit holds"), "approval refused before the copy is committed")
    commit("s")
    check(refused(G.approve, "S", hs, "<your words>", has="placeholder"), "approval refused on placeholder words")
    check(refused(G.approve, "S", "ab" * 32, "tb gate S approved", has="not the quoted"), "approval refused on another hash")
    G.approve("S", hs, "tb gate S approved " + hs[:8])
    check(G.current("S") == hs, "gate S approved and current")

    # ---- gate P
    hp = G.freeze("P")
    commit("p")
    check(refused(G.approve, "P", hp, "tb gate P approved", has="SCHEMATIC_REVIEW"), "gate P refused without the schematic review")
    open(os.path.join(bd, "gateP", "SCHEMATIC_REVIEW.md"), "w").write(f"# review of {hp[:8]}\nno findings\n")
    commit("review")
    G.approve("P", hp, "tb gate P approved " + hp[:8])
    check(G.current("P") == hp, "gate P approved and current")
    open(net, "w").write(NET % ("2k2", "0402WGF1001TCE"))
    m = G.match_parts(G.parts_data(net, pro))
    check(any("R1" in x and "2k2" in x for x in m), "gate A match names the changed value: " + "; ".join(m))
    check(refused(G.freeze, "P", has="REOPEN_GATE_P"), "a changed parts list cannot replace the approved copy silently")
    open(net, "w").write(NET % ("1k", "0402WGF1001TCE"))
    # a via's size is a layout rule gate A shows (the owner 2026-11-27): alone it leaves gate P standing; a clearance does not
    keep = open(pro, encoding="utf-8").read()
    j = json.loads(keep)
    for c in j["net_settings"]["classes"]:
        c["via_diameter"], c["via_drill"] = 0.45, 0.3
    open(pro, "w", encoding="utf-8").write(json.dumps(j))
    check(G.match_parts(G.parts_data(net, pro)) == [], "a via size alone is not a gate P change")
    j["net_settings"]["classes"][0]["clearance"] = 0.3
    open(pro, "w", encoding="utf-8").write(json.dumps(j))
    check(G.match_parts(G.parts_data(net, pro)) == ["net-class rules changed"], "a class clearance still is")
    open(pro, "w", encoding="utf-8").write(keep)

    # ---- floorplan
    hf = G.freeze("F")
    commit("f")
    G.approve("F", hf, "Floorplan OK (tap)")
    check(G.match_floorplan(pcb()) == [], "the same board matches the floorplan")
    check(G.match_floorplan(pcb(j1=(2.0, 11.5))) == [], "a connector moved within the tolerance still matches")
    check(any("moved" in x for x in G.match_floorplan(pcb(j1=(2.0, 16.0)))), "a connector moved past the tolerance fails")
    check(any("edge" in x for x in G.match_floorplan(pcb(j1=(27.0, 10.0)))), "a connector moved to another edge fails")
    check(any("bottom" in x or "B side" in x for x in G.match_floorplan(pcb(j1_layer="B.Cu"))), "a connector moved to the bottom fails")
    gate_a = os.path.join(bd, "gateA", "tb_placement.kicad_pcb")
    os.makedirs(os.path.dirname(gate_a), exist_ok=True)
    open(gate_a, "w").write(pcb())
    G.before_a(gate_a)
    check(True, "before_a passes on a gate A copy that carries the approved parts and floorplan")
    open(gate_a, "w").write(pcb().replace('"Value" "1k"', '"Value" "4k7"'))
    check(refused(G.before_a, gate_a, has="R1"), "before_a refuses a gate A copy with another value")

    # ---- a re-approved scope supersedes P and F
    open(os.path.join(bd, "SCOPE_tb.md"), "a").write("\n## Priorities\ncost\n")
    check(refused(G.freeze, "S", has="REOPEN_GATE_S"), "a changed scope needs REOPEN_GATE_S")
    os.environ["REOPEN_GATE_S"] = "1"
    hs2 = G.freeze("S")
    commit("s2")
    check(G.current("P", quiet=True) is None, "a re-opened scope (frozen, not yet approved) stops gate P standing")
    G.approve("S", hs2, "tb gate S approved " + hs2[:8])
    st = {a["gate"]: a["status"] for a in json.load(open(os.path.join(bd, "APPROVALS.json")))["approvals"]
          if a["status"] != "approved" or a["gate"] == "S"}
    check(st.get("P", "").startswith("superseded") and st.get("F", "").startswith("superseded"),
          "re-approving S supersedes P and F")
    check(refused(G.current, "P", has="not approved"), "gate P is no longer current")
    rows = open(os.path.join(repo, "docs", "DECISIONS.md")).read().count("| Gate ")
    check(rows == 4, f"one decisions row per approval ({rows})")

    # ---- the sheet reads a listed or ranged key per part (cs_satpower 2026-11-08: 39 blank notes before)
    by = G._by_ref({"U1, Q1, Q2": "a", "U15-U17, D3": "b", "U16": "own", "OUT1_GND, OUT2_GND": "g"})
    check(by == {"U1": "a", "Q1": "a", "Q2": "a", "U15": "b", "U16": "own", "U17": "b", "D3": "b",
                 "OUT1_GND": "g", "OUT2_GND": "g"}, f"_by_ref expands lists and ranges, own keys win ({by})")
    print(f"test_gates_spfr: {'PASS' if not fails else str(len(fails)) + ' FAIL'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(inner(os.environ["TEST_GATES_INNER"]) if os.environ.get("TEST_GATES_INNER") else outer())
