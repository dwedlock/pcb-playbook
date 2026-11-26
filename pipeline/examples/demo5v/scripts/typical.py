"""What each major IC's datasheet shows round it, for the comparison in trace/TRACE_SHEETS.html (typical_app.py).

Every "says" below was read from the datasheet LCSC serves for the exact order code (research/PARTS.md), on the page
given. The figures themselves are the vendors': the tool clips them on this machine into trace/figs/ and they are not
in the repository. A "why" is the recorded reason for a difference; a difference with no "why" is left for the owner.
"""
LCSC = "https://datasheet.lcsc.com/datasheet/pdf/"

TYPICAL = {
    "U2": dict(
        doc="MT3608 datasheet, Aerosemi rev 1.1", url="https://jlcpcb.com/partdetail/C84817",
        pdf="MT3608.pdf", pdf_url=LCSC + "87b648f6991783104e708a12c210cc63.pdf?productCode=C84817",
        figures=[dict(name="Figure 1, basic application circuit", page=1, crop=(0.08, 0.655, 0.52, 0.89))],
        pins={
            "SW": dict(says="the inductor from VIN and the Schottky diode's anode (pin table, page 2)",
                       want=["part:L", "part:D"]),
            "GND": dict(says="ground", want=["gnd"]),
            "FB": dict(says="the divider tap: R1 from VOUT, R2 to ground; VOUT = 0.6 V x (1 + R1/R2) (page 6)",
                       want=["r:gnd", "r:+6V_SW"],
                       note="R3 200k and R4 22k give 0.6 x (1 + 200/22) = 6.05 V; the figure's 110k and 15k give 5 V"),
            "EN": dict(says="high to run; tie to the input supply for automatic start-up when not used (page 2)",
                       want=["net:VBUS_F"]),
            "IN": dict(says="the input supply, bypassed at the pin; CIN 22 uF ceramic (figure 1, page 6)",
                       want=["rail", "cap>=22u"],
                       why="10 uF, not 22 uF: USB allows about 10 uF on VBUS at plug-in (the note on C1 in design.py)"),
            "NC": dict(says="no connect", want=["open"]),
        },
        nets={"+6V_SW": dict(says="COUT 22 uF ceramic from the diode's cathode to ground", want=["cap>=22u"],
                             note="two 22 uF here, then FB1 and three more capacitors on +6V")},
        notes=["L1 is 10 uH where the figure shows 4.7 uH: inside the 4.7 to 22 uH the datasheet recommends (page 6).",
               "The output is 6.05 V, not the figure's 5 V: the linear stage after it needs the headroom."]),
    "U3": dict(
        doc="AMS1117 datasheet, Advanced Monolithic Systems", url="https://jlcpcb.com/partdetail/C6186",
        pdf="AMS1117.pdf", pdf_url=LCSC + "e6935943fc6b1bbf350a1a0f3e90dc4a.pdf?productCode=C6186",
        figures=[dict(name="Figure 1 (adjustable part; the fixed 3.3 V part has no R1, R2 or CADJ)", page=4,
                      crop=(0.56, 0.155, 0.95, 0.37))],
        pins={
            "GND": dict(says="ground on a fixed-voltage part (pin 1 is GND/ADJ, page 1)", want=["gnd"]),
            "VO": dict(says="the output and the tab; 22 uF solid tantalum to ground ensures stability (page 4)",
                       want=["cap>=22u"],
                       why="C8 is a 22 uF ceramic, not a tantalum: recorded at gate P as a known limit (review "
                           "finding 7, the owner's sheet item), to be watched for ringing at bring-up"),
            "VI": dict(says="the input, 15 V at most, 1.3 V or more above the output at full load (pages 2 and 3)",
                       want=["net:+6V"], note="6 V in for 3.3 V out; the figure shows no input capacitor, C7 10 uF is fitted"),
        },
        notes=["The figure's D1 (output to input) is for a crowbar on the input; the datasheet says it is not "
               "usually needed, and none is fitted."]),
    "U5": dict(
        doc="STM32F072x8/xB datasheet, DocID025004 rev 5", url="https://jlcpcb.com/partdetail/C81720",
        pdf="STM32F072.pdf", pdf_url=LCSC + "b42ebc4966ae49818512ef50c6c6a066.pdf?productCode=C81720",
        figures=[dict(name="Figure 13, power supply scheme", page=49, crop=(0.20, 0.13, 0.90, 0.69)),
                 dict(name="Figure 25, recommended NRST pin protection", page=84, crop=(0.20, 0.35, 0.90, 0.55))],
        pins={
            "VBAT": dict(says="a backup supply of 1.65 to 3.6 V (figure 13)", want=["rail"],
                         why="no backup battery on this board: the pin is tied to +3V3 with its own 100 nF (C15)"),
            "VDD_*": dict(says="100 nF at each VDD pin and one 4.7 uF for them all, ceramic, at the pins (figure 13)",
                          want=["net:+3V3", "ncap:100n>=2", "cap>=4.7u"]),
            "VDDIO2": dict(says="its own supply of 1.65 to 3.6 V with 100 nF and 4.7 uF; never present without VDD "
                                "(figure 13, table 24)", want=["rail", "cap:100n", "cap>=4.7u"],
                           why="tied to VDD (+3V3), so both arrive together and share the one 4.7 uF (C14) and the "
                               "regulator's 22 uF (C8); its own 100 nF is fitted"),
            "VDDA": [dict(says="10 nF and 1 uF to VSSA at the pin (figure 13)", want=["cap:10n", "cap>=1u"]),
                     dict(says="equal to or higher than VDD (table 24); VDD above VDDA by 0.4 V at most (table 21)",
                          why="fed from +3V3 through R5 2.2 ohm, so it sits 5 to 10 mV below VDD and rises a few "
                              "microseconds after it: inside the 0.4 V of table 21 (gate P review finding 20, accepted)")],
            "VSS*": dict(says="ground, each VSS pin (figure 13)", want=["gnd"]),
            "NRST": dict(says="0.1 uF to ground at the pin; the pull-up is inside the chip, about 40k (figure 25)",
                         want=["cap:100n"],
                         why="R7 10k to +3V3 as well: leakage through D11 while CLRn is low must not reset the chip "
                             "(the note on R7); the supervisor's diode D11, the debug header and TP14 are on the net too"),
            "BOOT0": dict(says="the boot pin: low starts the user program, high the ROM loader (section 3.3, page 13); "
                               "no circuit is drawn", want=["r:gnd"],
                          note="R8 10k holds it low; SW1 pulls it to +3V3 while held"),
            "PA11": dict(says="USB_DM, no series resistor needed (table 70 note 3, page 99)", want=["net:USB_DM"]),
            "PA12": dict(says="USB_DP, no series resistor needed; the pull-up is inside the chip (page 99)",
                         want=["net:USB_DP"]),
            "PA13": dict(says="SWDIO after reset, pulled up inside (table 13 note 4, page 40)", want=["net:SWDIO"]),
            "PA14": dict(says="SWCLK after reset, pulled down inside (table 13 note 4, page 40)", want=["net:SWCLK"]),
            "PF[01]": dict(says="the 4 to 32 MHz crystal, if one is used (figure 17)", want=["open"],
                           why="no crystal: USB runs from the internal 48 MHz oscillator trimmed from the USB data "
                               "stream (section 3.21, page 27)"),
            "PC1[45]": dict(says="the 32.768 kHz crystal, if one is used (figure 18)", want=["open"],
                            why="no clock crystal: nothing on this board keeps time"),
        },
        io=["P[ABC]*"],
        notes=["Each pair of supply pins must have its ceramic capacitors as close as possible to the pins, or under "
               "them on the far side (the caution under figure 13): a placement check, made at gate A."]),
}

TYPICAL_SKIP = {
    "U4": "MAX809S supervisor: three pins (supply, ground, reset output), no application circuit beyond them",
}
