"""Tests for power_arrays.py (cs_probe 2026-11-15, gate B 50411cd2: USB-C OUT's A4/B9 array was laid with three vias
and frozen with two, and no check said so), on a synthetic board (KiCad's python; pcb.py test runs it):
  1. an array with every recorded via on the board is not short;
  2. an array whose recorded via was taken off is short, and the row names the spot;
  3. an array the arrays step never filled (the record holds fewer vias than board.py asks) is short;
  4. a recorded spot that now holds another net's via counts as taken off;
  5. an array with no entry in the record at all is short (0 placed);
  6. the gate B record's "report" check refuses a report that lists a short array, passes one that lists none, and
     passes a report with no such section (a package frozen before this check).
    python test_power_arrays.py"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FAILS = []
pcbnew = PA = MM = None


def setup():
    global pcbnew, PA, MM
    sys.path.insert(0, HERE)
    import pcbnew as _pcbnew
    import power_arrays as _PA
    pcbnew, PA = _pcbnew, _PA
    MM = pcbnew.FromMM


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def via(b, x, y, netname):
    if b.FindNet(netname) is None:
        b.Add(pcbnew.NETINFO_ITEM(b, netname))
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    v.SetWidth(MM(0.8))
    v.SetDrill(MM(0.4))
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetNet(b.FindNet(netname))
    b.Add(v)
    return [MM(x), MM(y)]


def test_short(tmp):
    b = pcbnew.NewBoard(os.path.join(tmp, "pa.kicad_pcb"))
    arrays = {"whole": ("VOUT", ("j", "A9"), 3, 3.5, "W", (0.8, 0.4)),
              "lost": ("/VOUT", ("j", "A4"), 3, 3.5, "W", (0.8, 0.4)),       # a raw net name in board.py: bare on both sides
              "never": ("VIN", (10.0, 10.0), 3, 1.5, None),
              "taken": ("VIN", (20.0, 10.0), 2, 1.5, None),
              "absent": ("GND", (30.0, 10.0), 1, 1.5, None)}
    rec = {"whole": [via(b, 1, 1, "VOUT"), via(b, 2, 1, "VOUT"), via(b, 3, 1, "VOUT")],
           "lost": [via(b, 1, 5, "VOUT"), via(b, 2, 5, "VOUT"), [MM(3.005), MM(5.4)]],     # the third laid, then taken off
           "never": [via(b, 10, 10, "VIN"), via(b, 11, 10, "VIN")],
           "taken": [via(b, 20, 10, "VIN"), via(b, 21, 10, "GND")]}                        # another net's via on the spot
    path = os.path.join(tmp, "power_links.json")
    json.dump(rec, open(path, "w"))
    rows = {r["array"]: r for r in PA.short(b, arrays, PA.load_record(path))}
    check("whole" not in rows, "an array with all its recorded vias on the board is not short")
    r = rows.get("lost", {})
    check(r.get("on_board") == 2 and r.get("placed") == 3 and r.get("gone") == [[3.005, 5.4]],
          f"a recorded via taken off: 2 of 3 on the board, the spot named ({r.get('gone')})")
    r = rows.get("never", {})
    check(r.get("on_board") == 2 and r.get("placed") == 2 and r.get("asked") == 3 and r.get("gone") == [],
          "an array the arrays step never filled: 2 placed of 3 asked")
    r = rows.get("taken", {})
    check(r.get("on_board") == 1 and r.get("gone") == [[21.0, 10.0]], "another net's via on a recorded spot counts as gone")
    r = rows.get("absent", {})
    check(r.get("placed") == 0 and r.get("on_board") == 0, "an array with no entry in the record is short")
    check(set(rows) == {"lost", "never", "taken", "absent"}, f"four short arrays of five ({sorted(rows)})")
    line = PA.summary(list(rows.values()), arrays)
    check("4 of 5" in line and "lost (VOUT) 2 of 3" in line, f"the summary names them ({line[:70]}...)")
    check(PA.summary([], {"whole": arrays["whole"]}) == "1 power via arrays, 3 vias asked: every one is on the board",
          "the summary of a whole set")
    check(PA.load_record(os.path.join(tmp, "none.json")) == {}, "a missing record reads as empty")
    return list(rows.values())


def test_record(tmp, rows):
    import gate_b_record as GR
    h = "ab" * 32
    for f in ("gate_b_report.json", "routing_room.json"):
        json.dump({"approval_sha256": h}, open(os.path.join(tmp, f), "w"))
    ok, why = GR.check_one("report", tmp, "unused.kicad_pcb", h, board="x")
    check(ok and "arrays" not in why, "a report with no power_arrays section passes as before")
    json.dump({"approval_sha256": h, "power_arrays": dict(arrays=5, asked=12, short=[])},
              open(os.path.join(tmp, "gate_b_report.json"), "w"))
    ok, why = GR.check_one("report", tmp, "unused.kicad_pcb", h, board="x")
    check(ok and "5 power via arrays whole (12 vias)" in why, f"a report with no short array passes ({why[-40:]})")
    json.dump({"approval_sha256": h, "power_arrays": dict(arrays=5, asked=12, short=rows)},
              open(os.path.join(tmp, "gate_b_report.json"), "w"))
    ok, why = GR.check_one("report", tmp, "unused.kicad_pcb", h, board="x")
    check(not ok and "lost 2 of 3" in why, f"a report with a short array is refused ({why[:60]}...)")


if __name__ == "__main__":
    setup()
    t = tempfile.mkdtemp(prefix="power_arrays_test_")
    test_record(t, test_short(t))
    print(f"{'PASS' if not FAILS else f'{len(FAILS)} FAILED'}: test_power_arrays")
    sys.exit(1 if FAILS else 0)
