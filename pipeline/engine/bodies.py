"""No copper under an IC's body (the owner 2026-11-04, cs_probe: "please dont route underbody where possible. All ICs can be
routed ontop, it might just need some of the supporting components nudged outward").

An IC's core is the part of its body (the footprint's Fab outline, else its courtyard) inside its edge pads: each pad
on the body's edge pushes the core's edge on its side back to the pad's inner end (its long axis tells the side, as
escapes.py's strips), so the core holds no pad of the IC but its centre pads (an exposed pad, a module's ground
field). Every reference starting with board.BODY_PREFIXES (default "U") with 4 or more pads has one.

The routers keep new copper out of the cores (board.NO_UNDER_BODY = True): local_links (tracks and vias), the scripted
RF / crystal / switch router and the route stage's A* tail (power_join obstacles), Freerouting (a DSN keepout on the
core's side, which takes vias too) and gate B's power joins (power_join's rounds and group_join, power_join.CORES:
obstacles for the A* and hits() in the exact check; cs_probe 2026-11-14: the corrected board's gate B joined 3V3_S3 by
17.1 mm of L1 under the ESP32-S3 module and AVDD by 6.0 mm and a via under U9, where a via beside the body and the
other side's layer would do). Exempt from an IC's core: the nets of its centre pads (a QFN's GND pins to its
exposed pad) and any net on two or more of its pads (a USBLC6's flow-through line from pin 1 to pin 6, paralleled
supply pins). Freerouting has no per-net keepout: its keepout covers the whole core, and a same-net pin pair under the
body is laid before it (local_links) or by the route stage's A* tail.

`python bodies.py <pcb> [report.txt]` lists the copper that is in a core all the same (gate A's fan-out, pre-links,
power copper, older runs): per IC, the nets, the track length inside and the vias. A report, never a fail: what is
left there is listed for the owner (board RUN_LOG). KiCad page coordinates (mm, y down)."""
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import netnames as NN      # noqa: E402

TO = pcbnew.ToMM
CENTRE = 0.6               # a pad whose centre is within this share of the body's half size is a centre pad
MIN_CORE = 0.1             # mm: a core narrower than this is dropped (no room under the body anyway)


def enabled():
    try:
        import board_cfg as BC
        return bool(BC.get("NO_UNDER_BODY", False))
    except Exception:
        return False


def _prefixes():
    try:
        import board_cfg as BC
        return tuple(BC.get("BODY_PREFIXES", ("U",)))
    except Exception:
        return ("U",)


def _box(fp, fab, crt):
    xs, ys = [], []
    for it in fp.GraphicalItems():
        if it.GetLayer() == fab and it.Type() == pcbnew.PCB_SHAPE_T:
            bb = it.GetBoundingBox()
            xs += [TO(bb.GetLeft()), TO(bb.GetRight())]
            ys += [TO(bb.GetTop()), TO(bb.GetBottom())]
    if xs:
        return min(xs), min(ys), max(xs), max(ys)
    cy = fp.GetCourtyard(crt)
    if cy.OutlineCount():
        bb = cy.BBox()
        return TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
    return None


def cores(b, prefixes=None):
    """[{ref, box: (x0, y0, x1, y1) mm, layer, exempt: {bare nets}, pairs: bool}] for every IC (module docstring)."""
    prefixes = tuple(prefixes or _prefixes())
    try:
        from power_patch import POWER
        power = {NN.bare(n) for n in POWER}
    except Exception:
        power = set()
    out = []
    for fp in b.GetFootprints():
        ref = fp.GetReference()
        pads = [p for p in fp.Pads() if p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN)]
        if not ref.startswith(prefixes) or len(pads) < 4:
            continue
        bottom = fp.GetLayer() == pcbnew.B_Cu
        box = _box(fp, pcbnew.B_Fab if bottom else pcbnew.F_Fab, pcbnew.B_CrtYd if bottom else pcbnew.F_CrtYd)
        if box is None:
            continue
        x0, y0, x1, y1 = box
        cx, cy, hw, hh = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
        k = [x0, y0, x1, y1]
        centre_nets, count = set(), {}
        for p in pads:
            bb = p.GetBoundingBox()
            px0, py0, px1, py1 = TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
            px, py = (px0 + px1) / 2, (py0 + py1) / 2
            n = NN.bare(p.GetNetname()) if p.GetNetname() else ""
            if n and not n.startswith("unconnected-"):
                count[n] = count.get(n, 0) + 1
            if abs(px - cx) < CENTRE * hw and abs(py - cy) < CENTRE * hh:
                if n:
                    centre_nets.add(n)
                continue
            if px1 <= k[0] or px0 >= k[2] or py1 <= k[1] or py0 >= k[3]:
                continue                       # wholly outside what is left of the core
            if (px1 - px0) >= (py1 - py0):     # long axis horizontal: a west or east edge pad
                if px < cx:
                    k[0] = max(k[0], px1)
                else:
                    k[2] = min(k[2], px0)
            else:
                if py < cy:
                    k[1] = max(k[1], py1)
                else:
                    k[3] = min(k[3], py0)
        if k[2] - k[0] < MIN_CORE or k[3] - k[1] < MIN_CORE:
            continue
        multi = {n for n, c in count.items() if c >= 2}
        out.append(dict(ref=ref, box=tuple(k), layer=pcbnew.B_Cu if bottom else pcbnew.F_Cu,
                        exempt=centre_nets | multi, pairs=bool({n for n in multi - centre_nets if n not in power})))
    return out


def extra(cs, net, layers, grow):
    """power_join.EXTRA obstacles: every core on one of `layers` that does not exempt `net`, grown by `grow` mm."""
    n = NN.bare(net)
    return [(c["layer"], None, ("rect",) + c["box"] + (grow,)) for c in cs if c["layer"] in layers and n not in c["exempt"]]


def extra_vb(cs, net, grow):
    """power_join.EXTRA_VB via obstacles: every core (either side: a through via is under both) not exempting `net`."""
    n = NN.bare(net)
    return [(None, ("rect",) + c["box"] + (grow,)) for c in cs if n not in c["exempt"]]


def dsn_keepouts(b, names):
    """Freerouting keepouts, one per core (DSN text). Freerouting has no per-net keepout: a pin pair of one net under
    the body (a USBLC6's flow-through line) is laid before it (local_links), and the route stage's A* tail (exempt
    nets, extra()) takes what it leaves."""
    ko = ""
    for c in cores(b):
        nm = names.get("B.Cu" if c["layer"] == pcbnew.B_Cu else "F.Cu")
        if not nm:
            continue
        x0, y0, x1, y1 = c["box"]
        ko += f'    (keepout "body" (rect {nm} {round(x0 * 1000)} {round(-y1 * 1000)} {round(x1 * 1000)} {round(-y0 * 1000)}))\n'
    return ko


def _inside(c, x, y):
    x0, y0, x1, y1 = c["box"]
    return x0 < x < x1 and y0 < y < y1


def _in_core(cs, t, n):
    """[(ref, 'via' | 'track', mm inside)]: the cores holding item t (bare net n) by the report's rule: a via's centre
    inside a core of either side, a track 0.05 mm or more inside a core on its own layer; cores exempting n skipped."""
    if t.GetClass() == "PCB_VIA":
        x, y = TO(t.GetPosition().x), TO(t.GetPosition().y)
        return [(c["ref"], "via", 0.0) for c in cs if n not in c["exempt"] and _inside(c, x, y)]
    if t.GetClass() != "PCB_TRACK":
        return []
    out = []
    ax, ay, bx, by = TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y)
    L = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
    k = max(2, int(L / 0.02))
    for c in cs:
        if c["layer"] != t.GetLayer() or n in c["exempt"]:
            continue
        x0, y0, x1, y1 = c["box"]
        if max(ax, bx) <= x0 or min(ax, bx) >= x1 or max(ay, by) <= y0 or min(ay, by) >= y1:
            continue
        d = sum(1 for i in range(k + 1) if _inside(c, ax + (bx - ax) * i / k, ay + (by - ay) * i / k)) * L / k
        if d >= 0.05:
            out.append((c["ref"], "track", round(d, 2)))
    return out


def under(b, cs=None):
    """{ref: [(net, 'track' mm inside | 'via', ...)]}: copper of a non-exempt net inside a core."""
    cs = cores(b) if cs is None else cs
    out = {}
    for t in b.GetTracks():
        n = NN.bare(t.GetNetname())
        for ref, kind, d in _in_core(cs, t, n):
            out.setdefault(ref, []).append((n, kind, d))
    return out


def hits(cs, items, net):
    """The exact check of gate B's joins (power_join.CORES): a description for each of the new tracks and vias of
    `net` among `items` that sits in a core not exempting it, by the report's rule; empty when none does."""
    n = NN.bare(net)
    return [f"{kind} of {n} under {ref}'s body" + (f" ({d:.2f} mm)" if kind == "track" else "")
            for t in items for ref, kind, d in _in_core(cs, t, n)]


def report(b):
    """Text lines: per IC, the nets with copper in its core."""
    rows = under(b)
    lines = []
    for ref in sorted(rows, key=lambda r: (len(r), r)):
        by = {}
        for n, kind, d in rows[ref]:
            v = by.setdefault(n, [0.0, 0])
            if kind == "via":
                v[1] += 1
            else:
                v[0] += d
        lines.append(f"{ref}: " + ", ".join(f"{n} {mm:.1f} mm" + (f" + {nv} via(s)" if nv else "")
                                           for n, (mm, nv) in sorted(by.items())))
    lines.append(f"{len(rows)} IC(s) with other copper under the body")
    return lines


def main():
    from kio import load_board
    b = load_board(sys.argv[1])
    lines = report(b)
    print("\n".join(lines))
    if len(sys.argv) > 2:
        os.makedirs(os.path.dirname(os.path.abspath(sys.argv[2])), exist_ok=True)
        open(sys.argv[2], "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
