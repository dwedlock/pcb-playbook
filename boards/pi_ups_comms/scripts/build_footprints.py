"""Generate the custom footprints into mother_hat.pretty (run: python build_footprints.py)."""
import json
import os

from fpgen import FP, PRETTY
import paths

REF = paths.REF
KICAD_FP = paths.KFP


def bl5340pa():
    # Ezurio's official land pattern (BL5340PA_PCB_Footprint_DXF.DXF + Altium PcbDoc, see ref/bl5340pa_official_pads.json):
    # module-centre origin, y down, 0.50 mm square pads, 0.0508 mm mask expansion, paste 1:1
    pads = json.load(open(os.path.join(REF, "bl5340pa_official_pads.json")))["pads"]
    assert len(pads) == 97, len(pads)
    f = FP("BL5340PA_453-00076", "Ezurio BL5340PA, external antenna (MHF4) 453-00076, 21x10 mm, 97 pads. Land pattern from "
           "Ezurio's official DXF/PcbDoc: 0.50 mm square pads, 0.05 mm mask expansion, 1:1 paste",
           "https://www.ezurio.com/documentation/datasheet-bl5340pa-series", ref_at=(0, -7.3), val_at=(0, 7.3))
    for n in sorted(pads, key=int):
        p = pads[n]
        f.pad(n, p["x"], p["y"], p["w"], p["h"], shape="rect", mask_margin=0.05)
    f.rect(-10.5, -5, 10.5, 5, "F.Fab", 0.1)
    f.rect(-10.5, -5, 10.5, 5, "F.SilkS", 0.12)
    f.courtyard(-10.75, -5.25, 10.75, 5.25)
    f.circle(-0.5, 5.9, 0.25, "F.SilkS", 0.12, fill=True)          # pin 1 marker (below pad 1)
    f.circle(4.1, -3.5, 1.5, "F.Fab", 0.1)                          # MHF4 receptacle (6.4 mm from right edge, 1.5 from top)
    f.text("MHF4", 4.1, -3.5, "F.Fab", 0.6)
    f.path = f.write()
    return f


def me25ls03():
    f = FP("Minew_ME25LS03", "Minew ME25LS03 (nRF54L15 + SX1262) LoRa/BLE module, 15x25 mm, 36 pads at 1.0 mm. Antenna end (top) "
           "must overhang a board notch: no copper or parts within 4 mm", "https://en.minewsemi.com/file/ME25LS03_Datasheet_K_EN.pdf",
           ref_at=(0, -15.5), val_at=(0, 15.5))
    for i in range(18):
        y = -5.25 + i * 1.0
        f.pad(str(i + 1), -6.95, y, 1.7, 0.6, shape="roundrect")             # left column, pin 1 at the top
        f.pad(str(36 - i), 6.95, y, 1.7, 0.6, shape="roundrect")             # right column, pin 36 at the top
    f.rect(-7.5, -12.5, 7.5, 12.5, "F.Fab", 0.1)
    f.line(-7.5, -12.5, 7.5, -12.5, "F.SilkS")
    f.line(-7.5, -12.5, -7.5, -6.6, "F.SilkS"); f.line(7.5, -12.5, 7.5, -6.6, "F.SilkS")
    f.line(-7.5, 12.5, 7.5, 12.5, "F.SilkS")
    f.line(-7.5, 7.6, -7.5, 12.5, "F.SilkS"); f.line(7.5, 7.6, 7.5, 12.5, "F.SilkS")
    f.rect(-7.5, -12.5, 7.5, -5.55, "Dwgs.User", 0.1)                        # antenna zone
    f.text("ANT: keep clear 4 mm", 0, -9, "Dwgs.User", 0.8)
    f.courtyard(-8.0, -12.75, 8.0, 12.75)
    f.circle(-8.4, -5.0, 0.25, "F.SilkS", 0.12, fill=True)                   # pin 1 (kept on the board: the module top overhangs the notch)
    f.path = f.write()
    return f


def ma5532():
    # Coilcraft Doc 1029-1 recommended land pattern: 1.3 x 3.2 pads, 8.0 mm inner gap
    f = FP("Coilcraft_MA5532-AE", "Coilcraft MA5532-AE 100 uH 500 kHz antenna coil for AS3935 (11.7 x 3.5 x 2.6 mm)",
           "https://www.coilcraft.com/getmedia/1029-1-ma5532-ae", ref_at=(0, -3.3), val_at=(0, 3.3))
    f.pad("1", -4.65, 0, 1.3, 3.2, shape="rect")
    f.pad("2", 4.65, 0, 1.3, 3.2, shape="rect")
    f.rect(-5.85, -1.75, 5.85, 1.75, "F.Fab", 0.1)
    f.line(-3.7, -1.9, 3.7, -1.9, "F.SilkS"); f.line(-3.7, 1.9, 3.7, 1.9, "F.SilkS")
    f.courtyard(-6.1, -2.0, 6.1, 2.0)
    f.path = f.write()
    return f


def xl2020_sk6812b():
    # Xinglight XL-2020RGBC-SK6812B datasheet p.11, top view: 6 terminals, pin 1 (DO) at the dot corner (+x,+y), numbered
    # counter-clockwise: right column 1 DO / 2 NC / 3 GND (bottom to top), left column 4 DI2 / 5 DI1 / 6 VDD (top to bottom).
    # Recommended soldering pattern: 0.85 x 0.45 pads, 0.80 row pitch; column centres +-0.675 (measured on the to-scale drawing).
    # DI1 and NC must be connected (datasheet note); DI2 takes the previous LED's DI1 net (backup data path).
    f = FP("LED_XL-2020RGBC-SK6812B_2.0x2.0mm", "Xinglight XL-2020RGBC-SK6812B addressable RGB LED, 2.0x2.0 mm, 6 pads: "
           "1 DO, 2 NC (tie to DI1), 3 GND, 4 DI2, 5 DI1, 6 VDD. MSL 5", "", ref_at=(0, -1.9), val_at=(0, 1.9))
    for n, x, y in (("1", 0.675, 0.8), ("2", 0.675, 0.0), ("3", 0.675, -0.8),
                    ("4", -0.675, -0.8), ("5", -0.675, 0.0), ("6", -0.675, 0.8)):
        f.pad(n, x, y, 0.85, 0.45, shape="rect")
    f.rect(-1, -1, 1, 1, "F.Fab", 0.1)
    f.line(-1.15, -1.25, 1.15, -1.25, "F.SilkS"); f.line(-1.15, 1.25, 1.15, 1.25, "F.SilkS")
    f.circle(1.5, 1.4, 0.15, "F.SilkS", 0.12, fill=True)                       # pin 1 (DO) = package dot corner
    f.courtyard(-1.3, -1.3, 1.3, 1.3)
    f.path = f.write()
    return f


def wsl2512_kelvin():
    # Vishay WSL2512 5-6.9 mOhm (wsl.pdf p.2): solder pads a 2.11 x b 3.68, gap 3.18 -> centres +-2.645, terminal T 1.19.
    # Each pad is split: an L-shaped power pad plus a 0.7 mm sense pad at the inner edge of the terminal (the end of the
    # element), 0.2 mm apart, joined only by the resistor terminal itself. Pads 1/4 = power, 2/3 = sense (Device:R_Shunt).
    # Sense pads sit on the -y side (toward the INA226 when placed at rot 0).
    f = FP("R_WSL2512_Kelvin_4pad", "Vishay WSL2512 current shunt (5 mOhm), Vishay land pattern a=2.11 b=3.68 l=3.18, split into "
           "power pads 1/4 and Kelvin sense pads 2/3 at the terminal inner edges", "https://www.vishay.com/docs/30100/wsl.pdf",
           ref_at=(0, -2.9), val_at=(0, 2.9))
    for s, pw, sn in ((-1, "1", "2"), (1, "4", "3")):
        xi, xo = 1.59 * s, 3.70 * s                                          # pad inner / outer edge
        f.poly_pad(pw, [(xi, -0.69), (2.69 * s, -0.69), (2.69 * s, -1.84), (xo, -1.84), (xo, 1.84), (xi, 1.84)])
        f.pad(sn, 2.14 * s, -1.24, 0.7, 0.7, shape="rect")                   # x 1.79..2.49: over the terminal inner edge (1.985)
    f.rect(-3.175, -1.59, 3.175, 1.59, "F.Fab", 0.1)
    f.line(-1.2, -1.85, 1.2, -1.85, "F.SilkS"); f.line(-1.2, 1.85, 1.2, 1.85, "F.SilkS")
    f.courtyard(-3.95, -2.1, 3.95, 2.1)
    f.path = f.write()
    return f


def wsl2512_kelvin_10m():
    # Vishay WSL2512 7 mOhm-0.5 Ohm (wsl.pdf p.2, rev 23-Nov-2023): solder pads a 1.65 x b 3.68, gap l 4.06 -> pad edges
    # +-2.03..3.68, terminal T 0.76 (inner edge +-2.413). Same split as R_WSL2512_Kelvin_4pad: an L-shaped power pad plus a 0.7 mm
    # sense pad over the terminal inner edge, 0.2 mm apart, joined only by the resistor terminal. Pads 1/4 = power, 2/3 = sense.
    # Rev B charger shunts RAC and RSR (10 mOhm): the sense pads feed only the BQ24133 ACP/ACN and SRP/SRN pins.
    f = FP("R_WSL2512_Kelvin_4pad_7m-500m", "Vishay WSL2512 current shunt (7 mOhm to 0.5 Ohm), Vishay land pattern a=1.65 b=3.68 "
           "l=4.06, split into power pads 1/4 and Kelvin sense pads 2/3 at the terminal inner edges",
           "https://www.vishay.com/docs/30100/wsl.pdf", ref_at=(0, -2.9), val_at=(0, 2.9))
    for s, pw, sn in ((-1, "1", "2"), (1, "4", "3")):
        xi, xo = 2.03 * s, 3.68 * s                                          # pad inner / outer edge
        f.poly_pad(pw, [(xi, -0.69), (2.95 * s, -0.69), (2.95 * s, -1.84), (xo, -1.84), (xo, 1.84), (xi, 1.84)])
        f.pad(sn, 2.40 * s, -1.24, 0.7, 0.7, shape="rect")                   # x 2.05..2.75: over the terminal inner edge (2.413)
    f.rect(-3.175, -1.59, 3.175, 1.59, "F.Fab", 0.1)
    f.line(-1.6, -1.85, 1.6, -1.85, "F.SilkS"); f.line(-1.6, 1.85, 1.6, 1.85, "F.SilkS")
    f.courtyard(-3.95, -2.1, 3.95, 2.1)
    f.path = f.write()
    return f


def tdson8_fl():
    # Infineon PG-TDSON-8 FL (BSC014N04LSI datasheet Fig.2 'Recommended Boardpads'): pins 1-3 are one source bar
    # (3.2 x 1.1 mm), gate pad 0.5 x 1.1 mm, 0.77 mm gap. Drain pad, paste and outline are KiCad's TDSON-8-1 unchanged.
    import re
    src = os.path.join(paths.KFP, "Package_TO_SOT_SMD.pretty",
                       "TDSON-8-1.kicad_mod")
    s = open(src, encoding="utf-8").read()
    pads = re.findall(r'\t\(pad "[1-4]" smd roundrect\n(?:\t\t.*\n)*?\t\)\n', s)
    assert len(pads) == 4, len(pads)
    for p in pads:
        s = s.replace(p, "")
    new = ('\t(pad "1" smd rect\n\t\t(at -2.775 -0.715)\n\t\t(size 1.1 3.2)\n\t\t(layers "F.Cu" "F.Mask" "F.Paste")\n'
           '\t\t(solder_paste_margin -0.05)\n\t)\n'
           '\t(pad "2" smd rect\n\t\t(at -2.775 -0.635)\n\t\t(size 0.5 0.5)\n\t\t(layers "F.Cu")\n\t)\n'
           '\t(pad "3" smd rect\n\t\t(at -2.775 0.635)\n\t\t(size 0.5 0.5)\n\t\t(layers "F.Cu")\n\t)\n'
           '\t(pad "4" smd rect\n\t\t(at -2.775 1.905)\n\t\t(size 1.1 0.5)\n\t\t(layers "F.Cu" "F.Mask" "F.Paste")\n'
           '\t\t(solder_paste_margin -0.05)\n\t)\n')
    s = s.replace('\t(pad "5" smd rect', new + '\t(pad "5" smd rect', 1)
    s = s.replace('(footprint "TDSON-8-1"', '(footprint "Infineon_PG-TDSON-8_FL"', 1)
    s = re.sub(r'\(descr "[^"]*"\)', '(descr "Infineon PG-TDSON-8 FL (BSC014N04LSI): pins 1-3 one 3.2x1.1 mm source bar, '
               'gate 0.5x1.1 mm, per datasheet Fig.2 recommended boardpads; drain pad as TDSON-8-1")', s, count=1)
    s = re.sub(r'(\(property "Value" )"TDSON-8-1"', r'\1"Infineon_PG-TDSON-8_FL"', s, count=1)
    path = os.path.join(PRETTY, "Infineon_PG-TDSON-8_FL.kicad_mod")
    open(path, "w", encoding="utf-8").write(s)

    class _R:
        pass
    r = _R(); r.path = path
    return r


def mounting_hole_43():
    # KiCad's M2.5 ISO7380 pad hole with the pad reduced from 4.5 to 4.3 mm: the right-hand hole's pad must clear the camera
    # notch by the 0.3 mm copper-to-edge rule. A project footprint keeps board, library and Altium copies identical.
    import re
    src = os.path.join(KICAD_FP, "MountingHole.pretty", "MountingHole_2.7mm_M2.5_ISO7380_Pad.kicad_mod")
    s = open(src, encoding="utf-8").read()
    assert s.count("(size 4.5 4.5)") == 1
    s = s.replace("(size 4.5 4.5)", "(size 4.3 4.3)")
    s = s.replace('(footprint "MountingHole_2.7mm_M2.5_ISO7380_Pad"', '(footprint "MountingHole_2.7mm_M2.5_Pad4.3"', 1)
    s = re.sub(r'\(descr "[^"]*"\)', '(descr "Mounting hole 2.7 mm, M2.5, 4.3 mm GND pad (KiCad ISO7380 pad reduced to clear '
               'the camera notch by the 0.3 mm edge rule)")', s, count=1)
    s = re.sub(r'(\(property "Value" )"MountingHole_2.7mm_M2.5_ISO7380_Pad"', r'\1"MountingHole_2.7mm_M2.5_Pad4.3"', s, count=1)
    path = os.path.join(PRETTY, "MountingHole_2.7mm_M2.5_Pad4.3.kicad_mod")
    open(path, "w", encoding="utf-8").write(s)

    class _R:
        pass
    r = _R(); r.path = path
    return r


def sma_edge_no_bottom_paste():
    # KiCad's Amphenol 132289 edge-launch SMA with the bottom GND legs' paste removed: the board has one top-side reflow, the
    # two bottom legs are hand-soldered afterwards (keeps B.Mask openings, so no bottom stencil is generated).
    import re
    src = os.path.join(KICAD_FP, "Connector_Coaxial.pretty", "SMA_Amphenol_132289_EdgeMount.kicad_mod")
    s = open(src, encoding="utf-8").read()
    assert s.count('(layers "B.Cu" "B.Mask" "B.Paste")') == 2
    s = s.replace('(layers "B.Cu" "B.Mask" "B.Paste")', '(layers "B.Cu" "B.Mask")')
    # drop the 0.5 mm pin-1 triangle (its only silk artwork): an SMA needs no pin-1 mark, and it sat exactly where the
    # ME25LS03 bench-pad label column runs (test_pads.labels)
    tri = re.compile(r'\t\(fp_line\s*\(start -3\.71 -?0\.25\)\s*\(end -3\.[27]1 -?0(?:\.25)?\).*?\(layer "F\.SilkS"\).*?\n\t\)\n'
                     r'|\t\(fp_line\s*\(start -3\.21 0\)\s*\(end -3\.71 -0\.25\).*?\(layer "F\.SilkS"\).*?\n\t\)\n', re.S)
    s, n_tri = tri.subn("", s)
    assert n_tri == 3, n_tri
    s = s.replace('(footprint "SMA_Amphenol_132289_EdgeMount"', '(footprint "SMA_Amphenol_132289_EdgeMount_NoBottomPaste"', 1)
    s = re.sub(r'(\(property "Value" )"SMA_Amphenol_132289_EdgeMount"', r'\1"SMA_Amphenol_132289_EdgeMount_NoBottomPaste"', s, count=1)
    path = os.path.join(PRETTY, "SMA_Amphenol_132289_EdgeMount_NoBottomPaste.kicad_mod")
    open(path, "w", encoding="utf-8").write(s)

    class _R:
        pass
    r = _R(); r.path = path
    return r


def testpoint_tight():
    # KiCad's 1.0 mm SMD test pad with a 0.75 mm courtyard radius (pad + 0.25 mm, the IPC nominal excess) instead of 1.0 mm:
    # the bench test pads (test_pads.py) sit in pairs in the small gaps beside J4, 1.65-1.83 mm apart. Copper, mask and silk
    # ring are unchanged; still excluded from the BOM and the pick-and-place file.
    import re
    src = os.path.join(KICAD_FP, "TestPoint.pretty", "TestPoint_Pad_D1.0mm.kicad_mod")
    s = open(src, encoding="utf-8").read()
    crt = re.compile(r'(\(fp_circle\s*\(center 0 0\)\s*\(end )1 0(\).*?\(layer "F\.CrtYd"\))', re.S)
    assert len(crt.findall(s)) == 1
    s = crt.sub(r"\g<1>0.75 0\g<2>", s)
    s = s.replace('(footprint "TestPoint_Pad_D1.0mm"', '(footprint "TestPoint_Pad_D1.0mm_Tight"', 1)
    s = re.sub(r'\(descr "[^"]*"\)', '(descr "SMD test pad, diameter 1.0 mm, courtyard radius 0.75 mm (KiCad TestPoint_Pad_D1.0mm '
               'with the IPC nominal 0.25 mm courtyard excess)")', s, count=1)
    s = re.sub(r'(\(property "Value" )"TestPoint_Pad_D1.0mm"', r'\1"TestPoint_Pad_D1.0mm_Tight"', s, count=1)
    path = os.path.join(PRETTY, "TestPoint_Pad_D1.0mm_Tight.kicad_mod")
    open(path, "w", encoding="utf-8").write(s)

    class _R:
        pass
    r = _R(); r.path = path
    return r


def pin_socket_hat():
    # Female 2x20 receptacle soldered on the BOTTOM side (body faces the Pi); pins pass through to the top solder pads.
    # Coordinates as seen from the top: even pins on the row nearer the Pi's edge (y up on screen), pin 1 at the left.
    f = FP("PinSocket_2x20_HAT_Bottom", "2x20 2.54 mm female GPIO receptacle mounted on the underside of a Pi HAT (through-hole "
           "tails soldered on top). Body drawn on B layers", "", smd=False, ref_at=(0, -5.5), val_at=(0, 5.5))
    for n in range(1, 41):
        col = (n - 1) // 2
        x = (col - 9.5) * 2.54
        y = -1.27 if n % 2 == 0 else 1.27
        f.pad(str(n), x, y, 1.7, 1.7, shape="rect" if n == 1 else "circle", layers=("*.Cu", "*.Mask"), drill=1.0)
    f.rect(-25.4, -2.54, 25.4, 2.54, "B.Fab", 0.1)
    f.rect(-25.4, -2.54, 25.4, 2.54, "B.SilkS", 0.12)
    f.rect(-25.4, -2.6, 25.4, 2.6, "B.CrtYd", 0.05)
    f.rect(-24.9, -2.3, 24.9, 2.3, "F.CrtYd", 0.05)
    f.circle(-24.13, 3.3, 0.25, "F.SilkS", 0.12, fill=True)   # pin 1 marker, top side
    f.path = f.write()
    return f


if __name__ == "__main__":
    for fn in (bl5340pa, me25ls03, ma5532, xl2020_sk6812b, wsl2512_kelvin, wsl2512_kelvin_10m, tdson8_fl, mounting_hole_43, sma_edge_no_bottom_paste,
               pin_socket_hat, testpoint_tight):
        print(fn.__name__, fn().path)
