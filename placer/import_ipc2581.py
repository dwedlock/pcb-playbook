"""Read an IPC-2581 (rev B or C) file into the placer's board model.

IPC-2581 is the open, vendor-neutral board format: Altium, Cadence
Allegro/OrCAD, Siemens/Mentor, Zuken, KiCad and others export it. The reader
takes the board outline, every component's position, rotation and side, its
pads (absolute, from the copper layers, matched to pins by PinRef), drilled
holes from the drill layers, body outlines from the package definitions, and
values / part numbers from the BOM and AVL sections.

Coordinates come out in mm, top view, y down (the model's convention).

usage: python import_ipc2581.py board.xml model.json
"""
import json
import math
import re
import sys
import xml.etree.ElementTree as ET

UNITS = {"MILLIMETER": 1.0, "MM": 1.0, "MICRON": 0.001, "INCH": 25.4, "MILS": 0.0254, "MIL": 0.0254}
PN_NAMES = re.compile(r"MPN|PART ?NUMBER|MANUFACTURER[_ ]?PART|MFR|LCSC|DIGI-?KEY|MOUSER|JLC", re.I)


def local(tag):
    return tag.rsplit("}", 1)[-1]


def children(el, name):
    return [c for c in el if local(c.tag) == name]


def child(el, name):
    for c in el:
        if local(c.tag) == name:
            return c
    return None


def walk(el, name):
    return [c for c in el.iter() if local(c.tag) == name]


def f(el, key, default=0.0):
    v = el.get(key)
    return float(v) if v not in (None, "") else default


def arc_pts(x0, y0, x1, y1, cx, cy, clockwise, n=16):
    a0 = math.atan2(y0 - cy, x0 - cx)
    a1 = math.atan2(y1 - cy, x1 - cx)
    r = math.hypot(x0 - cx, y0 - cy)
    if clockwise:
        while a1 >= a0:
            a1 -= 2 * math.pi
    else:
        while a1 <= a0:
            a1 += 2 * math.pi
    return [(cx + r * math.cos(a0 + (a1 - a0) * i / n), cy + r * math.sin(a0 + (a1 - a0) * i / n))
            for i in range(1, n + 1)]


def polygon(el):
    """Polygon / Polyline element -> list of (x, y) in file units, y up."""
    pts = []
    for c in el:
        t = local(c.tag)
        if t == "PolyBegin":
            pts.append((f(c, "x"), f(c, "y")))
        elif t == "PolyStepSegment":
            pts.append((f(c, "x"), f(c, "y")))
        elif t == "PolyStepCurve" and pts:
            x0, y0 = pts[-1]
            pts += arc_pts(x0, y0, f(c, "x"), f(c, "y"), f(c, "centerX"), f(c, "centerY"),
                           c.get("clockwise", "false").lower() == "true")
    return pts


def shape_size(prim):
    """(w, h, shape) of a standard primitive, file units."""
    if prim is None:
        return 0.5, 0.5, "rect"
    t = local(prim.tag)
    if t == "Circle":
        d = f(prim, "diameter")
        return d, d, "circle"
    if t in ("RectCenter", "RectRound", "RectCham", "RectCorner", "Oval", "Butterfly"):
        w, h = f(prim, "width"), f(prim, "height")
        return w, h, "oval" if t == "Oval" else ("roundrect" if t == "RectRound" else "rect")
    if t in ("Octagon", "Hexagon", "Diamond"):
        return f(prim, "width", f(prim, "length")), f(prim, "height", f(prim, "length")), "rect"
    if t == "Donut":
        d = f(prim, "outerDiameter")
        return d, d, "circle"
    if t == "Contour":
        poly = child(prim, "Polygon")
        pts = polygon(poly) if poly is not None else []
        if pts:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            return max(xs) - min(xs), max(ys) - min(ys), "rect"
    return 0.5, 0.5, "rect"


def xform_pts(pts, x, y, rot, mirror, mirror_first=True):
    """Package-local points (y up) -> board (y up)."""
    a = math.radians(rot)
    c, s = math.cos(a), math.sin(a)
    out = []
    for px, py in pts:
        if mirror and mirror_first:
            px = -px
        rx, ry = px * c - py * s, px * s + py * c
        if mirror and not mirror_first:
            rx = -rx
        out.append((x + rx, y + ry))
    return out


def build_model(path):
    root = ET.parse(path).getroot()
    scale = 1.0
    for el in root.iter():
        u = el.get("units")
        if u and u.upper() in UNITS and local(el.tag) in ("CadHeader", "DictionaryStandard", "DictionaryUser"):
            scale = UNITS[u.upper()]
            break

    def P(x, y):            # file units, y up -> model mm, y down
        return [round(x * scale, 4), round(-y * scale, 4)]

    prims = {}
    for e in walk(root, "EntryStandard"):
        if len(e):
            prims[e.get("id")] = e[0]
    layers = {}
    for l in walk(root, "Layer"):
        layers[l.get("name")] = (l.get("layerFunction", ""), l.get("side", ""))
    step = walk(root, "Step")[0]

    # outline
    outline = []
    prof = child(step, "Profile")
    if prof is not None:
        for poly in [c for c in prof.iter() if local(c.tag) in ("Polygon", "Cutout")]:
            pts = polygon(poly)
            if len(pts) > 1:
                outline.append([P(*p) for p in pts + [pts[0]]])

    # packages
    packages = {}
    for pk in children(step, "Package"):
        pins = {}
        for pin in children(pk, "Pin"):
            loc = child(pin, "Location")
            pins[pin.get("number")] = (f(loc, "x"), f(loc, "y")) if loc is not None else (0.0, 0.0)
        body = []
        out_el = child(pk, "Outline")
        if out_el is not None:
            for poly in [c for c in out_el.iter() if local(c.tag) == "Polygon"]:
                body.append(polygon(poly))
        assy = []
        ad = child(pk, "AssemblyDrawing")
        if ad is not None:
            for poly in [c for c in ad.iter() if local(c.tag) in ("Polygon", "Polyline")]:
                assy.append(polygon(poly))
        packages[pk.get("name")] = {"pins": pins, "body": body, "assy": assy}

    # copper pads, absolute, tied to pins
    pads_by_ref = {}
    for lf in children(step, "LayerFeature"):
        func, side = layers.get(lf.get("layerRef"), ("", ""))
        if func != "CONDUCTOR" or side not in ("TOP", "BOTTOM"):
            continue
        for pad in walk(lf, "Pad"):
            pr = child(pad, "PinRef")
            if pr is None:
                continue
            loc = child(pad, "Location")
            xf = child(pad, "Xform")
            sp = child(pad, "StandardPrimitiveRef")
            w, h, shape = shape_size(prims.get(sp.get("id")) if sp is not None else None)
            rot = f(xf, "rotation") if xf is not None else 0.0
            ref, num = pr.get("componentRef"), pr.get("pin")
            lst = pads_by_ref.setdefault(ref, [])
            x, y = f(loc, "x"), f(loc, "y")
            same = [q for q in lst if q["num"] == num and abs(q["x"] - x) * scale < 0.01 and abs(q["y"] - y) * scale < 0.01]
            if same:
                if side == "TOP":       # keep the top-side copy of a through-hole pad
                    same[0].update({"w": w * scale, "h": h * scale, "rot": rot, "shape": shape})
                continue
            lst.append({"num": num, "x": x, "y": y, "w": w * scale, "h": h * scale, "rot": rot, "shape": shape})

    # drilled holes
    holes_raw = []
    for lf in children(step, "LayerFeature"):
        func, _ = layers.get(lf.get("layerRef"), ("", ""))
        if func != "DRILL":
            continue
        for h in walk(lf, "Hole"):
            if h.get("platingStatus", "").upper() == "VIA":
                continue
            holes_raw.append((f(h, "x"), f(h, "y"), f(h, "diameter"), h.get("platingStatus", "").upper() == "PLATED"))

    # BOM values and part numbers
    props, values, dnp = {}, {}, set()
    for bi in walk(root, "BomItem"):
        chars = {}
        for t in walk(bi, "Textual"):
            n, v = t.get("textualCharacteristicName", ""), t.get("textualCharacteristicValue", "")
            if n and v:
                chars[n] = v
        oem = bi.get("OEMDesignNumberRef", "")
        for rd in children(bi, "RefDes"):
            ref = rd.get("name")
            values[ref] = chars.get("Value", "")
            props[ref] = {k: v for k, v in chars.items() if PN_NAMES.search(k)}
            props[ref]["_oem"] = oem
            if rd.get("populate", "true").lower() == "false":
                dnp.add(ref)
    avl = {}
    for ai in walk(root, "AvlItem"):
        mpns = [m.get("name") for m in walk(ai, "AvlMpn") if m.get("name")]
        if mpns:
            avl[ai.get("OEMDesignNumber")] = mpns

    parts, holes = [], []
    hole_used = set()
    for comp in children(step, "Component"):
        ref = comp.get("refDes", "")
        pk = packages.get(comp.get("packageRef"), {"pins": {}, "body": [], "assy": []})
        loc = child(comp, "Location")
        xf = child(comp, "Xform")
        x, y = f(loc, "x"), f(loc, "y")
        rot = f(xf, "rotation") if xf is not None else 0.0
        mirror = xf is not None and xf.get("mirror", "false").lower() == "true"
        side = layers.get(comp.get("layerRef"), ("", "TOP"))[1]
        side = "bottom" if side == "BOTTOM" or mirror else "top"
        abs_pads = pads_by_ref.get(ref, [])
        first_pad = {}
        for q in abs_pads:
            first_pad.setdefault(q["num"], q)
        # choose the mirror convention that puts package pins on the copper pads
        mf = True
        if mirror and abs_pads:
            def err(first):
                e = 0.0
                for num, (px, py) in pk["pins"].items():
                    if num in first_pad:
                        q = xform_pts([(px, py)], x, y, rot, mirror, first)[0]
                        e += math.hypot(q[0] - first_pad[num]["x"], q[1] - first_pad[num]["y"])
                return e
            mf = err(True) <= err(False)
        pads = []
        for pd in abs_pads:
            num = pd["num"]
            drill = None
            for i, (hx, hy, hd, _) in enumerate(holes_raw):
                if abs(hx - pd["x"]) * scale < 0.02 and abs(hy - pd["y"]) * scale < 0.02:
                    drill = hd * scale
                    hole_used.add(i)
                    break
            mx, my = P(pd["x"], pd["y"])
            pads.append({"num": num, "type": "thru_hole" if drill else "smd", "shape": pd["shape"],
                         "x": mx, "y": my, "w": round(pd["w"], 4), "h": round(pd["h"], 4),
                         "rot": pd["rot"], "drill": drill})
        court = [[P(*q) for q in xform_pts(poly + poly[:1], x, y, rot, mirror, mf)] for poly in pk["body"] if poly]
        fab = [[P(*q) for q in xform_pts(poly, x, y, rot, mirror, mf)] for poly in pk["assy"] if poly]
        p = props.get(ref, {})
        pn = {k: v for k, v in p.items() if k != "_oem"}
        if not pn and avl.get(p.get("_oem")):
            pn = {"MPN": avl[p["_oem"]][0]}
        mx, my = P(x, y)
        entry = {"ref": ref, "value": values.get(ref, ""), "footprint": comp.get("packageRef", ""),
                 "x": mx, "y": my, "rot": rot, "side": side,
                 "attrs": (["dnp"] if ref in dnp else []) + ([comp.get("mountType", "").lower()] if comp.get("mountType") else []),
                 "props": pn, "pads": pads, "courtyard": court, "fab": fab, "silk": []}
        is_hole = bool(re.match(r"^(H|MH|MTG)\d+$", ref)) or "MOUNTINGHOLE" in comp.get("packageRef", "").upper()
        if is_hole:
            dr = [pd["drill"] for pd in pads if pd["drill"]]
            d = max(dr) if dr else None
            if d is None:       # non-plated hole: find it in the drill list
                for i, (hx, hy, hd, _) in enumerate(holes_raw):
                    if math.hypot(hx - x, hy - y) * scale < 0.05:
                        d = hd * scale
                        hole_used.add(i)
                        break
            if d:
                holes.append({"ref": ref, "x": mx, "y": my, "d": d,
                              "pad_d": max([max(pd["w"], pd["h"]) for pd in pads] + [d + 1.2])})
        parts.append(entry)
    # big plated holes that belong to no component's pads or body are mounting holes too
    # (unplated pegs of connectors have no copper ring to see)
    bodies = []
    for p in parts:
        pts = [q for pl in p["courtyard"] for q in pl]
        if pts:
            bodies.append((min(q[0] for q in pts), min(q[1] for q in pts), max(q[0] for q in pts), max(q[1] for q in pts)))
    for i, (hx, hy, hd, plated) in enumerate(holes_raw):
        if i in hole_used or not plated or hd * scale < 2.0:
            continue
        hxm, hym = hx * scale, -hy * scale
        if any(b[0] <= hxm <= b[2] and b[1] <= hym <= b[3] for b in bodies):
            continue
        mx, my = P(hx, hy)
        holes.append({"ref": f"HOLE{i}", "x": mx, "y": my, "d": hd * scale, "pad_d": hd * scale + 1.2})
    xs = [q[0] for pl in outline for q in pl]
    ys = [q[1] for pl in outline for q in pl]
    if not xs:
        xs = [p["x"] for p in parts]
        ys = [p["y"] for p in parts]
    return {"source": path, "outline": outline, "bbox": [min(xs), min(ys), max(xs), max(ys)],
            "holes": holes, "parts": parts}


def main(src, dst):
    model = build_model(src)
    json.dump(model, open(dst, "w"), indent=0)
    print(f"{len(model['parts'])} components, {len(model['holes'])} mounting holes, bbox {model['bbox']}")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] in ("-h", "--help"):
        sys.exit("usage: python import_ipc2581.py board.xml model.json   (prepare.py --pcb does this for you)")
    main(sys.argv[1], sys.argv[2])
