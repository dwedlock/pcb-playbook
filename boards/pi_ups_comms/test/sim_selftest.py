"""Run the real hat_selftest.py against a *virtual* Pi 5 + HAT built from the design's connectivity.

Only the lowest-level primitives of hat_selftest are replaced (device-node existence/open, one I2C transaction, `pinctrl`
command output, tty and spidev file I/O), so its real parsing, exception and PASS/FAIL/SKIP logic all run. Devices only answer,
and lines only read the right levels, if the board really wires them to the header pins the script uses.

    python sim_selftest.py                    # schematic netlist (mother_hat.net)
    kicad-python sim_selftest.py --pcb        # routed PCB pad nets

Two scenarios run every time:
  hat  - Pi configured as test/hat_config.txt says, HAT fitted: expect 0 FAIL, every I2C device answering, LED chain wired,
         both reset lines released high by their pull-ups, IRQ lines readable, and the low-power phase (run with --sleep 0)
         putting each part to sleep and bringing it back (the GNSS only sleeps if the Pi's UART4 TX reaches its RXD).
  bare - stock Pi 5 as captured on the hub Pi (only /dev/i2c-13/14 and /dev/ttyAMA10, unclaimed GPIOs in function 'none'),
         run with --safe: expect 0 FAIL (everything the Pi cannot test is SKIP, not FAIL).
Exit code 0 only if both scenarios hold.
"""
import argparse
import errno
import io
import os
import sys
import types
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
PRJ = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PRJ, "scripts"))
sys.path.insert(0, HERE)

# hat_selftest imports fcntl/termios (Linux only): stub them on Windows so the module loads
for mod in ("fcntl", "termios"):
    if mod not in sys.modules:
        try:
            __import__(mod)
        except ImportError:
            sys.modules[mod] = types.SimpleNamespace(ioctl=lambda *a, **k: 0, tcgetattr=lambda fd: [0] * 7,
                                                     tcsetattr=lambda *a, **k: None, TCSANOW=0, CS8=0, CREAD=0, CLOCAL=0,
                                                     B9600=0, B115200=0, error=OSError)

import hat_selftest as T          # noqa: E402
import hat_spec as S              # noqa: E402
import verify_spec as V           # noqa: E402
from design import ROLE           # noqa: E402

FAKE_FD0 = 10_000
I2C_WIRING = {"ina226": ("u_ina", "4", "u_ina", "5"), "as3935": ("u_as", "13", "u_as", "11"),
              "sam_m10q": ("u_gnss", "9", "u_gnss", "12"), "hat_eeprom": ("u_eep", "5", "u_eep", "6")}
BUS_PINS = {1: (3, 5), 9: (27, 28)}
# input lines -> (device role, pad) that drives them, and the idle level with the HAT fitted
INPUTS = {27: ("r_pwr_irq", "1", 1), 6: ("u_as", "10", 0), 23: ("u_bl", "60", 0), 25: ("u_me", "29", 0), 26: ("u_gnss", "7", 0)}
# reset lines: Pi-side net -> the pull-up that must reach it through the series resistor
RESETS = {22: ("r_bl_rst", "r_bl_pu"), 24: ("r_me_rst", "r_me_pu")}


class VirtualPi:
    def __init__(self, nets, hat=True):
        self.nets, self.hat = nets, hat
        self.fds, self.next_fd = {}, FAKE_FD0
        self.present, self.leds_wired, self.levels = {}, [], {}
        self.gnss_asleep = False      # UBX-RXM-PMREQ received on UART4, not yet woken by RX activity
        self.regs = {"ina226": {0xFE: b"\x54\x49", 0xFF: b"\x22\x60", 0x00: b"\x41\x27", 0x02: (6400).to_bytes(2, "big"),
                                0x01: (12).to_bytes(2, "big")},
                     "as3935": {0x00: b"\x24"}, "sam_m10q": {}, "hat_eeprom": {}}
        if hat:
            self.devs = {"/dev/i2c-9", "/dev/i2c-1", "/dev/i2c-13", "/dev/i2c-14", "/dev/spidev0.0", "/dev/ttyAMA0", "/dev/ttyAMA2",
                         "/dev/ttyAMA4", "/dev/ttyAMA10"}
            for bcm, (_, _, idle) in INPUTS.items():
                self.levels[bcm] = ("ip", "pn" if bcm in (26, 27) else "pd", self._input_level(bcm, idle))
            for bcm in RESETS:
                self.levels[bcm] = ("ip", "pd", self._reset_level(bcm))
        else:                         # stock Pi 5 as captured on the hub Pi (2026-09-29)
            self.devs = {"/dev/i2c-13", "/dev/i2c-14", "/dev/ttyAMA10"}
            for bcm in list(INPUTS) + list(RESETS):
                self.levels[bcm] = ("no", "pu" if bcm == 6 else "pd", None)

    # ---- connectivity helpers
    def net(self, role, pad):
        return self.nets.get((ROLE[role], pad))

    def wired(self, role, pad, header_pin):
        a, b = self.net(role, pad), self.net("j_pi", str(header_pin))
        return a is not None and a == b

    def _input_level(self, bcm, idle):
        role, pad, _ = INPUTS[bcm]
        return idle if self.wired(role, pad, S.BCM_TO_PIN[bcm]) else (0 if bcm == 27 else None)

    def _reset_level(self, bcm):
        series, pull = RESETS[bcm]
        pi_side = self.net("j_pi", str(S.BCM_TO_PIN[bcm]))
        ok = (pi_side is not None and pi_side == self.net(series, "1") and self.net(series, "2") == self.net(pull, "2"))
        return 1 if ok else 0

    # ---- primitives handed to hat_selftest
    def dev_exists(self, path):
        return path in self.devs

    def open_dev(self, path, flags):
        if path not in self.devs:
            raise FileNotFoundError(errno.ENOENT, "No such file or directory", path)
        fd = self.next_fd
        self.next_fd += 1
        self.fds[fd] = path
        return fd

    def device(self, fd, addr):
        path = self.fds[fd]
        bus = int(path.rsplit("-", 1)[1])
        for name, (b, a) in S.I2C.items():
            if (b, a) == (bus, addr) and self.hat:
                sda, psda, scl, pscl = I2C_WIRING[name]
                hsda, hscl = BUS_PINS[bus]
                ok = self.wired(sda, psda, hsda) and self.wired(scl, pscl, hscl)
                self.present[name] = self.present.get(name, False) or ok
                return name if ok else None
        return None

    def i2c_xfer(self, fd, addr, wbytes, rlen):
        name = self.device(fd, addr)
        if name is None:
            raise OSError(getattr(errno, "EREMOTEIO", 121), "Remote I/O error")
        regs = self.regs[name]
        if wbytes and not rlen and len(wbytes) > 1:
            regs[wbytes[0]] = bytes(wbytes[1:])
            if name == "as3935" and list(wbytes) == [0x3D, 0x96]:          # CALIB_RCO direct command: both RCs calibrate
                regs[0x3A] = regs[0x3B] = b"\x80"
            return b""
        if not wbytes:
            return b"\x00" * rlen
        v = regs.get(wbytes[0], b"\x00" * rlen)
        return (v + b"\x00" * rlen)[:rlen]

    def run(self, cmd):
        if cmd[:2] == ["pinctrl", "get"]:
            bcm = int(cmd[2])
            func, pull, lev = self.levels.get(bcm, ("no", "pd", None))
            ls = {1: "hi", 0: "lo", None: "--"}[lev]
            return 0, f"{bcm:2d}: {func:5s} {pull} | {ls} // GPIO{bcm} = {'input' if func == 'ip' else 'output' if func == 'op' else 'none'}", ""
        if cmd[:2] == ["pinctrl", "set"]:
            bcm, func = int(cmd[2]), cmd[3]
            if func == "op":
                self.levels[bcm] = ("op", "pd", 0)
            else:
                self.levels[bcm] = ("ip", cmd[4] if len(cmd) > 4 else "pn", self._reset_level(bcm) if bcm in RESETS else None)
            return 0, "", ""
        return 1, "", f"unsupported {cmd}"

    def fd_read(self, fd, n):
        if (self.fds.get(fd) == "/dev/ttyAMA4" and self.hat and not self.gnss_asleep
                and self.wired("u_gnss", "13", 33) and self.wired("u_gnss", "14", 32)):
            self.fds[fd] = "/dev/ttyAMA4:drained"
            return b"$GNGGA,000000.00,,,,,0,00,99.99,,,,,,*7A\r\n"
        raise BlockingIOError(errno.EAGAIN, "no data")

    def fd_write(self, fd, data):
        if self.fds.get(fd) == "/dev/ttyAMA4":
            if self.hat and self.wired("u_gnss", "14", 32):              # Pi TX (pin 32) reaches the module's RXD
                if bytes(data[:4]) == b"\xb5\x62\x02\x41":                 # UBX-RXM-PMREQ
                    self.gnss_asleep = True
                elif self.gnss_asleep and data:                          # any RX activity wakes it
                    self.gnss_asleep = False
            return len(data)
        if self.fds.get(fd) == "/dev/spidev0.0":
            ok = (self.wired("u_led", "2", 19) and self.net("u_led", "4") == self.net("r_led", "1")
                  and self.net("r_led", "2") == self.net("led0", "5")                  # XL-2020RGBC-SK6812B: 5 = DI1, 1 = DO
                  and all(self.net(f"led{n}", "1") == self.net(f"led{n + 1}", "5") for n in range(7)))
            self.leds_wired.append(ok)
            if not ok:
                raise OSError(errno.EIO, "LED chain not wired to SPI0 MOSI")
        return len(data)


def run_scenario(vp, argv, quiet=True):
    """Run hat_selftest.main(argv) against the virtual Pi; -> (rc, results)."""
    real = dict(close=os.close, read=os.read, write=os.write, exists=os.path.exists, isdir=os.path.isdir)
    saved = dict(_dev_exists=T._dev_exists, _open_dev=T._open_dev, _i2c_xfer=T._i2c_xfer, _run=T._run, fcntl=T.fcntl, termios=T.termios)
    T._dev_exists, T._open_dev, T._i2c_xfer, T._run = vp.dev_exists, vp.open_dev, vp.i2c_xfer, vp.run
    T.fcntl = types.SimpleNamespace(ioctl=lambda *a, **k: 0)
    T.termios = types.SimpleNamespace(tcgetattr=lambda fd: [0] * 7, tcsetattr=lambda *a, **k: None, TCSANOW=0, CS8=0, CREAD=0,
                                      CLOCAL=0, B9600=0, B115200=0, error=OSError)
    os.close = lambda fd: None if fd >= FAKE_FD0 else real["close"](fd)
    os.read = lambda fd, n: vp.fd_read(fd, n) if fd >= FAKE_FD0 else real["read"](fd, n)
    os.write = lambda fd, d: vp.fd_write(fd, d) if fd >= FAKE_FD0 else real["write"](fd, d)
    os.path.isdir = lambda p: False if str(p).startswith("/proc/device-tree") else real["isdir"](p)
    buf = io.StringIO()
    try:
        if quiet:
            with redirect_stdout(buf):
                rc = T.main(argv)
        else:
            rc = T.main(argv)
    finally:
        os.close, os.read, os.write, os.path.isdir = real["close"], real["read"], real["write"], real["isdir"]
        for k, v in saved.items():
            setattr(T, k, v)
    return rc, list(T.results), buf.getvalue()


def load_nets(pcb=False, file=None):
    return V.nets_from_pcb(file or os.path.join(PRJ, "mother_hat.kicad_pcb")) if pcb else \
        V.nets_from_netlist(file or os.path.join(PRJ, "mother_hat.net"))


def check_hat(nets, verbose=True):
    vp = VirtualPi(nets, hat=True)
    rc, res, out = run_scenario(vp, ["--leds", "gauge", "--sleep", "0"], quiet=not verbose)
    fails = [r for r in res if r[1] == T.FAIL]
    missing = [n for n in S.I2C if not vp.present.get(n)]
    leds = bool(vp.leds_wired) and all(vp.leds_wired)
    resets_ok = all(r[1] == T.PASS for r in res if "reset pulse" in r[0])
    irq_ok = all(r[1] == T.PASS for r in res if r[0].startswith(("IRQ GPIO", "PWR_IRQ")))
    lp = [r for r in res if r[0].startswith("LP ")]
    lp_ok = len(lp) >= 9 and all(r[1] in (T.PASS, T.INFO) for r in lp) and not vp.gnss_asleep
    ok = rc == 0 and not fails and not missing and leds and resets_ok and irq_ok and lp_ok
    return ok, dict(rc=rc, fails=fails, missing=missing, leds=leds, resets_ok=resets_ok, irq_ok=irq_ok, lp_ok=lp_ok,
                    results=res)


def check_bare(nets):
    vp = VirtualPi(nets, hat=False)
    rc, res, out = run_scenario(vp, ["--safe"], quiet=True)
    fails = [r for r in res if r[1] == T.FAIL]
    return rc == 0 and not fails, dict(rc=rc, fails=fails, results=res)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcb", action="store_true")
    ap.add_argument("--file")
    a = ap.parse_args()
    nets = load_nets(a.pcb, a.file)
    ok_hat, h = check_hat(nets, verbose=True)
    print(f"\nvirtual HAT: missing I2C devices {h['missing'] or 'none'} | LED chain wired: {h['leds']} | reset pull-ups OK: {h['resets_ok']} "
          f"| IRQ lines OK: {h['irq_ok']} | low-power phase OK: {h['lp_ok']} | FAILs: {[f[0] for f in h['fails']] or 'none'}")
    ok_bare, bare = check_bare(nets)
    print(f"bare Pi 5 (--safe): rc {bare['rc']}, FAILs: {[f[0] + ': ' + f[2] for f in bare['fails']] or 'none'}, "
          f"{sum(r[1] == T.SKIP for r in bare['results'])} skipped")
    ok = ok_hat and ok_bare
    print("SIMULATION", "OK - script and board agree (HAT fitted and bare Pi)" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
