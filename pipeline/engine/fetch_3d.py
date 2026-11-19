"""Download the LCSC/EasyEDA 3D bodies (VRML) used by models3d.py into a project's <name>.3dshapes folder.

The .3dshapes folders are gitignored (vendor files), so this script rebuilds them from the table in models3d.MODELS
(footprint -> LCSC part number -> local file name). It uses the open-source easyeda2kicad tool (public EasyEDA API,
no login), which bakes EasyEDA's own model placement into the .wrl: the body sits on the EasyEDA footprint origin,
the same placement JLC's assembly viewer uses.

Usage (any python with easyeda2kicad on PATH or in the project's venv):
    python fetch_3d.py <board dir>                   # fetch what <name>.kicad_pcb needs into <name>.3dshapes
    python fetch_3d.py <board dir> --force           # re-download even if the file exists
    python fetch_3d.py <board dir> --align           # also print the offset/rotation that maps each EasyEDA
                                                     # footprint onto ours (the numbers kept in models3d.MODELS)
The project folder must hold one *.kicad_pro; the board read is <name>.kicad_pcb next to it (only the footprint
names are read, as text, so a board that is being rewritten is never opened by KiCad). --board <file> overrides it.
The EasyEDA footprint of each part is kept next to the model as <file>.ee.kicad_mod (for --align and for checks).
"""
import argparse
import glob
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import models3d  # noqa: E402

import toolpaths                              # noqa: E402  (list 9 item 22: tool paths from the environment)
EASYEDA = toolpaths.easyeda2kicad()
KICAD_FP = toolpaths.kicad_footprints()


def project(path, board=None):
    path = os.path.abspath(path)
    pros = glob.glob(os.path.join(path, "*.kicad_pro"))
    if len(pros) != 1:
        raise SystemExit(f"{path}: expected one .kicad_pro, found {len(pros)}")
    name = os.path.splitext(os.path.basename(pros[0]))[0]
    return path, name, board or os.path.join(path, name + ".kicad_pcb")


def board_footprints(board):
    """{footprint name: lib nickname} from the board file text."""
    with open(board, encoding="utf-8") as f:
        return {m.group(2): m.group(1) for m in re.finditer(r'\(footprint "([^":]*):([^"]+)"', f.read())}


def wanted(board):
    fps = board_footprints(board)
    out = {}
    for name in fps:
        for m in models3d.MODELS.get(name, ()):
            out[m["file"]] = m["lcsc"]
    return out, fps


def fetch_one(lcsc, local, shapes, force=False, tries=4):
    dst = os.path.join(shapes, local)
    if os.path.exists(dst) and not force:
        return "present"
    exe = EASYEDA if os.path.exists(EASYEDA) else shutil.which("easyeda2kicad")
    if not exe:
        raise SystemExit("easyeda2kicad not found (pip install easyeda2kicad, or set EASYEDA2KICAD)")
    for i in range(tries):
        tmp = tempfile.mkdtemp(prefix="cs_3d_")
        r = subprocess.run([exe, "--3d", "--footprint", f"--lcsc_id={lcsc}", "--output", os.path.join(tmp, "lib")],
                           capture_output=True, text=True, cwd=tmp)
        wrl = glob.glob(os.path.join(tmp, "lib.3dshapes", "*.wrl"))
        mods = glob.glob(os.path.join(tmp, "lib.pretty", "*.kicad_mod"))
        if wrl:
            os.makedirs(shapes, exist_ok=True)
            shutil.copyfile(wrl[0], dst)
            if mods:
                shutil.copyfile(mods[0], os.path.splitext(dst)[0] + ".ee.kicad_mod")
            shutil.rmtree(tmp, ignore_errors=True)
            return "fetched " + os.path.basename(wrl[0])
        shutil.rmtree(tmp, ignore_errors=True)
        if "403" not in r.stdout + r.stderr:          # EasyEDA rate limit: wait and retry; anything else: give up
            return "FAILED: " + (r.stdout + r.stderr).strip().splitlines()[-1]
        time.sleep(60 * (i + 1))
    return "FAILED: EasyEDA API kept answering 403 (rate limit) - run again later"


# ---------------------------------------------------------------------------------------------------------------
# alignment: rigid transform (rotation in 90 degree steps + translation) from the EasyEDA footprint to ours
# ---------------------------------------------------------------------------------------------------------------
PAD_RE = re.compile(r'\(pad\s+"?([^"\s)]*)"?\s+(\w+)\s+\w+\s*\(at\s+([-\d.]+)\s+([-\d.]+)')


def pads(path):
    """[(number, x, y_up)] of the copper pads (y flipped to the 3D y-up convention)."""
    with open(path, encoding="utf-8") as f:
        t = f.read()
    return [(m.group(1), float(m.group(3)), -float(m.group(4))) for m in PAD_RE.finditer(t)
            if m.group(2) != "np_thru_hole"]


def ee_rotation(path):
    with open(path, encoding="utf-8") as f:
        m = re.search(r"\(rotate \(xyz ([-\d.]+) ([-\d.]+) ([-\d.]+)\)\)", f.read())
    return tuple(float(v) for v in m.groups()) if m else (0.0, 0.0, 0.0)


def our_mod(name, nick, prj):
    import board_cfg
    libs = board_cfg.load(prj).fp_lib_dirs()
    for d in (libs.get(nick, os.path.join(prj, nick + ".pretty")), os.path.join(KICAD_FP, nick + ".pretty")):
        p = os.path.join(d, name + ".kicad_mod")
        if os.path.exists(p):
            return p
    return None


def _rot(x, y, a):
    c, s = round(math.cos(math.radians(a))), round(math.sin(math.radians(a)))
    return c * x - s * y, s * x + c * y


def fit(ee, ours, padmap=None):
    """Best (theta, tx, ty, residual, method). By pad number when the numbers match, else by geometry."""
    def cent(ps):
        d = {}
        for n, x, y in ps:
            d.setdefault(n, []).append((x, y))
        return {n: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v)) for n, v in d.items()}
    ce, co = cent(ee), cent(ours)
    if padmap:
        pairs = [(ce[a], co[b]) for a, b in padmap.items() if a in ce and b in co]
    else:
        pairs = [(ce[n], co[n]) for n in ce if n and n in co]
    best = None
    if len(pairs) >= 2:
        for th in (0, 90, 180, 270):
            r = [(_rot(*e, th), o) for e, o in pairs]
            tx = sum(o[0] - e[0] for e, o in r) / len(r)
            ty = sum(o[1] - e[1] for e, o in r) / len(r)
            res = max(math.hypot(o[0] - e[0] - tx, o[1] - e[1] - ty) for e, o in r)
            if best is None or res < best[3]:
                best = (th, tx, ty, res, f"pad numbers ({len(pairs)} matched)")
    # pad sizes differ between land patterns, so a few tenths of residual by number is normal; geometry only when
    # the numbers do not match at all (it cannot tell pin 1 apart on symmetric parts)
    if best is None or best[3] > 1.0:
        geo = None
        for th in (0, 90, 180, 270):
            r = [_rot(x, y, th) for _, x, y in ee]
            ex = ((min(p[0] for p in r) + max(p[0] for p in r)) / 2, (min(p[1] for p in r) + max(p[1] for p in r)) / 2)
            ox = ((min(p[1] for p in ours) + max(p[1] for p in ours)) / 2,
                  (min(p[2] for p in ours) + max(p[2] for p in ours)) / 2)
            tx, ty = ox[0] - ex[0], ox[1] - ex[1]
            res = max(min(math.hypot(o[1] - x - tx, o[2] - y - ty) for o in ours) for x, y in r)
            if geo is None or res < geo[3]:
                geo = (th, tx, ty, res, "geometry (pad numbers differ)")
        if best is None or geo[3] < best[3]:
            best = geo
    return best


def align(prj, board, fps):
    print("\nfootprint / model: EasyEDA footprint -> ours: rotate z, offset (mm, KiCad 3D y-up), residual; "
          "models3d.MODELS value")
    for name, nick in sorted(fps.items()):
        for m in models3d.MODELS.get(name, ()):
            eemod = None
            for d in glob.glob(os.path.join(os.path.dirname(prj), "*", "*.3dshapes")):
                p = os.path.join(d, os.path.splitext(m["file"])[0] + ".ee.kicad_mod")
                if os.path.exists(p):
                    eemod = p
                    break
            mine = our_mod(name, nick, prj)
            if not eemod or not mine:
                print(f"  {name}: no EasyEDA footprint or no library footprint - skipped")
                continue
            th, tx, ty, res, how = fit(pads(eemod), pads(mine), m.get("padmap"))
            # KiCad's model rotate-z is clockwise seen from the top (checked by render), the pad fit is CCW
            rz = (ee_rotation(eemod)[2] - th) % 360
            print(f"  {name} / {m['file']}: rot z {rz:g}, offset ({tx:.3f}, {ty:.3f}), residual {res:.3f} mm "
                  f"by {how}; table: rot {m['rot']}, offset {m['offset']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("project", help="the board folder")
    ap.add_argument("--board", help="board file to read the footprint names from (default <project>/<name>.kicad_pcb)")
    ap.add_argument("--force", action="store_true", help="download again even if the model file exists")
    ap.add_argument("--align", action="store_true", help="print the EasyEDA-to-ours placement for each model")
    a = ap.parse_args()
    prj, name, board = project(a.project, a.board)
    shapes = os.path.join(prj, name + ".3dshapes")
    need, fps = wanted(board)
    print(f"{board}: {len(need)} models for {shapes}")
    for local, lcsc in sorted(need.items()):
        print(f"  {lcsc:10s} {local:60s} {fetch_one(lcsc, local, shapes, a.force)}")
    if a.align:
        align(prj, board, fps)


if __name__ == "__main__":
    main()
