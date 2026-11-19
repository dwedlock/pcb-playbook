"""cs_probe's own symbols (symdefs.SYMS): one entry per part type, pins exactly as the exact MPN's datasheet pin table
(number, name, electrical type), the default footprint and the datasheet. Kept by hand (small board).

Entries marked "as cs_core" are copied from hardware/core/scripts/symbols_core.py (generated there from datasheet pin
tables and proven through cs_core's gates); their footprints come from cs_core.pretty through board.py FP_LIBS.
Pins checked against the datasheets in the private library on 2026-10-16 (page numbers in desc)."""


def _p(*rows):
    """('1', 'NAME', 'type'), ... from 'num:NAME:type' strings."""
    return [tuple(r.split(":")) for r in rows]


SYMS = {
    # ---------------------------------------------------------------------------------------------- as cs_core
    "ESP32_S3_WROOM_1": dict(
        pins=[("1", "GND", "power_in"), ("2", "3V3", "power_in"), ("3", "EN", "input"), ("4", "IO4", "bidirectional"),
              ("5", "IO5", "bidirectional"), ("6", "IO6", "bidirectional"), ("7", "IO7", "bidirectional"),
              ("8", "IO15", "bidirectional"), ("9", "IO16", "bidirectional"), ("10", "IO17", "bidirectional"),
              ("11", "IO18", "bidirectional"), ("12", "IO8", "bidirectional"), ("13", "IO19", "bidirectional"),
              ("14", "IO20", "bidirectional"), ("15", "IO3", "bidirectional"), ("16", "IO46", "bidirectional"),
              ("17", "IO9", "bidirectional"), ("18", "IO10", "bidirectional"), ("19", "IO11", "bidirectional"),
              ("20", "IO12", "bidirectional"), ("21", "IO13", "bidirectional"), ("22", "IO14", "bidirectional"),
              ("23", "IO21", "bidirectional"), ("24", "IO47", "bidirectional"), ("25", "IO48", "bidirectional"),
              ("26", "IO45", "bidirectional"), ("27", "IO0", "bidirectional"), ("28", "IO35", "bidirectional"),
              ("29", "IO36", "bidirectional"), ("30", "IO37", "bidirectional"), ("31", "IO38", "bidirectional"),
              ("32", "IO39", "bidirectional"), ("33", "IO40", "bidirectional"), ("34", "IO41", "bidirectional"),
              ("35", "IO42", "bidirectional"), ("36", "RXD0", "bidirectional"), ("37", "TXD0", "bidirectional"),
              ("38", "IO2", "bidirectional"), ("39", "IO1", "bidirectional"), ("40", "GND", "power_in"),
              ("41", "EPAD", "power_in")],
        fp="cs_core:ESP32-S3-WROOM-1_NoVia", ref="U",
        ds="https://documentation.espressif.com/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf",
        desc="ESP32-S3-WROOM-1-N16R8 (as cs_core; octal PSRAM uses IO35-37, so they stay unconnected)"),
    "MAX17048": dict(
        pins=_p("1:CTG:passive", "2:CELL:passive", "3:VDD:power_in", "4:GND:power_in", "5:ALRT:open_collector",
                "6:QSTRT:input", "7:SCL:input", "8:SDA:bidirectional", "9:EP:passive"),
        fp="Package_DFN_QFN:TDFN-8-1EP_2x2mm_P0.5mm_EP0.8x1.2mm", ref="U",
        ds="https://www.analog.com/media/en/technical-documentation/data-sheets/MAX17048-MAX17049.pdf",
        desc="MAX17048G+T10 fuel gauge (as cs_core)"),
    "CC1101": dict(
        pins=_p("1:SCLK:input", "2:SO(GDO1):tri_state", "3:GDO2:output", "4:DVDD:power_in", "5:DCOUPL:power_out",
                "6:GDO0(ATEST):bidirectional", "7:CSn:input", "8:XOSC_Q1:passive", "9:AVDD:power_in", "10:XOSC_Q2:passive",
                "11:AVDD:power_in", "12:RF_P:passive", "13:RF_N:passive", "14:AVDD:power_in", "15:AVDD:power_in",
                "16:GND:power_in", "17:RBIAS:passive", "18:DGUARD:power_in", "19:GND:power_in", "20:SI:input",
                "21:GND:power_in"),
        fp="Package_DFN_QFN:Texas_RGP0020H_VQFN-20-1EP_4x4mm_P0.5mm_EP2.4x2.4mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/cc1101.pdf", desc="CC1101RGPR sub-GHz transceiver, used receive-only (as cs_core)"),
    "Crystal_4P": dict(
        pins=_p("1:XTAL1:passive", "2:GND:passive", "3:XTAL2:passive", "4:GND:passive"), left=["1", "2"],
        fp="Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm", ref="Y",
        ds="https://datasheet.lcsc.com/datasheet/pdf/a84bd8d530dd46e4b0f6d0ee59d8a89c.pdf?productCode=C15192",
        desc="3225 4-pad crystal: pads 1 and 3 the crystal, 2 and 4 the lid (X322526MMB4SI, ABM8-272-T3)"),
    "SW_TS1187A": dict(
        pins=_p("A:A:passive", "B:B:passive", "C:C:passive", "D:D:passive"), left=["A", "C"], fp="cs_core:SW_TS-1187A",
        ref="SW", ds="https://datasheet.lcsc.com/datasheet/pdf/56c8799ae5193945a16a1ffbe378246a.pdf?productCode=C318884",
        desc="TS-1187A-B-A-B 5.1 x 5.1 mm tactile switch (A-B and C-D joined; as cs_core)"),
    "ME6211": dict(
        pins=_p("1:VIN:power_in", "2:VSS:power_in", "3:CE:input", "4:NC:no_connect", "5:VOUT:power_out"), left=["1", "3"],
        fp="Package_TO_SOT_SMD:SOT-23-5", ref="U",
        ds="https://datasheet.lcsc.com/datasheet/pdf/9d2921049f60470683cf40648b87ef79.pdf?productCode=C53099",
        desc="ME6211C30M5G-N 3.0 V LDO (as cs_core's ME6211)"),

    # ---------------------------------------------------------------------------------------------- RP2350B and friends
    # KiCad MCU_RaspberryPi:RP2350B pin table, checked against RP2350 datasheet figure 3 (QFN-80) on 2026-10-16
    "RP2350B": dict(
        pins=(_p("1:GPIO4:bidirectional", "2:GPIO5:bidirectional", "3:GPIO6:bidirectional", "4:GPIO7:bidirectional",
                 "5:IOVDD:power_in", "6:GPIO8:bidirectional", "7:GPIO9:bidirectional", "8:GPIO10:bidirectional",
                 "9:GPIO11:bidirectional", "10:DVDD:power_in", "11:GPIO12:bidirectional", "12:GPIO13:bidirectional",
                 "13:GPIO14:bidirectional", "14:GPIO15:bidirectional", "15:IOVDD:power_in", "16:GPIO16:bidirectional",
                 "17:GPIO17:bidirectional", "18:GPIO18:bidirectional", "19:GPIO19:bidirectional",
                 "20:GPIO20:bidirectional", "21:GPIO21:bidirectional", "22:GPIO22:bidirectional",
                 "23:GPIO23:bidirectional", "24:IOVDD:power_in", "25:GPIO24:bidirectional", "26:GPIO25:bidirectional",
                 "27:GPIO26:bidirectional", "28:GPIO27:bidirectional", "29:IOVDD:power_in", "30:XIN:input",
                 "31:XOUT:output", "32:DVDD:power_in", "33:SWCLK:input", "34:SWDIO:bidirectional", "35:RUN:input",
                 "36:GPIO28:bidirectional", "37:GPIO29:bidirectional", "38:GPIO30:bidirectional",
                 "39:GPIO31:bidirectional", "40:GPIO32:bidirectional", "41:IOVDD:power_in", "42:GPIO33:bidirectional",
                 "43:GPIO34:bidirectional", "44:GPIO35:bidirectional", "45:GPIO36:bidirectional",
                 "46:GPIO37:bidirectional", "47:GPIO38:bidirectional", "48:GPIO39:bidirectional",
                 "49:GPIO40/ADC0:bidirectional", "50:IOVDD:power_in", "51:DVDD:power_in", "52:GPIO41/ADC1:bidirectional",
                 "53:GPIO42/ADC2:bidirectional", "54:GPIO43/ADC3:bidirectional", "55:GPIO44/ADC4:bidirectional",
                 "56:GPIO45/ADC5:bidirectional", "57:GPIO46/ADC6:bidirectional", "58:GPIO47/ADC7:bidirectional",
                 "59:ADC_AVDD:power_in", "60:IOVDD:power_in", "61:VREG_AVDD:power_in", "62:VREG_PGND:power_in",
                 "63:VREG_LX:passive", "64:VREG_VIN:power_in", "65:VREG_FB:passive", "66:USB_DM:bidirectional",
                 "67:USB_DP:bidirectional", "68:USB_OTP_VDD:power_in", "69:QSPI_IOVDD:power_in",
                 "70:QSPI_SD3:bidirectional", "71:QSPI_SCLK:output", "72:QSPI_SD0:bidirectional",
                 "73:QSPI_SD2:bidirectional", "74:QSPI_SD1:bidirectional", "75:QSPI_SS:bidirectional",
                 "76:IOVDD:power_in", "77:GPIO0:bidirectional", "78:GPIO1:bidirectional", "79:GPIO2:bidirectional",
                 "80:GPIO3:bidirectional", "81:GND:power_in")),
        fp="Package_DFN_QFN:QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm", ref="U",
        ds="https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf",
        desc="RP2350B (QFN-80, 48 GPIO): capture, bus engine, meter and USB host"),
    "W25Q128JV": dict(
        pins=_p("1:/CS:input", "2:DO(IO1):bidirectional", "3:/WP(IO2):bidirectional", "4:GND:power_in",
                "5:DI(IO0):bidirectional", "6:CLK:input", "7:/HOLD(IO3):bidirectional", "8:VCC:power_in"),
        fp="Package_SO:SOIC-8_5.3x5.3mm_P1.27mm", ref="U",
        ds="https://www.winbond.com/resource-files/w25q128jv%20revf%2003272018%20plus.pdf",
        desc="W25Q128JVSIQ 16 MB QSPI flash, SOIC-8 208 mil"),
    "TLV743P": dict(
        pins=_p("1:IN:power_in", "2:GND:power_in", "3:EN:input", "4:NC:no_connect", "5:OUT:power_out"), left=["1", "3"],
        fp="Package_TO_SOT_SMD:SOT-23-5", ref="U", ds="https://www.ti.com/lit/ds/symlink/tlv743p.pdf",
        desc="TLV74311PDBVR 1.1 V 300 mA LDO (DS section 5: 1 IN, 2 GND, 3 EN, 4 NC, 5 OUT)"),

    # ---------------------------------------------------------------------------------------------- meter
    "ADS1220": dict(
        pins=_p("1:SCLK:input", "2:CS:input", "3:CLK:input", "4:DGND:power_in", "5:AVSS:power_in", "6:AIN3/REFN1:input",
                "7:AIN2:input", "8:REFN0:input", "9:REFP0:input", "10:AIN1:input", "11:AIN0/REFP1:input",
                "12:AVDD:power_in", "13:DVDD:power_in", "14:DRDY:output", "15:DOUT/DRDY:output", "16:DIN:input"),
        left=["12", "13", "11", "10", "7", "6", "9", "8"], fp="Package_SO:TSSOP-16_4.4x5mm_P0.65mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/ads1220.pdf", desc="ADS1220IPWR 24-bit 4-input ADC (DS section 5, PW)"),
    "ADS7042": dict(
        pins=_p("1:DVDD:power_in", "2:SCLK:input", "3:SDO:tri_state", "4:CS:input", "5:AINM:input", "6:AINP:input",
                "7:AVDD:power_in", "8:GND:power_in"),
        left=["7", "1", "6", "5"], fp="Package_SO:VSSOP-8_2.3x2mm_P0.5mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/ads7042.pdf",
        desc="ADS7042IDCUR 12-bit 1 MSPS SAR ADC, AVDD is the reference (DS pin table, DCU column)"),
    "TLV9062": dict(
        pins=_p("1:OUT1:output", "2:IN1-:input", "3:IN1+:input", "4:V-:power_in", "5:IN2+:input", "6:IN2-:input",
                "7:OUT2:output", "8:V+:power_in"),
        left=["8", "3", "2", "5", "6"], fp="Package_SO:VSSOP-8_3x3mm_P0.65mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/tlv9062.pdf", desc="TLV9062IDGKR dual RRIO op amp, 10 MHz"),
    "TLP176GA": dict(
        pins=_p("1:A:passive", "2:K:passive", "3:D1:passive", "4:D2:passive"), left=["1", "2"],
        fp="Package_SO:SO-4_4.4x3.9mm_P2.54mm", ref="U",
        ds="https://toshiba.semicon-storage.com/info/docget.jsp?did=17000&prodName=TLP176GA",
        desc="TLP176GA(TP,F) photorelay, 400 V, 1 form A, Toshiba 2.54SOP4 (11-5H1; KiCad's land for the TLP3123, checked against the TLP176GA drawing 2026-11-13): the ohms source switch (1 LED anode, 2 cathode, 3-4 output)"),
    "BAV199": dict(
        pins=_p("1:A:passive", "2:K:passive", "3:K/A:passive"), left=["3"], fp="Package_TO_SOT_SMD:SOT-23", ref="D",
        ds="https://www.onsemi.com/pdf/datasheet/bav199lt1-d.pdf",
        desc="BAV199 low-leakage series diode pair as a rail clamp: 1 anode to GND, 2 cathode to the rail, 3 the node"),
    "BAT54C": dict(
        pins=_p("1:A1:passive", "2:A2:passive", "3:K:passive"), left=["1", "2"], fp="Package_TO_SOT_SMD:SOT-23", ref="D",
        ds="https://assets.nexperia.com/documents/data-sheet/BAT54_SER.pdf",
        desc="BAT54C common-cathode Schottky pair (1 anode, 2 anode, 3 common cathode)"),

    # ---------------------------------------------------------------------------------------------- I2C helpers
    # (the TCA9534 expander's symbol went with the part on 2026-11-13: both expanders are TCA6408A, at the end of this file)
    "INA226": dict(
        pins=_p("1:A1:input", "2:A0:input", "3:ALERT:open_collector", "4:SDA:bidirectional", "5:SCL:input",
                "6:VS:power_in", "7:GND:power_in", "8:VBUS:input", "9:IN-:input", "10:IN+:input"),
        left=["6", "10", "9", "8", "2", "1"], fp="Package_SO:MSOP-10_3x3mm_P0.5mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/ina226.pdf", desc="INA226AIDGSR 36 V current/power monitor (DS table 4-1)"),

    "USBLC6": dict(
        pins=_p("1:IO1:passive", "2:GND:passive", "3:IO2:passive", "4:IO2:passive", "5:VBUS:passive", "6:IO1:passive"),
        left=["1", "3", "5"], fp="Package_TO_SOT_SMD:SOT-23-6", ref="U",
        ds="https://www.st.com/resource/en/datasheet/usblc6-2.pdf",
        desc="USBLC6-2SC6 2-line USB ESD array, flow-through (1/6 line 1, 3/4 line 2, 5 VBUS, 2 GND)"),

    # ---------------------------------------------------------------------------------------------- USB pass-through
    # pin tables from research/usb.json (datasheets in the private library; agent report 2026-10-16)
    "FUSB302B": dict(
        pins=_p("1:CC2:bidirectional", "2:VBUS:input", "3:VDD:power_in", "4:VDD:power_in", "5:INT_N:open_collector",
                "6:SCL:input", "7:SDA:bidirectional", "8:GND:power_in", "9:GND:power_in", "10:CC1:bidirectional",
                "11:CC1:bidirectional", "12:VCONN:passive", "13:VCONN:passive", "14:CC2:bidirectional", "15:EP:passive"),
        left=["3", "4", "2", "6", "7", "12", "13"], fp="Package_DFN_QFN:WQFN-14-1EP_2.5x2.5mm_P0.5mm_EP1.45x1.45mm",
        ref="U", ds="https://www.onsemi.com/pdf/datasheet/fusb302b-d.pdf",
        desc="FUSB302BMPX USB-C / PD PHY, I2C 0x22 (onsemi Rev 4 pin table; CC pins 6 V abs max)"),
    "TPD6S300": dict(
        pins=_p("1:C_SBU1:passive", "2:C_SBU2:passive", "3:VBIAS:passive", "4:C_CC1:passive", "5:C_CC2:passive",
                "6:RPD_G2:passive", "7:RPD_G1:passive", "8:GND:power_in", "9:FLT:open_collector", "10:VPWR:power_in",
                "11:CC2:passive", "12:CC1:passive", "13:GND:power_in", "14:SBU2:passive", "15:SBU1:passive",
                "16:NC16:passive", "17:NC17:passive", "18:GND:power_in", "19:D2:passive", "20:D1:passive",
                "21:EP:passive"),
        left=["10", "4", "5", "1", "2", "3", "6", "7"],
        fp="Package_DFN_QFN:Texas_RUK0020B_WQFN-20-1EP_3x3mm_P0.4mm_EP1.7x1.7mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/tpd6s300.pdf",
        desc="TPD6S300RUKR CC/SBU short-to-VBUS protector (24 V connector side, 6 V system side; SLVSDK3C pin table)"),
    "TS3USB221A": dict(
        pins=_p("1:1D+:passive", "2:1D-:passive", "3:2D+:passive", "4:2D-:passive", "5:GND:power_in", "6:OE:input",
                "7:D-:passive", "8:D+:passive", "9:S:input", "10:VCC:power_in"),
        left=["10", "9", "6", "1", "2", "3", "4"], fp="Package_DFN_QFN:Texas_UQFN-10_1.5x2mm_P0.5mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/ts3usb221a.pdf",
        desc="TS3USB221ARSER 2:1 USB 2.0 HS mux (S low: D = 1D; OE low: on)"),
    "TVS_DRV": dict(
        pins=_p("1:GND:passive", "2:GND:passive", "3:GND:passive", "4:IN:passive", "5:IN:passive", "6:IN:passive",
                "7:GND:passive"),
        left=["4", "5", "6"], fp="cs_core:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm_cs", ref="D",
        ds="https://www.ti.com/lit/ds/symlink/tvs2200.pdf", desc="TI flat-clamp TVS, WSON-6 DRV (as cs_core)"),
    "USB_A": dict(
        pins=[("1", "VBUS", "passive"), ("2", "D-", "passive"), ("3", "D+", "passive"), ("4", "GND", "passive"),
              ("SH", "SHIELD", "passive")],
        left=["1", "2", "3"], fp="Connector_USB:USB_A_Connfly_DS1095", ref="J",
        ds="https://datasheet.lcsc.com/lcsc/Connfly-DS1095-BNR0_C19944601.pdf",
        desc="USB-A receptacle, through hole, right angle (Connfly DS1095-BNR0)"),

    # ---------------------------------------------------------------------------------------------- connectors
    "USB_C_16P": dict(
        pins=[("A1", "GND", "passive"), ("A4", "VBUS", "passive"), ("A5", "CC1", "passive"), ("A6", "DP1", "passive"),
              ("A7", "DN1", "passive"), ("A8", "SBU1", "passive"), ("A9", "VBUS", "passive"), ("A12", "GND", "passive"),
              ("B1", "GND", "passive"), ("B4", "VBUS", "passive"), ("B5", "CC2", "passive"), ("B6", "DP2", "passive"),
              ("B7", "DN2", "passive"), ("B8", "SBU2", "passive"), ("B9", "VBUS", "passive"), ("B12", "GND", "passive"),
              ("SH", "SHIELD", "passive")],
        left=["A4", "A9", "B4", "B9", "A5", "B5"], fp="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", ref="J",
        ds="https://datasheet.lcsc.com/lcsc/1811131825_Korean-Hroparts-Elec-TYPE-C-31-M-12_C165948.pdf",
        desc="HRO TYPE-C-31-M-12 USB-C receptacle, USB 2.0 (as the playbook demo5v)"),
    "JST_PH_2": dict(
        pins=_p("1:1:passive", "2:2:passive", "MP:MP:passive"), left=["1", "2"],
        fp="Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal", ref="J",
        ds="https://www.jst-mfg.com/product/pdf/eng/ePH.pdf",
        desc="2-pin 2.0 mm JST PH SMD side-entry header S2B-PH-SM4-TB(LF)(SN)"),
    "FPC_12": dict(
        pins=_p(*[f"{n}:{n}:passive" for n in range(1, 13)], "MP:MP:passive"), left=[str(n) for n in range(1, 13)],
        fp="Connector_FFC-FPC:Hirose_FH12-12S-0.5SH_1x12-1MP_P0.50mm_Horizontal", ref="J",
        ds="https://www.hirose.com/product/document?clcode=CL0580-1255-0-55&productname=FH12-12S-0.5SH(55)"
           "&series=FH12&documenttype=Catalog&lang=en&documentid=D31649_en",
        desc="12-pin 0.5 mm FPC connector, bottom contact, flip lock (Hirose FH12-12S-0.5SH(55))"),

    # ---------------------------------------------------------------------------------------------- RF and UI
    "LoRa1262": dict(
        pins=_p("1:GND:power_in", "2:MISO:tri_state", "3:MOSI:input", "4:SCK:input", "5:NSS:input", "6:NRESET:input",
                "7:NC7:no_connect", "8:GND:power_in", "9:ANT:passive", "10:GND:power_in", "11:DIO3:passive",
                "12:NC12:no_connect", "13:VCC:power_in", "14:NC14:no_connect", "15:DIO1:output", "16:BUSY:output"),
        left=["13", "5", "4", "3", "2", "6"], fp="cs_probe:NiceRF_LoRa1262", ref="U",
        ds="https://www.nicerf.com/products/detail/lora1262-module.html",
        desc="NiceRF LoRa1262-915TCXO SX1262 module, 900-940 MHz, TCXO on DIO3 (datasheet p.8 pin table; "
             "pin 1 top-left, counter-clockwise, as the RFM95W land)"),
    "AD8319": dict(
        pins=_p("1:INHI:input", "2:COMM:power_in", "3:CLPF:passive", "4:VSET:input", "5:VOUT:output", "6:TADJ:passive",
                "7:VPOS:power_in", "8:INLO:input", "9:EP:power_in"),
        left=["7", "1", "8", "6", "3"], fp="cs_probe:LFCSP-8-1EP_3x2mm_P0.5mm_AD8319", ref="U",
        ds="https://www.analog.com/media/en/technical-documentation/data-sheets/AD8319.pdf",
        desc="AD8319ACPZ-R7 1 MHz-10 GHz 45 dB log detector, LFCSP-8 3 x 2 mm (Rev. 0 p.6 pin table)"),
    "Buzzer_2P": dict(
        pins=_p("1:+:passive", "2:-:passive", "3:MP:passive"), left=["1", "2"], fp="cs_probe:Buzzer_MLT-5020_5x5mm",
        ref="BZ", ds="https://datasheet.lcsc.com/lcsc/Jiangsu-Huaneng-Elec-MLT-5020_C94598.pdf",
        desc="MLT-5020 SMD magnetic buzzer 5 x 5 mm, 3 V, 4 kHz (pin 3: mechanical pad)"),
    "WS2812B_2020": dict(
        pins=_p("1:DO:output", "2:GND:power_in", "3:DI:input", "4:VDD:power_in"), left=["4", "3"],
        fp="LED_SMD:LED_WS2812B-2020_PLCC4_2.0x2.0mm", ref="D",
        ds="https://www.worldsemi.com/products/", desc="WS2812B-2020-V6 RGB LED with driver, 3.3-5.3 V"),

    # ---------------------------------------------------------------------------------------------- probe IO, target supply
    "LVC1T45": dict(
        pins=_p("1:VCCA:power_in", "2:GND:power_in", "3:A:bidirectional", "4:B:bidirectional", "5:DIR:input",
                "6:VCCB:power_in"),
        left=["1", "5", "3"], fp="Package_TO_SOT_SMD:SOT-363_SC-70-6", ref="U",
        ds="https://assets.nexperia.com/documents/data-sheet/74LVC_LVCH1T45.pdf",
        desc="74LVC1T45GW,125 1-bit dual-supply translator, 1.2-5.5 V both sides (Nexperia table 3; DIR high: A to B)"),
    "LVC8T245": dict(
        pins=_p("1:VCCA:power_in", "2:DIR:input", "3:A1:tri_state", "4:A2:tri_state", "5:A3:tri_state",
                "6:A4:tri_state", "7:A5:tri_state", "8:A6:tri_state", "9:A7:tri_state", "10:A8:tri_state",
                "11:GND:power_in", "12:GND:power_in", "13:GND:power_in", "14:B8:input", "15:B7:input", "16:B6:input",
                "17:B5:input", "18:B4:input", "19:B3:input", "20:B2:input", "21:B1:input", "22:OE:input",
                "23:VCCB:power_in", "24:VCCB:power_in"),
        left=["23", "24", "21", "20", "19", "18", "17", "16", "15", "14", "22", "2"],
        fp="Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm", ref="U",
        ds="https://assets.nexperia.com/documents/data-sheet/74LVC8T245.pdf",
        desc="74LVC8T245PW,118 8-bit dual-supply translator, 1.2-5.5 V (Nexperia table 2), used B to A only "
             "(the B pins are typed as inputs here)"),
    "BAV99": dict(
        pins=_p("1:A:passive", "2:K:passive", "3:K/A:passive"), left=["3"], fp="Package_TO_SOT_SMD:SOT-23", ref="D",
        ds="https://assets.nexperia.com/documents/data-sheet/BAV99_SER.pdf",
        desc="BAV99 series diode pair: 1 anode (lower diode), 2 cathode (upper diode), 3 common"),
    "TPS631000": dict(
        pins=_p("1:VOUT:power_out", "2:LX2:passive", "3:LX1:passive", "4:VIN:power_in", "5:EN:input", "6:MODE:input",
                "7:GND:power_in", "8:FB:input"),
        left=["4", "5", "6", "3"], fp="Package_TO_SOT_SMD:SOT-583-8", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/tps631000.pdf",
        desc="TPS631000DRLR 1.2-5.3 V 1.5 A buck-boost, SOT-5X3 DRL (table 4-1; the KiCad SOT-583-8 land equals TI's "
             "DRL0008A example: 8 x 0.67 x 0.3, rows 1.48 apart)"),
    "TPS22918": dict(
        pins=_p("1:VIN:power_in", "2:GND:power_in", "3:ON:input", "4:CT:passive", "5:QOD:passive", "6:VOUT:power_out"),
        left=["1", "3", "4"], fp="Package_TO_SOT_SMD:SOT-23-6", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/tps22918.pdf",
        desc="TPS22918DBVR 1-5.5 V 2 A load switch, ON active high (VIH 1 V for any VIN), QOD discharge"),

    # ---------------------------------------------------------------------------------------------- bench supply
    # (2026-10-25, the owner: "Rev A now"); pin tables from the datasheets named in desc
    "LM5175": dict(
        pins=_p("1:EN/UVLO:input", "2:VIN:power_in", "3:VISNS:input", "4:MODE:passive", "5:DITH:passive",
                "6:RT/SYNC:passive", "7:SLOPE:passive", "8:SS:passive", "9:COMP:passive", "10:AGND:power_in",
                "11:FB:input", "12:VOSNS:input", "13:ISNS(-):input", "14:ISNS(+):input", "15:CSG:input", "16:CS:input",
                "17:PGOOD:open_collector", "18:SW2:passive", "19:HDRV2:output", "20:BOOT2:passive", "21:LDRV2:output",
                "22:PGND:power_in", "23:VCC:power_out", "24:BIAS:power_in", "25:LDRV1:output", "26:BOOT1:passive",
                "27:HDRV1:output", "28:SW1:passive", "29:EP:passive"),
        left=["2", "24", "3", "1", "4", "5", "6", "7", "8", "9", "11", "12", "17", "10", "29"],
        fp="Package_SO:HTSSOP-28-1EP_4.4x9.7mm_P0.65mm_EP2.85x5.4mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/lm5175.pdf",
        desc="LM5175PWPR 42 V four-switch buck-boost controller, HTSSOP-28 PowerPAD (TI SNVSA37A pin functions p.3-4; "
             "the LM5176PWPR has the same HTSSOP pin table, SNVSAI1D p.3-4). Pin 29 EP is the PowerPAD: solder to AGND "
             "(p.4). ISNS(-) / ISNS(+) shorted together disable the average current loop (p.4). VCC is the 7.5 V "
             "gate-drive LDO output (1 uF or more to PGND, p.14)"),
    "MCP4728": dict(
        pins=_p("1:VDD:power_in", "2:SCL:input", "3:SDA:bidirectional", "4:LDAC:input", "5:RDY/BSY:open_collector",
                "6:VOUTA:output", "7:VOUTB:output", "8:VOUTC:output", "9:VOUTD:output", "10:VSS:power_in"),
        left=["1", "2", "3", "4", "5", "10"], fp="Package_SO:MSOP-10_3x3mm_P0.5mm", ref="U",
        ds="https://ww1.microchip.com/downloads/en/DeviceDoc/22187E.pdf",
        desc="MCP4728T-E/UN quad 12-bit I2C DAC with EEPROM, internal 2.048 V reference (Microchip DS22187E table 3-1 "
             "p.21; VOUT A-D written VOUTA-VOUTD). I2C 1100 A2 A1 A0, factory 000 = 0x60 (p.29-30, table 4-2 p.24). "
             "RDY/BSY open drain, may float when unused (p.21 note 1)"),
    "INA240_D": dict(
        pins=_p("1:IN-:input", "2:GND:power_in", "3:REF2:input", "4:NC:no_connect", "5:OUT:output", "6:VS:power_in",
                "7:REF1:input", "8:IN+:input"),
        left=["8", "1", "6", "2"], fp="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/ina240.pdf",
        desc="INA240A1DR current-sense amplifier, -4 to 80 V common mode, 20 V/V (TI SBOS662C figure 6-2 and table "
             "6-1 p.3, D / SOIC-8 numbering; the PW / TSSOP-8 numbering differs, so this entry is SOIC-only). NC: "
             "no internal connection, left open (p.3)"),
    "XT30_F_RA": dict(
        pins=_p("1:+:passive", "2:-:passive", "3:MP:passive", "4:MP:passive"), left=["1", "2"],
        fp="cs_probe:XT30PW-F_RA", ref="J", ds="https://www.china-amass.com",
        desc="Amass XT30PW-F right-angle socket 15 A: 1 + (square end), 2 - (chamfered end), 3/4 retention pegs (no net)"),

    # ---------------------------------------------------------------------------------------------- troubleshooting
    # extras (2026-10-25, the owner tapped "All three"): bench uA range, probe pen socket, Qwiic port for a thermal camera
    "LM74900": dict(
        pins=_p("1:DGATE:output", "2:A:input", "3:SW:passive", "4:UVLO:input", "5:OV:input", "6:EN:input",
                "7:SLEEP:input", "8:NC8:no_connect", "9:TMR:passive", "10:IMON:output", "11:ILIM:passive",
                "12:FLT:open_collector", "13:GND:power_in", "14:HGATE:output", "15:OUT:input", "16:SLEEP_OV:input",
                "17:NC17:no_connect", "18:ISCP:input", "19:CS-:input", "20:CS+:input", "21:NC21:no_connect",
                "22:VS:power_in", "23:CAP:output", "24:C:input", "25:RTN:passive"),
        left=["2", "1", "24", "22", "23", "20", "19", "18", "3", "4", "5", "6", "7"],
        fp="Package_DFN_QFN:Texas_RGE0024C_VQFN-24-1EP_4x4mm_P0.5mm_EP2.1x2.1mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/lm74900-q1.pdf",
        desc="LM74900QRGERQ1 ideal diode + load disconnect controller, circuit breaker, OV / UV cut-off (TI SNOSDE6C "
             "table 5-1 p.3-4; also the LM74910QRGERQ1). Back-to-back N-FETs, common drain: DGATE drives the diode "
             "FET (source on A), HGATE the load FET (source on OUT); VS and C on the common drain, the sense resistor "
             "from it to CS-. SW is A switched (open while EN or SLEEP is low). Pin 25 is the exposed pad RTN: no net, "
             "never on GND (p.4), soldered to a copper island without vias (p.48 note 3). NC pins named NC8 / NC17 / "
             "NC21 so no two pins share a name"),
    "INA236": dict(
        pins=_p("1:IN+:input", "2:IN-:input", "3:GND:power_in", "4:VS:power_in", "5:SCL:input", "6:SDA:bidirectional",
                "7:A0:input", "8:ALERT:open_collector"),
        left=["4", "1", "2", "7"], fp="Package_TO_SOT_SMD:TSOT-23-8", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/ina236.pdf",
        desc="INA236AIDDFR 48 V 16-bit current monitor, IB 0.1 nA in shunt-only mode, offset 5 uV max (SBOSA81D "
             "table 5-1)"),
    "VOM1271": dict(
        pins=_p("1:A1:passive", "2:C1:passive", "3:C2:passive", "4:A2:passive"), left=["1", "2"],
        fp="Package_SO:SO-4_4.4x4.3mm_P2.54mm", ref="U", ds="https://www.vishay.com/docs/83469/vom1271.pdf",
        desc="VOM1271T photovoltaic MOSFET driver with fast turn-off: 1 A1 LED anode, 2 C1 LED cathode, 4 A2 output + "
             "(the cell stack's anode), 3 C2 output - (its cathode); names as JLC's EasyEDA part (8.4 V open circuit, "
             "30 uA at 20 mA)"),
    "NMOS_DFN8": dict(
        pins=_p("1:S:passive", "2:S:passive", "3:S:passive", "4:G:input", "5:D:passive", "6:D:passive", "7:D:passive",
                "8:D:passive", "9:D:passive"),
        left=["4", "1"], fp="cs_probe:AOS_DFN-8_3x3mm_AON7410", ref="Q",
        ds="https://www.aosmd.com/res/datasheets/AON7410.pdf",
        desc="N-channel MOSFET, AOS DFN 3x3 / 3.3x3.3 EP (AON7410, AON7140, AON7262E): 1-3 source, 4 gate, 5-8 and the "
             "pad drain"),
    "TRRS_PJ320D": dict(
        pins=_p("1:SLEEVE:passive", "2:RING2:passive", "3:RING1:passive", "4:TIP:passive"), left=["4", "3", "2", "1"],
        fp="cs_probe:Jack_3.5mm_PJ-320D", ref="J", ds="https://datasheet.lcsc.com/datasheet/pdf/50aca6c1750ca25d6422baa81dc852bf.pdf",
        desc="SHOU HAN PJ-320D 3.5 mm 4-pole jack: pad A sleeve, D ring 2 (next to the mouth), C ring 1, B tip "
             "(deepest); EasyEDA numbers them 1 A, 2 D, 3 C, 4 B"),
    "TCA9517A": dict(
        pins=_p("1:VCCA:power_in", "2:SCLA:bidirectional", "3:SDAA:bidirectional", "4:GND:power_in", "5:EN:input",
                "6:SDAB:bidirectional", "7:SCLB:bidirectional", "8:VCCB:power_in"),
        left=["1", "2", "3", "4"], fp="Package_SO:MSOP-8_3x3mm_P0.65mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/tca9517a.pdf",
        desc="TCA9517ADGKR I2C repeater with enable: A side hard low (the board's bus), B side buffered low (the "
             "cable); high-Z when unpowered (SCPS245E table 5-1)"),
    "QWIIC": dict(
        pins=_p("1:GND:passive", "2:3V3:passive", "3:SDA:passive", "4:SCL:passive", "MP:MP:passive"),
        left=["1", "2", "3", "4"], fp="Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal", ref="J",
        ds="https://www.jst-mfg.com/product/pdf/eng/eSH.pdf",
        desc="Qwiic / STEMMA QT socket, JST SH 4-pin side entry SM04B-SRSS-TB: 1 GND, 2 3V3, 3 SDA, 4 SCL"),
    "SN74LVC2G125": dict(
        pins=_p("1:1OE:input", "2:1A:input", "3:2Y:tri_state", "4:GND:power_in", "5:2A:input", "6:1Y:tri_state",
                "7:2OE:input", "8:VCC:power_in"),
        left=["8", "2", "1", "5", "7", "4"], fp="Package_SO:VSSOP-8_2.3x2mm_P0.5mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/sn74lvc2g125.pdf",
        desc="SN74LVC2G125DCUR dual buffer, 3-state, OE active low; inputs take 5.5 V, Ioff (high-Z unpowered) "
             "(DS Pin Functions: 1 1OE, 2 1A, 3 2Y, 4 GND, 5 2A, 6 1Y, 7 2OE, 8 VCC)"),
    "LEPTON8": dict(
        pins=_p("1:GND:passive", "2:3V3:passive", "3:SDA:passive", "4:SCL:passive", "5:GND:passive", "6:SCK:passive",
                "7:MISO:passive", "8:CS:passive", "MP:MP:passive"),
        left=["1", "2", "3", "4", "5", "6", "7", "8"],
        fp="Connector_JST:JST_SH_SM08B-SRSS-TB_1x08-1MP_P1.00mm_Horizontal", ref="J",
        ds="https://www.jst-mfg.com/product/pdf/eng/eSH.pdf",
        desc="FLIR Lepton port, JST SH 8-pin side entry SM08B-SRSS-TB: 1 GND, 2 3V3, 3 SDA, 4 SCL (pins 1-4 as "
             "Qwiic), 5 GND, 6 SCK, 7 MISO, 8 CS. To the Lepton Breakout Board v2 header J2: 1, 2, 5, 8, 19, 7, 12, 10"),

    # ---------------------------------------------------------------------------------------------- HotRod swap 2026-10-26
    "BQ25619": dict(
        # BQ25619 DS SLUSDF8F table 5-1 (RTW, WQFN-24 4 x 4 mm); pin 25 is the exposed pad (GND, thermal)
        pins=_p("1:VAC:input", "2:PSEL:input", "3:PMID_GOOD:open_collector", "4:STAT:open_collector", "5:SCL:input",
                "6:SDA:bidirectional", "7:INT:open_collector", "8:NC:no_connect", "9:CE:input", "10:BATSNS:input",
                "11:TS:input", "12:QON:input", "13:BAT:passive", "14:BAT:passive", "15:SYS:power_out",
                "16:SYS:passive", "17:GND:power_in", "18:GND:power_in", "19:SW:passive", "20:SW:passive",
                "21:BTST:passive", "22:REGN:power_out", "23:PMID:passive", "24:VBUS:power_in", "25:EP:passive"),
        left=["24", "1", "23", "2", "9", "12", "11", "5", "6"],
        fp="Package_DFN_QFN:Texas_RTW_WQFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/bq25619.pdf",
        desc="BQ25619RTWR 1S 1.5 A NVDC charger, I2C 0x6A, WQFN-24 4 x 4 mm (land: TI 4211120-3/D = KiCad Texas_RTW)"),
    "TPS63020": dict(
        # TPS63020 DS SLVS916I section 5 (DSJ, VSON-14 3 x 4 mm); pin 15 is the exposed pad, PGND
        pins=_p("1:VINA:power_in", "2:GND:power_in", "3:FB:input", "4:VOUT:power_out", "5:VOUT:passive",
                "6:L2:passive", "7:L2:passive", "8:L1:passive", "9:L1:passive", "10:VIN:power_in", "11:VIN:power_in",
                "12:EN:input", "13:PS/SYNC:input", "14:PG:open_collector", "15:PGND:power_in"),
        left=["10", "11", "1", "12", "13", "8", "9", "2"],
        fp="Package_DFN_QFN:DFN-14-1EP_3x4mm_P0.5mm_EP1.7x3.3mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/tps63020.pdf",
        desc="TPS63020DSJR 4 A switch buck-boost, VSON-14 3 x 4 mm (KiCad's stock DFN-14 3 x 4 land, every board)"),
    "LM74502": dict(
        # copied from cs_ptz (hardware/ptz/scripts/symbols_cs_ptz.py, its U1) so the
        # library keeps one LM74502: LM74502DDFR, datasheet SNOSDE5A Table 5-1 p3 (SOT-23-THIN DDF, 8 pins). The
        # table's "N.C" is NC here, as in cs_ptz; VCAP and SRC are passive (VCAP holds a capacitor, SRC only senses)
        pins=_p("1:EN/UVLO:input", "2:GND:power_in", "3:NC:no_connect", "4:VCAP:passive", "5:VS:power_in",
                "6:GATE:output", "7:OV:input", "8:SRC:passive"),
        left=["5", "1", "7", "8"], fp="Package_TO_SOT_SMD:TSOT-23-8", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/lm74502.pdf",
        desc="LM74502 reverse polarity + over-voltage controller for back-to-back N-FETs (common source)"),
    # ---- added with the review's corrections (2026-11-13)
    "TCA6408A": dict(
        # TCA6408A DS SCPS192E section 5 (PW, TSSOP-16): the TCA9534's land and port pins, with VCCI on pin 1 and
        # RESET on pin 3 where the TCA9534 has A0 and A2
        pins=_p("1:VCCI:power_in", "2:ADDR:input", "3:RESET:input", "4:P0:bidirectional", "5:P1:bidirectional",
                "6:P2:bidirectional", "7:P3:bidirectional", "8:GND:power_in", "9:P4:bidirectional",
                "10:P5:bidirectional", "11:P6:bidirectional", "12:P7:bidirectional", "13:INT:open_collector",
                "14:SCL:input", "15:SDA:bidirectional", "16:VCCP:power_in"),
        left=["16", "1", "2", "3", "14", "15", "13"], fp="Package_SO:TSSOP-16_4.4x5mm_P0.65mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/tca6408a.pdf",
        desc="TCA6408APWR 8-bit I2C I/O expander with RESET, 0x20 / 0x21 (DS section 5)"),
    "TCA9546A": dict(
        # TCA9546A DS SCPS205B section 5 (PW, TSSOP-16)
        pins=_p("1:A0:input", "2:A1:input", "3:RESET:input", "4:SD0:bidirectional", "5:SC0:bidirectional",
                "6:SD1:bidirectional", "7:SC1:bidirectional", "8:GND:power_in", "9:SD2:bidirectional",
                "10:SC2:bidirectional", "11:SD3:bidirectional", "12:SC3:bidirectional", "13:A2:input",
                "14:SCL:bidirectional", "15:SDA:bidirectional", "16:VCC:power_in"),
        left=["16", "1", "2", "13", "3", "14", "15"], fp="Package_SO:TSSOP-16_4.4x5mm_P0.65mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/tca9546a.pdf",
        desc="TCA9546APWR 4-channel I2C switch with RESET, 0x70-0x77 (DS section 5)"),
    "STWD100": dict(
        # STWD100 DS DocID014134 Rev 8, figure 2 and table 1 (SOT23-5, WY)
        pins=_p("1:WDO:open_collector", "2:GND:power_in", "3:EN:input", "4:WDI:input", "5:VCC:power_in"),
        left=["5", "3", "4"], fp="Package_TO_SOT_SMD:SOT-23-5", ref="U",
        ds="https://www.st.com/resource/en/datasheet/stwd100.pdf",
        desc="STWD100NYWY3F watchdog timer, open-drain output, 1.6 s, SOT23-5"),
    "OPA2328": dict(
        # OPA2328 DS SBOS957G section 4 (DGK, VSSOP-8): the standard dual op-amp pinout, as the TLV9062
        pins=_p("1:OUT1:output", "2:IN1-:input", "3:IN1+:input", "4:V-:power_in", "5:IN2+:input", "6:IN2-:input",
                "7:OUT2:output", "8:V+:power_in"),
        left=["8", "3", "2", "5", "6"], fp="Package_SO:VSSOP-8_3x3mm_P0.65mm", ref="U",
        ds="https://www.ti.com/lit/ds/symlink/opa2328.pdf",
        desc="OPA2328DGKR dual zero-crossover RRIO op amp, 40 MHz, 1 pA bias"),
    "LM4040_DBZ": dict(
        # LM4040 DS section 5 (DBZ, SOT-23): 1 cathode, 2 anode; pin 3 is the die's substrate and "must be connected
        # to ANODE or left open"
        pins=_p("1:K:passive", "2:A:passive", "3:SUB:passive"), left=["1"],
        fp="Package_TO_SOT_SMD:SOT-23", ref="D",
        ds="https://www.ti.com/lit/ds/symlink/lm4040.pdf",
        desc="LM4040 shunt voltage reference, SOT-23 (DBZ)"),
}
