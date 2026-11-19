"""Tiny KiCad footprint (.kicad_mod) writer used for the parts KiCad's libraries don't have."""
import os
import uuid
import paths

NS = uuid.UUID("5b1e0c1e-54a0-4c1a-9b10-0000000000a1")
PRETTY = os.path.join(paths.PRJ, "mother_hat.pretty")


def _u(*k):
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


class FP:
    def __init__(self, name, descr="", datasheet="", smd=True, ref_at=(0, -4), val_at=(0, 4)):
        self.name, self.descr, self.datasheet, self.smd = name, descr, datasheet, smd
        self.ref_at, self.val_at = ref_at, val_at
        self.items = []
        self.n = 0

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
        self.items.append(f'\t(fp_text user "{s}"\n\t\t(at {x:g} {y:g} 0)\n\t\t(layer "{layer}")\n\t\t(uuid "{self._id("t")}")\n'
                          f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size {size:g} {size:g})\n\t\t\t\t(thickness 0.1)\n\t\t\t)\n\t\t)\n\t)')

    def pad(self, num, x, y, w, h, shape="rect", layers=("F.Cu", "F.Mask", "F.Paste"), rratio=0.25, drill=None,
            kind=None, rot=0, mask_margin=None, paste_margin=None):
        kind = kind or ("thru_hole" if drill else "smd")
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

    def poly_pad(self, num, pts, layers=("F.Cu", "F.Mask", "F.Paste")):
        """Custom-shape SMD pad from a polygon (mm, footprint coordinates)."""
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        rel = " ".join(f"(xy {x - cx:.4f} {y - cy:.4f})" for x, y in pts)
        s = (f'\t(pad "{num}" smd custom\n\t\t(at {cx:.4f} {cy:.4f})\n\t\t(size 0.1 0.1)\n\t\t(layers '
             + " ".join(f'"{l}"' for l in layers) + ')\n\t\t(options\n\t\t\t(clearance outline)\n\t\t\t(anchor rect)\n\t\t)\n'
             f'\t\t(primitives\n\t\t\t(gr_poly\n\t\t\t\t(pts {rel})\n\t\t\t\t(width 0)\n\t\t\t\t(fill yes)\n\t\t\t)\n\t\t)\n'
             f'\t\t(uuid "{self._id("p")}")\n\t)')
        self.items.append(s)

    def courtyard(self, x0, y0, x1, y1):
        self.rect(x0, y0, x1, y1, layer="F.CrtYd", w=0.05)

    def write(self):
        os.makedirs(PRETTY, exist_ok=True)

        def prop(k, v, at, layer, hide=False):
            return (f'\t(property "{k}" "{v}"\n\t\t(at {at[0]:g} {at[1]:g} 0)\n\t\t(layer "{layer}")\n\t\t(uuid "{_u(self.name, k)}")\n'
                    f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 0.8 0.8)\n\t\t\t\t(thickness 0.12)\n\t\t\t)\n'
                    f'{"	" + chr(9) + chr(9) + "(hide yes)" + chr(10) if hide else ""}\t\t)\n\t)')
        head = (f'(footprint "{self.name}"\n\t(version 20241229)\n\t(generator "mother_hat_gen")\n\t(layer "F.Cu")\n'
                + prop("Reference", "REF**", self.ref_at, "F.SilkS") + "\n"
                + prop("Value", self.name, self.val_at, "F.Fab") + "\n"
                + prop("Datasheet", self.datasheet, (0, 0), "F.Fab", True) + "\n"
                + prop("Description", self.descr, (0, 0), "F.Fab", True) + "\n"
                + f'\t(attr {"smd" if self.smd else "through_hole"})\n')
        body = "\n".join(self.items)
        tail = f'\n\t(embedded_fonts no)\n)\n'
        path = os.path.join(PRETTY, self.name + ".kicad_mod")
        with open(path, "w", encoding="utf-8", newline="\r\n") as f:
            f.write(head + body + tail)
        return path
