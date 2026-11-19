"""Power gate (list 9 item 13, reworked in list 10 part A; first project's briefing step 7): DC drop, loss and via current of every
high-current path on a gate B board (cs_core, or cs_io through run.py). Each path is solved as a resistor network on a
raster of its net's real copper (zone fills as stored by the pipeline's last kicad-cli refill, tracks, vias as plated
barrels, THT pins tied across layers), with the path's worst-case currents injected at its sinks and its source held at
0 V, so a path with several sinks (a rail's shared escape and vias) sees the rail total. A path FAILS if:
  - a sink's drop exceeds the path's limit (docs/POWER_BUDGET_revA.md section 8: each current and each limit there is
    cited to the budget's rail table or a datasheet),
  - the source and a sink are not joined (OPEN), or any terminal pad lies outside the copper component of the others
    (an open THT pin, or a pad joined only outside the cropped raster: the crop needs another point),
  - a via carries more than VIA_A per 0.3 mm of drill (1.5 A per 0.3 mm via, scaled by the drill circumference),
  - the solver did not converge, or the current out of the source differs from the sum of the sink currents,
  - a terminal pad is in two terminal groups, or a zone of the path's net has no fill (power_geom: an unfilled zone
    would be left out of the raster, list 11),
  - a track run heats more than HEAT_FAIL_C (IPC check 5, IPC-2152; docs/11-ipc-rules.md, the owner 2026-11-03): each run
    of the net's tracks (one layer, one width, joined end to end; where three or more meet on a pad or a via, each
    one's run ends there) carries the current the solve puts through it
    (the voltage across a segment over its resistance, the largest of the run's segments), and IPC-2221's
    conductor formula (I = k dT^0.44 A^0.725; k 0.048 outer, 0.024 inner: conservative next to planes, which
    IPC-2152 shows run cooler) gives its rise. Over HEAT_WARN_C (10) it is listed; over HEAT_FAIL_C (20) on a run of
    HEAT_MIN_LEN_MM (3 mm) or more it fails (a shorter neck between wider copper sheds its heat into them).
    board.py IPC_ACCEPT["heating"] takes a net (the owner's reason); IPC_CHECKS = "report" lists without failing.
Each path is solved twice (list 11 item 19): on the crop round its terminals, and again on the net's whole copper (a
coarser raster), because a parallel loop of the net outside the crop can carry current the crop cannot see (a via in
it over its limit); the path fails if either solve does. Where the crop already holds all of the net's copper
(cs_io's paths are cropped to the whole board) the second solve would repeat the first on a coarser grid, and is
skipped (the output says so). A raster coarser than H0 is solved at two grid offsets and the
worse result kept. Copper at 70 degC (SCOPE's maximum ambient): rho = 1.724e-5 ohm*mm x 1.196. Exit 1 on any FAIL.

    python power_gate.py [board.kicad_pcb]      system python with numpy + Pillow; calls KiCad's python (toolpaths) to
    python run.py power_gate [board]            export the copper (power_geom.py); writes gateB/power_gate.json / .txt
                                                and gateB/power_geom.json (the copper it solved, for checking)
Raster: each layer is sampled at SUB x SUB points per cell (an exact point-in-copper test: Pillow rounds polygon edges
to whole pixels), the cells' copper fraction weights each edge's conductance (the mean of the two cells), and the cell
is the narrowest track in the crop / 8 where MAX_CELLS allows. At that size a track reads +0.2 to +7.3 % of
rho*L/(w*t) (test_power_gate.py: a 0.2 mm track in 10 directions at 3 grid offsets, most within +3.5 %; the old binary
raster read up to 20 % low). A raster coarser than that (MAX_CELLS, the GND plane paths' 0.2 mm, the whole-net
re-solve) is not always high: a neck a cell or two wide, or a track's join into a pour, can read about 6-10 % low at
one grid offset, so those rasters are solved at two offsets (half a cell apart) and the worse kept
(test_power_gate.py: a pour neck).
The stack-up (copper thickness, dielectric heights) is read from the board's (stackup ...) block.
Ported from pcb-ai-playbook reference/scripts/power_check.py (the round-2 power review's rnet.py)."""
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

# one BLAS thread a process, set before numpy loads: the solve's dot products gain nothing from more, and with the paths
# side by side (solve_all) each worker's idle OpenBLAS threads spun on the cores the other solves needed (cs_probe's
# 8-layer gate, 2026-11-05: 4 workers x 4 threads all running, each solve's own thread at a fifth of a core, over 2 h
# where one process in turn took 73 min)
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np                         # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:                        # run.py puts the board's own placement first
    sys.path.append(HERE)
import placement as _PL                         # noqa: E402
import toolpaths                                # noqa: E402
import ipc_rules as IPC                         # noqa: E402

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(HERE))
BOARD = BC.NAME
PL_H = _PL.H                                    # board height (mm): board frame (y up) -> KiCad page (gen_pcb.K)
RHO_20 = 1.724e-5        # ohm*mm, annealed copper (IACS) at 20 degC
TEMP_C = float(BC.get("MAX_AMBIENT_C", 70.0))   # SCOPE: maximum ambient (board.py)
RHO = RHO_20 * (1 + 0.00393 * (TEMP_C - 20.0))   # x1.196
PLATE = 0.018            # via barrel plating mm: JLC's average hole plating (list 12: not a minimum; was the
                         # playbook's 20 um)
VIA_A = 1.5              # A per 0.3 mm of via drill (briefing step 7), scaled by the drill circumference
CROP = 6.0               # mm of copper kept round a path's terminals
HEAT_WARN_C = float(BC.get("HEAT_WARN_C", 10.0))     # IPC check 5: a track run's rise listed above this (degC) ...
HEAT_FAIL_C = float(BC.get("HEAT_FAIL_C", 20.0))     # ... and failed above this ...
HEAT_MIN_LEN_MM = 3.0                                # ... on a run at least this long
MAX_CELLS_NET = 150000   # raster cells per layer at most for the whole-net re-solve (list 11 item 19)
MAX_CELLS = 1200000      # raster cells per layer at most (the raster coarsens past it, which mostly reads high: the
                         # whole-net raster read below the crop result on 12 of 65 vias in list 11, hence both solves)
H0 = 0.05                # mm, the coarsest raster before MAX_CELLS
W_CELLS = 8              # cells across the narrowest track in the crop (h = its width / 8, down to H_MIN)
H_MIN = 0.0125
SUB = 8                  # samples per cell side for the copper fraction
FMIN = 0.05              # cells with less copper than this are left out (conservative)
GBIG = 1e5               # S: pad / via-pad / THT-barrel ties (equipotential metal)
TOL = 1e-9               # conjugate-gradient tolerance (relative residual)
MAX_IT = 200000
KCL_TOL = 1e-3           # |I_src - sum(I_sink)| / sum(I_sink) at most


from power_path_defs import S, P          # noqa: E402,F401  path helpers (a board's power_paths.py uses them)
try:
    import power_paths as _BOARD_PATHS     # the board's own paths: <board>/scripts/power_paths.py
except ImportError:
    _BOARD_PATHS = None
PATHS = {BOARD: list(getattr(_BOARD_PATHS, "PATHS", []))}     # keyed by board, as the gate B record reads it


def via_limit(drill):
    return VIA_A * drill / 0.3


def read_stack(board):
    """Copper layers (name, thickness) and the z of each copper layer's mid-plane, from the board's (stackup ...)."""
    txt = open(board, encoding="utf-8").read()
    i = txt.find("(stackup")
    if i < 0:
        raise SystemExit(f"power gate: {os.path.basename(board)} has no (stackup ...) block")
    blk = txt[i:txt.find("(copper_finish", i)]
    z, names, t, zs = 0.0, [], [], []
    for m in re.finditer(r'\(layer\s+"([^"]+)"\s*\(type\s+"([^"]+)"\)(?:\s*\(thickness\s+([0-9.]+)\))?', blk):
        name, typ, th = m.group(1), m.group(2), float(m.group(3) or 0)
        if "Mask" in typ or "Silk" in typ or "Paste" in typ:
            continue
        if typ == "copper":
            names.append(name); t.append(th); zs.append(z + th / 2)
        z += th
    return {"layers": names, "t": t, "z": zs}


# ------------------------------------------------------------------------------------------------ raster
class Raster:
    def __init__(self, X0, Y0, h, W, Hh):
        self.X0, self.Y0, self.h, self.W, self.Hh = X0, Y0, h, W, Hh
        self.ds = h / SUB

    def box(self, x0, y0, x1, y1):
        """Cell index box (ix0, iy0, ix1, iy1) covering a KiCad-mm box, clipped; None when outside."""
        h = self.h
        ix0, iy0 = max(int(math.floor((x0 - self.X0) / h)), 0), max(int(math.floor((y0 - self.Y0) / h)), 0)
        ix1, iy1 = min(int(math.floor((x1 - self.X0) / h)) + 1, self.W), min(int(math.floor((y1 - self.Y0) / h)) + 1, self.Hh)
        return None if ix1 <= ix0 or iy1 <= iy0 else (ix0, iy0, ix1, iy1)

    def samples(self, b):
        """Sample-centre coordinates (x row, y column vectors) of a cell box."""
        ix0, iy0, ix1, iy1 = b
        xs = self.X0 + ix0 * self.h + (np.arange((ix1 - ix0) * SUB) + 0.5) * self.ds
        ys = self.Y0 + iy0 * self.h + (np.arange((iy1 - iy0) * SUB) + 0.5) * self.ds
        return xs, ys

    def poly(self, rings):
        """Sample mask of one polygon (outline + holes, even-odd), in its own cell box: (box, bool[ny, nx])."""
        pts = [q for r in rings for q in r]
        if len(rings[0]) < 3:
            return None
        b = self.box(min(q[0] for q in pts), min(q[1] for q in pts), max(q[0] for q in pts), max(q[1] for q in pts))
        if b is None:
            return None
        xs, ys = self.samples(b)
        ax, ay, bx, by = [], [], [], []
        for r in rings:
            if len(r) < 3:
                continue
            a = np.asarray(r, float)
            c = np.roll(a, -1, axis=0)
            ax.append(a[:, 0]); ay.append(a[:, 1]); bx.append(c[:, 0]); by.append(c[:, 1])
        ax, ay, bx, by = map(np.concatenate, (ax, ay, bx, by))
        m = np.zeros((len(ys), len(xs)), bool)
        x0s = xs[0]
        for j, y in enumerate(ys):
            hit = (ay <= y) != (by <= y)
            if not hit.any():
                continue
            xc = ax[hit] + (y - ay[hit]) * (bx[hit] - ax[hit]) / (by[hit] - ay[hit])
            xc.sort()
            if len(xc) % 2:                      # a vertex exactly on the sample row: even-odd needs pairs
                xc = xc[:-1]
            d = np.zeros(len(xs) + 1, np.int32)
            lo = np.clip(np.ceil((xc[0::2] - x0s) / self.ds), 0, len(xs)).astype(int)
            hi = np.clip(np.ceil((xc[1::2] - x0s) / self.ds), 0, len(xs)).astype(int)
            np.add.at(d, lo, 1); np.add.at(d, hi, -1)
            m[j] = np.cumsum(d[:-1]) > 0
        return b, m

    def capsule(self, x0, y0, x1, y1, r):
        """Sample mask of a track (or a disc when the ends coincide), built in row chunks over each chunk's own span
        (a long diagonal track would otherwise need its whole bounding box in floats)."""
        b = self.box(min(x0, x1) - r, min(y0, y1) - r, max(x0, x1) + r, max(y0, y1) + r)
        if b is None:
            return None
        xs, ys = self.samples(b)
        m = np.zeros((len(ys), len(xs)), bool)
        dx, dy = x1 - x0, y1 - y0
        LL = dx * dx + dy * dy
        for j0 in range(0, len(ys), 128):
            yy = ys[j0:j0 + 128]
            if LL == 0 or dy == 0:
                xa, xb = min(x0, x1) - r, max(x0, x1) + r
            else:                                # the axis' x over this chunk's y range, widened by the radius
                ax_ = x0 + np.clip([(yy[0] - r - y0) / dy, (yy[-1] + r - y0) / dy], 0, 1) * dx
                xa, xb = min(ax_) - r, max(ax_) + r
            c0 = max(int(np.searchsorted(xs, xa)) - 1, 0)
            c1 = min(int(np.searchsorted(xs, xb)) + 1, len(xs))
            if c1 <= c0:
                continue
            gx, gy = np.meshgrid(xs[c0:c1], yy)
            tt = np.zeros_like(gx) if LL == 0 else np.clip(((gx - x0) * dx + (gy - y0) * dy) / LL, 0, 1)
            m[j0:j0 + len(yy), c0:c1] = np.hypot(gx - x0 - tt * dx, gy - y0 - tt * dy) <= r
        return b, m

    @staticmethod
    def frac(m):
        ny, nx = m.shape
        return m.reshape(ny // SUB, SUB, nx // SUB, SUB).mean(axis=(1, 3))


def _or(dst, item):
    if item is not None:
        (ix0, iy0, ix1, iy1), m = item
        dst[iy0 * SUB:iy1 * SUB, ix0 * SUB:ix1 * SUB] |= m


def _cells_of(item, rs, idx, need=0.5):
    """Raster cells (node ids) a pad or via disc covers: coverage >= need, or its best cell when none reaches it."""
    if item is None:
        return np.array([], np.int64)
    (ix0, iy0, ix1, iy1), m = item
    f = Raster.frac(m)
    ii = idx[iy0:iy1, ix0:ix1]
    sel = (f >= need) & (ii >= 0)
    if not sel.any():
        k = np.argmax(np.where(ii >= 0, f, -1))
        if f.flat[k] <= 0 or ii.flat[k] < 0:
            return np.array([], np.int64)
        return np.array([ii.flat[k]], np.int64)
    return ii[sel]


def _labels(N, eu, ev):
    lab = np.arange(N)
    for _ in range(100000):
        mn = np.minimum(lab[eu], lab[ev])
        new = lab.copy()
        np.minimum.at(new, eu, mn); np.minimum.at(new, ev, mn)
        new = new[new]
        if np.array_equal(new, lab):
            return lab
        lab = new
    return lab


def net_box(d):
    """KiCad-mm bounding box of a net's whole copper export."""
    xs, ys = [], []
    for z in d["zones"]:
        for poly in z["polys"]:
            xs += [q[0] for q in poly["outline"]]; ys += [q[1] for q in poly["outline"]]
    for t in d["tracks"]:
        xs += [t["x0"], t["x1"]]; ys += [t["y0"], t["y1"]]
    for v in d["vias"]:
        xs.append(v["x"]); ys.append(v["y"])
    for p in d["pads"]:
        for pl in p["layers"].values():
            for poly in pl:
                xs += [q[0] for q in poly["outline"]]; ys += [q[1] for q in poly["outline"]]
    return min(xs), min(ys), max(xs), max(ys)


def crop_box(term, path):
    """KiCad-mm crop of a path: its terminal pads + CROP, and the path's `extra` board-frame points."""
    xs = [q[0] for p in term for pl in p["layers"].values() for poly in pl for q in poly["outline"]]
    ys = [q[1] for p in term for pl in p["layers"].values() for poly in pl for q in poly["outline"]]
    xs += [20.0 + x for x, _ in path["extra"]]
    ys += [20.0 + PL_H - y for _, y in path["extra"]]
    return min(xs) - CROP, min(ys) - CROP, max(xs) + CROP, max(ys) + CROP


def crop_holds_net(d, path):
    """True when the path's crop already holds all of the net's copper (+ the 1 mm the whole-net raster adds): the
    whole-net re-solve would solve the same copper on a coarser grid, so it is skipped (cs_io: every path is cropped to
    the whole board)."""
    terms = [r for r in path["src"]] + [t for _, ts, _ in path["sinks"] for t in ts]
    term = [p for p in d["pads"] for role, num in terms if p["role"] == role and (num == "*" or p["num"] == num)]
    if not term:
        return False
    X0, Y0, X1, Y1 = crop_box(term, path)
    a0, b0, a1, b1 = net_box(d)
    return X0 <= a0 - 1 and Y0 <= b0 - 1 and X1 >= a1 + 1 and Y1 >= b1 + 1


def drop_map(out_dir, path, layers, idx, V, rs, whole):
    """PG_MAP=<folder> (a trial's look at where a path drops its millivolts): one PNG per copper layer of the solved
    raster, each cell coloured by its drop below the source (blue 0 to red at the path's limit, white and grey above it),
    every other 5 mV band darker, board frame grid every 5 mm. Diagnostic only; the gate's result does not depend on it."""
    from PIL import Image, ImageDraw
    os.makedirs(out_dir, exist_ok=True)
    lim = path["limit_mv"]
    tag = re.sub(r"[^A-Za-z0-9]+", "_", path["name"].split(":")[0]) + ("_whole" if whole else "")
    arrays = {}                                       # also <tag>.npz: each layer's mV raster (NaN off copper), KiCad mm
    for k, lay in enumerate(layers):
        ii = idx[k]
        if not (ii >= 0).any():
            continue
        mv = np.where(ii >= 0, -V[np.maximum(ii, 0)] * 1000.0, np.nan)
        top = max(lim, float(np.nanmax(-V) * 1000.0))
        f = np.clip(np.nan_to_num(mv / top, nan=0.0), 0, 1)
        rgb = np.zeros(mv.shape + (3,), np.uint8)
        rgb[..., 0] = (255 * f).astype(np.uint8); rgb[..., 2] = (255 * (1 - f)).astype(np.uint8)
        rgb[..., 1] = (120 * (1 - abs(2 * f - 1))).astype(np.uint8)
        band = (np.nan_to_num(mv, nan=0.0) // 5).astype(int) % 2 == 1          # 5 mV bands, every other one darker
        rgb[band] = (rgb[band] * 0.6).astype(np.uint8)
        over = np.nan_to_num(mv, nan=0.0) > lim
        rgb[over & ~band] = 255
        rgb[over & band] = 190
        rgb[np.isnan(mv)] = 20
        im = Image.fromarray(rgb, "RGB")
        sc = max(1, math.ceil(10 * rs.h))              # at least 10 px per mm
        im = im.resize((im.width * sc, im.height * sc), Image.NEAREST)
        d = ImageDraw.Draw(im)
        for gx in range(int(rs.X0 // 5 * 5), int(rs.X0 + rs.W * rs.h) + 1, 5):
            X = (gx - rs.X0) / rs.h * sc
            d.line([(X, 0), (X, im.height)], fill=(90, 90, 90)); d.text((X + 2, 2), str(round(gx - 20)), fill=(255, 255, 0))
        for gy in range(int(rs.Y0 // 5 * 5), int(rs.Y0 + rs.Hh * rs.h) + 1, 5):
            Y = (gy - rs.Y0) / rs.h * sc
            d.line([(0, Y), (im.width, Y)], fill=(90, 90, 90)); d.text((2, Y + 2), str(round(20 + PL_H - gy)), fill=(255, 255, 0))
        d.text((10, im.height - 14), f"{path['name'][:60]} {lay}: max {np.nanmax(mv):.1f} mV, limit {lim} (white above), 5 mV bands",
               fill=(255, 255, 255))
        im.save(os.path.join(out_dir, f"{tag}_{k + 1}_{lay}.png"))
        arrays[lay] = mv.astype(np.float32)
    np.savez_compressed(os.path.join(out_dir, f"{tag}.npz"), X0=rs.X0, Y0=rs.Y0, h=rs.h, **arrays)


def solve(d, stack, path, whole=False, off=0.0):
    """One path on one net's copper `d` (power_geom.py export). Returns a result dict (see main). whole: the raster
    covers the net's whole copper (coarser: MAX_CELLS_NET); off: the grid offset, in cells."""
    layers, CT, Z = stack["layers"], stack["t"], stack["z"]
    L = len(layers)
    li = {n: k for k, n in enumerate(layers)}
    pads = d["pads"]

    def find(terms):
        out, missing = [], []
        for role, num in terms:
            m = [p for p in pads if p["role"] == role and (num == "*" or p["num"] == num)]
            (out.extend(m) if m else missing.append(f"{role}.{num}"))
        return out, missing
    src, miss = find(path["src"])
    sinks = []
    for label, terms, amps in path["sinks"]:
        ps, m2 = find(terms)
        miss += m2
        sinks.append((label, ps, amps))
    if miss:
        return {"error": "terminal pad not found on the net: " + ", ".join(miss)}
    seen = {}
    for gi, g in enumerate([src] + [ps for _, ps, _ in sinks]):
        for p in g:
            if seen.setdefault(id(p), gi) != gi:
                return {"error": f"terminal {p['ref']}.{p['num']} is in two terminal groups"}
    term = src + [p for _, ps, _ in sinks for p in ps]
    X0, Y0, X1, Y1 = crop_box(term, path)
    if whole:
        a0, b0, a1, b1 = net_box(d)
        X0, Y0, X1, Y1 = min(X0, a0 - 1), min(Y0, b0 - 1), max(X1, a1 + 1), max(Y1, b1 + 1)
    wmin = min([t["w"] for t in d["tracks"]
                if X0 <= max(t["x0"], t["x1"]) and min(t["x0"], t["x1"]) <= X1 and Y0 <= max(t["y0"], t["y1"])
                and min(t["y0"], t["y1"]) <= Y1] or [1.0])
    h = max(min(H0, wmin / W_CELLS), H_MIN, path.get("h") or 0)
    cap = MAX_CELLS_NET if whole else MAX_CELLS
    while ((X1 - X0) / h) * ((Y1 - Y0) / h) > cap:
        h *= 1.1
    # the grid is fixed to the board, not to the terminals; `off` shifts it by a fraction of a cell
    X0, Y0 = math.floor(X0 / h) * h - off * h, math.floor(Y0 / h) * h - off * h
    W, Hh = int((X1 - X0) / h) + 1, int((Y1 - Y0) / h) + 1
    rs = Raster(X0, Y0, h, W, Hh)
    # ---- copper fraction per layer (zones, tracks, pads, via pads unioned at the sample level)
    pad_items = {}                     # (pad index, layer) -> sample item
    via_items = []
    cov = []
    for k, lay in enumerate(layers):
        m = np.zeros((Hh * SUB, W * SUB), bool)
        for z in d["zones"]:
            if z["layer"] == lay:
                for poly in z["polys"]:
                    _or(m, rs.poly([poly["outline"]] + poly["holes"]))
        for t in d["tracks"]:
            if t["layer"] == lay:
                _or(m, rs.capsule(t["x0"], t["y0"], t["x1"], t["y1"], t["w"] / 2))
        for i, p in enumerate(pads):
            for poly in p["layers"].get(lay, []):
                it = rs.poly([poly["outline"]] + poly["holes"])
                if it is not None:
                    _or(m, it)
                    pad_items.setdefault((i, k), []).append(it)
        for vi, v in enumerate(d["vias"]):
            if lay in v["flashed"]:
                it = rs.capsule(v["x"], v["y"], v["x"], v["y"], v["dia"] / 2)
                _or(m, it)
                via_items.append((vi, k, it))
        cov.append(Raster.frac(m).astype(np.float32))
        del m
    # ---- nodes and edges
    idx, N = [], 0
    for k in range(L):
        ii = np.full((Hh, W), -1, np.int64)
        on = cov[k] >= FMIN
        n = int(on.sum())
        ii[on] = np.arange(N, N + n)
        idx.append(ii)
        N += n
    eu, ev, eg = [], [], []
    for k in range(L):
        g0 = CT[k] / RHO
        ii, f = idx[k], cov[k]
        for (a, b_), (fa, fb) in (((ii[:, :-1], ii[:, 1:]), (f[:, :-1], f[:, 1:])),
                                  ((ii[:-1, :], ii[1:, :]), (f[:-1, :], f[1:, :]))):
            sel = (a >= 0) & (b_ >= 0)
            # the mean copper fraction of the two cells weights the edge (test_power_gate.py: a track never reads low;
            # W_CELLS cells across it read +0.2 to +7.3 % at any angle and grid offset, mostly within +3.5 %)
            eu.append(a[sel]); ev.append(b_[sel]); eg.append(g0 * (fa[sel].astype(float) + fb[sel]) / 2)
    n_copper = N
    via_nodes = {}
    for vi, k, it in via_items:
        cells = _cells_of(it, rs, idx[k])
        if len(cells):
            node = N; N += 1
            eu.append(np.full(len(cells), node)); ev.append(cells); eg.append(np.full(len(cells), GBIG))
            via_nodes.setdefault(vi, []).append((k, node))
    via_info = []
    for vi, lay in via_nodes.items():
        v = d["vias"][vi]
        lay.sort()
        area = math.pi * ((v["drill"] / 2 + PLATE) ** 2 - (v["drill"] / 2) ** 2)
        for (k1, n1), (k2, n2) in zip(lay, lay[1:]):
            eu.append(np.array([n1])); ev.append(np.array([n2])); eg.append(np.array([area / (RHO * (Z[k2] - Z[k1]))]))
        via_info.append((v, lay, area))
    pad_node = {}                       # pad index -> its node (pad metal, and a THT pin's barrel across its layers)
    by_pad = {}
    for (pi, k), its in pad_items.items():
        for it in its:
            c = _cells_of(it, rs, idx[k])
            if len(c):
                by_pad.setdefault(pi, []).append(c)
    for i, cs in by_pad.items():
        node = N; N += 1
        pad_node[i] = node
        for c in cs:
            eu.append(np.full(len(c), node)); ev.append(c); eg.append(np.full(len(c), GBIG))
    eu, ev, eg = np.concatenate(eu), np.concatenate(ev), np.concatenate(eg)
    pid = {id(p): i for i, p in enumerate(pads)}
    # ---- every terminal pad in one copper component (no terminal ties between pads of a group)
    lab = _labels(N, eu, ev)
    tnodes = {}
    for p in term:
        i = pid[id(p)]
        if i not in pad_node:
            return {"error": f"terminal {p['ref']}.{p['num']} has no copper in the raster"}
        tnodes[i] = pad_node[i]
    s0 = pad_node[pid[id(src[0])]]
    out_pads = sorted({f"{p['ref']}.{p['num']}" for p in term if lab[tnodes[pid[id(p)]]] != lab[s0]})
    geo = dict(crop_kicad_mm=[round(X0, 2), round(Y0, 2), round(X1, 2), round(Y1, 2)], raster_mm=round(h, 4),
               narrowest_track_mm=round(wmin, 3), copper_cells=n_copper, vias=len(via_info), whole_net=whole,
               grid_offset_cells=off)
    if out_pads:
        snk_nodes = {lab[tnodes[pid[id(p)]]] for _, ps, _ in sinks for p in ps}
        is_open = lab[s0] not in snk_nodes or any(all(lab[tnodes[pid[id(p)]]] != lab[s0] for p in ps) for _, ps, _ in sinks)
        return {"open": bool(is_open), "error": ("OPEN: " if is_open else "") +
                "terminal pad(s) outside the source's copper component: " + ", ".join(out_pads), "geometry": geo}
    # ---- terminal super-nodes: the source group held at 0 V, each sink group draws its current
    T = N
    groups = [src] + [ps for _, ps, _ in sinks]
    for g in groups:
        for p in g:
            eu = np.append(eu, T); ev = np.append(ev, tnodes[pid[id(p)]]); eg = np.append(eg, GBIG)
        T += 1
    Ntot = T
    src_node, snk_nodes = N, list(range(N + 1, Ntot))
    comp = _labels(Ntot, eu, ev)
    comp = comp == comp[src_node]
    J = np.zeros(Ntot)
    for (label, ps, amps), node in zip(sinks, snk_nodes):
        J[node] = -amps
    free = comp.copy(); free[src_node] = False
    deg = np.bincount(eu, eg, Ntot) + np.bincount(ev, eg, Ntot)

    def Lmul(x):
        y = deg * x
        y -= np.bincount(eu, eg * x[ev], Ntot)
        y -= np.bincount(ev, eg * x[eu], Ntot)
        return y
    rhs = np.where(free, J, 0.0)
    x = np.zeros(Ntot)
    Minv = np.where(free, 1.0 / np.maximum(deg, 1e-30), 0.0)
    r = rhs.copy()
    z = Minv * r; p_ = z.copy(); rz = r @ z
    nrm0 = math.sqrt(rhs @ rhs) or 1.0
    it, conv = 0, False
    for it in range(1, MAX_IT + 1):
        Ap = np.where(free, Lmul(p_), 0)
        al = rz / (p_ @ Ap)
        x += al * p_; r -= al * Ap
        if math.sqrt(r @ r) < TOL * nrm0:
            conv = True
            break
        z = Minv * r; rz2 = r @ z
        p_ = z + (rz2 / rz) * p_; rz = rz2
    V = np.where(free, x, 0.0)
    if os.environ.get("PG_MAP") and not off:
        drop_map(os.environ["PG_MAP"], path, layers, idx, V, rs, whole)
    Iu = eg * (V[eu] - V[ev])                                      # current u -> v
    I_src = float(np.bincount(eu, Iu, Ntot)[src_node] - np.bincount(ev, Iu, Ntot)[src_node])
    I_snk = float(sum(a for _, _, a in sinks))
    kcl = abs(I_src - I_snk) / I_snk
    res_s = [dict(label=label, terminals=sorted({f"{p['ref']}.{p['num']}" for p in ps}), amps=amps,
                  drop_mv=round(float(-V[node]) * 1000, 3)) for (label, ps, amps), node in zip(sinks, snk_nodes)]
    vias = []
    for v, lay, area in via_info:
        best = 0.0
        for (k1, n1), (k2, n2) in zip(lay, lay[1:]):
            best = max(best, abs(V[n1] - V[n2]) * area / (RHO * (Z[k2] - Z[k1])))
        if best > 0.02:
            vias.append(dict(amps=round(float(best), 3), limit=round(via_limit(v["drill"]), 2), x_kicad=round(v["x"], 3),
                             y_kicad=round(v["y"], 3), x=round(v["x"] - 20.0, 2), y=round(20.0 + PL_H - v["y"], 2),
                             drill=v["drill"]))
    vias.sort(key=lambda q: -q["amps"] / q["limit"])
    loss = float(np.sum(eg * (V[eu] - V[ev]) ** 2))
    heating = track_heating(d, CT, rs, idx, V, li) if IPC.mode() != "off" else []
    return {"sinks": res_s, "vias": vias, "heating": heating, "cg_iterations": it, "converged": conv, "i_src": round(I_src, 6),
            "i_snk": round(I_snk, 6), "kcl_rel": float(kcl), "loss_mw": round(loss * 1000, 2),
            "src_terminals": sorted({f"{p['ref']}.{p['num']}" for p in src}), "geometry": geo}


# ------------------------------------------------------------------------------------------------ board
def geom_hash(G, net):
    return hashlib.sha256(json.dumps(G[net], sort_keys=True).encode("utf-8")).hexdigest()


def board_hash(board):
    import canon
    return canon.approval_hash(board)


# List 11: vias over the gate's rule that cannot be helped on this placement, each named by its board, net, drill (mm),
# board-frame spot and the most it may carry, with the reason: the board's power_paths.ACCEPTED_VIAS
# (board, net, drill, (x, y), max amps, reason)
ACCEPTED_VIAS = list(getattr(_BOARD_PATHS, "ACCEPTED_VIAS", []))
VIA_SPOT_TOL = 0.05         # mm


def accepted_via(v, net):
    """The ACCEPTED_VIAS entry covering via result `v` on a path of `net` (board, net, drill, spot and current), else
    None."""
    for bd, n, drill, (x, y), amax, why in ACCEPTED_VIAS:
        if bd == BOARD and n == net and abs(v["drill"] - drill) < 1e-6 and \
                math.hypot(v["x"] - x, v["y"] - y) <= VIA_SPOT_TOL and v["amps"] <= amax:
            return amax, why
    return None


def evaluate(path, res):
    """(ok, reasons) of one solved path (a via over its rule passes only if ACCEPTED_VIAS lists it, within its maximum)."""
    if res.get("error"):
        return False, [res["error"]]
    why = []
    worst = max(res["sinks"], key=lambda s: s["drop_mv"])
    if worst["drop_mv"] > path["limit_mv"]:
        why.append(f"drop {worst['drop_mv']:.1f} mV at {worst['label']} over {path['limit_mv']} mV")
    res["accepted_vias"] = [dict(v, accepted_max=a[0], reason=a[1]) for v in res["vias"]
                            if v["amps"] > v["limit"] and (a := accepted_via(v, path["net"]))]
    over = [v for v in res["vias"] if v["amps"] > v["limit"] and not accepted_via(v, path["net"])]
    if over:
        why.append(f"{len(over)} via(s) over their current, worst {over[0]['amps']:.2f}/{over[0]['limit']:.2f} A at "
                   f"({over[0]['x']}, {over[0]['y']})")
    hot = [h for h in res.get("heating", []) if h["fail"]]
    if hot and IPC.mode() == "enforce" and not IPC.accepted("heating", path["net"]):
        h = hot[0]
        why.append(f"track heating: {len(hot)} run(s) over {HEAT_FAIL_C:.0f} degC rise (IPC check 5), worst {h['amps']:.2f} A in "
                   f"{h['width_mm']} mm x {h['length_mm']} mm: +{h['rise_c']} degC at ({h['x']}, {h['y']})")
    if not res["converged"]:
        why.append(f"solver did not converge in {res['cg_iterations']} iterations")
    if res["kcl_rel"] > KCL_TOL:
        why.append(f"source current {res['i_src']:.4f} A vs sinks {res['i_snk']:.4f} A")
    return not why, why


def inside(pts, x, y):
    """Point (x, y) inside the polygon `pts` (ray casting)."""
    c = False
    for (xi, yi), (xj, yj) in zip(pts, pts[-1:] + pts[:-1]):
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
    return c


def cut_at_taps(d):
    """The net's tracks, each cut where a via of the net or another track's end taps it part-way along. One long track
    can carry different currents either side of a tap; read as one piece (V a quarter in from each end) the two were
    averaged. cs_probe 2026-11-17: an 18.3 mm, 2.0 mm BENCH_OUT trunk shared its first 8 mm with a band on L1 through
    four vias and carried all 6.35 A alone after them: one piece read under the limit, the same copper drawn as three
    pieces read +29 degC (docs/02 section 73)."""
    taps = {}
    for v in d["vias"]:
        for lay in v["flashed"]:
            taps.setdefault(lay, []).append((v["x"], v["y"]))
    for t in d["tracks"]:
        taps.setdefault(t["layer"], []).extend([(t["x0"], t["y0"]), (t["x1"], t["y1"])])
    out = []
    for t in d["tracks"]:
        dx, dy = t["x1"] - t["x0"], t["y1"] - t["y0"]
        n = math.hypot(dx, dy)
        cuts = set()
        if n > 0:
            for (x, y) in taps.get(t["layer"], ()):
                s = ((x - t["x0"]) * dx + (y - t["y0"]) * dy) / n            # along the track, mm
                off = abs((x - t["x0"]) * dy - (y - t["y0"]) * dx) / n       # off its centre line
                if off <= t["w"] / 2 and 0.05 < s < n - 0.05:
                    cuts.add(round(s, 3))
        at = [0.0] + sorted(cuts) + [n]
        for a, b in zip(at, at[1:]):
            if b - a < 1e-6:
                continue
            q = dict(t)
            q["x0"], q["y0"] = t["x0"] + dx * a / n, t["y0"] + dy * a / n
            q["x1"], q["y1"] = t["x0"] + dx * b / n, t["y0"] + dy * b / n
            out.append(q)
    return out


def track_heating(d, CT, rs, idx, V, li):
    """IPC check 5: the temperature rise of each track run of the net from the solved voltages (see the docstring)."""
    L = len(CT)

    def volts(k, x, y):
        c, r = int(math.floor((x - rs.X0) / rs.h)), int(math.floor((y - rs.Y0) / rs.h))
        for dr, dc in ((0, 0), (0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            rr, cc = r + dr, c + dc
            if 0 <= rr < rs.Hh and 0 <= cc < rs.W and idx[k][rr, cc] >= 0:
                return float(V[idx[k][rr, cc]])
        return None
    parent = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    segs = []
    deg = {}
    for i, t in enumerate(cut_at_taps(d)):
        k = li.get(t["layer"])
        if k is None:
            continue
        key = (k, round(t["w"], 4))
        ends = [(key, round(t["x0"], 3), round(t["y0"], 3)), (key, round(t["x1"], 3), round(t["y1"], 3))]
        for e in ends:
            deg[e] = deg.get(e, 0) + 1
        n = math.hypot(t["x1"] - t["x0"], t["y1"] - t["y0"])
        amps = None
        if n >= 6 * rs.h:               # read V a quarter in from each end: clear of the pads and junctions it joins
            dx, dy = t["x1"] - t["x0"], t["y1"] - t["y0"]
            va = volts(k, t["x0"] + 0.25 * dx, t["y0"] + 0.25 * dy)
            vb = volts(k, t["x0"] + 0.75 * dx, t["y0"] + 0.75 * dy)
            if va is not None and vb is not None:
                amps = abs(va - vb) * t["w"] * CT[k] / (RHO * 0.5 * n)
        segs.append((ends, k, t, n, amps))
    # tracks join end to end into a run, except where three or more meet on a pad or a via of the net: that copper
    # takes their heat, so each one's run ends there (a bare tee stays one run). cs_probe 2026-11-14: three 0.8 mm via
    # leads from one point inside Q6.2's pad, 0.6 to 1.5 mm each, were summed to one 3.17 mm "run" and failed the 3 mm
    # minimum at 32 C
    mass = {}

    def on_mass(e, lay):
        if e not in mass:
            x, y = e[1], e[2]
            mass[e] = (any(lay in v["flashed"] and math.hypot(x - v["x"], y - v["y"]) <= v["dia"] / 2 for v in d["vias"])
                       or any(inside(poly["outline"], x, y) and not any(inside(h, x, y) for h in poly["holes"])
                              for p in d["pads"] for poly in p["layers"].get(lay, [])))
        return mass[e]
    first = {}
    for i, (ends, k, t, *_rest) in enumerate(segs):
        find(i)
        for e in ends:
            if deg[e] > 2 and on_mass(e, t["layer"]):
                continue
            if e in first:
                parent[find(i)] = find(first[e])
            else:
                first[e] = i
    runs = {}
    for i, (ends, k, t, n, amps) in enumerate(segs):
        r = runs.setdefault(find(i), dict(k=k, w=t["w"], length=0.0, amps=0.0, at=(t["x0"], t["y0"]), seg=0.0))
        r["length"] += n
        if amps is not None and amps > r["amps"]:
            r["amps"] = amps
        if n > r["seg"]:
            r["seg"], r["at"] = n, ((t["x0"] + t["x1"]) / 2, (t["y0"] + t["y1"]) / 2)
    out = []
    for r in runs.values():
        rise = IPC.ipc2221_rise(r["amps"], r["w"], CT[r["k"]], outer=r["k"] in (0, L - 1))
        if rise > HEAT_WARN_C:
            out.append(dict(layer_index=r["k"], width_mm=r["w"], length_mm=round(r["length"], 2),
                            amps=round(r["amps"], 3), rise_c=round(rise, 1), x_kicad=round(r["at"][0], 2),
                            y_kicad=round(r["at"][1], 2), x=round(r["at"][0] - 20.0, 2),
                            y=round(20.0 + PL_H - r["at"][1], 2),
                            fail=rise > HEAT_FAIL_C and r["length"] >= HEAT_MIN_LEN_MM))
    return sorted(out, key=lambda q: -q["rise_c"])


def worse(a, b):
    """The worse of two solves of one path (two grid offsets): each sink's higher drop, each via's higher current."""
    if a.get("error"):
        return a
    if b.get("error"):
        return b
    out = dict(a)
    db = {s["label"]: s for s in b["sinks"]}
    out["sinks"] = [max(s, db.get(s["label"], s), key=lambda q: q["drop_mv"]) for s in a["sinks"]]
    vs = {(v["x_kicad"], v["y_kicad"]): v for v in a["vias"]}
    for v in b["vias"]:
        k = (v["x_kicad"], v["y_kicad"])
        if k not in vs or v["amps"] > vs[k]["amps"]:
            vs[k] = v
    out["vias"] = sorted(vs.values(), key=lambda q: -q["amps"] / q["limit"])
    hs = {(h["x_kicad"], h["y_kicad"], h["layer_index"]): h for h in a.get("heating", [])}
    for h in b.get("heating", []):
        k = (h["x_kicad"], h["y_kicad"], h["layer_index"])
        if k not in hs or h["rise_c"] > hs[k]["rise_c"]:
            hs[k] = h
    out["heating"] = sorted(hs.values(), key=lambda q: -q["rise_c"])
    out["cg_iterations"] = max(a["cg_iterations"], b["cg_iterations"])
    out["converged"] = a["converged"] and b["converged"]
    out["kcl_rel"] = max(a["kcl_rel"], b["kcl_rel"])
    out["loss_mw"] = max(a["loss_mw"], b["loss_mw"])
    out["geometry"] = dict(a["geometry"], grid_offsets_cells=[a["geometry"]["grid_offset_cells"],
                                                              b["geometry"]["grid_offset_cells"]])
    return out


def solve_both(d, stack, path, whole):
    """A path solved at one grid offset, or at two (half a cell apart) when the raster is coarser than H0."""
    r = solve(d, stack, path, whole=whole)
    if not r.get("error") and r["geometry"]["raster_mm"] > H0 + 1e-9:
        r = worse(r, solve(d, stack, path, whole=whole, off=0.5))
    return r


def file_sha(path):
    """SHA-256 of a text file with its line ends as LF (a checkout and a CRLF working copy hash alike)."""
    return hashlib.sha256(open(path, "rb").read().replace(b"\r\n", b"\n")).hexdigest()


def paths_sha(board=None):
    return hashlib.sha256(json.dumps(PATHS[board or BOARD], sort_keys=True).encode("utf-8")).hexdigest()


_W = {}                  # main's paths, geometry and stack-up, shared with solve_all's worker processes (fork)


def _solve_path(i):
    """Path i's two solves (its crop, then its net's whole copper unless the crop holds it all), as main ran them in
    turn: -> (res, resw or None, held, seconds)."""
    import time
    t0 = time.time()
    path = _W["paths"][i]
    d = _W["G"][path["net"]]
    res = solve_both(d, _W["stack"], path, whole=False)
    if path["net"] in _W["unfilled"]:
        res = {"error": "zone(s) of the net have no fill: " + "; ".join(_W["unfilled"][path["net"]])}
    held = crop_holds_net(d, path)
    resw = None
    if not res.get("error") and not held:
        resw = solve_both(d, _W["stack"], path, whole=True)
    return res, resw, held, time.time() - t0


def solve_all(n):
    """Every path's solves, in path order. The paths are independent (each reads only the geometry and the stack-up),
    so they run side by side in PG_WORKERS processes (default: the cores, at most 4; 1 = in turn, as before): cs_probe's
    8-layer gate took 52 to 73 min a run in turn (2026-11-04). The same solves on the same data: the results do not
    depend on the worker count (test_power_gate.py)."""
    workers = int(os.environ.get("PG_WORKERS", "0") or 0) or min(os.cpu_count() or 1, 4)
    if workers > 1 and n > 1:
        import multiprocessing as mp
        try:
            ctx = mp.get_context("fork")
        except ValueError:                      # no fork (Windows): in turn
            ctx = None
        if ctx is not None:
            with ctx.Pool(min(workers, n)) as pool:
                return pool.map(_solve_path, range(n), chunksize=1)
    return [_solve_path(i) for i in range(n)]


def main(board):
    paths = PATHS[BOARD]
    # PG_ONLY=VSYS,3V3 (a trial's quick look, cs_cam on 6 layers): solve only the paths of those nets; the result is
    # marked partial and goes to gateB/partial/ unless POWER_GATE_OUT names a folder, so it never stands as the record
    only = [n.strip() for n in os.environ.get("PG_ONLY", "").split(",") if n.strip()]
    if only:
        paths = [p for p in paths if p["net"] in only]
        if not paths:
            raise SystemExit(f"power gate: PG_ONLY={','.join(only)} matches no path's net")
    stack = read_stack(board)
    nets = sorted({p["net"] for p in paths})
    # gate B's record is gateB/; run_route.sh reruns the gate on the routed board into route/ (POWER_GATE_OUT)
    out_dir = os.environ.get("POWER_GATE_OUT") or os.path.join(PRJ, "gateB", *(["partial"] if only else []))
    os.makedirs(out_dir, exist_ok=True)
    for f in ("power_gate.json", "power_gate.txt"):       # list 11: no stale result survives a failed run
        if os.path.exists(os.path.join(out_dir, f)):
            os.remove(os.path.join(out_dir, f))
    js = os.path.join(out_dir, "power_geom.json")
    r = subprocess.run([toolpaths.kicad_py(), os.path.join(HERE, "power_geom.py"), board, js, ",".join(nets)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("power_geom failed:", r.stderr[-800:])
        return 2
    G = json.load(open(js))
    if len(G["layers"]) != len(stack["layers"]):
        raise SystemExit(f"power gate: the board's copper layers {G['layers']} differ from its stack-up {stack['layers']}")
    stack["stackup_names"], stack["layers"] = stack["layers"], G["layers"]   # top to bottom in both; the board's own names
    unfilled = {}
    for u in G.get("unfilled", []):
        unfilled.setdefault(u.split()[0], []).append(u)
    ah = board_hash(board)
    head = [f"POWER GATE {BOARD} ({os.path.basename(board)}, approval hash {ah})",
            f"copper at {TEMP_C:.0f} degC (rho {RHO_20:.4g} ohm*mm x {RHO / RHO_20:.3f}); stack {', '.join(f'{n} {t * 1000:.1f} um' for n, t in zip(stack['layers'], stack['t']))}; "
            f"vias at most {VIA_A} A per 0.3 mm of drill ({PLATE * 1000:.0f} um plating); each path also solved on its "
            f"net's whole copper; currents and limits: docs/POWER_BUDGET_revA.md section 8",
            f"{'path':52s} {'A':>6s} {'drop mV':>8s} {'limit':>6s} {'R mOhm':>7s} {'loss mW':>8s} {'worst via A/lim':>16s} "
            f"{'iter':>6s}  result"]
    lines, rows, fails = list(head), [], 0
    _W.update(paths=paths, G=G, stack=stack, unfilled=unfilled)
    for path, (res, resw, held, secs) in zip(paths, solve_all(len(paths))):
        d = G[path["net"]]
        ok, why = evaluate(path, res)
        okw, whyw = True, []
        if resw is not None:
            okw, whyw = evaluate(path, resw)
            whyw = [f"whole net: {w}" for w in whyw]
        ok = ok and okw
        why = why + whyw
        print(f"  {path['name']}: {'ok' if ok else 'FAIL'} ({secs:.0f} s)", file=sys.stderr, flush=True)
        fails += not ok
        amps = sum(a for _, _, a in path["sinks"])
        if res.get("error"):
            lines.append(f"{path['name']:52s} {amps:6.2f} {'-':>8s} {path['limit_mv']:6.1f}  FAIL  {res['error']}")
        else:
            worst = max(res["sinks"], key=lambda s: s["drop_mv"])
            R = f"{worst['drop_mv'] / amps:7.2f}" if len(res["sinks"]) == 1 else f"{'-':>7s}"
            wv = res["vias"][0] if res["vias"] else None
            ws = f"{wv['amps']:.2f}/{wv['limit']:.2f}" if wv else "-"
            lines.append(f"{path['name']:52s} {amps:6.2f} {worst['drop_mv']:8.1f} {path['limit_mv']:6.1f} {R} "
                         f"{res['loss_mw']:8.1f} {ws:>16s} {res['cg_iterations']:6d}  {'ok' if ok else 'FAIL'}"
                         + ("" if ok else "  " + "; ".join(why)))
            if len(res["sinks"]) > 1:
                for s in res["sinks"]:
                    lines.append(f"    {s['label'][:60]:60s} {s['amps']:6.3f} A {s['drop_mv']:8.1f} mV")
            if held:
                lines.append("    whole net: the crop already holds all of the net's copper (no second solve)")
            for h in (res.get("heating") or [])[:3]:
                lines.append(f"    track heating: {h['amps']:.2f} A in {h['width_mm']} mm x {h['length_mm']} mm on layer "
                             f"{stack['layers'][h['layer_index']]}: +{h['rise_c']} degC at ({h['x']}, {h['y']})"
                             f"{' FAIL' if h['fail'] else ' (listed)'}")
            acc = {(v["x"], v["y"]): v for r_ in (res, resw or {}) for v in r_.get("accepted_vias", [])}
            for v in acc.values():
                lines.append(f"    ACCEPTED via ({v['x']}, {v['y']}) {v['amps']:.2f} A over its rule {v['limit']:.2f} A "
                             f"(at most {v['accepted_max']:.2f}, placement-bound: power_gate.ACCEPTED_VIAS)")
            if resw is not None and not resw.get("error"):
                ww = max(resw["sinks"], key=lambda s: s["drop_mv"])
                wvw = resw["vias"][0] if resw["vias"] else None
                lines.append(f"    whole net ({resw['geometry']['raster_mm']:.3f} mm raster): drop {ww['drop_mv']:.1f} mV, "
                             f"worst via " + (f"{wvw['amps']:.2f}/{wvw['limit']:.2f} A" if wvw else "-"))
        rows.append(dict(path=path["name"], net=path["net"], cite=f"POWER_BUDGET_revA.md section {path['cite']}",
                         limit_mv=path["limit_mv"], amps=round(amps, 3), ok=ok, reasons=why,
                         net_geometry_sha256=geom_hash(G, path["net"]), crop_holds_net=held,
                         whole_net=None if resw is None else {k: resw.get(k) for k in ("sinks", "vias", "geometry",
                                                                                        "error", "cg_iterations",
                                                                                        "accepted_vias")},
                         **{k: v for k, v in res.items()}))
    n_acc = len({(v["x"], v["y"]) for r in rows for v in (r.get("accepted_vias") or [])
                 + ((r.get("whole_net") or {}).get("accepted_vias") or [])})
    acc_txt = f"; {n_acc} via{'s' if n_acc != 1 else ''} ACCEPTED over its rule" if n_acc else ""
    lines.append(f"POWER GATE: {'PASS' if not fails else f'{fails} path(s) FAIL'} ({len(paths)} paths{acc_txt})"
                 + (f" PARTIAL: PG_ONLY={','.join(only)}, {len(PATHS[BOARD])} paths on the board" if only else ""))
    print("\n".join(lines))
    json.dump(dict(board=BOARD, board_file=os.path.basename(board), approval_sha256=ah, temperature_c=TEMP_C,
                   rho_ohm_mm=RHO, via_amps_per_0_3mm=VIA_A, via_plating_mm=PLATE, stack=stack,
                   paths_sha256=paths_sha(), script_sha256=file_sha(os.path.abspath(__file__)),
                   geometry_file="power_geom.json", geometry_sha256=hashlib.sha256(open(js, "rb").read()).hexdigest(),
                   unfilled=G.get("unfilled", []), ok=not fails, paths=rows, accepted_vias=n_acc,
                   paths_expected=len(PATHS[BOARD]), partial=bool(only)),
              open(os.path.join(out_dir, "power_gate.json"), "w", encoding="utf-8", newline="\n"), indent=1)
    open(os.path.join(out_dir, "power_gate.txt"), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(PRJ, f"{BOARD}.kicad_pcb")))
