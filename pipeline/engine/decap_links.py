"""Pin-to-decap links for fine-pitch ICs, laid after the scripted nets and the via arrays and before the short signal
links (local_links.py) and the power pass (pcb.py gate_b_planes and gate_b_routed; cs_probe gate B run 12,
2026-11-05: links laid first ringed C29 with RP_ADC_AVDD between U8's pin row and the cap). A pin and cap that a board
pre-link (placement.PRE_LINKS) already joins are left as they are. For each
IC role in board.py DECAP_LINKS, every cap that placement.ANCHOR ties to one of its supply pins gets a short L1 link from
the pin to the cap's pad on the pin's net: straight out along the pin's axis at the pin's own width
(power_join.pin_geom: narrow enough for its neighbours' clearances), then one octilinear dog-leg to the cap pad. The
shortest candidate that passes the exact check (power_patch.exact_violations: class clearances + margin, holes, rule
areas) is laid and locked; candidates that cross a neighbour's escape strip (escapes.py) are tried only when none
else fits. Without this the router hugged the SG2002's 0.35 mm pitch rows, and an A* join could not leave a pin whose
decap sits closer than the escape strips reach (cs_cam, 2026-10-16). A board without DECAP_LINKS is left untouched.
Run with KiCad's python."""
import math
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import board_cfg as BC                       # noqa: E402
import copper_style as CS                    # noqa: E402
from kio import load_board, save_board       # noqa: E402
import escapes                               # noqa: E402
import netnames as NN                        # noqa: E402
import placement as PL                       # noqa: E402
import power_join as PJ                      # noqa: E402
import power_patch as PP                     # noqa: E402

TO, MM = pcbnew.ToMM, pcbnew.FromMM
PCB = os.environ.get("PCB_FILE", PJ.PCB)      # PCB_FILE: a scratch copy (gate A's link trial), .kicad_pro beside it
STEP = 0.05          # mm between the candidate lead lengths
MAX_LEN = 3.5        # mm pin to cap pad: further out (a bulk cap) the router's trunk takes it
ESCAPE = float((BC.get("COPPER_STYLE") or {}).get("escape", 0.5))   # copper_style's --escape: longer segments must be on the grid
# the last try, at the width gate A's fan-out lane was planned for (fanout_ic.Planner.lead_width: the class clearance to
# the neighbours' vias one pitch away less 0.01 mm), checked at the class clearance plus this margin instead of
# power_patch.MARGIN: cs_probe gate B (2026-11-05) laid six of the RP2350's 3V3 leads at 0.1 mm, the only width that
# passed 0.15 + 0.02 mm to the 0.35 mm vias 0.4 mm either side, and each failed the board's 0.127 mm connection width
LANE_MARGIN = 0.004


def min_conn(path):
    """The board's minimum connection width (the .kicad_pro's min_connection, KiCad's connection_width check: a gate B
    warning the summary fails), rounded up to 0.01 mm and never under 0.1 mm; kio's load leaves the project's design
    settings unread (m_MinConn reads 0)."""
    import json
    try:
        j = json.load(open(os.path.splitext(path)[0] + ".kicad_pro", encoding="utf-8"))
        mc = float(j["board"]["design_settings"]["rules"].get("min_connection", 0.0))
    except (OSError, ValueError, KeyError, TypeError):
        mc = 0.0
    return max(0.1, math.ceil(round(mc * 100, 6)) / 100)


def lane_width(p, pitch, net):
    """The lead gate A's fan-out lane leaves room for (fanout_ic.Planner.lead_width): as wide as the pad less 0.02 and
    no wider than the class clearance to the neighbours' vias one pitch away, less 0.01 mm."""
    import fanout_ic as FI
    vd = FI.signal_via()[0]
    cl = max(PP.net_clearance(net), FI.CFG["clearance"])
    wd = min(TO(p.GetSize().x), TO(p.GetSize().y))
    return max(0.1, min(wd - 0.02, 2 * (pitch - vd / 2 - cl) - 0.01))


def track(b, ni, a, c, w):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1]))); t.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))
    t.SetWidth(MM(w)); t.SetLayer(pcbnew.F_Cu); t.SetNet(ni)
    b.Add(t)
    return t


def dogleg(a, c):
    """The two octilinear two-segment paths from a to c: diagonal first, or straight first."""
    dx, dy = c[0] - a[0], c[1] - a[1]
    d = min(abs(dx), abs(dy))
    sx, sy = math.copysign(1, dx), math.copysign(1, dy)
    diag = (a[0] + sx * d, a[1] + sy * d)
    straight = (c[0] - sx * d, c[1] - sy * d)
    return [[a, diag, c], [a, straight, c]]


def seg_box_dist(a, c, box):
    """Distance from segment a-c to an axis-aligned box (0 inside), sampled finely enough for 0.05 mm."""
    x0, y0, x1, y1 = box
    n = max(2, int(math.dist(a, c) / 0.02))
    best = 9.0
    for k in range(n + 1):
        x = a[0] + (c[0] - a[0]) * k / n
        y = a[1] + (c[1] - a[1]) * k / n
        best = min(best, math.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1)))
    return best


def candidates(pin, u, box, caps):
    """Polylines pin centre -> straight out along u -> dog-leg -> a point of the cap pad (its centre, or the middle of
    a side, set in by half the link: a cap at the end of the neighbours' escape strips is reached from its far side),
    shortest first."""
    x0, y0, x1, y1 = box
    half = (x1 - x0) / 2 if u[1] == 0 else (y1 - y0) / 2
    out = []
    for cap in caps:
        t = half + 0.1
        while t <= half + escapes.ESC_LEN + 1.0:
            e = (pin[0] + u[0] * t, pin[1] + u[1] * t)
            for pl in dogleg(e, cap):
                pts = [pin] + [q for k, q in enumerate(pl) if k == 0 or math.dist(q, pl[k - 1]) > 1e-3]
                out.append((sum(math.dist(p, q) for p, q in zip(pts, pts[1:])), pts))
            t += STEP
        if not CS.skewed(pin, cap, ESCAPE):      # the straight line only on the 45-degree grid (copper_style's angle check)
            out.append((math.dist(pin, cap), [pin, cap]))
    return [pts for _, pts in sorted(out, key=lambda c: c[0])]


def seg_pt(p, a, c):
    """Distance from point p to segment a-c (mm)."""
    dx, dy = c[0] - a[0], c[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def track_joined(b, ni, p, q):
    """True when tracks and vias of net code ni already run from pad p to pad q (a board pre-link, placement.PRE_LINKS,
    laid by route_scripted): zone fills are not counted, a plane joins every pin and cap and is no decap link."""
    P = lambda v: (TO(v.x), TO(v.y))
    # both callers pass the NETINFO_ITEM (netnames.find); compared with a net code it never matched, so no pre-link was
    # ever seen and every pre-linked cap got a second link beside it (demo5v rev B 2026-11-21: U5.9 to C16 and C17)
    ni = ni.GetNetCode() if hasattr(ni, "GetNetCode") else ni
    segs, vias = [], []
    for t in b.GetTracks():
        if t.GetNetCode() != ni:
            continue
        if t.GetClass() == "PCB_VIA":
            vias.append((P(t.GetPosition()), TO(t.GetWidth(pcbnew.F_Cu)) / 2))
        elif t.GetClass() == "PCB_TRACK":
            segs.append((P(t.GetStart()), P(t.GetEnd()), TO(t.GetWidth()) / 2, t.GetLayer()))
    def on_pad(pad, pt, lay):
        return pad.IsOnLayer(lay) and pad.HitTest(pcbnew.VECTOR2I(MM(pt[0]), MM(pt[1])))
    seen, todo = set(), [k for k, s in enumerate(segs) if on_pad(p, s[0], s[3]) or on_pad(p, s[1], s[3])]
    seen.update(todo)
    while todo:
        k = todo.pop()
        a, c, h, lay = segs[k]
        if on_pad(q, a, lay) or on_pad(q, c, lay):
            return True
        ends = [a, c]
        hops = [v for v, r in vias if min(math.dist(v, e) for e in ends) <= r + 1e-3]
        for j, (a2, c2, h2, lay2) in enumerate(segs):
            if j in seen:
                continue
            touch = (lay2 == lay and min(seg_pt(e, a2, c2) for e in ends) <= max(h, h2) + 1e-3) \
                or (lay2 == lay and min(seg_pt(e, a, c) for e in (a2, c2)) <= max(h, h2) + 1e-3) \
                or any(min(math.dist(v, e) for e in (a2, c2)) <= 1e-3 + r for v, r in vias if v in hops)
            if touch:
                seen.add(j)
                todo.append(j)
    return False


def pad_targets(q, w):
    """The cap pad's centre and the middles of its four sides, set in by w / 2."""
    bb = q.GetBoundingBox()
    bx0, by0, bx1, by1 = TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
    cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
    return [(cx, cy), (bx0 + w / 2, cy), (bx1 - w / 2, cy), (cx, by0 + w / 2), (cx, by1 - w / 2)]


def link_pin(b, ic, p, q, net, g, ni, mine, keep, w_min):
    """One pin's link to cap pad q: (laid (points, escape strips crossed) or None, width)."""
    pitch, box, u, w0 = g
    pin = (TO(p.GetPosition().x), TO(p.GetPosition().y))
    laid, w = None, w0
    # the pin's own width first, then narrower (0.02 mm steps down to the board's minimum connection width, w_min):
    # at 0.4 mm pitch the lead passes between the neighbours' gate A fan-out vias, not their pads (Power 0.15 mm to
    # a 0.35 mm via one pitch away: 0.14 mm); then the lane's own width at LANE_MARGIN (lane_width)
    tries = [(w, None) for w in [w0] + [round(w0 - 0.02 * k, 3) for k in range(1, 8)] if w >= w_min - 1e-9]
    lw = max(w_min, round(lane_width(p, pitch, net), 3))
    tight = lambda n, _net=net: PP.pair_clearance(_net, n) + LANE_MARGIN
    tries += [(w, tight) for w in sorted({lw, w_min}, reverse=True)]
    for w, clr in tries:
        # candidates by the number of neighbours' escape strips they pass too close to, then by length: one that
        # crosses none first; a cap the placement put beyond a neighbour (the SG2002's C33 past crystal Y1) costs
        # the fewest signal pins their straight escape, and the report names them
        scored = []
        for pts in candidates(pin, u, box, pad_targets(q, w)):
            segs = list(zip(pts, pts[1:]))
            hit = sorted({e[4] for a, c in segs[1:] for e in mine
                          if seg_box_dist(a, c, e[:4]) < w / 2 + PP.pair_clearance(net, e[4]) + PP.MARGIN})
            scored.append((len(hit), sum(math.dist(a, c) for a, c in segs), hit, segs, pts))
        for nhit, _ln, hit, segs, pts in sorted(scored, key=lambda c: (c[0], c[1])):
            items = [track(b, ni, a, c, w) for a, c in segs]
            if not PP.exact_violations(b, items, net, clearance=clr, keep=keep):
                for it in items:
                    it.SetLocked(True)
                laid = (pts, hit)
                break
            for it in items:
                b.Delete(it)
        if laid:
            break
    return laid, w


def same_net_bridges(b, refs, keep, w_min):
    """Adjacent pins of one IC on one power net (cs_satpower U8's VSYS5 pins 6 and 7) joined by a straight track from
    pad centre to pad centre, a hair narrower than the pads, laid and locked where the exact check passes: power_join's
    A* could not leave either pin between its neighbours. Returns report lines."""
    out = []
    for ref in refs:
        ic = b.FindFootprintByReference(ref)
        if ic is None:
            continue
        ground = {"GND"} | set(BC.get("GROUND_NETS", ()))      # ground pins: the GND tools' (pour by role)
        pads = [p for p in ic.Pads() if p.IsOnLayer(pcbnew.F_Cu) and NN.bare(p.GetNetname()) in PP.POWER
                and NN.bare(p.GetNetname()) not in ground]
        for i, p in enumerate(pads):
            for q in pads[i + 1:]:
                net = NN.bare(p.GetNetname())
                if NN.bare(q.GetNetname()) != net or q.GetNumber() == p.GetNumber():
                    continue
                a = (TO(p.GetPosition().x), TO(p.GetPosition().y))
                c = (TO(q.GetPosition().x), TO(q.GetPosition().y))
                g = PJ.pin_geom(ic, p, net)
                if g is None or math.dist(a, c) > 1.05 * g[0] or min(abs(a[0] - c[0]), abs(a[1] - c[1])) > 0.01:
                    continue                  # neighbours in one row only
                ni = NN.find(b, net)
                if track_joined(b, ni, p, q):
                    continue
                w0 = round(min(TO(p.GetSize().x), TO(p.GetSize().y), TO(q.GetSize().x), TO(q.GetSize().y)) - 0.02, 3)
                t = None
                for w in [round(w0 - 0.02 * k, 3) for k in range(8) if w0 - 0.02 * k >= w_min - 1e-9]:
                    t = track(b, ni, a, c, w)       # the pad's width first, then narrower (its round ends near the
                    if not PP.exact_violations(b, [t], net, keep=keep):   # next pins)
                        break
                    b.Delete(t)
                    t = None
                if t is None:
                    out.append(f"  LEFT bridge {ref}.{p.GetNumber()}-{q.GetNumber()} ({net}): does not fit")
                    continue
                t.SetLocked(True)
                out.append(f"  bridge {ref}.{p.GetNumber()}-{q.GetNumber()} ({net}) at {w:.2f} mm")
    return out


def main():
    roles = BC.get("DECAP_LINKS", ())
    if not roles:
        print("decap links: no board.DECAP_LINKS, nothing to lay")
        return
    from design import ROLE
    b = load_board(PCB)
    w_min = min_conn(PCB)
    keep = [k for k in PP.keepouts(b) if len(k) > 8 and k[8] in ("rule", "box")]
    fps = {fp.GetReference(): fp for fp in b.GetFootprints()}
    esc = escapes.escape_boxes(b)
    made, failed = [], []
    for cap_role, anchor in sorted(PL.ANCHOR.items()):
        if not isinstance(anchor[0], str) or anchor[0] not in roles or cap_role not in ROLE:
            continue
        ic, cap = fps[ROLE[anchor[0]]], fps[ROLE[cap_role]]
        p = next((q for q in ic.Pads() if q.GetNumber() == str(anchor[1])), None)
        net = NN.bare(p.GetNetname()) if p else ""
        q = next((c for c in cap.Pads() if NN.bare(c.GetNetname()) == net), None)
        if p is None or q is None or net not in PP.POWER:       # supply pins only (a crystal or a reference is a signal)
            continue
        if math.dist((TO(p.GetPosition().x), TO(p.GetPosition().y)), (TO(q.GetPosition().x), TO(q.GetPosition().y))) > MAX_LEN:
            continue                                                # a bulk cap further out: the router's
        if track_joined(b, NN.find(b, net), p, q):
            made.append(f"{cap.GetReference()} -> {ic.GetReference()}.{p.GetNumber()} ({net}) already joined by "
                        "copper laid before (a board pre-link): left as it is")
            continue
        # the anchor pin first, then the IC's other pins on the same net nearest the cap first (cs_satpower U8: the cap
        # anchored to VSYS5 pin 7 fits only from pin 6, past GND pin 5; same_net_bridges joins 7 to 6)
        sib = sorted((r for r in ic.Pads() if r.GetNumber() != p.GetNumber() and NN.bare(r.GetNetname()) == net
                      and r.IsOnLayer(pcbnew.F_Cu)),
                     key=lambda r: math.dist((TO(r.GetPosition().x), TO(r.GetPosition().y)),
                                             (TO(q.GetPosition().x), TO(q.GetPosition().y))))
        mine = [e for e in esc if e[4] != net]
        ni = NN.find(b, net)
        laid, geo = None, False
        for p in [p] + sib:
            g = PJ.pin_geom(ic, p, net)
            if g is None:
                continue
            geo = True
            laid, w = link_pin(b, ic, p, q, net, g, ni, mine, keep, w_min)
            if laid:
                break
        if not geo:
            failed.append(f"{cap.GetReference()} -> {ic.GetReference()}.{p.GetNumber()} ({net}): no outward axis or room")
            continue
        if laid:
            ln = sum(math.dist(a, c) for a, c in zip(laid[0], laid[0][1:]))
            made.append(f"{cap.GetReference()} -> {ic.GetReference()}.{p.GetNumber()} ({net}) {ln:.2f} mm at {w:.2f} mm"
                        + (f", across the escape strips of {', '.join(laid[1])}" if laid[1] else ""))
        else:
            failed.append(f"{cap.GetReference()} -> {ic.GetReference()}.{p.GetNumber()} ({net}): no candidate fits")
    for line in same_net_bridges(b, sorted({ROLE[r] for r in roles if r in ROLE}), keep, w_min):
        print(line)
    for m in made:
        print("  link", m)
    for f in failed:
        print("  LEFT", f)
    print(f"decap links: {len(made)} laid, {len(failed)} left to the router and power_join")
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(PCB, b)
    print("saved", PCB)


if __name__ == "__main__":
    main()
