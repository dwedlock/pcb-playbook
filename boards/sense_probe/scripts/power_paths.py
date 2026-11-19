"""cs_probe: the high-current paths power_gate.py solves (drop, via current, copper temperature) at gate B, route and
finish. One entry per path from the scope's rail table (SCOPE_cs_probe.md, Electrical) and DESIGN_NOTES_revA.md:
P(name, net, source pads, sink pads, amps, max drop mV, cite); pads are (role, pad), '*' = every pad of that role on
the net; h=0.1 for a path through pours and planes (GND). Re-drawn 2026-10-30 for the HotRod swap (gate A b175ebb9):
LM74900 eFuse cells with external FETs, the LM5175 bench converter, the BQ25619 charger, the TPS63020 3V3 converter.
Review corrections (2026-11-13): J3's VBUS is PTI_VBUS up to the cut-off FET Q20 (C2), and the pass-through and the
bench input are checked at 7.6 A (C10), the most the LM74900 cells' breaker lets through."""
from power_path_defs import S, P          # noqa: F401  path helpers (pipeline/engine)

# A: USB pass-through at the LM74900 cell's breaker (6.4 A nominal, 5.1-7.6 A: review C10, 2026-11-13; it was the
# scope's 5 A peak +10 %, 5.5 A). The INA226 alert drops PT_EN at 5.5 A in firmware, but the copper takes the breaker
I_PT = 7.6
I_MTR = 2.0       # A: the meter's mA input, 2 A full scale (SCOPE Q2)
I_BAT = 2.0       # A: battery, the firmware budget on battery alone (J2 is a 2 A JST PH; DECISIONS 2026-10-25)
I_CHG = 1.25      # A: the charge current into J2, 1 A (firmware; DESIGN_NOTES charger row) +25 %
I_VBUS = 1.67     # A: own USB-C, the charger's input limit
I_BB, I_VT = 0.9, 1.0   # A: VSYS into the 3V3 converter U4 and the VIO converter U43 (0.5 A at 5.2 V)
I_S3 = 0.5        # A: the S3 module's Wi-Fi peaks
I_VIO = 0.5       # A: the target supply's limit
I_BN_IN = 7.6     # A: bench supply input, the input cell U17's breaker at its top (as the pass-through; C10)
I_BN_BAT = 1.25   # A: bench supply battery feed, U18's cell (1 A +25 %)
I_BN = 6.35       # A: bench supply output, the LM5175's top current limit
SC = "SCOPE rail table"
BN = "DESIGN_NOTES bench supply"
GND_PT_IN = [("j_pt_in", p) for p in ("A1", "A12", "B1", "B12")]
GND_PT_OUT = [("j_pt_out", p) for p in ("A1", "A12", "B1", "B12")]
SRC3 = ("1", "2", "3")    # a DFN FET's source pins
# A USB-C socket's two VBUS pads are separate ends of a path (the review thread's check of gate B, 2026-11-15): each
# takes two of the plug's four VBUS contacts, and the contacts (up to 40 mOhm each, USB Type-C) set each pad's share,
# not the board's few mOhm. Tied as one end, the solver sent most of J4's 7.6 A to the A9/B4 pad, and gate B 50411cd2
# passed with two vias left at the A4/B9 pad (1.95 A in a 2.0 A via at an even share, 2.34 A at 60 / 40). Each end on a
# socket's VBUS pads is now solved twice, with SHARE of the current at each pad in turn
SHARE = 0.6
VBUS_PADS = (("A4", "B9"), ("A9", "B4"))
# The sockets' ground pads (A1/B12 and A12/B1) stay tied as one end. Solved once with the same 60 / 40 split on gate B
# 50411cd2 (2026-11-15, each socket and each pad in turn), the pass-through return went from 2.5 mV to at most 3.5 mV of
# its 25 mV and its busiest via from 0.52 A to at most 0.70 A of 1.5 A; the bench input return went from 9.0 mV to at
# most 9.5 mV of its 50 mV, with the same busiest via (1.09 A of 1.5 A)


def usbc(name, net, far, role, amps, limit_mv, cite):
    """The two solves of a path that ends on a USB-C socket's VBUS pads (`role`): SHARE of `amps` at each pad in turn.
    `far` is the path's other end, held at 0 V whichever way the current really flows (the drops, via currents and
    heating are the same either way)."""
    return [S(f"{name}, {SHARE:.0%} at {'/'.join(hi)}", net, far,
              [("/".join(g), [(role, p) for p in g], amps * (SHARE if g == hi else 1 - SHARE)) for g in VBUS_PADS],
              limit_mv, cite) for hi in VBUS_PADS]


PATHS = [
    # USB pass-through: J3 -> Q20 (the over-voltage cut-off, C2) -> Q2 (ideal diode) -> R38 (eFuse sense) -> Q3 (switch)
    # -> R48 (10 mOhm) -> J4, and its return. J3 to Q2 had 30 mV; the cut-off FET splits it, 15 mV on each side
    *usbc("PTI_VBUS: USB-C IN J3 VBUS -> cut-off FET Q20 drain", "PTI_VBUS", [("q_pti_ovp", "9")], "j_pt_in", I_PT, 15.0,
          SC),
    P("PT_VIN: cut-off FET Q20 -> ideal-diode FET Q2", "PT_VIN", [("q_pti_ovp", p) for p in SRC3],
      [("q_pt_dio", p) for p in SRC3], I_PT, 15.0, SC),
    P("PT_VD1: Q2 drain -> sense R38.1", "PT_VD1", [("q_pt_dio", "9")], [("r_pt_ef_sns", "1")], I_PT, 10.0, SC),
    P("PT_VD2: sense R38.2 -> switch FET Q3 drain", "PT_VD2", [("r_pt_ef_sns", "2")], [("q_pt_hs", "9")], I_PT, 10.0, SC),
    P("PT_VEF: Q3 source -> shunt R48.1", "PT_VEF", [("q_pt_hs", p) for p in SRC3], [("r_pt_shunt", "1")], I_PT, 20.0,
      SC),
    *usbc("PT_VOUT: shunt R48.2 -> USB-C OUT J4 VBUS", "PT_VOUT", [("r_pt_shunt", "2")], "j_pt_out", I_PT, 30.0, SC),
    P("GND: USB-C OUT J4 -> USB-C IN J3 (pass-through return)", "GND", GND_PT_OUT, GND_PT_IN, I_PT, 25.0, SC, h=0.1),
    # meter current input: J11 mA -> fuse F2 -> shunt R119 -> GND -> COM J9
    P("MTR_A: mA socket J11 -> fuse F2", "MTR_A", [("j_ma", "1")], [("f_ma", "1")], I_MTR, 10.0, SC),
    P("MTR_SHUNT: fuse F2 -> shunt R119", "MTR_SHUNT", [("f_ma", "2")], [("r_shunt", "1")], I_MTR, 10.0, SC),
    P("GND: shunt R119 -> COM socket J9 (meter return)", "GND", [("r_shunt", "2")], [("j_com", "1")], I_MTR, 10.0, SC,
      h=0.1),
    # battery: J2 -> fuse F1 -> reverse FET Q1 -> shunt R11 -> charger BAT U2.13 / 14, and its return
    P("BAT_CONN: battery J2 -> fuse F1", "BAT_CONN", [("j_bat", "1")], [("f_bat", "1")], I_BAT, 20.0, SC),
    P("BAT_F: fuse F1 -> reverse FET Q1", "BAT_F", [("f_bat", "2")], [("q_bat_rev", "3")], I_BAT, 20.0, SC),
    P("VBAT_P: reverse FET Q1 -> shunt R11.1", "VBAT_P", [("q_bat_rev", "2")], [("r_bat_shunt", "1")], I_BAT, 20.0, SC),
    P("VBAT: shunt R11.2 -> charger BAT U2.13 / 14", "VBAT", [("r_bat_shunt", "2")], [("u_chg", "13"), ("u_chg", "14")],
      I_BAT, 20.0, SC),
    P("GND: battery J2 -> charger U2 GND (charge return)", "GND", [("j_bat", "2")], [("u_chg", "25")], I_CHG, 20.0, SC,
      h=0.1),
    # own USB-C -> over-voltage switch Q19 -> charger; charger SYS -> the two converters and the bench battery feed
    *usbc("VBUS_OWN_IN: USB-C J1 VBUS -> OVP FET Q19 drain", "VBUS_OWN_IN", [("q_own_ovp", "9")], "j_usb", I_VBUS, 20.0,
          SC),
    P("VBUS_OWN: Q19 source -> charger VBUS U2.1 / 24", "VBUS_OWN", [("q_own_ovp", p) for p in SRC3],
      [("u_chg", "1"), ("u_chg", "24")], I_VBUS, 20.0, SC),
    S("VSYS: charger SYS U2.15 / 16 / L1 -> converter links R12, R150, bench battery feed Q8", "VSYS",
      [("u_chg", "15"), ("u_chg", "16"), ("l_chg", "2")],
      [("3V3 converter link R12", [("lk_vsys_bb", "1")], I_BB), ("VIO converter link R150", [("lk_vsys_vt", "1")], I_VT),
       ("bench battery feed Q8", [("q_bn_bat_dio", p) for p in SRC3], I_BN_BAT)],
      40.0, SC),
    # (the entry above ties the coil L1 to the SYS pins as one source. Solved from the coil alone on gate B 50411cd2,
    # 2026-11-15, it gives the same 31.4 mV and 0.68 A in the busiest via: the coil is the nearer of the two to every
    # load, so the tie hides nothing. The SYS pins alone are the entry below)
    # on battery alone the BATFET feeds VSYS from the charger's SYS pins only: the bench battery feed at its 1.25 A and
    # the two converters sharing the rest of the 2 A battery budget
    S("VSYS on battery: charger SYS U2.15 / 16 -> converter links R12, R150, bench battery feed Q8", "VSYS",
      [("u_chg", "15"), ("u_chg", "16")],
      [("3V3 converter link R12", [("lk_vsys_bb", "1")], (I_BAT - I_BN_BAT) / 2),
       ("VIO converter link R150", [("lk_vsys_vt", "1")], (I_BAT - I_BN_BAT) / 2),
       ("bench battery feed Q8", [("q_bn_bat_dio", p) for p in SRC3], I_BN_BAT)],
      40.0, SC),
    P("VSYS_BB: link R12 -> 3V3 converter U4 VIN", "VSYS_BB", [("lk_vsys_bb", "2")],
      [("u_3v3", "10"), ("u_3v3", "11"), ("u_3v3", "12")], I_BB, 20.0, SC),
    P("VSYS_VT: link R150 -> VIO converter U43 VIN", "VSYS_VT", [("lk_vsys_vt", "2")], [("u_vt", "4")], I_VT, 20.0, SC),
    # 3V3 -> the S3 module; VIO converter -> shunt R158 -> probe header pin 1
    P("3V3: converter U4 VOUT -> S3 link R16", "3V3", [("u_3v3", "4"), ("u_3v3", "5")], [("lk_3v3_s3", "1")], I_S3, 30.0,
      SC),
    P("3V3_S3: link R16 -> S3 module U7 3V3", "3V3_S3", [("lk_3v3_s3", "2")], [("u_s3", "2")], I_S3, 20.0, SC),
    P("VT_BB: VIO converter U43 VOUT -> shunt R158", "VT_BB", [("u_vt", "1")], [("r_vt_shunt", "1")], I_VIO, 20.0, SC),
    P("VIO: shunt R158 -> probe header J16.1", "VIO", [("r_vt_shunt", "2")], [("j_probe", "1")], I_VIO, 30.0, SC),
    # bench supply: J3 -> Q20 -> Q5 (ideal diode) -> R55 -> Q6 (switch) -> BENCH_VIN (with the battery feed Q8 -> R65 ->
    # Q9 from VSYS) -> the LM5175's FETs Q11 / Q12 / Q14 / Q13 and coil L3 -> R86 (10 mOhm) -> Q15 (uA bypass) -> XT30
    # J5 (J3 -> Q20 is the pass-through's PTI_VBUS path above: one input cell is on at a time)
    P("PT_VIN: cut-off FET Q20 -> bench ideal-diode FET Q5", "PT_VIN", [("q_pti_ovp", p) for p in SRC3],
      [("q_bn_dio", p) for p in SRC3], I_BN_IN, 15.0, BN),
    P("BN_VD1: Q5 drain -> sense R55.1", "BN_VD1", [("q_bn_dio", "9")], [("r_bn_ef_sns", "1")], I_BN_IN, 10.0, BN),
    P("BN_VD2: sense R55.2 -> switch FET Q6 drain", "BN_VD2", [("r_bn_ef_sns", "2")], [("q_bn_hs", "9")], I_BN_IN, 10.0,
      BN),
    P("BENCH_VIN: Q6 source -> high-side FET Q11 drain", "BENCH_VIN", [("q_bn_hs", p) for p in SRC3],
      [("q_bn_qh1", "9")], I_BN_IN, 40.0, BN),
    P("BN_BAT_VD1: battery feed Q8 drain -> sense R65.1", "BN_BAT_VD1", [("q_bn_bat_dio", "9")],
      [("r_bn_bat_ef_sns", "1")], I_BN_BAT, 10.0, BN),
    P("BN_BAT_VD2: sense R65.2 -> switch FET Q9 drain", "BN_BAT_VD2", [("r_bn_bat_ef_sns", "2")], [("q_bn_bat_hs", "9")],
      I_BN_BAT, 10.0, BN),
    P("BENCH_VIN: battery feed Q9 source -> Q11 drain", "BENCH_VIN", [("q_bn_bat_hs", p) for p in SRC3],
      [("q_bn_qh1", "9")], I_BN_BAT, 20.0, BN),
    P("BN_SW1: Q11 source / Q12 drain -> coil L3.1", "BN_SW1", [("q_bn_qh1", p) for p in SRC3], [("l_bn", "1")], I_BN,
      20.0, BN),
    P("BN_SW2: Q13 source / Q14 drain -> coil L3.2", "BN_SW2", [("q_bn_ql2", "9")], [("l_bn", "2")], I_BN, 20.0, BN),
    P("BN_CS: low-side FETs Q12 / Q14 source -> sense R74.1", "BN_CS", [("q_bn_ql1", p) for p in SRC3],
      [("r_bn_cs_sns", "1")], I_BN, 15.0, BN),
    P("BN_VOUT: Q13 drain -> shunt R86.1", "BN_VOUT", [("q_bn_qh2", "9")], [("r_bn_shunt", "1")], I_BN, 30.0, BN),
    P("BN_OUT1: shunt R86.2 -> bypass FET Q15 drain", "BN_OUT1", [("r_bn_shunt", "2")], [("q_bn_byp", "9")], I_BN, 30.0,
      BN),
    P("BENCH_OUT: bypass FET Q15 source -> XT30 J5.1", "BENCH_OUT", [("q_bn_byp", p) for p in SRC3],
      [("j_bench", "1")], I_BN, 40.0, BN),
    P("GND: XT30 J5.2 -> sense R74.2 (bench output return)", "GND", [("j_bench", "2")], [("r_bn_cs_sns", "2")], I_BN,
      30.0, BN, h=0.1),
    P("GND: sense R74.2 -> USB-C IN J3 (bench input return)", "GND", [("r_bn_cs_sns", "2")], GND_PT_IN, I_BN_IN, 50.0,
      BN, h=0.1),
    P("GND: sense R74.2 -> battery J2 (bench battery feed return)", "GND", [("r_bn_cs_sns", "2")], [("j_bat", "2")],
      I_BN_BAT, 20.0, BN, h=0.1),
]
# (board, net, drill, (x, y), max A, reason): the owner's accepted exceptions. The two 2026-10-17 / 2026-10-25 ones
# (U10's and U17's TPS259470 strips) went with those parts in the HotRod swap
ACCEPTED_VIAS = []
