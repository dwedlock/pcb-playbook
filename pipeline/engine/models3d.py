"""3D bodies for footprints whose stock KiCad model is not installed, or that have none (custom footprints).

Bodies are LCSC/EasyEDA models (what JLC's assembly viewer shows), fetched into <project>/<name>.3dshapes by
fetch_3d.py (the folders are gitignored). offset (mm, KiCad 3D axes: +y = up on the top view) and rotate (deg about z)
place the EasyEDA body - which sits on EasyEDA's own footprint origin - on OUR footprint: they are the rigid transform
from the EasyEDA footprint's pads to ours (`python fetch_3d.py <project> --align` prints it), checked with renders.

Usage:
    <KiCad python> models3d.py <board.kicad_pcb> [--out <file>] [--shapes <name>.3dshapes]
sets fp.Models() on every footprint listed in MODELS and saves the board (in place unless --out). The model path is
${KIPRJMOD}/<shapes>/<file>; <shapes> defaults to the project's <name>.3dshapes (the .kicad_pro next to the board,
or the board being built (board_cfg), or the file name without its gate suffix: x_placement -> x). gen_pcb.py calls apply() too, and
build_footprints.py writes the same values into the custom footprints.
"""
import glob
import os
import sys


def M(file, lcsc, offset=(0.0, 0.0, 0.0), rot=0.0, padmap=None):
    return {"file": file, "lcsc": lcsc, "offset": tuple(offset), "rot": rot, "padmap": padmap}


# footprint name (LIB_ID item, any library) -> [model, ...]
MODELS = {
    # ---- custom footprints (cs_core.pretty, from build_footprints.py) -----------------------------------------
    "AQY212GSX_SOP4_P2.54": [M("AQY212GSX_SOP-4.wrl", "C415471", (0, 0, 0), 90)],
    "BQ25628E_RYK0018A": [M("BQ25628E_RYK0018A.wrl", "C18221178")],
    # EasyEDA numbers the drain tab "8" too: fit on the leads only
    "CSD25404Q3_SON3.3x3.3": [M("CSD25404Q3_VSON-8.wrl", "C2865523", (0, 0, 0), 90, padmap={str(i): str(i) for i in range(1, 8)})],
    "E22-900M22S_r2": [M("E22-900M22S.wrl", "C411293", (0, -0.5, 0), 0)],
    "LED_3535_C3535F77W1KA": [M("LED_3535_C3535F77W1KA.wrl", "C19184449", (0, 0, 0), 180)],
    "SW_TS-1187A": [M("SW_TS-1187A.wrl", "C318884")],
    "TPS259470_RPW0010A": [M("TPS259470_RPW0010A.wrl", "C3662799")],
    "TPS63802_DLA0010A": [M("TPS63802_DLA0010A.wrl", "C2845237", (-0.071, 0, 0), 0)],
    "WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm_cs": [M("TVS_WSON-6_2x2.wrl", "C2649846")],
    "mikroBUS_Socket": [M("PinSocket_1x08_P2.54.wrl", "C27438", (-11.43, 0, 0), 90, padmap={str(i): str(i) for i in range(1, 9)}),
                        M("PinSocket_1x08_P2.54.wrl", "C27438", (11.43, 0, 0), 90, padmap={str(i): str(i + 8) for i in range(1, 9)})],
    "JST_PUD_B18B-PUDSS-1": [M("JST_B18B-PUDSS-1.wrl", "C495559", (8, -1, 0), 180)],
    "JST_PUD_B22B-PUDSS-1": [M("JST_B22B-PUDSS-1.wrl", "C2683611", (10, -1, 0), 180)],
    "ESP32-S3-WROOM-1U_NoVia": [M("ESP32-S3-WROOM-1U.wrl", "C3013946", (0, -0.475, 0), 0)],
    # ---- cs_probe custom footprints (hardware/probe/scripts/build_footprints.py; rotations from fetch_3d.py --align) --
    "Banana_Amass_24.245_RA": [M("Amass_24.245_RA.wrl", "C7437326", (0, 1.28, 0), 90)],
    "Buzzer_MLT-5020_5x5mm": [M("Buzzer_MLT-5020.wrl", "C94598", (0, 0, 0), 90)],
    "LFCSP-8-1EP_3x2mm_P0.5mm_AD8319": [M("AD8319_LFCSP-8_3x2.wrl", "C21652", (0, 0, 0), 90)],
    "NiceRF_LoRa1262": [M("NiceRF_LoRa1262.wrl", "C5356643")],
    # bench supply (2026-10-25)
    "TPS55289_RYQ0021A": [M("TPS55289_VQFN-HR-21.wrl", "C5942077")],
    "L_Coilank_APS0650": [M("Coilank_APS0650.wrl", "C47327217")],
    "XT30PW-F_RA": [M("Amass_XT30PW-F.wrl", "C2913282", (0, 2.5, 0), 180)],
    "AOS_DFN-8_3x3mm_AON7410": [M("AOS_AON7410_DFN-8.wrl", "C269266", (0, 0, 0), 270)],
    "Jack_3.5mm_PJ-320D": [M("ShouHan_PJ-320D.wrl", "C431535")],
    # ---- cs_obd.pretty (cs_obd's build_footprints.py) and the LED borrowed from cs_io.pretty ------------------------
    "Bosch_LGA-10_2x2mm_P0.5mm": [M("BMP581_LGA-10.wrl", "C5362283")],
    "Buzzer_MLT-5020": [M("Buzzer_MLT-5020.wrl", "C94598", (0, 0, 0), 90)],
    "E22-900MM22S": [M("E22-900MM22S.wrl", "C5333985")],
    "ST_HCLGA-4_3x4mm": [M("MP34DT06J_HCLGA-4.wrl", "C503097", (0, 0, 0), 270)],
    "ESP32-S3-MINI-1": [M("ESP32-S3-MINI-1.wrl", "C3013941", (0, -2.55, 0), 0)],
    # EasyEDA numbers G and B the other way round (3/4): fit by function
    "LED_XL-1615RGBC": [M("LED_XL-1615RGBC.wrl", "C965840", (0, 0, 0), 180, padmap={"1": "1", "2": "2", "3": "4", "4": "3"})],
    # ---- KiCad stock footprints that KiCad 10 ships without a body (cs_obd; fetch_3d --align checked) ------------
    "SW_Push_1P1T-MP_NO_Horizontal_Alps_SKRTLAE010": [M("Alps_SKRTLAE010.wrl", "C110293", (0, -0.08, 0), 0)],   # as its jlc_cpl HAND row (EasyEDA pad numbers differ)
    "L_TDK_VLS6045EX_VLS6045AF": [M("TDK_VLS6045EX.wrl", "C404503")],
    "DFN-14-1EP_3x4.5mm_P0.65mm_EP1.65x4.25mm": [M("MCP2518FD_DFN-14.wrl", "C621395", (0, 0, 0), 90)],
    "VSON-8-1EP_3x3mm_P0.65mm_EP1.65x2.4mm": [M("TCAN1044AV_VSON-8.wrl", "C3234119")],
    "WSON-12-1EP_3x2mm_P0.5mm_EP1x2.65": [M("TPS61094_WSON-12.wrl", "C3034939", (0, 0, 0), 90)],
    # cs_ptz.pretty / shared custom lands (cs_ptz rev A, 2026-10-16)
    "ESP32-C6-MINI-1U": [M("ESP32-C6-MINI-1U.wrl", "C20627095")],
    "DC-005-5A-2.0": [M("DC-005-5A-2.0.wrl", "C381116")],
    "KF128-5.08-2P": [M("KF128-5.08-2P.wrl", "C474952", (2.54, 0, 0), 180)],
    # 2512 shunt on the 4-pad Kelvin land: EasyEDA's 2-pad 2512 is centred on our origin too (jlc_cpl HAND row)
    "R_WSL2512_Kelvin_4pad": [M("R_2512_RLM25FEER010.wrl", "C192580")],
    # ---- custom footprints (cs_cam.pretty, hardware/camera build_footprints.py; offsets from fetch_3d --align) ------
    # JLC's SG2002 entry has no EasyEDA model: cs_cam's build_footprints.py writes this body into cs_cam.3dshapes
    "SG2002_QFN-88-1EP_9x9mm_P0.35mm_EP7.7x7.7mm": [M("SG2002_QFN-88_9x9.wrl", "C9900114545")],
    "MIC_LMA2718T421_2.75x1.85mm": [M("LMA2718T421-OA5-2.wrl", "C7587901")],
    "microSD_HRO_TF-01A": [M("HRO_TF-01A.wrl", "C91145")],
    # EasyEDA's land has the contact row and the nails the other way round: turned 180 (as jlc_cpl's HAND row)
    "FPC_Jushuo_AFC01-S22FCA-00_1x22-1MP_P0.50mm_Horizontal": [M("Jushuo_AFC01-S22FCA-00.wrl", "C262668", (0, 0, 0), 180)],
    "LED_RGB_1615_XL-1615RGBC": [M("XL-1615RGBC-YG.wrl", "C5440642")],
    # ---- stock KiCad footprints whose ${KICAD10_3DMODEL_DIR} model is not shipped with KiCad 10 ------------------
    # (checked against the kicad-packages3d 10.0.7 package list: `dpkg -c`, no install needed)
    "Crystal_SMD_2012-2Pin_2.0x1.2mm": [M("Crystal_SMD_2012_X1A0000610008.wrl", "C96341")],
    # model only from C965555 (WS2812B-2020, same package): EasyEDA has no 3D body for the fitted -V6 (C52917434)
    "LED_WS2812B-2020_PLCC4_2.0x2.0mm": [M("WS2812B-2020.wrl", "C965555")],
    "QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm": [M("RP2350B_QFN-80.wrl", "C42415655")],
    "SO-4_4.4x3.9mm_P2.54mm": [M("TLP176GA_SO-4.wrl", "C516859", (0, 0, 0), 90)],
    "Texas_RUK0020B_WQFN-20-1EP_3x3mm_P0.4mm_EP1.7x1.7mm": [M("TPD6S300_RUK0020B.wrl", "C2649810", (0, 0, 0), 90)],
    "Texas_UQFN-10_1.5x2mm_P0.5mm": [M("TS3USB221A_UQFN-10.wrl", "C128396", (0, 0, 0), 90)],
    "USB_C_Receptacle_HRO_TYPE-C-31-M-12": [M("HRO_TYPE-C-31-M-12.wrl", "C165948", (0, 1.575, 0), 180)],
    "WQFN-14-1EP_2.5x2.5mm_P0.5mm_EP1.45x1.45mm": [M("FUSB302B_WQFN-14.wrl", "C132291", (0, 0, 0), 90)],
    "Diodes_SO-8EP": [M("AL8843SP_SO-8EP.wrl", "C507866", (0, 0, 0), 180)],
    "ESP32-C6-MINI-1": [M("ESP32-C6-MINI-1.wrl", "C5736265", (0, 0.01, 0), 0)],
    "Fuse_Littelfuse-NANO2-451_453": [M("Fuse_Littelfuse_NANO2_451.wrl", "C99547")],
    "HVQFN-40-1EP_6x6mm_P0.5mm_EP4.1x4.1mm": [M("PN7150_HVQFN-40.wrl", "C702907")],
    "JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal": [M("JST_S2B-PH-SM4-TB.wrl", "C295747", (0, -0.08, 0), 0)],
    "JST_PH_S4B-PH-SM4-TB_1x04-1MP_P2.00mm_Horizontal": [M("JST_S4B-PH-SM4-TB.wrl", "C265102", (0, -0.14, 0), 0)],
    "JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal": [M("JST_SM04B-SRSS-TB.wrl", "C160404", (0, 0.06, 0), 0)],
    "JST_SH_SM08B-SRSS-TB_1x08-1MP_P1.00mm_Horizontal": [M("JST_SM08B-SRSS-TB.wrl", "C160407", (0, 0.06, 0), 0)],
    "Jushuo_AFC07-S24FCA-00_1x24-1MP_P0.50_Horizontal": [M("Jushuo_AFC07-S24FCA-00.wrl", "C262567", (-0.01, 0.65, 0), 0)],
    "Molex_Micro-Fit_3.0_43045-0200_2x01_P3.00mm_Horizontal": [M("Molex_43045-0200.wrl", "C122431", (0, -1.5, 0), 180)],
    "TDFN-8-1EP_2x2mm_P0.5mm_EP0.8x1.2mm": [M("MAX17048_TDFN-8_2x2.wrl", "C2682616", (0, 0, 0), 90)],
    "microSD_HC_Molex_47219-2001": [M("Molex_47219-2001.wrl", "C164170", (-0.005, 0.55, 0), 180)],
    "ublox_SAM-M8Q": [M("ublox_SAM-M10Q.wrl", "C5443880", (0, 0, 0), 90)],
    # cs_cam: not in kicad-packages3D (master, 10.0 and 9.0 all 404, checked 2026-10-16)
    "USB_C_Receptacle_HRO_TYPE-C-31-M-12": [M("HRO_TYPE-C-31-M-12.wrl", "C165948", (0, 1.575, 0), 180)],
    "SW_SPDT_Shouhan_MSK12C02": [M("Shouhan_MSK12C02.wrl", "C431540", (0, 0.25, 0), 180)],
    "Texas_DSG0008A_WSON-8-1EP_2x2mm_P0.5mm_EP0.9x1.6mm": [M("DRV8837_WSON-8_2x2.wrl", "C39159")],
    "WSON-8-1EP_8x6mm_P1.27mm_EP3.4x4.3mm": [M("GD5F2GM7_WSON-8_8x6.wrl", "C22412867")],
}


def shapes_for(board_path):
    d = os.path.dirname(os.path.abspath(board_path))
    pros = glob.glob(os.path.join(d, "*.kicad_pro"))
    stem = os.path.splitext(os.path.basename(board_path))[0]
    names = [os.path.splitext(os.path.basename(p))[0] for p in pros]
    if stem in names:
        name = stem
    elif os.environ.get("PCB_PROJECT"):
        import board_cfg as BC             # the board being built: gate copies and route/ snapshots share its shapes
        name = BC.NAME
    else:
        name = next((stem[:-len(s)] for s in ("_placement", "_power") if stem.endswith(s)), stem)   # x_placement -> x
    return name + ".3dshapes"


def models_for(name, shapes):
    """[(path, offset, rot)] for a footprint name, or None if the table has no entry."""
    if name not in MODELS:
        return None
    return [("${KIPRJMOD}/" + shapes + "/" + m["file"], m["offset"], m["rot"]) for m in MODELS[name]]


def apply(board, shapes=None, verbose=False):
    """Replace the 3D models of every footprint listed in MODELS. Returns the references changed. shapes: the
    board's <name>.3dshapes folder (board_cfg) unless given."""
    if shapes is None:
        import board_cfg as BC
        shapes = BC.NAME + ".3dshapes"
    import pcbnew
    changed = []
    for fp in board.GetFootprints():
        ms = models_for(str(fp.GetFPID().GetLibItemName()), shapes)
        if ms is None:
            continue
        models = fp.Models()
        models.clear()
        for path, off, rot in ms:
            m = pcbnew.FP_3DMODEL()
            m.m_Filename = path
            m.m_Offset = pcbnew.VECTOR3D(*off)
            m.m_Rotation = pcbnew.VECTOR3D(0.0, 0.0, float(rot))
            m.m_Scale = pcbnew.VECTOR3D(1.0, 1.0, 1.0)
            m.m_Show = True
            models.push_back(m)
        changed.append(fp.GetReference())
        if verbose:
            print(f"  {fp.GetReference():6s} {fp.GetFPID().GetLibItemName()} -> {', '.join(p for p, _, _ in ms)}")
    return changed


def main():
    import argparse
    ap = argparse.ArgumentParser(description="set the 3D models listed in models3d.MODELS on a board")
    ap.add_argument("board")
    ap.add_argument("--out", help="write here instead of overwriting the board")
    ap.add_argument("--shapes", help="3dshapes folder name under ${KIPRJMOD} (default from the project name)")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from kio import load_board, save_board
    b = load_board(a.board)
    shapes = a.shapes or shapes_for(a.board)
    ch = apply(b, shapes, a.verbose)
    save_board(a.out or a.board, b)
    print(f"models3d: {len(ch)} footprints given {shapes} models -> {a.out or a.board}")


if __name__ == "__main__":
    main()
