"""Pour-first GND (process/GND_POUR_FIRST.md, the owner 2026-10-18: "Think hard about how we can capture this earlier in the
power routing so that we dont end up with the messy GND tracks and vias"): how each GND pad joins ground, decided once
at gate B and read by the fan-out (fanout2 GND_FANOUT=roles), the reach check and ground map (gnd_reach.py) and the
finish tidy (gnd_tidy.py). One rule per SMD GND pad, the first that applies:

  in_pad   a pad over 1 x 1 mm (exposed pads, module ground, shields, big caps), or an exposed pad 1 mm across under its
           part's centre (is_ep): a via in the pad (the owner's standing rule). IPC check 1 (docs/11, the owner 2026-11-03:
           "Apply fully"): on a board under 6 layers whose order leaves vias open (no "filled and capped" in
           FAB_SETTINGS), only an exposed pad under its part's centre keeps its via (IPC-7093 allows open thermal vias
           there); any other big pad goes on down this list (NAV54L: the SAM-M10Q's nine GND pads, the XIAO's two, the
           JST tab), so its via sits beside the pad or the pour joins it
  ep_stub  a fine-pitch IC pin on a part with a GND pad over 1 x 1 mm: a short stub inward to that pad, no via
  power    a power-stage part (a source or a GND-path part of the power gate's paths, a pad on a HighCurrent or
           SwitchNode net) or a board.py POWER_GND_PINS pad: its own via, as before (the power gate's return paths)
  rf       a pad of a part with an RF50 pad, or within RF_R of RF50 copper: its own via, as before
  decap    a capacitor's GND pad whose other pad is on another net: one via beside the pad end; caps whose GND pads
           sit close share one
  pour     everything else (resistors, diodes, switches, crystal case pins, connector pins, IC pins at a row end):
           no via, no track, the L1 / L6 GND pour joins it (gnd_reach adds a via where it predicts it can't)

board.py GND_POUR_FIRST = True switches a board to it (pcb.py: gate B fan-out, GND pours and the reach check; route:
no GND in Freerouting's planes pass, no GND in the second fan-out; the tidy stage). Boards with an approved gate B keep
their copper. Run as a script for a list:  python gnd_roles.py <board.kicad_pcb>"""
import collections
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import board_cfg as BC                                        # noqa: E402
import netnames as NN                                         # noqa: E402

TO = pcbnew.ToMM
NET = "GND"
BIG = 1.0            # mm: a pad over BIG x BIG takes its via in the pad
FINE = 0.4           # mm: a pin narrower than this is fine pitch (ep_stub candidate)
RF_R = 1.0           # mm: a GND pad this close to RF50 copper is RF ground
SINK_A = 0.5         # A: a power gate sink drawing this much is a power-stage part too (cs_cam's speaker amp, 1 A) ...
MODULE_PINS = 3      # ... unless it has more GND pads than this (a module: the pour joins them, the owner 2026-10-18)
ROLES = ("in_pad", "ep_stub", "power", "rf", "decap", "pour")


def pour_first():
    return bool(BC.get("GND_POUR_FIRST", False))


def pad_dims(p):
    s = p.GetSize(pcbnew.F_Cu)
    return TO(s.x), TO(s.y)


def is_big(p):
    """An SMD pad over BIG x BIG mm (rotation does not change the pad's own size)."""
    w, h = pad_dims(p)
    return w > BIG and h > BIG


def is_ep(p):
    """An exposed pad of exactly 1 mm across (TVS2200's WSON-6: 1.0 x 1.6 mm), which is_big leaves out: under the
    part's centre it takes the via and its part's fine pins stub to it (cs_probe 2026-10-31: D4's four GND pads each got
    their own via, a row across the PT_VOUT island). Checked against the part centre by the caller."""
    w, h = pad_dims(p)
    return min(w, h) >= BIG - 1e-6 and max(w, h) > BIG


def open_vias_banned(b):
    """True when a via left in a big pad would fail IPC check 1 (via_in_pad.py): a board under 6 layers, an order that
    does not fill and cap vias, and the IPC checks not switched off."""
    import ipc_rules as IPC
    return IPC.mode() != "off" and b.GetCopperLayerCount() < 6 and not IPC.vias_filled()


def smd(p):
    return p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN)


def _class_nets(*classes):
    import placement as PL
    return {NN.bare(n) for c in classes for n in PL.NETCLASSES.get(c, {}).get("nets", [])}


def power_refs(b):
    """References of the power-stage parts: the source terminals of every power gate path, both ends of the GND paths,
    and any part with a pad on a HighCurrent or SwitchNode net (converters, FETs, inductors)."""
    try:
        from design import ROLE
    except ImportError:
        ROLE = {}
    roles, rails, heavy = set(), set(), set()
    try:
        import power_paths
        for path in getattr(power_paths, "PATHS", []):
            rails.add(NN.bare(path["net"]))
            roles |= {r for r, _n in path["src"]}
            for _l, snk, amps in path["sinks"]:
                if NN.bare(path["net"]) == NET:
                    roles |= {r for r, _n in snk}
                elif amps >= SINK_A:
                    heavy |= {r for r, _n in snk}
    except ImportError:
        pass
    refs = {ROLE[r] for r in roles if r in ROLE}
    # a heavy sink with a few GND pins (a speaker amp) is power stage; a module's many GND pins stay on the pour (the owner)
    for fp in b.GetFootprints():
        if fp.GetReference() in {ROLE[r] for r in heavy if r in ROLE} and \
                sum(1 for p in fp.Pads() if NN.bare(p.GetNetname()) == NET) <= MODULE_PINS:
            refs.add(fp.GetReference())
    # GND itself can sit in HighCurrent (cs_probe: the 5.5 A pass-through return): then every part with a GND pad would
    # count as power stage (295 of cs_probe's parts did)
    sw = _class_nets("HighCurrent", "SwitchNode") - {NET}
    rf = _class_nets("RF50")                 # an RF match's inductor (27 nH) is not a switch node
    # a switch node by topology (cs_cam keeps them in the Power class): an inductor pad's net that is not a power
    # gate rail (LX, the charger's SW, a buck-boost's L1 / L2, a boost's switch)
    for fp in b.GetFootprints():
        if fp.GetReference().startswith("L") and len(list(fp.Pads())) == 2:
            sw |= {NN.bare(p.GetNetname()) for p in fp.Pads() if p.GetNetname() and NN.bare(p.GetNetname()) not in rails
                   and NN.bare(p.GetNetname()) != NET and NN.bare(p.GetNetname()) not in rf}
    for fp in b.GetFootprints():
        if any(NN.bare(p.GetNetname()) in sw for p in fp.Pads()):
            refs.add(fp.GetReference())
    return refs


def power_pins():
    """(ref, pad) of board.py POWER_GND_PINS."""
    try:
        from design import ROLE
    except ImportError:
        return set()
    return {(ROLE[r], str(n)) for r, n, *_ in BC.get("POWER_GND_PINS", ()) if r in ROLE}


def classify(b):
    """{(ref, pad number, x nm, y nm): role} for every SMD GND pad on an outer layer (module GND pads can share a
    number, so the key carries the position). The VIPPO pad is left out (vippo.py owns its vias)."""
    import power_patch as PP
    prefs, ppins = power_refs(b), power_pins()
    rf_nets = _class_nets("RF50")
    rf_items = [p for fp in b.GetFootprints() for p in fp.Pads() if NN.bare(p.GetNetname()) in rf_nets]
    rf_items += [t for t in b.GetTracks() if NN.bare(t.GetNetname()) in rf_nets]
    out = {}
    no_open = open_vias_banned(b)
    for fp in b.GetFootprints():
        ref = fp.GetReference()
        pads = list(fp.Pads())
        gnd = [p for p in pads if NN.bare(p.GetNetname()) == NET and smd(p)
               and (p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.B_Cu))]
        if not gnd:
            continue
        # an exposed pad: a big GND pad (or the VIPPO pad) under the part's middle, not a connector's side tab
        c = fp.GetPosition()
        ep = any((is_big(p) or PP.vippo_pad(p) or is_ep(p)) and p.GetBoundingBox().Contains(c) for p in gnd)
        rf_part = any(NN.bare(p.GetNetname()) in rf_nets for p in pads)
        other = [p for p in pads if p.GetNetname() and NN.bare(p.GetNetname()) != NET]
        cap = ref.startswith("C") and len(pads) <= 3 and bool(other)
        for p in gnd:
            if PP.vippo_pad(p):
                continue
            k = (ref, p.GetNumber(), p.GetPosition().x, p.GetPosition().y)
            w, h = pad_dims(p)
            centre = p.GetBoundingBox().Contains(c)
            if (is_big(p) and (centre or not no_open)) or (is_ep(p) and centre and len(gnd) > 1):
                role = "in_pad"
            elif ep and min(w, h) < FINE:
                role = "ep_stub"
            elif ref in prefs or (ref, p.GetNumber()) in ppins:
                role = "power"
            elif rf_part or any(_near(p, it, RF_R) for it in rf_items):
                role = "rf"
            elif cap:
                role = "decap"
            else:
                role = "pour"
            out[k] = role
    return out


def _near(p, it, r):
    """Bounding boxes within r mm on the pad's own outer layer (RF copper is short and straight near its pads)."""
    lay = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
    if not it.IsOnLayer(lay):
        return False
    bb = p.GetBoundingBox()
    bb.Inflate(pcbnew.FromMM(r))
    return bb.Intersects(it.GetBoundingBox())


def key_of(p):
    return (p.GetParentFootprint().GetReference(), p.GetNumber(), p.GetPosition().x, p.GetPosition().y)


def main(path):
    from kio import load_board
    b = load_board(path)
    roles = classify(b)
    c = collections.Counter(roles.values())
    print("GND pad roles:", ", ".join(f"{r} {c[r]}" for r in ROLES))
    for r in ROLES:
        refs = collections.Counter(k[0] for k, v in roles.items() if v == r)
        print(f"  {r}: {dict(refs)}")


if __name__ == "__main__":
    main(sys.argv[1])
