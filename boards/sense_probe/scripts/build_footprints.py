"""cs_probe's own footprints (cs_probe.pretty), written from the exact parts' datasheet drawings.

Run by pipeline/pcb.py at gate A (board.py FOOTPRINT_BUILDER, default build_footprints); by hand:
    PCB_PROJECT=<repo>/hardware/probe python build_footprints.py
Conventions as cs_core: origin at the package centre (or the contact pin for a through-hole socket), top view, KiCad
y down, mm, pad numbers = datasheet pin numbers, no vias in any pad. Every footprint's description says where its
numbers come from and ends 'verify' where a dimension is inferred. 3D bodies come from models3d.MODELS (LCSC/EasyEDA,
fetched by fetch_3d.py into cs_probe.3dshapes)."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fpgen  # noqa: E402
import models3d  # noqa: E402
from fpgen import FP  # noqa: E402
import toolpaths  # noqa: E402

KICAD_FP = toolpaths.kicad_footprints()
SILK_W = 0.12


def _shapes():
    return os.path.basename(fpgen.PRETTY)[:-len(".pretty")] + ".3dshapes"


def attach_models(fp):
    ms = models3d.models_for(fp.name, _shapes())
    if ms:
        fp.models = ms
    return fp


def lfcsp8_ad8319():
    """AD8319ACPZ CP-8-1 (Rev. 0 p.18, fig. 39): 2 x 3 mm body, 8 leads 0.23 x 0.40 at 0.5 mm, EP 1.74 x 0.45.
    Drawn turned 90 deg from the datasheet's top view so pins 1-4 run down the left side (pin 1 top-left), 5-8 up
    the right. Land: lead + 0.25 out, + 0.05 in (0.70 x 0.25 at x = +-0.90); EP 1:1, paste 0.40 x 1.50.
    Checked 2026-11-13 (review C15): pad for pad the same as JLC's own land for C21652 (rows 0.90 from the centre,
    pads 0.28 x 0.705 at 0.5 mm, EP 1.74 x 0.45, pin 1 at a corner, counter-clockwise). Checked 2026-11-14 against
    Rev. D's outline (9/2017, CP-8-23, figure 39; the owner's PDF): body 3.00 x 2.00 x 0.75 mm, leads 0.23 wide (0.18 to
    0.30) and 0.40 long (0.30 to 0.55) at 0.50 BSC, exposed pad 1.74 (1.59 to 1.89) x 0.45 (0.30 to 0.60), pins
    1-4 along one long side and 5-8 back along the other, the pad tied to COMM: the same nominal sizes as CP-8-1,
    so the land is unchanged (each pad covers its lead with 0.25 mm toe and 0.05 mm heel; the exposed-pad land
    equals the nominal pad; 0.33 mm from it to the lead pads)."""
    f = FP("LFCSP-8-1EP_3x2mm_P0.5mm_AD8319",
           "AD8319ACPZ LFCSP-8 2 x 3 mm, 0.5 mm pitch, EP 0.45 x 1.74: checked against Rev. D's CP-8-23 outline "
           "(2026-11-14; the same nominal sizes as Rev. 0's CP-8-1), pad for pad JLC's land for C21652",
           datasheet="https://www.analog.com/media/en/technical-documentation/data-sheets/AD8319.pdf",
           ref_at=(0, -2.4), val_at=(0, 2.4), tags="LFCSP DFN AD8319")
    ys = (-0.75, -0.25, 0.25, 0.75)
    for i, y in enumerate(ys):
        f.pad(str(i + 1), -0.90, y, 0.70, 0.25, shape="roundrect")
        f.pad(str(8 - i), 0.90, y, 0.70, 0.25, shape="roundrect")
    f.pad("9", 0, 0, 0.45, 1.74, shape="rect", layers=("F.Cu", "F.Mask"))
    f.pad("9", 0, 0, 0.40, 1.50, shape="rect", layers=("F.Paste",))
    f.rect(-1.0, -1.5, 1.0, 1.5, layer="F.Fab")
    f.circle(-0.6, -1.1, 0.15, layer="F.Fab", w=0.1)
    f.line(-1.1, -1.6, 1.1, -1.6)            # silk: top and bottom edges, pin-1 dot outside the land
    f.line(-1.1, 1.6, 1.1, 1.6)
    f.circle(-1.55, -1.0, 0.1, fill=True)
    f.courtyard(-1.5, -1.85, 1.5, 1.85)
    return f


def buzzer_mlt5020():
    """MLT-5020 (Huawha datasheet p.4 'Dimension'): 5.0 x 5.0 x 2.0 body, three 1.5 x 0.8 terminals; the bottom view
    has pads top-right, bottom-left, bottom-right and the 45 deg chamfer top-left. Top view (this footprint): + bottom-
    left, - bottom-right, mechanical top-left, chamfer top-right. The drawing's x pitch is ambiguous, so the land is
    JLC's own (EasyEDA footprint of C94598: pads at x +-2.30, y +-1.75, pad 1 bottom-left, pad 3 top-left), with the
    pads 1.0 tall for the 0.8 terminals. Polarity from the drawing (pad 1 = +) - verify on a sample."""
    f = FP("Buzzer_MLT-5020_5x5mm",
           "MLT-5020 SMD magnetic buzzer 5 x 5 mm: pad 1 +, 2 -, 3 mechanical (datasheet p.4; land as JLC's EasyEDA "
           "footprint of C94598) - verify polarity", datasheet="https://datasheet.lcsc.com/lcsc/MLT-5020_C94598.pdf",
           ref_at=(0, -3.6), val_at=(0, 3.6), tags="buzzer magnetic SMD")
    f.pad("1", -2.30, 1.75, 1.7, 1.0, shape="roundrect")
    f.pad("2", 2.30, 1.75, 1.7, 1.0, shape="roundrect")
    f.pad("3", -2.30, -1.75, 1.7, 1.0, shape="roundrect")
    f.line(-2.5, -2.5, 1.1, -2.5, layer="F.Fab", w=0.1)
    f.line(1.1, -2.5, 2.5, -1.1, layer="F.Fab", w=0.1)
    f.line(2.5, -1.1, 2.5, 2.5, layer="F.Fab", w=0.1)
    f.line(2.5, 2.5, -2.5, 2.5, layer="F.Fab", w=0.1)
    f.line(-2.5, 2.5, -2.5, -2.5, layer="F.Fab", w=0.1)
    f.circle(0, 0, 0.4, layer="F.Fab", w=0.1)
    f.line(2.65, -0.9, 2.65, 1.0)            # silk: right side, top and bottom between the pads, + mark by pad 1
    f.line(-1.2, -2.65, 1.1, -2.65)
    f.line(1.1, -2.65, 2.65, -1.1)
    f.line(-1.2, 2.65, 1.2, 2.65)
    f.text("+", -2.3, 3.4, layer="F.SilkS", size=1.0)
    f.courtyard(-3.4, -2.95, 3.4, 2.95)
    return f


def banana_amass_245():
    """Amass 24.245.x 4 mm shrouded right-angle socket (product specification v2.0, 'PCB layout component side'):
    contact hole dia 2.20 at 13.50 behind the front mounting face (FMF) on the socket axis; four dia 1.20 retention
    holes at 7.14 and 17.30 (10.16 apart, 3.80 behind the contact) and +-5.08. Body 12.0 wide, 19.0 behind the FMF;
    barrel dia 11 reaches 14.0 ahead of it; axis 5.5 above the board. Origin at the contact, mouth toward -y (the FMF
    line at y = -13.5 sits on the board edge). Pads and drills as JLC's EasyEDA footprint of C7437326 (contact 3.5 /
    2.2, retention 2.6 / 1.3; it puts the 2.2 contact hole 3.80 from one retention column too); the retention pins are
    numbered 1 as well (harmless whether they are metal or not). Contact pin: the thick pin in the side view - verify
    on a sample."""
    f = FP("Banana_Amass_24.245_RA",
           "Amass 24.245.x 4 mm shrouded banana socket, right angle, CAT III 1 kV: holes from the maker's PCB layout; "
           "pad sizes, contact pin inferred - verify", datasheet="https://www.china-amass.com", smd=False,
           ref_at=(0, 7.0), val_at=(0, 8.5), tags="banana 4mm socket right angle")
    fmf = -13.5
    f.pad("1", 0, 0, 3.5, 3.5, shape="circle", layers=("*.Cu", "*.Mask"), drill=2.2)
    for dx in (-5.08, 5.08):
        for y in (fmf + 7.14, fmf + 17.30):
            f.pad("1", dx, y, 2.6, 2.6, shape="circle", layers=("*.Cu", "*.Mask"), drill=1.3)
    f.rect(-6.0, fmf, 6.0, fmf + 19.0, layer="F.Fab")
    f.rect(-5.5, fmf - 14.0, 5.5, fmf, layer="F.Fab")         # barrel ahead of the FMF (off the board)
    f.line(-6.0, fmf, 6.0, fmf, layer="Dwgs.User", w=0.1)
    f.text("FMF = board edge", 0, fmf + 1.0, layer="F.Fab", size=0.8)
    f.line(-6.12, fmf + 0.2, -6.12, fmf + 5.1)          # silk: sides (clear of the retention pads) and back edge
    f.line(-6.12, fmf + 9.2, -6.12, fmf + 15.2)
    f.line(6.12, fmf + 0.2, 6.12, fmf + 5.1)
    f.line(6.12, fmf + 9.2, 6.12, fmf + 15.2)
    f.line(-6.12, fmf + 19.12, 6.12, fmf + 19.12)
    f.courtyard(-6.4, fmf, 6.4, fmf + 19.25)
    return f


def xt30pw_f():
    """Amass XT30PW-F right-angle PCB socket (specification V1.2, 'Mounting Hole Diagram'): two dia 1.7 contact
    holes 5.0 apart and two dia 1.0 retention pegs 11.0 apart, 5.0 in front of the contacts; the mouth face is 9.0 in
    front of the pegs (drawing: flange 9.0 behind the mouth, body 9.9 wide, flange 13.3 wide). Origin between the
    contacts, mouth toward -y (the mouth line at y = -14.1 sits on the board edge). Pads and drills as JLC's
    EasyEDA footprint of C2913282 turned 180 (contacts 2.5 / 1.7, pegs 1.8 / 1.0). Polarity: the 3D model's chamfered
    cavity end is pad 2, and the XT30 convention is square end +, chamfered end - - verify against the housing's
    moulded marks on a sample."""
    f = FP("XT30PW-F_RA",
           "Amass XT30PW-F right-angle socket 15 A: holes from the maker's drawing, pad sizes as JLC's EasyEDA "
           "footprint; pad 1 +, pad 2 - (verify the moulded marks)", datasheet="https://www.china-amass.com",
           smd=False, ref_at=(0, 3.2), val_at=(0, 4.6), tags="XT30 power connector right angle")
    mouth = -14.1
    f.pad("1", 2.5, 0, 2.5, 2.5, shape="circle", layers=("*.Cu", "*.Mask"), drill=1.7)
    f.pad("2", -2.5, 0, 2.5, 2.5, shape="circle", layers=("*.Cu", "*.Mask"), drill=1.7)
    f.pad("3", -5.5, -5.0, 1.8, 1.8, shape="circle", layers=("*.Cu", "*.Mask"), drill=1.0)
    f.pad("4", 5.5, -5.0, 1.8, 1.8, shape="circle", layers=("*.Cu", "*.Mask"), drill=1.0)
    f.rect(-4.95, mouth, 4.95, -1.5, layer="F.Fab")
    f.rect(-6.65, -6.0, 6.65, -4.0, layer="F.Fab")
    f.line(-6.0, mouth, 6.0, mouth, layer="Dwgs.User", w=0.1)
    f.text("mouth = board edge", 0, mouth + 1.0, layer="F.Fab", size=0.8)
    f.line(-5.07, mouth + 0.2, -5.07, -6.2)  # silk: housing sides, clear of the peg pads, + and - by the contacts
    f.line(5.07, mouth + 0.2, 5.07, -6.2)
    f.text("+", 2.5, 2.1, layer="F.SilkS", size=1.0)
    f.text("-", -2.5, 2.1, layer="F.SilkS", size=1.0)
    f.courtyard(-6.9, mouth, 6.9, 1.5)
    return f


def aon7410_dfn8():
    """AOS DFN 3x3 EP power MOSFET (AON7410, the bench uA range bypass): land as JLC's EasyEDA footprint of C269266,
    pads 1-3 source and 4 gate on one row (y +1.5), 5-8 drain on the other (y -1.5), 0.4 x 0.8 at 0.65 mm, drain pad 9
    2.4 x 2.1 offset 0.35 toward the drain row. Pin 1 bottom left in this orientation (as EasyEDA, CPL rotation 0).
    Paste on pad 9: two 1.0 x 1.55 windows, 62 % (IPC check 3, 50 to 80 %; AOS gives no stencil, so as aos_dfn33)."""
    f = FP("AOS_DFN-8_3x3mm_AON7410",
           "AOS DFN 3x3 EP N-MOSFET (AON7410): land as JLC's EasyEDA footprint of C269266; 1-3 S, 4 G, 5-8 and pad 9 D",
           datasheet="https://www.aosmd.com/res/datasheets/AON7410.pdf", ref_at=(0, -2.9), val_at=(0, 2.9),
           tags="MOSFET DFN 3x3")
    for n, x in zip("1234", (-0.98, -0.32, 0.33, 0.98)):
        f.pad(n, x, 1.5, 0.4, 0.8)
    for n, x in zip("8765", (-0.98, -0.33, 0.33, 0.98)):
        f.pad(n, x, -1.5, 0.4, 0.8)
    f.pad("9", 0, -0.35, 2.4, 2.1, layers=("F.Cu", "F.Mask"))
    for x in (-0.6, 0.6):
        f.pad("", x, -0.35, 1.0, 1.55, layers=("F.Paste",))
    f.rect(-1.5, -1.5, 1.5, 1.5, layer="F.Fab")
    f.circle(-1.75, 1.95, 0.12, fill=True)    # pin 1 dot
    f.courtyard(-1.75, -2.15, 1.75, 2.15)
    return f


def aos_dfn33():
    """AOS DFN3.3x3.3_8L_EP1_S power MOSFET (AON7140 in the LM74900 switch cells, AON7262E in the bench converter and the
    J1 over-voltage switch). Land exactly as AOS's 'Recommended land pattern' (package outline PO-00093 rev H): pads
    1-3 S and 4 G 0.35 x 0.55 at 0.65 mm on y +1.425; the drain land 2.45 wide from y -1.70 to +0.58, drawn as the body
    (pad 9, 2.45 x 1.93, y -1.35..+0.58) plus four 0.40 x 0.35 tabs on its north edge (pads 8, 7, 6, 5 left to right,
    0.25 notches between them, 0.05 steps at the ends); overall 3.40. Top view, pin 1 bottom left (the outline's top
    view and JLC's EasyEDA footprints of C2758662 and C176755, so CPL rotation 0). Paste: pads 1-4 0.30 x 0.50, tabs
    0.34 x 0.29, the body two 1.02 x 1.445 windows (62 %, as cs_core's CSD25404Q3 stencil; AOS gives none). Mask: the
    board default. No via in any pad."""
    f = FP("AOS_DFN-8_3.3x3.3mm_EP",
           "AOS DFN3.3x3.3_8L_EP1_S N-MOSFET (AON7140, AON7262E): land as AOS PO-00093 rev H 'Recommended land "
           "pattern'; 1-3 S, 4 G, 5-8 (tabs) and pad 9 (body) D; pin 1 bottom left; paste windows ours (AOS gives none) "
           "- verify", datasheet="https://www.aosmd.com/res/datasheets/AON7140.pdf", ref_at=(0, -2.9), val_at=(0, 2.9),
           tags="MOSFET DFN 3.3x3.3 AON7140 AON7262E")
    cu = ("F.Cu", "F.Mask")
    xs = (-0.975, -0.325, 0.325, 0.975)
    for n, x in zip("1234", xs):                       # S S S G, bottom row left to right
        f.pad(n, x, 1.425, 0.35, 0.55, layers=cu)
        f.pad("", x, 1.425, 0.30, 0.50, layers=("F.Paste",))
    for n, x in zip("8765", xs):                       # drain tabs, top row left to right (8 above 1)
        f.pad(n, x, -1.525, 0.40, 0.35, layers=cu)
        f.pad("", x, -1.525, 0.34, 0.29, layers=("F.Paste",))
    f.pad("9", 0, -0.385, 2.45, 1.93, layers=cu)        # drain body y -1.35 .. +0.58
    for x in (-0.635, 0.635):
        f.pad("", x, -0.385, 1.02, 1.445, layers=("F.Paste",))
    f.rect(-1.65, -1.65, 1.65, 1.65, layer="F.Fab")
    f.line(-1.76, -1.2, -1.76, 1.2)                    # silk: the package sides, clear of every pad
    f.line(1.76, -1.2, 1.76, 1.2)
    f.circle(-1.75, 2.0, 0.12, fill=True)              # pin 1 dot
    f.courtyard(-1.95, -2.0, 1.95, 2.2)
    return f


def jack_pj320d():
    """SHOU HAN PJ-320D 3.5 mm 4-pole SMD jack (the probe pen socket). Pads and posts as JLC's EasyEDA footprint of
    C431535: pad 1 (A, sleeve) alone at (4.2, +3.5); pads 2 (D, ring 2), 3 (C, ring 1), 4 (B, tip) at x -4.2, -1.2,
    2.8 on y -3.5; 1.5 x 3.0 each; two 1.0 mm plastic posts at x -5.7 and 1.3. Body 12.1 x 6.1, the 5.0 mm barrel 2.0
    long in front: the mouth (-x) at x -9.4 sits on the board edge. Maker's drawing: contact D next to the mouth, B the
    deepest, A the plug body; which plug ring each pad meets is to check on a sample."""
    f = FP("Jack_3.5mm_PJ-320D",
           "PJ-320D 3.5 mm 4-pole SMD jack, land as JLC's EasyEDA footprint of C431535 (1 sleeve, 2 ring 2, 3 ring 1, "
           "4 tip); mouth -x on the board edge", smd=True,
           datasheet="https://datasheet.lcsc.com/datasheet/pdf/50aca6c1750ca25d6422baa81dc852bf.pdf",
           ref_at=(-2.0, 6.3), val_at=(-2.0, 7.6), tags="audio jack TRRS 3.5mm")
    f.pad("1", 4.2, 3.5, 1.5, 3.0)
    for n, x in (("2", -4.2), ("3", -1.2), ("4", 2.8)):
        f.pad(n, x, -3.5, 1.5, 3.0)
    for x in (-5.7, 1.3):
        f.pad("", x, 0, 1.0, 1.0, shape="circle", layers=("*.Cu", "*.Mask"), drill=1.0, kind="np_thru_hole")
    mouth = -9.4
    f.rect(-7.4, -3.05, 4.7, 3.05, layer="F.Fab")
    f.rect(mouth, -2.5, -7.4, 2.5, layer="F.Fab")
    f.line(mouth, -3.2, mouth, 3.2, layer="Dwgs.User", w=0.1)
    f.text("mouth = board edge", -2.0, 0, layer="F.Fab", size=0.7)
    f.line(-7.4, 3.05, 3.2, 3.05)              # silk: body sides between the pads
    for x0, x1 in ((-7.4, -5.2), (-3.2, -2.2), (-0.2, 1.8), (3.8, 4.7)):
        f.line(x0, -3.05, x1, -3.05)
    f.line(4.7, -3.05, 4.7, 1.8)
    f.line(-7.4, -3.05, -7.4, 3.05)
    f.courtyard(mouth, -5.25, 4.95, 5.25)
    return f


def lora1262():
    """NiceRF LoRa1262: 16 x 16 mm, 16 castellated pads at 2.0 mm, pin 1 top-left, counter-clockwise; NiceRF says it
    shares the LoRa1276-C1 package (RFM95W land). Copy of KiCad RF_Module:HOPERF_RFM9XW_SMD, renamed.
    Checked 2026-11-13 (review C15) against NiceRF's LoRa126X datasheet V2.1: p.8 numbers the pins on a top-view
    photo (1-8 along one side, 9-16 back along the other: counter-clockwise, as here); p.10 gives 16.00 +-0.2 over
    the pad edges, pads 1.70 x 1.20 at 2.00, the first 1.00 from the end. This land's pads (2.95 x 1.27, centred
    7.525 from the middle) cover each module pad, 0.25 mm further in and 1.0 mm past the module's edge."""
    old, new = "HOPERF_RFM9XW_SMD", "NiceRF_LoRa1262"
    with open(os.path.join(KICAD_FP, "RF_Module.pretty", old + ".kicad_mod"), encoding="utf-8") as fh:
        t = fh.read()
    t = t.replace(f'(footprint "{old}"', f'(footprint "{new}"', 1)
    t = re.sub(r'(\(property "Value" ")' + re.escape(old) + '"', r'\g<1>' + new + '"', t, count=1)
    t = re.sub(r'\(descr "[^"]*"\)', '(descr "NiceRF LoRa1262 (SX1262) 16 x 16 mm, 2.0 mm pitch: copy of KiCad '
               'RF_Module:HOPERF_RFM9XW_SMD (NiceRF: same package as the LoRa1276-C1 / RFM95W). Pin 1 top-left, '
               'counter-clockwise; pins and pad sizes checked against NiceRF datasheet V2.1 p.8 and p.10, '
               '2026-11-13")', t, count=1)
    for s, e in reversed([(m.start(), _end(t, m.start())) for m in re.finditer(r'\t\(model ', t)]):
        t = t[:s] + t[e:]
    ms = models3d.models_for(new, _shapes())
    if ms:
        i = t.rindex(")")
        t = t[:i] + "".join(fpgen.model_block(*m) for m in ms) + t[i:]
    os.makedirs(fpgen.PRETTY, exist_ok=True)
    p = os.path.join(fpgen.PRETTY, new + ".kicad_mod")
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(t)
    return p


def _end(t, s):
    depth = 0
    for k in range(s, len(t)):
        if t[k] == "(":
            depth += 1
        elif t[k] == ")":
            depth -= 1
            if depth == 0:
                e = k + 1
                return e + 1 if e < len(t) and t[e] == "\n" else e
    raise ValueError("unbalanced")


def main():
    paths = [attach_models(f()).write() for f in (lfcsp8_ad8319, buzzer_mlt5020, banana_amass_245, xt30pw_f,
                                                 aon7410_dfn8, aos_dfn33, jack_pj320d)]
    paths.append(lora1262())
    for p in paths:
        print("wrote", p)


if __name__ == "__main__":
    main()
