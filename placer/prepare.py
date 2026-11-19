"""Get a board ready for the placer: model + barcode index in boards/<name>/.

Give it whichever board data you have (see AGENTS.md for the full guide):

  KiCad board            --pcb board.kicad_pcb
  IPC-2581 (Altium, OrCAD/Allegro, Siemens, Zuken, KiCad, ... export)
                         --pcb board.xml        (.cvg also accepted)
  Fab outputs from any CAD tool
                         --pnp pick_place.csv --drill PTH.drl [--drill NPTH.drl]
                         [--outline edge.gbr] [--copper top_copper.gbr] [--paste top_paste.gbr] [--units mm|mil|in]
  A model.json you made yourself (see AGENTS.md, "Model format")
                         --model model.json

Optional for any of them: --picks (shopping picks JSON), --bom (BOM CSV).
boards/<name>/config.json is read when it exists (extra order codes, parts
not fitted). Run it again whenever the board changes, then check_model.py.

usage: python prepare.py --name myboard (--pcb F | --pnp F --drill F ... | --model F) [--picks F] [--bom F]
"""
import argparse
import csv
import json
import os
import shutil
import sys

import board_model
import build_index
import import_fab
import import_ipc2581

HERE = os.path.dirname(os.path.abspath(__file__))


def load_board(a):
    if a.model:
        return json.load(open(a.model, encoding="utf-8"))
    if a.pnp:
        return import_fab.build_model(a.pnp, a.drill, a.outline, a.copper, a.paste, a.units, a.bom)
    if not a.pcb:
        sys.exit("give --pcb, --pnp (with --drill) or --model")
    low = a.pcb.lower()
    if low.endswith(".kicad_pcb"):
        return board_model.build_model(a.pcb)
    head = open(a.pcb, encoding="utf-8", errors="replace").read(4000)
    if "IPC-2581" in head:
        return import_ipc2581.build_model(a.pcb)
    sys.exit(f"{a.pcb}: not a .kicad_pcb or IPC-2581 file. Export IPC-2581 or fab outputs from your CAD tool "
             "(see AGENTS.md), or convert it to model.json yourself.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--pcb")
    ap.add_argument("--model")
    ap.add_argument("--pnp")
    ap.add_argument("--drill", action="append", default=[])
    ap.add_argument("--outline")
    ap.add_argument("--copper")
    ap.add_argument("--paste")
    ap.add_argument("--units", default="mm", choices=["mm", "mil", "in"])
    ap.add_argument("--picks")
    ap.add_argument("--bom")
    a = ap.parse_args()
    out = os.path.join(HERE, "boards", a.name)
    os.makedirs(out, exist_ok=True)
    model = load_board(a)
    json.dump(model, open(os.path.join(out, "model.json"), "w"), indent=0)
    cfg_path = os.path.join(out, "config.json")
    config = json.load(open(cfg_path, encoding="utf-8")) if os.path.exists(cfg_path) else None
    picks = json.load(open(a.picks, encoding="utf-8")) if a.picks else None
    bom = list(csv.DictReader(open(a.bom, newline="", encoding="utf-8-sig"))) if a.bom else None
    idx = build_index.build(model, picks, bom, config)
    json.dump(idx, open(os.path.join(out, "index.json"), "w"), indent=1)
    state = os.path.join(out, "state.json")
    if os.path.exists(state):
        shutil.copy(state, state + ".bak")   # line numbers may have moved; progress is by ref
    lines = idx["lines"]
    print(f"{a.name}: {len(model['parts'])} parts, {len(model['holes'])} mounting holes, "
          f"{len(lines)} BOM lines, {sum(1 for ln in lines if not ln['aliases'])} without a part number")
    for ln in lines:
        if not ln["aliases"] and ln["placeable"]:
            print(f"  no barcode match possible for {', '.join(ln['refs'][:6])} ({ln['value']}): use Find")
    print(f"next: python check_model.py {a.name}")


if __name__ == "__main__":
    main()
