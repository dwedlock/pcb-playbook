"""The fix for IPC check 2 (tombstone.py; docs/11-ipc-rules.md, the owner 2026-11-03): every pad of a 0402 or 0201 chip
meets a pour through thermal spokes instead of solid copper, so both ends of the chip heat alike in reflow.

  1. Each such pad gets its own zone connection (thermal reliefs), spoke width (half the pad's narrow side, 0.15 to
     0.25 mm) and gap (0.2 mm); every later fill (pcbnew's and kicad-cli's) honours them.
  2. The pours are refilled (kicad-cli, under the board's rules) and DRC is read: a pad whose spokes are starved
     (fewer than the board's minimum reach the pour, neighbours in the way) or left unconnected, or that sits beside a
     small piece of a pour DRC now finds split (zone_split_pads), goes back to a solid join, set explicitly, so a later
     run keeps it solid. tombstone.py lists those as "spokes blocked" for the review sheet instead of failing them: the
     alternative is an open pad. cs_cam's routed board, 2026-11-03: 13 of 304 pads blocked.
  3. At gate B on a pour-first board (board.py GND_POUR_FIRST; pcb.py passes --reach), a spoke pad the ground-reach
     prediction no longer reaches also goes back to solid. gnd_reach.py fills the pours round every IC escape strip
     (the copper routing will add), which DRC on today's board cannot see: cs_obd's gate B re-run, 2026-11-03, R38.2
     was reached solid, cut off on spokes, and gnd_reach --verify stopped the stage. After routing the escapes are
     real copper and DRC sees them, so the route-end run leaves this out.
  4. A spoke pad beside a neck KiCad's connection_width test finds (necks.py locates it: DRC names only the zone) also
     goes back to solid: the relief's gap and a neighbour's clearance leave a sliver of pour, and the fill's
     minimum-width pass grows it back as a neck the gate B summary fails (cs_probe gate B run 19, 2026-11-05: 0.095 mm
     between C125.2's relief corner and an MADC_AIN0 via's clearance).
  5. Refilled again after each change, until no spoke pad is starved, cut off or beside a neck (at most four rounds; a
     pad still so after the fourth goes back to solid too).

Parts in board.py IPC_ACCEPT["tombstone"] keep their solid joins (a decap the owner wants at the lowest inductance).
Does nothing when board.py IPC_CHECKS = "off" or SMALL_CHIP_SPOKES = False. pcb.py runs it after the gate B pours and
again at the end of routing (after the final pour). The board's rules (.kicad_pro / .kicad_dru) must sit beside it.

    PCB_PROJECT=<board> python run.py chip_spokes <board.kicad_pcb> [--reach]   (KiCad's python; saves the board)
"""
import json
import os
import re
import subprocess
import sys
import tempfile

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                        # noqa: E402
import board_cfg as BC                                        # noqa: E402
import ipc_rules as IPC                                       # noqa: E402
import netnames as NN                                         # noqa: E402
import toolpaths                                              # noqa: E402

MM = pcbnew.FromMM
GAP = 0.2
REACH = "--reach" in sys.argv[2:]
PAD_RE = re.compile(r"^Pad (\S+) \[[^\]]*\] of (\S+) on ")


def refill_drc(path):
    """Refill every zone under the board's rules, save, and return the DRC report (kicad-cli)."""
    fd, rep = tempfile.mkstemp(suffix=".json", dir=os.path.dirname(os.path.abspath(path)))
    os.close(fd)
    try:
        subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--refill-zones", "--save-board", "--format", "json",
                        "--severity-all", "-o", rep, path], capture_output=True, text=True)
        return json.load(open(rep, encoding="utf-8"))
    finally:
        if os.path.exists(rep):
            os.remove(rep)


def blocked_pads(drc, ours):
    """(ref, pad) of our spoke pads that DRC finds starved or unconnected."""
    out = set()
    items = [v for v in drc.get("violations", []) if v["type"] == "starved_thermal"] + drc.get("unconnected_items", [])
    for v in items:
        for it in v.get("items", []):
            m = PAD_RE.match(it.get("description", ""))
            if m and (m.group(2), m.group(1)) in ours:
                out.add((m.group(2), m.group(1)))
    return out


ZONE_RE = re.compile(r"^Zone .*\[([^\]]*)\]")
SMALL_PIECE = 20.0       # mm2: a pour piece this small beside a spoke pad: the pad's own patch, cut loose by spokes


def zone_split_pads(path, drc, ours):
    """(ref, pad) of our spoke pads beside a small pour piece of a net that DRC now finds split (an unconnected item
    that is a zone): a power patch pour between an IC pin and its decap, too narrow for spokes, fell in two (cs_probe
    gate B, 2026-11-03: four 3V3 patches at U8 and three GND pieces). DRC names the zone, not the pad, so the pads are
    found from the fill."""
    nets = set()
    for v in drc.get("unconnected_items", []):
        for it in v.get("items", []):
            m = ZONE_RE.match(it.get("description", ""))
            if m:
                nets.add(NN.bare(m.group(1)))
    if not nets:
        return set()
    b = load_board(path)
    pads = [(fp.GetReference(), p) for fp in b.GetFootprints() for p in fp.Pads()
            if (fp.GetReference(), p.GetNumber()) in ours and NN.bare(p.GetNetname()) in nets]
    out = set()
    for z in b.Zones():
        if z.GetIsRuleArea() or NN.bare(z.GetNetname()) not in nets:
            continue
        for lay in z.GetLayerSet().Seq():
            fp_ = z.GetFilledPolysList(lay)
            if fp_.OutlineCount() < 2:
                continue
            for i in range(fp_.OutlineCount()):
                o = fp_.Outline(i)
                if abs(o.Area()) / 1e12 > SMALL_PIECE:
                    continue
                bb = o.BBox()
                bb.Inflate(MM(GAP + 0.3))
                for ref, p in pads:
                    if NN.bare(p.GetNetname()) == NN.bare(z.GetNetname()) and p.IsOnLayer(lay) \
                            and bb.Contains(p.GetPosition()):
                        out.add((ref, p.GetNumber()))
    return out


NECK_NEAR = 0.15        # mm past the relief's gap: a neck end this close to a spoke pad is the relief's doing


def neck_pads(path, drc, ours):
    """(ref, pad) of our spoke pads beside a neck under the board's minimum connection width (a connection_width warning
    the gate B summary fails): an end of the neck lies within GAP + NECK_NEAR mm of the pad, so the relief's gap is one
    side of it. DRC lists the warning's zone, not the pad or the place, so each warning's neck is found with necks.py
    (a copy of KiCad's own test, matched to the warning's actual width)."""
    viol = [v for v in drc.get("violations", []) if v["type"] == "connection_width"]
    if not viol or not ours:
        return set()
    import necks as NK
    b = load_board(path)
    found = NK.for_violations(b, path, viol)
    pads = [(fp.GetReference(), p) for fp in b.GetFootprints() for p in fp.Pads()
            if (fp.GetReference(), p.GetNumber()) in ours]
    out = set()
    for _v, net, lay, (_d, _mid, a, c) in found:
        for ref, p in pads:
            if NN.bare(p.GetNetname()) != net or not p.IsOnLayer(lay):
                continue
            sh = p.GetEffectiveShape(lay)
            if any(sh.Collide(pcbnew.VECTOR2I(MM(x), MM(y)), MM(GAP + NECK_NEAR)) for x, y in (a, c)):
                out.add((ref, p.GetNumber()))
    return out


def reach_blocked(path, ours):
    """(ref, pad) of our spoke pads that gnd_reach's prediction leaves off a tied GND pour piece (--reach: gate B on a
    pour-first board, where gnd_reach has just reached every pad solid)."""
    if not ours or not REACH or not BC.get("GND_POUR_FIRST", False):
        return set()
    import gnd_reach as GRE
    import gnd_roles as GR
    res, _ = GRE.analyse(path, GR.classify(load_board(path)))
    return {(k[0], k[1]) for k, r in res.items() if r != "reached"} & ours


def main(path):
    if IPC.mode() == "off" or not BC.get("SMALL_CHIP_SPOKES", True):
        print("chip_spokes: off (board.py IPC_CHECKS or SMALL_CHIP_SPOKES)")
        return 0
    b = load_board(path)
    ours, kept_solid, n_fp = set(), 0, 0
    for fp in b.GetFootprints():
        if not IPC.is_small_chip(fp, pcbnew) or IPC.accepted("tombstone", fp.GetReference()):
            continue
        n_fp += 1
        for p in IPC.chip_pads(fp, pcbnew):
            if p.GetLocalZoneConnection() == pcbnew.ZONE_CONNECTION_FULL:
                kept_solid += 1                  # an earlier run found its spokes blocked: it stays solid
                continue
            s = p.GetSize(pcbnew.F_Cu)
            p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_THERMAL)
            p.SetLocalThermalSpokeWidthOverride(MM(max(0.15, min(0.25, 0.5 * pcbnew.ToMM(min(s.x, s.y))))))
            p.SetThermalGap(MM(GAP))
            ours.add((fp.GetReference(), p.GetNumber()))
    save_board(path, b)
    cut = reach_blocked(path, ours)              # (analyse fills its own copy of the saved board)
    drc = refill_drc(path) if ours else {}
    blocked, new = set(), ((blocked_pads(drc, ours) | zone_split_pads(path, drc, ours) | neck_pads(path, drc, ours))
                           if ours else set()) | cut
    for _ in range(4):                          # a pad set solid can change its neighbours' fill: repeat until settled
        if not new:
            break
        blocked |= new
        b = load_board(path)
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if (fp.GetReference(), p.GetNumber()) in new:
                    p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
        save_board(path, b)
        drc = refill_drc(path)
        new = blocked_pads(drc, ours - blocked) | zone_split_pads(path, drc, ours - blocked) | \
            neck_pads(path, drc, ours - blocked)
        more = reach_blocked(path, ours - blocked)
        cut |= more
        new |= more
    if new:
        # still settling after four rounds (cs_probe gate B run 13, 2026-11-05: R140.2 first starved in the fourth):
        # those pads go back to solid as well, the fallback every round takes, and the fill is redone once more; the
        # checks after this step (DRC, the ground reach) see the result
        blocked |= new
        b = load_board(path)
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if (fp.GetReference(), p.GetNumber()) in new:
                    p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
        save_board(path, b)
        refill_drc(path)
        print(f"chip_spokes: {sorted(f'{r}.{n}' for r, n in new)} still blocked after 4 rounds: set solid too")
    print(f"chip_spokes: {len(ours) - len(blocked)} pads of {n_fp} chips (0402 or smaller) on thermal spokes; "
          f"{len(blocked) + kept_solid} solid where spokes were blocked"
          + (f" {sorted(f'{r}.{n}' for r, n in blocked)[:20]}" if blocked else "")
          + (f"; {len(cut)} of them kept solid for the ground reach {sorted(f'{r}.{n}' for r, n in cut)[:12]}"
             if cut else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
