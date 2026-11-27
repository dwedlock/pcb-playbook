"""Power fan-out for cs_core (adapted from pcb-ai-playbook reference/scripts/fanout.py): a short stub + through via from
every SMD GND pad (either side) to the L2 GND plane, and from every SMD pad of a rail into that rail's own L5 island
(the via disc must sit inside the island). Large GND pads (exposed pads, module ground pads) get up to four vias round
their edge: no via-in-pad (project rule). Fine-pitch rail pins are skipped: their decoupling caps carry the plane vias.
Board rules from power_patch (list 7 item 10): every via keeps the board's hole-to-hole rule (+ margin) from every other
drill, vias and through-hole/NPTH pads alike, and the class clearance (+ margin) from other nets; vias and stubs stay out
of the rule areas and the placement keep-out boxes (escape lanes) unless the pad itself is allowed in that box.
GND_FANOUT=cluster (gate B, the owner 2026-10-17: "ground pads should automatically connect to the polygon pours, at this
stage there shouldnt be this many vias, all you do is create bottle necks for routing later"): GND pads of one part
within GND_CLUSTER_MM (2.0) of each other share one via, the pour joining the rest; a lone GND pad (a capacitor's) and
every GND pad of a power-stage part (a pad on a HighCurrent or SwitchNode net: converters, FETs, inductors) keep their
own. Default "all": a via from every pad, as before (the routing stage, after the signals).
GND_FANOUT=pins: only board.py POWER_GND_PINS (role, pad) get a fan-out via (the power gate's GND terminals,
cs_ptz); every other GND pad joins the pours and the stitching after routing ties them down.
GND_FANOUT=roles (pour-first GND, board.py GND_POUR_FIRST; gnd_roles.py has the table): a via in each pad over 1 x 1 mm,
a short stub from a fine-pitch IC pin inward to its exposed pad, one via per power-stage or RF pad, one via per
decoupling cap (shared with a GND via already beside its pad), and nothing for every other GND pad: the L1 / L6 GND
pour drawn at gate B joins it (gnd_reach.py checks that and adds a via where it predicts the pour can't).
GND_FANOUT=none: no GND at all (the routing stage's second fan-out on a pour-first board).
All geometry in KiCad page coordinates (mm, y down)."""
import math
import os

import pcbnew

import netnames as NN
import placement as PL
import power_patch as PP
import ve_region_check as VR                 # noqa: E402  cs_io VE side keep-out (list 10 item 10)

MM, TO = pcbnew.FromMM, pcbnew.ToMM
import vias                                 # noqa: E402  fit(): no via under the board's VIA_MIN_HOLE
(VIA_D, VIA_DRILL), STUB_W = vias.fit(0.45, 0.2), 0.25
CLR = 0.2            # placement clearance floor (class clearances + margin raise it: RF50 0.22)
CLR_RF = 0.25        # next to RF50 copper (list 5 item 8: at least 0.2 mm)
RF_NETS = {NN.bare(n) for n in PL.NETCLASSES.get("RF50", {}).get("nets", [])}
EDGE = 0.6
REGION_MARGIN = 0.3
GND_FANOUT = os.environ.get("GND_FANOUT", "all")            # "cluster": one via per group of a part's GND pads
#                                                           "pins": board.py POWER_GND_PINS only
SHARE = 0.4          # mm: a decap's GND pad uses a GND via whose copper is this close to the pad instead of a new one
EP_EDGE = 0.1        # mm: an ep_stub ends this far inside the exposed pad
CLUSTER_MM = float(os.environ.get("GND_CLUSTER_MM", "2.0"))  # pad edge to pad edge within a group
ISLAND_DETOUR = 0.6  # mm: how much further a fan-out via may go to stay out of another rail's island
FINE_MM = 1.0        # mm: the fine search's reach from the pad's edge when no ray finds a spot
FINE_STEP = 0.05     # mm: its grid


def pad_key(ref, bx):
    """A pad's key in gnd_clusters: its part and its centre (module GND pads can share one number)."""
    return ref, round((bx.x0 + bx.x1) / 2, 3), round((bx.y0 + bx.y1) / 2, 3)


def power_gnd_pins():
    """GND_FANOUT=pins: {(ref, pad): vias} of board.py POWER_GND_PINS, the GND pads that keep a fan-out via. An entry is
    (role, pad) or (role, pad, vias): a return pin that carries more than one fan-out via's current (1.0 A for 0.2 mm)
    asks for more (cs_ptz's camera link GND pins, 2.2 A between two pins: 2 each); None = the default (4 on a big pad).
    A pad over 1 x 1 mm takes its vias inside it (the owner 2026-10-18: never a stub to a via beside a big pad), and vias
    already in it (VIPPO) count; a pad number with several squares (a module's centre pad) spreads its vias over them."""
    import board_cfg as BC
    try:
        from design import ROLE
    except ImportError:
        return {}
    return {(ROLE[e[0]], str(e[1])): (e[2] if len(e) > 2 else None) for e in BC.get("POWER_GND_PINS", ())
            if e[0] in ROLE}


def gnd_clusters(b):
    """{pad_key: group id} of GND SMD pads that share one fan-out via: a part's GND pads on one layer chained by
    CLUSTER_MM, groups of two or more only, never on a power-stage part (a pad on a HighCurrent or SwitchNode net) nor
    a board.py POWER_GND_PINS pad (role, pad)."""
    import board_cfg as BC
    power = {NN.bare(n) for c in ("HighCurrent", "SwitchNode") for n in PL.NETCLASSES.get(c, {}).get("nets", [])}
    try:
        from design import ROLE
        own = {(ROLE[r], str(n)) for r, n, *_ in BC.get("POWER_GND_PINS", ()) if r in ROLE}
    except ImportError:
        own = set()
    out = {}
    for fp in b.GetFootprints():
        if any(NN.bare(p.GetNetname()) in power for p in fp.Pads()):
            continue
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            pads = [(p, pad_box(p)) for p in fp.Pads() if NN.bare(p.GetNetname()) == "GND" and p.IsOnLayer(layer)
                    and p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN)
                    and (fp.GetReference(), p.GetNumber()) not in own]
            parent = list(range(len(pads)))

            def root(i):
                while parent[i] != i:
                    parent[i] = parent[parent[i]]
                    i = parent[i]
                return i
            for i, (_p, a) in enumerate(pads):
                for j in range(i):
                    c = pads[j][1]
                    if max(a.x0 - c.x1, c.x0 - a.x1, 0) ** 2 + max(a.y0 - c.y1, c.y0 - a.y1, 0) ** 2 <= CLUSTER_MM ** 2:
                        parent[root(i)] = root(j)
            size = {}
            for i in range(len(pads)):
                size[root(i)] = size.get(root(i), 0) + 1
            for i, (_p, a) in enumerate(pads):
                if size[root(i)] > 1:
                    out[pad_key(fp.GetReference(), a)] = (fp.GetReference(), layer, root(i))
    return out


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


class Box:
    def __init__(self, x0, y0, x1, y1, net=None, layers=()):
        self.x0, self.y0, self.x1, self.y1, self.net, self.layers = x0, y0, x1, y1, net, layers

    def hit_circle(self, x, y, r):
        cx, cy = min(max(x, self.x0), self.x1), min(max(y, self.y0), self.y1)
        return math.hypot(x - cx, y - cy) < r


def pad_box(p):
    bb = p.GetBoundingBox()
    lay = tuple(l for l in (pcbnew.F_Cu, pcbnew.B_Cu) if p.IsOnLayer(l))
    bx = Box(TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom()), NN.bare(p.GetNetname()), lay)
    bx.npth = p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH       # a bare drill: copper keeps the hole clearance from it
    lc = p.GetLocalClearance()                                  # a pad's own clearance (fiducials 0.6 mm) counts too
    lc = lc if isinstance(lc, int) else (lc.value() if lc is not None and hasattr(lc, "value") else 0)
    bx.lclr = TO(lc) + PP.MARGIN if lc else 0.0
    bx.pid = pad_id(p)
    return bx


def pad_id(p):
    """A pad's identity: two fp.Pads() calls give different python objects for the same pad, so `is` never matches."""
    return (p.GetParentFootprint().GetReference(), p.GetNumber(), p.GetPosition().x, p.GetPosition().y)


def spread(squares, n):
    """The n squares of a multi-square pad that carry its vias: the one nearest the centre, then each next the farthest
    from those already chosen (a 3 x 3 centre pad and n = 5: the centre and the four corners). squares: [(x, y, id)]."""
    cx, cy = sum(q[0] for q in squares) / len(squares), sum(q[1] for q in squares) / len(squares)
    pick = [min(squares, key=lambda q: (round(math.hypot(q[0] - cx, q[1] - cy), 3), q[0], q[1]))]
    while len(pick) < min(n, len(squares)):
        pick.append(max((q for q in squares if q not in pick),
                        key=lambda q: (round(min(math.hypot(q[0] - c[0], q[1] - c[1]) for c in pick), 3), -q[0], -q[1])))
    return {q[2] for q in pick}


SKIP = set()


def fanout(b, keepouts=None, regions=None, inside=None, only=None, gnd_roles=None, second_look=True):
    """keepouts: power_patch.keepouts(b) entries (default: computed here - rule areas + escape lanes, list 7 item 10.6).
    Pads in placement.FANOUT_SKIP (role, pad) get no fan-out via: their via is fixed in placement.PRE_VIAS (list 12).
    gnd_roles: {gnd_roles.key_of(pad): role} to use instead of gnd_roles.classify (gnd_reach: a pad the pour can't
    reach gets 'decap'); given, it implies GND_FANOUT=roles."""
    global SKIP
    try:
        import placement as _PL
        from design import ROLE as _R
        SKIP = {(_R[r], n) for r, n in getattr(_PL, "FANOUT_SKIP", ()) if r in _R}
    except ImportError:
        SKIP = set()
    regions = {NN.bare(k): v for k, v in (regions or {}).items()}
    keep = PP.keepouts(b) if keepouts is None else keepouts
    pads = [(p, pad_box(p)) for fp in b.GetFootprints() for p in fp.Pads()
            if p.IsOnCopperLayer() or p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH]
    from escapes import escape_boxes          # signal pin escape channels: kept clear like pads of the signal's net
    pads += [(None, Box(x0, y0, x1, y1, n, tuple(lay))) for x0, y0, x1, y1, n, lay in escape_boxes(b)]
    # (x, y, net, copper radius) of every via; (x, y, drill radius) of every drilled hole: vias and pad holes alike
    vias = [(TO(v.GetPosition().x), TO(v.GetPosition().y), NN.bare(v.GetNetname()), TO(v.GetWidth(pcbnew.F_Cu)) / 2)
            for v in b.GetTracks() if v.GetClass() == "PCB_VIA"]
    holes = [(x, y, TO(v.GetDrillValue()) / 2) for (x, y, _n, _r), v in
             zip(vias, [v for v in b.GetTracks() if v.GetClass() == "PCB_VIA"])]
    holes += [(TO(p.GetPosition().x), TO(p.GetPosition().y), TO(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2)
              for fp in b.GetFootprints() for p in fp.Pads() if p.HasHole()]
    gap = PP.hole_gap()                          # hole to hole + margin (list 7 item 10.1: was 0.35-0.46 mm)
    # (x0, y0, x1, y1, half width, net, layer): every track already on the board (e.g. routed signals) plus our stubs
    stubs = [(TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y), TO(t.GetWidth()) / 2,
              NN.bare(t.GetNetname()), t.GetLayer()) for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]

    floor = [CLR]                     # fine_spot's last try drops it to 0: the class clearance (+ MARGIN) alone

    try:
        tented = PP.vias_tented(b)
    except Exception:
        tented = True

    def clr(net, other):
        return max(CLR_RF if other in RF_NETS else floor[0], PP.pair_clearance(net, other) + PP.MARGIN)

    def clr_via(net, other):
        """A via against other copper: on a board whose vias are not tented the via is exposed copper too, so the
        voltage spacing's pad gap (power_patch.exact_violations: A6) applies, not the masked copper's (B4)."""
        c = clr(net, other)
        return c if tented or not other else max(c, PP.vspace(net, other, "pad") + PP.MARGIN)

    def clr_box(net, bx):
        c = max(clr(net, bx.net), PP.hole_clr()) if getattr(bx, "npth", False) else clr(net, bx.net)
        if hasattr(bx, "pid") and bx.net:
            # a pad is exposed copper: it takes the voltage spacing's pad gap (A6), as exact_violations and DRC do, not
            # the masked copper's (pair_clearance; cs_probe gate B run 13, 2026-11-05: the ground reach's vias for
            # U17.13 and U18.13 went 0.34 and 0.39 mm from the HGATE pads R58.1 and R68.1, where the rule is 0.40), or
            # against a part whose own pins of the two nets sit closer, that part's pin gap (power_patch.part_pin_gap:
            # the rule DRC keeps there; run 15: U10.13's GND via was refused 0.42 mm from U10.14, where it is 0.25)
            g = PP.part_pin_gap(b, bx.pid[0], net, bx.net)
            c = max(c, (PP.vspace(net, bx.net, "pad") if g is None else g) + PP.MARGIN)
        return max(c, getattr(bx, "lclr", 0.0))

    def in_region(x, y, net, margin):
        rr = VIA_D / 2 + margin
        pts = [(x, y)] + [(x + rr * math.cos(k * math.pi / 4), y + rr * math.sin(k * math.pi / 4)) for k in range(8)]
        return any(all(o.Contains(pcbnew.VECTOR2I(MM(px), MM(py))) for px, py in pts) for o in regions.get(net, []))

    def kept_out(x0, y0, x1, y1, r, layer, key):
        """A via (layer None) or a stub on `layer` from (x0, y0) to (x1, y1), half width r, in a keep-out it may not use."""
        for kx0, ky0, kx1, ky1, lays, no_tr, no_via, allow, kind in keep:
            if key in allow or not ((layer is None and no_via) or (layer is not None and no_tr and layer in lays)):
                continue
            if PP._seg_rect(x0, y0, x1, y1, kx0, ky0, kx1, ky1) < r:
                return True
        return False

    def spot_ok(x, y, net, own, key, own_ok=False):
        if net != "GND" and not in_region(x, y, net, REGION_MARGIN):
            return False
        if net == _fill and dead_in(x, y, net):
            dead[0] += 1
            return False
        if VR.seg_blocked(net, x, y, x, y, VIA_D / 2):            # cs_io's VE side and barrier strip (list 10 item 10)
            return False
        if inside and not inside(x, y):
            return False
        oid = pad_id(own) if own_ok else None       # a via in its own big pad (roles): match the pad by identity
        for p, bx in pads:
            if p is own or (oid is not None and getattr(bx, "pid", None) == oid):
                if not own_ok and bx.hit_circle(x, y, VIA_D / 2 + 0.05):   # no via in its own pad (but pads > 1 x 1)
                    return False
                continue
            if bx.hit_circle(x, y, VIA_D / 2 + (0.08 if bx.net == net and not getattr(bx, "npth", False) else clr_box(net, bx))):
                return False
        for vx, vy, vn, vr in vias:
            if vn != net and math.hypot(x - vx, y - vy) < VIA_D / 2 + vr + clr_via(net, vn):
                return False
        for hx, hy, hr in holes:                                  # hole to hole: any two drills, any nets
            if math.hypot(x - hx, y - hy) < VIA_DRILL / 2 + hr + gap:
                return False
        if any(sn != net and seg_dist(x, y, *s[:4]) < VIA_D / 2 + s[4] + clr_via(net, sn) for *s, sn, sl in stubs):
            return False
        return not kept_out(x, y, x, y, VIA_D / 2, None, key)

    def stub_ok(x0, y0, x1, y1, net, own, layer, key):
        if kept_out(x0, y0, x1, y1, STUB_W / 2, layer, key):
            return False
        if VR.seg_blocked(net, x0, y0, x1, y1, STUB_W / 2, layer):
            return False
        n = max(2, int(math.hypot(x1 - x0, y1 - y0) / 0.05))
        for i in range(n + 1):
            x, y = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
            for p, bx in pads:
                if p is not own and (bx.net != net or getattr(bx, "npth", False)) and layer in bx.layers and \
                        bx.hit_circle(x, y, STUB_W / 2 + clr_box(net, bx)):
                    return False
            if any(sn != net and sl == layer and seg_dist(x, y, *s[:4]) < STUB_W / 2 + s[4] + clr(net, sn) for *s, sn, sl in stubs):
                return False
            if any(vn != net and math.hypot(x - vx, y - vy) < STUB_W / 2 + vr + clr_via(net, vn) for vx, vy, vn, vr in vias):
                return False
        return True

    done = skipped = shared = 0
    skipped_list = []
    skipped_keys = set()
    cluster = gnd_clusters(b) if GND_FANOUT == "cluster" else {}
    pins = power_gnd_pins() if GND_FANOUT == "pins" else None
    poured = in_pads = 0                            # GND_FANOUT=pins: GND pads left to the pours, vias put in pads
    necked = []                                     # pins: big pads whose via found no room inside (a neck instead)
    chosen = {}                                     # pins: {(ref, pad): pad ids} of a multi-square pad's squares
    for (ref, num), n in (pins or {}).items():
        fp = b.FindFootprintByReference(ref)
        sq = [(TO(q.GetPosition().x), TO(q.GetPosition().y), pad_id(q)) for q in (fp.Pads() if fp else [])
              if q.GetNumber() == num]
        if len(sq) > 1:
            chosen[(ref, num)] = spread(sq, n or 1)

    mode = "roles" if gnd_roles is not None else GND_FANOUT
    if mode == "roles" and gnd_roles is None:
        import gnd_roles as GR
        gnd_roles = GR.classify(b)
    rc = {}                                         # roles mode: what each GND pad got
    # other rails' islands (not the background fill): a via whose clearance disc reaches into one notches or perforates
    # it, and a few side by side neck it down (cs_probe 2026-10-31, the owner: four TVS GND vias across the PT_VOUT island;
    # two decap GND vias notching the VSYS and VSYS_BB strips). island_necks.py checks the result at gate B.
    try:
        _fill = NN.bare(PP.stack().get("power_fill") or "")
    except Exception:                               # noqa: BLE001  a board without stack(): no islands to keep
        _fill = ""
    foreign = [(n, o) for n, outs in regions.items() if n != _fill for o in outs]
    moved = [0]
    fine = [0]                                       # pads placed by fine_spot
    dead = [0]                                       # background-rail spots refused inside another rail's island

    def dead_in(x, y, net):
        """A via of the island layer's background rail (stack power_fill) whose centre is inside another rail's island
        joins nothing there: the island fills round it and the background never reaches it. The background's region is
        its zone's outline, the whole board, so in_region passes it (cs_probe gate B run 19, 2026-11-05: U37.13's 3V3
        via sat in the AVDD island round pin 12, dead, and the pin's piece was left open). A spot near an island's edge,
        centre outside, still touches the background and stays a preference (intrudes, below)."""
        v = pcbnew.VECTOR2I(MM(x), MM(y))
        return any(n != net and o.Contains(v) for n, o in foreign)

    def intrudes(x, y, net):
        r = MM(VIA_D / 2 + CLR + 0.05)
        return any(n != net and o.Collide(pcbnew.VECTOR2I(MM(x), MM(y)), r) for n, o in foreign)

    def in_pad(p, own, net, key, layer, want=None):
        """Vias inside a pad over 1 x 1 mm: one at the centre, four (2 x 2) in a pad 2 mm or more across. With other
        rails' islands on the board, spots clear of them come first (cs_obd 2026-11-02: the MCP2518FD's exposed-pad
        via sat in the 3V3_MAIN corridor under it and necked it to 0.45 mm); only a pad with no clear spot keeps the
        old choice, and island_necks.py then judges it. want: at most this many (GND_FANOUT=pins), else every spot."""
        px, py = (own.x0 + own.x1) / 2, (own.y0 + own.y1) / 2
        w, h = own.x1 - own.x0, own.y1 - own.y0
        spots = [(px, py)] if min(w, h) < 2.0 else [(px + sx * w / 4, py + sy * h / 4) for sx in (-1, 1) for sy in (-1, 1)]
        # no via at the standard spots: on a two-sided board a part on the other side often sits under the pad's
        # centre (cs_obd: 7 of 36 big GND pads). Take the free spot nearest the centre with the via's copper still
        # inside the pad, before any neck (the owner 2026-10-18: big pads take their via in the pad, never a stub)
        k, m = 0.05, VIA_D / 2
        nx, ny = int((w / 2 - m) / k), int((h / 2 - m) / k)
        grid = [(vx, vy) for _d, vx, vy in sorted((math.hypot(i * k, j * k), px + i * k, py + j * k)
                                                  for i in range(-nx, nx + 1) for j in range(-ny, ny + 1))]

        def place(cands, clear, limit):
            got = 0
            for vx, vy in cands:
                if got >= limit:
                    break
                if spot_ok(vx, vy, net, p, key, own_ok=True) and not (clear and intrudes(vx, vy, net)):
                    add_via(b, (vx, vy), net, (vx, vy), layer)
                    vias.append((vx, vy, net, VIA_D / 2))
                    holes.append((vx, vy, VIA_DRILL / 2))
                    got += 1
            return got

        n = len(spots) if want is None else min(want, len(spots))
        if foreign:
            got = place(spots, True, n) or place(grid, True, 1)
            if got:
                return got
        return place(spots, False, n) or place(grid[1:], False, 1)

    def ep_stub(fp, p, own, layer):
        """A stub from a fine-pitch pin straight inward to the part's exposed pad, checked exactly (half the pin's
        width, so it keeps the pins' own gap to its neighbours)."""
        ep = [q for q in fp.Pads() if q is not p and NN.bare(q.GetNetname()) == "GND" and q.GetBoundingBox().Contains(fp.GetPosition())]
        if not ep:
            return False
        e = pad_box(ep[0])
        px, py = (own.x0 + own.x1) / 2, (own.y0 + own.y1) / 2
        ex, ey = (e.x0 + e.x1) / 2, (e.y0 + e.y1) / 2
        # half the pin's width, but at least the board's 0.127 mm connection width (a 0.1 mm dogleg warned at its
        # corner), rounded so 0.1 is not 0.0999999 (DRC track_width)
        w = round(min(STUB_W, max(0.13, min(own.x1 - own.x0, own.y1 - own.y0) / 2)), 4)
        along_x = own.x1 - own.x0 > own.y1 - own.y0     # a pin along x: the stub runs along x into the pad
        # (u, v): u along the pin into the body, v across it; a pin past the exposed pad's span (a QFN's corner pins:
        # cs_probe's RP2350 pins 62 / 65) goes in past its pad's inner end, then 45 degrees onto the pad's span
        if along_x:
            pu, pv, eu0, eu1, ev0, ev1, inner = px, py, e.x0, e.x1, e.y0, e.y1, (own.x0 if ex < px else own.x1)
        else:
            pu, pv, eu0, eu1, ev0, ev1, inner = py, px, e.y0, e.y1, e.x0, e.x1, (own.y0 if ey < py else own.y1)
        sgn = 1 if (ex if along_x else ey) > pu else -1
        edge = eu0 + EP_EDGE if sgn > 0 else eu1 - EP_EDGE
        if ev0 + w <= pv <= ev1 - w:
            path = [(pu, pv), (edge, pv)]
        else:
            vt = min(max(pv, ev0 + w + 0.05), ev1 - w - 0.05)
            u1 = inner + sgn * 0.15                     # clear of the pin row's inner ends
            u2 = u1 + sgn * abs(vt - pv)
            if sgn * (edge - u1) <= 0:
                return False
            path = [(pu, pv), (u1, pv), (u2, vt)] + ([(edge, vt)] if sgn * (edge - u2) > 0 else [])
        if not along_x:
            path = [(v, u) for u, v in path]
        segs = []
        for (x0, y0), (x1, y1) in zip(path, path[1:]):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0))); t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
            t.SetWidth(MM(w)); t.SetLayer(layer); t.SetNet(NN.find(b, "GND"))
            b.Add(t)
            segs.append(t)
        if PP.exact_violations(b, segs, "GND", keep=keep):
            for t in segs:
                b.Delete(t)
            return False
        for (x0, y0), (x1, y1) in zip(path, path[1:]):
            stubs.append((x0, y0, x1, y1, w / 2, "GND", layer))
        return True

    def share(p, own, net, key, layer):
        """A decap's GND pad: a GND via already beside it (another cap's) takes it, with a stub when one is needed."""
        for vx, vy, vn, vr in vias:
            if vn != net or not own.hit_circle(vx, vy, vr + SHARE):
                continue
            sx, sy = min(max(vx, own.x0), own.x1), min(max(vy, own.y0), own.y1)
            ex, ey = vx, vy
            dx, dy = abs(vx - sx), abs(vy - sy)
            if math.hypot(dx, dy) > vr and min(dx, dy, abs(dx - dy)) > 0.01:
                # the stub keeps to H, V or 45 degrees (copper style): straight across to the via's copper
                if dy < vr - 0.03:
                    ex, ey = vx, sy
                elif dx < vr - 0.03:
                    ex, ey = sx, vy
                else:
                    continue
            if math.hypot(dx, dy) <= vr or stub_ok(sx, sy, ex, ey, net, p, layer, key):
                if math.hypot(vx - sx, vy - sy) > vr:
                    add_track(b, (sx, sy), (ex, ey), net, layer)
                    stubs.append((sx, sy, ex, ey, STUB_W / 2, net, layer))
                return True
        return False
    served = set()                                  # GND groups that have their via
    for fp in b.GetFootprints():
        fc = fp.GetPosition()
        for p in fp.Pads():
            net = NN.bare(p.GetNetname())        # region keys are bare names (list 5 item 7)
            smd = p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN)
            if not smd or not (net == "GND" or net in regions):
                continue
            key = (fp.GetReference(), p.GetNumber())
            if only is not None and f"{key[0]}.{key[1]}" not in only:   # only these pads
                continue
            if key in SKIP:                                 # placement.FANOUT_SKIP: a pad with its own fixed via
                continue
            layer = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
            own = pad_box(p)
            if own.x1 - own.x0 < 0.01:
                continue
            px, py = TO(p.GetPosition().x), TO(p.GetPosition().y)
            bw, bh = own.x1 - own.x0, own.y1 - own.y0
            if net != "GND" and min(bw, bh) < 0.4:
                continue                                    # fine-pitch rail pin: its decoupling cap carries the via
            want = 4 if (net == "GND" and bw * bh > 4.0) else 1
            if net == "GND" and pins is not None:
                if key not in pins or (key in chosen and pad_id(p) not in chosen[key]):
                    poured += 1                     # the pour joins it; stitching after routing ties it down
                    continue
                want = 1 if key in chosen else (pins[key] or want)
                have = sum(1 for vx, vy, vn, _ in vias if vn == net and own.x0 < vx < own.x1 and own.y0 < vy < own.y1)
                if have >= want:                    # its VIPPO array is in already
                    continue
                want -= have
                if min(bw, bh) > 1.0:               # a big pad: its vias go inside it, never on a neck beside it
                    got = in_pad(p, own, net, key, layer, want)
                    done += got
                    in_pads += got
                    if got >= want:
                        continue
                    want -= got
                    necked.append(f"{key[0]}.{key[1]}")
            if net == "GND" and mode == "none":
                continue
            if net == "GND" and mode == "roles":
                import gnd_roles as GR
                role = gnd_roles.get(GR.key_of(p), "pour")
                if role == "pour":
                    rc["pour"] = rc.get("pour", 0) + 1
                    continue
                if role == "in_pad" and (n := in_pad(p, own, net, key, layer)):
                    rc["in_pad"] = rc.get("in_pad", 0) + 1
                    done += n
                    continue
                if role == "in_pad":
                    # no spot in the pad at all (a part or drill on the other side under all of it): the pour joins the
                    # pad, never a neck to a via beside it (the owner 2026-10-18); gnd_reach checks it as a pour pad
                    rc["in_pad -> pour"] = rc.get("in_pad -> pour", 0) + 1
                    continue
                if role == "ep_stub" and ep_stub(fp, p, own, layer):
                    rc["ep_stub"] = rc.get("ep_stub", 0) + 1
                    continue
                if role == "decap" and share(p, own, net, key, layer):
                    rc["decap shared"] = rc.get("decap shared", 0) + 1
                    continue
                rc[role if role in ("power", "rf", "decap") else role + " fallback"] = \
                    rc.get(role if role in ("power", "rf", "decap") else role + " fallback", 0) + 1
                want = 1
            cid = cluster.get(pad_key(key[0], own)) if net == "GND" else None
            if cid is not None:
                if cid in served:                   # the group's via is in: the pour joins this pad
                    shared += 1
                    continue
                want = 1
            got = 0
            ox, oy = px - TO(fc.x), py - TO(fc.y)
            dirs = []
            if abs(ox) > 0.05 or abs(oy) > 0.05:
                a = math.atan2(oy, ox)
                dirs.append((math.cos(a), math.sin(a)))
                dirs.append((math.copysign(1, ox), 0) if abs(ox) >= abs(oy) else (0, math.copysign(1, oy)))
            dirs += [(1, 0), (-1, 0), (0, 1), (0, -1), (0.7071, 0.7071), (-0.7071, 0.7071), (0.7071, -0.7071), (-0.7071, -0.7071)]
            def first_spot(dx, dy, max_d=None):
                """The first legal spot along (dx, dy): (d, vx, vy, sx, sy) or None."""
                for step in range(0, 30):
                    hx, hy = bw / 2 * abs(dx), bh / 2 * abs(dy)
                    d = max(hx, hy) + VIA_D / 2 + 0.1 + step * 0.1
                    if max_d is not None and d > max_d + 1e-9:
                        return None
                    vx, vy = px + dx * d, py + dy * d
                    # stub from where an H, V or 45 degree line from the via meets the pad's box (keeps big pads'
                    # stubs short); a spot with no such stub is skipped (demo5v rev B: J1's GND stubs ran from the
                    # pad's corner at 51 and 82 degrees, failing finish's every-track H/V/45 check after gate B)
                    st = stub_from(vx, vy)
                    if st is None:
                        continue
                    sx, sy = st
                    if spot_ok(vx, vy, net, p, key) and stub_ok(sx, sy, vx, vy, net, p, layer, key):
                        return d, vx, vy, sx, sy
                return None
            def stub_from(vx, vy):
                """Where an H, V or 45 degree stub from the via's centre meets the pad's box, or None."""
                if own.y0 <= vy <= own.y1:
                    return (own.x1 if vx > own.x1 else own.x0), vy
                if own.x0 <= vx <= own.x1:
                    return vx, (own.y1 if vy > own.y1 else own.y0)
                ux = 1 if vx > own.x1 else -1                      # a corner region: 45 degrees back to the box
                uy = 1 if vy > own.y1 else -1
                t = max(abs(vx - (own.x1 if ux > 0 else own.x0)), abs(vy - (own.y1 if uy > 0 else own.y0)))
                sx, sy = vx - ux * t, vy - uy * t
                if own.x0 - 1e-6 <= sx <= own.x1 + 1e-6 and own.y0 - 1e-6 <= sy <= own.y1 + 1e-6:
                    return sx, sy
                return None

            def fine_spot():
                """No ray found a spot (10 directions from the pad's centre, 0.1 mm steps): the nearest spot on a FINE_STEP
                grid within FINE_MM of the pad's edge with an H, V or 45 degree stub to the pad, clear of other rails'
                islands where any such spot exists (cs_probe 2026-11-05: C34.2 and C49.2, decaps beside fan-out via
                rows, had clean spots 0.3 mm off their pads' corners, between the rays). First with the fan-out's own
                clearance floor (CLR), then with the board's rules alone: each class clearance (and cross-class rule)
                plus MARGIN, as power_patch.exact_violations checks gate B's copper (U42.2: its one spot was 0.17 mm
                from an escape lane, under the 0.2 floor)."""
                k = int(math.ceil((max(bw, bh) / 2 + FINE_MM) / FINE_STEP))
                cands = []
                for i in range(-k, k + 1):
                    for j in range(-k, k + 1):
                        vx, vy = px + i * FINE_STEP, py + j * FINE_STEP
                        d = math.hypot(max(own.x0 - vx, 0, vx - own.x1), max(own.y0 - vy, 0, vy - own.y1))
                        if VIA_D / 2 + 0.05 <= d <= FINE_MM:
                            cands.append((bool(foreign) and intrudes(vx, vy, net), d, vx, vy))
                cands.sort()
                try:
                    for fl in (CLR, 0.0):
                        floor[0] = fl
                        for _in, d, vx, vy in cands:
                            st = stub_from(vx, vy)
                            if st and spot_ok(vx, vy, net, p, key) and stub_ok(st[0], st[1], vx, vy, net, p, layer, key):
                                return d, vx, vy, st[0], st[1]
                finally:
                    floor[0] = CLR
                return None
            for dx, dy in dirs + [(None, None)]:
                if got >= want:
                    break
                if dx is None:                    # every ray failed: the fine search, for a pad that has no via yet
                    sp = fine_spot() if not got else None
                    if sp:
                        fine[0] += 1
                else:
                    sp = first_spot(dx, dy)
                if dx is not None and sp and foreign and intrudes(sp[1], sp[2], net):
                    # in another rail's island: a spot clear of every island, at most ISLAND_DETOUR mm further out
                    # in any direction, wins (a decap's via stays close to its pad)
                    for ex, ey in dirs:
                        alt = first_spot(ex, ey, sp[0] + ISLAND_DETOUR)
                        if alt and not intrudes(alt[1], alt[2], net):
                            sp = alt
                            moved[0] += 1
                            break
                if sp:
                    _d, vx, vy, sx, sy = sp
                    add_via(b, (vx, vy), net, (sx, sy), layer)
                    vias.append((vx, vy, net, VIA_D / 2))
                    holes.append((vx, vy, VIA_DRILL / 2))
                    stubs.append((sx, sy, vx, vy, STUB_W / 2, net, layer))
                    got += 1
            if got:
                done += got
                if cid is not None:
                    served.add(cid)
            else:
                skipped += 1
                skipped_list.append(f"{fp.GetReference()}.{p.GetNumber()}({net})")
                skipped_keys.add(f"{fp.GetReference()}.{p.GetNumber()}")
    print(f"fanout: {done} vias, {skipped} pads without room: {skipped_list[:40]}{' ...' if len(skipped_list) > 40 else ''}"
          + (f"; {shared} GND pads share a group's via (GND_FANOUT=cluster)" if cluster else "")
          + (f"; {poured} GND pads left to the pours, {in_pads} vias in big pads (GND_FANOUT=pins)"
             + (f"; NO ROOM IN THE PAD, necked instead: {necked}" if necked else "") if pins is not None else "")
          + (f"; GND pads by role (GND_FANOUT=roles): {rc}" if mode == "roles" else "")
          + ("; no GND (GND_FANOUT=none)" if mode == "none" else "")
          + (f"; {moved[0]} via(s) moved out of another rail's island" if moved[0] else "")
          + (f"; {fine[0]} pad(s) placed by the fine search" if fine[0] else "")
          + (f"; {dead[0]} {_fill} spot(s) refused inside another rail's island (no {_fill} there)" if dead[0] else ""))
    if second_look and skipped_keys:
        # a second look at the pads left without room, every other pad's via now in: a neighbour's GND via beside one
        # serves it (share), and the fine search sees the board as it now stands (cs_probe 2026-11-05: C19.2 and C32.2
        # wanted the one spot between them; C19 came first, found it too tight for a via of its own and was left,
        # before C32's via went in beside it)
        print(f"fanout: a second look at {len(skipped_keys)} pad(s) without room")
        return fanout(b, keepouts=keep, regions=regions, inside=inside, only=skipped_keys, gnd_roles=gnd_roles,
                      second_look=False)
    return skipped_list


def add_track(b, a, c, net, layer, w=None):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1]))); t.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))
    t.SetWidth(MM(w or STUB_W)); t.SetLayer(layer); t.SetNet(NN.find(b, net))
    b.Add(t)
    return t


def add_via(b, spot, net, frm, layer):
    ni = NN.find(b, net)
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(spot[0]), MM(spot[1])))
    v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL)); v.SetNet(ni)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    b.Add(v)
    if math.hypot(spot[0] - frm[0], spot[1] - frm[1]) > 0.01:
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(MM(frm[0]), MM(frm[1]))); t.SetEnd(v.GetPosition())
        t.SetWidth(MM(STUB_W)); t.SetLayer(layer); t.SetNet(ni)
        b.Add(t)
