"""IPC checks, shared parts (the owner 2026-11-03, thread "Choose IPC rules to adopt"; docs/11-ipc-rules.md).

Six gate checks came out of the IPC survey, each in its own script:
  1 via_in_pad.py   vias in SMD pads against the layer count and the order's via setting (IPC-4761, IPC-7093)
  2 tombstone.py    0402 / 0201 chips whose two pads meet different copper (IPC-7351 / 7352); chip_spokes.py is the fix
  3 paste_check.py  stencil area ratio (IPC-7525) and exposed-pad paste coverage (IPC-7093)
  4 hand_lands.py   hand-solder lands for the parts the owner fits (IPC-7351 density level A)
  5 power_gate.py   trace heating of every power track run (IPC-2152; IPC-2221's public formula until its charts)
  6 ref_plane.py    impedance lines: width, an unbroken reference plane, via budget (IPC-2141A)
and ipc_review.py writes the review-sheet items R1 to R7.

board.py keys read here:
  IPC_CHECKS = "enforce"      "enforce" (default: a failing check fails its gate), "report" (print, never fail), "off"
  IPC_ACCEPT = {check: [(item, reason), ...]}   items the owner accepted, with his words or the reason; check is one of
               via_in_pad (item "U2.1", a pad), tombstone ("C12", a part), paste ("U10.89", a pad or aperture),
               hand_lands ("J1", a part), heating ("VSYS", a net), ref_plane ("LORA_ANT", a net)
"""
import math
import re

import board_cfg as BC

CHECKS = ("via_in_pad", "tombstone", "paste", "hand_lands", "heating", "ref_plane")


def mode():
    m = str(BC.get("IPC_CHECKS", "enforce")).lower()
    if m not in ("enforce", "report", "off"):
        raise SystemExit(f"board.py IPC_CHECKS = {m!r}: use 'enforce', 'report' or 'off'")
    return m


def exit_code(fails):
    """The exit code of a check with `fails` failing items: 1 only when the board enforces the IPC checks."""
    return 1 if fails and mode() == "enforce" else 0


def verdict(fails):
    if not fails:
        return "PASS"
    return "FAIL" if mode() == "enforce" else "REPORT (IPC_CHECKS = report: not failing the gate)"


def accepted(check, item):
    """The owner's reason when board.py IPC_ACCEPT lists `item` for `check`, else None."""
    if check not in CHECKS:
        raise ValueError(check)
    for it, why in (BC.get("IPC_ACCEPT", {}) or {}).get(check, []):
        if str(it) == str(item):
            return why
    return None


# ---------------------------------------------------------------------------------------------- small chips
CHIP_PAD_MM2 = 0.5       # a pad of a 0402 (0.5 x 0.6 mm, the HandSolder land 0.72 x 0.64) or 0201 is under this
CHIP_PITCH_MM = 1.3      # and the two pads' centres are this close (0603: 1.6 mm, so 0603 and up are left out)


def is_small_chip(fp, pcbnew):
    """True for a two-terminal SMD chip of 0402 size or smaller (resistor, capacitor, inductor, LED, diode, ferrite):
    exactly two copper SMD pads, each under CHIP_PAD_MM2, centres within CHIP_PITCH_MM. Judged by the land, not the
    footprint name, so EasyEDA and board footprints count too."""
    pads = [p for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
            and (p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.B_Cu))]
    if len(pads) != 2:
        return False
    for p in pads:
        s = p.GetSize(pcbnew.F_Cu)
        if pcbnew.ToMM(s.x) * pcbnew.ToMM(s.y) > CHIP_PAD_MM2:
            return False
    a, b = pads[0].GetPosition(), pads[1].GetPosition()
    return math.hypot(pcbnew.ToMM(a.x - b.x), pcbnew.ToMM(a.y - b.y)) <= CHIP_PITCH_MM


def chip_pads(fp, pcbnew):
    return [p for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
            and (p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.B_Cu))]


# ---------------------------------------------------------------------------------------------- the order's via setting
FILLED_RE = re.compile(r"filled\s*(and|&)\s*capped|\bPOFV\b|plated over filled", re.I)


def vias_filled():
    """True when board.py FAB_SETTINGS orders filled and capped vias (JLC: free on 6 layers and up, paid on 4)."""
    return any(FILLED_RE.search(str(s)) for s in (BC.get("FAB_SETTINGS", []) or []))


# ---------------------------------------------------------------------------------------------- IPC-2221 conductor heating
K_OUTER, K_INNER = 0.048, 0.024     # IPC-2221 section 6.2: I = k * dT^0.44 * A^0.725, A in square mils


def ipc2221_rise(amps, width_mm, thick_mm, outer=True):
    """Temperature rise (degC) of a long conductor carrying `amps` (IPC-2221's chart as a formula; conservative for
    inner layers next to planes, which IPC-2152 shows run cooler)."""
    if amps <= 0:
        return 0.0
    area_mil2 = (width_mm * thick_mm) / (0.0254 ** 2)
    k = K_OUTER if outer else K_INNER
    return (amps / (k * area_mil2 ** 0.725)) ** (1 / 0.44)


def ipc2221_amps(rise_c, width_mm, thick_mm, outer=True):
    area_mil2 = (width_mm * thick_mm) / (0.0254 ** 2)
    return (K_OUTER if outer else K_INNER) * rise_c ** 0.44 * area_mil2 ** 0.725


# ---------------------------------------------------------------------------------------------- stencil
def area_ratio(area_mm2, perimeter_mm, stencil_mm):
    """IPC-7525: aperture area over its wall area; at least 0.66 for paste to release."""
    return area_mm2 / (perimeter_mm * stencil_mm) if perimeter_mm > 0 else 0.0
