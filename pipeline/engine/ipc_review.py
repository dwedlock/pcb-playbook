"""The IPC review-sheet items R1 to R7 (docs/11-ipc-rules.md, the owner 2026-11-03): things a person judges, each a
numbered line with what the board's own files say filled in, so the review takes minutes. Writes IPC_REVIEW_<gate>.md.

  R1 laminate temperature (IPC-4101, IPC-6012)   gate S   board.py MAX_AMBIENT_C + the heating limit + a 25 degC house
                                                          margin against the laminate's Tg (board.py LAMINATE_TG, else
                                                          confirm on the order page)
  R2 coating plan (IPC-CC-830, J-STD-001)        gate S   the parts that stay bare: connectors, test pads, buttons,
                                                          sensors with openings (listed from the board)
  R3 moisture-sensitive parts (J-STD-020/033)    gate P   each hand-fitted or consigned IC or module, with its MSL
                                                          from kb/parts where known, else a blank to fill from the datasheet
  R4 polarity and pin-1 marks (IPC-7351, -A-610) gate A   polarised parts with no silkscreen of their own
  R5 copper balance (IPC-6012 bow and twist)     gate B   copper area of each layer and each mirrored pair, computed
                                                          (again at gate R, on the finished copper)
  R6 bare-board arrival check (IPC-A-600 cl. 2)  fab      the list for the arrival review
  R7 solder-joint check (IPC-A-610 class 2)      fab      the criteria for the camera inspection and hand fitting
A board without gates S and P (board.py GATES without them: the older "AB" boards) gets R1 to R3 on its gate A sheet.
The file goes in the gate's folder (gateS/ ... gateR/, fab/), with IPC_REVIEW_<gate>.json beside it: one line per item,
which gates_spfr.py adds to the gate's REVIEW_SHEET.md as numbered items (gates S, P and R).

    PCB_PROJECT=<board> python run.py ipc_review <gate S|P|A|B|R|fab> [board.kicad_pcb] [out dir]
                                                         (KiCad's python for A, B, R and fab; writes IPC_REVIEW_<gate>.md)
"""
import glob
import json
import os
import re
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import board_cfg as BC                                        # noqa: E402

PRJ = os.environ.get("PCB_PROJECT", ".")
TG_MARGIN_C = 25.0                  # house margin under Tg (not an IPC number)
BARE_REF = re.compile(r"^(J|P|CN|TP|SW|BT|MK|MIC|S)\d", re.I)
BARE_VALUE = re.compile(r"BME|BMP|SHT|HDC|SCD|SGP|ENS|LPS|MIC|MEMS|VEML|LTR|TSL|APDS|OPT3|AS7|SPH|ICS-4|INMP|PDM|"
                        r"PIR|UV|LIGHT|CAMERA|LENS|SIPM|PHOTO", re.I)
POLAR_REF = re.compile(r"^(D|LED|U|Q|BT|IC|Y|X)\d", re.I)
POLAR_FP = re.compile(r"CP_|Tantal|Elec|Polar|LED|^D_|Diode|SOD-", re.I)
PASSIVE = re.compile(r"^(R|C|L|FB|F)\d", re.I)
SUMMARY = {}                        # item -> one line for the gate's REVIEW_SHEET.md (gates_spfr.write_sheet)


def gates():
    g = str(BC.get("GATES", "AB") or "AB").upper()
    return g


def items_for(gate):
    has_sp = "S" in gates()
    table = {"S": ["R1", "R2"], "P": ["R3"], "A": ["R4"] if has_sp else ["R1", "R2", "R3", "R4"], "B": ["R5"],
             "R": ["R5"], "FAB": ["R2", "R6", "R7"]}
    return table.get(gate.upper(), [])


def refs_of(entries):
    out = {}
    if isinstance(entries, dict):
        return {str(k): str(v) for k, v in entries.items()}
    for s in entries or []:
        m = re.match(r"^\s*([A-Z]+[0-9]+)", str(s))
        if m:
            out[m.group(1)] = str(s)
    return out


def kb_msl():
    """{lower-case MPN or kb name: MSL text} from the playbook's kb/parts (where a part records it)."""
    out = {}
    kb = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "kb", "parts")
    for f in glob.glob(os.path.join(kb, "*.json")):
        try:
            j = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        txt = json.dumps(j)
        m = re.search(r'"msl[^"]*"\s*:\s*"?([^",}]+)', txt, re.I) or re.search(r"\bMSL\s*-?\s*(\d[a-z]?)", txt)
        if not m:
            continue
        for k in [os.path.splitext(os.path.basename(f))[0]] + [str(j.get(x, "")) for x in ("mpn", "part", "name")]:
            if k:
                out[k.lower()] = m.group(1).strip()
    return out


def r1():
    amb = BC.get("MAX_AMBIENT_C")
    rise = float(BC.get("HEAT_FAIL_C", 20.0))
    tg = BC.get("LAMINATE_TG")
    SUMMARY["R1"] = ""
    lines = ["**R1. Laminate temperature** (IPC-4101, IPC-6012). The hottest place the board lives, plus its copper's "
             "allowed rise, must sit a margin under the laminate's glass transition (Tg)."]
    if amb is None:
        lines.append("- board.py MAX_AMBIENT_C is not set: fill it from the scope (must-have 6, location) first.")
        SUMMARY["R1"] = "laminate temperature: set board.py MAX_AMBIENT_C from the scope, then compare with the Tg"
        return lines
    need = float(amb) + rise + TG_MARGIN_C
    SUMMARY["R1"] = (f"laminate temperature: {amb} degC ambient + {rise:.0f} degC copper rise + {TG_MARGIN_C:.0f} degC "
                     f"margin needs a Tg of {need:.0f} degC or more; laminate "
                     + (f"Tg {tg} degC" if tg else "not recorded (LAMINATE_TG): confirm on the order page"))
    lines.append(f"- Hottest ambient {amb} degC + allowed copper rise {rise:.0f} degC (IPC check 5) + house margin "
                 f"{TG_MARGIN_C:.0f} degC = a Tg of at least **{need:.0f} degC**.")
    if tg:
        lines.append(f"- Laminate Tg {tg} degC (board.py LAMINATE_TG): " +
                     ("OK." if float(tg) >= need else "**too low: order a higher-Tg laminate (TG155 or TG170).**"))
    else:
        lines.append("- Laminate Tg not recorded (board.py LAMINATE_TG). JLC offers FR-4 at TG135, TG155 and TG170: "
                     "confirm on the order page which one the order gets, and pick one at or above the figure.")
    lines.append("- [ ] Reviewed")
    return lines


def footprints(pcb):
    if not pcb:
        return None
    import pcbnew
    from kio import load_board
    return load_board(pcb), pcbnew


def r2(bp):
    if BC.get("CONFORMAL_COAT", True) is False:      # the scope says no coat (demo5v: a board that people probe)
        SUMMARY["R2"] = "coating plan: none, the scope says this board is not coated"
        return ["**R2. Coating plan** (IPC-CC-830, IPC-HDBK-830). The scope says this board is not coated (board.py "
                "CONFORMAL_COAT = False), so nothing is masked. The voltage-spacing check judges every pad at the "
                "uncoated column.", "- [ ] Reviewed"]
    lines = ["**R2. Coating plan** (IPC-CC-830, IPC-HDBK-830; J-STD-001 for cleaning). Every board is coated after "
             "testing; mask these before coating, and clean flux off first."]
    SUMMARY["R2"] = ("coating plan: what stays bare (connectors, test pads, buttons, sensors that breathe or see) and "
                     "cleaning before coating")
    if not bp:
        return lines + ["- Plan which parts stay bare; the fab stage lists them from the board.", "- [ ] Reviewed"]
    b, pcbnew = bp
    bare = []
    for fp in b.GetFootprints():
        ref, val, name = fp.GetReference(), fp.GetValue(), str(fp.GetFPID().GetLibItemName())
        if BARE_REF.match(ref) or BARE_VALUE.search(val) or BARE_VALUE.search(name):
            bare.append(f"{ref} ({val})")
    lines.append("- Keep bare: " + (", ".join(sorted(bare, key=natural)) if bare else "nothing found by name: check by eye"))
    SUMMARY["R2"] = f"coating plan: keep {len(bare)} part(s) bare (list in the IPC review file), clean flux first"
    lines.append("- Sensors that breathe or see (gas, humidity, pressure, light, microphones, cameras) stay bare or get "
                 "their maker's cover; buttons and connectors stay bare.")
    lines.append("- Spacing: the voltage-spacing check judges bare pads at the uncoated column; a coated pad may use "
                 "IPC-2221B's coated column (A7) only after the board is coated.")
    lines.append("- [ ] Reviewed")
    return lines


def natural(s):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


def r3(bp):
    lines = ["**R3. Moisture-sensitive parts** (J-STD-020, J-STD-033). The moisture level (MSL) of each part reflowed at "
             "home or sent to the fab from your own stock. Bake a part whose bag has been open longer than its floor "
             "life (level 3: 168 hours) before reflow."]
    hand = refs_of(BC.get("FAB_HAND_FIT", {}))
    cons = refs_of(BC.get("FAB_CONSIGNED", []))
    try:
        import design
        for ref, p in getattr(design, "PARTS", {}).items():
            if p.get("hand") and not p.get("dnp"):
                hand.setdefault(ref, "design.py hand=True")
    except ImportError:
        pass
    vals = {}
    if bp:
        b, _ = bp
        vals = {fp.GetReference(): fp.GetValue() for fp in b.GetFootprints()}
    msl = kb_msl()
    rows = []
    for ref in sorted(set(hand) | set(cons), key=natural):
        if PASSIVE.match(ref):
            continue
        val = vals.get(ref, "")
        known = msl.get(val.lower()) or next((m for k, m in msl.items() if k and k in val.lower()), None)
        rows.append(f"| {ref} | {val} | {'consigned' if ref in cons else 'hand-fitted'} | {known or '(datasheet)'} |")
    SUMMARY["R3"] = (f"moisture-sensitive parts: MSL and bake plan for {len(rows)} hand-fitted or consigned IC(s) or "
                     f"module(s)" if rows else "moisture-sensitive parts: none hand-fitted or consigned")
    if not rows:
        lines.append("- No hand-fitted or consigned ICs or modules.")
    else:
        lines += ["", "| Part | Value | How it is fitted | MSL |", "|---|---|---|---|"] + rows + [""]
    lines.append("- [ ] MSL filled in for each, bake plan noted")
    return lines


def r4(bp):
    lines = ["**R4. Polarity and pin-1 marks** (IPC-7351 silkscreen guidance, IPC-A-610). A mark beside every polarised "
             "part, visible once it is placed: it is what the JLC preview check and hand fitting look for."]
    if not bp:
        lines.append("- (run with the board file to list the parts)")
        return lines
    b, pcbnew = bp
    none = []
    n = 0
    for fp in b.GetFootprints():
        ref, name = fp.GetReference(), str(fp.GetFPID().GetLibItemName())
        polar = POLAR_FP.search(name) or (POLAR_REF.match(ref) and not PASSIVE.match(ref))
        if not polar or len(fp.Pads()) < 2:
            continue
        n += 1
        silk = pcbnew.F_SilkS if fp.GetLayer() == pcbnew.F_Cu else pcbnew.B_SilkS
        marks = [g for g in fp.GraphicalItems() if g.GetLayer() == silk and g.GetClass() != "PCB_TEXT"]
        if not marks:
            none.append(ref)
    SUMMARY["R4"] = (f"polarity marks: {n} polarised part(s), {len(none)} with no silkscreen of their own; check the "
                     f"renders for a visible pin-1 or cathode mark beside each")
    lines.append(f"- {n} polarised part(s); with no silkscreen mark of their own: "
                 + (", ".join(sorted(none, key=natural)) if none else "none") + ".")
    lines.append("- Check the gate A renders: each mark visible beside its part (not under it), pin 1 and the cathode "
                 "unambiguous.")
    lines.append("- [ ] Reviewed")
    return lines


def r5(bp):
    lines = ["**R5. Copper balance** (IPC-6012 bow and twist, 0.75 % for boards with SMT parts). Lopsided copper "
             "between mirrored layers warps the board in reflow, which spoils paste printing and fine-pitch joints."]
    if not bp:
        lines.append("- (run with the board file to compute it)")
        return lines
    b, pcbnew = bp
    cu = list(b.GetEnabledLayers().CuStack())
    outline = pcbnew.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(outline, True)
    area = outline.Area() / 1e12
    per = {}
    for l in cu:
        poly = pcbnew.SHAPE_POLY_SET()
        for z in b.Zones():
            if not z.GetIsRuleArea() and z.IsOnLayer(l) and z.HasFilledPolysForLayer(l):
                poly.Append(z.GetFilledPolysList(l))
        for t in b.GetTracks():
            if t.IsOnLayer(l) and t.GetClass() in ("PCB_TRACK", "PCB_ARC"):
                t.TransformShapeToPolygon(poly, l, 0, pcbnew.FromMM(0.01), pcbnew.ERROR_INSIDE)
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if p.IsOnLayer(l) and p.FlashLayer(l):
                    p.TransformShapeToPolygon(poly, l, 0, pcbnew.FromMM(0.01), pcbnew.ERROR_INSIDE)
        poly.Simplify()
        per[l] = poly.Area() / 1e12 / area if area else 0.0
    lines += ["", "| Layer | Copper | Mirrored with | Copper | Note |", "|---|---|---|---|---|"]
    flagged = 0
    for i in range(len(cu) // 2):
        a, c = cu[i], cu[len(cu) - 1 - i]
        pa, pc = per[a], per[c]
        lop = abs(pa - pc) >= 0.25 and min(pa, pc) < 0.5 * max(pa, pc)
        flagged += lop
        lines.append(f"| {b.GetLayerName(a)} | {pa:.0%} | {b.GetLayerName(c)} | {pc:.0%} | "
                     f"{'**lopsided: pour the lighter layer (GND fill) or thin the heavier**' if lop else 'balanced enough'} |")
    SUMMARY["R5"] = (f"copper balance: {flagged} mirrored layer pair(s) lopsided; "
                     + ", ".join(f"{b.GetLayerName(cu[i])} {per[cu[i]]:.0%} / {per[cu[len(cu) - 1 - i]]:.0%}"
                                 for i in range(len(cu) // 2)))
    lines += ["", f"- House rule of thumb (not an IPC number): a mirrored pair is lopsided when the two differ by 25 points "
              f"or more and the lighter carries under half the heavier's copper. {flagged} pair(s) flagged.",
              "- [ ] Reviewed"]
    return lines


def r6():
    SUMMARY["R6"] = "bare-board arrival check (IPC-A-600 class 2): mask, rings, plating, edges, bow and twist"
    return ["**R6. Bare-board arrival check** (IPC-A-600 class 2), before any part goes on (docs/10, arrival review):",
            "- Solder mask on every pad's edge, no mask on pads; mask registration within the pad's own clearance.",
            "- Annular rings: no breakout at vias that carry current; a breakout of 90 degrees or less elsewhere is "
            "class 2 acceptable.",
            "- Holes plated and clean; no lifted copper; edges routed clean, no delamination (haloing in from the "
            "edge at most half the way to the nearest copper, and at most 2.5 mm).",
            "- Bow and twist at most 0.75 % (a board with SMT parts): lay it on glass, a 100 mm board may lift 0.75 mm.",
            "- Silkscreen legible and off the pads; " + finish_line(),
            "- [ ] Checked on each board of the order"]


def finish_line():
    """The arrival check's line for the ordered surface finish (board.py FAB_SETTINGS names it)."""
    named = " ".join(BC.get("FAB_SETTINGS", []) or [])
    if re.search(r"\bHASL|\bHAL\b", named, re.I):
        return ("the HASL finish covers every pad with no bare copper, and the fine-pitch pads are flat enough to "
                "seat their part (no solder humps or bridges between pads).")
    if re.search(r"\bOSP\b", named, re.I):
        return "the OSP finish even in colour, no dark or bare copper pads."
    return "the ENIG finish even, no black pads."


def r7():
    SUMMARY["R7"] = "solder-joint check (IPC-A-610 class 2): chip overhang and end joint, bottom-terminated parts, bridges"
    return ["**R7. Solder-joint check** (IPC-A-610 class 2; limits from public training summaries), for the camera "
            "inspection of the fab's joints and after hand fitting:",
            "- Chip parts (0201 to 1206): side overhang at most 50 % of the termination width; end joint at least 50 % "
            "of the termination width; a visible wetted fillet.",
            "- QFN, LGA and other bottom-terminated parts: no toe fillet needed; no bridges; the part sits flat "
            "(check the exposed pad by X-ray only if a joint is in doubt).",
            "- Gull-wing leads: heel fillet present, side overhang at most 50 % of the lead width, no bridges.",
            "- Through-hole: solder visible on both sides on plated holes, at least 75 % vertical fill.",
            "- No solder balls bigger than 0.13 mm or within 0.13 mm of a conductor; no flux left before coating.",
            "- [ ] Checked on each board"]


def main(gate, pcb=None, out_dir=None):
    gate = gate.upper()
    want = items_for(gate)
    if not want:
        print(f"ipc_review: no IPC review items at gate {gate}")
        return 0
    bp = footprints(pcb) if pcb and any(r in want for r in ("R2", "R3", "R4", "R5")) else None
    make = {"R1": r1, "R2": lambda: r2(bp), "R3": lambda: r3(bp), "R4": lambda: r4(bp), "R5": lambda: r5(bp),
            "R6": r6, "R7": r7}
    name = BC.NAME if hasattr(BC, "NAME") else os.path.basename(PRJ)
    lines = [f"# {name}: IPC review items, gate {gate}", "",
             "Each item needs a person's eye; the board's own figures are filled in. Tick each box in the review "
             "reply. Source: playbook docs/11-ipc-rules.md.", ""]
    for r in want:
        lines += make[r]() + [""]
    out_dir = out_dir or os.path.join(PRJ, {"FAB": "fab"}.get(gate, "gate" + gate))
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"IPC_REVIEW_{gate}.md")
    open(path, "w", encoding="utf-8", newline="\n").write("\n".join(lines).rstrip() + "\n")
    open(os.path.join(out_dir, f"IPC_REVIEW_{gate}.json"), "w", encoding="utf-8", newline="\n").write(
        json.dumps({r: SUMMARY.get(r, "") for r in want}, indent=1) + "\n")
    print(f"ipc review: {', '.join(want)} -> {os.path.relpath(path, PRJ)}")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        raise SystemExit(__doc__)
    sys.exit(main(a[0], a[1] if len(a) > 1 else None, a[2] if len(a) > 2 else None))
