"""Helpers shared by design.py (core) and the I/O board: part registry, groups, passives with JLC part numbers."""
import re

PARTS, ROLE, GROUPS = {}, {}, {}
_cnt = {}
_group = ["misc"]

R0201, C0201 = "Resistor_SMD:R_0201_0603Metric", "Capacitor_SMD:C_0201_0603Metric"   # JLC Standard assembly only
R0402, R0603, R0805, R1206 = ("Resistor_SMD:R_0402_1005Metric", "Resistor_SMD:R_0603_1608Metric",
                              "Resistor_SMD:R_0805_2012Metric", "Resistor_SMD:R_1206_3216Metric")
C0402, C0603, C0805, C1206 = ("Capacitor_SMD:C_0402_1005Metric", "Capacitor_SMD:C_0603_1608Metric",
                              "Capacitor_SMD:C_0805_2012Metric", "Capacitor_SMD:C_1206_3216Metric")


def group(name):
    """Every part added after this call belongs to functional group `name` (schematic block, placement group)."""
    _group[0] = name
    GROUPS.setdefault(name, [])


def add(prefix, role, lib, value, fp, pins, desc="", mpn="", lcsc="", dnp=False, no_bom=False, ds="", hand=False,
        ref=None):
    """hand=True: fitted by hand after JLC assembly (through-hole parts on a one-sided JLC load): it stays in the gate A
    BOM, marked HAND-LOADED, but is left out of the JLC BOM and CPL (KiCad 'exclude from BOM / position files').
    ref: keep this reference designator (a board begun elsewhere keeps its own, engine/import_board.py); the parts
    added after it without one number on from the highest so far."""
    if ref is None:
        _cnt[prefix] = _cnt.get(prefix, 0) + 1
        ref = f"{prefix}{_cnt[prefix]}"
    else:
        m = re.fullmatch(re.escape(prefix) + r"(\d+)", ref)
        assert m, f"{role}: reference {ref!r} does not start with {prefix!r} and end in a number"
        _cnt[prefix] = max(_cnt.get(prefix, 0), int(m.group(1)))
    assert ref not in PARTS, f"{role}: reference {ref} used twice"
    assert role not in ROLE, f"duplicate role {role}"
    for n, net in pins.items():
        assert net is None or re.fullmatch(r"[A-Za-z0-9_+.\-]+", net), f"{role}: bad net name {net!r}"
    PARTS[ref] = dict(lib=lib, value=value, fp=fp, pins=dict(pins), desc=desc, mpn=mpn, lcsc=lcsc, dnp=dnp,
                      no_bom=no_bom, ds=ds, group=_group[0], role=role, hand=hand)
    ROLE[role] = ref
    GROUPS.setdefault(_group[0], []).append(ref)
    return ref


# ---- passives. JLC Basic part numbers for the common values (filled by passives.py lookup; '' = pick at BOM time)
def R(role, val, a, b, desc="", fp=R0402, **kw):
    return add("R", role, "Device:R", val, fp, {"1": a, "2": b}, desc, **kw)


def C(role, val, a, b, desc="", fp=C0402, **kw):
    return add("C", role, "Device:C", val, fp, {"1": a, "2": b}, desc, **kw)


def L(role, val, a, b, fp, desc="", **kw):
    return add("L", role, "Device:L", val, fp, {"1": a, "2": b}, desc, **kw)


def FB(role, val, a, b, desc="", fp="Inductor_SMD:L_0603_1608Metric", **kw):
    return add("FB", role, "Device:FerriteBead", val, fp, {"1": a, "2": b}, desc, **kw)


def D(role, val, k, a, fp, desc="", lib="Device:D", **kw):
    """Diode: pin 1 = cathode, pin 2 = anode (KiCad Device:D / D_Schottky / D_Zener / D_TVS / LED)."""
    return add("D", role, lib, val, fp, {"1": k, "2": a}, desc, **kw)


def LED(role, val, k, a, fp="LED_SMD:LED_0603_1608Metric", desc="", **kw):
    return add("D", role, "Device:LED", val, fp, {"1": k, "2": a}, desc, **kw)


def TP(role, net, desc="", fp="TestPoint:TestPoint_Pad_D1.0mm"):
    return add("TP", role, "Connector:TestPoint", net, fp, {"1": net}, desc, no_bom=True)


def link(role, a, b, desc="current-measurement link", fp=R0603, val="0R", **kw):
    """0 ohm link for current measurement (lift it and put a PPK2 / meter in series). kw: mpn / lcsc for a link that
    carries a rail's current (list 11: a thick-film 0R is rated about 2 A as a jumper)."""
    return R(role, val, a, b, desc, fp=fp, **kw)


def IC(prefix, role, sym, value, fp, pins, desc="", **kw):
    return add(prefix, role, sym, value, fp, pins, desc, **kw)


def nets():
    """{net: [(ref, pin), ...]}"""
    out = {}
    for ref, p in PARTS.items():
        for pin, net in p["pins"].items():
            if net is not None:
                out.setdefault(net, []).append((ref, pin))
    return out


def lint(power_nets=()):
    """Single-pin nets (usually a typo) and nets that differ only in case."""
    bad = []
    ns = nets()
    for net, pins in ns.items():
        if len(pins) < 2 and net not in power_nets:
            bad.append(f"single-pin net {net} at {pins}")
    low = {}
    for net in ns:
        low.setdefault(net.lower(), []).append(net)
    bad += [f"nets differ only in case: {v}" for v in low.values() if len(v) > 1]
    return bad
