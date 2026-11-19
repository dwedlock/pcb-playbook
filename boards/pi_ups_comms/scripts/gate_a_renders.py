"""Gate A pictures for mother_hat rev B: placement by change and by group, the power area with its ratsnest, rev A beside rev B.

    python gate_a_renders.py <rev B board> <out dir> <rev A board>

Drawn from the board with pcbnew and matplotlib (courtyards, pads, reference designators, outline), so they need no 3D models.
A part counts as unchanged when rev A has the same reference with the same footprint and value at the same spot, as moved when
only the spot or rotation differs, and as new or changed otherwise (rev B reuses freed rev A numbers for new parts).
HAT frame: x right, y up, origin at the lower-left corner (KiCad = x + 10, 94 - y).
"""
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402
from matplotlib.patches import Polygon, Rectangle     # noqa: E402
import pcbnew                                         # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from design import ROLE                               # noqa: E402
from gen_pcb import HIGH_CURRENT                      # noqa: E402

TO = pcbnew.ToMM
BX0, BY0, W, H = 10.0, 10.0, 65.0, 84.0
POWER_AREA = (0.0, 0.0, 65.0, 52.0)

INPUT = ["j_vin", "j_vin_tb", "f1", "u_rev", "q_rev", "c_rev_vcap", "c_in1", "d_tvs", "tp_vin"]
EFUSE = ["u_efuse", "c_in2", "c_ef_out1", "d_tvs2", "r_uv1", "r_uv2", "r_uv3", "c_dvdt"]
SELECT = ["q_ac", "r_acdrv", "r_cmsrc", "r_acgs", "c_acgd", "c_acgs", "r_ac", "c_acpn", "c_acp", "q_bat", "r_batdrv",
          "c_sys1", "c_sys2", "c_sys_hf", "tp_sys"]
CHARGER = ["u_chg", "l_chg", "c_bst", "c_regn", "c_pvcc1", "c_pvcc2", "c_pvcc_hf", "c_vref", "r_iset1", "r_iset2", "r_acset1",
           "r_acset2", "r_ovp1", "r_ovp2", "c_ttc", "r_ts1", "r_ts2", "r_ntc_fix", "r_stat", "d_stat", "r_avcc", "c_avcc",
           "r_sr", "c_srpn", "c_srn", "c_bat1", "c_bat2", "tp_gnd1"]
BATTERY = ["j_bat", "j_ntc", "r_shunt", "u_ina", "c_ina", "tp_bat", "r_pwr_irq"]
BUCK = ["u_buck", "l_buck", "c_boot", "c_vcc5", "r_rt", "r_en5", "r_fbt", "r_fbb", "c_ff", "c_bin1", "c_bin2", "c_bhf1",
        "c_bhf2", "c_bout1", "c_bout2", "c_bout3", "c_bout4", "tp_pg5", "tp_gnd2"]
ORING = ["q_or", "u_orr", "c_or_vcap", "c_5v1", "c_5v2", "c_5v_hf"]
V33 = ["u_3v3", "l_3v3", "c_3in", "c_3out1", "c_3out2", "c_3out3", "r_3t", "r_3b"]
GROUPS = [("12 V input and reverse protection", INPUT, "#8c6bb1"), ("eFuse", EFUSE, "#6a51a3"),
          ("adapter / pack selector (new)", SELECT, "#d94801"), ("charger BQ24133 (new)", CHARGER, "#e6550d"),
          ("pack connector, shunt, INA226", BATTERY, "#3182bd"), ("5 V buck LM73606 (new)", BUCK, "#31a354"),
          ("5 V ORing", ORING, "#74c476"), ("3.3 V buck", V33, "#9ecae1")]
CHANGE_COL = {"new": "#d62728", "moved": "#ff9f1c", "same": "#b0b0b0"}


def hat(x, y):
    return TO(x) - BX0, BY0 + H - TO(y)


def outline(b):
    pts = []
    ps = pcbnew.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(ps, True)
    for k in range(ps.OutlineCount()):
        o = ps.Outline(k)
        pts.append([hat(o.CPoint(i).x, o.CPoint(i).y) for i in range(o.PointCount())])
    return pts


def parts(b):
    """ref -> dict(box, pads, rot, xy, fp, value, bottom)."""
    out = {}
    for fp in b.GetFootprints():
        bot = fp.IsFlipped()
        cy = fp.GetCourtyard(pcbnew.B_CrtYd if bot else pcbnew.F_CrtYd).BBox()
        if cy.GetWidth() == 0:
            cy = fp.GetBoundingBox(False, False)
        x0, y1 = hat(cy.GetLeft(), cy.GetTop())
        x1, y0 = hat(cy.GetRight(), cy.GetBottom())
        pads = []
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            px0, py1 = hat(bb.GetLeft(), bb.GetTop())
            px1, py0 = hat(bb.GetRight(), bb.GetBottom())
            pads.append((px0, py0, px1, py1, p.GetNetname(), p.GetNumber()))
        out[fp.GetReference()] = dict(box=(x0, y0, x1, y1), pads=pads, rot=round(fp.GetOrientationDegrees(), 1) % 360,
                                      xy=hat(fp.GetPosition().x, fp.GetPosition().y),
                                      fp=fp.GetFPID().GetLibItemName().wx_str(), value=fp.GetValue(), bottom=bot)
    return out


def change(ref, now, before):
    a = before.get(ref)
    if a is None or a["fp"] != now["fp"] or a["value"] != now["value"]:
        return "new"
    if math.hypot(a["xy"][0] - now["xy"][0], a["xy"][1] - now["xy"][1]) > 0.02 or a["rot"] != now["rot"]:
        return "moved"
    return "same"


def draw(ax, b, ps, area, colour, side="F", labels=True, ratsnest=False, title=""):
    x0, y0, x1, y1 = area
    for poly in outline(b):
        ax.add_patch(Polygon(poly, closed=True, fill=False, ec="black", lw=1.2))
    for ref, p in ps.items():
        if (side == "F") == p["bottom"]:
            continue
        bx0, by0, bx1, by1 = p["box"]
        if bx1 < x0 or bx0 > x1 or by1 < y0 or by0 > y1:
            continue
        col = colour(ref)
        ax.add_patch(Rectangle((bx0, by0), bx1 - bx0, by1 - by0, fc=col, ec=col, alpha=0.28, lw=0.6))
        ax.add_patch(Rectangle((bx0, by0), bx1 - bx0, by1 - by0, fill=False, ec=col, lw=0.8))
        for px0, py0, px1, py1, net, _ in p["pads"]:
            ax.add_patch(Rectangle((px0, py0), px1 - px0, py1 - py0, fc="#7a5a00" if net == "GND" else "#c8a040",
                                   ec="none", alpha=0.8))
        if labels and not ref.startswith(("H", "TP")):
            w = bx1 - bx0
            ax.text((bx0 + bx1) / 2, (by0 + by1) / 2, ref, ha="center", va="center",
                    fontsize=5.5 if w < 2.2 else 7, color="black", weight="bold")
    if ratsnest:
        nets = {}
        for ref, p in ps.items():
            if p["bottom"]:
                continue
            for px0, py0, px1, py1, net, _ in p["pads"]:
                if not net or net == "GND" or net.startswith("unconnected"):
                    continue
                nets.setdefault(net, []).append(((px0 + px1) / 2, (py0 + py1) / 2, ref))
        for net, pts in nets.items():
            pts = list({(round(x, 2), round(y, 2)): (x, y) for x, y, _ in pts}.values())
            if len(pts) < 2:
                continue
            power = net in HIGH_CURRENT or net.lstrip("/") in [n.lstrip("/") for n in HIGH_CURRENT]
            seen, rest = [pts[0]], pts[1:]
            while rest:                                  # Prim's minimum spanning tree, as KiCad's ratsnest
                d, i, j = min((math.dist(seen[i], rest[j]), i, j) for i in range(len(seen)) for j in range(len(rest)))
                (ax0, ay0), (ax1, ay1) = seen[i], rest[j]
                if any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in ((ax0, ay0), (ax1, ay1))):
                    ax.plot([ax0, ax1], [ay0, ay1], color="#d62728" if power else "#1f5fbf",
                            lw=1.4 if power else 0.5, alpha=0.85 if power else 0.6)
                seen.append(rest.pop(j))
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.grid(True, lw=0.3, alpha=0.4)
    ax.set_title(title, fontsize=10)


def legend(ax, items):
    for name, col in items:
        ax.plot([], [], "s", color=col, alpha=0.6, label=name, markersize=9)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8, frameon=False)


def main(pcb, out, pcb_a):
    os.makedirs(out, exist_ok=True)
    b, ba = pcbnew.LoadBoard(pcb), pcbnew.LoadBoard(pcb_a)
    ps, pa = parts(b), parts(ba)
    inv = {v: k for k, v in ROLE.items()}
    chg = {ref: change(ref, p, pa) for ref, p in ps.items()}
    by_change = lambda ref: CHANGE_COL[chg[ref]]
    gcol = {}
    for _, roles, col in GROUPS:
        for r in roles:
            if r in ROLE:
                gcol[ROLE[r]] = col
    by_group = lambda ref: gcol.get(ref, "#d0d0d0")
    changes = [("new or changed part", CHANGE_COL["new"]), ("moved from its rev A spot", CHANGE_COL["moved"]),
               ("unchanged", CHANGE_COL["same"])]

    fig, ax = plt.subplots(figsize=(11, 13))
    draw(ax, b, ps, (-1, -1, W + 1, H + 1), by_change, title="mother_hat rev B top side: what changed from rev A")
    legend(ax, changes)
    fig.savefig(os.path.join(out, "placement_top.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(11, 13))
    draw(ax, b, ps, (-1, -1, W + 1, H + 1), by_change, side="B",
         title="mother_hat rev B bottom side, seen through the board from the top (unchanged from rev A)")
    legend(ax, changes)
    fig.savefig(os.path.join(out, "placement_bottom.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(16, 13))
    draw(ax, b, ps, POWER_AREA, by_group, title="Power area by group (rev B)")
    legend(ax, [(n, c) for n, _, c in GROUPS] + [("other", "#d0d0d0")])
    fig.savefig(os.path.join(out, "power_groups.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(16, 13))
    draw(ax, b, ps, POWER_AREA, by_group, ratsnest=True,
         title="Power area ratsnest (red: high-current nets, blue: signals; GND left out, it goes to the pours)")
    legend(ax, [(n, c) for n, _, c in GROUPS] + [("other", "#d0d0d0")])
    fig.savefig(os.path.join(out, "power_ratsnest.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)

    fig, axs = plt.subplots(1, 2, figsize=(22, 9.5))
    draw(axs[0], ba, pa, POWER_AREA, lambda ref: "#7f7f7f", title="Rev A as ordered (commit ed446e2)")
    draw(axs[1], b, ps, POWER_AREA, by_change, title="Rev B (red new or changed, orange moved, grey unchanged)")
    fig.savefig(os.path.join(out, "revA_vs_revB_power.png"), dpi=130, bbox_inches="tight")
    plt.close(fig)

    with open(os.path.join(out, "placement_changes.csv"), "w") as f:
        f.write("ref,role,change,footprint,value,x,y,rot,side,rev_a_x,rev_a_y,rev_a_rot\n")
        for ref in sorted(ps, key=lambda r: (r.rstrip("0123456789"), int("".join(c for c in r if c.isdigit()) or 0))):
            p, a = ps[ref], pa.get(ref)
            if chg[ref] == "same":
                continue
            ax_, ay_, ar_ = (f"{a['xy'][0]:.3f}", f"{a['xy'][1]:.3f}", f"{a['rot']:.0f}") if a else ("", "", "")
            f.write(f"{ref},{inv.get(ref, '')},{chg[ref]},{p['fp']},\"{p['value']}\",{p['xy'][0]:.3f},{p['xy'][1]:.3f},"
                    f"{p['rot']:.0f},{'B' if p['bottom'] else 'F'},{ax_},{ay_},{ar_}\n")
    gone = sorted(r for r in pa if r not in ps)
    n = {k: sum(1 for v in chg.values() if v == k) for k in CHANGE_COL}
    print(f"parts: {len(ps)} (new or changed {n['new']}, moved {n['moved']}, unchanged {n['same']}); "
          f"rev A references not on rev B: {gone}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
