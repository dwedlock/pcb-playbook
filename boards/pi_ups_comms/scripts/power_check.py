"""Power-path gate: DC resistance and via currents of every high-current path on the routed board.

    python power_check.py [board.kicad_pcb]        (plain python with numpy + opencv; calls KiCad python for the export)
Each path is solved as a resistor network on a raster of its net's real copper (zones refilled, tracks, vias as plated barrels,
THT pins tied across layers): R from the source pads to the sink pads, the worst via current and the peak current density per
layer. A path FAILS if R exceeds its limit, if it is open, or if any via carries more than VIA_MAX amps. Exit 1 on any FAIL.
The solver is the round-2 power review's rnet.py, turned into a function.
Copper model: JLC06161H-3313 (35 um outer, 15.2 um inner; heights from stackup.py), 20 um via plating.
"""
import json
import math
import os
import subprocess
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from design import ROLE   # noqa: E402

PRJ = os.path.dirname(HERE)
KPY = os.environ.get("KICAD_PYTHON", r"C:\Program Files\KiCad\10.0\bin\python.exe")
LAYERS = ["F", "In1", "In2", "In3", "In4", "B"]
NAME = {"F": "L1", "In1": "L2", "In2": "L3", "In3": "L4", "In4": "L5", "B": "L6"}
T = {"F": 0.035, "In1": 0.0152, "In2": 0.0152, "In3": 0.0152, "In4": 0.0152, "B": 0.035}
Z = {"F": 0.0, "In1": 0.13, "In2": 0.70, "In3": 0.83, "In4": 1.40, "B": 1.53}
RHO = 1.72e-5            # ohm*mm (copper)
PLATE = 0.020            # via barrel plating mm
VIA_MAX = 1.5            # A per 0.3 mm via
H = 0.06                 # raster mm

# (name, net, [(role, pad)] source, [(role, pad)] sink, amps, limit mOhm). Limits: ~1-2 % of the rail at full current;
# 8 mOhm where an IC's own 0.25-0.4 mm pins (TPS16630 IN, BQ24133 SW and PVCC, LM73606 VIN) are the narrowest copper.
# Rev B currents: the eFuse trips at 4.5 A; the BQ24133 limits the adapter to 3.0 A (ACSET) and charges at 2.1 A; with the Pi
# at 5 A the LM73606 draws up to 4.7 A from a 2S pack at 6 V (25.6 W at 90 %) through the battery FET Q4.
PATHS = [
    ("12 V in: J1 -> F1", "+12V_RAW", [("j_vin", "1")], [("f1", "1")], 4.5, 5.0),
    ("12 V: F1 -> Q1 source", "+12V_F", [("f1", "2")], [("q_rev", "1")], 4.5, 3.0),
    ("VIN_D: Q1 drain -> eFuse IN", "VIN_D", [("q_rev", "5")], [("u_efuse", "1"), ("u_efuse", "2"), ("u_efuse", "3")], 4.5, 8.0),
    ("VIN_EF: eFuse OUT -> selector FET", "VIN_EF", [("u_efuse", "18"), ("u_efuse", "19"), ("u_efuse", "20")],
     [("q_ac", "5"), ("q_ac", "6")], 4.5, 8.0),
    ("VIN_AC: selector FET -> RAC", "/VIN_AC", [("q_ac", "7"), ("q_ac", "8")], [("r_ac", "4")], 4.5, 3.0),
    ("SYS: RAC -> charger PVCC", "SYS", [("r_ac", "1")], [("u_chg", "2"), ("u_chg", "3")], 2.0, 12.0),
    ("SYS: RAC -> buck VIN", "SYS", [("r_ac", "1")], [("u_buck", "20"), ("u_buck", "21"), ("u_buck", "22")], 3.0, 15.0),
    ("SYS: battery FET -> buck VIN", "SYS", [("q_bat", "1"), ("q_bat", "2"), ("q_bat", "3")],
     [("u_buck", "20"), ("u_buck", "21"), ("u_buck", "22")], 4.7, 12.0),
    ("SW1: charger -> L1", "/SW1", [("u_chg", "24"), ("u_chg", "1")], [("l_chg", "1")], 2.5, 8.0),
    ("CHG_L: L1 -> RSR", "/CHG_L", [("l_chg", "2")], [("r_sr", "4")], 2.5, 3.0),
    ("BAT: RSR -> R14", "BAT", [("r_sr", "1")], [("r_shunt", "4")], 2.5, 5.0),
    ("BAT: R14 -> battery FET", "BAT", [("r_shunt", "4")], [("q_bat", "5"), ("q_bat", "6"), ("q_bat", "7"), ("q_bat", "8")], 4.7, 5.0),
    ("BATP_CONN: R14 -> J2", "BATP_CONN", [("r_shunt", "1")], [("j_bat", "1")], 4.7, 5.0),
    ("SW5: buck -> L2", "/SW5", [("u_buck", str(n)) for n in range(1, 6)], [("l_buck", "1")], 5.0, 5.0),
    ("+5V_BUCK: L2 -> ORing FET", "+5V_BUCK", [("l_buck", "2")], [("q_or", "1")], 5.0, 5.0),
    ("+5V: ORing FET -> header 2/4", "+5V", [("q_or", "5")], [("j_pi", "2"), ("j_pi", "4")], 5.0, 10.0),
    # feeders the router and the DRC repair close with thin tracks: loose limits (~1 % drop), but an open or a 0.2 mm detour fails
    ("+5V feed: ORing FET -> 3V3 buck", "+5V", [("q_or", "5")], [("u_3v3", "3")], 1.5, 40.0),       # TPS62A02 2 A out -> ~1.5 A in
    ("+5V feed: ORing FET -> LED row", "+5V", [("q_or", "5")], [(f"led{n}", "6") for n in range(8)], 0.4, 150.0),
    ("+3V3_H feed: L3 -> radios, GNSS", "+3V3_H", [("l_3v3", "2")], [("fb_bl", "1"), ("fb_me", "1"), ("u_gnss", "17")], 0.4, 100.0),
]


def solve(d, src_spec, snk_spec, amps, h=H):
    xs, ys = [], []
    for z in d["zones"]:
        for p in z["polys"]:
            xs += [q[0] for q in p["outline"]]; ys += [q[1] for q in p["outline"]]
    for t in d["tracks"]:
        xs += [t["x0"], t["x1"]]; ys += [t["y0"], t["y1"]]
    for v in d["vias"]:
        xs.append(v["x"]); ys.append(v["y"])
    for p in d["pads"]:
        for pl in p["layers"].values():
            for q in pl:
                xs += [a[0] for a in q["outline"]]; ys += [a[1] for a in q["outline"]]
    X0, Y0 = min(xs) - 1, min(ys) - 1
    W, Hh = int((max(xs) + 1 - X0) / h) + 1, int((max(ys) + 1 - Y0) / h) + 1
    SH = 4
    S = (1 << SH) / h

    def P(pts):
        return np.array([[int(round((x - X0) * S)), int(round((y - Y0) * S))] for x, y in pts], dtype=np.int32)

    def fill(img, polys):
        for p in polys:
            tmp = np.zeros_like(img)
            cv2.fillPoly(tmp, [P(p["outline"])], 1, lineType=cv2.LINE_8, shift=SH)
            for hole in p["holes"]:
                cv2.fillPoly(tmp, [P(hole)], 0, lineType=cv2.LINE_8, shift=SH)
            img |= tmp

    gy, gx = np.mgrid[0:Hh, 0:W]
    CX, CY = X0 + (gx + 0.5) * h, Y0 + (gy + 0.5) * h

    def seg(x0, y0, x1, y1, r):
        ix0, ix1 = max(int((min(x0, x1) - r - X0) / h) - 1, 0), int((max(x0, x1) + r - X0) / h) + 2
        iy0, iy1 = max(int((min(y0, y1) - r - Y0) / h) - 1, 0), int((max(y0, y1) + r - Y0) / h) + 2
        cx, cy = CX[iy0:iy1, ix0:ix1], CY[iy0:iy1, ix0:ix1]
        dx, dy = x1 - x0, y1 - y0
        L = dx * dx + dy * dy
        tt = np.zeros_like(cx) if L == 0 else np.clip(((cx - x0) * dx + (cy - y0) * dy) / L, 0, 1)
        return (iy0, iy1, ix0, ix1), np.hypot(cx - x0 - tt * dx, cy - y0 - tt * dy) <= r

    cu = {layer: np.zeros((Hh, W), np.uint8) for layer in LAYERS}
    for z in d["zones"]:
        fill(cu[z["layer"]], z["polys"])
    for t in d["tracks"]:
        (a, b_, c, e), m = seg(t["x0"], t["y0"], t["x1"], t["y1"], t["w"] / 2)
        cu[t["layer"]][a:b_, c:e] |= m.astype(np.uint8)
    padmask = {}
    for p in d["pads"]:
        for layer, pl in p["layers"].items():
            m = np.zeros((Hh, W), np.uint8)
            fill(m, pl)
            cu[layer] |= m
            k = (p["ref"], p["num"], layer)
            padmask[k] = padmask.get(k, np.zeros((Hh, W), np.uint8)) | m
    for v in d["vias"]:
        for layer in v["flashed"]:
            (a, b_, c, e), m = seg(v["x"], v["y"], v["x"], v["y"], v["dia"] / 2)
            cu[layer][a:b_, c:e] |= m.astype(np.uint8)
    idx, N = {}, 0
    for layer in LAYERS:
        ii = np.full((Hh, W), -1, np.int64)
        k = int(cu[layer].sum())
        ii[cu[layer] > 0] = np.arange(N, N + k)
        idx[layer] = ii
        N += k
    eu, ev, eg = [], [], []
    for layer in LAYERS:
        g = T[layer] / RHO
        ii = idx[layer]
        for a, b_ in ((ii[:, :-1], ii[:, 1:]), (ii[:-1, :], ii[1:, :])):
            m = (a >= 0) & (b_ >= 0)
            eu.append(a[m]); ev.append(b_[m]); eg.append(np.full(int(m.sum()), g))
    GBIG = 1e5
    via_info = []
    for v in d["vias"]:
        (a, b_, c, e), m = seg(v["x"], v["y"], v["x"], v["y"], v["dia"] / 2)
        lay = []
        for layer in LAYERS[LAYERS.index(v["top"]):LAYERS.index(v["bot"]) + 1]:
            cells = idx[layer][a:b_, c:e][m]
            cells = cells[cells >= 0]
            if len(cells) == 0:
                continue
            node = N; N += 1
            eu.append(np.full(len(cells), node)); ev.append(cells); eg.append(np.full(len(cells), GBIG))
            lay.append((layer, node))
        for (l1, n1), (l2, n2) in zip(lay, lay[1:]):
            area = math.pi * ((v["drill"] / 2 + PLATE) ** 2 - (v["drill"] / 2) ** 2)
            eu.append(np.array([n1])); ev.append(np.array([n2])); eg.append(np.array([area / (RHO * (Z[l2] - Z[l1]))]))
        via_info.append((v, lay))
    pin_nodes = {}
    for p in d["pads"]:
        if p["drill"] > 0 and len(p["layers"]) > 1:
            node = N; N += 1
            pin_nodes[(p["ref"], p["num"])] = node
            for layer in p["layers"]:
                cells = idx[layer][padmask[(p["ref"], p["num"], layer)] > 0]
                cells = cells[cells >= 0]
                eu.append(np.full(len(cells), node)); ev.append(cells); eg.append(np.full(len(cells), GBIG))
    eu, ev, eg = np.concatenate(eu), np.concatenate(ev), np.concatenate(eg)

    def terms(spec):
        out = []
        for ref, num in spec:
            if (ref, num) in pin_nodes:
                out.append(np.array([pin_nodes[(ref, num)]]))
                continue
            for layer in LAYERS:
                k = (ref, num, layer)
                if k in padmask:
                    cells = idx[layer][padmask[k] > 0]
                    out.append(cells[cells >= 0])
        return np.unique(np.concatenate(out)) if out else np.array([], np.int64)

    src, snk = terms(src_spec), terms(snk_spec)
    if len(src) == 0 or len(snk) == 0:
        return {"error": "terminal pad not found"}
    lab = np.arange(N)
    for _ in range(100000):
        mn = np.minimum(lab[eu], lab[ev])
        new = lab.copy()
        np.minimum.at(new, eu, mn); np.minimum.at(new, ev, mn)
        new = new[new]
        if np.array_equal(new, lab):
            break
        lab = new
    if not (set(lab[src].tolist()) & set(lab[snk].tolist())):
        return {"open": True}
    comp = lab == lab[src[0]]
    fixed = np.zeros(N, bool); fixed[src] = True; fixed[snk] = True
    Vfix = np.zeros(N); Vfix[src] = 1.0
    free = comp & ~fixed
    deg = np.bincount(eu, eg, N) + np.bincount(ev, eg, N)

    def Lmul(x):
        y = deg * x
        y -= np.bincount(eu, eg * x[ev], N)
        y -= np.bincount(ev, eg * x[eu], N)
        return y

    rhs = -Lmul(Vfix); rhs[~free] = 0
    x = np.zeros(N)
    Minv = np.where(free, 1.0 / np.maximum(deg, 1e-30), 0.0)
    r = rhs.copy()
    z = Minv * r; p = z.copy(); rz = r @ z
    nrm0 = math.sqrt(rhs @ rhs) or 1.0
    for _ in range(40000):
        Ap = np.where(free, Lmul(p), 0)
        al = rz / (p @ Ap)
        x += al * p; r -= al * Ap
        if math.sqrt(r @ r) < 1e-9 * nrm0:
            break
        z = Minv * r; rz2 = r @ z
        p = z + (rz2 / rz) * p; rz = rz2
    V = np.where(free, x, Vfix)
    Iu = eg * (V[eu] - V[ev])
    I_src = np.bincount(eu, Iu, N)[src].sum() - np.bincount(ev, Iu, N)[src].sum()
    R = 1.0 / I_src
    scale = amps / I_src
    vias = []
    for v, lay in via_info:
        best = 0.0
        for (l1, n1), (l2, n2) in zip(lay, lay[1:]):
            area = math.pi * ((v["drill"] / 2 + PLATE) ** 2 - (v["drill"] / 2) ** 2)
            best = max(best, abs(V[n1] - V[n2]) * scale * area / (RHO * (Z[l2] - Z[l1])))
        if best > 0.05:
            vias.append((round(best, 2), round(v["x"], 2), round(v["y"], 2)))
    vias.sort(reverse=True)
    return {"R_mohm": R * 1000, "vias": vias}


def main(board):
    refs = {role: ROLE[role] for role in ROLE}
    nets = sorted({p[1] for p in PATHS})
    js = os.path.join(os.environ.get("TMP", PRJ), "power_geom.json")
    r = subprocess.run([KPY, os.path.join(HERE, "power_geom.py"), board, js, ",".join(nets)], capture_output=True, text=True)
    if r.returncode != 0:
        print("power_geom failed:", r.stderr[-800:])
        return 2
    G = json.load(open(js))
    fails = 0
    print(f"{'path':36s} {'R mOhm':>8s} {'limit':>6s} {'drop mV':>8s} {'loss mW':>8s} {'worst via A':>12s}  result")
    for name, net, src, snk, amps, lim in PATHS:
        res = solve(G[net], [(refs[a], b) for a, b in src], [(refs[a], b) for a, b in snk], amps)
        if res.get("open") or res.get("error"):
            print(f"{name:36s} {'OPEN' if res.get('open') else res['error']:>8s} {lim:6.1f}  FAIL")
            fails += 1
            continue
        R, v = res["R_mohm"], res["vias"]
        worst = v[0][0] if v else 0.0
        ok = R <= lim and worst <= VIA_MAX
        fails += not ok
        print(f"{name:36s} {R:8.2f} {lim:6.1f} {amps * R:8.1f} {amps * amps * R:8.0f} {worst:12.2f}  {'ok' if ok else 'FAIL'}"
              + ("" if worst <= VIA_MAX else f"  via at ({v[0][1]},{v[0][2]})"))
    print("POWER CHECK:", "PASS" if not fails else f"{fails} path(s) FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(PRJ, "mother_hat.kicad_pcb")))
