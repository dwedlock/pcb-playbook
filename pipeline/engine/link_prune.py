"""Gate B: drop the power tracks a pour made redundant. power_patch and power_join lay their tracks before
power_pours and the link zones exist, so a pad that ends up inside its own net's pour keeps a patch running through that
pour beside the others: the owner's gate B review of cs_probe 184 x 86 (2026-11-02) found parallel tracks of PT_VD1,
PT_VD2, VSYS, VBUS_OWN inside one pour ("tracks can be simplified into one pour"). An unlocked track on L1 / the bottom
layer whose whole outline lies inside a filled zone of its own net on that layer carries nothing the pour does not, and
goes, as does one whose removal leaves KiCad's connectivity no worse (unneeded()); then a kicad-cli refill under the board's rules (the pour fills the room the track held: same net, full pad
connection). Locked copper (pre-links, trunks, via-array leads, gate A fan-out) is never touched; dangling.py later
takes off a stub a removal leaves. Run with KiCad's python after power_links zones (pcb.py gate B, step link_prune).
LINK_PRUNE=0 turns it off."""
import os
import subprocess
import sys
import tempfile

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import pcbnew                                                  # noqa: E402
from kio import load_board, save_board                         # noqa: E402
import netnames as NN                                          # noqa: E402
import power_stage as PS                                       # noqa: E402
import toolpaths                                               # noqa: E402

MM, TO = pcbnew.FromMM, pcbnew.ToMM
OUTER = (pcbnew.F_Cu, pcbnew.B_Cu)
SLACK_MM2 = 0.0005
SHORTCUT_MM = 6.0         # longest track dropped as a shortcut between two spots of one pour piece         # outline area allowed outside the fill (polygon approximation of the track's round ends)


def fills(b):
    out = {}
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        for lay in OUTER:
            if z.IsOnLayer(lay) and z.HasFilledPolysForLayer(lay):
                ps = out.setdefault((NN.bare(z.GetNetname()), lay), pcbnew.SHAPE_POLY_SET())
                ps.BooleanAdd(z.GetFilledPolysList(lay))
    return out


def redundant(b, fill):
    gone = []
    for t in b.GetTracks():
        if t.GetClass() != "PCB_TRACK" or t.IsLocked() or t.GetParentGroup() or t.GetLayer() not in OUTER:
            continue
        ps = fill.get((NN.bare(t.GetNetname()), t.GetLayer()))
        if ps is None:
            continue
        shape = pcbnew.SHAPE_POLY_SET()
        t.TransformShapeToPolygon(shape, t.GetLayer(), 0, MM(0.005), pcbnew.ERROR_INSIDE)
        shape.BooleanSubtract(ps)
        if TO(TO(shape.Area())) <= SLACK_MM2:
            gone.append(t)
            continue
        # both ends in one piece of the pour: the track only shortcuts copper that already joins its ends (a patch
        # that left the pour's edge on its way, cs_probe's VSYS leads round L1.2); the power gate measures the result
        a = next((k for k in range(ps.OutlineCount()) if ps.Contains(t.GetStart(), k)), None)
        if a is not None and ps.Contains(t.GetEnd(), a) and t.GetLength() <= MM(SHORTCUT_MM):
            gone.append(t)
    return gone


def unneeded(b, fill):
    """Greedy, by KiCad's connectivity on the fills as they are: an unlocked outer-layer track of a net with an outer
    fill goes when taking it off leaves no more unconnected items than before (its pads already reach the pour), so
    the parallel patches of a part's pins in a link zone go, with the leg that ran out of the pour to another via of
    the net (cs_probe Q3's drain pins to the PT_VD2 Kelvin via). A track that ends on a via stays (an island via's
    lead); dangling.py takes off the stub a removal leaves."""
    fl = {k for k in fill}
    vias = [v for v in b.GetTracks() if v.GetClass() == "PCB_VIA"]

    def on_via(t):
        return any(v.GetNetCode() == t.GetNetCode() and (v.HitTest(t.GetStart()) or v.HitTest(t.GetEnd())) for v in vias)
    b.BuildConnectivity()
    base = b.GetConnectivity().GetUnconnectedCount(True)
    gone = []
    for t in list(b.GetTracks()):
        if t.GetClass() != "PCB_TRACK" or t.IsLocked() or t.GetParentGroup() or \
                (NN.bare(t.GetNetname()), t.GetLayer()) not in fl or NN.bare(t.GetNetname()) == "GND" or on_via(t):
            continue
        b.Remove(t)
        b.BuildConnectivity()
        if b.GetConnectivity().GetUnconnectedCount(True) > base:
            b.Add(t)
        else:
            gone.append(t)
    return gone


def refill(path):
    rep = os.path.join(tempfile.mkdtemp(prefix="link_prune_"), "refill.json")
    r = subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--refill-zones", "--save-board", "--format", "json",
                        "-o", rep, path], capture_output=True, text=True)
    if r.returncode != 0 or "Saved board" not in r.stdout + r.stderr:
        raise SystemExit(f"link_prune: kicad-cli refill failed: {(r.stdout + r.stderr).strip()[-400:]}")


def main():
    if os.environ.get("LINK_PRUNE", "1") == "0":
        print("link prune: off (LINK_PRUNE=0)")
        return
    path = sys.argv[1] if len(sys.argv) > 1 else PS.DST
    b = load_board(path)
    fill = fills(b)
    gone = redundant(b, fill)
    for t in gone:
        b.Remove(t)
    gone += unneeded(b, fill)
    by = {}
    for t in gone:
        by[NN.bare(t.GetNetname())] = by.get(NN.bare(t.GetNetname()), 0) + 1
    save_board(path, b)
    if gone:
        refill(path)
        b = load_board(path)
        b.BuildConnectivity()
        print(f"link prune: {b.GetConnectivity().GetUnconnectedCount(True)} unconnected item(s) after the refill")
    print(f"link prune: {len(gone)} track(s) inside their own net's pour removed {dict(sorted(by.items()))}; saved {path}")


if __name__ == "__main__":
    main()
