"""Generate mother_hat.kicad_sym (custom symbols) and mother_hat.kicad_sch from design.py."""
import copy
import os
import uuid

import sexp
from sexp import Sym as S
from design import PARTS, POWER_NETS, FLAGGED, ROLE, DNP
from symdefs import SYMS
from schrouter import Router

PAPER, PW, PH = "A0", 1189.0, 841.0
import sch_layout
import paths
SCH_AT = sch_layout.apply()   # schematic positions by role
router = Router(PW, PH)
net_pins = {}

PRJ = paths.PRJ
PROJECT = "mother_hat"
KLIB = paths.KLIB
NS = uuid.UUID("5b1e0c1e-54a0-4c1a-9b10-0000000000a2")   # deterministic UUIDs
ROOT = str(uuid.uuid5(NS, "root"))


def uid(*k):
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


def font(size=1.27, hide=False, justify=None):
    e = [S("effects"), [S("font"), [S("size"), size, size]]]
    if justify:
        e.append([S("justify")] + [S(j) for j in justify.split()])
    if hide:
        e.append([S("hide"), S("yes")])
    return e


# ---------------------------------------------------------------- XIAO symbol
def pin(kind, x, y, ang, name, num):
    return [S("pin"), S(kind), S("line"), [S("at"), x, y, ang], [S("length"), 2.54],
            [S("name"), name, font()], [S("number"), num, font()]]


def box_symbol(name, left, right, half_w, fp, ds, desc, ref="U"):
    left = [(n, nm, "bidirectional") if len(t) == 2 else t for t in left for n, nm, *_ in [t]]
    h = max(len(left), len(right)) * 2.54
    top = round(h / 2 / 2.54) * 2.54
    body = [S("symbol"), f"{name}_0_1",
            [S("rectangle"), [S("start"), -half_w, top + 2.54], [S("end"), half_w, top - h],
             [S("stroke"), [S("width"), 0.254], [S("type"), S("default")]], [S("fill"), [S("type"), S("background")]]]]
    pins = [S("symbol"), f"{name}_1_1"]
    for i, (n, nm, kind) in enumerate(left):
        if n:
            pins.append(pin(kind, -half_w - 2.54, top - i * 2.54, 0, nm, n))
    for i, (n, nm, kind) in enumerate(right):
        if n:
            pins.append(pin(kind, half_w + 2.54, top - i * 2.54, 180, nm, n))

    def prop(k, v, y, hide=False):
        return [S("property"), k, v, [S("at"), 0, y, 0], font(hide=hide)]
    return [S("symbol"), name, [S("exclude_from_sim"), S("no")], [S("in_bom"), S("yes")], [S("on_board"), S("yes")],
            prop("Reference", ref, top + 5.08), prop("Value", name, top + 3.3),
            prop("Footprint", fp, 0, True), prop("Datasheet", ds, 0, True), prop("Description", desc, 0, True),
            body, pins, [S("embedded_fonts"), S("no")]]


def local_symbols():
    syms = {}
    for name, d in SYMS.items():
        fix = lambda side: [(e if e else (None, None, None)) for e in side]
        syms[name] = box_symbol(name, fix(d["left"]), fix(d["right"]), d["w"], d["fp"], d["ds"], d["desc"], ref=d["ref"])
    lib = [S("kicad_symbol_lib"), [S("version"), 20251024], [S("generator"), "mother_hat_gen"],
           [S("generator_version"), "1.0"], *syms.values()]
    with open(os.path.join(PRJ, "mother_hat.kicad_sym"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(sexp.dump(lib) + "\n")
    return syms


# ---------------------------------------------------------------- library access
_libcache = {}


def lib_symbol(lib_id, local):
    lib, name = lib_id.split(":")
    if lib == "mother_hat":
        return copy.deepcopy(local[name])
    if lib not in _libcache:
        with open(os.path.join(KLIB, lib + ".kicad_sym"), encoding="utf-8") as f:
            _libcache[lib] = {s[1]: s for s in sexp.find(sexp.parse(f.read()), "symbol")}
    syms = _libcache[lib]
    s = copy.deepcopy(syms[name])
    ext = sexp.first(s, "extends")
    if ext:   # flatten: parent's graphics/pins with child's properties
        parent = copy.deepcopy(syms[ext[1]])
        kids = {c[1]: c for c in sexp.find(s, "property")}
        out = []
        for c in parent:
            if isinstance(c, list) and c[0] == "property" and c[1] in kids:
                out.append(kids.pop(c[1]))
            elif isinstance(c, list) and c[0] == "symbol":
                c[1] = c[1].replace(ext[1], name, 1)
                out.append(c)
            else:
                out.append(c)
        out[1] = name
        s = out[:-1] + list(kids.values()) + [out[-1]] if kids else out
    return s


def pins_of(sym):
    """{number: (x, y, angle)} in symbol coordinates (y up)."""
    out = {}
    for sub in sexp.find(sym, "symbol"):
        for p in sexp.find(sub, "pin"):
            at = sexp.first(p, "at")
            out[sexp.first(p, "number")[1]] = (float(at[1]), float(at[2]), int(float(at[3])))
    return out


def sym_bbox(sym):
    """Body + pin extent in symbol coordinates (y up): (xmin, xmax, ymin, ymax)."""
    xs, ys = [], []

    def pts(node):
        for k in ("start", "end", "center", "mid", "xy"):
            for it in sexp.find(node, k):
                xs.append(float(it[1])); ys.append(float(it[2]))
    for sub in sexp.find(sym, "symbol"):
        for g in sub:
            if not isinstance(g, list):
                continue
            if g[0] in ("rectangle", "arc", "circle"):
                pts(g)
                if g[0] == "circle":
                    c, r = sexp.first(g, "center"), float(sexp.first(g, "radius")[1])
                    xs.extend([float(c[1]) - r, float(c[1]) + r]); ys.extend([float(c[2]) - r, float(c[2]) + r])
            elif g[0] == "polyline":
                pts(sexp.first(g, "pts"))
            elif g[0] == "pin":
                at, ln = sexp.first(g, "at"), float(sexp.first(g, "length")[1])
                x0, y0, a = float(at[1]), float(at[2]), int(float(at[3]))
                dx, dy = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[a]
                xs.extend([x0, x0 + dx * ln]); ys.extend([y0, y0 + dy * ln])
    return min(xs), max(xs), min(ys), max(ys)


def text_box(x, y, txt, justify="left", size=1.27):
    w = 0.75 * size * len(txt)
    x0 = x if justify == "left" else x - w
    router.block_rect(x0 - 0.6, y - size - 0.6, x0 + w + 0.6, y + 0.6)


# ---------------------------------------------------------------- schematic items
items, lib_syms = [], {}
BOXES = []


def check_pins_visible(sym, ref):
    seen = {}
    for sub in sexp.find(sym, "symbol"):
        for p in sexp.find(sub, "pin"):
            at, num = sexp.first(p, "at"), sexp.first(p, "number")[1]
            if any(isinstance(x, list) and x[0] == "hide" and (len(x) < 2 or str(x[1]) == "yes") for x in p):
                raise SystemExit(f"{ref}: pin {num} is hidden - Altium imports hidden pins as unconnected")
            key = (float(at[1]), float(at[2]))
            if key in seen:
                raise SystemExit(f"{ref}: pins {seen[key]} and {num} are stacked - Altium won't join them")
            seen[key] = num


def place(lib_id, ref, value, fp, x, y, pinnets, desc="", local=None, rot=0, in_bom=True, value_at=None, dnp=False):
    if not ref.startswith("#"):
        x, y = round(x / 2.54) * 2.54, round(y / 2.54) * 2.54   # 100 mil grid
    sym = lib_symbol(lib_id, local)
    lib_syms[lib_id] = sym
    u = uid("sym", ref)
    power = ref.startswith("#")
    if not power:
        check_pins_visible(sym, ref)
    bx0, bx1, by0, by1 = sym_bbox(sym)
    sx0, sx1, sy0, sy1 = x + bx0, x + bx1, y - by1, y - by0          # schematic coords (y down)
    horiz_pins = any(a in (0, 180) for _, _, a in pins_of(sym).values())
    small = (bx1 - bx0) < 8 and not horiz_pins
    if small:     # vertical passives: designator + value to the right of the body
        fpos = {"Reference": (x + 2.2, y - 0.6), "Value": (x + 2.2, y + 1.9)}
    else:         # ICs, modules, horizontal parts: above the body
        lift = 6.4 if any(abs(py - by1) < 0.01 and a in (90, 270) for _, py, a in pins_of(sym).values()) else 0.0
        fpos = {"Reference": (sx0, sy0 - 3.6 - lift), "Value": (sx0, sy0 - 1.3 - lift)}
    props = []
    pdefs = {"Reference": ref, "Value": value, "Footprint": fp, "Datasheet": "", "Description": desc}
    for k, v in pdefs.items():
        px, py = fpos.get(k, (x, y))
        hide = k not in ("Reference", "Value") or (power and k == "Reference")
        if power and k == "Value" and value_at:     # port name: beyond the arrow, reading left-to-right
            px, py = value_at
            props.append([S("property"), k, v, [S("at"), px, py, rot], font(hide=hide)])   # angle is symbol-relative
            continue
        props.append([S("property"), k, v, [S("at"), px, py, 0], font(hide=hide, justify="left")])
        if not hide and not power:
            text_box(px, py, v)
    items.append([S("symbol"), [S("lib_id"), lib_id], [S("at"), x, y, rot], [S("unit"), 1],
                  [S("exclude_from_sim"), S("no")], [S("in_bom"), S("no" if power or not in_bom else "yes")],
                  [S("on_board"), S("no" if power else "yes")], [S("dnp"), S("yes" if dnp else "no")], [S("uuid"), u], *props,
                  *[[S("pin"), n, [S("uuid"), uid("pin", ref, n)]] for n in pins_of(sym)],
                  [S("instances"), [S("project"), PROJECT, [S("path"), "/" + ROOT, [S("reference"), ref], [S("unit"), 1]]]]])
    if power:
        return
    BOXES.append((ref, sx0, sy0, sx1, sy1))
    router.block_rect(sx0 - 0.6, sy0 - 0.6, sx1 + 0.6, sy1 + 0.6)
    for n, (px, py, ang) in pins_of(sym).items():
        sx, sy = x + px, y - py                       # schematic y is down
        out = (ang + 180) % 360                       # direction away from body
        dx, dy = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}[out]
        net = pinnets.get(n, "__unlisted__")
        if net == "__unlisted__":
            raise SystemExit(f"{ref} pin {n} not assigned in design.py")
        if net is None:
            items.append([S("no_connect"), [S("at"), sx, sy], [S("uuid"), uid("nc", ref, n)]])
            continue
        if net in POWER_NETS:                         # short stub + power port
            ex, ey = sx + dx * 2.54, sy + dy * 2.54
            items.append([S("wire"), [S("pts"), [S("xy"), sx, sy], [S("xy"), ex, ey]],
                          [S("stroke"), [S("width"), 0], [S("type"), S("default")]], [S("uuid"), uid("w", ref, n)]])
            # rotate the port so it points away from the pin, in line with the stub
            up_rot = {0: 270, 180: 90, 90: 0, 270: 180}[out]       # supply arrow (drawn pointing up)
            rot_p = (up_rot + 180) % 360 if net == "GND" else up_rot
            tip = 4.6 + 0.45 * len(net)                     # text centre past the symbol along the stub
            tx, ty = (ex + dx * tip, ey) if dx else (ex, ey + dy * 5.2)
            power_symbol(net, ex, ey, (ref, n), rot_p, value_at=(tx, ty))
            router.block_rect(min(sx, ex) - 0.6, min(sy, ey) - 0.6, max(sx, ex) + 0.6, max(sy, ey) + 0.6)
            fx, fy = ex + dx * (3.6 + (0.9 * len(net) + 1.2 if dx else 2.0)), ey + dy * (3.6 + (0 if dx else 2.0))
            router.block_rect(min(ex, fx) - 1.6 * abs(dy) - 0.3, min(ey, fy) - 1.6 * abs(dx) - 0.3,
                              max(ex, fx) + 1.6 * abs(dy) + 0.3, max(ey, fy) + 1.6 * abs(dx) + 0.3)
            continue
        router.add_pin(net, sx, sy, (dx, dy))
        net_pins.setdefault(net, []).append(((round(sx / 1.27), round(sy / 1.27)), ref))


_pwr = [0]


def power_symbol(net, x, y, key, rot=0, value_at=None):
    _pwr[0] += 1
    lib_id = POWER_NETS[net]
    place(lib_id, f"#PWR{_pwr[0]:03d}", net, "", x, y, {}, rot=rot, value_at=value_at)


def label_spot(net, segs):
    """First interior cell of the longest (horizontal-preferred) segment used by this net alone."""
    for (x0, y0), (x1, y1), horiz in sorted(segs, key=lambda sg: (not sg[2], -(abs(sg[1][0] - sg[0][0]) + abs(sg[1][1] - sg[0][1])))):
        c0, c1 = (round(x0 / 1.27), round(y0 / 1.27)), (round(x1 / 1.27), round(y1 / 1.27))
        n = max(abs(c1[0] - c0[0]), abs(c1[1] - c0[1]))
        for k in range(1, n):
            c = (c0[0] + (c1[0] - c0[0]) * k // n, c0[1] + (c1[1] - c0[1]) * k // n)
            use = router.use.get(c, {})
            if set(use) == {net} and use[net] in ({"H"}, {"V"}):
                return (round(c[0] * 1.27, 4), round(c[1] * 1.27, 4)), horiz
    return None


def route_and_draw():
    # keep the notes block, title block and sheet border clear before routing
    router.block_rect(15, 5, 330, 42)
    router.block_rect(PW - 190, PH - 50, PW, PH)
    router.block_rect(0, 0, PW, 12); router.block_rect(0, PH - 12, PW, PH)
    router.block_rect(0, 0, 12, PH); router.block_rect(PW - 12, 0, PW, PH)
    router.open_escapes()
    order = sorted(net_pins, key=lambda n: -len(net_pins[n]))
    for net in order:
        cells = [c for c, _ in net_pins[net]]
        if len(cells) >= 2:
            router.route_net(net, cells)
    for net in order:
        segs, juncs = router.wires(net)
        for i, ((x0, y0), (x1, y1), horiz) in enumerate(segs):
            items.append([S("wire"), [S("pts"), [S("xy"), x0, y0], [S("xy"), x1, y1]],
                          [S("stroke"), [S("width"), 0], [S("type"), S("default")]], [S("uuid"), uid("rw", net, i)]])
        for i, (x, y) in enumerate(juncs):
            items.append([S("junction"), [S("at"), x, y], [S("diameter"), 0], [S("color"), 0, 0, 0, 0],
                          [S("uuid"), uid("j", net, i)]])
        spot = label_spot(net, segs)
        if spot:   # one name tag per net, on a clean straight run
            (lx, ly), horiz = spot
            items.append([S("label"), net, [S("at"), lx, ly, 0 if horiz else 90], [S("fields_autoplaced"), S("yes")],
                          font(justify="left bottom"), [S("uuid"), uid("lbl", net)]])
    failed_nets = {n for n, _ in router.failed}
    for net in failed_nets:   # a net with any unreachable pin: label every pin so the netlist stays right
        for cell_, ref_ in net_pins[net]:
            router.failed.append((net, cell_)) if (net, cell_) not in router.failed else None
    for net, (cx, cy) in router.failed:   # anything unreachable falls back to a label on the pin
        items.append([S("label"), net, [S("at"), cx * 1.27, cy * 1.27, 0], [S("fields_autoplaced"), S("yes")],
                      font(justify="left bottom"), [S("uuid"), uid("flb", net, cx, cy)]])
    n_seg = sum(len(router.wires(n)[0]) for n in order)
    print(f"schematic wiring: {len(order)} nets, {n_seg} wire segments, {len(router.failed)} unrouted pins",
          [f[0] for f in router.failed])


def check_overlaps(margin=3.0):
    bad = 0
    for i, (ra, ax0, ay0, ax1, ay1) in enumerate(BOXES):
        if ax0 < 15 or ay0 < 45 or ax1 > PW - 15 or ay1 > PH - 15:
            print(f"OFFSHEET {ra} ({ax0:.0f},{ay0:.0f})-({ax1:.0f},{ay1:.0f})"); bad += 1
        for rb, bx0, by0, bx1, by1 in BOXES[i + 1:]:
            if ax0 - margin < bx1 and bx0 - margin < ax1 and ay0 - margin < by1 and by0 - margin < ay1:
                print(f"OVERLAP {ra} {rb}"); bad += 1
    print("layout problems:", bad)


def build():
    local = local_symbols()
    for ref, (lib_id, value, fp, nets, (x, y), desc) in PARTS.items():
        x, y = SCH_AT.get(ref, (x, y))
        footprint_only = ref.startswith(("H", "TP")) or fp.startswith("Connector:Tag-Connect")
        place(lib_id, ref, value, fp, x, y, nets, desc, local=local, in_bom=not footprint_only,
              dnp=ref in {ROLE[r] for r in DNP})
    router.block_rect(15, 805, PW - 15, PH - 12)   # PWR_FLAG row
    # PWR_FLAGs on nets that are only fed through passive pins
    for i, net in enumerate(FLAGGED):
        x, y = 30.48 + 15.24 * i, 812.8
        place("power:PWR_FLAG", f"#FLG{i + 1:02d}", "PWR_FLAG", "", x, y, {})
        items.append([S("wire"), [S("pts"), [S("xy"), x, y], [S("xy"), x, y + 2.54]],
                      [S("stroke"), [S("width"), 0], [S("type"), S("default")]], [S("uuid"), uid("fw", i)]])
        if net in POWER_NETS:
            power_symbol(net, x, y + 2.54, ("flag", i))
        else:
            items.append([S("label"), net, [S("at"), x, y + 2.54, 270], [S("fields_autoplaced"), S("yes")],
                          font(justify="right bottom"), [S("uuid"), uid("flbl", i)]])

    check_overlaps()
    route_and_draw()
    notes = ("Raspberry Pi UPS and Communications (mother_hat) rev B - Raspberry Pi 5 HAT+, 6 layers\n"
             "12 V in -> LM74700 reverse FET -> TVS -> TPS16630 eFuse -> BQ24133 (2S pack, adapter/battery selector) -> SYS -> LM73606 5.15 V buck -> LM74700 ORing -> Pi 5 V.\n"
             "I2C1 (GPIO2/3): INA226 0x40, AS3935 0x01, SAM-M10Q 0x42 (rev B charger is standalone, no I2C). ID EEPROM 0x50 on GPIO0/1 only.\n"
             "UART0 GPIO14-17 = BL5340PA, UART2 GPIO4/5 = ME25LS03, UART4 GPIO12/13 = SAM-M10Q, I2S GPIO18-21 = BL5340PA, SPI0 MOSI GPIO10 = LEDs.\n"
             "IRQs: GPIO6 AS3935, GPIO23 BL5340PA, GPIO25 ME25LS03, GPIO26 GNSS PPS, GPIO27 power (INA226 ALERT).\n"
             "Advisory only: nothing on this board switches a boat load. See README_revA.md for all assumptions, REV_B.md for the rev B changes.")
    notes = notes.replace("\n", "\\n")   # KiCad escape
    items.append([S("text"), notes,[S("exclude_from_sim"), S("no")], [S("at"), 20, 22, 0],
                  font(justify="left bottom"), [S("uuid"), uid("notes")]])

    sch = [S("kicad_sch"), [S("version"), 20250610], [S("generator"), "eeschema"], [S("generator_version"), "10.0"],
           [S("uuid"), ROOT], [S("paper"), PAPER],
           [S("title_block"), [S("title"), "Raspberry Pi UPS and Communications"], [S("date"), "2026-10-26"], [S("rev"), "B"],
            [S("company"), ""], [S("comment"), 1, "Pi 5 HAT+: UPS charger, BL5340PA, ME25LS03 LoRa, SAM-M10Q, AS3935, INA226, 8x SK6812"]],
           [S("lib_symbols")] + [[S("symbol"), k] + v[2:] for k, v in lib_syms.items()],
           *items,
           [S("sheet_instances"), [S("path"), "/", [S("page"), "1"]]],
           [S("embedded_fonts"), S("no")]]
    with open(os.path.join(PRJ, "mother_hat.kicad_sch"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(sexp.dump(sch) + "\n")
    print("symbols placed:", sum(1 for i in items if i[0] == "symbol"))


if __name__ == "__main__":
    build()

