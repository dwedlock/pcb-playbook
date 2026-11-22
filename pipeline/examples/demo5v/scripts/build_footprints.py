"""demo5v rev B's own footprints (demo5v.pretty), written from the exact part's datasheet drawing.

Run by pipeline/pcb.py at gate P and gate A (board.py FOOTPRINT_BUILDER, default build_footprints); by hand:
    PCB_PROJECT=<board dir> python ../../engine/run.py build_footprints
Origin at the package centre, top view, KiCad y down, mm, pad numbers = datasheet pin numbers.

Why a board footprint (the owner's card 2026-11-20, "Re-open gate P for U8's land"): KiCad's generic
VSSOP-8_2.3x2mm_P0.5mm has 0.35 mm pads, 0.15 mm apart, under the board's 0.2 mm power-class clearance. TI's own
land for the exact part has 0.3 mm pads, 0.2 mm apart."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fpgen import FP  # noqa: E402

DS_TI_LVC1G74 = "https://www.ti.com/lit/ds/symlink/sn74lvc1g74.pdf"


def vssop8_ti_dcu():
    """SN74LVC1G74DCUR, TI DCU0008A (datasheet package pages, drawings 4225266/A): body 1.9-2.1 mm along the pin rows,
    2.2-2.4 mm across, lead tips 3.0-3.2 mm, leads 0.17-0.25 wide at 0.5 mm, foot 0.20-0.35 long. Land pattern
    example: 8X (0.3) x 8X (0.85) pads, 6X (0.5) pitch, rows (3.1) apart centre to centre, non-solder-mask-defined with
    0.05 mm mask clearance. Pins 1-4 down the left side (pin 1 top-left), 5-8 up the right (8 top-right)."""
    f = FP("VSSOP-8_2.3x2mm_P0.5mm_TI_DCU0008A",
           "SN74LVC1G74DCUR VSSOP-8 (TI DCU0008A): TI's land pattern example, 0.3 x 0.85 mm pads at 0.5 mm, rows "
           "3.1 mm apart (centre to centre), NSMD 0.05 mm",
           datasheet=DS_TI_LVC1G74, ref_at=(0, -2.1), val_at=(0, 2.1), tags="VSSOP DCU US8 SN74LVC1G74",
           model="${KICAD10_3DMODEL_DIR}/Package_SO.3dshapes/VSSOP-8_2.3x2mm_P0.5mm.step")
    for i, y in enumerate((-0.75, -0.25, 0.25, 0.75)):
        f.pad(str(i + 1), -1.55, y, 0.85, 0.3, shape="roundrect", mask_margin=0.05)
        f.pad(str(8 - i), 1.55, y, 0.85, 0.3, shape="roundrect", mask_margin=0.05)
    f.rect(-1.15, -1.0, 1.15, 1.0, layer="F.Fab")               # body 2.3 x 2.0 nominal
    f.circle(-0.75, -0.6, 0.15, layer="F.Fab", w=0.1)
    f.line(-0.85, -1.1, 0.85, -1.1)                              # silk: top and bottom edges, pin-1 dot by pad 1
    f.line(-0.85, 1.1, 0.85, 1.1)
    f.circle(-1.55, -1.25, 0.1, fill=True)
    f.courtyard(-2.25, -1.4, 2.25, 1.4)
    return f


def main():
    for f in (vssop8_ti_dcu,):
        print("wrote", f().write())


if __name__ == "__main__":
    main()
