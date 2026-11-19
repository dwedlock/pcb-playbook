"""Tests for the IPC checks' shared parts (ipc_rules.py; docs/11-ipc-rules.md), with no board and no KiCad:
  1. IPC-2221's conductor formula: a known point (10 mil, 1 oz outer, 10 degC: about 0.88 A), the inverse, and that
     inner layers run hotter by the formula (k 0.024 against 0.048);
  2. the stencil area ratio: a 0.25 x 0.5 mm opening at 0.12 mm is about 0.69 (passes 0.66), a 0.2 x 0.4 mm one at
     0.12 mm about 0.56 (fails), and passes at 0.10 mm only when the ratio says so;
  3. the small-chip classifier on fake pads: an 0402 land counts, an 0603 land (1.6 mm pitch) and a three-pad part do
     not;
  4. the order's via setting: "epoxy filled and capped" and "POFV" count, "tented vias" does not.
    python test_ipc_checks.py        (any python; pcb.py test runs it under KiCad's)"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ipc_rules as IPC                         # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def test_heating():
    i10 = IPC.ipc2221_amps(10.0, 0.254, 0.0348)
    check(0.85 < i10 < 0.91, f"10 mil, 1 oz outer, 10 degC rise: {i10:.3f} A (IPC-2221 calculators: about 0.88 A)")
    r = IPC.ipc2221_rise(1.0, 0.25, 0.035)
    a = IPC.ipc2221_amps(r, 0.25, 0.035)
    check(abs(a - 1.0) < 1e-6, f"inverse gives back 1 A ({a:.6f})")
    ri = IPC.ipc2221_rise(1.0, 0.25, 0.035, outer=False)
    check(ri > r * 4, f"inner layer by the formula: {ri:.1f} degC (k halved: more than 4x the rise)")
    check(IPC.ipc2221_rise(0.0, 0.25, 0.035) == 0.0, "no current, no rise")


def test_area_ratio():
    def rect(w, h, t):
        return IPC.area_ratio(w * h, 2 * (w + h), t)
    a, b = rect(0.25, 0.5, 0.12), rect(0.2, 0.4, 0.12)
    check(a >= 0.66, f"0.25 x 0.5 mm at 0.12 mm: {a:.3f} passes 0.66")
    check(b < 0.66, f"0.2 x 0.4 mm at 0.12 mm: {b:.3f} fails 0.66")
    check(rect(0.2, 0.4, 0.10) == b * 1.2, "the ratio scales with 1 / thickness (0.10 mm: x1.2)")


class _V:
    def __init__(self, x, y):
        self.x, self.y = x, y


class _Pad:
    def __init__(self, x, y, w, h, attr="smd"):
        self.p, self.s, self.attr = (x, y), (w, h), attr

    def GetAttribute(self):
        return self.attr

    def IsOnLayer(self, layer):
        return layer == "F.Cu"

    def GetSize(self, layer=None):
        return _V(self.s[0] * 1e6, self.s[1] * 1e6)

    def GetPosition(self):
        return _V(self.p[0] * 1e6, self.p[1] * 1e6)


class _FP:
    def __init__(self, pads):
        self.pads = pads

    def Pads(self):
        return self.pads


class _PCBNEW:
    PAD_ATTRIB_SMD, F_Cu, B_Cu = "smd", "F.Cu", "B.Cu"

    @staticmethod
    def ToMM(v):
        return v / 1e6


def test_small_chip():
    p = _PCBNEW
    check(IPC.is_small_chip(_FP([_Pad(0, 0, 0.5, 0.6), _Pad(1.0, 0, 0.5, 0.6)]), p), "0402 land: a small chip")
    check(not IPC.is_small_chip(_FP([_Pad(0, 0, 0.9, 0.95), _Pad(1.6, 0, 0.9, 0.95)]), p), "0603 land: not a small chip")
    check(not IPC.is_small_chip(_FP([_Pad(0, 0, 0.4, 0.4), _Pad(0.65, 0, 0.4, 0.4), _Pad(0.3, 0.8, 0.4, 0.4)]), p),
          "three pads (SOT-23 size): not a chip")


def test_vias_filled():
    import board_cfg as BC
    old = BC.get
    for txt, want in (("6 layers; vias epoxy filled and capped (JLC: free on 6 layers and up)", True),
                      ("via in pad: POFV", True), ("vias tented", False)):
        BC.get = lambda k, d=None, t=txt: [t] if k == "FAB_SETTINGS" else d
        check(IPC.vias_filled() == want, f"FAB_SETTINGS {txt!r}: filled = {want}")
    BC.get = old


if __name__ == "__main__":
    test_heating()
    test_area_ratio()
    test_small_chip()
    test_vias_filled()
    print(f"{'PASS' if not FAILS else f'{len(FAILS)} FAILED'}: test_ipc_checks")
    sys.exit(1 if FAILS else 0)
