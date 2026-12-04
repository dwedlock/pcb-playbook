"""A KiCad project the owner can open on his own PC to review a gate, as one zip (the owner, 2026-10-17: "a zip to download
so I can gate review on the PC", at gate B and again for the final project before fab). It unzips to <name>_<stage>/
with <name>.kicad_pro, the schematic, the board, the design rules, the board's symbol and footprint libraries and its
own 3D models beside it; footprints from other project libraries (cs_cam uses four of cs_core's) are copied in and the
library tables point inside the folder, so nothing outside it is needed but KiCad's own libraries. It is a copy: the
frozen gate files and APPROVALS.json stay the record, and an edit made in the copy changes nothing until it comes back
through the generators.

    PCB_PROJECT=<board dir> python run.py review_pack <out dir> <stage> [<board .kicad_pcb>]

<stage> is a label (gateB, final); the board defaults to the frozen gate B copy (gateB/<name>_power.kicad_pcb) for
gateB and to the working board for anything else."""
import os
import re
import shutil
import sys
import zipfile

import board_cfg as BC

PRJ = os.environ["PCB_PROJECT"]
NAME = BC.NAME


def lib_dirs(table):
    """(name, uri) of each library row in a KiCad lib table."""
    return re.findall(r'\(lib \(name "([^"]+)"\)\s*\(type "[^"]+"\)\s*\(uri "([^"]+)"\)', open(table).read())


def main():
    out, stage = sys.argv[1], sys.argv[2]
    pcb = sys.argv[3] if len(sys.argv) > 3 else (
        os.path.join(PRJ, "gateB", f"{NAME}_power.kicad_pcb") if stage == "gateB" else os.path.join(PRJ, f"{NAME}.kicad_pcb"))
    top = f"{NAME}_{stage}"
    dst = os.path.join(out, top)
    if os.path.exists(dst):
        shutil.rmtree(dst)
    os.makedirs(dst)
    for ext in ("kicad_pro", "kicad_sch", "kicad_dru", "kicad_sym"):
        src = os.path.join(PRJ, f"{NAME}.{ext}")
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(dst, f"{NAME}.{ext}"))
    pages = os.path.join(PRJ, "sch_pages.json")                   # a paged schematic's sheets (gen_sch_pages.py)
    if os.path.exists(pages):
        import json
        for f in json.load(open(pages, encoding="utf-8"))["pages"]:
            shutil.copy2(os.path.join(PRJ, f), os.path.join(dst, f))
    shutil.copy2(pcb, os.path.join(dst, f"{NAME}.kicad_pcb"))
    for d in (f"{NAME}.pretty", f"{NAME}.3dshapes"):           # not the EasyEDA footprint cache: jlc_cpl's working
        if os.path.isdir(os.path.join(PRJ, d)):                  # files, not the board (older ones carry a temp path)
            shutil.copytree(os.path.join(PRJ, d), os.path.join(dst, d), ignore=shutil.ignore_patterns("easyeda_fp"))
    shutil.copy2(os.path.join(PRJ, "sym-lib-table"), dst)
    # footprint libraries outside the folder: copy in the footprints the board uses, point the table inside
    used = set(re.findall(r'\(footprint "([^":]+):([^"]+)"', open(pcb).read()))
    rows = []
    for name, uri in lib_dirs(os.path.join(PRJ, "fp-lib-table")):
        path = uri.replace("${KIPRJMOD}", PRJ)
        if not uri.startswith("${KIPRJMOD}/") or "/../" in uri:
            mine = sorted(fp for lib, fp in used if lib == name)
            os.makedirs(os.path.join(dst, f"{name}.pretty"), exist_ok=True)
            for fp in mine:
                shutil.copy2(os.path.join(path, f"{fp}.kicad_mod"), os.path.join(dst, f"{name}.pretty"))
            print(f"  {name}: {len(mine)} footprint(s) copied in")
        elif not os.path.isdir(os.path.join(dst, f"{name}.pretty")) and os.path.isdir(path):
            shutil.copytree(path, os.path.join(dst, f"{name}.pretty"))    # another library inside the board folder
            print(f"  {name}: copied in")                                  # (cs_rad's nav54.pretty, the XIAO land)
        rows.append(f'\t(lib (name "{name}") (type "KiCad") (uri "${{KIPRJMOD}}/{name}.pretty") (options "") (descr ""))')
    open(os.path.join(dst, "fp-lib-table"), "w").write("(fp_lib_table\n\t(version 7)\n" + "\n".join(rows) + "\n)\n")
    open(os.path.join(dst, "README.txt"), "w").write(
        f"{NAME} {stage} review copy. Open {NAME}.kicad_pro in KiCad 10. The board is {NAME}.kicad_pcb, a copy of "
        f"{os.path.basename(pcb)}; "
        "the frozen gate files in the repository stay the record, so edits here change nothing until they go back "
        "through the generators.\n")
    zp = os.path.join(out, f"{top}.zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _dirs, files in os.walk(dst):
            for f in sorted(files):
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, out))
    print(f"review pack: {dst} and {zp} ({os.path.getsize(zp) // 1024} kB)")


if __name__ == "__main__":
    main()
