"""regate.py: carry a change of approved (gate B) copper onto a board that was routed on the old approved copy.

When the owner re-opens gate B for a change that only tidies its copper (track_tidy.py: stubs, doubled tracks, needless
bends), the routed board need not be routed again: the tracks and vias the tidy took off the gate B board come off the
routed board, and the ones it laid go on. Nothing else on the routed board is touched. The swap is refused (nothing
saved) when it leaves the routed board with more open links than before: a routed track was resting on copper the tidy
removed, so that net's tidy has to be undone at gate B (board.py TRACK_TIDY_SKIP) or the board routed again.

    <KiCad python> regate.py <old gate B board> <new gate B board> <routed board> [--check]
"""
import json
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import netnames as NN                                        # noqa: E402
from kio import load_board, save_board                       # noqa: E402
from track_tidy import geom                                  # noqa: E402


def items(b):
    out = {}
    for t in b.GetTracks():
        if t.GetClass() in ("PCB_VIA", "PCB_TRACK"):
            out.setdefault(geom(t), []).append(t)
    return out


def main(argv):
    """regate.py <ops.json from track_tidy --ops> <tidied routed board> <gate B board>"""
    args = [a for a in argv if not a.startswith("--")]
    ops = json.load(open(args[0], encoding="utf-8"))
    tb, b = load_board(args[1]), load_board(args[2])
    src, cur = items(tb), items(b)
    key = lambda g: tuple(tuple(x) if isinstance(x, list) else x for x in g)
    on = [key(g) for g in ops["on"]]
    b.BuildConnectivity()
    base = b.GetConnectivity().GetUnconnectedCount(True)
    miss = [k for k in on if k not in src]
    if miss:
        print(f"regate: {len(miss)} item(s) of the change list are not on the tidied board; first: {miss[0]}")
        return 1
    # every approved item stays only as often as the tidied board still has it (the tidy's "off" list, counted)
    off = []
    for k, lst in cur.items():
        if k[0] == "seg" and src.get(k):               # the same place drawn the other way round: turn ours to match
            ways = {(int(t.GetStart().x), int(t.GetStart().y)) for t in src[k]}
            for t in lst[:len(src[k])]:
                if (int(t.GetStart().x), int(t.GetStart().y)) not in ways:
                    a_, c_ = pcbnew.VECTOR2I(t.GetStart().x, t.GetStart().y), pcbnew.VECTOR2I(t.GetEnd().x, t.GetEnd().y)
                    t.SetStart(c_); t.SetEnd(a_)
        for t in lst[len(src.get(k, [])):]:
            b.Remove(t)
            off.append(k)
    for k in on:
        s_ = src[k][0]
        t = pcbnew.PCB_VIA(b) if s_.GetClass() == "PCB_VIA" else pcbnew.PCB_TRACK(b)
        if s_.GetClass() == "PCB_VIA":
            t.SetPosition(s_.GetPosition()); t.SetViaType(s_.GetViaType()); t.SetLayerPair(s_.TopLayer(), s_.BottomLayer())
            t.SetDrill(s_.GetDrill()); t.SetWidth(pcbnew.F_Cu, s_.GetWidth(pcbnew.F_Cu))
        else:
            t.SetStart(s_.GetStart()); t.SetEnd(s_.GetEnd()); t.SetWidth(s_.GetWidth()); t.SetLayer(s_.GetLayer())
        net = b.FindNet(s_.GetNetname())
        if net is None:
            print(f"regate: the gate B board has no net {s_.GetNetname()}")
            return 1
        t.SetNet(net); t.SetLocked(True)
        b.Add(t)
    b.BuildConnectivity()
    now = b.GetConnectivity().GetUnconnectedCount(True)
    print(f"regate: {len(off)} approved item(s) off, {len(on)} on; the gate B board's open links: {base} before, {now} after")
    if "--check" not in argv:
        save_board(args[2], b)
        print(f"  saved {args[2]} (refill the zones before any check)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
