"""Tiny KiCad footprint (.kicad_mod) writer used for the parts KiCad's libraries don't have."""
import os
import uuid
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

NS = uuid.UUID("5b1e0c1e-54a0-4c1a-9b10-0000000000a1")
PRETTY = os.path.join(BC.PRJ, BC.NAME + ".pretty")
GENERATOR = BC.get("GENERATOR", f"{BC.NAME}_gen")      # the header KiCad files carry (board.py)


def _u(*k):
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


def model_block(path, off=(0, 0, 0), rot=0):
    """KiCad (model ...) block. off in mm on KiCad's 3D axes (+y = up in the top view); rot = the file's rotate-z."""
    return (f'\t(model "{path}"\n\t\t(offset\n\t\t\t(xyz {off[0]:g} {off[1]:g} {off[2]:g})\n\t\t)\n'
            f'\t\t(scale\n\t\t\t(xyz 1 1 1)\n\t\t)\n\t\t(rotate\n\t\t\t(xyz 0 0 {rot:g})\n\t\t)\n\t)\n')


class FP:
    def __init__(self, name, descr="", datasheet="", smd=True, ref_at=(0, -4), val_at=(0, 4), tags="", model=None):
        self.name, self.descr, self.datasheet, self.smd = name, descr, datasheet, smd
        self.ref_at, self.val_at = ref_at, val_at
        self.tags, self.model = tags, model
        self.items = []
        self.n = 0
        self.boxes = []  # (num, x0, y0, x1, y1) of every copper / hole item, for silk clipping and courtyard

    def _box(self, num, x0, y0, x1, y1):
        self.boxes.append((num, min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))

    def _id(self, kind):
        self.n += 1
        return _u(self.name, kind, self.n)

    def line(self, x0, y0, x1, y1, layer="F.SilkS", w=0.12):
        self.items.append(f'\t(fp_line\n\t\t(start {x0:g} {y0:g})\n\t\t(end {x1:g} {y1:g})\n\t\t(stroke\n\t\t\t(width {w:g})\n'
                          f'\t\t\t(type solid)\n\t\t)\n\t\t(layer "{layer}")\n\t\t(uuid "{self._id("l")}")\n\t)')

    def rect(self, x0, y0, x1, y1, layer="F.Fab", w=0.1):
        self.items.append(f'\t(fp_rect\n\t\t(start {x0:g} {y0:g})\n\t\t(end {x1:g} {y1:g})\n\t\t(stroke\n\t\t\t(width {w:g})\n'
                          f'\t\t\t(type default)\n\t\t)\n\t\t(fill no)\n\t\t(layer "{layer}")\n\t\t(uuid "{self._id("r")}")\n\t)')

    def circle(self, cx, cy, r, layer="F.SilkS", w=0.12, fill=False):
        self.items.append(f'\t(fp_circle\n\t\t(center {cx:g} {cy:g})\n\t\t(end {cx + r:g} {cy:g})\n\t\t(stroke\n\t\t\t(width {w:g})\n'
                          f'\t\t\t(type solid)\n\t\t)\n\t\t(fill {"yes" if fill else "no"})\n\t\t(layer "{layer}")\n\t\t(uuid "{self._id("c")}")\n\t)')

    def text(self, s, x, y, layer="F.Fab", size=0.8):
        silk = "SilkS" in layer                 # JLCPCB minimum silkscreen text: 1.0 mm high, 0.153 mm stroke
        size, th = (max(size, 1.0), 0.153) if silk else (size, 0.1)
        self.items.append(f'\t(fp_text user "{s}"\n\t\t(at {x:g} {y:g} 0)\n\t\t(layer "{layer}")\n\t\t(uuid "{self._id("t")}")\n'
                          f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size {size:g} {size:g})\n\t\t\t\t(thickness {th:g})\n\t\t\t)\n\t\t)\n\t)')

    def pad(self, num, x, y, w, h, shape="rect", layers=("F.Cu", "F.Mask", "F.Paste"), rratio=0.25, drill=None,
            kind=None, rot=0, mask_margin=None, paste_margin=None):
        kind = kind or ("thru_hole" if drill else "smd")
        if any(l.endswith(".Cu") for l in layers) or kind == "np_thru_hole":
            bw, bh = (h, w) if rot % 180 == 90 else (w, h)
            if drill and kind == "np_thru_hole":
                bw, bh = max(bw, drill), max(bh, drill)
            self._box(num, x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2)
        s = (f'\t(pad "{num}" {kind} {shape}\n\t\t(at {x:g} {y:g}{" " + format(rot, "g") if rot else ""})\n\t\t(size {w:g} {h:g})\n')
        if drill:
            s += f'\t\t(drill {drill:g})\n'
        s += "\t\t(layers " + " ".join(f'"{l}"' for l in layers) + ")\n"
        if shape == "roundrect":
            s += f"\t\t(roundrect_rratio {rratio:g})\n"
        if mask_margin is not None:
            s += f"\t\t(solder_mask_margin {mask_margin:g})\n"
        if paste_margin is not None:
            s += f"\t\t(solder_paste_margin {paste_margin:g})\n"
        s += f'\t\t(uuid "{self._id("p")}")\n\t)'
        self.items.append(s)

    def poly_pad(self, num, pts, layers=("F.Cu", "F.Mask", "F.Paste"), anchor=None, mask_margin=None, paste_margin=None):
        """Custom-shape SMD pad from a polygon (mm, footprint coordinates).
        anchor: a point inside the polygon used as pad origin (default: vertex mean - can fall outside an L-shape)."""
        if anchor is None:
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
        else:
            cx, cy = anchor
        rel = " ".join(f"(xy {x - cx:.4f} {y - cy:.4f})" for x, y in pts)
        s = (f'\t(pad "{num}" smd custom\n\t\t(at {cx:.4f} {cy:.4f})\n\t\t(size 0.1 0.1)\n\t\t(layers '
             + " ".join(f'"{l}"' for l in layers) + ')\n')
        if mask_margin is not None:
            s += f"\t\t(solder_mask_margin {mask_margin:g})\n"
        if paste_margin is not None:
            s += f"\t\t(solder_paste_margin {paste_margin:g})\n"
        s += ('\t\t(options\n\t\t\t(clearance outline)\n\t\t\t(anchor rect)\n\t\t)\n'
              f'\t\t(primitives\n\t\t\t(gr_poly\n\t\t\t\t(pts {rel})\n\t\t\t\t(width 0)\n\t\t\t\t(fill yes)\n\t\t\t)\n\t\t)\n'
              f'\t\t(uuid "{self._id("p")}")\n\t)')
        if any(l.endswith(".Cu") for l in layers):
            self._box(num, min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
        self.items.append(s)

    def courtyard(self, x0, y0, x1, y1):
        self.rect(x0, y0, x1, y1, layer="F.CrtYd", w=0.05)

    def write(self):
        os.makedirs(PRETTY, exist_ok=True)

        def prop(k, v, at, layer, hide=False):
            return (f'\t(property "{k}" "{v}"\n\t\t(at {at[0]:g} {at[1]:g} 0)\n\t\t(layer "{layer}")\n\t\t(uuid "{_u(self.name, k)}")\n'
                    f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 0.8 0.8)\n\t\t\t\t(thickness 0.12)\n\t\t\t)\n'
                    f'{"	" + chr(9) + chr(9) + "(hide yes)" + chr(10) if hide else ""}\t\t)\n\t)')
        head = (f'(footprint "{self.name}"\n\t(version 20241229)\n\t(generator "{GENERATOR}")\n\t(layer "F.Cu")\n'
                + prop("Reference", "REF**", self.ref_at, "F.SilkS") + "\n"
                + prop("Value", self.name, self.val_at, "F.Fab") + "\n"
                + prop("Datasheet", self.datasheet, (0, 0), "F.Fab", True) + "\n"
                + prop("Description", self.descr, (0, 0), "F.Fab", True) + "\n"
                + (f'\t(descr "{self.descr}")\n' if self.descr else "")
                + (f'\t(tags "{self.tags}")\n' if self.tags else "")
                + f'\t(attr {"smd" if self.smd else "through_hole"})\n')
        body = "\n".join(self.items)
        tail = '\n\t(embedded_fonts no)\n'
        # self.models: [(path, (dx, dy, dz), rot_z)] (several bodies allowed); or one: self.model + model_offset/model_rot
        models = getattr(self, "models", None) or ([(self.model, getattr(self, "model_offset", (0, 0, 0)),
                                                     getattr(self, "model_rot", 0))] if self.model else [])
        for path, off, rot in models:
            tail += model_block(path, off, rot)
        tail += ')\n'
        path = os.path.join(PRETTY, self.name + ".kicad_mod")
        with open(path, "w", encoding="utf-8") as f:
            f.write(head + body + tail)
        return path
