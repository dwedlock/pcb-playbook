"""Tests for track_tidy.py (docs/02 section 73) on synthetic boards: the faults the owner marked on cs_probe's final
board (2026-11-17), each as the smallest board that shows it.
  1. a track that runs on past its pad is cut back to the pad's centre (the stub), and the pads stay joined;
  2. a pad wired twice (two tracks between the same two pads) keeps one track;
  3. a short track lying on a longer one (the same job twice) goes;
  4. a staircase between two pads is re-laid with fewer turns and the same ends;
  5. --keep: approved copper is not touched, routed copper beside it is;
  6. a second run finds nothing (the tidy converges) and the open-link count never rises;
  7. a via pair fed by one wide trunk whose end lies between them is not a stub (KiCad's joining rule).
    python test_track_tidy.py        (KiCad's python; pcb.py test runs it)"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pcbnew                                                # noqa: E402
import netnames as NN                                        # noqa: E402
import test_dangling as TD                                   # noqa: E402  (its board helpers)

FAILS = []
T = None


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def new():
    return pcbnew.NewBoard(os.path.join(TD.PRJ, "tt.kicad_pcb"))


def tidy(b, **kw):
    t = T.Tidy(b, **kw)
    t.run()
    return t


def kinds(t):
    out = {}
    for x in t.log:
        out[x["kind"]] = out.get(x["kind"], 0) + 1
    return out


def segs(b, name="N"):
    return sorted((round(TD.TO(t.GetStart().x), 3), round(TD.TO(t.GetStart().y), 3), round(TD.TO(t.GetEnd().x), 3),
                   round(TD.TO(t.GetEnd().y), 3)) for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and NN.bare(t.GetNetname()) == name)


def opens(b):
    b.BuildConnectivity()
    return b.GetConnectivity().GetUnconnectedCount(True)


def main():
    global T
    TD.setup()
    import track_tidy
    T = track_tidy
    T._keepouts = lambda b: []                     # no board folder here: no keep-outs, and the clearance check
    T._clear = lambda b, made, name, boxes: []     # (route_scripted, tested by its own file) passes everything
    F = pcbnew.F_Cu
    # 1 stub past a pad
    b = new()
    TD.pad(b, "A", 10, 10, "N"); TD.pad(b, "B", 20, 10, "N")
    TD.track(b, 10, 10, 23, 10, "N", F)
    t = tidy(b)
    check(kinds(t).get("stub") == 1 and segs(b) == [(10, 10, 20, 10)] and opens(b) == 0,
          f"1: the 3 mm past pad B is cut back to its centre ({kinds(t)}, {segs(b)})")
    # 2 a pad wired twice
    b = new()
    TD.pad(b, "A", 10, 10, "N"); TD.pad(b, "B", 20, 10, "N")
    TD.track(b, 10, 10, 20, 10, "N", F)
    TD.track(b, 10, 10, 15, 12, "N", F); TD.track(b, 15, 12, 20, 10, "N", F)
    t = tidy(b)
    check(kinds(t).get("loop") == 1 and segs(b) == [(10, 10, 20, 10)] and opens(b) == 0,
          f"2: the longer of two routes between the same pads goes ({kinds(t)}, {segs(b)})")
    # 3 a short track on a long one
    b = new()
    TD.pad(b, "A", 10, 10, "N"); TD.pad(b, "B", 20, 10, "N")
    TD.track(b, 10, 10, 20, 10, "N", F); TD.track(b, 12, 10, 16, 10, "N", F)
    t = tidy(b)
    check(len(segs(b)) == 1 and segs(b)[0][0] == 10 and segs(b)[0][2] == 20 and opens(b) == 0,
          f"3: a track lying on another leaves one track from pad to pad ({kinds(t)}, {segs(b)})")
    # 4 staircase
    b = new()
    TD.pad(b, "A", 10, 10, "N"); TD.pad(b, "B", 16, 12, "N")
    for a in ((10, 10, 12, 10), (12, 10, 12, 11), (12, 11, 14, 11), (14, 11, 14, 12), (14, 12, 16, 12)):
        TD.track(b, *a, "N", F)
    t = tidy(b)
    check(kinds(t).get("bend") == 1 and len(segs(b)) == 2 and opens(b) == 0,
          f"4: four turns between two pads become one ({kinds(t)}, {segs(b)})")
    # 5 --keep
    b = new()
    TD.pad(b, "A", 10, 10, "N"); TD.pad(b, "B", 20, 10, "N"); TD.pad(b, "C", 10, 20, "M"); TD.pad(b, "D", 20, 20, "M")
    TD.track(b, 10, 10, 23, 10, "N", F)                       # approved, with its overrun
    kp = os.path.join(TD.PRJ, "keep.kicad_pcb")
    pcbnew.SaveBoard(kp, b)
    TD.track(b, 10, 20, 23, 20, "M", F)                       # routed, with the same fault
    t = tidy(b, keep=kp)
    check(segs(b, "N") == [(10, 10, 23, 10)] and segs(b, "M") == [(10, 20, 20, 20)],
          f"5: --keep leaves the approved track as it is and tidies the routed one ({segs(b, 'N')}, {segs(b, 'M')})")
    # 6 converges
    t2 = tidy(b, keep=kp)
    check(not t2.log and opens(b) == 0, f"6: a second run changes nothing ({kinds(t2)})")
    # 7 wide trunk between a via pair
    b = new()
    TD.pad(b, "A", 10, 10, "N", bottom=True); TD.pad(b, "B", 21, 12, "N")
    TD.track(b, 10, 10, 20, 10, "N", pcbnew.B_Cu, w=1.2)
    for x in (19.6, 20.4):
        v = TD.via(b, x, 10, "N"); v.SetWidth(pcbnew.F_Cu, TD.MM(0.6))
        TD.track(b, x, 10, 21, 12, "N", F, w=0.3) if x > 20 else TD.track(b, x, 10, 19.6, 12, "N", F, w=0.3)
    TD.track(b, 19.6, 12, 21, 12, "N", F, w=0.3)
    n0 = opens(b)
    t = tidy(b)
    check(not kinds(t).get("stub") and opens(b) <= n0 and any(s[2] == 20 or s[0] == 20 for s in segs(b)),
          f"7: a trunk ending between its two vias is not a stub ({kinds(t)}, {segs(b)})")
    print(f"test_track_tidy: {'all passed' if not FAILS else str(len(FAILS)) + ' FAILED'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
