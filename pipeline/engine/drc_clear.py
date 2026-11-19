"""Routing stage: the routing stage's own tracks and vias that break a copper rule KiCad's check asks and Freerouting
does not know, taken out so route_finish lays those links again (gate B's approved copper is never touched):
  - hole clearance: Freerouting keeps a class's clearance from a via's pad, not the board's hole clearance from its drill
    (cs_probe 2026-10-17: FinePitch 0.1 mm beside its 0.45/0.2 mm vias = 0.225 mm to the hole, 0.25 asked; CC_GDO2 past
    CC_CS_N's vias, 4 errors);
  - clearance / hole to hole / shorting items: route_fr widens Freerouting's necked-down tracks to the board minimum
    after the import, which can bring them under the class clearance at a fine-pitch pin (I2C_SDA at U2.13).
Routing-stage copper = not in the frozen gate B copy (by geometry). Run with KiCad's python:
  python drc_clear.py [board.kicad_pcb]"""
import collections
import json
import os
import subprocess
import sys
import tempfile

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import board_cfg as BC                                        # noqa: E402
import netnames as NN                                         # noqa: E402
import power_stage as PS                                      # noqa: E402
import toolpaths                                              # noqa: E402

TYPES = ("hole_clearance", "clearance", "hole_to_hole", "shorting_items", "tracks_crossing")


def key(t):
    if t.GetClass() == "PCB_VIA":
        return ("v", t.GetPosition().x, t.GetPosition().y, t.GetNetname())
    return ("t", t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetLayer(), t.GetNetname())


def main(path):
    rep = os.path.join(tempfile.mkdtemp(prefix="drc_clear_"), "drc.json")
    subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--format", "json", "--severity-error", "-o", rep, path],
                   capture_output=True, text=True)
    # an error against a zone is left alone: the zones are refilled later in the stage (gnd_pour), and a stale fill is
    # not the track's fault
    errs = [v for v in json.load(open(rep, encoding="utf-8"))["violations"]
            if v["severity"] == "error" and v["type"] in TYPES
            and not any(it["description"].startswith("Zone") for it in v["items"])]
    b = load_board(path)
    gb = os.path.join(PS.PRJ, "gateB", f"{BC.NAME}_power.kicad_pcb")
    approved = {key(t) for t in load_board(gb).GetTracks()}
    by_uuid = {t.m_Uuid.AsString(): t for t in b.GetTracks() if key(t) not in approved}
    gone = collections.Counter()
    seen = set()
    for v in errs:
        for it in v["items"]:
            t = by_uuid.get(it.get("uuid"))
            if t is None or it["uuid"] in seen:
                continue
            seen.add(it["uuid"])
            gone[(NN.bare(t.GetNetname()), v["type"])] += 1
            b.Delete(t)
    save_board(path, b)
    left = len(errs) - sum(1 for v in errs if any(it.get("uuid") in seen for it in v["items"]))
    print(f"drc clear: {len(errs)} copper error(s); removed {sum(gone.values())} routing-stage item(s) "
          + (", ".join(f"{n} {c} ({w})" for (n, w), c in sorted(gone.items())) if gone else "")
          + f"; {left} error(s) on approved copper only")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else PS.DST)
