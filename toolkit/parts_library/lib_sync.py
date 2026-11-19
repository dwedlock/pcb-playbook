"""Sync a KiCad project's parts into the parts library.

Run after EVERY board generation (the project's after_route.ps1 calls it as its last step):

    python tools/lib_sync.py --project <project dir> --board <name> --rev <rev> [--status designed|ordered|assembled|tested]
                             [--datasheets <dir> ...] [--no-previews]

What it does (the project is only read, never written):
  1. symbols: every symbol the schematic uses (from its lib_symbols cache, exactly as placed) -> symbols/<name>.kicad_sym
     (project symbols keep their name; KiCad stock ones become <Lib>_<Name>);
  2. footprints: every footprint the board uses -> footprints/<name>.pretty (ours) or <name>_stock.pretty (KiCad's,
     frozen as used), with 3D model paths rewritten to ${<NAME>_LIB}/3dmodels (lib_common.py names the library);
  3. 3D models: copied into 3dmodels/;
  4. datasheets and vendor drawing files from --datasheets dirs -> datasheets/ (deduplicated by SHA-256, indexed);
  5. drawing tools: the project's footprint/symbol generators and pad data -> tools/drawing/<board>/;
  6. part records parts/<id>.json: symbol/footprint/3D refs, values, board usage (refs, DNP, status); hand-written fields
     (MPN, manufacturer, datasheet links, verification, stock, errata) are never overwritten;
  7. previews (kicad-cli SVG), CATALOG.md / catalog.html, boards.json and an append-only LOG.md entry.
A changed symbol or footprint is written and logged (git keeps the old one). Parts with OPEN errata that this board uses are
printed as warnings. Exit code is 0 unless the tool itself fails.
"""
import argparse
import glob
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib_common import (LIB, NAME, STOCK, LIB_VAR, SYM_FILE, FP_CUSTOM, FP_STOCK, MODELS, DATASHEETS, PARTS, PREVIEWS, BOARDS, BOARD_STATES,
                        local_config, today, slug, sha256, blocks, child_blocks, prop, normalized, load_json, save_json,
                        part_path, all_parts, log, part_status, run)
import lib_catalog

MODEL_VARS = ("KICAD10_3DMODEL_DIR", "KICAD9_3DMODEL_DIR", "KICAD8_3DMODEL_DIR", "KICAD7_3DMODEL_DIR", "KICAD6_3DMODEL_DIR",
              "KISYS3DMOD")
GENERIC = {"Device:R", "Device:C", "Device:C_Polarized", "Device:L", "Device:FerriteBead", "Device:D", "Device:R_Small",
           "Device:C_Small", "Device:LED", "Connector:TestPoint", "Mechanical:MountingHole_Pad", "Mechanical:MountingHole"}
DRAWING_TOOLS = ("build_footprints.py", "fpgen.py", "symdefs.py", "extract_*.py", "dump_symbol_pins.py", "sexp.py")


def lib_table(path, prj):
    libs = {}
    if os.path.exists(path):
        for m in re.finditer(r'\(lib\s*\(name\s*"([^"]+)"\)\s*\(type\s*"[^"]*"\)\s*\(uri\s*"([^"]+)"\)', open(path, encoding="utf-8").read()):
            libs[m.group(1)] = m.group(2).replace("${KIPRJMOD}", prj).replace("/", os.sep)
    return libs


def read_schematic(path):
    text = open(path, encoding="utf-8").read()
    ls = next(blocks(text, "lib_symbols"))
    cache = {}
    for raw in child_blocks(ls[2], 'symbol "'):
        cache[re.match(r'\(symbol "([^"]+)"', raw).group(1)] = raw
    inst = []
    for _s, _e, raw in blocks(text, "symbol", ls[1]):
        if not re.match(r"\(symbol\s*\(lib_id", raw):
            continue
        lib_id = re.search(r'\(lib_id "([^"]+)"', raw).group(1)
        ref = prop(raw, "Reference")
        if lib_id.startswith("power:") or ref.startswith("#"):
            continue
        inst.append(dict(lib_id=lib_id, ref=ref, value=prop(raw, "Value"), footprint=prop(raw, "Footprint"),
                         desc=prop(raw, "Description"), datasheet=prop(raw, "Datasheet"),
                         dnp=bool(re.search(r"\(dnp yes\)", raw))))
    return cache, inst


def lib_symbol_name(lib_id, project_sym_libs):
    lib, name = lib_id.split(":", 1)
    return name if lib in project_sym_libs else f"{lib}_{name}"


def rename_symbol(raw, lib_id, new):
    old_name = lib_id.split(":", 1)[1]
    raw = raw.replace(f'(symbol "{lib_id}"', f'(symbol "{new}"', 1)
    raw = re.sub(r'\(symbol "' + re.escape(old_name) + r'_(\d+)_(\d+)"', lambda m: f'(symbol "{new}_{m.group(1)}_{m.group(2)}"', raw)
    return raw


def fp_lib_of(fp_lib, project_fp_libs):
    return NAME if fp_lib in project_fp_libs else STOCK


def remap_fp_ref(s, project_fp_libs):
    if ":" not in s:
        return s
    lib, name = s.split(":", 1)
    return f"{fp_lib_of(lib, project_fp_libs)}:{name}"


FP_PROP = re.compile(r'(\(property "Footprint" ")((?:[^"\\]|\\.)*)(")')


def without_fp(raw):
    """Symbol text with its default footprint blanked: the library sets that field itself (see set_default_footprints)."""
    return FP_PROP.sub(lambda m: m.group(1) + m.group(3), raw, count=1)


def set_default_footprints(lib_syms):
    """A symbol that every board places on the same footprint gets that library footprint as its default, so it lands
    with the proven footprint when placed from the library. Symbols used on several footprints (R, C, ...) get none."""
    fps = {}
    for p in all_parts().values():
        if p.get("boards") and p["symbol"]["name"] in lib_syms:
            f = p.get("footprint", {})
            fps.setdefault(p["symbol"]["name"], set()).add(f"{f['lib']}:{f['name']}" if f.get("lib") else "")
    for name, fs in fps.items():
        fp = next(iter(fs)) if len(fs) == 1 else ""
        lib_syms[name] = FP_PROP.sub(lambda m: m.group(1) + fp + m.group(3), lib_syms[name], count=1)


def read_library_symbols():
    if not os.path.exists(SYM_FILE):
        return {}
    root = open(SYM_FILE, encoding="utf-8").read()
    return {re.match(r'\(symbol "([^"]+)"', r).group(1): r for r in child_blocks(root, 'symbol "')}


def write_library_symbols(syms):
    os.makedirs(os.path.dirname(SYM_FILE), exist_ok=True)
    body = "".join("\t" + raw.strip() + "\n" for _n, raw in sorted(syms.items()))   # KiCad ignores indentation
    with open(SYM_FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write('(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "parts_library")\n\t(generator_version "1.0")\n')
        f.write(body)
        f.write(")\n")


def resolve_model(path, prj, share):
    p = path
    for v in MODEL_VARS:
        p = p.replace("${" + v + "}", os.path.join(share or "", "3dmodels"))
    p = p.replace("${KIPRJMOD}", prj).replace("/", os.sep)
    if os.path.exists(p):
        return p
    base = os.path.basename(p)
    for root, _d, files in os.walk(prj):
        if base in files:
            return os.path.join(root, base)
    return None


def copy_if_changed(src, dst, changes, label):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst) and sha256(dst) == sha256(src):
        return False
    existed = os.path.exists(dst)
    shutil.copy2(src, dst)
    changes.append(f"{'changed' if existed else 'added'} {label}: {os.path.relpath(dst, LIB)}")
    return True


def sync_footprint(fp_ref, project_fp_libs, prj, cfg, changes, warnings, model_names):
    lib, name = fp_ref.split(":", 1)
    if lib in project_fp_libs:
        src = os.path.join(project_fp_libs[lib], name + ".kicad_mod")
        dst_dir = FP_CUSTOM
    else:
        src = os.path.join(cfg["kicad_share"] or "", "footprints", lib + ".pretty", name + ".kicad_mod")
        dst_dir = FP_STOCK
    if not os.path.exists(src):
        warnings.append(f"footprint {fp_ref}: source file not found ({src})")
        return None, None
    text = open(src, encoding="utf-8").read()
    models = []

    def fix_model(m):
        resolved = resolve_model(m.group(1), prj, cfg["kicad_share"])
        if not resolved:
            # KiCad ships no model for some footprints. Point at the library anyway, so a STEP dropped into 3dmodels/
            # under this name is picked up; lib_check lists it as missing until then.
            base = os.path.basename(m.group(1).replace("\\", "/"))
            if base not in model_names and not os.path.exists(os.path.join(MODELS, base)):
                warnings.append(f"footprint {fp_ref}: no 3D model in KiCad or the project; add {base} to 3dmodels/")
            models.append(base)
            model_names.add(base)
            return '(model "' + LIB_VAR + '/3dmodels/' + base + '"'
        base = os.path.basename(resolved)
        copy_if_changed(resolved, os.path.join(MODELS, base), changes, "3D model")
        sib = os.path.splitext(resolved)[0] + ".step"
        if sib != resolved and os.path.exists(sib):
            copy_if_changed(sib, os.path.join(MODELS, os.path.basename(sib)), changes, "3D model")
        models.append(base)
        model_names.add(base)
        return '(model "' + LIB_VAR + '/3dmodels/' + base + '"'

    text = re.sub(r'\(model "([^"]+)"', fix_model, text)
    dst = os.path.join(dst_dir, name + ".kicad_mod")
    os.makedirs(dst_dir, exist_ok=True)
    if os.path.exists(dst):
        old = open(dst, encoding="utf-8").read()
        if normalized(old) != normalized(text):
            open(dst, "w", encoding="utf-8", newline="\n").write(text)
            changes.append(f"changed footprint {os.path.basename(dst_dir)}:{name} (from {fp_ref}; previous version in git history)")
    else:
        open(dst, "w", encoding="utf-8", newline="\n").write(text)
        changes.append(f"added footprint {os.path.basename(dst_dir)}:{name}")
    pads = sorted(set(re.findall(r'\(pad "([^"]*)"', text)) - {""}, key=lambda s: (len(s), s))
    m3d = models[0] if models else None
    return f"{os.path.basename(dst_dir)[:-7]}:{name}", dict(pads=len(pads), pad_numbers=pads, model3d=m3d,
                                                          model3d_present=bool(m3d) and os.path.exists(os.path.join(MODELS, m3d)))


def sync_datasheets(dirs, board, changes, warnings):
    os.makedirs(os.path.join(DATASHEETS, "text"), exist_ok=True)
    index_path = os.path.join(DATASHEETS, "INDEX.json")
    index = load_json(index_path, {})
    by_hash = {v["sha256"]: k for k, v in index.items()}
    exts = (".pdf", ".zip", ".xlsx", ".dxf", ".step", ".stp")
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for root, _dirs, files in os.walk(d):
            if os.path.basename(root) in ("img",):
                continue
            for fn in files:
                src = os.path.join(root, fn)
                if fn.lower().endswith(".txt"):
                    dst = os.path.join(DATASHEETS, "text", fn)
                    copy_if_changed(src, dst, changes, "datasheet text")
                    continue
                if not fn.lower().endswith(exts):
                    continue
                if fn.lower().endswith(".pdf"):
                    with open(src, "rb") as fh:
                        if fh.read(5) != b"%PDF-":      # e.g. a saved "access denied" web page renamed .pdf
                            warnings.append(f"{src} is not a PDF (saved web page?); not copied")
                            continue
                h = sha256(src)
                if h in by_hash:
                    entry = index[by_hash[h]]
                    if src not in entry["sources"]:
                        entry["sources"].append(src)
                    if board not in entry["boards"]:
                        entry["boards"].append(board)
                    continue
                name = fn
                if name in index:                       # same name, different content: keep both
                    stem, ext = os.path.splitext(fn)
                    name = f"{stem}_{h[:8]}{ext}"
                shutil.copy2(src, os.path.join(DATASHEETS, name))
                index[name] = dict(sha256=h, sources=[src], boards=[board], added=today())
                by_hash[h] = name
                changes.append(f"added datasheet/vendor file {name}")
    save_json(index_path, dict(sorted(index.items())))
    return index


def sync_drawing_tools(prj, board, ds_dirs, changes):
    dest = os.path.join(LIB, "tools", "drawing", board)
    for pat in DRAWING_TOOLS:
        for src in glob.glob(os.path.join(prj, "scripts", pat)):
            copy_if_changed(src, os.path.join(dest, os.path.basename(src)), changes, "drawing tool")
    for d in ds_dirs:
        for src in glob.glob(os.path.join(d, "*pads*.json")) + glob.glob(os.path.join(d, "*_p[0-9]*.svg")):
            copy_if_changed(src, os.path.join(dest, "data", os.path.basename(src)), changes, "drawing data")


def auto_datasheet(rec, index):
    """Best-effort link from a part to datasheets whose file name contains its symbol/value (marked auto; a person or
    Claude confirms it)."""
    keys = {re.sub(r"[^A-Z0-9]", "", k.upper()) for k in [rec["symbol"]["name"].split("_")[-1]] + rec.get("values", [])}
    keys = {k for k in keys if len(k) >= 5 and not k.isdigit()}
    hits = []
    for fn in index:
        if not fn.lower().endswith(".pdf"):
            continue
        n = re.sub(r"[^A-Z0-9]", "", fn.upper())
        if any(k in n or (len(n) >= 6 and n.replace("PDF", "") in k) for k in keys):
            hits.append(fn)
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--board", required=True)
    ap.add_argument("--rev", required=True)
    ap.add_argument("--status", choices=BOARD_STATES, default=None,
                    help="board state; default keeps the stored state (or 'designed' for a new board)")
    ap.add_argument("--datasheets", nargs="*", default=None,
                    help="folders with datasheets/vendor files (default: <project>/ref and <project>/datasheetsfromhuman)")
    ap.add_argument("--no-previews", action="store_true")
    a = ap.parse_args()
    prj = os.path.abspath(a.project)
    cfg = local_config()
    sch = os.path.join(prj, a.board + ".kicad_sch")
    if not os.path.exists(sch):
        cands = glob.glob(os.path.join(prj, "*.kicad_sch"))
        if len(cands) != 1:
            sys.exit(f"cannot find the schematic for board {a.board} in {prj}")
        sch = cands[0]
    project_sym_libs = lib_table(os.path.join(prj, "sym-lib-table"), prj)
    project_fp_libs = lib_table(os.path.join(prj, "fp-lib-table"), prj)
    cache, inst = read_schematic(sch)

    boards = load_json(BOARDS, {})
    brec = boards.setdefault(a.board, {}).setdefault(a.rev, {})
    status = a.status or brec.get("status") or "designed"
    changes, warnings = [], []

    # ---- symbols
    lib_syms = read_library_symbols()
    used_syms = {}
    for i in inst:
        if i["lib_id"] in used_syms:
            continue
        raw = cache.get(i["lib_id"])
        if raw is None:
            warnings.append(f"symbol {i['lib_id']} not in the schematic cache")
            continue
        new = lib_symbol_name(i["lib_id"], project_sym_libs)
        raw = rename_symbol(raw, i["lib_id"], new)
        raw = re.sub(r'(\(property "Footprint" ")([^"]*)(")', lambda m: m.group(1) + remap_fp_ref(m.group(2), project_fp_libs) + m.group(3), raw)
        used_syms[i["lib_id"]] = new
        if new not in lib_syms:
            changes.append(f"added symbol {NAME}:{new}")
        elif normalized(without_fp(lib_syms[new])) != normalized(without_fp(raw)):
            changes.append(f"changed symbol {NAME}:{new} (from {a.board} {i['lib_id']}; previous version in git history)")
        lib_syms[new] = raw

    # ---- footprints and 3D models
    fp_info, model_names = {}, set()
    for fp in sorted({i["footprint"] for i in inst if i["footprint"]}):
        libref, info = sync_footprint(fp, project_fp_libs, prj, cfg, changes, warnings, model_names)
        if libref:
            fp_info[fp] = (libref, info)

    # ---- datasheets and drawing tools
    ds_dirs = a.datasheets if a.datasheets is not None else [os.path.join(prj, "ref"), os.path.join(prj, "datasheetsfromhuman")]
    index = sync_datasheets(ds_dirs, a.board, changes, warnings)
    sync_drawing_tools(prj, a.board, ds_dirs, changes)

    # ---- part records
    groups = {}
    for i in inst:
        groups.setdefault((i["lib_id"], i["footprint"]), []).append(i)
    parts = all_parts()
    seen = set()
    for (lib_id, fp), items in sorted(groups.items()):
        if lib_id not in used_syms:
            continue
        symname = used_syms[lib_id]
        fpname = fp.split(":", 1)[1] if ":" in fp else (fp or "none")
        pid = slug(symname) + "__" + slug(fpname)
        seen.add(pid)
        rec = parts.get(pid) or {
            "id": pid, "name": "", "category": "", "mpn": "", "manufacturer": "", "description": "",
            "datasheet": [], "kb": "", "verification": {}, "stock": [], "alternates": [], "notes": "",
            "boards": [], "errata": [], "history": []}
        is_new = pid not in parts
        sym_raw = lib_syms[symname]
        pin_numbers = sorted(set(re.findall(r'\(number "([^"]*)"', sym_raw)), key=lambda s: (len(s), s))
        rec["symbol"] = dict(lib=NAME, name=symname, source=lib_id, pins=len(pin_numbers), pin_numbers=pin_numbers)
        if fp in fp_info:
            libref, info = fp_info[fp]
            rec["footprint"] = dict(lib=libref.split(":")[0], name=fpname, source=fp, pads=info["pads"],
                                    pad_numbers=info["pad_numbers"], model3d=info["model3d"],
                                    model3d_present=info["model3d_present"])
        else:
            rec["footprint"] = dict(lib=None, name=fpname, source=fp, pads=0, pad_numbers=[], model3d=None)
        values = sorted(set(rec.get("values", [])) | {i["value"] for i in items})
        rec["values"] = values
        if not rec.get("name"):
            rec["name"] = (items[0]["value"] if lib_id not in GENERIC else f"{lib_id.split(':')[1]} {fpname}")
        if not rec.get("description"):
            rec["description"] = prop(cache[lib_id], "Description") or items[0]["desc"]
        if not rec.get("category"):
            rec["category"] = lib_id.split(":")[0] if lib_id.split(":")[0] not in project_sym_libs else "Custom"
        refs = sorted({i["ref"] for i in items}, key=lambda r: (re.sub(r"\d", "", r), int(re.sub(r"\D", "", r) or 0)))
        dnp = sorted({i["ref"] for i in items if i["dnp"]})
        rec["boards"] = [b for b in rec.get("boards", []) if not (b["board"] == a.board and b["rev"] == a.rev)]
        roles = sorted({i["desc"] for i in items if i["desc"]})[:12]     # what each placement is for on this board
        rec["boards"].append(dict(board=a.board, rev=a.rev, refs=refs, dnp=dnp, qty=len(refs) - len(dnp), status=status,
                                  synced=today(), roles=roles))
        if not rec.get("datasheet"):
            auto = auto_datasheet(rec, index)
            if auto:
                rec["datasheet"] = [dict(file=f, auto=True) for f in auto]
        url = next((i["datasheet"] for i in items if i["datasheet"].startswith("http")), "")
        if url and not rec.get("datasheet_url"):
            rec["datasheet_url"] = url
        if is_new:
            rec["history"].append(dict(date=today(), event=f"added from {a.board} rev {a.rev}"))
        rec["status"] = part_status(rec)
        save_json(part_path(pid), rec)
        if is_new:
            changes.append(f"added part {pid}")
        for e in rec.get("errata", []):
            if e.get("status") == "open":
                warnings.append(f"OPEN ERRATUM {e['id']} on part {pid} ({', '.join(refs)}): {e['summary']}")
    # parts that this board/rev no longer uses
    for pid, rec in parts.items():
        if pid in seen:
            continue
        before = len(rec.get("boards", []))
        rec["boards"] = [b for b in rec.get("boards", []) if not (b["board"] == a.board and b["rev"] == a.rev)]
        if len(rec["boards"]) != before:
            rec["history"].append(dict(date=today(), event=f"no longer used by {a.board} rev {a.rev}"))
            rec["status"] = part_status(rec)
            save_json(part_path(pid), rec)
            changes.append(f"part {pid} no longer used by {a.board} rev {a.rev}")

    # a symbol or footprint that changed while another board (or revision) also uses it: the library now holds this board's
    # version, which is not what the other board was built with. Say so, every time, so it is fixed at the source.
    changed_sym = {re.match(r"changed symbol \w+:(\S+)", c).group(1) for c in changes if c.startswith("changed symbol")}
    changed_fp = {re.match(r"changed footprint \S+?:(.+?) \(from", c).group(1) for c in changes if c.startswith("changed footprint")}
    for pid, rec in all_parts().items():
        others = sorted({f"{b['board']} rev {b['rev']}" for b in rec.get("boards", [])
                         if not (b["board"] == a.board and b["rev"] == a.rev)})
        if not others:
            continue
        if rec["symbol"]["name"] in changed_sym:
            warnings.append(f"symbol {rec['symbol']['name']} changed, but {', '.join(others)} also uses it: check both boards")
        if rec.get("footprint", {}).get("name") in changed_fp:
            warnings.append(f"footprint {rec['footprint']['name']} changed, but {', '.join(others)} also uses it: check both boards")
    warnings = list(dict.fromkeys(warnings))

    set_default_footprints(lib_syms)
    write_library_symbols(lib_syms)

    brec.update(dict(status=status, project=prj, synced=today(), parts=len(seen)))
    save_json(BOARDS, boards)

    # ---- previews and catalog
    if not a.no_previews and cfg.get("kicad_cli"):
        lib_catalog.render_previews(cfg["kicad_cli"])
    lib_catalog.build()

    missing_ds = [pid for pid in seen if not all_parts()[pid].get("datasheet")]
    kinds = {}
    for c in changes:
        k = re.sub(r"[: (].*$", "", c.split(" ", 1)[1]) if " " in c else c
        kinds[c.split(" ", 1)[0] + " " + k] = kinds.get(c.split(" ", 1)[0] + " " + k, 0) + 1
    design = [c for c in changes if re.match(r"(added|changed) (symbol|footprint|part)|part .* no longer", c)]
    log([f"sync {a.board} rev {a.rev} ({status})",
         f"{len(seen)} parts, {len(used_syms)} symbols, {len(fp_info)} footprints, {len(model_names)} 3D models",
         f"{len(changes)} changes: " + (", ".join(f"{n} {k}" for k, n in sorted(kinds.items())) if changes else "none"),
         *[f"  {c}" for c in design if c.startswith("changed") or "no longer" in c],
         f"{len(warnings)} warnings" + (": " + "; ".join(warnings) if warnings else ""),
         f"{len(missing_ds)} parts without a datasheet link"])
    print(f"library sync {a.board} rev {a.rev}: {len(seen)} parts, {len(changes)} changes, {len(warnings)} warnings")
    for w in warnings:
        print("  WARNING", w)
    if missing_ds:
        print(f"  {len(missing_ds)} parts have no datasheet link yet (see CATALOG.md)")


if __name__ == "__main__":
    main()
