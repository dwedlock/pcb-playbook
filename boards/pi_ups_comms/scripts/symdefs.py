"""Pin tables for the custom (non-KiCad-library) schematic symbols of the Raspberry Pi UPS and Communications.

Each symbol: dict(left=[...], right=[...], w=half body width, fp=footprint, ds=datasheet, desc=text, ref=prefix).
Pin entries are (number, name, electrical type) or None for a spacer row.  Pin names are unique-or-repeated as printed
in the datasheets; design.py maps nets by pin NAME (see named()) so a wrong pin number cannot creep in unnoticed.
"""

P, PI, PO, I, IO, OC, PA, NC = ("passive", "power_in", "power_out", "input", "bidirectional", "open_collector",
                                "passive", "no_connect")


def _bl5340pa():
    names = {1: "GND", 2: "P0.26", 3: "P0.24", 4: "P0.27", 5: "P1.09", 6: "P0.25", 7: "P1.08", 8: "P1.07", 9: "P1.06",
             10: "NC", 11: "P0.21", 12: "P0.22", 13: "NC", 14: "P0.20", 15: "P0.19", 16: "P0.17", 17: "P0.16", 18: "P0.15",
             19: "GND", 20: "P0.12", 21: "GND", 22: "P0.10", 23: "P0.11", 24: "P0.13", 25: "P0.09", 26: "P0.03", 27: "P0.08",
             28: "P0.02", 29: "GND", 30: "GND", 31: "VDD", 32: "P0.01", 33: "GND", 34: "P0.00", 35: "VDD_HV", 36: "D+",
             37: "P1.02", 38: "P1.03", 39: "GND", 40: "VBUS", 41: "NC", 42: "D-", 43: "NC", 44: "GND", 45: "P1.15",
             46: "P0.05", 47: "P1.13", 48: "P1.14", 49: "P1.12", 50: "P1.11", 51: "NC", 52: "NC", 53: "P0.28",
             54: "nRESET", 55: "SWDIO", 56: "SWDCLK", 57: "P1.10", 58: "NC", 59: "GND", 60: "P0.23", 61: "P0.18",
             62: "P0.14", 63: "NC", 64: "P0.06", 65: "P0.07", 72: "NC"}
    for n in list(range(66, 72)) + list(range(73, 98)):
        names[n] = "GND"
    assert len(names) == 97

    def typ(n):
        nm = names[n]
        return PI if nm in ("VDD", "VDD_HV", "VBUS") else (P if nm == "GND" else (NC if nm == "NC" else IO))
    ent = [(str(n), names[n], typ(n)) for n in range(1, 98)]
    return dict(left=ent[:49], right=ent[49:], w=12.7, fp="mother_hat:BL5340PA_453-00076",
                ds="https://www.ezurio.com/documentation/datasheet-bl5340pa-series",
                desc="Ezurio BL5340PA (nRF5340 + nRF21540) 453-00076, external MHF4 antenna, all 97 pads", ref="U")


def _me25ls03():
    L = {1: "GND", 2: "nRESET", 3: "SWDIO", 4: "SWDCLK", 5: "P2.08", 6: "P2.10", 7: "P2.09", 8: "P2.06", 9: "P2.07",
         10: "P1.08", 11: "P1.07", 12: "NC", 13: "NC", 14: "P1.06", 15: "P1.02", 16: "P1.03", 17: "VCC", 18: "GND"}
    R = {36: "LR_ANT", 35: "GND", 34: "P0.04", 33: "P0.03", 32: "P0.02", 31: "P1.09", 30: "P1.12", 29: "P1.10",
         28: "P1.11", 27: "P1.13", 26: "P1.14", 25: "P1.15", 24: "P2.01", 23: "P2.02", 22: "P2.04", 21: "P1.04",
         20: "P1.05", 19: "GND"}

    def typ(nm):
        return PI if nm == "VCC" else (P if nm == "GND" else (NC if nm == "NC" else (P if nm == "LR_ANT" else IO)))
    return dict(left=[(str(n), L[n], typ(L[n])) for n in range(1, 19)],
                right=[(str(n), R[n], typ(R[n])) for n in range(36, 18, -1)], w=10.16, fp="mother_hat:Minew_ME25LS03",
                ds="https://en.minewsemi.com/file/ME25LS03_Datasheet_K_EN.pdf",
                desc="Minew ME25LS03-SX1262 (nRF54L15 + SX1262) LoRa/BLE module, AU915, 36 pads", ref="U")


SYMS = {
    "BL5340PA": _bl5340pa(),
    "ME25LS03": _me25ls03(),
    "BQ25798": dict(
        left=[("2", "VBUS", PI), ("3", "VBUS", P), ("9", "VAC1", PI), ("8", "VAC2", PI), None,
              ("11", "ACDRV1", P), ("10", "ACDRV2", P), None, ("6", "D+", P), ("7", "D-", P), None,
              ("13", "CE", I), ("12", "QON", I), ("14", "SCL", I), ("15", "SDA", IO), ("21", "INT", OC),
              ("1", "STAT", OC)],
        right=[("5", "REGN", PO), ("4", "BTST1", P), ("28", "SW1", P), None, ("29", "PMID", P), ("27", "GND", PI), None,
               ("26", "SW2", P), ("19", "BTST2", P), None, ("25", "SYS", P), ("24", "SDRV", P), None,
               ("22", "BAT", P), ("23", "BAT", P), ("18", "BATP", I), None, ("16", "TS", I), ("20", "PROG", I),
               ("17", "ILIM_HIZ", I)],
        w=10.16, fp="Package_DFN_QFN:Texas_RQM0029A_VQFN-29_4x4mm_P0.4mm",
        ds="https://www.ti.com/lit/ds/symlink/bq25798.pdf",
        desc="TI BQ25798 1-4S buck-boost NVDC charger, I2C 0x6B, all 29 pins shown", ref="U"),
    "LM61495": dict(
        left=[("14", "VIN1", PI), ("2", "VIN2", P), ("13", "EN", I), None, ("12", "SYNC/MODE", I), ("11", "SPSP", I),
              ("9", "RT", I), None, ("7", "FB", I), ("10", "RESET", "open_collector")],
        right=[("16", "SW", PO), ("4", "CBOOT", P), ("3", "RBOOT", P), None, ("5", "BIAS", P), ("6", "VCC", PO), None,
               ("15", "PGND1", PI), ("1", "PGND2", P), ("8", "AGND", P)],
        w=10.16, fp="mother_hat:LM61495_RPH0016A_VQFN-HR-16", ds="https://www.ti.com/lit/ds/symlink/lm61495.pdf",
        desc="TI LM61495 36 V 6 A synchronous buck (2.2 MHz)", ref="U"),
    "BQ24133": dict(
        left=[("4", "AVCC", PI), ("2", "PVCC", PI), ("3", "PVCC", P), None, ("6", "ACP", I), ("5", "ACN", I),
              ("8", "ACDRV", "output"), ("7", "CMSRC", "output"), None, ("18", "OVPSET", I), ("13", "ISET", I),
              ("17", "ACSET", I), ("14", "CELL", I), ("10", "TS", I), ("11", "TTC", I), ("9", "STAT", OC)],
        right=[("1", "SW", PO), ("24", "SW", P), ("21", "BTST", P), ("20", "REGN", PO), None, ("16", "SRP", I),
               ("15", "SRN", I), ("19", "BATDRV", "output"), None, ("12", "VREF", PO), None, ("22", "PGND", PI),
               ("23", "PGND", P), ("25", "AGND", P)],
        w=10.16, fp="Package_DFN_QFN:Texas_RGY_R-PVQFN-N24_EP2.05x3.1mm", ds="https://www.ti.com/lit/ds/symlink/bq24133.pdf",
        desc="TI BQ24133 standalone 1-3 cell 2.5 A buck charger with adapter/battery power-path selector, 1.6 MHz, "
             "all 24 pins and the thermal pad (25, AGND) shown", ref="U"),
    "LM73606": dict(
        left=[("20", "PVIN", PI), ("21", "PVIN", P), ("22", "PVIN", P), ("18", "EN", I), None, ("17", "SYNC/MODE", I),
              ("9", "RT", I), ("10", "SS/TRK", I), None, ("11", "FB", I), ("16", "PGOOD", OC), None,
              ("12", "NC", P), ("13", "NC", P), ("14", "NC", P), ("15", "NC", P)],
        right=[("1", "SW", PO), ("2", "SW", P), ("3", "SW", P), ("4", "SW", P), ("5", "SW", P), ("6", "CBOOT", P), None,
               ("8", "BIAS", PI), ("7", "VCC", PO), None, ("23", "PGND", PI), ("24", "PGND", P), ("25", "PGND", P),
               ("26", "PGND", P), ("19", "AGND", P), ("31", "DAP", P), None, ("27", "NC", P), ("28", "NC", P),
               ("29", "NC", P), ("30", "NC", P)],
        w=10.16, fp="mother_hat:LM73606_RNP0030A_WQFN-30", ds="https://www.ti.com/lit/ds/symlink/lm73606.pdf",
        desc="TI LM73606 36 V 6 A synchronous buck, 350 kHz-2.2 MHz, WQFN-30 wettable flanks (NC pins: TI says tie to GND)",
        ref="U"),
    "NFET2_SO8": dict(
        left=[("4", "G1", I), ("3", "S1", P), None, ("2", "G2", I), ("1", "S2", P)],
        right=[("5", "D1", P), ("6", "D1", P), None, ("7", "D2", P), ("8", "D2", P)],
        w=5.08, fp="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", ds="https://www.aosmd.com/res/datasheets/AO4884.pdf",
        desc="AOS AO4884 dual 40 V N-MOSFET, SOIC-8 (1 S2, 2 G2, 3 S1, 4 G1, 5-6 D1, 7-8 D2)", ref="Q"),
    "PFET_SO8": dict(
        left=[("4", "G", I)],
        right=[("5", "D", P), ("6", "D", P), ("7", "D", P), ("8", "D", P), None, ("1", "S", P), ("2", "S", P), ("3", "S", P)],
        w=5.08, fp="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", ds="https://www.aosmd.com/res/datasheets/AO4407A.pdf",
        desc="AOS AO4407A 30 V P-MOSFET, SOIC-8 (1-3 S, 4 G, 5-8 D)", ref="Q"),
    "TPS16630": dict(
        left=[("1", "IN", PI), ("2", "IN", P), ("3", "IN", P), ("6", "P_IN", PI), None, ("7", "UVLO", I), ("8", "OVP", I),
              None, ("13", "SHDN", I), ("12", "MODE", I), None, ("10", "dVdT", P), ("11", "ILIM", P)],
        right=[("18", "OUT", PO), ("19", "OUT", P), ("20", "OUT", P), None, ("15", "FLT", "open_collector"),
               ("16", "PGOOD", "output"), ("14", "IMON", "output"), None, ("4", "NC", NC), ("5", "NC", NC), ("17", "NC", NC),
               None, ("9", "GND", PI), ("21", "PAD", P)],
        w=10.16, fp="Package_SO:HTSSOP-20-1EP_4.4x6.5mm_P0.65mm_EP3.4x6.5mm_Mask2.96x2.96mm_ThermalVias",
        ds="https://www.ti.com/lit/ds/symlink/tps1663.pdf", desc="TI TPS16630 60 V 6 A eFuse (adjustable OVP)", ref="U"),
    "LM74700DDF": dict(
        left=[("5", "ANODE", PI), ("1", "EN", I), ("4", "VCAP", P), ("2", "GND", PI)],
        right=[("8", "CATHODE", P), ("6", "GATE", "output"), ("3", "NC", NC), ("7", "NC", NC)],
        w=7.62, fp="Package_TO_SOT_SMD:SOT-23-8", ds="https://www.ti.com/lit/ds/symlink/lm74700-ep.pdf",
        desc="TI LM74700 ideal diode controller, DDF SOT-23-THIN 8 (1 EN 2 GND 3 NC 4 VCAP 5 ANODE 6 GATE 7 NC 8 CATHODE)",
        ref="U"),
    "NFET_TDSON8": dict(
        left=[("4", "G", I)],
        right=[("5", "D", P), ("1", "S", P), ("2", "S", P), ("3", "S", P)],
        w=5.08, fp="mother_hat:Infineon_PG-TDSON-8_FL",
        ds="Infineon BSC014N04LSI data sheet Rev 2.4 (2020-05-15), infineon-bsc014n04lsi-datasheet-en.pdf",
        desc="Infineon BSC014N04LSI 40 V N-MOSFET (1.5/2.0 mOhm at 4.5 V), PG-TDSON-8 FL (S1-3 bar, G4, D5-8 tab)", ref="Q"),
    "LED_SK6812": dict(
        left=[("5", "DI1", I), ("4", "DI2", I), ("6", "VDD", PI)],
        right=[("1", "DO", "output"), ("2", "NC", P), ("3", "GND", PI)],
        w=5.08, fp="mother_hat:LED_XL-2020RGBC-SK6812B_2.0x2.0mm", ds="",
        desc="Xinglight XL-2020RGBC-SK6812B RGB LED (1 DO, 2 NC tie to DI1, 3 GND, 4 DI2, 5 DI1, 6 VDD)", ref="D"),
    "SAM_M10Q": dict(
        left=[("17", "VCC", PI), ("2", "V_IO", PI), ("3", "V_BCKP", PI), None, ("7", "TIMEPULSE", "output"),
              ("8", "~{SAFEBOOT}", I), ("18", "~{RESET}", I), ("19", "EXTINT", I)],
        right=[("9", "SDA", IO), ("12", "SCL", I), ("13", "TXD", "output"), ("14", "RXD", I), None, ("1", "GND", PI),
               ("4", "GND", P), ("5", "GND", P), ("6", "GND", P), ("10", "GND", P), ("11", "GND", P), ("15", "GND", P),
               ("16", "GND", P), ("20", "GND", P)],
        w=10.16, fp="RF_GPS:ublox_SAM-M8Q",
        ds="https://content.u-blox.com/sites/default/files/documents/SAM-M10Q_DataSheet_UBX-22013293.pdf",
        desc="u-blox SAM-M10Q GNSS antenna module, all 20 pins shown", ref="U"),
}


def pin_names(sym):
    """{number: name} for a symbol in SYMS."""
    d = SYMS[sym]
    return {n: nm for side in (d["left"], d["right"]) for e in side if e for n, nm, _ in [e]}


def named(sym, by_name, defaults=None):
    """Build a {pin number: net} dict from {pin name: net}.

    by_name keys may be a name (applies to every pin with that name) or 'name#number' for one pin.
    defaults: {name: net} applied to names not in by_name (e.g. {'GND': 'GND', 'NC': None}).
    Every pin must end up assigned (None = deliberately unconnected) or a KeyError lists the misses.
    """
    out, miss = {}, []
    defaults = defaults or {}
    for num, nm in pin_names(sym).items():
        if f"{nm}#{num}" in by_name:
            out[num] = by_name[f"{nm}#{num}"]
        elif nm in by_name:
            out[num] = by_name[nm]
        elif nm in defaults:
            out[num] = defaults[nm]
        else:
            miss.append(f"{num}:{nm}")
    if miss:
        raise KeyError(f"{sym}: unassigned pins {miss}")
    used = set(by_name) - {f"{nm}#{n}" for n, nm in pin_names(sym).items()} - set(pin_names(sym).values())
    if used:
        raise KeyError(f"{sym}: unknown pin names {sorted(used)}")
    return out

