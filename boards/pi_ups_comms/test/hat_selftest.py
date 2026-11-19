#!/usr/bin/env python3
"""mother_hat bring-up self-test for a Raspberry Pi 5 (Raspberry Pi OS / Debian 13). Standard library only.

Run on the Pi with the HAT fitted:   python3 hat_selftest.py [--safe] [--leds gauge|rainbow|off] [--json] [--no-reset]
                                                     [--no-low-power] [--sleep 60]
  --safe   read-only: no reset pulses, no LED data, no I2C register writes (use it on a bare Pi or before first power-up checks)
  --json   machine-readable result on stdout (human-readable lines go to stderr)

It is READ-ONLY with respect to the boat: it never touches a load, never enables anything that switches power outside the
HAT. Outside --safe it only writes: (a) the INA226 CONFIG register (16 averages, 1.1 ms conversions), (b) the LED chain on
SPI0 MOSI and (c) the two module reset lines (a 20 ms low pulse, then
released to input; --no-reset skips it). Pin/address expectations come from hat_spec.py, which `verify_spec.py` checks against
the schematic and the routed PCB.

It ends with a low-power window (skip with --no-low-power): AS3935 powered down, INA226 in power-down mode,
SAM-M10Q in software standby (UBX-RXM-PMREQ on UART4), LEDs dark; prints "starting low power test", stays silent for --sleep
seconds, then restores each part (AS3935 RCO recalibrated, GNSS woken by UART bytes) and reports.

Pi configuration (see hat_config.txt): dtparam=i2c_arm=on, dtparam=spi=on, dtoverlay=uart0-pi5,ctsrts, dtoverlay=uart2-pi5,
dtoverlay=uart4-pi5, gpio=6,23,25=ip,pd, gpio=26,27=ip,pn, gpio=22,24=ip,pn. To probe the ID EEPROM directly, first create the HAT+ spec's bit-banged bus 9:
sudo dtoverlay i2c-gpio i2c_gpio_sda=0 i2c_gpio_scl=1 bus=9 (not dtparam=i2c_vc).
"""
import argparse
import ctypes
import errno
import fcntl
import json
import os
import re
import struct
import subprocess
import sys
import termios
import time

try:
    import hat_spec as S
except ImportError:                       # allow running from a different directory
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import hat_spec as S

I2C_SLAVE, I2C_RDWR, I2C_M_RD = 0x0703, 0x0707, 0x0001
SAFE = False          # --safe: never drive GPIO, never write SPI, never write I2C registers (run on a bare Pi)
PASS, FAIL, WARN, SKIP, INFO = "PASS", "FAIL", "WARN", "SKIP", "INFO"
results = []
OUT = sys.stdout      # --json sends the human-readable lines to stderr
CONFIG_HINT = "see test/hat_config.txt"


def record(name, status, msg=""):
    results.append((name, status, msg))
    print(f"[{status:4}] {name}" + (f" - {msg}" if msg else ""), file=OUT)


# ------------------------------------------------------------------ low-level primitives (sim_selftest.py replaces only these)
def _dev_exists(path):
    return os.path.exists(path)


def _open_dev(path, flags):
    return os.open(path, flags)


def _run(cmd):
    """Run a command -> (returncode, stdout, stderr); (None, '', reason) when the tool is missing."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True)
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except FileNotFoundError as e:
        return None, "", str(e)


class _Msg(ctypes.Structure):          # struct i2c_msg
    _fields_ = [("addr", ctypes.c_uint16), ("flags", ctypes.c_uint16), ("len", ctypes.c_uint16), ("buf", ctypes.c_void_p)]


class _RdWr(ctypes.Structure):         # struct i2c_rdwr_ioctl_data
    _fields_ = [("msgs", ctypes.POINTER(_Msg)), ("nmsgs", ctypes.c_uint32)]


def _i2c_xfer(fd, addr, wbytes, rlen):
    """One I2C transaction: write wbytes then (repeated START) read rlen bytes. Raises OSError on NACK/bus errors."""
    wbuf = ctypes.create_string_buffer(bytes(wbytes), max(1, len(wbytes)))
    rbuf = ctypes.create_string_buffer(max(1, rlen))
    msgs = []
    if wbytes:
        msgs.append(_Msg(addr, 0, len(wbytes), ctypes.cast(wbuf, ctypes.c_void_p)))
    if rlen:
        msgs.append(_Msg(addr, I2C_M_RD, rlen, ctypes.cast(rbuf, ctypes.c_void_p)))
    arr = (_Msg * len(msgs))(*msgs)
    data = _RdWr(arr, len(msgs))
    fcntl.ioctl(fd, I2C_RDWR, data)
    return rbuf.raw[:rlen]


# ------------------------------------------------------------------ tiny I2C (no smbus dependency)
class I2C:
    """with I2C(bus, addr) as d: d.read(reg, n) / d.write(reg, data). Reads use a repeated START (datasheet sequence)."""

    def __init__(self, bus, addr):
        self.addr = addr
        self.fd = _open_dev(f"/dev/i2c-{bus}", os.O_RDWR)
        try:
            fcntl.ioctl(self.fd, I2C_SLAVE, addr)
        except OSError:
            os.close(self.fd)
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def read(self, reg, n=1):
        return _i2c_xfer(self.fd, self.addr, [reg], n)

    def write(self, reg, data):
        if SAFE:
            return                      # read-only run
        _i2c_xfer(self.fd, self.addr, [reg] + list(data), 0)


def bus_present(bus):
    return _dev_exists(f"/dev/i2c-{bus}")


PERM_HINT = "permission denied on the I2C device: run with sudo or add the user to group i2c"


def i2c_present(bus, addr):
    """True = ACK, False = no ACK, None = bus device missing, 'busy' = a kernel driver owns the address,
    'perm' = no permission to open the bus (not a hardware fault)."""
    if not bus_present(bus):
        return None
    try:
        with I2C(bus, addr) as d:
            _i2c_xfer(d.fd, addr, [], 1)
            return True
    except FileNotFoundError:
        return None
    except PermissionError:
        return "perm"
    except OSError as e:
        if e.errno in (errno.EACCES, errno.EPERM):
            return "perm"
        if e.errno == errno.EBUSY:
            return "busy"
        return False


# ------------------------------------------------------------------ GPIO through the stock `pinctrl` tool (Pi 5, no libs)
_PIN_RE = re.compile(r"^\s*(\d+):\s+(\S+)\s+(\S+)?\s*\|\s*(hi|lo|--)")


def gpio_state(bcm):
    """-> dict(level=1/0/None, func='ip'|'op'|'no'|'a0'.., pull, raw, ok). level None = unreadable (pin not configured)."""
    rc, out, err = _run(["pinctrl", "get", str(bcm)])
    if rc is None:
        return dict(level=None, func=None, pull=None, raw=f"pinctrl missing: {err}", ok=False)
    m = _PIN_RE.search(out)
    if rc != 0 or not m:
        return dict(level=None, func=None, pull=None, raw=out or err, ok=False)
    lev = {"hi": 1, "lo": 0}.get(m.group(4))
    return dict(level=lev, func=m.group(2), pull=m.group(3), raw=out, ok=True)


def gpio_level(bcm):
    s = gpio_state(bcm)
    return s["level"], s["raw"]


def unconfigured_hint(bcm):
    pull = "pn" if bcm in (26, 27) else "pd"
    return f"GPIO{bcm} is not configured as an input (function 'none', level '--'): add gpio={bcm}=ip,{pull} to config.txt ({CONFIG_HINT})"


# ------------------------------------------------------------------ individual checks
def check_eeprom():
    p = "/proc/device-tree/hat"
    if os.path.isdir(p):
        try:
            vendor = open(os.path.join(p, "vendor"), "rb").read().rstrip(b"\0").decode(errors="replace")
            product = open(os.path.join(p, "product"), "rb").read().rstrip(b"\0").decode(errors="replace")
            record("HAT ID EEPROM (firmware)", PASS, f"vendor='{vendor}' product='{product}'")
        except OSError as e:
            record("HAT ID EEPROM (firmware)", WARN, f"/proc/device-tree/hat unreadable: {e}")
    else:
        record("HAT ID EEPROM (firmware)", WARN, "no /proc/device-tree/hat - EEPROM blank or not yet flashed (eepflash)")
    bus, addr = S.I2C["hat_eeprom"]
    r = i2c_present(bus, addr)
    if r is None:
        record(f"ID EEPROM 0x50 on i2c-{bus}", SKIP, f"/dev/i2c-{bus} missing: sudo dtoverlay i2c-gpio i2c_gpio_sda=0 "
               f"i2c_gpio_scl=1 bus={bus} to probe the EEPROM directly")
    elif r == "busy":
        record(f"ID EEPROM 0x50 on i2c-{bus}", WARN, "address claimed by a kernel driver (EBUSY)")
    elif r == "perm":
        record(f"ID EEPROM 0x50 on i2c-{bus}", SKIP, PERM_HINT)
    else:
        record(f"ID EEPROM 0x50 on i2c-{bus}", PASS if r else FAIL, "" if r else "no ACK - check GPIO0/1, U8, 3.9k pull-ups")


def charger_note():
    # rev B: the BQ24133 charger is standalone (resistor settings, no I2C), so the Pi cannot read it. Its STAT LED (D2) shows
    # the state; the INA226 below reads the pack volts and amps.
    record("BQ24133 charger", INFO, "standalone, no I2C: STAT LED D2 on = charging, off = done or no adapter, 0.5 Hz blink = fault")


def check_ina226():
    bus, addr = S.I2C["ina226"]
    try:
        with I2C(bus, addr) as d:
            man = int.from_bytes(d.read(0xFE, 2), "big")
            die = int.from_bytes(d.read(0xFF, 2), "big")
            ok = man == 0x5449 and die in (0x2260, 0x2261)
            if not SAFE:
                d.write(0x00, [0x45, 0x27])          # 16 averages, 1.1 ms bus + shunt conversions, continuous
                time.sleep(0.05)                     # 16 x (1.1 + 1.1) ms = 35 ms per result
            vbus = int.from_bytes(d.read(0x02, 2), "big") * 1.25e-3
            shunt_raw = int.from_bytes(d.read(0x01, 2), "big", signed=True)
            record("INA226", PASS if ok else FAIL, f"mfr 0x{man:04X} die 0x{die:04X}; bus {vbus:.2f} V, shunt {shunt_raw * 2.5e-3:.3f} mV "
                                                    f"(= {shunt_raw * 2.5e-6 / 5e-3:.2f} A at 5 mOhm, + = charging the pack)")
            if ok and vbus and vbus < 6.2:
                record("pack voltage", WARN, f"{vbus:.2f} V: below the 6.2 V shutdown level for a 2S pack (the buck nears 500 kHz below ~5.5 V)")
            return round(vbus * 1000) if ok else None      # pack mV for the LED gauge (VBUS is tied to IN-, the pack side)
    except FileNotFoundError:
        record("INA226", SKIP, f"/dev/i2c-{bus} missing")
    except PermissionError:
        record("INA226", SKIP, PERM_HINT)
    except OSError as e:
        record("INA226", FAIL, f"0x{addr:02X}: {e}")


def check_as3935():
    bus, addr = S.I2C["as3935"]
    try:
        with I2C(bus, addr) as d:
            r0 = d.read(0x00)[0]
    except FileNotFoundError:
        return record("AS3935", SKIP, f"/dev/i2c-{bus} missing")
    except PermissionError:
        return record("AS3935", SKIP, PERM_HINT)
    except OSError as e:
        return record("AS3935", FAIL, f"0x{addr:02X}: {e}")
    lv = gpio_level(6)[0]
    record("AS3935", PASS if r0 == 0x24 else WARN, f"reg0 = 0x{r0:02X} (reset value 0x24); IRQ line GPIO6 = {'unreadable' if lv is None else lv}")


def check_sam():
    bus, addr = S.I2C["sam_m10q"]
    r = i2c_present(bus, addr)
    if r is None:
        record("SAM-M10Q DDC 0x42", SKIP, f"/dev/i2c-{bus} missing")
    elif r == "busy":
        record("SAM-M10Q DDC 0x42", WARN, "address claimed by a kernel driver (EBUSY)")
    elif r == "perm":
        record("SAM-M10Q DDC 0x42", SKIP, PERM_HINT)
    else:
        record("SAM-M10Q DDC 0x42", PASS if r else FAIL, "" if r else "no ACK (needs power on 3V3_H; module may need seconds to boot)")


def read_tty(dev, baud=9600, seconds=2.5):
    """-> (bytes, '') or (None, reason)."""
    return tty_io(dev, baud, b"", seconds)


def tty_io(dev, baud=9600, write=b"", seconds=2.5):
    """Send `write` (if any), then read for `seconds`. -> (bytes, '') or (None, reason)."""
    try:
        fd = _open_dev(dev, (os.O_RDWR if write else os.O_RDONLY) | getattr(os, "O_NOCTTY", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError as e:
        return None, f"{os.strerror(e.errno) if e.errno else e}"
    try:
        attrs = termios.tcgetattr(fd)
        attrs[0] = attrs[1] = attrs[3] = 0
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[4] = attrs[5] = getattr(termios, f"B{baud}")
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        if write:
            os.write(fd, write)
            getattr(termios, "tcdrain", lambda f: None)(fd)
            time.sleep(len(write) * 10 / baud)
        buf, end = b"", time.time() + seconds
        while time.time() < end:
            try:
                buf += os.read(fd, 512)
            except BlockingIOError:
                time.sleep(0.05)
        return buf, ""
    except (OSError, termios.error) as e:
        return None, str(e)
    finally:
        os.close(fd)


def check_pps(seconds=2.5):
    s = gpio_state(26)
    if s["level"] is None:
        return record("GNSS PPS GPIO26", SKIP, unconfigured_hint(26) if s["ok"] else s["raw"])
    last, edges, end = s["level"], 0, time.time() + seconds
    while time.time() < end:
        lv = gpio_level(26)[0]
        if lv is not None and lv != last:
            edges += 1
            last = lv
        time.sleep(0.02)
    record("GNSS PPS GPIO26", PASS if edges else WARN,
           f"{edges} edges in {seconds:.1f} s" + ("" if edges else " (pulses only with a GNSS fix; readable, so the line is configured)"))


NMEA_RE = re.compile(rb"\$G[NPLAB][A-Z]{3},")


def check_gnss_uart():
    if not _dev_exists("/dev/ttyAMA4"):
        record("GNSS UART4", SKIP, f"/dev/ttyAMA4 missing: add dtoverlay=uart4-pi5 ({CONFIG_HINT})")
    else:
        buf, err = read_tty("/dev/ttyAMA4", 9600)
        if buf is None:
            record("GNSS UART4", FAIL, f"/dev/ttyAMA4: {err} (permission? user must be in 'dialout')")
        else:
            m = NMEA_RE.search(buf)
            record("GNSS UART4 NMEA", PASS if m else FAIL, f"{len(buf)} bytes, first sentence {m.group(0).decode()}"
                   if m else "silent: check U12 power, GPIO12/13 wiring, baud (default 9600)")
    check_pps()


def check_uart_present():
    for tty, name, ov in (("/dev/ttyAMA0", "UART0 (BL5340PA)", "uart0-pi5,ctsrts"), ("/dev/ttyAMA2", "UART2 (ME25LS03)", "uart2-pi5")):
        ok = _dev_exists(tty)
        record(f"{name} device", PASS if ok else SKIP, "" if ok else f"{tty} missing: add dtoverlay={ov} ({CONFIG_HINT})")
    record("BL5340PA / ME25LS03 firmware", SKIP, "no application on the modules yet; UART loopback needs their firmware")


def check_irq_lines():
    s = gpio_state(27)
    if s["level"] is None:
        record("PWR_IRQ GPIO27 idles high", SKIP, unconfigured_hint(27) if s["ok"] else s["raw"])
    else:
        record("PWR_IRQ GPIO27 idles high", PASS if s["level"] == 1 else WARN,
               s["raw"] + ("" if s["level"] == 1 else " - INT/ALERT asserted or 10k pull-up missing"))
    for bcm in (6, 23, 25):
        s = gpio_state(bcm)
        name = f"IRQ GPIO{bcm} ({S.GPIO[bcm][0]}) readable"
        if s["level"] is None:
            record(name, SKIP, unconfigured_hint(bcm) if s["ok"] else s["raw"])
        else:
            record(name, PASS, s["raw"])


def pulse_reset(bcm, name):
    """Open-drain style: drive low 20 ms then release to input (1k series R on the HAT, 10k pull-up to the module rail)."""
    rc1, _, e1 = _run(["pinctrl", "set", str(bcm), "op", "dl"])
    time.sleep(0.02)
    rc2, _, e2 = _run(["pinctrl", "set", str(bcm), "ip", "pn"])
    time.sleep(0.05)
    if rc1 == 0 and rc2 == 0:
        lv = gpio_level(bcm)[0]
        record(f"{name} reset pulse GPIO{bcm}", PASS if lv in (1, None) else WARN,
               "released to input" + ("" if lv in (1, None) else " but the line reads low (pull-up missing or module holding it)"))
    else:
        record(f"{name} reset pulse GPIO{bcm}", FAIL, f"pinctrl failed: {e1 or e2 or 'rc ' + str(rc1) + '/' + str(rc2)}")


def spi_led_write(colors):
    """WS2812/SK6812 protocol over SPI0 MOSI at 6.4 MHz (8 SPI bits per LED bit). colors: list of (g, r, b).
    '0' = 0b11000000 (0.31 us high), '1' = 0b11111000 (0.78 us high): inside the XL-2020RGBC-SK6812B T0H/T1H windows.
    Reset: datasheet table >= 80 us, timing figure > 100 us; 128 zero bytes = 160 us at 6.4 MHz. 10 leading zero bytes make
    sure the line starts low."""
    bits = bytearray(10)
    for g, r, b in colors:
        for byte in (g, r, b):
            for i in range(7, -1, -1):
                bits.append(0b11111000 if byte >> i & 1 else 0b11000000)
    bits += bytes(128)
    fd = _open_dev("/dev/spidev0.0", os.O_RDWR)
    try:
        SPI_IOC_WR_MAX_SPEED_HZ, SPI_IOC_WR_MODE = 0x40046B04, 0x40016B01
        fcntl.ioctl(fd, SPI_IOC_WR_MODE, struct.pack("B", 0))
        fcntl.ioctl(fd, SPI_IOC_WR_MAX_SPEED_HZ, struct.pack("I", 6_400_000))
        os.write(fd, bytes(bits))
    finally:
        os.close(fd)


def check_leds(mode, vbat_mv):
    if SAFE:
        return record("LED chain", SKIP, "--safe: no SPI writes")
    if mode == "off":
        return record("LED chain", SKIP, "--leds off")
    if not _dev_exists("/dev/spidev0.0"):
        return record("LED chain", SKIP, f"/dev/spidev0.0 missing: add dtparam=spi=on ({CONFIG_HINT})")
    try:
        n = 8
        if mode == "gauge" and vbat_mv:
            soc = max(0.0, min(1.0, (vbat_mv - 6000) / (8400 - 6000)))          # crude 2S Li-ion linear gauge
            lit = round(soc * n)
            green, red = (30, 0, 0), (0, 30, 0)             # (g, r, b) order for the WS2812 protocol
            cols = [(green if soc > 0.3 else red) if i < lit else (0, 0, 0) for i in range(n)]
            desc = f"battery gauge {soc * 100:.0f}% ({lit}/8)"
        else:
            cols = [(10 * (i % 3 == 0), 10 * (i % 3 == 1), 10 * (i % 3 == 2)) for i in range(n)]
            desc = "colour test pattern"
        spi_led_write(cols)
        record("LED chain (SPI0 MOSI -> SN74AHCT1G125 -> 8x SK6812)", PASS, f"sent {desc}; confirm visually")
    except OSError as e:
        record("LED chain", FAIL, str(e))


def check_unused_gpio():
    for bcm in S.UNUSED_BCM:
        record(f"GPIO{bcm} reserved (SPI0), unconnected", INFO, "not tested")
    for bcm in getattr(S, "SPARE_BCM", ()):
        record(f"GPIO{bcm} spare -> bench test pad ({S.GPIO[bcm][2]})", INFO, "not tested (external wiring)")


# ------------------------------------------------------------------ low-power phase (last; not in --safe, skip with --no-low-power)
LP_MSG = "starting low power test"


def ubx_pmreq(duration_ms, wake=0x08):
    """UBX-RXM-PMREQ (class 0x02, id 0x41), 16-byte version 0: software standby until a wake-up source fires
    (wakeupSources bit 3 = UART RX; EXTINT only reaches a test pad on this HAT) or duration_ms elapses, so the receiver
    wakes by itself even if this script dies. flags = backup (bit 1) + force (bit 2): the SAM-M10Q integration manual
    requires force for software standby (VCC still up). Payload: version, 3 reserved, duration, flags, wakeupSources."""
    payload = struct.pack("<B3xIII", 0, duration_ms, 0x06, wake)
    body = bytes([0x02, 0x41]) + struct.pack("<H", len(payload)) + payload
    ck_a = ck_b = 0
    for b in body:
        ck_a = (ck_a + b) & 0xFF
        ck_b = (ck_b + ck_a) & 0xFF
    return b"\xb5\x62" + body + bytes([ck_a, ck_b])


def _lp_as3935():
    bus, addr = S.I2C["as3935"]
    with I2C(bus, addr) as d:
        r0 = d.read(0x00)[0]
        d.write(0x00, [r0 | 0x01])                              # PWD
        ok = d.read(0x00)[0] & 0x01 == 1

    def undo():
        with I2C(bus, addr) as d:
            d.write(0x00, [r0])
            if r0 & 0x01:
                return True, f"reg0 restored to 0x{r0:02X} (it was already powered down)"
            # datasheet: after power-down the TRCO needs recalibrating: CALIB_RCO, DISP_SRCO = 1, 2 ms, DISP_SRCO = 0
            d.write(0x3D, [0x96])
            r8 = d.read(0x08)[0]
            d.write(0x08, [r8 | 0x40])
            time.sleep(0.002)
            d.write(0x08, [r8 & 0xBF])
            trco, srco = d.read(0x3A)[0], d.read(0x3B)[0]
            ok = d.read(0x00)[0] == r0 and trco & 0xC0 == 0x80 and srco & 0xC0 == 0x80
            return ok, f"listening again; RCO calibration TRCO 0x{trco:02X} SRCO 0x{srco:02X} (want bit 7 done, bit 6 clear)"
    return ok, "power-down (typ 1 uA; 60 uA listening)" if ok else "PWD bit did not stick", undo


def _lp_ina226():
    bus, addr = S.I2C["ina226"]
    with I2C(bus, addr) as d:
        cfg = int.from_bytes(d.read(0x00, 2), "big")
        d.write(0x00, list((cfg & ~0x0007).to_bytes(2, "big")))  # MODE = 000: power-down
        mode = int.from_bytes(d.read(0x00, 2), "big") & 0x0007

    def undo():
        with I2C(bus, addr) as d:
            d.write(0x00, list(cfg.to_bytes(2, "big")))
            back = int.from_bytes(d.read(0x00, 2), "big")
        return back == cfg, f"CONFIG restored to 0x{cfg:04X}" + ("" if back == cfg else f", reads 0x{back:04X}")
    return mode == 0, "power-down mode (typ 0.5 uA; 330 uA converting)" if mode == 0 else f"MODE reads {mode}", undo


def _gnss_wake():
    for attempt in range(2):                                    # the first byte only wakes it, so allow one retry
        buf, err = tty_io("/dev/ttyAMA4", 9600, b"\xff" * 8, 3.0)
        if buf is None:
            return False, f"/dev/ttyAMA4: {err}"
        if NMEA_RE.search(buf):
            return True, "NMEA back after UART RX wake bytes" + (" (second try)" if attempt else "")
    return False, "still silent - it wakes by itself 30 s after the window"


def low_power_phase(seconds):
    """Every HAT part with a low-power state goes into it, then `seconds` with nothing printed, then all is restored.
    The Pi 5 keeps running, so this board cannot get near the 1 mA NAV54 target: the window shows what the HAT parts
    add on top of the Pi idling. Radios: no firmware on them yet, so no sleep command exists; they are left alone."""
    record("LP note", INFO, "the Pi 5 keeps running (2-3 W idle) and the 8 SK6812s idle at ~1 mA each even when dark; "
           "compare the Otii trace in the window with the seconds before it")
    undos = []

    def step(name, fn):
        try:
            ok, msg, undo = fn()
        except FileNotFoundError:
            return record(f"LP {name}", SKIP, "/dev/i2c-1 missing")
        except PermissionError:
            return record(f"LP {name}", SKIP, PERM_HINT)
        except OSError as e:
            return record(f"LP {name}", FAIL, str(e))
        record(f"LP {name}", PASS if ok else FAIL, msg)
        undos.append((name, undo))

    step("AS3935", _lp_as3935)
    step("INA226", _lp_ina226)
    if not _dev_exists("/dev/ttyAMA4"):
        record("LP SAM-M10Q standby", SKIP, f"/dev/ttyAMA4 missing: add dtoverlay=uart4-pi5 ({CONFIG_HINT})")
    else:
        buf, err = tty_io("/dev/ttyAMA4", 9600, ubx_pmreq((seconds + 30) * 1000), 0.5)
        if buf is not None:
            buf, err = read_tty("/dev/ttyAMA4", 9600, 1.5)
        if buf is None:
            record("LP SAM-M10Q standby", FAIL, f"/dev/ttyAMA4: {err}")
        else:
            quiet = not NMEA_RE.search(buf)
            record("LP SAM-M10Q standby", PASS if quiet else FAIL, "NMEA stopped after UBX-RXM-PMREQ (V_IO ~46 uA)"
                   if quiet else "still sending NMEA after UBX-RXM-PMREQ")
            undos.append(("SAM-M10Q wake", _gnss_wake))
    if not _dev_exists("/dev/spidev0.0"):
        record("LP LED chain", SKIP, f"/dev/spidev0.0 missing: add dtparam=spi=on ({CONFIG_HINT})")
    else:
        try:
            spi_led_write([(0, 0, 0)] * 8)
            record("LP LED chain", PASS, "all 8 dark (they stay dark after the test)")
        except OSError as e:
            record("LP LED chain", FAIL, str(e))
    record("LP BL5340PA / ME25LS03", INFO, "no firmware yet, so no sleep command: left running, reset lines released")

    print(f"\n{LP_MSG}", file=OUT, flush=True)
    time.sleep(seconds)                                         # silent: no output until the window ends
    print(f"low power test finished ({seconds} s)\n", file=OUT, flush=True)

    for name, undo in reversed(undos):
        try:
            ok, msg = undo()
        except OSError as e:
            ok, msg = False, str(e)
        record(f"LP {name}" + ("" if name.endswith("wake") else " restore"), PASS if ok else FAIL, msg)


def main(argv=None):
    global SAFE, OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--leds", choices=["gauge", "rainbow", "off"], default="gauge")
    ap.add_argument("--json", action="store_true", help="JSON result on stdout, human-readable lines on stderr")
    ap.add_argument("--no-reset", action="store_true")
    ap.add_argument("--safe", action="store_true", help="read-only: no reset pulses, no LED data, no I2C register writes")
    ap.add_argument("--no-low-power", action="store_true", help="skip the final low-power window")
    ap.add_argument("--sleep", type=int, default=60, help="length of the low-power window in seconds (default 60)")
    a = ap.parse_args(argv)
    results.clear()
    SAFE = a.safe
    OUT = sys.stderr if a.json else sys.stdout
    print("mother_hat self-test - advisory hardware only, nothing here switches a boat load" + (" (--safe: read-only)" if SAFE else "") + "\n", file=OUT)
    check_eeprom()
    vbat = None
    if not bus_present(1):
        record("I2C1 (GPIO2/3)", SKIP, f"/dev/i2c-1 missing: add dtparam=i2c_arm=on ({CONFIG_HINT}); INA226, AS3935 and SAM-M10Q not checked")
    else:
        charger_note()
        vbat = check_ina226()
        check_as3935()
        check_sam()
    check_gnss_uart()
    check_uart_present()
    check_irq_lines()
    if SAFE or a.no_reset:
        for bcm, name in ((24, "ME25LS03"), (22, "BL5340PA")):
            record(f"{name} reset pulse GPIO{bcm}", SKIP, "--safe" if SAFE else "--no-reset")
    else:
        pulse_reset(24, "ME25LS03")
        pulse_reset(22, "BL5340PA")
    check_leds(a.leds, vbat)
    check_unused_gpio()
    if SAFE or a.no_low_power:
        record("low power test", SKIP, "--safe: no register writes" if SAFE else "--no-low-power")
    else:
        low_power_phase(max(0, a.sleep))
    count ={k: sum(r[1] == k for r in results) for k in (PASS, FAIL, WARN, SKIP, INFO)}
    rc = 1 if count[FAIL] else 0
    print(f"\n{count[PASS]} pass, {count[FAIL]} fail, {count[WARN]} warn, {count[SKIP]} skipped, {count[INFO]} info", file=OUT)
    if a.json:
        print(json.dumps(dict(summary=count, exit_code=rc, safe=SAFE,
                              results=[dict(name=n, status=s, msg=m) for n, s, m in results]), indent=1))
    return rc


if __name__ == "__main__":
    sys.exit(main())
