"""Gate B pre-links (list 9 F): short fixed tracks and vias laid before any router, from the board's
placement.PRE_LINKS / PRE_VIAS (board frame), each checked exactly (power_patch's rules: class clearances, hole to hole,
no via in a pad, rule areas, the placement keep-out boxes) and locked; one that fails stops gate B. Where the routers'
order would wall a pin in, the pin's link goes first:
  cs_core  the charger U5's VBUS and PMID pins to their caps, and its SW node (bootstrap leg through a via pair)
  cs_io    R5.2 (3V3_SENS) to C7.1, before the UART crystal lines are routed round it
cs_core: called by route_scripted.py. cs_io: python run.py pre_links (KiCad's python), run_gate_b_io.sh."""
import os
import sys
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import placement as PL                                       # noqa: E402
import netnames as NN                                        # noqa: E402
from route_scripted import _track, _via, _ok, _xy            # noqa: E402

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PCB = os.path.join(PRJ, f"{BC.NAME}.kicad_pcb")


YIELDED = []                              # fan-out items a pre-link replaced (report)


def signal_vias(power):
    """{(net, x, y)}: placement.PRE_VIAS on signal nets (not in power, not GND), KiCad mm rounded to 1 um. Such a via is a
    pin's escape that the router or gate B's short links continue (cs_probe: the RP2350's USB DP via past C36, U20's VBUS
    sense via): like gate A's fan-out vias it waits for them, so gate B's dangling sweep keeps it and its summary does not
    count it (gate B run 11, 2026-11-05: the sweep took both, and their pins' lanes were left to the router again)."""
    out = set()
    for net, (x, y), *_st in getattr(PL, "PRE_VIAS", []):
        n = NN.bare(net)
        if n in power or n == "GND":
            continue
        out.add((n, round(20.0 + x, 3), round(20.0 + PL.H - y, 3)))
    return out


def is_signal_via(sv, net, x, y, tol=0.005):
    """True when (net, x, y) KiCad mm is one of signal_vias()."""
    n = NN.bare(net)
    return any(m == n and abs(mx - x) <= tol and abs(my - y) <= tol for m, mx, my in sv)


def _yield_fanout(b, items, net, boxes):
    """Gate A's fan-out vias (group FANOUT) only reserve room for routing: a scripted pre-link wins (fanout_ic.yield_to)."""
    from fanout_ic import yield_to
    return yield_to(b, items, lambda: _ok(b, items, net, boxes), f"the {net} pre-link", YIELDED)


def _on_board(b, net, layer, segs=(), via=None):
    """True when this pre-link is on the board already (every segment, KiCad mm, same net and layer; or a via of the net
    at that point): route_scripted lays the board's pre-links too, and the routed recipe runs pre_links before it
    (cs_rad 2026-10-26: GATE_B_SCRIPTED on the routed recipe laid every pre-link twice)."""
    key = lambda x, y: (round(x, 4), round(y, 4))
    TO = pcbnew.ToMM
    if via is not None:
        return any(t.GetClass() == "PCB_VIA" and NN.bare(t.GetNetname()) == net
                   and key(TO(t.GetPosition().x), TO(t.GetPosition().y)) == key(*via) for t in b.GetTracks())
    have = set()
    for t in b.GetTracks():
        if t.GetClass() == "PCB_TRACK" and t.GetLayer() == layer and NN.bare(t.GetNetname()) == net:
            a, c = key(TO(t.GetStart().x), TO(t.GetStart().y)), key(TO(t.GetEnd().x), TO(t.GetEnd().y))
            have |= {(a, c), (c, a)}
    return all((key(*a), key(*c)) in have for a, c in segs)


def _segments(b, net, layer, xy, widths, stops=(), tol=0.005):
    """The pre-link's segments [(a, c, width)], KiCad mm. A segment that only passes over a same-net pad gets a vertex
    inside that pad: KiCad joins a track to a pad only where the track ends in it, so the pad stayed unconnected and the
    router patched it again beside the pre-link (cs_rad 2026-11-02: the TPS63020's VOUT lead ran through C13, C10 and
    C11 without ending in them, and the router laid a second 0.4 mm C11-C12 track 0.17 mm beside it). The new vertex is
    the pad centre's foot on the segment; the width stays the original segment's. A segment is also split where one of
    its net's pre-vias (stops, any stage) sits on it, not at an end: Freerouting joins wires at their ends only, so a via
    in the middle of a straight pre-link is open to it (cs_ptz: a second VIN line on L4 between two stepper VS vias that
    one straight L3 link already joined)."""
    pads = [p for fp in b.GetFootprints() for p in fp.Pads() if NN.bare(p.GetNetname()) == net and p.IsOnLayer(layer)]
    at = lambda q: pcbnew.VECTOR2I(pcbnew.FromMM(q[0]), pcbnew.FromMM(q[1]))
    out = []
    for k, (a, c) in enumerate(zip(xy, xy[1:])):
        w = widths[min(k, len(widths) - 1)]
        dx, dy = c[0] - a[0], c[1] - a[1]
        n2 = dx * dx + dy * dy
        cut = []
        for p in pads:
            if n2 == 0 or p.HitTest(at(a)) or p.HitTest(at(c)):
                continue
            px, py = _xy(p)
            t = ((px - a[0]) * dx + (py - a[1]) * dy) / n2
            q = (round(a[0] + t * dx, 4), round(a[1] + t * dy, 4))
            if 0 < t < 1 and p.HitTest(at(q)):
                cut.append((t, q))
        for st in stops:
            t = ((st[0] - a[0]) * dx + (st[1] - a[1]) * dy) / n2 if n2 else 0.0
            px, py = a[0] + t * dx, a[1] + t * dy
            if 0 < t < 1 and (px - st[0]) ** 2 + (py - st[1]) ** 2 <= tol * tol and \
                    min((st[0] - a[0]) ** 2 + (st[1] - a[1]) ** 2, (st[0] - c[0]) ** 2 + (st[1] - c[1]) ** 2) > tol * tol:
                cut.append((t, st))
        pts = [a] + [q for _t, q in sorted(cut)] + [c]
        out += [(u, v, w) for u, v in zip(pts, pts[1:])]
    return out


def _dropped_before(b, x, y):
    """True when this board's stage-1 pre-links are all laid already (pre_links 1 ran, then route_scripted lays them
    again) and no via of any net sits at the FANOUT_DROP point (board frame): that drop was done (cs_satpower gate B
    run 5, 2026-11-10: route_scripted stopped on the PG via pre_links had dropped)."""
    BX0, BY0 = 20.0, 20.0
    kx, ky = BX0 + x, BY0 + PL.H - y
    if any(t.GetClass() == "PCB_VIA" and abs(pcbnew.ToMM(t.GetPosition().x) - kx) < 0.05 and
           abs(pcbnew.ToMM(t.GetPosition().y) - ky) < 0.05 for t in b.GetTracks()):
        return False
    return bool(getattr(PL, "PRE_LINKS", [])) and all(
        any(t.GetClass() == "PCB_TRACK" and t.IsLocked() and NN.bare(t.GetNetname()) == NN.bare(net) for t in b.GetTracks())
        for net, _pts, _w, _side, *st in PL.PRE_LINKS if (st[0] if st else 1) == 1)


def lay(b, boxes, stage=1):
    """Lay the board's pre-links of one stage: placement.PRE_LINKS entries carry an optional 5th element, the stage
    (default 1); cs_io lays its crystal-corner links (stage 2) after route_fr's crystal pass, round its lines."""
    from design import ROLE
    BX0, BY0 = 20.0, 20.0                     # board frame -> KiCad page (gen_pcb.K)
    out, fails = [], []
    fps = {fp.GetReference(): fp for fp in b.GetFootprints()}
    stops = {}                                # every pre-via, any stage: a link passing over one gets a vertex there
    for net, (x, y), *st in getattr(PL, 'PRE_VIAS', []):
        stops.setdefault(net, []).append((BX0 + x, BY0 + PL.H - y))
    if stage == 1:
        # placement.FANOUT_DROP: [(net, (x, y))] board frame: gate A fan-out vias (routing reservations) that gate B
        # drops on purpose, each with its stubs; a same-net pre-link never clashes with one, so it never gives way by
        # itself (cs_probe 184 x 86: U4.14's PG_3V3 via necked the L5 VSYS_BB corridor once PG_3V3 had an L1 link)
        import fanout_ic
        for net, (x, y) in getattr(PL, 'FANOUT_DROP', []):
            sets = [(g, s) for g, s in fanout_ic.lift_near(b, BX0 + x, BY0 + PL.H - y, 0.05)]
            if not any(NN.bare(s[0].GetNetname()) == net for _g, s in sets):
                fanout_ic.put_back(b, sets)
                if _dropped_before(b, x, y):
                    continue                  # pre_links 1 dropped it; route_scripted lays the pre-links again
                raise SystemExit(f"pre_links: FANOUT_DROP lists a {net} fan-out via at ({x}, {y}) that is not there")
            out.append(f"{net} fan-out via at ({x}, {y}) dropped (placement.FANOUT_DROP)")
    for net, (x, y), *st in getattr(PL, 'PRE_VIAS', []):
        # optional: the stage (an int, default 1) and the via size ((diameter, drill) mm, default the DC via 0.45/0.2)
        if next((e for e in st if isinstance(e, int)), 1) != stage:
            continue
        if _on_board(b, net, None, via=(BX0 + x, BY0 + PL.H - y)):
            continue
        v = _via(b, net, BX0 + x, BY0 + PL.H - y, next((e for e in st if isinstance(e, tuple)), None))
        bad = _ok(b, [v], net, boxes)
        if bad and _yield_fanout(b, [v], net, boxes):
            b.Delete(v)
            fails.append(f"the {net} pre-link via at ({x}, {y}) fails the exact check: {bad[:3]}")
            continue
        v.SetLocked(True)
    for net, pts, widths, side, *st in getattr(PL, 'PRE_LINKS', []):
        if (st[0] if st else 1) != stage:
            continue
        xy = []
        for q in pts:
            if isinstance(q[0], str):
                pad = next(p for p in fps[ROLE[q[0]]].Pads() if p.GetNumber() == q[1])
                xy.append(_xy(pad))
            else:
                xy.append((BX0 + q[0], BY0 + PL.H - q[1]))
        layer = {"F": pcbnew.F_Cu, "B": pcbnew.B_Cu, "In1": pcbnew.In1_Cu, "In2": pcbnew.In2_Cu,      # list 15: inner too;
                 "In3": pcbnew.In3_Cu}[side]        # In3: a 6-layer board's L4 (V) signal layer (cs_probe)
        segs = _segments(b, net, layer, xy, widths, stops.get(net, []))
        if _on_board(b, net, layer, [(a, c) for a, c, _w in segs]):
            continue
        items = [_track(b, net, a, c, w, layer) for a, c, w in segs]
        bad = _ok(b, items, net, boxes)
        if bad and _yield_fanout(b, items, net, boxes):
            for it in items:
                b.Delete(it)
            fails.append(f"the {net} pre-link ({pts[0]} -> {pts[-1]}) fails the exact check: {bad[:3]}")
            continue
        for it in items:
            it.SetLocked(True)
        lab = lambda q: f"{ROLE[q[0]]}.{q[1]}" if isinstance(q[0], str) else f"({q[0]}, {q[1]})"
        out.append(f"{net} on {side}.Cu: {lab(pts[0])} -> {lab(pts[-1])}, {len(items)} segment(s)")
    if fails:
        # every failing pre-link at once (cs_probe 2026-11-03: the voltage spacing gaps failed several at a time)
        raise SystemExit("pre_links: " + str(len(fails)) + " pre-link(s) fail the exact check:\n  " + "\n  ".join(fails))
    out += YIELDED
    YIELDED.clear()
    return out


def main():
    import power_join as PJ
    b = load_board(PCB)
    import power_patch as PP
    for ln in lay(b, PP.keepouts(b), int(sys.argv[1]) if len(sys.argv) > 1 else 1):   # boxes too (list 11 item 21)
        print("pre-link", ln)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(PCB, b)


if __name__ == "__main__":
    main()
