"""Gate B pictures for mother_hat rev B: the locked power copper by rail, per layer, and close-ups of the selector/charger,
battery and buck areas.

    python gate_b_renders.py <gate B board, zones filled> <out dir>

Drawn from the board with pcbnew and matplotlib (pads, tracks, vias, the L5 islands), so they need no 3D models. Tracks and
vias are coloured by rail; GND copper and the outer GND pours are left out so the rails show. HAT frame: x right, y up, origin
at the lower-left corner (KiCad = x + 10, 94 - y).
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402
from matplotlib.lines import Line2D                   # noqa: E402
from matplotlib.patches import Circle, Polygon       # noqa: E402
import pcbnew                                         # noqa: E402

TO = pcbnew.ToMM
RAILS = [("+12V_RAW", "#7f3b08"), ("+12V_F", "#b35806"), ("VIN_D", "#e08214"), ("VIN_EF", "#d6604d"), ("VIN_AC", "#b2182b"),
         ("AC_S", "#f4a582"), ("AC_G", "#fdb863"), ("SYS", "#2166ac"), ("BAT", "#1b7837"), ("BATP_CONN", "#5aae61"),
         ("SW1", "#762a83"), ("CHG_L", "#9970ab"), ("SW5", "#c51b7d"), ("+5V_BUCK", "#de77ae"), ("+5V", "#e7298a"),
         ("+3V3_H", "#35978f"), ("GND", "#bbbbbb")]
COL = dict(RAILS)
OTHER = "#555555"                                     # sense pairs, gate and pin escapes
LAYERS = [("L1", pcbnew.F_Cu), ("L3", pcbnew.In2_Cu), ("L4", pcbnew.In3_Cu), ("L5", pcbnew.In4_Cu)]
AREAS = {"power_area": (0.0, 0.0, 65.0, 52.0), "selector_charger": (27.0, 17.0, 57.0, 38.0),
         "battery": (12.0, 14.0, 33.0, 35.0), "buck": (14.0, 31.0, 33.0, 51.0)}


def hat(x, y):
    return TO(x) - 10.0, 94.0 - TO(y)


def colour(net):
    return COL.get(net.lstrip("/"), OTHER)


def poly(shape):
    out = []
    for i in range(shape.OutlineCount()):
        o = shape.Outline(i)
        out.append([hat(o.CPoint(k).x, o.CPoint(k).y) for k in range(o.PointCount())])
    return out


def draw(ax, b, layer, area, labels):
    x0, y0, x1, y1 = area
    scale = 72 * 11 / (x1 - x0)                       # points per mm at the figure width used below
    if layer == pcbnew.In4_Cu:                        # L5: the split islands (the GND background left out)
        for z in b.Zones():
            if z.GetIsRuleArea() or not z.IsOnLayer(layer) or z.GetNetname() == "GND":
                continue
            for pts in poly(z.GetFilledPolysList(layer)):
                ax.add_patch(Polygon(pts, fc=colour(z.GetNetname()), ec="none", alpha=0.35))
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if not p.IsOnLayer(layer if layer == pcbnew.F_Cu else pcbnew.F_Cu):
                continue
            for pts in poly(p.GetEffectivePolygon(pcbnew.F_Cu, pcbnew.ERROR_INSIDE)):
                n = p.GetNetname()
                fc = colour(n) if layer == pcbnew.F_Cu and n.lstrip("/") in COL and n != "GND" else "#e8e8e8"
                ax.add_patch(Polygon(pts, fc=fc, ec="#999999", lw=0.2, alpha=0.5 if layer == pcbnew.F_Cu else 0.3))
        if labels and not fp.IsFlipped():
            cx, cy = hat(fp.GetPosition().x, fp.GetPosition().y)
            if x0 <= cx <= x1 and y0 <= cy <= y1:
                ax.text(cx, cy, fp.GetReference(), fontsize=6, ha="center", va="center", color="#1f3b73", weight="bold")
    for t in b.GetTracks():
        n = t.GetNetname()
        if n == "GND" and layer != pcbnew.F_Cu:
            continue
        if t.GetClass() == "PCB_VIA":
            vx, vy = hat(t.GetPosition().x, t.GetPosition().y)
            ax.add_patch(Circle((vx, vy), TO(t.GetWidth(pcbnew.F_Cu)) / 2, fc=colour(n), ec="k", lw=0.3, zorder=5))
            ax.add_patch(Circle((vx, vy), TO(t.GetDrillValue()) / 2, fc="white", ec="none", zorder=6))
            continue
        if t.GetLayer() != layer:
            continue
        (sx, sy), (ex, ey) = hat(t.GetStart().x, t.GetStart().y), hat(t.GetEnd().x, t.GetEnd().y)
        ax.plot([sx, ex], [sy, ey], color=colour(n), lw=TO(t.GetWidth()) * scale, solid_capstyle="round", alpha=0.85, zorder=4)
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect("equal")
    ax.tick_params(labelsize=6)


def legend(fig):
    items = [Line2D([0], [0], color=c, lw=6, label=n) for n, c in RAILS if n != "GND"]
    items.append(Line2D([0], [0], color=OTHER, lw=6, label="sense / gate / escapes"))
    fig.legend(handles=items, loc="lower center", ncol=6, fontsize=7, frameon=False)


def main(pcb, out):
    os.makedirs(out, exist_ok=True)
    b = pcbnew.LoadBoard(pcb)
    for name, area in AREAS.items():
        for lname, layer in LAYERS:
            if name != "power_area" and lname == "L5":
                continue
            w = 11.0
            h = w * (area[3] - area[1]) / (area[2] - area[0]) + 1.2
            fig, ax = plt.subplots(figsize=(w, h))
            draw(ax, b, layer, area, labels=name != "power_area" or lname == "L1")
            ax.set_title(f"mother_hat rev B gate B: {name.replace('_', ' ')}, {lname}" +
                         (" (L5 islands shaded)" if lname == "L5" else ""), fontsize=9)
            legend(fig)
            fig.savefig(os.path.join(out, f"{name}_{lname}.png"), dpi=150, bbox_inches="tight")
            plt.close(fig)
    print("renders in", out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
