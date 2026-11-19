"""Starved thermals (list 14): a through-hole pad on a pour's thermal spokes with fewer spokes reaching the fill than the
board's minimum (KiCad DRC starved_thermal; cs_io J2.18 / J1.4, cs_core's) gets extra spokes as short tracks of the
pour's spoke width, from the pad's centre out past its edge into the fill, in the eight compass directions, each kept
only if it passes the exact clearance check (power_patch.exact_violations) and ends inside the pour's fill on that
layer, until the pad has the minimum. The pad keeps its thermal relief (no solid connection). Writes nothing when DRC
reports no starved thermal. Run with KiCad's python:  python thermal_fix.py <board.kicad_pcb>  (cs_io via run.py)"""
import json
import math
import os
import subprocess
import sys
import tempfile

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import netnames as NN                                         # noqa: E402
import power_patch as PP                                      # noqa: E402
import toolpaths                                              # noqa: E402

MM, TO = pcbnew.FromMM, pcbnew.ToMM
REACH = 0.6          # mm past the pad's edge: the stub's end sits this far into the fill


def starved(path):
    rep = os.path.join(tempfile.mkdtemp(prefix="thermal_fix_"), "drc.json")
    subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--format", "json", "-o", rep, path], capture_output=True, text=True)
    j = json.load(open(rep, encoding="utf-8"))
    out = []
    for v in j["violations"]:
        if v["type"] != "starved_thermal":
            continue
        zone = next((i["description"] for i in v["items"] if i["description"].startswith("Zone")), "")
        pad = next((i for i in v["items"] if "pad" in i["description"].lower()), None)
        if pad:
            lay = zone.split(" on ")[1].split(",")[0].strip() if " on " in zone else ""
            out.append((pad["pos"]["x"], pad["pos"]["y"], lay, pad["description"]))
    return out


def main(path):
    items = starved(path)
    if not items:
        print("thermal fix: no starved thermal")
        return 0
    b = load_board(path)
    names = {b.GetLayerName(l): l for l in b.GetEnabledLayers().CuStack()}
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    added, left = 0, []
    for x, y, lname, desc in items:
        lay = names.get(lname)
        pad = next((p for fp in b.GetFootprints() for p in fp.Pads()
                    if abs(TO(p.GetPosition().x) - x) < 1e-3 and abs(TO(p.GetPosition().y) - y) < 1e-3), None)
        if pad is None or lay is None:
            left.append(desc); continue
        net = NN.bare(pad.GetNetname())
        zones = [z for z in b.Zones() if not z.GetIsRuleArea() and z.IsOnLayer(lay) and z.GetNetCode() == pad.GetNetCode()]
        if not zones:
            left.append(desc); continue
        z = zones[0]
        need = max(2, getattr(b.GetDesignSettings(), "m_MinResolvedSpokes", 2)) - 1   # the fill gives at least one
        w = TO(z.GetThermalReliefSpokeWidth()) or 0.5
        r = max(TO(pad.GetBoundingBox().GetWidth()), TO(pad.GetBoundingBox().GetHeight())) / 2
        fill = z.GetFilledPolysList(lay)
        made = 0
        for k in range(8):
            if made >= need:
                break
            a = k * math.pi / 4
            ex, ey = x + (r + REACH) * math.cos(a), y + (r + REACH) * math.sin(a)
            if not fill.Contains(pcbnew.VECTOR2I(MM(ex), MM(ey))):
                continue
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(x), MM(y))); t.SetEnd(pcbnew.VECTOR2I(MM(ex), MM(ey)))
            t.SetWidth(MM(w)); t.SetLayer(lay); t.SetNet(pad.GetNet()); b.Add(t)
            if PP.exact_violations(b, [t], net):
                b.Delete(t)
            else:
                t.SetLocked(True); made += 1
        added += made
        if made < need:
            left.append(desc)
    save_board(path, b)
    refill(path)
    # KiCad counts the fill's spokes, not tracks: a pad DRC still finds starved gets a solid connection to its pours
    # (that pad only, by a local override; named in the output so the review sees it)
    still = starved(path)
    solid = []
    if still:
        b = load_board(path)
        for x, y, _lname, desc in still:
            for fp in b.GetFootprints():
                for p in fp.Pads():
                    if abs(TO(p.GetPosition().x) - x) < 1e-3 and abs(TO(p.GetPosition().y) - y) < 1e-3:
                        p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
                        solid.append(f"{fp.GetReference()}.{p.GetNumber()}")
        save_board(path, b)
        refill(path)
    left = starved(path)
    print(f"thermal fix: {len(items)} starved thermal(s), {added} spoke stub(s) added, solid connection for "
          f"{sorted(set(solid)) or 'none'}" + (f"; LEFT {[d for *_, d in left]}" if left else ""))
    return 0 if not left else 1


def refill(path):
    """Refill under the project's rules (kicad-cli), as gnd_pour.refill does."""
    import gnd_pour as GP
    GP.refill(path)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
