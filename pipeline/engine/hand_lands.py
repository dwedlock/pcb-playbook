"""IPC check 4, lands for the parts the owner solders by hand (IPC-7351 density level A, "most": longer toes for an
iron; docs/11-ipc-rules.md, the owner 2026-11-03; hand reflow of 0402 failed on 2026-10-23). The hand-fitted parts are
board.py FAB_HAND_FIT ({ref: why} or a list) and every design.PARTS entry with hand=True (make_bom's HAND-LOADED).
For each:
  - a two-pad SMD chip (resistor, capacitor, inductor, diode, LED, fuse; 0201 to 1206): its land must be KiCad's
    HandSolder variant (or a board land named so). The check names the stock variant when KiCad has one;
  - a plated through-hole pad: an annular ring of at least HAND_RING_MM (0.25 mm; a house margin so the pad
    survives rework, not an IPC number; JLC's own floor is 0.15 mm);
  - anything else (modules with underside pads, connectors, ICs): listed, nothing to check (the land comes from the
    part's drawing, skill rule 5).
board.py IPC_ACCEPT["hand_lands"] takes a part ("J1", the owner's reason). Runs at gate A (gate P where the board has
it). board.py IPC_CHECKS = "report" prints without failing.
    PCB_PROJECT=<board> python run.py hand_lands <board.kicad_pcb> [out dir]    (KiCad's python; writes hand_lands.json)
"""
import glob
import json
import os
import re
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board                                    # noqa: E402
import board_cfg as BC                                        # noqa: E402
import ipc_rules as IPC                                       # noqa: E402

TO = pcbnew.ToMM
HAND_RING_MM = 0.25
CHIP = re.compile(r"^(R|C|L|D|LED|F|Fuse|FB|CP)_(0201|0402|0603|0805|1206)_\d{4}Metric", re.I)
REF = re.compile(r"^[A-Z]+[0-9]+")


def hand_refs():
    out = {}
    e = BC.get("FAB_HAND_FIT", {}) or {}
    if isinstance(e, dict):
        out.update({str(k): str(v) for k, v in e.items()})
    else:
        for s in e:
            m = REF.match(str(s).strip())
            if m:
                out[m.group(0)] = str(s)
    try:
        import design
        for ref, p in getattr(design, "PARTS", {}).items():
            if p.get("hand") and not p.get("dnp"):
                out.setdefault(ref, "design.py hand=True")
    except ImportError:
        pass
    return out


def stock_variant(lib, name):
    """KiCad's HandSolder footprint for a stock chip land, if the installed library has one."""
    share = os.environ.get("KICAD_SHARE") or os.environ.get("KICAD9_FOOTPRINT_DIR") or ""
    for root in (os.path.join(share, "footprints"), "/usr/share/kicad/footprints", share):
        hits = glob.glob(os.path.join(root, f"{lib}.pretty", f"{name}_Pad*_HandSolder.kicad_mod"))
        if hits:
            return f"{lib}:{os.path.basename(hits[0])[:-len('.kicad_mod')]}"
    return None


def main(path, out_dir):
    if IPC.mode() == "off":
        print("hand_lands: off (board.py IPC_CHECKS = 'off')")
        return 0
    refs = hand_refs()
    b = load_board(path)
    fails, info, acc, ok = [], [], {}, []
    for fp in b.GetFootprints():
        ref = fp.GetReference()
        if ref not in refs:
            continue
        lib, name = str(fp.GetFPID().GetLibNickname()), str(fp.GetFPID().GetLibItemName())
        why = IPC.accepted("hand_lands", ref)
        probs = []
        smd = [p for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and p.IsOnLayer(fp.GetLayer())]
        tht = [p for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
        if len(smd) == 2 and not tht and CHIP.match(name):
            if "HandSolder" not in name:
                alt = stock_variant(lib, name)
                probs.append(f"{name}: not a hand-solder land" + (f" (use {alt})" if alt else ""))
        for p in tht:
            s = p.GetSize(pcbnew.F_Cu)
            d = p.GetDrillSize()
            ring = min(TO(s.x) - TO(d.x), TO(s.y) - TO(d.y)) / 2     # per axis: slots (barrel jacks) too
            if ring < HAND_RING_MM - 1e-6:
                probs.append(f"pad {p.GetNumber()}: ring {ring:.2f} mm under {HAND_RING_MM} mm")
        if not probs:
            (ok if (len(smd) == 2 or tht) else info).append(ref)
            continue
        if why:
            acc[ref] = why
            continue
        fails.append(dict(ref=ref, footprint=f"{lib}:{name}", problems=probs[:6], why_hand=refs[ref]))
    out = dict(board=os.path.basename(path), check="IPC check 4: hand-solder lands", mode=IPC.mode(),
               hand_fitted=sorted(refs), passed=sorted(ok), nothing_to_check=sorted(info), fails=fails, accepted=acc,
               ok=not fails or IPC.mode() != "enforce")
    os.makedirs(out_dir, exist_ok=True)
    open(os.path.join(out_dir, "hand_lands.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(out, indent=1) + "\n")
    print(f"hand lands (IPC-7351 level A): {IPC.verdict(fails)} ({len(refs)} hand-fitted part(s)"
          + (f"; {[(f['ref'], f['problems'][0]) for f in fails]}" if fails else "")
          + (f"; land from the part's drawing, nothing to check: {sorted(info)}" if info else "")
          + (f"; accepted {sorted(acc)}" if acc else "") + ")")
    return IPC.exit_code(fails)


if __name__ == "__main__":
    pcb = sys.argv[1]
    sys.exit(main(pcb, sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(pcb)), "gateA")))
