"""Read a KiCad .kicad_pcb and write a JSON model of the board for the placer.

Everything is in board millimetres, KiCad orientation (x right, y down,
seen from the top). Per footprint: reference, value, side, centre, rotation,
pads (centre, size, rotation, shape, number), courtyard and fab outlines, and
which pad is pin 1.

usage: python board_model.py board.kicad_pcb out.json
"""
import json
import math
import re
import sys

TOKEN = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')


def parse(text):
    stack = [[]]
    for m in TOKEN.finditer(text):
        t = m.group(0)
        if t == "(":
            stack.append([])
        elif t == ")":
            node = stack.pop()
            stack[-1].append(node)
        elif t.startswith('"'):
            stack[-1].append(t[1:-1].replace('\\"', '"'))
        else:
            stack[-1].append(t)
    return stack[0][0]


def kids(node, name):
    return [c for c in node if isinstance(c, list) and c and c[0] == name]


def kid(node, name):
    k = kids(node, name)
    return k[0] if k else None


def num(v):
    return float(v)


def xform(fx, fy, frot, px, py):
    """Footprint-local point to board coords (KiCad: y down, rot CCW on screen)."""
    a = math.radians(frot)
    c, s = math.cos(a), math.sin(a)
    return fx + px * c + py * s, fy - px * s + py * c


def arc_points(start, mid, end, n=24):
    (x1, y1), (x2, y2), (x3, y3) = start, mid, end
    d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(d) < 1e-12:
        return [start, end]
    ux = ((x1 * x1 + y1 * y1) * (y2 - y3) + (x2 * x2 + y2 * y2) * (y3 - y1) + (x3 * x3 + y3 * y3) * (y1 - y2)) / d
    uy = ((x1 * x1 + y1 * y1) * (x3 - x2) + (x2 * x2 + y2 * y2) * (x1 - x3) + (x3 * x3 + y3 * y3) * (x2 - x1)) / d
    r = math.hypot(x1 - ux, y1 - uy)
    a1 = math.atan2(y1 - uy, x1 - ux)
    a2 = math.atan2(y2 - uy, x2 - ux)
    a3 = math.atan2(y3 - uy, x3 - ux)

    def norm(a):
        while a < 0:
            a += 2 * math.pi
        return a

    # go from a1 to a3 through a2
    ccw_13 = norm(a3 - a1)
    ccw_12 = norm(a2 - a1)
    sweep = ccw_13 if ccw_12 <= ccw_13 else ccw_13 - 2 * math.pi
    return [(ux + r * math.cos(a1 + sweep * i / n), uy + r * math.sin(a1 + sweep * i / n)) for i in range(n + 1)]


def shape_polylines(node, layer_names, fx=0.0, fy=0.0, frot=0.0):
    """fp_/gr_ line, rect, arc, circle, poly on the given layers -> polylines."""
    out = []
    for c in node:
        if not (isinstance(c, list) and c):
            continue
        tag = c[0]
        if tag not in ("fp_line", "fp_rect", "fp_arc", "fp_circle", "fp_poly",
                       "gr_line", "gr_rect", "gr_arc", "gr_circle", "gr_poly"):
            continue
        lay = kid(c, "layer")
        if not lay or lay[1] not in layer_names:
            continue
        kind = tag.split("_")[1]
        pts = []
        if kind == "line":
            s, e = kid(c, "start"), kid(c, "end")
            pts = [(num(s[1]), num(s[2])), (num(e[1]), num(e[2]))]
        elif kind == "rect":
            s, e = kid(c, "start"), kid(c, "end")
            x1, y1, x2, y2 = num(s[1]), num(s[2]), num(e[1]), num(e[2])
            pts = [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)]
        elif kind == "arc":
            s, m, e = kid(c, "start"), kid(c, "mid"), kid(c, "end")
            pts = arc_points((num(s[1]), num(s[2])), (num(m[1]), num(m[2])), (num(e[1]), num(e[2])))
        elif kind == "circle":
            ce, e = kid(c, "center"), kid(c, "end")
            cx, cy = num(ce[1]), num(ce[2])
            r = math.hypot(num(e[1]) - cx, num(e[2]) - cy)
            pts = [(cx + r * math.cos(2 * math.pi * i / 32), cy + r * math.sin(2 * math.pi * i / 32)) for i in range(33)]
        elif kind == "poly":
            p = kid(c, "pts")
            pts = [(num(q[1]), num(q[2])) for q in kids(p, "xy")]
            if pts:
                pts.append(pts[0])
        if tag.startswith("fp_"):
            pts = [xform(fx, fy, frot, x, y) for x, y in pts]
        out.append([[round(x, 4), round(y, 4)] for x, y in pts])
    return out


def prop(fp, name):
    for p in kids(fp, "property"):
        if len(p) > 2 and p[1] == name:
            return p[2]
    return None


SKIP_PROPS = {"Reference", "Value", "Datasheet", "Description", "Footprint", "KiLib_Generator"}


def build_model(src):
    """Board model dict from a .kicad_pcb path."""
    root = parse(open(src, encoding="utf-8").read())
    outline = shape_polylines(root, {"Edge.Cuts"})
    parts = []
    holes = []
    for fp in kids(root, "footprint"):
        name = fp[1]
        at = kid(fp, "at")
        fx, fy = num(at[1]), num(at[2])
        frot = num(at[3]) if len(at) > 3 else 0.0
        layer = kid(fp, "layer")[1]
        side = "bottom" if layer.startswith("B.") else "top"
        ref = prop(fp, "Reference") or ""
        val = prop(fp, "Value") or ""
        attr = kid(fp, "attr")
        attrs = [a for a in attr[1:] if isinstance(a, str)] if attr else []
        dn = kid(fp, "dnp")
        if dn is not None and (len(dn) < 2 or dn[1] == "yes") and "dnp" not in attrs:
            attrs.append("dnp")
        props = {p[1]: p[2] for p in kids(fp, "property")
                 if len(p) > 2 and isinstance(p[2], str) and p[1] not in SKIP_PROPS and p[2].strip()}
        pads = []
        for p in kids(fp, "pad"):
            pnum, ptype, pshape = p[1], p[2], p[3]
            pat = kid(p, "at")
            px, py = num(pat[1]), num(pat[2])
            prot = num(pat[3]) if len(pat) > 3 else frot
            size = kid(p, "size")
            w, h = num(size[1]), num(size[2])
            bx, by = xform(fx, fy, frot, px, py)
            drill = kid(p, "drill")
            dval = None
            if drill and len(drill) > 1:
                try:
                    dval = num(drill[1] if drill[1] != "oval" else drill[2])
                except (ValueError, IndexError):
                    dval = None
            pads.append({"num": pnum, "type": ptype, "shape": pshape,
                         "x": round(bx, 4), "y": round(by, 4),
                         "w": w, "h": h, "rot": prot, "drill": dval})
        crt_layers = {"F.CrtYd", "F.Courtyard"} if side == "top" else {"B.CrtYd", "B.Courtyard"}
        fab_layers = {"F.Fab"} if side == "top" else {"B.Fab"}
        silk_layers = {"F.SilkS", "F.Silkscreen"} if side == "top" else {"B.SilkS", "B.Silkscreen"}
        court = shape_polylines(fp, crt_layers, fx, fy, frot)
        fab = shape_polylines(fp, fab_layers, fx, fy, frot)
        silk = shape_polylines(fp, silk_layers, fx, fy, frot)
        is_hole = "MountingHole" in name
        entry = {"ref": ref, "value": val, "footprint": name.split(":")[-1],
                 "x": fx, "y": fy, "rot": frot, "side": side, "attrs": attrs, "props": props,
                 "pads": pads, "courtyard": court, "fab": fab, "silk": silk}
        if is_hole:
            holes.append({"ref": ref, "x": fx, "y": fy,
                          "d": max([p["drill"] or 0 for p in pads] + [0]),
                          "pad_d": max([max(p["w"], p["h"]) for p in pads] + [0])})
        parts.append(entry)
    xs = [x for pl in outline for x, _ in pl]
    ys = [y for pl in outline for _, y in pl]
    return {"source": src, "outline": outline,
            "bbox": [min(xs), min(ys), max(xs), max(ys)],
            "holes": holes, "parts": parts}


def main(src, dst):
    model = build_model(src)
    json.dump(model, open(dst, "w"), indent=0)
    print(f"{len(model['parts'])} footprints, {len(model['holes'])} holes, bbox {model['bbox']}")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] in ("-h", "--help"):
        sys.exit("usage: python board_model.py board.kicad_pcb model.json   (prepare.py --pcb does this for you)")
    main(sys.argv[1], sys.argv[2])
