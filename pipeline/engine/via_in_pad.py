"""Via-in-pad gate (list 14 finish gates; playbook after_route's "plain tented vias: none may open inside an SMD pad"):
FAIL if any via's copper overlaps an SMD pad on an outer layer, except the one pad a via may sit in (power_patch.vippo_pad:
cs_core's nRF54 exposed pad, filled and capped) and a pad of the via's own net over 1 x 1 mm (the owner's standing rule,
2026-10-17: "vias in pads over 1 x 1 mm are OK"; pour-first GND puts its in-pad vias there). The rest are listed by
name. Writes via_in_pad.json beside the board's route/ outputs.

IPC check 1 (IPC-4761 via protection, IPC-7093; docs/11-ipc-rules.md, the owner 2026-11-03): a via in a pad is only safe
when it is filled and capped, else it draws the pad's solder down the barrel. So every via the rules above allow in a
pad must also be filled by the order: board.py FAB_SETTINGS says "epoxy filled and capped" (JLC: free on 6 layers and
up, paid on 4 or 2). Without it the check fails on a board of 6 layers or more (one line in FAB_SETTINGS fixes it)
and, on a smaller board, for every pad holding a via, except
  - an exposed pad under its part's centre whose vias are at most 0.3 mm drill (IPC-7093 allows open thermal vias
    there, with the paste windowed: paste_check.py), listed as such;
  - a pad in board.py IPC_ACCEPT["via_in_pad"] ("U2.1", the owner's reason).
board.py IPC_CHECKS = "report" prints the result without failing (ipc_rules.py).
Run with KiCad's python:  python via_in_pad.py <board.kicad_pcb> [out dir]"""
import json
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board                                    # noqa: E402
import gnd_roles as GR                                        # noqa: E402
import netnames as NN                                         # noqa: E402
import power_patch as PP                                      # noqa: E402
import ipc_rules as IPC                                       # noqa: E402

TO = pcbnew.ToMM


def main(path, out_dir):
    b = load_board(path)
    pads = [(fp.GetReference(), p) for fp in b.GetFootprints() for p in fp.Pads()
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD]
    bad, vippo, big, listed = [], 0, 0, []
    in_pad = {}                                     # (ref, pad) -> [via drills]: every via the rules above let into a pad
    pad_of = {}
    for v in b.GetTracks():
        if v.GetClass() != "PCB_VIA":
            continue
        for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
            disc = pcbnew.SHAPE_SEGMENT(v.GetPosition(), v.GetPosition(), v.GetWidth(lay))
            for ref, p in pads:
                if not p.IsOnLayer(lay) or not p.GetBoundingBox().Intersects(v.GetBoundingBox()):
                    continue
                if p.GetEffectiveShape(lay).Collide(disc, 0):
                    key = (ref, p.GetNumber())
                    pad_of[key] = p
                    if PP.vippo_pad(p):
                        vippo += 1
                        in_pad.setdefault(key, []).append(TO(v.GetDrillValue()))
                    elif (GR.is_big(p) or (GR.is_ep(p) and p.GetBoundingBox().Contains(p.GetParentFootprint().GetPosition()))) \
                            and NN.bare(p.GetNetname()) == NN.bare(v.GetNetname()):
                        big += 1
                        in_pad.setdefault(key, []).append(TO(v.GetDrillValue()))
                    elif PP.via_ok_pad(p):              # board.py VIA_IN_PAD (pads over 1 x 1 mm, the owner 2026-10-17)
                        listed.append(f"{ref}.{p.GetNumber()}")
                        in_pad.setdefault(key, []).append(TO(v.GetDrillValue()))
                    else:
                        bad.append(dict(ref=ref, pad=p.GetNumber(), net=v.GetNetname(), layer=b.GetLayerName(lay),
                                        x=round(TO(v.GetPosition().x), 3), y=round(TO(v.GetPosition().y), 3)))
    ipc = ipc_check(b, in_pad, pad_of)
    out = dict(board=os.path.basename(path), vias_in_smd_pads=bad, vippo_vias=vippo, vias_in_big_own_net_pads=big, vias_in_listed_pads=sorted(set(listed)),
               ipc_4761=ipc, ok=not bad and (not ipc["fails"] or IPC.mode() != "enforce"))
    os.makedirs(out_dir, exist_ok=True)
    open(os.path.join(out_dir, "via_in_pad.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(out, indent=1) + "\n")
    print(f"via-in-pad: {'PASS' if not bad else 'FAIL'} ({len(bad)} via(s) in an SMD pad"
          + (f": {[(d['ref'], d['pad']) for d in bad[:10]]}" if bad else "") + f"; {vippo} in the VIPPO pad, "
          f"{big} in own-net pads over 1 x 1 mm" + (f"; vias in listed pads (board.py VIA_IN_PAD): {sorted(set(listed))}" if listed else "") + ")")
    print(f"via-in-pad filling (IPC-4761): {IPC.verdict(ipc['fails'])} ({ipc['layers']} layers, order "
          f"{'fills and caps vias' if ipc['filled'] else 'does not say filled and capped'}; {ipc['pads']} pad(s) hold vias"
          + (f"; {ipc['note']}" if ipc["note"] else "")
          + (f"; open: {[f['pad'] for f in ipc['fails'][:12]]}" if ipc["fails"] else "")
          + (f"; open thermal vias in exposed pads (IPC-7093): {ipc['ep_open']}" if ipc["ep_open"] else "")
          + (f"; accepted: {ipc['accepted']}" if ipc["accepted"] else "") + ")")
    if bad:
        return 1
    return IPC.exit_code(ipc["fails"]) if IPC.mode() != "off" else 0


EP_DRILL = 0.3      # mm: IPC-7093 lets open thermal vias up to this drill sit in an exposed pad (paste windowed off them)


def ipc_check(b, in_pad, pad_of):
    """IPC check 1: every via in a pad is filled and capped by the order, else listed (see the docstring)."""
    layers = b.GetCopperLayerCount()
    filled = IPC.vias_filled()
    fails, ep_open, acc = [], [], {}
    note = ""
    if in_pad and not filled:
        if layers >= 6:
            note = ('add "vias epoxy filled and capped (JLC: free on 6 layers and up)" to board.py FAB_SETTINGS '
                    '(the order must ask for it)')
        for (ref, num), drills in sorted(in_pad.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
            name, p = f"{ref}.{num}", pad_of[(ref, num)]
            why = IPC.accepted("via_in_pad", name) or IPC.accepted("via_in_pad", ref)
            if why:
                acc[name] = why
                continue
            fp = p.GetParentFootprint()
            ep = (GR.is_big(p) or GR.is_ep(p)) and p.GetBoundingBox().Contains(fp.GetPosition())
            if layers < 6 and ep and max(drills) <= EP_DRILL + 1e-6:
                ep_open.append(name)
                continue
            fails.append(dict(pad=name, vias=len(drills), drill_mm=round(max(drills), 3), layer_count=layers,
                              fix=("say filled and capped in FAB_SETTINGS" if layers >= 6 else
                                   "order filled and capped vias (paid on this layer count), move the via out of the "
                                   "pad, or accept the pad in IPC_ACCEPT['via_in_pad']")))
    return dict(layers=layers, filled=filled, pads=len(in_pad), fails=fails, ep_open=ep_open, accepted=acc, note=note,
                checks_mode=IPC.mode())


if __name__ == "__main__":
    pcb = sys.argv[1]
    sys.exit(main(pcb, sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(pcb)), "route")))
