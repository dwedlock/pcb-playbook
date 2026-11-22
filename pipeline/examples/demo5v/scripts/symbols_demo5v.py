"""demo5v rev B's own symbols (symdefs.SYMS): one entry per part type, pins exactly as the exact part number's
datasheet pin table (number, name, electrical type), the default footprint and the datasheet. Kept by hand.
Datasheets: each part's JLCPCB page links the datasheet used (research/PARTS.md lists them with the pinout source)."""
LCSC = "https://jlcpcb.com/partdetail/"      # each part's JLCPCB page, which links its datasheet


def _p(rows, kind="passive"):
    """[(number, name) or (number, name, type)] -> pin tuples"""
    return [(r[0], r[1], r[2] if len(r) > 2 else kind) for r in rows]


_STM32 = [("1", "VBAT", "power_in"), ("2", "PC13"), ("3", "PC14"), ("4", "PC15"), ("5", "PF0"), ("6", "PF1"),
          ("7", "NRST"), ("8", "VSSA", "power_in"), ("9", "VDDA", "power_in"), ("10", "PA0"), ("11", "PA1"),
          ("12", "PA2"), ("13", "PA3"), ("14", "PA4"), ("15", "PA5"), ("16", "PA6"), ("17", "PA7"), ("18", "PB0"),
          ("19", "PB1"), ("20", "PB2"), ("21", "PB10"), ("22", "PB11"), ("23", "VSS_23", "power_in"),
          ("24", "VDD_24", "power_in"), ("25", "PB12"), ("26", "PB13"), ("27", "PB14"), ("28", "PB15"), ("29", "PA8"),
          ("30", "PA9"), ("31", "PA10"), ("32", "PA11"), ("33", "PA12"), ("34", "PA13"), ("35", "VSS_35", "power_in"),
          ("36", "VDDIO2", "power_in"), ("37", "PA14"), ("38", "PA15"), ("39", "PB3"), ("40", "PB4"), ("41", "PB5"),
          ("42", "PB6"), ("43", "PB7"), ("44", "BOOT0"), ("45", "PB8"), ("46", "PB9"), ("47", "VSS_47", "power_in"),
          ("48", "VDD_48", "power_in")]
_DUAL = [("1", "OUTA"), ("2", "INA-"), ("3", "INA+"), ("4", "GND", "power_in"), ("5", "INB+"), ("6", "INB-"),
         ("7", "OUTB"), ("8", "VCC", "power_in")]

SYMS = {
    "USB_C_16P": dict(pins=_p([("A1", "GND"), ("A4", "VBUS"), ("A5", "CC1"), ("A6", "DP1"), ("A7", "DN1"),
                               ("A8", "SBU1"), ("A9", "VBUS"), ("A12", "GND"), ("B1", "GND"), ("B4", "VBUS"),
                               ("B5", "CC2"), ("B6", "DP2"), ("B7", "DN2"), ("B8", "SBU2"), ("B9", "VBUS"),
                               ("B12", "GND"), ("SH", "SHIELD")]),
                      left=["A4", "A9", "B4", "B9", "A5", "B5"], fp="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
                      ref="J", ds=LCSC + "C165948",
                      desc="HRO TYPE-C-31-M-12 USB-C receptacle, USB 2.0 (16 contacts + shell)"),
    "USBLC6": dict(pins=_p([("1", "IO1_A"), ("2", "GND", "power_in"), ("3", "IO2_A"), ("4", "IO2_B"),
                            ("5", "VBUS", "power_in"), ("6", "IO1_B")]),
                   left=["1", "3", "5"], fp="Package_TO_SOT_SMD:SOT-23-6", ref="U", ds=LCSC + "C7519",
                   desc="USBLC6-2SC6 USB ESD array (DS fig. 1: 1 and 6 I/O1, 3 and 4 I/O2, 2 GND, 5 VBUS)"),
    "MT3608": dict(pins=_p([("1", "SW"), ("2", "GND", "power_in"), ("3", "FB"), ("4", "EN"), ("5", "IN", "power_in"),
                            ("6", "NC")]),
                   left=["5", "4", "3"], fp="Package_TO_SOT_SMD:SOT-23-6", ref="U", ds=LCSC + "C84817",
                   desc="MT3608 1.2 MHz step-up converter (DS p.2: 1 SW, 2 GND, 3 FB 0.6 V, 4 EN, 5 IN, 6 NC)"),
    "AMS1117": dict(pins=[("1", "GND", "power_in"), ("2", "VO", "power_out"), ("3", "VI", "power_in")],
                    left=["3"], fp="Package_TO_SOT_SMD:SOT-223-3_TabPin2", ref="U", ds=LCSC + "C6186",
                    desc="AMS1117-3.3 1 A LDO (SOT-223: 1 GND/ADJ, 2 VOUT and the tab, 3 VIN)"),
    "MAX809": dict(pins=_p([("1", "GND", "power_in"), ("2", "RESETn"), ("3", "VCC", "power_in")]),
                   left=["3"], fp="Package_TO_SOT_SMD:SOT-23", ref="U", ds=LCSC + "C9965",
                   desc="MAX809S supply supervisor, 2.93 V, push-pull active-low reset (SOT-23: 1 GND, 2 RESET, 3 VCC)"),
    "STM32F072CB": dict(pins=_p(_STM32),
                        left=["1", "9", "24", "36", "48", "7", "44", "10", "11", "12", "13", "14", "15", "16", "17", "18",
                              "19", "20", "21", "22", "8", "23", "35", "47"],
                        fp="Package_QFP:LQFP-48_7x7mm_P0.5mm", ref="U", ds=LCSC + "C81720",
                        desc="STM32F072CBT6 microcontroller, LQFP-48 (DS table 13), crystal-less USB, 2 x 12-bit DAC"),
    "INA180": dict(pins=_p([("1", "OUT"), ("2", "GND", "power_in"), ("3", "IN+"), ("4", "IN-"), ("5", "VS", "power_in")]),
                   left=["3", "4", "5"], fp="Package_TO_SOT_SMD:SOT-23-5", ref="U", ds=LCSC + "C122228",
                   desc="INA180A1IDBVR current-sense amplifier, gain 20 (DBV pinout A: 1 OUT, 2 GND, 3 IN+, 4 IN-, 5 VS)"),
    "MCP6002": dict(pins=_p([(n, {"GND": "VSS", "VCC": "VDD"}.get(nm, nm), *t) for n, nm, *t in _DUAL]),
                    left=["3", "2", "5", "6", "8"], fp="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", ref="U",
                    ds=LCSC + "C7377", desc="MCP6002 dual rail-to-rail op-amp, 1 MHz (SOIC-8)"),
    "LM393": dict(pins=_p(_DUAL), left=["3", "2", "5", "6", "8"], fp="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", ref="U",
                  ds=LCSC + "C7955", desc="LM393 dual comparator, open-collector outputs (SOIC-8)"),
    "LVC1G74": dict(pins=_p([("1", "CP"), ("2", "D"), ("3", "Qn"), ("4", "GND", "power_in"), ("5", "Q"), ("6", "RDn"),
                             ("7", "SDn"), ("8", "VCC", "power_in")]),
                    left=["2", "1", "7", "6", "8"], fp="demo5v:VSSOP-8_2.3x2mm_P0.5mm_TI_DCU0008A", ref="U",
                    ds=LCSC + "C70285",
                    desc="SN74LVC1G74DCUR D flip-flop with preset and clear (DCU VSSOP-8, DS pin table: 1 CLK, 2 D, "
                         "3 Q-bar, 4 GND, 5 Q, 6 CLR, 7 PRE, 8 VCC)"),
    "PFET_DPAK": dict(pins=_p([("1", "G"), ("2", "D"), ("3", "S")]), left=["1"],
                      fp="Package_TO_SOT_SMD:TO-252-2", ref="Q", ds=LCSC + "C36220",
                      desc="AOD409 P-channel MOSFET, -60 V, DPAK (1 gate, 2 and the tab drain, 3 source)"),
    "NPN_SOT23": dict(pins=_p([("1", "B"), ("2", "E"), ("3", "C")]), left=["1"], fp="Package_TO_SOT_SMD:SOT-23",
                      ref="Q", ds=LCSC + "C20526", desc="MMBT3904 NPN transistor (SOT-23: 1 base, 2 emitter, 3 collector)"),
    "PNP_SOT23": dict(pins=_p([("1", "B"), ("2", "E"), ("3", "C")]), left=["1"], fp="Package_TO_SOT_SMD:SOT-23",
                      ref="Q", ds=LCSC + "C8542", desc="SS8550 PNP transistor (SOT-23: 1 base, 2 emitter, 3 collector)"),
    "BAT54A": dict(pins=_p([("1", "K1"), ("2", "K2"), ("3", "A")]), left=["3"], fp="Package_TO_SOT_SMD:SOT-23",
                   ref="D", ds=LCSC + "C92068",
                   desc="BAT54A dual Schottky, common anode (SOT-23: 1 and 2 cathodes, 3 the shared anode)"),
    "SW_PUSH": dict(pins=_p([("1", "A"), ("2", "B")]), left=["1"], fp="Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A",
                    ref="SW", ds=LCSC + "C318884", desc="TS-1187A push button, normally open (pads 1-1 and 2-2)"),
    "TERM_2": dict(pins=_p([("1", "1"), ("2", "2")]), left=["1", "2"],
                   fp="TerminalBlock:TerminalBlock_MaiXu_MX126-5.0-02P_1x02_P5.00mm", ref="J", ds=LCSC + "C5188434",
                   desc="MX126-5.0-02P 2-way screw terminal, 5.0 mm pitch"),
    "Conn_01x07": dict(pins=_p([(str(i), str(i)) for i in range(1, 8)]), left=[str(i) for i in range(1, 8)],
                       fp="Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical", ref="J", ds="",
                       desc="1x7 2.54 mm pin header"),
}
