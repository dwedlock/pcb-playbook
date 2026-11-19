"""the owner's hand routing, kept across pipeline runs (the owner 2026-10-11: "save my hand routing into the scripts").

The routing pipeline (run_route.sh) rebuilds cs_core.kicad_pcb from the frozen placement every run, so copper drawn by
hand in KiCad would be lost. This keeps it as data:

  capture   compare the board the owner edited (cs_core.kicad_pcb) with the snapshot the last pipeline run left
            (route_baseline.kicad_pcb); every track/via that is new is hand routing and is merged into hand_routes.json
            (tracked in git). Run after saving in KiCad:  bash hardware/core/scripts/capture_hand_routes.sh
  apply     put every hand_routes.json item back on the board, locked, right after the scripted RF step and before
            the autorouter (run_route.sh calls it), so the router works round it.
  snapshot  copy the finished pipeline board to route_baseline.kicad_pcb (run_route.sh calls it at the end).

Items are matched by net, layer, end points (0.001 mm) and width. Deleting autorouted copper by hand is not recorded:
the next run routes those nets again (lock what you want kept by drawing it).
Run with KiCad's python."""
import json
import os
import shutil
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board
import netnames as NN

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)
PCB = os.path.join(PRJ, f"{BC.NAME}.kicad_pcb")
BASE = os.path.join(PRJ, "route_baseline.kicad_pcb")
DATA = os.path.join(PRJ, "hand_routes.json")
TO, MM = pcbnew.ToMM, pcbnew.FromMM


def items(b):
    out = {}
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            d = dict(kind="via", net=t.GetNetname(), x=round(TO(t.GetPosition().x), 3), y=round(TO(t.GetPosition().y), 3),
                     d=round(TO(t.GetWidth(pcbnew.F_Cu)), 3), drill=round(TO(t.GetDrillValue()), 3))
        elif t.GetClass() == "PCB_TRACK":
            a, c = (round(TO(t.GetStart().x), 3), round(TO(t.GetStart().y), 3)), (round(TO(t.GetEnd().x), 3), round(TO(t.GetEnd().y), 3))
            a, c = sorted([a, c])
            d = dict(kind="track", net=t.GetNetname(), layer=b.GetLayerName(t.GetLayer()), canon=pcbnew.BOARD.GetStandardLayerName(t.GetLayer()),
                     x0=a[0], y0=a[1], x1=c[0], y1=c[1], w=round(TO(t.GetWidth()), 3))
        else:
            continue                                   # arcs: not used by the pipeline
        out[json.dumps(d, sort_keys=True)] = d
    return out


def load():
    return json.load(open(DATA, encoding="utf-8")) if os.path.exists(DATA) else []


def outline_ok(b, what):
    """The board's outline must be this board's (placement W x H): the 90 x 76 baseline once sat here (list 6 item 14)."""
    import placement as PL
    bb = b.GetBoardEdgesBoundingBox()
    w, h = TO(bb.GetWidth()), TO(bb.GetHeight())
    if abs(w - PL.W) > 0.5 or abs(h - PL.H) > 0.5:
        raise SystemExit(f"{what} has a {w:.1f} x {h:.1f} mm outline, not this board's {PL.W:g} x {PL.H:g}: refusing")


def capture():
    assert os.path.exists(BASE), "no route_baseline.kicad_pcb: run the route stage first"
    nb, bb_ = load_board(PCB), load_board(BASE)
    outline_ok(bb_, "route_baseline.kicad_pcb")
    outline_ok(nb, os.path.basename(PCB))
    new = items(nb)
    base = items(bb_)
    added = [new[k] for k in new if k not in base]
    old = load()
    keys = {json.dumps(d, sort_keys=True) for d in old}
    merged = old + [d for d in added if json.dumps(d, sort_keys=True) not in keys]
    json.dump(merged, open(DATA, "w", encoding="utf-8"), indent=1)
    nets = sorted({NN.bare(d["net"]) for d in added})
    print(f"captured {len(added)} hand-drawn items ({len(merged) - len(old)} new) on {len(nets)} nets: {nets[:30]}")
    print(f"hand_routes.json now holds {len(merged)} items")


def apply():
    data = load()
    if not data:
        print("hand routes: none")
        return
    b = load_board(PCB)
    have = items(b)
    ids = {b.GetLayerName(l): l for l in range(pcbnew.PCB_LAYER_ID_COUNT) if pcbnew.IsCopperLayer(l)}
    canon = {pcbnew.BOARD.GetStandardLayerName(l): l for l in ids.values()}
    n = 0
    for d in data:
        if json.dumps(d, sort_keys=True) in have:
            continue
        net = b.FindNet(d["net"])
        if net is None:
            print("  skipped (net gone):", d["net"])
            continue
        if d["kind"] == "via":
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(pcbnew.VECTOR2I(MM(d["x"]), MM(d["y"])))
            v.SetWidth(MM(d["d"])); v.SetDrill(MM(d["drill"])); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            v.SetNet(net); v.SetLocked(True); b.Add(v)
        else:
            layer = ids.get(d["layer"], canon.get(d.get("canon")))
            if layer is None:
                print("  skipped (layer gone):", d["layer"])
                continue
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(d["x0"]), MM(d["y0"]))); t.SetEnd(pcbnew.VECTOR2I(MM(d["x1"]), MM(d["y1"])))
            t.SetWidth(MM(d["w"])); t.SetLayer(layer); t.SetNet(net); t.SetLocked(True); b.Add(t)
        n += 1
    save_board(PCB, b)
    print(f"hand routes: applied {n} of {len(data)} items (locked)")


def snapshot():
    shutil.copyfile(PCB, BASE)
    print("baseline saved:", BASE)


if __name__ == "__main__":
    {"capture": capture, "apply": apply, "snapshot": snapshot}[sys.argv[1]]()
