"""Generate cs_core.kicad_sym (custom symbols) and cs_core.kicad_sch from design.py.

Style (KiCad only, so no Altium constraints): every pin gets a short stub; supply nets end in a power
symbol, every other net in a local net label carrying the net name. Parts are drawn in functional groups (design.GROUPS):
the group's ICs/connectors in a column on the left, its passives in rows to the right. Groups are shelf-packed onto one
sheet. Nothing is hand-placed, so a re-run after a design.py change gives the same drawing.
"""
import copy
import math
import os
import uuid

import sexp
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)
from sexp import Sym as S
import design
from design import PARTS, POWER_NETS, FLAGGED, GROUPS, BOARD
from symdefs import box_symbols

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJECT = BOARD["name"]

def company():
    """The title block's company line: board.py COMPANY, else empty (a board names its own project)."""
    return BC.get("COMPANY", "")


import toolpaths                              # noqa: E402  (list 9 item 22: tool paths from the environment)
KLIB = os.path.join(toolpaths.kicad_share(), "symbols")
NS = uuid.UUID("c5e2a1d4-7b3f-4e6a-9c10-00000000c5c0")       # deterministic UUIDs
ROOT = str(uuid.uuid5(NS, "root"))
G = 2.54
CH = 1.27 * 0.78                                             # width of one label character (mm), measured on KiCad's font


def uid(*k):
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


def font(size=1.27, hide=False, justify=None):
    e = [S("effects"), [S("font"), [S("size"), size, size]]]
    if justify:
        e.append([S("justify")] + [S(j) for j in justify.split()])
    if hide:
        e.append([S("hide"), S("yes")])
    return e


def snap(v):
    return round(v / 1.27) * 1.27


# ---------------------------------------------------------------- symbols
_libcache = {}
LOCAL = {}


def lib_symbol(lib_id):
    lib, name = lib_id.split(":")
    if lib == PROJECT:
        return copy.deepcopy(LOCAL[name])
    if lib not in _libcache:
        with open(os.path.join(KLIB, lib + ".kicad_sym"), encoding="utf-8") as f:
            _libcache[lib] = {s[1]: s for s in sexp.find(sexp.parse(f.read()), "symbol")}
    syms = _libcache[lib]
    s = copy.deepcopy(syms[name])
    ext = sexp.first(s, "extends")
    if ext:   # flatten: parent's graphics/pins with the child's properties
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


def rot_xy(x, y, rot):
    """Rotate a symbol-frame (y up) point by rot degrees CCW."""
    return {0: (x, y), 90: (-y, x), 180: (-x, -y), 270: (y, -x)}[rot % 360]


def sym_bbox(sym):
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


def check_pins_visible(sym, ref):
    seen = {}
    for sub in sexp.find(sym, "symbol"):
        for p in sexp.find(sub, "pin"):
            at, num = sexp.first(p, "at"), sexp.first(p, "number")[1]
            if any(isinstance(x, list) and x[0] == "hide" and (len(x) < 2 or str(x[1]) == "yes") for x in p):
                raise SystemExit(f"{ref}: pin {num} is hidden")
            key = (float(at[1]), float(at[2]))
            if key in seen:
                raise SystemExit(f"{ref}: pins {seen[key]} and {num} are stacked")
            seen[key] = num


# ---------------------------------------------------------------- footprint of one drawn part (for layout)
def label_len(net):
    return len(net) * CH + 1.5


def part_extent(ref, rot):
    """(xmin, xmax, ymin, ymax) in schematic coordinates relative to the part origin (y down), labels included."""
    p = PARTS[ref]
    sym = lib_symbol(p["lib"])
    bx0, bx1, by0, by1 = sym_bbox(sym)
    corners = [rot_xy(x, y, rot) for x in (bx0, bx1) for y in (by0, by1)]
    xs = [c[0] for c in corners]; ys = [-c[1] for c in corners]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    for n, (px, py, ang) in pins_of(sym).items():
        net = p["pins"].get(n)
        rx, ry = rot_xy(px, py, rot)
        sx, sy = rx, -ry
        out = (ang + 180 + rot) % 360
        dx, dy = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}[out]
        ln = G + (label_len(net) if net and net not in POWER_NETS else (6.0 if net else 1.0))
        ex, ey = sx + dx * ln, sy + dy * ln
        w = 1.6
        x0, x1 = min(x0, ex - (w if dy else 0)), max(x1, ex + (w if dy else 0))
        y0, y1 = min(y0, ey - (w if dx else 0)), max(y1, ey + (w if dx else 0))
    lift = 5.0                                                    # reference + value above the body
    return x0, x1, y0 - lift, y1


def is_passive(ref):
    return PARTS[ref]["lib"].split(":")[1] in ("R", "C", "C_Polarized", "L", "FerriteBead", "D", "LED", "D_Schottky",
                                               "D_Zener", "D_TVS", "Fuse", "Crystal", "TestPoint", "R_Shunt") \
        or PARTS[ref]["lib"].startswith("Connector:TestPoint")


# ---------------------------------------------------------------- layout (shelf packing of groups)
GAP = 6.0


def layout():
    """{ref: (x, y, rot)} and the sheet size."""
    blocks = []
    for gname, refs in GROUPS.items():
        mains = [r for r in refs if not is_passive(r)]
        pas = [r for r in refs if is_passive(r)]
        pos, y = {}, 0.0
        mx1 = 0.0
        for r in mains:                                         # big parts stacked in a column
            x0, x1, y0, y1 = part_extent(r, 0)
            pos[r] = (-x0, y - y0, 0)
            y += (y1 - y0) + GAP
            mx1 = max(mx1, x1 - x0)
        colx = mx1 + GAP if mains else 0.0
        # passives turned horizontal (rot 90 -> pins left/right), packed in columns of equal width
        ext = {r: part_extent(r, 90) for r in pas}
        if pas:
            cw = math.ceil((max(e[1] - e[0] for e in ext.values()) + GAP) / 2.54) * 2.54
            rh = math.ceil((max(e[3] - e[2] for e in ext.values()) + 2.0) / 2.54) * 2.54   # whole grid steps survive snapping
            rows = max(1, int(max(y, 60.0) // rh))
            for i, r in enumerate(pas):
                c, k = divmod(i, rows)
                x0, x1, y0, y1 = ext[r]
                pos[r] = (colx + c * cw - x0, k * rh - y0, 90)
            ncol = (len(pas) + rows - 1) // rows
            w = colx + ncol * cw
            h = max(y, min(len(pas), rows) * rh)
        else:
            w, h = colx, y
        blocks.append((gname, w, h, pos))
    # shelf packing: widest-first into rows of a target width
    area = sum(w * h for _, w, h, _ in blocks)
    target_w = max(max(w for _, w, _, _ in blocks) + 40, (area * 1.6) ** 0.5 * 1.25)
    out, x, y, shelf_h, maxx = {}, 30.0, 60.0, 0.0, 0.0
    frames = []
    for gname, w, h, pos in sorted(blocks, key=lambda b: -b[2]):
        if x + w > target_w and x > 30.0:
            x, y, shelf_h = 30.0, y + shelf_h + 18.0, 0.0
        for r, (px, py, rot) in pos.items():
            out[r] = (snap(x + px), snap(y + py + 8.0), rot)
        frames.append((gname, x - 3, y, x + w + 3, y + h + 12))
        x += w + 20.0
        shelf_h = max(shelf_h, h + 12)
        maxx = max(maxx, x)
    pw, ph = snap(maxx + 30), snap(y + shelf_h + 60)
    return out, frames, max(pw, 420.0), max(ph, 297.0)


# ---------------------------------------------------------------- drawing
items, lib_syms = [], {}
_pwr = [0]


def place(ref, x, y, rot, flags_y=None):
    p = PARTS[ref]
    sym = lib_symbol(p["lib"])
    lib_syms[p["lib"]] = sym
    check_pins_visible(sym, ref)
    bx0, bx1, by0, by1 = sym_bbox(sym)
    corners = [rot_xy(cx, cy, rot) for cx in (bx0, bx1) for cy in (by0, by1)]
    top = y - max(c[1] for c in corners)
    left = x + min(c[0] for c in corners)
    props = []
    for k, v in (("Reference", ref), ("Value", p["value"]), ("Footprint", p["fp"]), ("Datasheet", p.get("ds", "")),
                 ("Description", p["desc"]), ("MPN", p.get("mpn", "")), ("LCSC", p.get("lcsc", ""))):
        hide = k not in ("Reference", "Value")
        px, py = (left, top - 3.3) if k == "Reference" else ((left, top - 1.1) if k == "Value" else (x, y))
        props.append([S("property"), k, v, [S("at"), px, py, 0], font(hide=hide, justify="left" if not hide else None)])
    items.append([S("symbol"), [S("lib_id"), p["lib"]], [S("at"), x, y, rot], [S("unit"), 1],
                  [S("exclude_from_sim"), S("no")], [S("in_bom"), S("no" if p.get("no_bom") or p.get("hand") else "yes")],
                  [S("on_board"), S("yes")], [S("dnp"), S("yes" if p.get("dnp") else "no")], [S("uuid"), uid("sym", ref)], *props,
                  *[[S("pin"), n, [S("uuid"), uid("pin", ref, n)]] for n in pins_of(sym)],
                  [S("instances"), [S("project"), PROJECT, [S("path"), "/" + ROOT, [S("reference"), ref], [S("unit"), 1]]]]])
    for n, (px, py, ang) in pins_of(sym).items():
        if n not in p["pins"]:
            raise SystemExit(f"{ref} pin {n} not assigned in design.py")
        net = p["pins"][n]
        rx, ry = rot_xy(px, py, rot)
        sx, sy = x + rx, y - ry
        out = (ang + 180 + rot) % 360
        dx, dy = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}[out]
        if net is None:
            items.append([S("no_connect"), [S("at"), sx, sy], [S("uuid"), uid("nc", ref, n)]])
            continue
        ex, ey = sx + dx * G, sy + dy * G
        items.append([S("wire"), [S("pts"), [S("xy"), sx, sy], [S("xy"), ex, ey]],
                      [S("stroke"), [S("width"), 0], [S("type"), S("default")]], [S("uuid"), uid("w", ref, n)]])
        if net in POWER_NETS:
            up_rot = {0: 270, 180: 90, 90: 0, 270: 180}[out]
            rot_p = (up_rot + 180) % 360 if POWER_NETS[net] == "power:GND" else up_rot
            power_symbol(net, ex, ey, rot_p)
        else:
            ang_l = {0: 0, 180: 180, 90: 90, 270: 270}[out]
            just = {0: "left", 180: "right", 90: "left", 270: "right"}[out]
            items.append([S("label"), net, [S("at"), ex, ey, ang_l], font(justify=just + " bottom"), [S("uuid"), uid("lbl", ref, n)]])


def power_symbol(net, x, y, rot):
    _pwr[0] += 1
    lib_id = POWER_NETS[net]
    sym = lib_symbol(lib_id)
    lib_syms[lib_id] = sym
    ref = f"#PWR{_pwr[0]:04d}"
    items.append([S("symbol"), [S("lib_id"), lib_id], [S("at"), x, y, rot], [S("unit"), 1], [S("exclude_from_sim"), S("no")],
                  [S("in_bom"), S("no")], [S("on_board"), S("no")], [S("dnp"), S("no")], [S("uuid"), uid("pwr", ref)],
                  [S("property"), "Reference", ref, [S("at"), x, y, 0], font(hide=True)],
                  [S("property"), "Value", net, [S("at"), x, y - 3.2 if rot == 0 else y, rot], font(size=1.0)],
                  [S("property"), "Footprint", "", [S("at"), x, y, 0], font(hide=True)],
                  *[[S("pin"), n, [S("uuid"), uid("ppin", ref, n)]] for n in pins_of(sym)],
                  [S("instances"), [S("project"), PROJECT, [S("path"), "/" + ROOT, [S("reference"), ref], [S("unit"), 1]]]]])


def frame(gname, x0, y0, x1, y1):
    items.append([S("rectangle"), [S("start"), x0, y0], [S("end"), x1, y1],
                  [S("stroke"), [S("width"), 0.15], [S("type"), S("dash")]], [S("fill"), [S("type"), S("none")]],
                  [S("uuid"), uid("frame", gname)]])
    items.append([S("text"), GROUPS_TITLE.get(gname, gname), [S("exclude_from_sim"), S("no")], [S("at"), x0 + 2, y0 + 4, 0],
                  font(size=2.5, justify="left bottom"), [S("uuid"), uid("ftext", gname)]])


GROUPS_TITLE = getattr(design, "GROUP_TITLES", {})


def check_overlaps(pos):
    boxes = []
    for ref, (x, y, rot) in pos.items():
        x0, x1, y0, y1 = part_extent(ref, rot)
        boxes.append((ref, x + x0, y + y0, x + x1, y + y1))
    bad = []
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if a[1] < b[3] and b[1] < a[3] and a[2] < b[4] and b[2] < a[4]:
                bad.append((a[0], b[0]))
    print("schematic overlaps:", len(bad), bad[:10])
    return bad


def build():
    global LOCAL
    LOCAL = box_symbols()
    lib = [S("kicad_symbol_lib"), [S("version"), 20251024], [S("generator"), BC.get("GENERATOR", f"{BC.NAME}_gen")], [S("generator_version"), "1.0"],
           *LOCAL.values()]
    with open(os.path.join(PRJ, f"{PROJECT}.kicad_sym"), "w", encoding="utf-8", newline="\n") as f:
        f.write(sexp.dump(lib) + "\n")
    pos, frames, pw, ph = layout()
    for ref, (x, y, rot) in pos.items():
        place(ref, x, y, rot)
    for fr in frames:
        frame(*fr)
    check_overlaps(pos)
    # PWR_FLAGs on nets only fed through passive pins, in a row along the bottom
    for i, net in enumerate(FLAGGED):
        x, y = snap(30 + 20.32 * (i % 40)), snap(ph - 40 + 12.7 * (i // 40))
        _pwr[0] += 1
        flag = lib_symbol("power:PWR_FLAG"); lib_syms["power:PWR_FLAG"] = flag
        items.append([S("symbol"), [S("lib_id"), "power:PWR_FLAG"], [S("at"), x, y, 0], [S("unit"), 1], [S("exclude_from_sim"), S("no")],
                      [S("in_bom"), S("no")], [S("on_board"), S("no")], [S("dnp"), S("no")], [S("uuid"), uid("flag", net)],
                      [S("property"), "Reference", f"#FLG{i + 1:03d}", [S("at"), x, y, 0], font(hide=True)],
                      [S("property"), "Value", "PWR_FLAG", [S("at"), x, y - 3, 0], font(hide=True)],
                      *[[S("pin"), n, [S("uuid"), uid("fpin", net, n)]] for n in pins_of(flag)],
                      [S("instances"), [S("project"), PROJECT, [S("path"), "/" + ROOT, [S("reference"), f"#FLG{i + 1:03d}"], [S("unit"), 1]]]]])
        items.append([S("wire"), [S("pts"), [S("xy"), x, y], [S("xy"), x, y + G]],
                      [S("stroke"), [S("width"), 0], [S("type"), S("default")]], [S("uuid"), uid("fw", net)]])
        if net in POWER_NETS:   # symbol body below the stub: GND as drawn, supply arrows turned over
            power_symbol(net, x, y + G, 0 if POWER_NETS[net] == "power:GND" else 180)
        else:
            items.append([S("label"), net, [S("at"), x, y + G, 270], font(justify="right bottom"), [S("uuid"), uid("flbl", net)]])
    notes = "\\n".join(BOARD["notes"])
    items.append([S("text"), notes, [S("exclude_from_sim"), S("no")], [S("at"), 30, 22, 0], font(size=1.8, justify="left bottom"),
                  [S("uuid"), uid("notes")]])
    sch = [S("kicad_sch"), [S("version"), 20250610], [S("generator"), "eeschema"], [S("generator_version"), "10.0"],
           [S("uuid"), ROOT], [S("paper"), "User", pw, ph],
           [S("title_block"), [S("title"), BOARD["title"]], [S("date"), BOARD["date"]], [S("rev"), BOARD["rev"]],
            [S("company"), company()], [S("comment"), 1, BOARD["comment"]]],
           [S("lib_symbols")] + [[S("symbol"), k] + v[2:] for k, v in lib_syms.items()],
           *items,
           [S("sheet_instances"), [S("path"), "/", [S("page"), "1"]]],
           [S("embedded_fonts"), S("no")]]
    with open(os.path.join(PRJ, f"{PROJECT}.kicad_sch"), "w", encoding="utf-8", newline="\n") as f:
        f.write(sexp.dump(sch) + "\n")
    print(f"sheet {pw:.0f} x {ph:.0f} mm, parts {len(pos)}, groups {len(frames)}, power symbols {_pwr[0]}")


if __name__ == "__main__":
    build()
