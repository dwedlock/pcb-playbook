"""Custom schematic symbols (box symbols generated from datasheet pin tables).

Pin tables live in symbols_core.py as SYMS[name] = dict(pins=[(number, name, type), ...], fp=..., ds=..., desc=..., ref=...,
left=[numbers] (optional), w=half body width (optional)). Pins not listed in `left` go on the right. Names are the
datasheet's; design.py maps nets by pin NAME through named(), so a wrong pin number cannot creep in unnoticed.
"""
from sexp import Sym as S

TYPES = {"power_in", "power_out", "input", "output", "bidirectional", "passive", "open_collector", "open_emitter",
         "tri_state", "no_connect", "unspecified"}


def _font(size=1.27, hide=False):
    e = [S("effects"), [S("font"), [S("size"), size, size]]]
    if hide:
        e.append([S("hide"), S("yes")])
    return e


def _pin(kind, x, y, ang, name, num):
    return [S("pin"), S(kind), S("line"), [S("at"), x, y, ang], [S("length"), 2.54],
            [S("name"), name, _font()], [S("number"), num, _font()]]


def sides(d):
    """(left, right) lists of (num, name, type) or None spacers. Default: supplies and inputs left, the rest right,
    ground and exposed pads last on the right."""
    pins = d["pins"]
    if "left" in d:
        lset = set(d["left"])
        left = [p for p in pins if p[0] in lset]
        right = [p for p in pins if p[0] not in lset]
    else:
        gnd = [p for p in pins if p[1].upper() in ("GND", "VSS", "PGND", "AGND", "DGND", "EP", "EPAD", "PAD", "GND_PAD")
               or p[1].upper().startswith("GND")]
        rest = [p for p in pins if p not in gnd]
        left = [p for p in rest if p[2] in ("power_in", "input")]
        right = [p for p in rest if p not in left]
        # balance: move the tail of the longer side across
        while len(left) > len(right) + len(gnd) + 4:
            right.insert(0, left.pop())
        while len(right) + len(gnd) > len(left) + 4 and right:
            left.append(right.pop(0))
        right = right + ([None] if gnd and right else []) + gnd
    return left, right


def box_symbol(name, d):
    left, right = sides(d)
    for p in d["pins"]:
        assert p[2] in TYPES, (name, p)
    nums = [p[0] for p in d["pins"]]
    assert len(nums) == len(set(nums)), f"{name}: duplicate pin numbers"
    half_w = d.get("w") or max(7.62, round((max([len(p[1]) for p in d["pins"]] + [4]) * 0.9 + 2.0) / 2.54) * 2.54)
    rows = max(len(left), len(right))
    h = rows * 2.54
    top = round(h / 2 / 2.54) * 2.54
    body = [S("symbol"), f"{name}_0_1",
            [S("rectangle"), [S("start"), -half_w, top + 2.54], [S("end"), half_w, top - h],
             [S("stroke"), [S("width"), 0.254], [S("type"), S("default")]], [S("fill"), [S("type"), S("background")]]]]
    pins = [S("symbol"), f"{name}_1_1"]
    for i, e in enumerate(left):
        if e:
            pins.append(_pin(e[2], -half_w - 2.54, top - i * 2.54, 0, e[1], e[0]))
    for i, e in enumerate(right):
        if e:
            pins.append(_pin(e[2], half_w + 2.54, top - i * 2.54, 180, e[1], e[0]))

    def prop(k, v, y, hide=False):
        return [S("property"), k, v, [S("at"), 0, y, 0], _font(hide=hide)]
    return [S("symbol"), name, [S("exclude_from_sim"), S("no")], [S("in_bom"), S("yes")], [S("on_board"), S("yes")],
            prop("Reference", d.get("ref", "U"), top + 5.08), prop("Value", name, top + 3.3),
            prop("Footprint", d.get("fp", ""), 0, True), prop("Datasheet", d.get("ds", ""), 0, True),
            prop("Description", d.get("desc", ""), 0, True), body, pins, [S("embedded_fonts"), S("no")]]


def _syms():
    import importlib, os
    name = os.environ.get("SYMBOLS_MODULE")
    if not name:
        import board_cfg as BC                     # board.py SYMBOLS_MODULE, else symbols_<name>
        name = BC.get("SYMBOLS_MODULE", f"symbols_{BC.NAME}")
    return importlib.import_module(name).SYMS


def box_symbols():
    SYMS = _syms()
    return {n: box_symbol(n, d) for n, d in SYMS.items()}


def pin_names(sym):
    SYMS = _syms()
    return {p[0]: p[1] for p in SYMS[sym]["pins"]}


def named(sym, by_name, defaults=None):
    """{pin number: net} from {pin name: net}. Keys may be 'NAME' (every pin of that name) or 'NAME#num' (one pin).
    defaults: {name: net} for names not in by_name. Every pin must end up assigned (None = deliberately unconnected)."""
    out, miss = {}, []
    defaults = defaults or {}
    names = pin_names(sym)
    for num, nm in names.items():
        if f"{nm}#{num}" in by_name:
            out[num] = by_name[f"{nm}#{num}"]
        elif nm in by_name:
            out[num] = by_name[nm]
        elif nm in defaults:
            out[num] = defaults[nm]
        else:
            miss.append(f"{num}:{nm}")
    if miss:
        raise KeyError(f"{sym}: unassigned pins {miss}")
    unknown = set(by_name) - {f"{nm}#{n}" for n, nm in names.items()} - set(names.values())
    if unknown:
        raise KeyError(f"{sym}: unknown pin names {sorted(unknown)}")
    return out
