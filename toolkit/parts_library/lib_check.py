"""Integrity check for the parts library. Run after any sync or hand edit; exit code 1 if anything is broken.

    python tools/lib_check.py [--no-kicad]

Checks:
  1. every part record points at a symbol, footprint, 3D model and datasheet files that exist in the library;
  2. every symbol pin number has a footprint pad (a pin with no pad is a wrong footprint or a wrong symbol);
     footprint pads with no pin are listed as notes (thermal / mechanical pads are normal);
  3. every symbol's Footprint field names a footprint in the library;
  4. datasheets/INDEX.json matches the files (presence and SHA-256);
  5. KiCad can load the symbol library and both footprint libraries (kicad-cli export to a temp folder);
  6. open errata (listed, not failed: they are known problems, tracked in ERRATA.md).
"""
import argparse
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib_common import (LIB, NAME, STOCK, LIB_VAR, SYM_FILE, FP_CUSTOM, FP_STOCK, MODELS, DATASHEETS, all_parts, child_blocks, load_json, sha256,
                        local_config, run, prop)

# pads that never need a symbol pin: thermal/exposed pads, mounting/shield tabs, unnamed mechanical pads
MECH_PAD = re.compile(r"^(|EP|MP\d*|SH\d*|S\d*|PAD|TAB|G\d*)$", re.I)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-kicad", action="store_true", help="skip the kicad-cli load test")
    a = ap.parse_args()
    errors, notes = [], []
    parts = all_parts()
    syms = {}
    if os.path.exists(SYM_FILE):
        root = open(SYM_FILE, encoding="utf-8").read()
        syms = {re.match(r'\(symbol "([^"]+)"', r).group(1): r for r in child_blocks(root, 'symbol "')}
    fp_dirs = {NAME: FP_CUSTOM, STOCK: FP_STOCK}

    for pid, p in parts.items():
        s, f = p.get("symbol", {}), p.get("footprint", {})
        if s.get("name") not in syms:
            errors.append(f"{pid}: symbol {s.get('name')} missing from symbols/{NAME}.kicad_sym")
        if not p.get("boards") and not p.get("keep"):
            notes.append(f"{pid}: not used by any board (set \"keep\": true to keep it as a stock part)")
        if f.get("lib"):
            path = os.path.join(fp_dirs.get(f["lib"], ""), f["name"] + ".kicad_mod")
            if not os.path.exists(path):
                errors.append(f"{pid}: footprint {f['lib']}:{f['name']} missing")
            else:
                text = open(path, encoding="utf-8").read()
                fp_pads = set(re.findall(r'\(pad "([^"]*)"', text)) - {""}
                for m in re.findall(r'\(model "([^"]+)"', text):
                    local = m.replace(LIB_VAR, LIB).replace("/", os.sep)
                    if LIB_VAR not in m:
                        errors.append(f"{pid}: footprint {f['name']} has a model path outside the library: {m}")
                    elif not os.path.exists(local):
                        notes.append(f"{pid}: no 3D model yet (add {os.path.basename(local)} to 3dmodels/)")
        elif f.get("name") not in ("", "none", None):
            errors.append(f"{pid}: footprint {f.get('source')} was never copied into the library")
        # pins and pads read from the library files themselves, not from the record, so a hand-edited file is caught
        pins = set(re.findall(r'\(number "([^"]*)"', syms.get(s.get("name"), "")))
        pads = fp_pads if f.get("lib") and os.path.exists(path) else set()
        if f.get("lib") and pins and pads:
            no_pad = sorted(pins - pads)
            if no_pad:
                errors.append(f"{pid}: symbol pins with no footprint pad: {', '.join(no_pad[:20])}")
            extra = sorted(x for x in pads - pins if not MECH_PAD.match(x))
            if extra:
                notes.append(f"{pid}: footprint pads with no symbol pin: {', '.join(extra[:20])}")
        for d in p.get("datasheet", []):
            if not os.path.exists(os.path.join(DATASHEETS, d["file"])):
                errors.append(f"{pid}: datasheet {d['file']} missing from datasheets/")
        if not p.get("datasheet") and not p.get("datasheet_url"):
            notes.append(f"{pid}: no datasheet")
        for e in p.get("errata", []):
            if e.get("status") == "open":
                notes.append(f"OPEN ERRATUM {e['id']} on {pid}: {e['summary']}")

    for name, raw in syms.items():
        fp = prop(raw, "Footprint")
        if fp and ":" in fp:
            lib, fpn = fp.split(":", 1)
            if lib not in fp_dirs or not os.path.exists(os.path.join(fp_dirs[lib], fpn + ".kicad_mod")):
                notes.append(f"symbol {name}: default Footprint field {fp} is not in the library")

    index = load_json(os.path.join(DATASHEETS, "INDEX.json"), {})
    for fn, v in index.items():
        path = os.path.join(DATASHEETS, fn)
        if not os.path.exists(path):
            errors.append(f"datasheet {fn} is in INDEX.json but missing")
        elif sha256(path) != v["sha256"]:
            errors.append(f"datasheet {fn} does not match its INDEX.json hash")
    if os.path.isdir(DATASHEETS):
        for fn in os.listdir(DATASHEETS):
            if os.path.isfile(os.path.join(DATASHEETS, fn)) and fn != "INDEX.json" and fn not in index:
                notes.append(f"datasheet {fn} is not in INDEX.json")

    if not a.no_kicad:
        cli = local_config().get("kicad_cli")
        if not cli:
            errors.append("kicad-cli not found; cannot prove KiCad loads the libraries (use --no-kicad to skip)")
        else:
            with tempfile.TemporaryDirectory() as tmp:
                r = run([cli, "sym", "export", "svg", "-o", tmp, SYM_FILE])
                n = len([x for x in os.listdir(tmp) if x.endswith(".svg")])
                if r.returncode != 0 or (syms and n == 0):
                    errors.append(f"KiCad could not load the symbol library: {(r.stdout + r.stderr).strip()[-300:]}")
            for lib, d in fp_dirs.items():
                if not os.path.isdir(d):
                    continue
                want = len([x for x in os.listdir(d) if x.endswith(".kicad_mod")])
                with tempfile.TemporaryDirectory() as tmp:
                    r = run([cli, "fp", "export", "svg", "-o", tmp, d])
                    n = len([x for x in os.listdir(tmp) if x.endswith(".svg")])
                    if r.returncode != 0 or n < want:
                        errors.append(f"KiCad loaded {n}/{want} footprints from {lib}: {(r.stdout + r.stderr).strip()[-300:]}")

    for n in notes:
        print("note ", n)
    for e in errors:
        print("ERROR", e)
    print(f"lib_check: {len(parts)} parts, {len(syms)} symbols, {len(errors)} errors, {len(notes)} notes")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
