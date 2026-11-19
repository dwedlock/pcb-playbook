"""Bench-test-pad map for the README: top and bottom views (bottom mirrored, as seen from below) with each pad coloured by
group and labelled with its silk label and function. Writes renders/test_pads_top.png and renders/test_pads_bottom.png.

    python test_pad_map.py [board.kicad_pcb]      (KiCad python; default: the project board)
"""
import os
import sys

import pcbnew
from PIL import Image, ImageDraw, ImageFont

import test_pads
from design import ROLE
import paths

PRJ = paths.PRJ
S = 13.0                     # px per mm
PAD = 60                     # px margin
FUNC = {
    "tp_pi_gpio9": "GPIO9 MISO", "tp_pi_gpio11": "GPIO11 SCLK", "tp_pi_gpio8": "GPIO8 CE0", "tp_pi_gpio7": "GPIO7 CE1",
    "tp_me_p0_03": "I2C SCL", "tp_me_p0_02": "I2C SDA", "tp_me_p1_12": "AIN5", "tp_me_p1_11": "SPI SCK/AIN4",
    "tp_me_p1_13": "MOSI/AIN6", "tp_me_p1_14": "MISO/AIN7", "tp_me_p1_15": "SPI CS", "tp_me_p1_04": "UART TX/AIN0",
    "tp_me_p1_05": "UART RX/AIN1", "tp_bl_p1_02": "I2C SDA", "tp_bl_p1_03": "I2C SCL", "tp_bl_p0_08": "SPI SCK",
    "tp_bl_p0_09": "SPI MOSI", "tp_bl_p0_10": "SPI MISO", "tp_bl_p0_11": "SPI CS", "tp_bl_p0_12": "MCK / D-C",
    "tp_bl_p0_16": "GPIO", "tp_bl_p0_26": "AIN5", "tp_bl_p0_28": "AIN7", "tp_bl_p1_10": "UART RX", "tp_bl_p1_15": "UART TX",
    "tp_bl_3v3a": "+3V3_H", "tp_bl_3v3b": "+3V3_H", "tp_i2s_bclk": "I2S BCLK", "tp_i2s_lrck": "I2S LRCK",
    "tp_i2s_sdout": "I2S BL out", "tp_i2s_sdin": "I2S BL in", "tp_gnss_ext": "GNSS EXTINT", "tp_led_do": "LED data out",
    "tp_led_5v": "+5V",
}
COLOUR = {"pi": (200, 60, 60), "me": (40, 120, 200), "bl": (30, 150, 90), "i2s": (190, 110, 20), "gnss": (130, 70, 170),
          "led": (200, 60, 160)}
GROUP = {"pi": "Pi GPIO", "me": "ME25LS03", "bl": "BL5340PA", "i2s": "I2S (BL side)", "gnss": "GNSS", "led": "LED chain"}
BIG = {"u_bl": "BL5340PA U10", "u_me": "ME25LS03 U11", "u_gnss": "SAM-M10Q U12", "j_pi": "J4 Pi header", "u_as": "AS3935",
       "j_lora": "J7 SMA", "j_bl_swd": "J5", "j_me_swd": "J6", "r_i2s_bclk": "R26", "r_i2s_lrck": "R27", "r_i2s_din": "R28",
       "r_i2s_dout": "R29", "led7": "D10"}


def font(size):
    for f in ("arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default()


def render(b, side, out, window=None, scale=S, title_extra=""):
    TO = pcbnew.ToMM
    bb = b.GetBoardEdgesBoundingBox()
    x0, y0, x1, y1 = window or (TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom()))
    S = scale
    W, H = int((x1 - x0) * S) + 2 * PAD + 520, int((y1 - y0) * S) + 2 * PAD + 40
    mirror = side == "B"

    def P(x, y):
        px = (x1 - x) if mirror else (x - x0)
        return PAD + px * S, PAD + 30 + (y - y0) * S

    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    ps = pcbnew.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(ps, False)
    o = ps.Outline(0)
    pts = [P(TO(o.CPoint(i).x), TO(o.CPoint(i).y)) for i in range(o.PointCount())]
    d.polygon(pts, fill=(236, 242, 236), outline=(60, 60, 60))
    cy_layer = pcbnew.B_CrtYd if side == "B" else pcbnew.F_CrtYd
    inv = {v: k for k, v in ROLE.items()}
    f_small, f_mid, f_big = font(12), font(14), font(20)
    for fp in b.GetFootprints():
        role = inv.get(fp.GetReference())
        if role in test_pads.roles():
            continue
        cy = fp.GetCourtyard(cy_layer)
        if cy.OutlineCount() == 0 and role in BIG:
            cy = fp.GetCourtyard(pcbnew.F_CrtYd)           # show top parts faintly on the bottom view for orientation
        if cy.OutlineCount() == 0:
            continue
        ol = cy.Outline(0)
        pp = [P(TO(ol.CPoint(i).x), TO(ol.CPoint(i).y)) for i in range(ol.PointCount())]
        if len(pp) > 2:
            d.polygon(pp, outline=(170, 170, 170))
        if role in BIG and (fp.IsFlipped() == (side == "B") or role in ("u_bl", "u_me", "u_gnss", "j_pi")) and not window:
            c = fp.GetCourtyard(cy_layer if fp.GetCourtyard(cy_layer).OutlineCount() else pcbnew.F_CrtYd).BBox().GetCenter()
            cx, cyy = P(TO(c.x), TO(c.y))
            t = BIG[role] + ("" if fp.IsFlipped() == (side == "B") else " (other side)")
            d.text((cx, cyy), t, fill=(110, 110, 110), font=f_small, anchor="mm")
    rows = [row for row in test_pads.PADS if row[3] == side]
    r = 0.5 * S
    circles = []
    for role, lab, net, s_, (x, y), *_ in rows:
        cx, cy_ = P(x, y)
        circles.append((cx - r - 2, cy_ - r - 2, cx + r + 2, cy_ + r + 2))
        d.ellipse((cx - r, cy_ - r, cx + r, cy_ + r), fill=COLOUR[role.split("_")[1]], outline=(0, 0, 0))

    def hit(a, c):
        return not (a[2] <= c[0] or c[2] <= a[0] or a[3] <= c[1] or c[3] <= a[1])

    placed = []
    for role, lab, net, s_, (x, y), *_ in rows:
        col = COLOUR[role.split("_")[1]]
        cx, cy_ = P(x, y)
        func = FUNC.get(role, "GND" if net == "GND" else "")
        txt = lab if not func or func == lab else f"{lab} {func}"
        tw = d.textlength(txt, font=f_mid); th = 16
        spot = None
        for k in range(0, 12):                        # right, left, then further out and staggered up/down with a leader line
            for dx, dy in ((r + 4, 0), (-r - 4 - tw, 0), (r + 4, -th), (r + 4, th), (-r - 4 - tw, -th), (-r - 4 - tw, th)):
                ox = dx + (k * 14 if dx > 0 else -k * 14)
                oy = dy + (k // 2) * (th if k % 2 else -th)
                bx = (cx + ox, cy_ + oy - th / 2, cx + ox + tw, cy_ + oy + th / 2)
                if bx[0] < 2 or bx[2] > W - 330:
                    continue
                if any(hit(bx, o) for o in placed) or any(hit(bx, o) for o in circles):
                    continue
                spot = (bx, k > 0 or dy != 0)
                break
            if spot:
                break
        if not spot:
            continue
        bx, lead = spot
        if lead:
            ex = bx[0] if bx[0] > cx else bx[2]
            d.line((cx, cy_, ex, (bx[1] + bx[3]) / 2), fill=col, width=1)
        d.text((bx[0], (bx[1] + bx[3]) / 2), txt, fill=col, font=f_mid, anchor="lm")
        placed.append(bx)
    title = f"Bench test pads - {'TOP' if side == 'F' else 'BOTTOM (seen from below, mirrored)'}{title_extra} - mother_hat rev A"
    d.text((PAD, 14), title, fill=(0, 0, 0), font=f_big)
    ly = PAD + 40
    lx = W - 300
    for g, name in GROUP.items():
        if not any(row[3] == side and row[0].split("_")[1] == g for row in test_pads.PADS):
            continue
        d.ellipse((lx, ly, lx + 14, ly + 14), fill=COLOUR[g], outline=(0, 0, 0))
        d.text((lx + 22, ly + 7), name, fill=(0, 0, 0), font=f_mid, anchor="lm")
        ly += 24
    d.text((lx, ly + 10), "1.0 mm pads, 3.3 V logic,\nno protection.\nSee README 5c.", fill=(80, 80, 80), font=f_small)
    im = im.crop((0, 0, W, H))
    im.save(out)
    return out


if __name__ == "__main__":
    brd = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PRJ, "mother_hat.kicad_pcb")
    b = pcbnew.LoadBoard(brd)
    os.makedirs(os.path.join(PRJ, "renders"), exist_ok=True)
    outdir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(PRJ, "renders")
    for side, name in (("F", "test_pads_top.png"), ("B", "test_pads_bottom.png")):
        print(render(b, side, os.path.join(outdir, name)))
    # close-up of the BL5340PA cluster under the module (KiCad mm window), where the pads sit 2 mm apart
    print(render(b, "B", os.path.join(outdir, "test_pads_bottom_bl5340pa.png"), window=(20.5, 24.5, 37.5, 40.0), scale=42,
                 title_extra=" - BL5340PA close-up"))
