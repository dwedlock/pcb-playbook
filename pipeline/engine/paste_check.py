"""IPC check 3, solder paste (IPC-7525 stencils, IPC-7093 bottom-terminated parts; docs/11-ipc-rules.md, the owner
2026-11-03). Two things the paste layer must get right before anyone prints it:

  - Area ratio. Paste leaves a stencil opening only when the opening's area over its wall area (perimeter x stencil
    thickness) is at least 0.66 (the IPC-7525 figure stencil makers quote). Each opening (a pad on the paste layer,
    inflated by its paste margin, or a paste-only window) is measured at the stencil board.py STENCIL names.
    STENCIL = dict(by="jlc" | "home", mm=0.12). by="jlc" (default, JLC assembles and makes its own stencil): openings
    under 0.66 are listed, never failed. by="home" (the owner prints paste through a stencil he orders): they fail,
    and the check says when 0.10 mm would pass them all, so the order names that thickness.
  - Exposed-pad paste. An exposed (thermal) pad over EP_MIN_MM2 under its IC's centre needs 50 to 80 % paste
    coverage, in windows, so the part neither floats nor voids (sources give 50-70 %, up to 80 % on ENIG). Its own
    opening plus the paste-only windows over it count. Outside the range fails, unless board.py
    IPC_ACCEPT["paste"] lists the pad ("U10.89", the owner's reason) or EP_PASTE = (low, high) changes the range.
    Coverage is judged with EP_TOL (0.02) of slack: rounded windows land a percent or two off their nominal figure
    (an "_EPPaste80" land measures 81 %).

Runs at gate A (pads are fixed there) and in the fab stage. board.py IPC_CHECKS = "report" prints without failing.
    PCB_PROJECT=<board> python run.py paste_check <board.kicad_pcb> [out dir]   (KiCad's python; writes paste_check.json)
"""
import json
import math
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board                                    # noqa: E402
import board_cfg as BC                                        # noqa: E402
import ipc_rules as IPC                                       # noqa: E402

TO = pcbnew.ToMM
AR_MIN = 0.66
EP_MIN_MM2 = 4.0
EP_TOL = 0.02
ERR = pcbnew.FromMM(0.002)


def outline_area_perimeter(poly):
    a = poly.Area() / 1e12
    per = 0.0
    for i in range(poly.OutlineCount()):
        o = poly.Outline(i)
        per += o.Length() / 1e6
        for h in range(poly.HoleCount(i)):
            per += poly.CHole(i, h).Length() / 1e6
    return a, per


def opening(p, lay_cu, lay_paste):
    """The pad's stencil opening as a polygon: its shape on its copper layer (or the paste layer for a paste-only
    window) moved by its paste margin."""
    m = p.GetSolderPasteMargin(lay_paste)
    poly = pcbnew.SHAPE_POLY_SET()
    p.TransformShapeToPolygon(poly, lay_cu if p.IsOnLayer(lay_cu) else lay_paste, int(m.x), ERR, pcbnew.ERROR_INSIDE)
    return poly


def main(path, out_dir):
    if IPC.mode() == "off":
        print("paste_check: off (board.py IPC_CHECKS = 'off')")
        return 0
    st = dict(dict(by="jlc", mm=0.12), **(BC.get("STENCIL") or {}))
    lo, hi = BC.get("EP_PASTE", (0.5, 0.8))
    b = load_board(path)
    low = {}                                        # name -> AR at the stencil
    pass_010 = True
    eps, ep_fails, acc = [], [], {}
    n_open = 0
    for fp in b.GetFootprints():
        ref = fp.GetReference()
        bottom = fp.GetLayer() == pcbnew.B_Cu
        lay_cu, lay_paste = (pcbnew.B_Cu, pcbnew.B_Paste) if bottom else (pcbnew.F_Cu, pcbnew.F_Paste)
        windows = []
        pads = list(fp.Pads())
        for p in pads:
            if p.GetAttribute() not in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN) or not p.IsOnLayer(lay_paste):
                continue
            poly = opening(p, lay_cu, lay_paste)
            if poly.IsEmpty():
                continue
            a, per = outline_area_perimeter(poly)
            n_open += 1
            name = f"{ref}.{p.GetNumber() or '(window)'}"
            if not p.IsOnLayer(lay_cu):
                windows.append((p, poly, a))
            if a > EP_MIN_MM2:
                continue                            # big openings release easily; the exposed-pad rule covers them
            ar = IPC.area_ratio(a, per, st["mm"])
            if ar < AR_MIN:
                low[name] = round(ar, 3)
                if IPC.area_ratio(a, per, 0.10) < AR_MIN:
                    pass_010 = False
        # exposed pads: a copper SMD pad over EP_MIN_MM2 holding the part's centre, on a part with 5 or more pads
        if len(pads) < 5:
            continue
        for p in pads:
            if p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or not p.IsOnLayer(lay_cu):
                continue
            cu = pcbnew.SHAPE_POLY_SET()
            p.TransformShapeToPolygon(cu, lay_cu, 0, ERR, pcbnew.ERROR_INSIDE)
            cu_a = cu.Area() / 1e12
            if cu_a <= EP_MIN_MM2 or not p.GetBoundingBox().Contains(fp.GetPosition()):
                continue
            paste = pcbnew.SHAPE_POLY_SET()
            if p.IsOnLayer(lay_paste):
                paste.Append(opening(p, lay_cu, lay_paste))
            for w, wpoly, _ in windows:
                paste.Append(wpoly)
            paste.Simplify()
            paste.BooleanIntersection(cu)
            cov = paste.Area() / 1e12 / cu_a
            name = f"{ref}.{p.GetNumber()}"
            row = dict(pad=name, area_mm2=round(cu_a, 2), paste_coverage=round(cov, 3))
            eps.append(row)
            if not lo - EP_TOL <= cov <= hi + EP_TOL:
                why = IPC.accepted("paste", name) or IPC.accepted("paste", ref)
                if why:
                    acc[name] = why
                else:
                    ep_fails.append(dict(row, want=f"{lo:.0%} to {hi:.0%} in windows"))
    ar_fails = sorted(n for n in low if not IPC.accepted("paste", n))
    for n in low:
        if IPC.accepted("paste", n):
            acc[n] = IPC.accepted("paste", n)
    home = st["by"] == "home"
    fails = ep_fails + ([dict(opening=n, area_ratio=low[n]) for n in ar_fails] if home else [])
    out = dict(board=os.path.basename(path), check="IPC check 3: stencil area ratio and exposed-pad paste",
               mode=IPC.mode(), stencil=st, area_ratio_min=AR_MIN, openings=n_open,
               openings_under_ratio={n: low[n] for n in ar_fails}, all_pass_at_0_10_mm=pass_010,
               exposed_pads=eps, exposed_pad_range=[lo, hi], fails=fails, accepted=acc,
               ok=not fails or IPC.mode() != "enforce")
    os.makedirs(out_dir, exist_ok=True)
    open(os.path.join(out_dir, "paste_check.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(out, indent=1) + "\n")
    hint = ""
    if ar_fails:
        hint = (f"; {len(ar_fails)} opening(s) under {AR_MIN} at {st['mm']} mm (e.g. "
                f"{', '.join(f'{n} {low[n]}' for n in ar_fails[:4])})"
                + ("; all pass at 0.10 mm: set STENCIL mm=0.10 and name it in FAB_SETTINGS" if pass_010 and st["mm"] > 0.10
                   else "") + ("" if home else ": listed only, JLC makes its own stencil (STENCIL by='jlc')"))
    print(f"paste (IPC-7525 / IPC-7093): {IPC.verdict(fails)} ({n_open} openings at a {st['mm']} mm stencil by "
          f"{st['by']}{hint}; {len(eps)} exposed pad(s)"
          + (f", outside {lo:.0%}-{hi:.0%}: {[(f['pad'], f['paste_coverage']) for f in ep_fails]}" if ep_fails else "")
          + (f"; accepted {sorted(acc)}" if acc else "") + ")")
    return IPC.exit_code(fails)


if __name__ == "__main__":
    pcb = sys.argv[1]
    sys.exit(main(pcb, sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(pcb)), "gateA")))
