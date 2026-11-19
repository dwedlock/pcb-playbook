"""demo5v's own symbols (symdefs.SYMS), pins as the parts' datasheet pin tables. Kept by hand (three parts)."""
SYMS = {
    "USB_C_16P": dict(pins=[('A1', 'GND', 'passive'), ('A4', 'VBUS', 'passive'), ('A5', 'CC1', 'passive'), ('A6', 'DP1', 'passive'), ('A7', 'DN1', 'passive'), ('A8', 'SBU1', 'passive'), ('A9', 'VBUS', 'passive'), ('A12', 'GND', 'passive'), ('B1', 'GND', 'passive'), ('B4', 'VBUS', 'passive'), ('B5', 'CC2', 'passive'), ('B6', 'DP2', 'passive'), ('B7', 'DN2', 'passive'), ('B8', 'SBU2', 'passive'), ('B9', 'VBUS', 'passive'), ('B12', 'GND', 'passive'), ('SH', 'SHIELD', 'passive')],
                      left=["A4", "A9", "B4", "B9", "A5", "B5"], fp="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
                      ref="J", ds="https://datasheet.lcsc.com/lcsc/1811131825_Korean-Hroparts-Elec-TYPE-C-31-M-12_C165948.pdf",
                      desc="HRO TYPE-C-31-M-12 USB-C receptacle, USB 2.0 (16 contacts + shell)"),
    "AMS1117": dict(pins=[("1", "GND", "power_in"), ("2", "VO", "power_out"), ("3", "VI", "power_in")],
                    left=["3"], fp="Package_TO_SOT_SMD:SOT-223-3_TabPin2", ref="U",
                    ds="http://www.advanced-monolithic.com/pdf/ds1117.pdf",
                    desc="AMS1117-3.3 1 A LDO (SOT-223: 1 GND/ADJ, 2 VOUT and the tab, 3 VIN)"),
    "Conn_01x04": dict(pins=[("1", "1", "passive"), ("2", "2", "passive"), ("3", "3", "passive"), ("4", "4", "passive")],
                       left=["1", "2", "3", "4"], fp="Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", ref="J",
                       ds="", desc="1x4 2.54 mm pin header"),
}
