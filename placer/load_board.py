"""Load a new board from one folder of files: find them, prepare, check, report.

Put the board's files in one folder (sub-folders and .zip files are searched too):
  - a KiCad board (.kicad_pcb), or
  - an IPC-2581 export (.xml / .cvg), or
  - fab outputs: pick-and-place / centroid CSV, Excellon drill files, Gerbers
    (outline, top copper, top paste),
  - optionally a BOM CSV and a shopping picks JSON (part numbers for barcodes),
  - or a model.json you wrote (see AGENTS.md, "Model format").

usage: python load_board.py FOLDER --name myboard [--from kicad|ipc2581|fab|model] [--units mm|mil|in]

When a folder holds more than one kind of board data, the first of model.json,
KiCad, IPC-2581, fab outputs is used; --from picks another. The report ends
with the problems found and the path of the top view (model_check.png) to
compare with the board.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import deps         # noqa: E402
import import_fab   # noqa: E402

GERBER_EXT = {".gbr", ".ger", ".pho", ".art", ".gtl", ".gbl", ".gtp", ".gbp", ".gto", ".gbo", ".gts", ".gbs",
              ".gm1", ".gm", ".gko", ".gml", ".gmp", ".g1", ".g2", ".g3", ".g4", ".gp1", ".gp2", ".cmp", ".sol",
              ".stc", ".crc", ".plc", ".dim", ".mil"}
DRILL_EXT = {".drl", ".xln", ".exc", ".drd", ".nc", ".tap", ".txt"}
TABLE_EXT = {".csv", ".txt", ".pos", ".mnt", ".tsv", ".xy"}
BOM_REF = {"designators", "designator", "reference", "references", "refs", "ref des", "refdes"}
KIND_ORDER = ("model", "kicad", "ipc2581", "fab")


def head(path, n=6000):
    try:
        return open(path, encoding="utf-8-sig", errors="replace").read(n)   # a BOM saved with a byte-order mark
    except OSError:
        return ""


def gerber_role(path, text):
    """'outline', 'copper', 'paste' (top side) or 'other'."""
    m = re.search(r"TF\.FileFunction,([^*\n]*)", text)
    if m:
        f = m.group(1).lower()
        if f.startswith("profile"):
            return "outline"
        if f.startswith("copper") and "top" in f:
            return "copper"
        if f.startswith("paste") and "top" in f:
            return "paste"
        return "other"
    name, ext = os.path.basename(path).lower(), os.path.splitext(path)[1].lower()
    if ext in (".gm1", ".gko", ".gml", ".gm", ".dim", ".mil") or re.search(r"edge.?cuts|profile|outline|board.?edge", name):
        return "outline"
    if ext in (".gtl", ".cmp") or re.search(r"f.cu|top.?(copper|layer|signal)", name):
        return "copper"
    if ext in (".gtp", ".crc") or re.search(r"f.paste|top.?(paste|cream)", name):
        return "paste"
    return "other"


def table_kind(path, text):
    """'pnp', 'bom' or None for a CSV / text table."""
    lines = [ln for ln in text.splitlines() if ln.strip()][:60]
    for ln in lines:
        for d in (",", ";", "\t"):
            cells = [c.strip().strip('"').lower() for c in ln.split(d)]
            if any(c in import_fab.COLS["ref"] for c in cells) and any(c in import_fab.COLS["x"] for c in cells):
                return "pnp"
            if any(c in BOM_REF for c in cells) and len(cells) >= 2:
                return "bom"
    try:
        if import_fab.read_pnp(path):
            return "pnp"
    except Exception:
        pass
    return None


def scan(folder, tmp):
    """Walk the folder (and any zips in it): {role: [paths]} plus notes on what was skipped."""
    found = {k: [] for k in ("kicad", "ipc2581", "model", "pnp", "drill", "outline", "copper", "paste",
                             "bom", "picks", "odb")}
    skipped = []
    seen = set()            # base names, so a zip of the same Gerbers is not read twice

    def visit(root):
        for dirpath, dirnames, files in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if not d.endswith("-backups") and d != "__pycache__")
            for fn in sorted(files):
                classify(os.path.join(dirpath, fn))

    def classify(path):
        fn = os.path.basename(path)
        low, ext = fn.lower(), os.path.splitext(fn)[1].lower()
        if low in seen:
            return
        seen.add(low)
        if ext == ".zip":
            try:
                z = zipfile.ZipFile(path)
                names = [n.lower() for n in z.namelist()]
                if any(n.endswith("matrix/matrix") for n in names):
                    found["odb"].append(path)
                    return
                dest = tempfile.mkdtemp(dir=tmp)
                z.extractall(dest)
                visit(dest)
            except zipfile.BadZipFile:
                skipped.append((path, "not a readable zip"))
            return
        if ext == ".kicad_pcb":
            found["kicad"].append(path)
            return
        text = head(path)
        if ext in (".xml", ".cvg") and "IPC-2581" in text:
            found["ipc2581"].append(path)
            return
        if ext == ".json":
            try:
                data = json.load(open(path, encoding="utf-8"))
            except (ValueError, OSError):
                skipped.append((path, "unreadable JSON"))
                return
            if isinstance(data, dict) and "parts" in data and "outline" in data:
                found["model"].append(path)
            elif isinstance(data, list) and any(isinstance(g, dict) and "result" in g for g in data):
                found["picks"].append(path)
            else:
                skipped.append((path, "JSON that is neither a model nor a picks list"))
            return
        if ext in DRILL_EXT and re.search(r"^M48", text, re.M):
            found["drill"].append(path)
            return
        if "%FS" in text or (ext in GERBER_EXT and "FileFunction" in text):
            if "drillmap" not in text.lower() and "drl_map" not in low:
                role = gerber_role(path, text)
                if role != "other":
                    found[role].append(path)
            return
        if ext in GERBER_EXT:
            skipped.append((path, "not a Gerber"))
            return
        if ext in TABLE_EXT:
            kind = table_kind(path, text)
            if kind:
                found[kind].append(path)
            else:
                skipped.append((path, "table not recognised as pick-and-place or BOM"))
            return
        if ext not in (".pdf", ".step", ".stp", ".png", ".jpg", ".md", ".gbrjob", ".kicad_pro", ".kicad_prl",
                       ".kicad_sch", ".net", ".rpt"):
            skipped.append((path, "not used"))

    visit(folder)
    return found, skipped


def pick_one(paths, prefer, what, notes):
    """One file from several: the one whose name matches a preferred word, else the first; note the rest."""
    if not paths:
        return None
    best = paths[0]
    for word in prefer:
        hit = [p for p in paths if word and word.lower() in os.path.basename(p).lower()]
        if hit:
            best = hit[0]
            break
    if len(paths) > 1:
        others = ", ".join(os.path.basename(p) for p in paths if p != best)
        notes.append(f"{len(paths)} {what} files: using {os.path.basename(best)}, not {others}")
    return best


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder")
    ap.add_argument("--name", required=True, help="short board name; files go in boards/NAME/")
    ap.add_argument("--from", dest="source", choices=KIND_ORDER, help="which board data to use when there are several")
    ap.add_argument("--units", default="mm", choices=["mm", "mil", "in"], help="pick-and-place units when the file has none")
    a = ap.parse_args()
    if not os.path.isdir(a.folder):
        sys.exit(f"{a.folder}: not a folder")
    tmp = tempfile.mkdtemp(prefix="placer_load_")
    try:
        run(a, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run(a, tmp):
    found, skipped = scan(os.path.abspath(a.folder), tmp)
    notes = []
    fab_ok = bool(found["pnp"] and found["drill"])
    have = {"model": bool(found["model"]), "kicad": bool(found["kicad"]), "ipc2581": bool(found["ipc2581"]),
            "fab": fab_ok}
    source = a.source or next((k for k in KIND_ORDER if have[k]), None)
    if source is None or not have[source]:
        why = []
        if found["pnp"] and not found["drill"]:
            why.append("a pick-and-place file but no Excellon drill file: add the drill files (PTH and NPTH)")
        if found["drill"] and not found["pnp"]:
            why.append("drill files but no pick-and-place / centroid file: export it from the CAD tool")
        if found["outline"] and not found["pnp"]:
            why.append("Gerbers only: the pick-and-place file says where the parts go")
        if found["odb"]:
            why.append("an ODB++ archive, which this tool does not read: export IPC-2581, or fab outputs")
        msg = f"--from {source}: none found" if a.source else "no board data found"
        sys.exit(f"{msg} in {a.folder}.\n  " + ("\n  ".join(why) or "Put in a .kicad_pcb, an IPC-2581 .xml, or "
                 "pick-and-place + drill + Gerber files (see AGENTS.md).") + "\n" + listing(found, skipped))
    others = [k for k in KIND_ORDER if have[k] and k != source]
    if others:
        notes.append(f"also found {', '.join(others)} data: using {source} (--from to change)")

    stem = [a.name, os.path.basename(os.path.abspath(a.folder))]
    args = [sys.executable, os.path.join(HERE, "prepare.py"), "--name", a.name]
    used = []
    if source == "model":
        f = pick_one(found["model"], stem, "model.json", notes)
        args += ["--model", f]
        used.append(("model", f))
    elif source == "kicad":
        cands = [p for p in found["kicad"] if "backup" not in os.path.basename(p).lower()] or found["kicad"]
        f = pick_one(cands, stem, ".kicad_pcb", notes)
        args += ["--pcb", f]
        used.append(("KiCad board", f))
    elif source == "ipc2581":
        f = pick_one(found["ipc2581"], stem, "IPC-2581", notes)
        args += ["--pcb", f]
        used.append(("IPC-2581", f))
    else:
        f = pick_one(found["pnp"], ["all", "top", "pos", "cpl", "centroid", "pick"], "pick-and-place", notes)
        args += ["--pnp", f, "--units", a.units]
        used.append(("pick-and-place", f))
        for d in found["drill"]:
            args += ["--drill", d]
            used.append(("drill", d))
        for role, label in (("outline", "outline Gerber"), ("copper", "top copper Gerber"), ("paste", "top paste Gerber")):
            g = pick_one(found[role], stem, label, notes)
            if g:
                args += ["--" + role, g]
                used.append((label, g))
        if not found["outline"]:
            notes.append("no outline Gerber: the board edge is a box around the parts")
        if not found["paste"]:
            notes.append("no top paste Gerber: parts get a box from their package name only, some get none")
        if not found["copper"]:
            notes.append("no top copper Gerber: hole copper ring sizes are guessed")
        notes.append("fab outputs have no pin numbers: the window can't mark pin 1, the person checks it on the silkscreen")
    if found["picks"]:
        f = pick_one(found["picks"], ["picks"], "picks JSON", notes)
        args += ["--picks", f]
        used.append(("picks", f))
    if found["bom"]:
        f = pick_one(found["bom"], ["bom"], "BOM CSV", notes)
        args += ["--bom", f]
        used.append(("BOM", f))
    if found["odb"] and source != "model":
        notes.append("ODB++ archive found and not read (" + ", ".join(os.path.basename(p) for p in found["odb"]) + ")")

    print(f"Loading {a.name} from {a.folder}")
    for label, f in used:
        print(f"  {label:18} {os.path.relpath(f, a.folder) if f.startswith(os.path.abspath(a.folder)) else os.path.basename(f)}")
    r = subprocess.run(args, capture_output=True, text=True, cwd=HERE)
    if r.returncode != 0:
        sys.exit(f"prepare.py failed:\n{r.stdout}{r.stderr}")
    try:
        report(a.name, source, notes, skipped)
    except deps.Missing as e:
        print(f"The board is loaded (boards/{a.name}/model.json and index.json). The report and its top view were "
              f"not made: {e}")


def listing(found, skipped):
    out = ["what was found:"]
    for k, v in found.items():
        if v:
            out.append(f"  {k}: " + ", ".join(os.path.basename(p) for p in v))
    for p, why in skipped[:15]:
        out.append(f"  skipped {os.path.basename(p)}: {why}")
    return "\n".join(out)


def report(name, source, notes, skipped):
    cv2 = deps.cv2()
    import check_model
    from bom_index import BomIndex
    bdir = os.path.join(HERE, "boards", name)
    model = json.load(open(os.path.join(bdir, "model.json")))
    raw = json.load(open(os.path.join(bdir, "index.json")))["lines"]
    index = BomIndex(os.path.join(bdir, "index.json"))
    x0, y0, x1, y1 = model["bbox"]
    real = [p for p in model["parts"] if not p["ref"].startswith("_")]
    top = [p for p in real if p["side"] == "top"]
    th = check_model.rings.through_holes(model)
    lines = index.lines            # placeable lines
    by_code = [ln for ln in lines if ln["aliases"]]
    no_pn = [r for ln in lines if not ln["aliases"] for r in ln["refs"] if r not in ln["dnp"]]
    dnp = sorted({r for ln in raw for r in ln["dnp"] if not r.startswith("_")}, key=lambda r: (re.sub(r"\d", "", r), int(re.sub(r"\D", "", r) or 0)))
    pin1 = sum(1 for p in top if any(q.get("num") in ("1", "A1") for q in p["pads"]))

    print()
    print(f"Board {name} (from {source})")
    print(f"  size            {x1 - x0:.1f} x {y1 - y0:.1f} mm")
    print(f"  parts           {len(top)} on top, {len(real) - len(top)} on the bottom; pin 1 known for {pin1} of {len(top)} on top")
    print(f"  drilled holes   {len(model['holes'])} mounting holes, {len(th)} holes for the camera lock")
    print(f"  BOM lines       {len(lines)} to place, {len(by_code)} findable by barcode")
    if no_pn:
        print(f"  no part number  {len(no_pn)} parts (use Find, or add order codes in config.json): "
              + ", ".join(no_pn[:12]) + (" ..." if len(no_pn) > 12 else ""))
    else:
        print("  no part number  none")
    if dnp:
        print(f"  not fitted      {', '.join(dnp)}")
    loose = sum(len(p["pads"]) for p in model["parts"] if p["ref"] == "_DRILLS")
    if loose >= 4:
        notes.append(f"{loose} plated holes belong to no part in the pick-and-place: through-hole parts (headers, "
                     "connectors) are probably missing from it; export it again with through-hole parts included")
    for n in notes:
        print("  note:", n)
    for p, why in skipped:
        if why != "not used":
            print(f"  skipped {os.path.basename(p)}: {why}")
    found = check_model.problems(model, index)
    if found:
        for f in found:
            print("  PROBLEM:", f)
    else:
        print("  problems        none found")
    out = os.path.join(bdir, "model_check.png")
    cv2.imwrite(out, check_model.draw(model))
    print(f"  top view        {out}")
    print("Open the top view and compare it with the board (see AGENTS.md, 'Load a new board').")


if __name__ == "__main__":
    main()
