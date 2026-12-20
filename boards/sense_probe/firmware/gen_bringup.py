#!/usr/bin/env python3
"""Generate the cs_probe bring-up tables from the board (boards/sense_probe/cs_probe.net and cs_probe.kicad_pcb) and
bringup_spec.py.

Writes (never edit them; change the spec, the firmware or the board and rerun):
  s3/src/gen_pins.h        ESP32-S3 pin of every net, and the idle / short-test tables for its pins
  s3/src/gen_tests.h       test ids, titles and flags (the S3 runs and reports every test), I2C addresses (ADDR_<ROLE>)
  s3/src/gen_parts.h       every part on the board with the tests that cover it (the per-part report)
  s3/src/gen_refs.h        REF_<ROLE> "<reference>" for every role the S3 sources name
  rp2350/gen_pins.h        RP2350 pin of every net, and its idle / short-test tables
  rp2350/gen_refs.h        REF_<ROLE> for every role the RP2350 source names
  COVERAGE.md              the same per-part coverage for people

    python gen_bringup.py           write the files
    python gen_bringup.py --check   fail if any written file is out of date (run before a commit)

Parts are named by design role in the spec and the firmware: each footprint in the board file carries its Role, so a
renumbered board updates every reference here instead of pointing a test at the wrong part. The generator stops if a
test or message names a role the board does not have, an I2C part is not on the bus, has another part value or other
address straps than the spec says, a firmware pin net is missing from the netlist, or any part ends up with no test and
no NOT_TESTED reason."""
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bringup_spec as SPEC                         # noqa: E402

BOARD_DIR = os.path.join(HERE, "..")
NETLIST = os.path.join(BOARD_DIR, "cs_probe.net")
PCB = os.path.join(BOARD_DIR, "cs_probe.kicad_pcb")
MCU = {"s3": "u_s3", "rp": "u_rp"}                  # roles
RAILS_UP = {"3V3", "3V3_S3", "AVDD"}
RAILS = RAILS_UP | {"GND"}
DRIVER_TYPES = {"output", "tri_state", "bidirectional", "power_out"}
SERIES_MAX = 100.0                                   # a resistor up to this joins two nets for the pin tables
PULL_MAX = 220e3
MCU_NAME = {"s3": "ESP32-S3", "rp": "RP2350", "both": "ESP32-S3 + RP2350"}

# nets the firmware uses by name (each must exist on the MCU it is listed for)
FW_NETS = {
    "s3": ["BTN_BACK_N", "RP_RUN", "LINK_IRQ", "RP_SWDIO", "LORA_BUSY", "LORA_DIO1", "LORA_NRST", "CC_GDO2", "S3_SDA",
           "S3_SCL", "LORA_NSS", "SPI_MOSI_S", "SPI_SCK_S", "SPI_MISO", "LCD_CS_N", "CC_CS_N", "CC_GDO0", "BTN_UP_N",
           "BTN_OK_N", "LCD_DC", "BTN_DOWN_N", "LINK_SCK", "LINK_MOSI", "LINK_MISO", "LINK_CS_N", "RP_SWCLK", "LCD_BL",
           "PWR_INT", "LED_DATA"],
    "rp": [f"IO{n}_A" for n in range(8)] + [f"LA{n}_A" for n in range(8, 16)] + [f"DIR{n}" for n in range(8)] +
          ["LINK_MOSI", "LINK_CS_N", "LINK_SCK", "LINK_MISO", "LINK_IRQ", "PT_EN", "PD_TAP_EN", "MADC_DOUT", "MADC_CS_N",
           "MADC_SCK", "MADC_DIN", "SADC_CS_N", "SADC_SCK", "SADC_SDO", "OHM_EN", "OHM_SNS_EN", "RFDET_OUT", "VIO_MON",
           "PT_VBUS_MON", "BUZZER", "OUT_FAULT_N", "PEN_BTN", "PEN_LED", "PEN_AUX"],
}
# sources scanned for REF_<ROLE> names: (output header, [sources])
REF_SOURCES = {
    os.path.join(HERE, "s3", "src", "gen_refs.h"): [os.path.join(HERE, "s3", "src")],
    os.path.join(HERE, "rp2350", "gen_refs.h"): [os.path.join(HERE, "rp2350", "main.c")],
}


def ohms(v):
    m = re.match(r"^\s*([\d.]+)\s*([RkKM]?)([\d]*)", v)
    if not m:
        return None
    a, unit, frac = m.groups()
    x = float(a + ("." + frac if frac else ""))
    return x * {"R": 1, "": 1, "k": 1e3, "K": 1e3, "M": 1e6}[unit]


def load():
    """comps {ref: value, dnp, nets {pin: net}, func {pin name: net}} and nets {name: [(ref, pin, func, type)]}."""
    s = open(NETLIST, encoding="utf-8").read()
    comps = {}
    for body in re.findall(r"\(comp\s+(.*?)\n\t\t\)", s, re.S):
        ref = re.search(r'\(ref "([^"]+)"\)', body).group(1)
        val = re.search(r'\(value "([^"]*)"\)', body).group(1)
        dnp = '(property (name "dnp")' in body or "DNP" == val
        comps[ref] = dict(value=val, dnp=dnp, nets={}, func={})
    nets = {}
    part = s[s.index("\t(nets"):]
    for name, body in re.findall(r'\(net\s+\(code "\d+"\)\s+\(name "([^"]*)"\)(?:\s+\(class "[^"]*"\))?(.*?)\n\t\t\)',
                                 part, re.S):
        name = name.lstrip("/")
        nodes = re.findall(r'\(ref "([^"]+)"\)\s+\(pin "([^"]+)"\)\s+(?:\(pinfunction "([^"]*)"\)\s+)?'
                           r'\(pintype "([^"]+)"\)', body)
        nets[name] = [(r, p, f or "", t) for r, p, f, t in nodes]
        for r, p, f, t in nodes:
            comps[r]["nets"][p] = name
            if f:                                    # pipeline pin names end in _<pad>: "A0_7" is pin A0
                comps[r]["func"][re.sub(r"_\d+$", "", f)] = name
    return comps, nets


def load_roles(comps):
    """{role: ref} from the Role property of every footprint on the board."""
    s = open(PCB, encoding="utf-8").read()
    roles = {}
    for blk in s.split("\n\t(footprint ")[1:]:
        ref = re.search(r'\(property "Reference" "([^"]+)"', blk)
        role = re.search(r'\(property "Role" "([^"]+)"', blk)
        if ref and role:
            if role.group(1) in roles:
                raise SystemExit(f"gen_bringup: role {role.group(1)} is on two footprints")
            roles[role.group(1)] = ref.group(1)
    missing = sorted(set(comps) - set(roles.values()))
    if missing:
        raise SystemExit(f"gen_bringup: netlist parts with no Role on the board: {missing[:10]} (board and netlist "
                         f"out of step? regenerate both)")
    return roles


def ref_of(roles, role, where):
    if role not in roles:
        raise SystemExit(f"gen_bringup: {where} names role {role!r}, which is not on the board")
    return roles[role]


def mcu_pins(comps, nets, roles, mcu):
    """{net: gpio} for the MCU's GPIO pins."""
    out = {}
    pat = {"s3": r"^(IO(\d+)|TXD0|RXD0)_", "rp": r"^GPIO(\d+)"}[mcu]
    me = roles[MCU[mcu]]
    for n, nodes in nets.items():
        for r, p, f, t in nodes:
            if r != me:
                continue
            m = re.match(pat, f)
            if not m or n.startswith("unconnected"):
                continue
            g = {"TXD0": 43, "RXD0": 44}.get(m.group(1)) if mcu == "s3" else None
            out[n] = g if g is not None else int(m.groups()[-1])
    return out


def series_group(comps, nets, net):
    """The net and every net joined to it by a resistor of SERIES_MAX or less (33 R / 100 R series parts, 0 R links)."""
    seen, todo = {net}, [net]
    while todo:
        n = todo.pop()
        for r, p, f, t in nets.get(n, []):
            if not r.startswith("R") or len(comps[r]["nets"]) != 2:
                continue
            v = ohms(comps[r]["value"])
            if v is None or v > SERIES_MAX:
                continue
            other = [x for x in comps[r]["nets"].values() if x != n]
            for o in other:
                if o not in seen and o not in RAILS:
                    seen.add(o)
                    todo.append(o)
    return seen


def pin_table(comps, nets, roles, mcu):
    pins = mcu_pins(comps, nets, roles, mcu)
    me = roles[MCU[mcu]]
    rows = []
    for net, gpio in sorted(pins.items(), key=lambda x: x[1]):
        group = series_group(comps, nets, net)
        pull, pullrefs, drivers, opendrain = set(), [], [], []
        for n in group:
            for r, p, f, t in nets[n]:
                if r == me:
                    continue
                if r.startswith("R") and len(comps[r]["nets"]) == 2:
                    other = [x for x in comps[r]["nets"].values() if x != n]
                    v = ohms(comps[r]["value"])
                    if other and other[0] in RAILS and v and SERIES_MAX < v <= PULL_MAX:
                        pull.add("up" if other[0] in RAILS_UP else "down")
                        pullrefs.append(r)
                    continue
                base = t.split("+")[0]
                if base in DRIVER_TYPES:
                    drivers.append(f"{r}.{f.split('_')[0] or p}")
                elif base == "open_collector":
                    opendrain.append(f"{r}.{f.split('_')[0] or p}")
        idle = -1
        if len(pull) == 1 and net not in SPEC.NO_IDLE[mcu] and not drivers:
            idle = 1 if "up" in pull else 0
        soft = 1 if (idle >= 0 and opendrain) else 0
        drive = 1 if (net not in SPEC.NO_DRIVE[mcu] and not drivers and not opendrain and net not in RAILS) else 0
        rows.append(dict(net=net, gpio=gpio, idle=idle, soft=soft, drive=drive, pullrefs=sorted(pullrefs),
                         drivers=drivers, group=sorted(group)))
    return rows


def i2c_checks(comps, roles):
    """Each I2C part: on its lines (the board's parts on the switch's channel 0, the switch on the S3's own lines and its
    channels on the nets the spec names), the expected part, and (TCA6408A, TCA9546A, INA226, INA236) address straps
    giving its address."""
    level = {"GND": 0, "3V3": 1, "I2C_SDA": 2, "I2C_SCL": 3}
    for addr, (role, prefix) in SPEC.I2C.items():
        ref = ref_of(roles, role, f"I2C 0x{addr:02X}")
        c = comps[ref]
        bus = ("S3_SDA", "S3_SCL") if prefix.startswith("TCA9546") else ("I2C_SDA", "I2C_SCL")
        if (c["func"].get("SDA"), c["func"].get("SCL")) != bus:
            raise SystemExit(f"gen_bringup: {ref} ({role}, I2C 0x{addr:02X}) is not on {bus[0]} / {bus[1]}")
        if not c["value"].startswith(prefix):
            raise SystemExit(f"gen_bringup: {ref} ({role}) is {c['value']}, the spec expects {prefix}* at 0x{addr:02X}")
        pins = {k: c["func"].get(k) for k in ("A0", "A1", "A2")}
        if prefix.startswith("TCA6408A"):              # TCA6408A DS 8.6.1: 0x20 + ADDR (GND 0, VCC 1)
            if c["func"].get("ADDR") not in ("GND", "3V3"):
                raise SystemExit(f"gen_bringup: {ref} ADDR pin on {c['func'].get('ADDR')}, not tied")
            got = 0x20 | level[c["func"]["ADDR"]]
        elif prefix.startswith("TCA9546"):              # TCA9546A DS 8.6.1: 0x70 + A2 A1 A0
            if any(pins[k] not in ("GND", "3V3") for k in pins):
                raise SystemExit(f"gen_bringup: {ref} address pins {pins} are not all tied")
            got = 0x70 | level[pins["A2"]] << 2 | level[pins["A1"]] << 1 | level[pins["A0"]]
            for ch, (sda, scl) in SPEC.I2C_CHANNELS.items():
                if (c["func"].get(f"SD{ch}"), c["func"].get(f"SC{ch}")) != (sda, scl):
                    raise SystemExit(f"gen_bringup: {ref} channel {ch} is on {c['func'].get(f'SD{ch}')} / "
                                     f"{c['func'].get(f'SC{ch}')}, the spec says {sda} / {scl}")
        elif prefix.startswith("INA226"):           # INA226 DS table 6-2: A1 and A0 each GND / VS / SDA / SCL
            got = 0x40 + 4 * level[pins["A1"]] + level[pins["A0"]]
        elif prefix.startswith("INA236A"):          # INA236 DS: A0 GND / VS / SDA / SCL = 0x40-0x43 (A grade)
            got = 0x40 + level[pins["A0"]]
        else:
            continue                                 # fixed or EEPROM address: value prefix only
        if got != addr:
            raise SystemExit(f"gen_bringup: {ref} ({role}) straps {pins} give 0x{got:02X}, the spec says 0x{addr:02X}")


def cname(net):
    return re.sub(r"[^A-Za-z0-9]", "_", net).upper()


def header(title):
    return (f"// {title}\n// GENERATED by gen_bringup.py from boards/sense_probe (netlist and board roles) and "
            f"bringup_spec.py: never edit by hand.\n#pragma once\n#include <stdint.h>\n\n")


def write_pins(rows, mcu, path):
    out = header(f"cs_probe {'ESP32-S3' if mcu == 's3' else 'RP2350'} pins by net")
    for r in rows:
        out += f"#define PIN_{cname(r['net'])} {r['gpio']}\n"
    out += ("\ntypedef struct { uint8_t pin; const char *net; int8_t idle; uint8_t soft; uint8_t drive; } pin_row_t;\n"
            "// idle: 1 high / 0 low by the netlist's pull resistor, -1 no expectation; soft: an open-drain part may pull it "
            "low;\n// drive: safe to drive for the short test (every other pin on the net is an input or passive)\n"
            "static const pin_row_t PIN_ROWS[] = {\n")
    for r in rows:
        why = (",".join(r["pullrefs"]) or "-") + (" drivers " + ",".join(r["drivers"]) if r["drivers"] else "")
        out += f"    {{{r['gpio']}, \"{r['net']}\", {r['idle']}, {r['soft']}, {r['drive']}}},   // {why}\n"
    out += "};\n#define PIN_ROW_COUNT (sizeof(PIN_ROWS) / sizeof(PIN_ROWS[0]))\n"
    return {path: out}


def coverage(comps, nets, roles, s3rows, rprows):
    ids = [t[0] for t in SPEC.TESTS]
    rail_names = set(SPEC.RAIL_TESTS)
    direct = {}
    for tid, mcu, title, troles, flags in SPEC.TESTS:
        for role in troles:
            direct.setdefault(ref_of(roles, role, f"test {tid}"), set()).add(tid)
    not_tested = {ref_of(roles, role, "NOT_TESTED"): why for role, why in SPEC.NOT_TESTED.items()}
    # pin tests: the pull resistors and every part on an exercised pin net
    for mcu, rows in (("s3", s3rows), ("rp", rprows)):
        for r in rows:
            for pr in r["pullrefs"]:
                if r["idle"] >= 0:
                    direct.setdefault(pr, set()).add(f"{mcu}_pins_idle")
    net_tests = {}                                   # net -> tests that exercise it through a directly tested part
    for ref, tests in direct.items():
        for n in comps[ref]["nets"].values():
            if n not in SPEC.GROUND and n not in rail_names:
                net_tests.setdefault(n, set()).update(tests)
    for mcu, rows in (("s3", s3rows), ("rp", rprows)):
        for r in rows:
            for n in r["group"]:
                if r["idle"] >= 0:
                    net_tests.setdefault(n, set()).add(f"{mcu}_pins_idle")
                if r["drive"]:
                    net_tests.setdefault(n, set()).add(f"{mcu}_pins_short")
    out = {}
    for ref in sorted(comps, key=lambda x: (re.match(r"[A-Z]+", x).group(), int(re.search(r"\d+", x).group()))):
        c = comps[ref]
        if ref in direct:
            out[ref] = ("direct", direct[ref])
            continue
        if ref in not_tested:
            out[ref] = ("not tested", set())
            continue
        if c["dnp"]:
            out[ref] = ("not fitted", set())
            continue
        mynets = {n for n in c["nets"].values() if n not in SPEC.GROUND and not n.startswith("unconnected")}
        tests, kind = set(), None
        for n in mynets:
            if n in net_tests:
                tests |= net_tests[n]
                kind = "indirect"
        if not tests:                                # through up to six passive hops (RF matches, filters)
            frontier, seen = set(mynets), set(mynets)
            for _ in range(6):
                nxt = set()
                for n in frontier:
                    for r, p, f, t in nets.get(n, []):
                        if r == ref or len(comps[r]["nets"]) > 3:
                            continue
                        for o in comps[r]["nets"].values():
                            if o in SPEC.GROUND or o in seen:
                                continue
                            seen.add(o)
                            nxt.add(o)
                            tests |= net_tests.get(o, set())
                frontier = nxt
                if tests:
                    kind = "indirect"
                    break
        if not tests:
            for n in mynets:
                if n in SPEC.RAIL_TESTS:
                    tests |= set(SPEC.RAIL_TESTS[n])
                    kind = "rail"
        if not tests:
            raise SystemExit(f"gen_bringup: {ref} ({c['value']}, nets {sorted(mynets)}) has no test: add it to a "
                             f"test, RAIL_TESTS or NOT_TESTED in bringup_spec.py")
        bad = tests - set(ids)
        if bad:
            raise SystemExit(f"gen_bringup: {ref} maps to unknown tests {bad}")
        out[ref] = (kind, tests)
    return out, not_tested


def write_tests(roles):
    out = header("cs_probe bring-up test list")
    out += "enum test_id {\n" + "".join(f"    T_{t[0].upper()},\n" for t in SPEC.TESTS) + "    T_COUNT\n};\n\n"
    out += ("typedef struct { const char *id; const char *mcu; const char *title; uint8_t ask; uint8_t optional; } "
            "test_row_t;\nstatic const test_row_t TEST_ROWS[T_COUNT] = {\n")
    for tid, mcu, title, troles, flags in SPEC.TESTS:
        out += (f"    {{\"{tid}\", \"{mcu}\", \"{title}\", {1 if 'ask' in flags else 0}, "
                f"{1 if 'optional' in flags else 0}}},\n")
    out += "};\n\n// I2C addresses by role (bringup_spec.I2C; address straps checked against the netlist)\n"
    for addr, (role, prefix) in sorted(SPEC.I2C.items()):
        out += f"#define ADDR_{role.upper()} 0x{addr:02X}   // {roles[role]} {prefix}\n"
    i2c = ", ".join(f"0x{a:02X}" for a in sorted(SPEC.I2C))
    out += f"\nstatic const uint8_t I2C_EXPECTED[] = {{{i2c}}};\n"
    return out


def write_parts(cov, comps):
    ids = [t[0] for t in SPEC.TESTS]
    kinds = {"direct": 0, "indirect": 1, "rail": 2, "not tested": 3, "not fitted": 4}
    out = header("cs_probe parts and the tests that cover them")
    out += ("// kind: 0 direct (the test talks to or measures it), 1 indirect (on a net a test exercises), 2 rail (its "
            "supply\n// rail is proven), 3 not tested (see COVERAGE.md), 4 not fitted\n"
            "typedef struct { const char *ref; const char *value; uint8_t kind; uint64_t tests; } part_row_t;\n"
            "static const part_row_t PART_ROWS[] = {\n")
    for ref, (kind, tests) in cov.items():
        mask = sum(1 << ids.index(t) for t in tests)
        val = comps[ref]["value"].replace('"', "'")[:24]
        out += f"    {{\"{ref}\", \"{val}\", {kinds[kind]}, 0x{mask:016X}ull}},\n"
    out += "};\n#define PART_ROW_COUNT (sizeof(PART_ROWS) / sizeof(PART_ROWS[0]))\n"
    return out


def write_refs(roles, comps, path, sources):
    """REF_<ROLE> "<ref>" for each REF_ name the sources use; an unknown role stops the generator."""
    used = set()
    for src in sources:
        files = [src] if os.path.isfile(src) else [os.path.join(src, f) for f in sorted(os.listdir(src))
                                                    if f.endswith((".c", ".cpp", ".h")) and not f.startswith("gen_")]
        for f in files:
            used |= set(re.findall(r"\bREF_([A-Z0-9_]+)\b", open(f, encoding="utf-8").read()))
    upper = {r.upper(): r for r in roles}
    out = header("cs_probe part references by design role, for the firmware's messages")
    for name in sorted(used):
        role = upper.get(name)
        if role is None:
            raise SystemExit(f"gen_bringup: {os.path.relpath(path, HERE)}'s sources name REF_{name}: no such role on "
                             f"the board")
        out += f"#define REF_{name} \"{roles[role]}\"   // {comps[roles[role]]['value']}\n"
    return out


def write_coverage(cov, comps, roles, not_tested, s3rows, rprows, stamp):
    role_of = {v: k for k, v in roles.items()}
    n = {}
    for k, _ in cov.values():
        n[k] = n.get(k, 0) + 1
    out = ["# cs_probe bring-up coverage", "",
           "GENERATED by `gen_bringup.py` from the board (netlist and footprint roles) and `bringup_spec.py`; never edit "
           "by hand.", "", stamp, "",
           "Every part on the board and the bring-up tests that cover it. **direct**: the test talks to the part or "
           "measures it. **indirect**: the part sits on a net a test exercises, so a short or a wrong value usually "
           "shows; a missing part may not. **rail**: the part only touches a supply rail that a test proves. The S3 "
           "prints the same table at the end of a run with each part's result.", "",
           "Counts: " + ", ".join(f"{k} {v}" for k, v in sorted(n.items())), "", "## Tests", "",
           "| Test | Runs on | What it checks |", "|---|---|---|"]
    for tid, mcu, title, troles, flags in SPEC.TESTS:
        out.append(f"| `{tid}` | {MCU_NAME[mcu]} | {title}"
                   f"{' (needs you)' if 'ask' in flags else ''}{' (optional)' if 'optional' in flags else ''} |")
    out += ["", "## I2C", "", "| Address | Part | Role | Value |", "|---|---|---|---|"]
    for addr, (role, prefix) in sorted(SPEC.I2C.items()):
        out.append(f"| 0x{addr:02X} | {roles[role]} | `{role}` | {comps[roles[role]]['value']} |")
    for mcu, rows, name in (("s3", s3rows, "ESP32-S3"), ("rp", rprows, "RP2350")):
        out += ["", f"## {name} pins from the netlist", "",
                "| GPIO | Net | Idle (pull resistor) | Short test |", "|---|---|---|---|"]
        for r in rows:
            idle = {1: "high", 0: "low", -1: "-"}[r["idle"]] + (" (soft)" if r["soft"] else "")
            if r["pullrefs"]:
                idle += " " + ", ".join(r["pullrefs"])
            out.append(f"| {r['gpio']} | {r['net']} | {idle} | {'drive' if r['drive'] else 'watch' if r['idle'] >= 0 or not r['drivers'] else '-'} |")
    out += ["", "## Parts", "", "| Part | Role | Value | Coverage | Tests |", "|---|---|---|---|---|"]
    order = [x[0] for x in SPEC.TESTS]
    for ref, (kind, tests) in cov.items():
        why = not_tested.get(ref, "")
        tl = ", ".join(f"`{t}`" for t in sorted(tests, key=order.index))
        out.append(f"| {ref} | `{role_of.get(ref, '')}` | {comps[ref]['value']} | {kind} | {tl or why} |")
    return "\n".join(out) + "\n"


def main():
    comps, nets = load()
    roles = load_roles(comps)
    ids = [t[0] for t in SPEC.TESTS]
    if len(ids) != len(set(ids)) or len(ids) > 64:
        raise SystemExit("gen_bringup: test ids must be unique and at most 64")
    for tid, mcu, title, troles, flags in SPEC.TESTS:
        if mcu not in MCU_NAME:
            raise SystemExit(f"gen_bringup: test {tid} runs on {mcu!r} (s3, rp or both)")
        for role in troles:
            ref_of(roles, role, f"test {tid}")
    i2c_checks(comps, roles)
    rows = {m: pin_table(comps, nets, roles, m) for m in MCU}
    for m, want in FW_NETS.items():
        have = {r["net"] for r in rows[m]}
        miss = [n for n in want if n not in have]
        if miss:
            raise SystemExit(f"gen_bringup: firmware nets missing on the {m} pins: {miss}")
    cov, not_tested = coverage(comps, nets, roles, rows["s3"], rows["rp"])
    digest = {os.path.basename(p): hashlib.sha256(open(p, "rb").read()).hexdigest()[:8] for p in (NETLIST, PCB)}
    stamp = f"Board files: `cs_probe.net` {digest['cs_probe.net']}, `cs_probe.kicad_pcb` {digest['cs_probe.kicad_pcb']} (sha256)."
    files = {}
    files.update(write_pins(rows["s3"], "s3", os.path.join(HERE, "s3", "src", "gen_pins.h")))
    files.update(write_pins(rows["rp"], "rp", os.path.join(HERE, "rp2350", "gen_pins.h")))
    files[os.path.join(HERE, "s3", "src", "gen_tests.h")] = write_tests(roles)
    files[os.path.join(HERE, "s3", "src", "gen_parts.h")] = write_parts(cov, comps)
    for path, sources in REF_SOURCES.items():
        files[path] = write_refs(roles, comps, path, sources)
    files[os.path.join(HERE, "COVERAGE.md")] = write_coverage(cov, comps, roles, not_tested, rows["s3"], rows["rp"],
                                                              stamp)
    stale = []
    for path, text in files.items():
        old = open(path, encoding="utf-8").read() if os.path.exists(path) else None
        if old != text:
            stale.append(os.path.relpath(path, HERE))
            if "--check" not in sys.argv:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, "w", encoding="utf-8", newline="\n").write(text)
    kinds = {}
    for k, _ in cov.values():
        kinds[k] = kinds.get(k, 0) + 1
    print(f"gen_bringup: {len(comps)} parts ({', '.join(f'{k} {v}' for k, v in sorted(kinds.items()))}); "
          f"{len(ids)} tests; S3 pins {len(rows['s3'])}, RP2350 pins {len(rows['rp'])}; {stamp}")
    if "--check" in sys.argv and stale:
        raise SystemExit(f"gen_bringup --check: out of date: {stale} (run gen_bringup.py)")
    if stale and "--check" not in sys.argv:
        print("  wrote " + ", ".join(stale))


if __name__ == "__main__":
    main()
