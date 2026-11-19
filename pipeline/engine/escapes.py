"""Signal pin escape channels for the power stage: in front of every IC signal pin (SMD, one copper side, on a footprint
with 5 or more pads) a strip as wide as the pin and ESC_LEN long, pointing away from the footprint centre along the pin's
long axis. The gate B tools (fanout2, power_patch, power_join, power_pours) treat these strips as copper of the signal's
net, so power stubs, vias and pours never wall a signal pin in (the first gate B run left 26 signal pins with no way out).
KiCad page coordinates (mm, y down)."""
import pcbnew

import netnames as NN

TO = pcbnew.ToMM
ESC_LEN = 0.8


def is_power(net):
    from power_patch import POWER
    return NN.bare(net) in POWER


def escape_boxes(b):
    """[(x0, y0, x1, y1, bare net, {layer})] for every IC signal pin."""
    out = []
    for fp in b.GetFootprints():
        pads = list(fp.Pads())
        if len(pads) < 5:
            continue
        fc = fp.GetPosition()
        fx, fy = TO(fc.x), TO(fc.y)
        for p in pads:
            raw = p.GetNetname()
            # the 'unconnected-(REF-PIN-PadN)' test goes on the raw name: a pin name with '/' (PG/STAT) bared to a
            # signal-like name first (list 7 item 10.7)
            if not raw or raw.startswith("unconnected-"):
                continue
            net = NN.bare(raw)                # bare names: fanout2, power_pours and power_patch compare bare names
            if is_power(net):
                continue
            if p.GetAttribute() not in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN):
                continue
            lay = {l for l in (pcbnew.F_Cu, pcbnew.B_Cu) if p.IsOnLayer(l)}
            if len(lay) != 1:
                continue
            bb = p.GetBoundingBox()
            x0, y0, x1, y1 = TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
            px, py = (x0 + x1) / 2, (y0 + y1) / 2
            dx, dy = px - fx, py - fy
            if abs(dx) < 0.05 and abs(dy) < 0.05:
                continue
            if (x1 - x0) >= (y1 - y0):        # long axis horizontal: escape left or right
                if abs(dx) < 0.05:
                    continue
                out.append((x1, y0, x1 + ESC_LEN, y1, net, lay) if dx > 0 else (x0 - ESC_LEN, y0, x0, y1, net, lay))
            else:
                if abs(dy) < 0.05:
                    continue
                out.append((x0, y1, x1, y1 + ESC_LEN, net, lay) if dy > 0 else (x0, y0 - ESC_LEN, x1, y0, net, lay))
    return out
