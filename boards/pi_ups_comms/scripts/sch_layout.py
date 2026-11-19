"""Schematic placement (A0 sheet, mm) by role name. Overrides the placeholder coordinates in design.py."""
from design import ROLE, PARTS

POS = {}


def at(role, x, y):
    POS[role] = (x, y)


def grp(roles, x0, y0, dx=22, dy=20, cols=8):
    for i, r in enumerate(roles):
        POS[r] = (x0 + (i % cols) * dx, y0 + (i // cols) * dy)


# ---- input, reverse FET, eFuse
at("j_vin", 40, 75); at("j_vin_tb", 40, 105); at("f1", 75, 75); at("u_rev", 125, 80); at("q_rev", 175, 80); at("d_tvs", 215, 78)
at("u_efuse", 300, 95)
grp(["c_rev_vcap", "c_in1", "c_in2", "c_in3", "c_ef_out1", "r_uv1", "r_uv2", "r_uv3", "c_dvdt", "r_ilim", "tp_flt"],
    40, 135, 24, 22, 9)
# ---- charger
at("u_chg", 400, 175)
at("q_ac", 360, 112); at("q_bat", 440, 112)
grp(["r_acdrv", "r_cmsrc", "r_acgs", "c_acgd", "c_acgs", "r_ac", "c_acpn", "c_acp", "r_avcc", "c_avcc", "r_ovp1", "r_ovp2",
     "c_pvcc1", "c_pvcc2", "c_pvcc_hf", "l_chg", "c_bst", "c_regn", "r_sr", "c_srpn", "c_srn", "c_bat1", "c_bat2", "r_batdrv",
     "c_sys1", "c_sys2", "c_sys_hf", "c_vref", "r_iset1", "r_iset2", "r_acset1", "r_acset2", "c_ttc", "r_ts1", "r_ts2",
     "r_ntc_fix", "r_stat", "d_stat", "r_pwr_irq", "d_tvs2"],
    480, 100, 24, 26, 8)
# ---- battery side
at("j_bat", 720, 100); at("j_ntc", 720, 135); at("r_shunt", 770, 100); at("u_ina", 840, 120); at("c_ina", 900, 100)
# ---- 5.1 V buck + ORing
at("u_buck", 400, 330)
grp(["l_buck", "r_rt", "c_boot", "c_vcc5", "r_en5", "r_fbt", "r_fbb", "c_ff", "c_bin1", "c_bin2", "c_bhf1", "c_bhf2",
     "c_bout1", "c_bout2", "c_bout3", "c_bout4", "tp_pg5"], 480, 290, 24, 26, 8)
at("u_orr", 620, 400); at("q_or", 670, 400)
grp(["c_or_vcap", "c_5v1", "c_5v2", "c_5v_hf"], 600, 440, 24, 24, 4)
# ---- 3.3 V buck
at("u_3v3", 780, 330); at("l_3v3", 830, 330)
grp(["c_3in", "c_3out1", "c_3out2", "c_3out3", "r_3t", "r_3b"], 760, 380, 24, 24, 6)
# ---- header + ID EEPROM
at("j_pi", 990, 190)
at("u_eep", 1090, 120)
grp(["r_id_sd", "r_id_sc", "r_wp", "tp_wp", "c_eep"], 1060, 165, 24, 24, 5)
# ---- LEDs
at("u_led", 300, 520)
grp(["c_led_buf", "r_led", "c_led_bulk1", "c_led_bulk2"], 260, 560, 24, 24, 4)
grp([f"led{n}" for n in range(8)], 400, 520, 50, 32, 4)
grp([f"c_led{n}" for n in range(8)], 400, 600, 24, 24, 8)
# ---- BL5340PA
at("u_bl", 1010, 560)
grp(["fb_bl", "c_bl1", "c_bl2", "c_blh1", "c_blh2", "c_blh3", "r_i2s_bclk", "r_i2s_lrck", "r_i2s_din", "r_i2s_dout", "r_bl_rst", "r_bl_pu"],
    860, 520, 24, 26, 4)
at("j_bl_swd", 1130, 500)
# ---- ME25LS03
at("u_me", 1010, 745)
grp(["fb_me", "c_me1", "c_me2", "r_me_rst", "r_me_pu"], 860, 700, 24, 26, 3)
at("j_me_swd", 1130, 700)
at("r_lora_s", 1075, 760); at("c_lora_a", 1050, 790); at("c_lora_b", 1105, 790); at("j_lora", 1140, 765)
# ---- GNSS
at("u_gnss", 620, 560)
grp(["c_gn1", "c_gn2", "c_gn3", "c_gn4", "tp_safeboot", "r_pps_pu"], 570, 620, 24, 24, 6)
# ---- AS3935
at("u_as", 620, 710)
grp(["l_ant", "c_ant", "r_ant", "c_as_bat", "c_as_acg"], 540, 770, 24, 24, 5)
at("c_as_reg", 592, 688)
# ---- mounting holes and test points along the bottom
grp(["h1", "h2", "h3", "h4", "h5"], 60, 760, 20, 0, 5)
grp(["tp_5v", "tp_3v3", "tp_sys", "tp_bat", "tp_vin", "tp_gnd1", "tp_gnd2"], 60, 700, 20, 0, 7)
# ---- bench test pads (test_pads.py, 2026-09-30), in table order: Pi GPIO, ME25LS03, BL5340PA, I2S, GNSS, LED
import test_pads as _tp
grp([row[0] for row in _tp.PADS], 220, 690, 26, 26, 10)


def apply():
    """{ref: (x, y)}; warns about parts with no layout entry."""
    out = {}
    for role, ref in ROLE.items():
        if role in POS:
            out[ref] = POS[role]
        else:
            print("no schematic position for", role, ref)
    return out
