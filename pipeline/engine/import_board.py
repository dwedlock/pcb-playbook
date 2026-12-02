"""A board begun elsewhere: review a copy of the person's KiCad project, then carry it into this board's sources at the
level the owner picks (pipeline/README.md, "A board begun elsewhere"; docs/02 section 88). Run with KiCad's python.

    pcb.py <board> import <a COPY of their project: its folder, its .kicad_pro, or a .zip>      review
    pcb.py <board> import-apply redraw | circuit | placement | copper                          apply
    gate B, on a board imported at "copper"                                                    copper

review   copies the project into import/source/ and never writes to the path it was given (every file there is hashed
         before and after; a change stops the run). From a scratch copy it reads: the KiCad versions that saved it, the
         circuit (parts, nets, symbols, order codes), ERC and DRC under their own settings, DRC under the house rules
         (JLC's limits, the pipeline's 0.13 mm Default clearance, their net classes), schematic against board, how
         much is placed and routed, their rules and net classes. Writes import/IMPORT_REVIEW.md, import/review.json,
         their schematic as a PDF and two renders, and recommends a level. It writes no source file.
apply    writes the board's sources from import/source/ at the owner's level:
           redraw     nothing carried: scripts/design.py is written again from their schematic (import/their_schematic.pdf)
           circuit    scripts/design.py (every part with its own reference, value, footprint, order codes and pin nets),
                      scripts/symbols_<name>.py (their symbols as box symbols where KiCad's own differ), footprints
                      that are not KiCad's own as they sit on their board (<name>_imported.pretty), their net classes
           placement  the circuit, and scripts/placement.py: their outline, their silk and rule areas, and every part
                      they placed inside the outline, where they put it (the rest placed by gate A)
           copper     the placement, and board.py IMPORTED_COPPER: gate B starts from their copper
copper   (gate B) lays their tracks, arcs, vias and zones on the board from import/source/, moved into the pipeline's
         frame and locked. Each of their nets is found through the pads it touches, so a net renamed at gate P keeps its
         copper; a net whose pads now sit on two nets, or whose part moved, loses it (gateB/import_copper.json).
"""
import datetime
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

ENGINE = os.path.dirname(os.path.abspath(__file__))
if ENGINE not in sys.path:
    sys.path.insert(0, ENGINE)
import netnames as NN                                           # noqa: E402
import sexp                                                     # noqa: E402
import toolpaths                                                # noqa: E402

PRJ = os.environ.get("PCB_PROJECT", os.getcwd())
IMP = os.path.join(PRJ, "import")
SRC = os.path.join(IMP, "source")
WORK = os.path.join(IMP, "work")
LEVELS = ("redraw", "circuit", "placement", "copper")
BX0, BY0 = 20.0, 20.0                       # gen_pcb.py's page frame: the board's lower-left corner at (20, 20 + H)
SAFE = re.compile(r"[^A-Za-z0-9_+.\-]")
MARK = "IMPORTED by engine/import_board.py"
SKIP_DIR = re.compile(r"(-backups|^\.history|^__pycache__|^\.git)$")
SKIP_FILE = re.compile(r"(^~.*\.lck$|^fp-info-cache$|^_autosave-|\.bak$|^\.DS_Store$)")
MAX_FILES, MAX_BYTES = 3000, 300e6          # a project folder, not a home folder
MPN_KEYS = ("mpn", "manufacturer part number", "manufacturer_part_number", "mfr. part #", "mfr part #", "mfr part",
            "mfr. part number", "mfg part #", "manufacturer pn", "part number", "partnumber", "pn")
LCSC_KEYS = ("lcsc", "lcsc part", "lcsc part #", "lcsc#", "lcsc part number", "lcsc_part", "jlcpcb part #",
             "jlcpcb part", "jlc part", "jlcpcb", "jlc")
COPY_NOTE = ("Upload a COPY of the project, never the only one, and keep your own saved copy: the pipeline reads only "
             "its own copy (import/source/) and checks that the folder it was given is unchanged, but a copy is the "
             "safe way to hand work over.")


def cli():
    return toolpaths.kicad_cli()


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def walk(root):
    """Every file under root that a project copy carries (KiCad's backups, lock files and caches left out)."""
    out = []
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if not SKIP_DIR.search(x))
        out += [os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/") for f in sorted(files)
                if not SKIP_FILE.search(f)]
    return out


def manifest(root):
    """{relative path: sha256} of a folder, or {name: sha256} of one file (a .zip)."""
    if os.path.isfile(root):
        return {os.path.basename(root): sha(root)}
    files = walk(root)
    if len(files) > MAX_FILES or sum(os.path.getsize(os.path.join(root, f)) for f in files) > MAX_BYTES:
        raise SystemExit(f"{root}: {len(files)} files: give the KiCad project's own folder (or a .zip of it), not a "
                         "folder that holds more than one project")
    return {f: sha(os.path.join(root, f)) for f in files}


def write_manifest(m, path):
    open(path, "w", encoding="utf-8", newline="\n").write("".join(f"{h}  {f}\n" for f, h in sorted(m.items())))


def read_manifest(path):
    out = {}
    for ln in open(path, encoding="utf-8"):
        h, f = ln.rstrip("\n").split("  ", 1)
        out[f] = h
    return out


# ================================================================================================================ copy
def unzip(zpath, dst):
    """A zip into dst, refusing any member that would land outside it (absolute paths, '..')."""
    with zipfile.ZipFile(zpath) as z:
        for m in z.infolist():
            name = m.filename.replace("\\", "/")
            if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in name.split("/"):
                raise SystemExit(f"{zpath}: member {m.filename!r} would land outside the folder: refusing the zip")
        z.extractall(dst)
    tops = [x for x in os.listdir(dst) if not x.startswith("__MACOSX")]
    return os.path.join(dst, tops[0]) if len(tops) == 1 and os.path.isdir(os.path.join(dst, tops[0])) else dst


def take_copy(given):
    """import/source/ from the path given (a folder, a .kicad_pro in it, or a .zip). Returns (manifest of what was
    given, the folder copied). An earlier upload is kept only if it is the same files."""
    if given.endswith(".kicad_pro"):
        given = os.path.dirname(given)
    if not os.path.exists(given):
        raise SystemExit(f"{given}: not found")
    if os.path.commonpath([os.path.abspath(given), PRJ]) == PRJ:
        raise SystemExit(f"{given} is inside this board's folder: give the copy where it was uploaded")
    before = manifest(given)
    os.makedirs(IMP, exist_ok=True)
    tmp = os.path.join(IMP, ".incoming")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    if os.path.isfile(given):
        if not zipfile.is_zipfile(given):
            raise SystemExit(f"{given}: give the project folder, its .kicad_pro or a .zip of the folder")
        root = unzip(given, tmp)
    else:
        root = os.path.join(tmp, "p")
        os.makedirs(root)
        for f in walk(given):
            os.makedirs(os.path.dirname(os.path.join(root, f)), exist_ok=True)
            shutil.copy2(os.path.join(given, f), os.path.join(root, f))
    incoming = manifest(root)
    if os.path.isdir(SRC):
        if manifest(SRC) != incoming:
            shutil.rmtree(tmp)
            raise SystemExit("import/source/ already holds a different upload. Replacing it is the owner's call: move "
                             "import/ aside (or delete it once the owner says so) and run again")
        shutil.rmtree(tmp)
    else:
        shutil.move(root, SRC)
        shutil.rmtree(tmp, ignore_errors=True)
    write_manifest(manifest(SRC), os.path.join(IMP, "source.sha256"))
    return before, given


def find_project(root):
    """(folder relative to root, base name) of the one KiCad project in root (or one level down)."""
    pros = sorted(glob.glob(os.path.join(root, "*.kicad_pro"))) or sorted(glob.glob(os.path.join(root, "*", "*.kicad_pro")))
    if not pros:
        sch = sorted(glob.glob(os.path.join(root, "**", "*.kicad_sch"), recursive=True))
        if sch:
            pros = [sch[0][:-len(".kicad_sch")] + ".kicad_pro"]
        else:
            old = sorted(f for f in walk(root) if f.endswith((".pro", ".sch", ".brd")))
            raise SystemExit("no KiCad 6 or later project in the upload" + (
                f" ({', '.join(old[:3])}: a KiCad 5 or EAGLE design). Ask the owner to open a copy in KiCad, save it "
                "there (KiCad converts it), and upload that" if old else ""))
    if len(pros) > 1:
        raise SystemExit("more than one KiCad project in the upload: " + ", ".join(os.path.relpath(p, root) for p in pros)
                         + ". Give the .kicad_pro of the one to import")
    p = pros[0]
    return os.path.relpath(os.path.dirname(p), root), os.path.basename(p)[:-len(".kicad_pro")]


def file_version(path):
    """(format version, generator version) from a KiCad file's first line."""
    if not os.path.exists(path):
        return None
    head = open(path, encoding="utf-8", errors="replace").read(600)
    v = re.search(r"\(version\s+(\d+)\)", head)
    g = re.search(r'\(generator_version\s+"([^"]+)"\)', head)
    return dict(format=int(v.group(1)) if v else None, kicad=g.group(1) if g else None)


def kicad_version():
    r = subprocess.run([cli(), "version"], capture_output=True, text=True)
    return (r.stdout or "").strip()


# ================================================================================================================ circuit
def val(node, key, default=""):
    f = sexp.first(node, key)
    return f[1] if f and len(f) > 1 else default


def field(fields, keys):
    low = {k.strip().lower(): v for k, v in fields.items()}
    return next((low[k].strip() for k in keys if low.get(k, "").strip() not in ("", "~")), "")


def net_name(raw):
    """Their net name as a pipeline net name: '/SDA' -> 'SDA', '/sub/SDA' -> 'sub_SDA', 'Net-(R1-Pad2)' -> 'N_R1-Pad2';
    None for a pin left unconnected."""
    if raw.startswith("unconnected-"):
        return None
    m = re.fullmatch(r"Net-\((.+)\)", raw)
    new = ("N_" + m.group(1)) if m else NN.path(raw)
    return SAFE.sub("_", new.replace("{slash}", "_").replace("/", "_")) or "N"


def read_netlist(path):
    """(comps, nets): comps {ref: value, fp, lib, part, fields, props, sheet, pins {pin: raw net}}; nets {raw: [(ref,
    pin, type)]}. From a KiCad s-expression netlist (kicad-cli sch export netlist --format kicadsexpr)."""
    nl = sexp.parse(open(path, encoding="utf-8").read())
    comps = {}
    for c in sexp.find(sexp.first(nl, "components"), "comp"):
        fl = sexp.first(c, "fields")
        fields = {val(f, "name"): (f[2] if len(f) > 2 else "") for f in (sexp.find(fl, "field") if fl else [])}
        props = {val(p, "name"): val(p, "value") for p in sexp.find(c, "property")}
        ls, sp = sexp.first(c, "libsource"), sexp.first(c, "sheetpath")
        comps[val(c, "ref")] = dict(value=val(c, "value"), fp=val(c, "footprint"), lib=val(ls, "lib"),
                                    part=val(ls, "part"), fields=fields, props=props, desc=val(ls, "description"),
                                    sheet=(val(sp, "names") if sp else "/"), ds=val(c, "datasheet"), pins={})
    nets = {}
    for n in sexp.find(sexp.first(nl, "nets"), "net"):
        raw = val(n, "name")
        for nd in sexp.find(n, "node"):
            r, pin = val(nd, "ref"), val(nd, "pin")
            nets.setdefault(raw, []).append((r, pin, val(nd, "pintype").split("+")[0]))
            if r in comps:
                comps[r]["pins"][pin] = raw
    return comps, nets


def net_map(nets):
    """{their raw name: pipeline name or None}, every pipeline name unique ignoring case."""
    out, used = {}, {}
    for raw in sorted(nets):
        new = net_name(raw)
        if new is not None:
            base, k = new, 2
            while new.lower() in used and used[new.lower()] != raw:
                new, k = f"{base}_{k}", k + 1
            used[new.lower()] = raw
        out[raw] = new
    return out


TYPES = {"power_in", "power_out", "input", "output", "bidirectional", "passive", "open_collector", "open_emitter",
         "tri_state", "no_connect", "unspecified"}


def sym_info(s):
    """(pins [(number, name, type)], units with pins, any hidden pin) of a schematic library symbol."""
    pins, units, hidden, stack = {}, set(), False, [s]
    while stack:
        x = stack.pop()
        for ch in x[1:]:
            if isinstance(ch, list) and ch and ch[0] == "symbol":
                stack.append(ch)
            elif isinstance(ch, list) and ch and ch[0] == "pin":
                typ, num, nm = str(ch[1]), val(ch, "number"), val(ch, "name")
                m = re.search(r"_(\d+)_\d+$", str(x[1])) if x is not s else None
                if m and m.group(1) != "0":
                    units.add(m.group(1))
                hidden = hidden or any(c == "hide" or (isinstance(c, list) and c[:2] == ["hide", "yes"]) for c in ch)
                pins.setdefault(num, (num, nm if nm not in ("", "~") else f"P{num}", typ if typ in TYPES else "passive"))
    return sorted(pins.values(), key=lambda p: (len(p[0]), p[0])), units, hidden


_klib = {}


def kicad_symbol(lib, part):
    """KiCad's own copy of lib:part (this machine's KiCad), or None."""
    p = os.path.join(toolpaths.kicad_share(), "symbols", lib + ".kicad_sym")
    if p not in _klib:
        _klib[p] = ({str(s[1]): s for s in sexp.find(sexp.parse(open(p, encoding="utf-8").read()), "symbol")}
                    if os.path.exists(p) else {})
    return _klib[p].get(part)


def symbols(sch_path, comps, name):
    """{lib:part: the symbol the pipeline uses} and the board's SYMS: KiCad's own symbol where this KiCad's copy has the
    same pins (numbers, names, types), one unit and no hidden pin; else a box symbol from their schematic's embedded
    copy. Two-pin R, C and L of theirs become Device:R / C / L (passives.py then picks their JLC parts)."""
    t = sexp.parse(open(sch_path, encoding="utf-8").read())
    lib_syms = {}
    for sch in [t] + [sexp.parse(open(p, encoding="utf-8").read()) for p in
                      glob.glob(os.path.join(os.path.dirname(sch_path), "**", "*.kicad_sch"), recursive=True)
                      if os.path.abspath(p) != os.path.abspath(sch_path)]:
        ls = sexp.first(sch, "lib_symbols")
        for s in (sexp.find(ls, "symbol") if ls else []):
            lib_syms.setdefault(str(s[1]), s)
    SYMS, use, notes = {}, {}, []
    for ref, c in sorted(comps.items()):
        lid = f"{c['lib']}:{c['part']}"
        if lid in use:
            continue
        s = lib_syms.get(lid)
        pins, units, hidden = sym_info(s) if s else ([], set(), False)
        if not pins and c["pins"]:
            pins = [(p, f"P{p}", "passive") for p in sorted(c["pins"], key=lambda q: (len(q), q))]
        k = kicad_symbol(c["lib"], c["part"])
        if k is not None and sym_info(k)[0] == pins and len(units) <= 1 and not hidden:
            use[lid] = (lid, "stock")
            continue
        pre = re.match(r"[A-Za-z_]*", ref).group(0).upper()
        if pre in ("R", "C", "L") and [p[0] for p in pins] == ["1", "2"] and all(p[2] == "passive" for p in pins):
            use[lid] = (f"Device:{pre}", "passive")
            continue
        nm = SAFE.sub("_", c["part"] or lid)
        while nm in SYMS:
            nm += "_"
        SYMS[nm] = dict(pins=pins, ref=pre or "U", fp=c["fp"], ds="", desc=f"{c['part']} (their symbol {lid}: CHECK "
                        "every pin against the datasheet at gate P)")
        use[lid] = (f"{name}:{nm}", "box" + (", their units merged" if len(units) > 1 else "") +
                    (", hidden pins shown" if hidden else ""))
        missing = sorted(set(c["pins"]) - {p[0] for p in pins})
        if missing:
            notes.append(f"{ref}: netlist pins {missing} are not on their symbol {lid}")
    return use, SYMS, notes


# ================================================================================================================ board
def frame(b):
    """(dx, dy, W, H): their page coordinates + (dx, dy) = the pipeline's page coordinates (gen_pcb.py: the board's
    outline box from (20, 20)); W x H the outline box in mm, measured on the centre of the Edge.Cuts lines (KiCad's
    own box takes in the line width: a 70 mm board drawn with a 0.1 mm line would come out 70.1)."""
    import pcbnew
    TO = pcbnew.ToMM
    x0 = y0 = x1 = y1 = None
    for d in list(b.GetDrawings()) + [g for fp in b.GetFootprints() for g in fp.GraphicalItems()]:
        if d.GetLayer() != pcbnew.Edge_Cuts or d.GetClass() != "PCB_SHAPE":
            continue
        bb, half = d.GetBoundingBox(), d.GetWidth() // 2
        l, t, r, u = bb.GetX() + half, bb.GetY() + half, bb.GetRight() - half, bb.GetBottom() - half
        x0, y0 = (l if x0 is None else min(x0, l)), (t if y0 is None else min(y0, t))
        x1, y1 = (r if x1 is None else max(x1, r)), (u if y1 is None else max(y1, u))
    if x0 is None:
        bb = b.GetBoardEdgesBoundingBox()
        x0, y0, x1, y1 = bb.GetX(), bb.GetY(), bb.GetRight(), bb.GetBottom()
    return BX0 - TO(x0), BY0 - TO(y0), round(TO(x1 - x0), 3), round(TO(y1 - y0), 3)


def their_pcb():
    """Their .kicad_pcb in import/source/ (read only)."""
    meta = json.load(open(os.path.join(IMP, "review.json"), encoding="utf-8"))
    return os.path.join(SRC, meta["project"]["dir"], meta["project"]["base"] + ".kicad_pcb"), meta


def board_facts(b, comps, nmap):
    """Outline, layers, placement and copper of their board, and how far it is routed."""
    import pcbnew
    TO = pcbnew.ToMM
    poly = pcbnew.SHAPE_POLY_SET()
    closed = bool(b.GetBoardPolygonOutlines(poly, False)) and poly.OutlineCount() > 0
    dx, dy, W, H = frame(b)
    fps, inside, off = {}, 0, []
    for fp in b.GetFootprints():
        r = fp.GetReference()
        pos = fp.GetPosition()
        ins = closed and poly.Contains(pos)
        inside += bool(ins)
        if not ins:
            off.append(r)
        fps[r] = dict(fp=fp.GetFPIDAsString(), x=round(TO(pos.x), 4), y=round(TO(pos.y), 4),
                      rot=round(fp.GetOrientationDegrees() % 360, 4), side="B" if fp.IsFlipped() else "F",
                      inside=bool(ins), pads=len(list(fp.Pads())),
                      board_only=bool(fp.GetAttributes() & pcbnew.FP_BOARD_ONLY))
    tr = [t for t in b.GetTracks()]
    copper = dict(tracks=sum(t.GetClass() == "PCB_TRACK" for t in tr), arcs=sum(t.GetClass() == "PCB_ARC" for t in tr),
                  vias=sum(t.GetClass() == "PCB_VIA" for t in tr),
                  zones=sum(1 for z in b.Zones() if not z.GetIsRuleArea()),
                  rule_areas=sum(1 for z in b.Zones() if z.GetIsRuleArea()),
                  track_mm=round(sum(TO(t.GetLength()) for t in tr if t.GetClass() != "PCB_VIA"), 1),
                  widths=sorted({round(TO(t.GetWidth()), 3) for t in tr if t.GetClass() != "PCB_VIA"}),
                  via_sizes=sorted({(round(TO(t.GetWidth(pcbnew.F_Cu)), 3), round(TO(t.GetDrillValue()), 3))
                                    for t in tr if t.GetClass() == "PCB_VIA"}),
                  zone_nets=sorted({z.GetNetname() for z in b.Zones() if not z.GetIsRuleArea()}),
                  per_layer={pcbnew.BOARD.GetStandardLayerName(l): sum(1 for t in tr if t.GetClass() != "PCB_VIA"
                                                                         and t.GetLayer() == l)
                             for l in b.GetEnabledLayers().CuStack()})
    # their schematic against their board, pad by pad (the pipeline builds from the schematic)
    pad_net = {}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNumber():
                pad_net.setdefault((fp.GetReference(), p.GetNumber()), p.GetNetname())
    sch_refs = {r for r, c in comps.items() if "exclude_from_board" not in c["props"]}
    mism = []
    for r in sorted(sch_refs & set(fps)):
        for pin, raw in sorted(comps[r]["pins"].items()):
            got = pad_net.get((r, pin))
            if got is None:
                mism.append(f"{r}.{pin}: on the schematic, no such pad on the board")
            elif (nmap.get(raw) or "") != (nmap.get(got, net_name(got) if got else None) or "") and \
                    not (raw.startswith("unconnected-") and not got):
                mism.append(f"{r}.{pin}: schematic {raw}, board {got or '(none)'}")
    ltype = {pcbnew.LT_SIGNAL: "signal", pcbnew.LT_POWER: "power", pcbnew.LT_MIXED: "mixed",
             getattr(pcbnew, "LT_JUMPER", -9): "jumper"}
    layers = [dict(id=int(l), canon=pcbnew.BOARD.GetStandardLayerName(l), name=b.GetLayerName(l),
                   type=ltype.get(b.GetLayerType(l), "signal")) for l in b.GetEnabledLayers().CuStack()]
    # routed: the ratsnest left with their copper (zones filled) against the links a bare placement needs (one fewer
    # than the pads of each net). Nothing reads the zone list after the fill: pcbnew leaves it unusable
    per_net = {}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname():
                per_net[p.GetNetname()] = per_net.get(p.GetNetname(), 0) + 1
    total = sum(n - 1 for n in per_net.values())
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    left = min(total, b.GetConnectivity().GetUnconnectedCount(False))
    return dict(outline=dict(closed=closed, w=W, h=H, area=round(poly.Area() / 1e12, 2) if closed else None,
                             dx=round(dx, 4), dy=round(dy, 4)),
                copper_layers=b.GetCopperLayerCount(), layers=layers,
                thickness=round(TO(b.GetDesignSettings().GetBoardThickness()), 3),
                footprints=len(fps), placed_inside=inside, outside=sorted(off), fps=fps,
                copper=copper, ratsnest=dict(total=total, left=left,
                                             routed=round(1 - left / total, 3) if total else None),
                parity=dict(missing=sorted(sch_refs - set(fps)),
                            board_only=sorted(set(fps) - set(comps)), pad_mismatch=mism))


def house_drc(pcb, pro, out_json):
    """DRC of their board under the house rules: JLC's floors (house_rules.py), the pipeline's Default class
    (netclasses.house_default) and their own net classes, as the pipeline will check it once carried."""
    import house_rules
    import make_project
    import netclasses
    import vias
    d = os.path.join(WORK, "house")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    base = os.path.basename(pcb)[:-len(".kicad_pcb")]
    shutil.copyfile(pcb, os.path.join(d, base + ".kicad_pcb"))
    p = make_project.make(d, base)
    j = json.load(open(p, encoding="utf-8"))
    house_rules.board_setup(j["board"]["design_settings"]["rules"], *vias.floor())
    theirs = json.load(open(pro, encoding="utf-8")).get("net_settings", {}) if os.path.exists(pro) else {}
    if theirs.get("classes"):
        ns = j["net_settings"]
        hd = netclasses.house_default(next(c for c in ns["classes"] if c["name"] == "Default"))
        ns["classes"] = [dict(hd, name="Default")] + [dict(hd, **c) for c in theirs["classes"] if c.get("name") != "Default"]
        ns["netclass_patterns"] = theirs.get("netclass_patterns") or []
        ns["netclass_assignments"] = theirs.get("netclass_assignments")
    open(p, "w", encoding="utf-8", newline="\n").write(json.dumps(j, indent=2))
    open(os.path.join(d, base + ".kicad_dru"), "w", encoding="utf-8", newline="\n").write(
        "(version 1)\n# the house rules (engine/house_rules.py), for the import review only\n" +
        house_rules.jlc_lines(vias.floor()[1]))
    return drc(os.path.join(d, base + ".kicad_pcb"), out_json, parity=False)


COPPER_ITEM = re.compile(r"^(Track|Via|Arc|Zone|Teardrop|Micro|Blind|Buried|Through)", re.I)
SILK_TYPES = re.compile(r"^(silk_|text_height|text_thickness)")
NOISE_TYPES = ("lib_footprint_issues", "lib_footprint_mismatch")     # the scratch copy has no library tables


def drc(pcb, out_json, parity=True):
    """DRC counts by severity and type, and the errors split by where the pipeline will stop on them: "A" (placement:
    courtyards, pads and holes of the parts themselves), "B" (copper: any error that names a track, via or zone),
    "open" (connections left to route), "silk" and "parity"."""
    args = [cli(), "pcb", "drc", "--format", "json", "--severity-all", "--refill-zones", "-o", out_json]
    r = subprocess.run(args + (["--schematic-parity"] if parity else []) + [pcb], capture_output=True, text=True)
    if not os.path.exists(out_json):
        return dict(failed=(r.stdout + r.stderr)[-400:])
    j = json.load(open(out_json, encoding="utf-8"))
    out, gate = {}, dict(A=0, B=0, open=0, silk=0, parity=0)
    for sect in ("violations", "unconnected_items", "schematic_parity"):
        for x in j.get(sect, []):
            typ, sev = x.get("type", sect), x.get("severity", "error")
            if typ in NOISE_TYPES:
                continue
            out[(sev, typ)] = out.get((sev, typ), 0) + 1
            if sev != "error":
                continue
            if sect == "unconnected_items":
                gate["open"] += 1
            elif sect == "schematic_parity":
                gate["parity"] += 1
            elif SILK_TYPES.match(typ):
                gate["silk"] += 1
            elif any(COPPER_ITEM.match(i.get("description", "")) for i in x.get("items", [])):
                gate["B"] += 1
            else:
                gate["A"] += 1
    return dict(counts={f"{s} {t}": n for (s, t), n in sorted(out.items())}, by_gate=gate,
                errors=sum(n for (s, _), n in out.items() if s == "error"),
                warnings=sum(n for (s, _), n in out.items() if s == "warning"))


def erc(sch, out_json):
    r = subprocess.run([cli(), "sch", "erc", "--format", "json", "--severity-all", "-o", out_json, sch],
                       capture_output=True, text=True)
    if not os.path.exists(out_json):
        return dict(failed=(r.stdout + r.stderr)[-400:])
    j = json.load(open(out_json, encoding="utf-8"))
    out, errs = {}, []
    for s in j.get("sheets", []):
        for x in s.get("violations", []):
            out[(x["severity"], x["type"])] = out.get((x["severity"], x["type"]), 0) + 1
            if x["severity"] == "error" and len(errs) < 25:
                errs.append(f"{x['type']}: {x['description']} " + " / ".join(i["description"][:50] for i in x.get("items", [])))
    return dict(counts={f"{s} {t}": n for (s, t), n in sorted(out.items())}, first_errors=errs,
                errors=sum(n for (s, _), n in out.items() if s == "error"),
                warnings=sum(n for (s, _), n in out.items() if s == "warning"))


def their_rules(pro):
    """Their board setup rules, ignored DRC checks and net classes, from their .kicad_pro."""
    if not os.path.exists(pro):
        return dict(rules={}, ignored=[], classes=[])
    j = json.load(open(pro, encoding="utf-8"))
    ds = j.get("board", {}).get("design_settings", {})
    keys = ("min_clearance", "min_track_width", "min_via_diameter", "min_through_hole_diameter", "min_via_annular_width",
            "min_copper_edge_clearance", "min_hole_clearance", "min_hole_to_hole", "min_silk_clearance",
            "min_text_height", "min_text_thickness")
    rules = {k: ds.get("rules", {}).get(k) for k in keys if k in ds.get("rules", {})}
    ignored = sorted(k for k, v in ds.get("rule_severities", {}).items() if v == "ignore")
    classes = [{k: c.get(k) for k in ("name", "clearance", "track_width", "via_diameter", "via_drill")}
               for c in j.get("net_settings", {}).get("classes", [])]
    ns = j.get("net_settings", {})
    return dict(rules=rules, ignored=ignored, classes=classes, patterns=ns.get("netclass_patterns") or [],
                assignments=ns.get("netclass_assignments") or {})


HOUSE = dict(min_clearance=(0.13, "the Default net class (netclasses.py)"),
             min_track_width=(0.15, "the Default net class; 0.1 mm board-setup floor"),
             min_via_diameter=(0.35, "vias.py signal via"), min_through_hole_diameter=(0.2, "vias.py signal via"),
             min_copper_edge_clearance=(0.3, "JLC copper to edge"), min_hole_to_hole=(0.5, "JLC hole to hole"),
             min_text_height=(1.0, "JLC silk text"), min_text_thickness=(0.15, "JLC silk text"),
             min_silk_clearance=(0.15, "JLC silk to pad"))


# ================================================================================================================ review
def recommend(rv):
    """(level, reasons, gate plan) from the review's findings. The owner picks; this is the mechanical starting
    point. Deeper levels need every shallower one to pass."""
    why, block = [], {}
    s, b = rv["circuit"], rv.get("board")
    if rv["netlist_failed"]:
        block["circuit"] = "their schematic does not export a netlist"
    elif s["unannotated"]:
        block["circuit"] = f"{len(s['unannotated'])} parts have no reference number ({', '.join(s['unannotated'][:5])})"
    elif len(s["no_footprint"]) > max(2, 0.2 * s["parts"]):
        block["circuit"] = f"{len(s['no_footprint'])} of {s['parts']} parts have no footprint"
    if rv["versions"].get("newer"):
        block["circuit"] = rv["versions"]["newer"]
    if not b:
        block["placement"] = "no board file"
    else:
        if not b["outline"]["closed"]:
            block["placement"] = "the board outline is not closed"
        elif b["placed_inside"] == 0:
            block["placement"] = "no part sits inside the outline"
        elif b["parity"]["missing"] or b["parity"]["pad_mismatch"]:
            block["placement"] = (f"schematic and board disagree ({len(b['parity']['missing'])} parts not on the board, "
                                  f"{len(b['parity']['pad_mismatch'])} pads on other nets): update the board from the "
                                  "schematic in KiCad first")
        cu = b["copper"]
        hg = rv["house_drc"].get("by_gate", {})
        n_cu = cu["tracks"] + cu["arcs"] + cu["vias"] + cu["zones"]
        if not n_cu:
            block["copper"] = "no copper on their board"
        elif hg.get("A", 0) > 0.2 * max(1, b["footprints"]):
            block["copper"] = (f"their placement fails {hg['A']} house checks (courtyards, holes) on {b['footprints']} "
                               "parts: those parts move at gate A, and a moved part's copper cannot stay")
        elif hg.get("B", 0) > 0.25 * n_cu:
            block["copper"] = (f"{hg['B']} copper errors under the house rules on {n_cu} copper items: routing it "
                               "again is less work than repairing it")
        elif (b["ratsnest"]["routed"] or 0) < 0.1 and not cu["zones"]:
            block["copper"] = f"only {round(100 * (b['ratsnest']['routed'] or 0))} % routed: little to keep"
    level = "redraw"
    for lv in ("circuit", "placement", "copper"):
        if lv in block:
            why.append(f"not {lv}: {block[lv]}")
            break
        level = lv
    # what each gate will stop on once their work is carried (the house rules run in full; an exception needs the
    # owner's words)
    e = (s.get("erc") or {}).get("errors", 0)
    hg = rv.get("house_drc", {}).get("by_gate", {})
    if e and level != "redraw":
        why.append(f"gate P will stop on {e} ERC errors in their circuit until they are fixed in design.py")
    if not s["with_lcsc"] and s["parts"] and level != "redraw":
        why.append("gate P's stock gate will fail every part that is not a plain resistor or capacitor: none has an "
                   "LCSC number yet")
    if hg.get("A") and level in ("placement", "copper"):
        why.append(f"gate A will stop on {hg['A']} placement errors under the house rules (courtyards, holes) until "
                   "those parts move: KiCad's DRC has no exception for them here"
                   + ("; copper on a moved part's nets stays behind" if level == "copper" else ""))
    if hg.get("B") and level == "copper":
        why.append(f"gate B will stop on {hg['B']} errors in their copper under the house rules until they are repaired")
    return level, why, block


GATE_PLAN = {
    "redraw": ("P draws the circuit again from their schematic (kept as import/their_schematic.pdf)", "F new",
               "A new", "B new"),
    "circuit": ("P reviews their circuit as the pipeline redraws it", "F new (their outline is a starting size)",
                "A new", "B new"),
    "placement": ("P reviews their circuit", "F reviews their outline and connector edges",
                  "A reviews their placement (parts they had not placed are placed)", "B new power copper"),
    "copper": ("P reviews their circuit", "F reviews their outline and connector edges", "A reviews their placement",
               "B starts from their copper and adds what is missing"),
}


def review(given, render=True):
    print(COPY_NOTE)
    before, given = take_copy(given)
    pdir, base = find_project(SRC)
    shutil.rmtree(WORK, ignore_errors=True)
    shutil.copytree(os.path.join(SRC, pdir), WORK)
    sch, pcb, pro = (os.path.join(WORK, base + e) for e in (".kicad_sch", ".kicad_pcb", ".kicad_pro"))
    ours = kicad_version()
    vers = dict(schematic=file_version(sch), board=file_version(pcb), this_kicad=ours)
    for k in ("schematic", "board"):
        v = vers[k] and vers[k]["kicad"]
        if v and ours and [int(x) for x in re.findall(r"\d+", v)[:2]] > [int(x) for x in re.findall(r"\d+", ours)[:2]]:
            vers["newer"] = f"their {k} was saved by KiCad {v}, newer than this machine's {ours}"
    rv = dict(date=datetime.date.today().isoformat(), given=os.path.basename(given.rstrip("/\\")),
              project=dict(dir=pdir, base=base), versions=vers, netlist_failed=False)
    print(f"import review: {base} (schematic {vers['schematic'] and vers['schematic']['kicad']}, board "
          f"{vers['board'] and vers['board']['kicad']}; this KiCad {ours})")
    net_out = os.path.join(IMP, "their.net")
    comps, nets = {}, {}
    if os.path.exists(sch):
        r = subprocess.run([cli(), "sch", "export", "netlist", "--format", "kicadsexpr", "-o", net_out, sch],
                           capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(net_out):
            comps, nets = read_netlist(net_out)
        else:
            rv["netlist_failed"] = (r.stdout + r.stderr)[-300:] or "no netlist"
        subprocess.run([cli(), "sch", "export", "pdf", "-o", os.path.join(IMP, "their_schematic.pdf"), sch],
                       capture_output=True, text=True)
    else:
        rv["netlist_failed"] = "no schematic"
    nmap = net_map(nets)
    use, SYMS, sym_notes = symbols(sch, comps, "NAME") if comps else ({}, {}, [])
    parts = {r: c for r, c in comps.items()}
    rv["circuit"] = dict(
        parts=len(parts), nets=len([n for n in nmap.values() if n]),
        sheets=sorted({c["sheet"] for c in parts.values()}),
        unannotated=sorted(r for r in parts if "?" in r or not re.fullmatch(r"[A-Za-z_]+\d+", r)),
        no_footprint=sorted(r for r, c in parts.items() if not c["fp"] and "exclude_from_board" not in c["props"]),
        with_mpn=sum(1 for c in parts.values() if field(c["fields"], MPN_KEYS)),
        with_lcsc=sum(1 for c in parts.values() if field(c["fields"], LCSC_KEYS)),
        dnp=sorted(r for r, c in parts.items() if "dnp" in c["props"]),
        symbols=dict(stock=sum(1 for v in use.values() if v[1] == "stock"),
                     passive=sum(1 for v in use.values() if v[1] == "passive"),
                     box=sum(1 for v in use.values() if v[1].startswith("box"))),
        symbol_notes=sym_notes, renamed_nets=sum(1 for k, v in nmap.items() if v and v != k),
        erc=erc(sch, os.path.join(IMP, "their_erc.json")) if os.path.exists(sch) else None)
    if os.path.exists(pcb):
        import pcbnew
        rv["drc"] = drc(pcb, os.path.join(IMP, "their_drc.json"), parity=os.path.exists(sch))
        rv["house_drc"] = house_drc(pcb, pro, os.path.join(IMP, "house_drc.json"))
        b = pcbnew.LoadBoard(pcb)
        rv["board"] = board_facts(b, comps, nmap)
        if render:
            for side in ("top", "bottom"):
                subprocess.run([cli(), "pcb", "render", "--side", side, "-w", "1600", "-h", "1100", "-o",
                                os.path.join(IMP, f"their_{side}.png"), pcb], capture_output=True, text=True)
    else:
        rv["board"], rv["drc"], rv["house_drc"] = None, {}, {}
    rv["rules"] = their_rules(pro)
    rv["custom_rules"] = os.path.exists(os.path.join(WORK, base + ".kicad_dru"))
    rv["level"], rv["why"], rv["blocked"] = recommend(rv)
    after = manifest(given)
    if after != before:
        raise SystemExit(f"{given} changed while it was read (someone saved it?): nothing here wrote to it, but run the "
                         "import again from a fresh copy")
    rv["given_unchanged"] = dict(files=len(before), checked="sha256 before the copy and after the review")
    rv["source_sha256"] = hashlib.sha256(open(os.path.join(IMP, "source.sha256"), "rb").read()).hexdigest()
    shutil.rmtree(WORK, ignore_errors=True)
    json.dump(rv, open(os.path.join(IMP, "review.json"), "w", encoding="utf-8"), indent=1, default=list)
    open(os.path.join(IMP, "IMPORT_REVIEW.md"), "w", encoding="utf-8", newline="\n").write(review_md(rv))
    print(f"recommended: {rv['level']}" + "".join(f"\n  {w}" for w in rv["why"]))
    print(f"review: {os.path.relpath(os.path.join(IMP, 'IMPORT_REVIEW.md'))}")


def review_md(rv):
    s, b, name = rv["circuit"], rv.get("board"), os.path.basename(PRJ)
    lv = rv["level"]
    out = [f"# {rv['project']['base']}: a board begun elsewhere, reviewed {rv['date']}", "",
           f"Source: `import/source/{'' if rv['project']['dir'] == '.' else rv['project']['dir']}` is a copy of what was given ({rv['given']}). The original "
           f"was not written to: its {rv['given_unchanged']['files']} files were hashed before the copy and after the "
           "review, and matched. The owner keeps their own saved copy all the same.", "",
           "This review does not replace a qualified engineer's (DISCLAIMER.md).", "",
           "## Recommendation", "",
           f"Carry **{lv}**: `python pipeline/pcb.py <board> import-apply {lv}`. The owner picks the level; this is "
           "where the checks below point.", ""]
    out += [f"- {w}" for w in rv["why"]] + ([""] if rv["why"] else [])
    out += ["| Level | What comes across | Gate P | Gate F | Gate A | Gate B | Blocked by |", "|---|---|---|---|---|---|---|"]
    what = {"redraw": "nothing (their files stay as the reference)", "circuit": "parts, references, values, footprints, "
            "order codes, nets, net classes", "placement": "the circuit, the outline, silk, rule areas and every placed "
            "part", "copper": "the placement and their tracks, arcs, vias and zones"}
    for k in LEVELS:
        plan = GATE_PLAN[k]
        out.append(f"| {'**' + k + '**' if k == lv else k} | {what[k]} | {plan[0]} | {plan[1]} | {plan[2]} | {plan[3]} | "
                   f"{rv['blocked'].get(k, '')} |")
    out += ["", "Every gate is still built and approved in the owner's words, imported work included. The independent "
            "schematic review at gate P may find the circuit wrong; starting it again (`redraw`) is then the owner's "
            "call.", "", "## The circuit", ""]
    v = rv["versions"]
    out += [f"- Saved by KiCad {(v['schematic'] or {}).get('kicad') or '?'} (schematic) and "
            f"{(v['board'] or {}).get('kicad') or '?'} (board); this machine runs {v['this_kicad']}."
            + (f" **{v['newer']}.**" if v.get("newer") else "")]
    if rv["netlist_failed"]:
        out.append(f"- **The schematic does not export a netlist**: {rv['netlist_failed']}")
    out += [f"- {s['parts']} parts on {len(s['sheets'])} sheet(s), {s['nets']} nets ({s['renamed_nets']} renamed to "
            "pipeline names: '/SDA' becomes 'SDA', 'Net-(R1-Pad2)' becomes 'N_R1-Pad2').",
            f"- Order codes: {s['with_mpn']} of {s['parts']} parts carry a manufacturer part number, {s['with_lcsc']} an "
            "LCSC number. The stock gate at gate P fails every part without an LCSC number (passives.py picks the "
            "resistors and capacitors).",
            f"- Symbols: {s['symbols']['stock']} of KiCad's own kept, {s['symbols']['passive']} made Device:R / C / L, "
            f"{s['symbols']['box']} drawn as box symbols from theirs (every pin is checked at gate P)."]
    if s["unannotated"]:
        out.append(f"- **No reference number**: {', '.join(s['unannotated'][:12])}")
    if s["no_footprint"]:
        out.append(f"- **No footprint**: {', '.join(s['no_footprint'][:12])}")
    if s["dnp"]:
        out.append(f"- Not fitted (DNP): {', '.join(s['dnp'][:12])}")
    out += [f"- {n}" for n in s["symbol_notes"][:10]]
    e = s.get("erc") or {}
    if e.get("failed"):
        out.append(f"- ERC did not run: {e['failed']}")
    elif e:
        out.append(f"- ERC under their settings: {e['errors']} errors, {e['warnings']} warnings"
                   + "".join(f"\n  - {k}: {n}" for k, n in e["counts"].items()))
    if b:
        o, cu, rn = b["outline"], b["copper"], b["ratsnest"]
        out += ["", "## The board", "",
                f"- Outline {o['w']:g} x {o['h']:g} mm" + (f", {o['area']:g} mm² inside" if o["area"] else "")
                + (" (closed)" if o["closed"] else " (**not closed**)") + f", {b['copper_layers']} copper layers, "
                f"{b['thickness']:g} mm thick.",
                f"- {b['placed_inside']} of {b['footprints']} footprints inside the outline"
                + (f"; outside it (left for gate A to place): {', '.join(b['outside'][:15])}" if b["outside"] else "") + ".",
                f"- Copper: {cu['tracks']} tracks, {cu['arcs']} arcs, {cu['vias']} vias, {cu['zones']} zones "
                f"({', '.join(n or '(no net)' for n in cu['zone_nets'][:8])}), {cu['rule_areas']} rule areas; widths "
                f"{', '.join(f'{w:g}' for w in cu['widths'][:8])} mm; vias "
                f"{', '.join(f'{d:g}/{h:g}' for d, h in cu['via_sizes'][:6])} mm.",
                f"- Routed: {rn['total'] - rn['left']} of {rn['total']} connections"
                + (f" ({round(100 * rn['routed'])} %)" if rn["routed"] is not None else "") + "."]
        p = b["parity"]
        out.append(f"- Schematic against board: {len(p['missing'])} parts not on the board, {len(p['pad_mismatch'])} "
                   f"pads on another net, {len(p['board_only'])} footprints only on the board"
                   + (f" ({', '.join(p['board_only'][:10])}: carried with the placement)" if p["board_only"] else "") + ".")
        out += [f"  - {m}" for m in p["pad_mismatch"][:10]]
        for title, d in (("DRC under their settings", rv["drc"]), ("DRC under the house rules", rv["house_drc"])):
            if d.get("failed"):
                out.append(f"- {title} did not run: {d['failed']}")
            elif d:
                g = d.get("by_gate", {})
                out.append(f"- {title}: {d['errors']} errors, {d['warnings']} warnings (errors: {g.get('A', 0)} in the "
                           f"placement, {g.get('B', 0)} in the copper, {g.get('open', 0)} connections open, "
                           f"{g.get('silk', 0)} silk, {g.get('parity', 0)} schematic against board)"
                           + "".join(f"\n  - {k}: {n}" for k, n in d["counts"].items()))
    r = rv["rules"]
    out += ["", "## Their rules against the house rules", "", "| Rule | Theirs | House | Where the house value comes from |",
            "|---|---|---|---|"]
    for k, (hv, src) in HOUSE.items():
        tv = r["rules"].get(k)
        flag = " (below)" if isinstance(tv, (int, float)) and tv < hv - 1e-9 else ""
        out.append(f"| {k} | {tv if tv is not None else '-'}{flag} | {hv:g} | {src} |")
    if r["ignored"]:
        out += ["", f"Checks their project set to ignore (the house runs them all): {', '.join(r['ignored'])}."]
    if rv.get("custom_rules"):
        out += ["", "Their project has its own custom rules (.kicad_dru): not carried; the house rules replace them."]
    if r["classes"]:
        out += ["", "Their net classes (carried into placement.py NETCLASSES; the pipeline routes the Power, "
                "HighCurrent and SwitchNode classes as power at gate B):", "",
                "| Class | Track | Clearance | Via |", "|---|---|---|---|"]
        out += [f"| {c['name']} | {c.get('track_width')} | {c.get('clearance')} | {c.get('via_diameter')}/"
                f"{c.get('via_drill')} |" for c in r["classes"]]
    out += ["", "## Not carried at any level", "",
            "- Their schematic's drawing: the pipeline draws its own pages, one per sheet (their PDF stays beside it "
            "for the gate P review).",
            "- Their custom DRC rules and ignored checks: the house rules apply, and what they flag is listed above.",
            "- Text variables, hierarchical sheet reuse (each instance becomes its own parts), and simulation models.",
            "", "Files: `their_schematic.pdf`, `their_top.png`, `their_bottom.png`, `their_erc.json`, `their_drc.json`, "
            "`house_drc.json`, `review.json`."]
    return "\n".join(out) + "\n"


# ================================================================================================================ apply
def _template(path, marker):
    """True when a source file is still new_board.py's skeleton or an earlier import (safe to write)."""
    if not os.path.exists(path):
        return True
    t = open(path, encoding="utf-8").read()
    return MARK in t or marker in t


SILK_W, SILK_H = 0.153, 1.0       # JLC's silkscreen minimums (gen_pcb.py SILK_MIN_W, SILK_TEXT)


def house_silk(items):
    """JLC's silk minimums on their drawings (board.py IMPORT_SILK = "house", the default): visible silk text under
    1.0 mm high is raised to 1.0 mm, strokes under 0.153 mm widened. gen_pcb.py's silk gate stops on anything smaller,
    and does this itself for KiCad's own footprints. Returns (texts raised, strokes widened)."""
    import pcbnew
    MM = pcbnew.FromMM
    raised = widened = 0
    for g in items:
        if g.GetLayer() not in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            continue
        if g.GetClass() in ("PCB_TEXT", "PCB_FIELD", "PCB_TEXTBOX"):
            if not g.IsVisible():
                continue
            if g.GetTextHeight() < MM(SILK_H) - 1:
                k = MM(SILK_H) / max(1, g.GetTextHeight())
                g.SetTextSize(pcbnew.VECTOR2I(int(round(g.GetTextWidth() * k)), MM(SILK_H)))
                raised += 1
            if g.GetTextThickness() < MM(SILK_W) - 1:
                g.SetTextThickness(MM(SILK_W))
        elif hasattr(g, "GetWidth") and 0 < g.GetWidth() < MM(SILK_W) - 1:
            g.SetWidth(MM(SILK_W))
            widened += 1
    return raised, widened


def _silk_mode():
    import board_cfg as BCmod
    return BCmod.load(PRJ).get("IMPORT_SILK", "house")


def export_footprints(b, used, name, report):
    """{their footprint id: the id the pipeline uses}: KiCad's own footprint where this KiCad's library has the same
    pads as the instance on their board; else that instance, saved into <name>_imported.pretty (their 3D models under
    the project folder copied beside it)."""
    import pcbnew
    kfp = toolpaths.kicad_footprints()
    lib = os.path.join(PRJ, f"{name}_imported.pretty")
    tmp = os.path.join(IMP, ".fpcheck.pretty")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)                                  # a .pretty library is a folder of .kicad_mod files
    io = pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP)   # by type: an empty folder cannot be guessed
    inst = {}
    for fp in b.GetFootprints():
        inst.setdefault(fp.GetFPIDAsString(), fp)

    def pads(f):
        return sorted((p.GetNumber(), round(pcbnew.ToMM(p.GetPosition().x), 3), round(pcbnew.ToMM(p.GetPosition().y), 3),
                       round(pcbnew.ToMM(p.GetSize(pcbnew.F_Cu).x), 3), round(pcbnew.ToMM(p.GetSize(pcbnew.F_Cu).y), 3),
                       round(pcbnew.ToMM(p.GetDrillSize().x), 3)) for p in f.Pads())
    out, names, silk = {}, {}, [0, 0]
    for fid in sorted(used):
        fp = inst.get(fid)
        nick, _, fname = fid.partition(":")
        if fp is None:
            if os.path.exists(os.path.join(kfp, nick + ".pretty", fname + ".kicad_mod")):
                out[fid] = fid
            else:
                report.append(f"footprint {fid}: not on their board and not in KiCad's library (draw it at gate P)")
            continue
        io.FootprintSave(tmp, fp)
        mine = io.FootprintLoad(tmp, fp.GetFPID().GetLibItemName().wx_str())
        stock = os.path.join(kfp, nick + ".pretty")
        k = io.FootprintLoad(stock, fname) if os.path.exists(os.path.join(stock, fname + ".kicad_mod")) else None
        if k is not None and pads(k) == pads(mine):
            out[fid] = fid
            continue
        new = SAFE.sub("_", fname)
        if names.get(new, fid) != fid:
            new = SAFE.sub("_", f"{nick}_{fname}")
        names[new] = fid
        os.makedirs(lib, exist_ok=True)
        mine.SetFPID(pcbnew.LIB_ID(f"{name}_imported", new))
        for f in [f for f in mine.GetFields() if not f.IsMandatory()]:
            mine.Delete(f)                            # their instance's own fields (MPN, notes): the pipeline writes its own
        if _silk_mode() == "house":
            r_, w_ = house_silk(list(mine.GraphicalItems()) + list(mine.GetFields()))
            silk[0], silk[1] = silk[0] + r_, silk[1] + w_
        for m in mine.Models():
            fn = m.m_Filename
            if "${KIPRJMOD}" in fn:
                rel = fn.split("${KIPRJMOD}", 1)[1].lstrip("/\\")
                src = os.path.join(SRC, json.load(open(os.path.join(IMP, "review.json")))["project"]["dir"], rel)
                if os.path.exists(src):
                    os.makedirs(os.path.dirname(os.path.join(PRJ, rel)), exist_ok=True)
                    shutil.copyfile(src, os.path.join(PRJ, rel))
        io.FootprintSave(lib, mine)
        out[fid] = f"{name}_imported:{new}"
        report.append(f"footprint {fid}: " + ("their copy differs from KiCad's" if k is not None else "not KiCad's own")
                      + f", kept as {out[fid]}")
    shutil.rmtree(tmp, ignore_errors=True)
    if silk[0] or silk[1]:
        report.append(f"silk in their footprints: {silk[0]} texts raised to {SILK_H:g} mm, {silk[1]} strokes widened to "
                      f"{SILK_W:g} mm (JLC's minimums; board.py IMPORT_SILK = \"theirs\" keeps their sizes for the silk "
                      "gate to list)")
    return out


def classes_py(rules, nmap, nets):
    """NETCLASSES for placement.py from their net classes: every net their patterns or assignments put in a class."""
    out = {}
    pats = [(p["netclass"], p["pattern"]) for p in rules.get("patterns", [])]
    for raw in sorted(nets):
        new = nmap.get(raw)
        if not new:
            continue
        cls = None
        a = (rules.get("assignments") or {}).get(raw)
        if a:
            cls = a[0] if isinstance(a, list) else a
        for c, p in pats:
            rx = "^" + re.escape(p).replace(r"\*", ".*").replace(r"\?", ".") + "$"
            if cls is None and (re.match(rx, raw) or re.match(rx, NN.path(raw))):
                cls = c
        if cls and cls != "Default":
            out.setdefault(cls, []).append(new)
    res = {}
    for c in rules.get("classes", []):
        if c["name"] in out:
            r = {k: c[k] for k in ("track_width", "clearance", "via_diameter", "via_drill") if c.get(k) is not None}
            res[c["name"]] = dict(rules=r, nets=sorted(out[c["name"]]))
    return res


def classes_src(ncls):
    """NETCLASSES as placement.py source text."""
    if not ncls:
        return "{}"
    rows = []
    for c, d in ncls.items():
        rules = ", ".join(f"{k}={v!r}" for k, v in d["rules"].items())
        nets = ",\n              ".join(", ".join(repr(n) for n in d["nets"][i:i + 8]) for i in range(0, len(d["nets"]), 8))
        rows.append(f"    {c!r}: dict(rules=dict({rules}),\n        nets=[{nets}]),")
    return "{\n" + "\n".join(rows) + "\n}"


def design_py(name, comps, nmap, nets, use, fpmap, power_nets, flagged, board_only):
    groups = {}
    for ref in sorted(comps, key=lambda r: (re.match(r"[A-Za-z_]*", r).group(0), int((re.findall(r"\d+", r) or [0])[-1]))):
        groups.setdefault(SAFE.sub("_", NN.path(comps[ref]["sheet"]) or "main"), []).append(ref)
    lines = []
    for g, refs in groups.items():
        lines.append(f"\ngroup({g!r})")
        for ref in refs:
            c = comps[ref]
            pins = {p: nmap.get(raw) for p, raw in sorted(c["pins"].items(), key=lambda q: (len(q[0]), q[0]))}
            kw = []
            mpn, lcsc = field(c["fields"], MPN_KEYS), field(c["fields"], LCSC_KEYS)
            desc = c["fields"].get("Description") or c["desc"]
            for k, v in (("desc", desc), ("mpn", mpn), ("lcsc", lcsc),
                         ("ds", c["ds"] if c["ds"] not in ("", "~") else "")):
                if v:
                    kw.append(f"{k}={v!r}")
            if "dnp" in c["props"]:
                kw.append("dnp=True")
            if "exclude_from_bom" in c["props"]:
                kw.append("no_bom=True")
            lines.append(f"part({ref!r}, {use[c['lib'] + ':' + c['part']][0]!r}, {c['value']!r}, "
                         f"{fpmap.get(c['fp'], c['fp'])!r}, {pins!r}" + "".join(", " + k for k in kw) + ")")
    if board_only:
        lines.append("\ngroup('board_only')       # footprints on their board with no symbol (holes, fiducials, art)")
        lines += [f"part({r!r}, {lib!r}, {v!r}, {fp!r}, {pins!r}, no_bom=True)" for r, lib, v, fp, pins in board_only]
    return f'''"""{name}: the circuit {MARK} from a board begun elsewhere (import/IMPORT_REVIEW.md). It is now this
board's source: change it here, never the generated files. Every part keeps its own reference; roles are the
references in lower case. Pins are by number, as their schematic had them: gate P checks each against its datasheet
(engine/import_board.py; docs/02 section 88)."""
import re
from design_lib import PARTS, ROLE, GROUPS, group, add, nets, lint  # noqa: F401

BOARD = dict(name={name!r}, title={name!r}, rev="A", date={datetime.date.today().isoformat()!r}, comment="imported",
             notes=["{name} rev A (generated from scripts/design.py - do not hand-edit)."])


def part(ref, lib, value, fp, pins, **kw):
    """One of their parts, with its own reference."""
    return add(re.match(r"[A-Za-z_]+", ref).group(0), ref.lower(), lib, value, fp, pins, ref=ref, **kw)

{chr(10).join(lines)}

POWER_NETS = {dict(sorted(power_nets.items()))!r}
FLAGGED = {sorted(flagged)!r}
GROUP_TITLES = {{g: g.replace("_", " ") for g in GROUPS}}

if __name__ == "__main__":
    print(len(PARTS), "parts,", len(nets()), "nets,", len(GROUPS), "groups")
    for b in lint(POWER_NETS):
        print("LINT", b)
'''


def symbols_py(name, SYMS):
    rows = []
    for nm, d in sorted(SYMS.items()):
        pins = ",\n              ".join(", ".join(repr(tuple(p)) for p in d["pins"][i:i + 4]) for i in range(0, len(d["pins"]), 4))
        rows.append(f"    {nm!r}: dict(\n        pins=[{pins}],\n        ref={d['ref']!r}, fp={d['fp']!r}, ds={d['ds']!r},\n"
                    f"        desc={d['desc']!r}),")
    return (f'''"""{name}'s symbols, {MARK} from the symbols embedded in their schematic: pins by
number, name and electrical type as they drew them. CHECK each against the datasheet of the exact part at gate P."""
SYMS = {{
''' + "\n".join(rows) + "\n}\n")


def stack_py(layers):
    """stack() for placement.py from their layers: an inner layer that holds a ground zone and no track is a plane."""
    if len(layers) <= 2:
        return ""
    inner = [l for l in layers if l["canon"] not in ("F.Cu", "B.Cu")]
    planes = [l["canon"] for l in inner if l.get("gnd") and not l.get("tracks")]
    sig = [l["canon"] for l in inner if l["canon"] not in planes]
    route = [l["canon"] for l in layers if l["canon"] not in planes]
    ids = "{" + ", ".join(f"{l['canon']!r}: pcbnew.{l['canon'].replace('.', '_')}" for l in layers) + "}"
    return f'''

def stack():
    """Their layers' roles ({MARK}): an inner layer with a ground zone and no track is a plane; the
    others carry signals. Check it against their stack-up at the floorplan."""
    import pcbnew
    canon = {ids}
    return dict(names={{canon[c]: n for c, n in {[(l['canon'], l['name']) for l in layers]!r}}},
                gnd_planes=tuple(canon[c] for c in {planes!r}), rail_planes={{}}, power=None, power_fill=None,
                inner_signal=tuple(canon[c] for c in {sig!r}), canon=canon, route_layers={tuple(route)!r},
                direction={{}})
'''


def placement_py(name, f, place, groups_seed, netclasses_, single):
    o = f["outline"]
    stack = stack_py(f["layers"])
    return f'''"""{name} placement {MARK} from a board begun elsewhere (import/IMPORT_REVIEW.md). Board frame: origin
lower-left, x right, y up, mm. PLACE holds every part they placed inside their outline, where they put it; gen_pcb.py
places the rest. Their outline, silk and rule areas come from import/source/ (outline() and annotate() below). It is
now this board's source: a change here re-opens gate A once that is approved."""
W, H, RCORNER = {o['w']!r}, {o['h']!r}, 0.0     # their outline's box (mm); the shape is theirs (outline())
COPPER_LAYERS = {f['copper_layers']}
STACKUP = {('stackup2' if f['copper_layers'] == 2 else 'stackup4' if f['copper_layers'] == 4 else 'stackup8' if f['copper_layers'] == 8 else 'stackup')!r}
CUTOUTS = []
PLACE = {{
{chr(10).join(f"    {r!r}: {tuple(v)!r}," for r, v in sorted(place.items()))}
}}
PINNED = {{}}
GROUP_SEED = {groups_seed!r}
DEFAULT_SIDE = {{}}
SIDE = {{}}
ANCHOR = {{}}
ALLOWED_OVERLAP = set()
FIDUCIALS = []                             # theirs, if any, are parts (group board_only)
KEEPOUT_BOXES = []
MAX_REACH = 5.0
MAX_REACH_BIG = 15.0
MAX_REACH_BOTTOM = 8.0
TOP_ONLY = set()
SINGLE_SIDED = {single!r}


def ORDER():
    import re
    from design import ROLE
    big = [r for r in ROLE if re.match(r"(U|Q|Y|K|J|SW|F)\\d", ROLE[r])]
    return big + [r for r in ROLE if r not in big]


def outline(b, K):
    """Their Edge.Cuts, moved into this frame; returns the area it encloses (mm2)."""
    import import_board
    return import_board.add_outline(b)


def keepouts(fps=None):
    return []


def annotate(b, text, K):
    """Their silk and fab drawings and their rule areas, moved into this frame."""
    import import_board
    import_board.add_drawings(b)
{stack}

NETCLASSES = {classes_src(netclasses_)}
DRU_EXTRA = []
'''


BOARD_BLOCK = "# ---- imported"


def board_block(level, f, fp_lib, gnd_zones):
    lines = [f"{BOARD_BLOCK} ({MARK}, {datetime.date.today().isoformat()}; import/IMPORT_REVIEW.md). These lines",
             "#      override the template's values above; each is the owner's call and can be changed.",
             f"IMPORTED = {level!r}                 # the level the owner picked: redraw, circuit, placement or copper"]
    if fp_lib:
        lines.append(f"FP_LIBS = {{{fp_lib!r}: {fp_lib + '.pretty'!r}}}   # their footprints that are not KiCad's own")
    if f and level in ("placement", "copper"):
        lines += [f'OUTLINE = "{f["outline"]["w"]:g} x {f["outline"]["h"]:g}"',
                  "FANOUT_AT_PLACEMENT = False        # their placement stands: no via rows added round their ICs",
                  f'FAB_SETTINGS = ["{f["outline"]["w"]:g} x {f["outline"]["h"]:g} mm, {f["copper_layers"]} layers, '
                  f'{f["thickness"]:g} mm (as their board)", "assembly: as their board"]']
    if level == "copper":
        lines += ["IMPORTED_COPPER = True             # gate B starts from their copper (import_board.py copper)",
                  "GND_POUR_FIRST = False             # their ground copper stands: no pour-first GND roles"]
        if gnd_zones:
            lines.append("GATE_B_SKIP = (\"gnd_pour\", \"pour_ties\")   # their ground zones stand: no second pour")
    lines.append("# ---- end imported")
    return "\n".join(lines) + "\n"


def apply(level):
    import pcbnew
    import board_cfg as BCmod
    if level not in LEVELS:
        raise SystemExit(f"level {level!r}: one of {', '.join(LEVELS)}")
    if not os.path.exists(os.path.join(IMP, "review.json")):
        raise SystemExit("no import/review.json: run `pcb.py <board> import <copy of their project>` first")
    pcb, rv = their_pcb()
    if manifest(SRC) != read_manifest(os.path.join(IMP, "source.sha256")):
        raise SystemExit("import/source/ changed since the review: run the review again")
    if level in ("placement", "copper") and rv["blocked"].get("placement"):
        print(f"NOTE: the review found {rv['blocked']['placement']}: carried as the owner asked")
    for g in ("gateP", "gateA", "gateB"):
        if glob.glob(os.path.join(PRJ, g, "*.sha256")):
            raise SystemExit(f"{g}/ is built: the import feeds gate P and on. From here change scripts/design.py and "
                             "placement.py, or re-open the gates with the owner first (pipeline/README.md)")
    cfg = BCmod.load(PRJ)
    name = cfg.name
    scripts = os.path.join(PRJ, "scripts")
    design_p, place_p = os.path.join(scripts, "design.py"), os.path.join(scripts, "placement.py")
    if not _template(design_p, "# IC(\"U\", \"u_ldo\""):
        raise SystemExit("scripts/design.py holds work that is neither the template nor an import: move it aside first")
    if level in ("placement", "copper") and not _template(place_p, "GROUP_SEED = {\"power\": (W / 2, H / 2)}"):
        raise SystemExit("scripts/placement.py holds work that is neither the template nor an import: move it aside first")
    rec = dict(level=level, date=datetime.date.today().isoformat(), source_sha256=rv["source_sha256"], notes=[])
    board_py = os.path.join(PRJ, "board.py")
    bt = open(board_py, encoding="utf-8").read()
    bt = re.sub(rf"\n{re.escape(BOARD_BLOCK)} \(.*?# ---- end imported\n", "\n", bt, flags=re.S)
    if level == "redraw":
        open(board_py, "w", encoding="utf-8", newline="\n").write(bt.rstrip("\n") + "\n\n" + board_block(level, None, None, False))
        json.dump(rec, open(os.path.join(IMP, "import.json"), "w", encoding="utf-8"), indent=1)
        print("import: nothing carried (redraw): write scripts/design.py from import/their_schematic.pdf, part by "
              "part from the datasheets")
        return
    comps, nets = read_netlist(os.path.join(IMP, "their.net"))
    nmap = net_map(nets)
    sch = os.path.join(SRC, rv["project"]["dir"], rv["project"]["base"] + ".kicad_sch")
    use, SYMS, notes = symbols(sch, comps, name)
    rec["notes"] += notes
    b = pcbnew.LoadBoard(pcb) if os.path.exists(pcb) else None
    used = {c["fp"] for c in comps.values() if c["fp"]}
    board_only = []
    if b is not None:
        bo = [fp for fp in b.GetFootprints() if fp.GetReference() not in comps]
        used |= {fp.GetFPIDAsString() for fp in bo}
    fpmap = export_footprints(b, used, name, rec["notes"]) if b is not None else {f: f for f in used}
    if b is not None:
        taken = set(comps)
        for fp in bo:
            ref = fp.GetReference()
            if not re.fullmatch(r"[A-Za-z_]+\d+", ref) or ref in taken:
                pre = re.match(r"[A-Za-z_]*", ref).group(0) or "X"
                k = 1
                while f"{pre}{k}" in taken:
                    k += 1
                rec["notes"].append(f"board-only footprint {ref!r} renamed {pre}{k}")
                ref = f"{pre}{k}"
            taken.add(ref)
            pads = sorted({p.GetNumber() for p in fp.Pads() if p.GetNumber()}, key=lambda q: (len(q), q))
            fid = fp.GetFPIDAsString()
            low = fid.lower()
            lib = ("Mechanical:MountingHole_Pad" if "hole" in low and pads == ["1"] else
                   "Mechanical:MountingHole" if "hole" in low and not pads else
                   "Mechanical:Fiducial" if "fiducial" in low and not pads else None)
            if lib is None:
                nm = SAFE.sub("_", f"board_{fid.split(':')[-1]}")
                SYMS.setdefault(nm, dict(pins=[(p, f"P{p}", "passive") for p in pads], ref=re.match(r"[A-Za-z_]*", ref).group(0) or "X",
                                         fp=fpmap.get(fid, fid), ds="", desc=f"board-only footprint {fid} on their board"))
                lib = f"{name}:{nm}"
            pin_nets = {}
            for p in fp.Pads():
                if p.GetNumber():
                    pin_nets[p.GetNumber()] = nmap.get(p.GetNetname(), net_name(p.GetNetname())) if p.GetNetname() else None
            board_only.append((ref, lib, fp.GetValue() or fid.split(":")[-1], fpmap.get(fid, fid), pin_nets))
            rec.setdefault("board_only", {})[fp.GetReference()] = ref
    power_lib = os.path.join(toolpaths.kicad_share(), "symbols", "power.kicad_sym")
    plib = open(power_lib, encoding="utf-8").read() if os.path.exists(power_lib) else ""
    power_nets = {n: f"power:{n}" for raw, n in nmap.items() if n and n == raw and re.search(r'\(symbol "%s"' % re.escape(n), plib)}
    types = {}
    for raw, nodes in nets.items():
        if nmap.get(raw):
            types[nmap[raw]] = {t for _, _, t in nodes}
    flagged = [n for n, ts in types.items() if ("power_in" in ts or n in power_nets) and "power_out" not in ts]
    os.makedirs(scripts, exist_ok=True)
    open(design_p, "w", encoding="utf-8", newline="\n").write(
        design_py(name, comps, nmap, nets, use, fpmap, power_nets, flagged, board_only))
    for d in SYMS.values():
        d["fp"] = fpmap.get(d["fp"], d["fp"])
    open(os.path.join(scripts, f"symbols_{name}.py"), "w", encoding="utf-8", newline="\n").write(symbols_py(name, SYMS))
    fp_lib = f"{name}_imported" if os.path.isdir(os.path.join(PRJ, f"{name}_imported.pretty")) else None
    if fp_lib:
        lt = os.path.join(PRJ, "fp-lib-table")
        t = open(lt, encoding="utf-8").read() if os.path.exists(lt) else "(fp_lib_table\n\t(version 7)\n)\n"
        if f'(name "{fp_lib}")' not in t:
            t = t.rstrip().rstrip(")") + (f'\t(lib (name "{fp_lib}") (type "KiCad") (uri "${{KIPRJMOD}}/{fp_lib}.pretty") '
                                          '(options "") (descr "footprints as they sat on the imported board"))\n)\n')
            open(lt, "w", encoding="utf-8", newline="\n").write(t)
    ncls = classes_py(rv["rules"], nmap, nets)
    f = rv.get("board")
    gnd_zones = False
    if level in ("placement", "copper") and f:
        place, seeds = {}, {}
        for ref, d in f["fps"].items():
            r2 = rec.get("board_only", {}).get(ref, ref)
            if not d["inside"]:
                continue
            x = round(d["x"] + f["outline"]["dx"] - BX0, 4)
            y = round(f["outline"]["h"] - (d["y"] + f["outline"]["dy"] - BY0), 4)
            place[r2.lower()] = (x, y, d["rot"], d["side"])
        for g_ref, c in comps.items():
            g = SAFE.sub("_", NN.path(c["sheet"]) or "main")
            if g_ref.lower() in place:
                seeds.setdefault(g, []).append(place[g_ref.lower()][:2])
        seed = {g: (round(sum(p[0] for p in v) / len(v), 2), round(sum(p[1] for p in v) / len(v), 2))
                for g, v in seeds.items()}
        for c in comps.values():
            g = SAFE.sub("_", NN.path(c["sheet"]) or "main")
            seed.setdefault(g, (round(f["outline"]["w"] / 2, 2), round(f["outline"]["h"] / 2, 2)))
        for lay in f["layers"]:
            lay["tracks"] = f["copper"].get("per_layer", {}).get(lay["canon"], 0)
            lay["gnd"] = any(z.GetNetname() and re.search(r"gnd|ground|vss", z.GetNetname(), re.I) and z.IsOnLayer(lay["id"])
                             for z in b.Zones() if not z.GetIsRuleArea())
        single = all(v[3] == "F" for v in place.values())
        open(place_p, "w", encoding="utf-8", newline="\n").write(placement_py(name, f, place, seed, ncls, single))
        gnd_zones = any(re.search(r"gnd|ground|vss", n or "", re.I) for n in f["copper"]["zone_nets"])
        rec["placed"] = len(place)
    elif ncls and os.path.exists(place_p):
        t = open(place_p, encoding="utf-8").read()
        t2 = re.sub(r"^NETCLASSES = \{.*?^\}\n", lambda m: "NETCLASSES = " + classes_src(ncls) + "\n", t, flags=re.M | re.S)
        open(place_p, "w", encoding="utf-8", newline="\n").write(t2)
    open(board_py, "w", encoding="utf-8", newline="\n").write(
        bt.rstrip("\n") + "\n\n" + board_block(level, f, fp_lib, gnd_zones))
    rec.update(parts=len(comps), nets=len([n for n in nmap.values() if n]), symbols=len(SYMS), net_classes=sorted(ncls),
               renamed_nets={k: v for k, v in nmap.items() if v and v != k}, footprints=fpmap)
    json.dump(rec, open(os.path.join(IMP, "import.json"), "w", encoding="utf-8"), indent=1)
    print(f"import ({level}): {len(comps)} parts with their references, {rec['nets']} nets, {len(SYMS)} box symbols, "
          f"{sum(1 for k, v in fpmap.items() if k != v)} footprints kept as on their board"
          + (f", {rec['placed']} parts placed where they were" if "placed" in rec else "")
          + (", their copper laid at gate B" if level == "copper" else ""))
    for n in rec["notes"][:20]:
        print("  " + n)


# ================================================================================================================ gate-time hooks
def _their_board():
    import pcbnew
    pcb, rv = their_pcb()
    return pcbnew.LoadBoard(pcb), rv


def _move(item, dx, dy):
    import pcbnew
    item.Move(pcbnew.VECTOR2I(pcbnew.FromMM(dx), pcbnew.FromMM(dy)))


def add_outline(b):
    """placement.outline(): their Edge.Cuts on board b, moved into the pipeline's frame; the area it encloses (mm2)."""
    import pcbnew
    tb, _ = _their_board()
    dx, dy, _, _ = frame(tb)
    for d in tb.GetDrawings():
        if d.GetLayer() == pcbnew.Edge_Cuts:
            n = d.Duplicate()
            _move(n, dx, dy)
            b.Add(n)
    for fp in tb.GetFootprints():                     # an outline drawn inside a footprint (a board-shaped part)
        for d in fp.GraphicalItems():
            if d.GetLayer() == pcbnew.Edge_Cuts:
                raise SystemExit(f"their outline is partly inside footprint {fp.GetReference()}: draw it on the board")
    poly = pcbnew.SHAPE_POLY_SET()
    tb.GetBoardPolygonOutlines(poly, False)
    return poly.Area() / 1e12


def add_drawings(b):
    """placement.annotate(): their board-level silk, fab and user drawings and text, and their rule areas, moved."""
    import pcbnew
    tb, _ = _their_board()
    dx, dy, _, _ = frame(tb)
    new = []
    for d in tb.GetDrawings():
        if d.GetLayer() == pcbnew.Edge_Cuts or pcbnew.IsCopperLayer(d.GetLayer()):
            continue
        n = d.Duplicate()
        _move(n, dx, dy)
        b.Add(n)
        new.append(n)
    if _silk_mode() == "house":
        r_, w_ = house_silk(new)
        if r_ or w_:
            print(f"their board silk: {r_} texts raised to {SILK_H:g} mm, {w_} strokes widened to {SILK_W:g} mm")
    for z in tb.Zones():
        if z.GetIsRuleArea():
            n = pcbnew.ZONE(z)
            _move(n, dx, dy)
            b.Add(n)


def _pads(b):
    """{(reference, pad number): [(net, x mm, y mm)]} of a board: a footprint may hold several pads of one number."""
    import pcbnew
    out = {}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            out.setdefault((fp.GetReference(), p.GetNumber()), []).append(
                (p.GetNetname(), pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)))
    return out


def _same_pad(ours, ref, pad, dx, dy):
    """Their pad on this board: its net here ('' for none) when a pad of that reference and number sits at the same
    place, False when the part has that pad elsewhere (it moved), None when this board has no such pad."""
    import pcbnew
    cands = ours.get((ref, pad.GetNumber()))
    if not cands:
        return None
    x, y = pcbnew.ToMM(pad.GetPosition().x) + dx, pcbnew.ToMM(pad.GetPosition().y) + dy
    hit = next((c for c in cands if abs(c[1] - x) < 0.01 and abs(c[2] - y) < 0.01), None)
    return hit[0] if hit else False


def copper(out_json=None):
    """Gate B (board.py IMPORTED_COPPER): their tracks, arcs, vias, zones and board-level copper drawings on this
    board, locked. Each of their nets maps through the pads it touches to this board's net; copper whose net maps to
    none, to two, or touches a part that moved, stays behind and is listed."""
    import pcbnew
    sys.path.insert(0, ENGINE)
    from kio import load_board, save_board
    import board_cfg as BCmod
    cfg = BCmod.load(PRJ)
    path = os.path.join(PRJ, f"{cfg.name}.kicad_pcb")
    b = load_board(path)
    tb, rv = _their_board()
    dx, dy, _, _ = frame(tb)
    TO = pcbnew.ToMM
    ren = json.load(open(os.path.join(IMP, "import.json"), encoding="utf-8")).get("board_only", {})
    ours = _pads(b)
    targets, moved = {}, {}
    for fp in tb.GetFootprints():
        ref = ren.get(fp.GetReference(), fp.GetReference())
        for p in fp.Pads():
            net = p.GetNetname()
            if not net:
                continue
            o = _same_pad(ours, ref, p, dx, dy)
            if o is None:
                targets.setdefault(net, set()).add(None)
            elif o is False:
                moved.setdefault(net, set()).add(ref)
            else:
                targets.setdefault(net, set()).add(o or None)
    nets, why = {}, {}
    for net in sorted(set(targets) | set(moved)):
        real = {t for t in targets.get(net, ()) if t}
        if net in moved:
            why[net] = f"parts moved since their placement: {', '.join(sorted(moved[net]))}"
        elif len(real) != 1:
            why[net] = "its pads are on no net here" if not real else f"its pads are on {len(real)} nets here: {sorted(real)}"
        else:
            nets[net] = b.FindNet(real.pop())
    counts, left = dict(tracks=0, arcs=0, vias=0, zones=0), {}
    for t in tb.GetTracks():
        net = t.GetNetname()
        if net not in nets:
            left[net or "(no net)"] = left.get(net or "(no net)", 0) + 1
            continue
        n = t.Duplicate()
        _move(n, dx, dy)
        n.SetNet(nets[net])
        n.SetLocked(True)
        b.Add(n)
        counts["vias" if t.GetClass() == "PCB_VIA" else "arcs" if t.GetClass() == "PCB_ARC" else "tracks"] += 1
    for z in tb.Zones():
        if z.GetIsRuleArea():
            continue
        net = z.GetNetname()
        if net and net not in nets:
            left[net] = left.get(net, 0) + 1
            continue
        n = pcbnew.ZONE(z)
        _move(n, dx, dy)
        if net:
            n.SetNet(nets[net])
        n.SetLocked(True)
        b.Add(n)
        counts["zones"] += 1
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(path, b)
    res = dict(carried=counts, left_behind=left, why={k: v for k, v in why.items() if k in left})
    out_json = out_json or os.path.join(PRJ, "gateB", "import_copper.json")
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    json.dump(res, open(out_json, "w", encoding="utf-8"), indent=1)
    print(f"imported copper: {counts['tracks']} tracks, {counts['arcs']} arcs, {counts['vias']} vias, {counts['zones']} "
          f"zones laid and locked; {sum(left.values())} items on {len(left)} nets left behind")
    for k, v in list(res["why"].items())[:12]:
        print(f"  LEFT {k}: {v}")


def _groups(nets, keep):
    """{frozenset of (ref, pin)}: the connected groups of a netlist with two or more pins, over the parts in keep."""
    out = {}
    for raw, nodes in nets.items():
        g = frozenset((r, p) for r, p, _ in nodes if r in keep)
        if len(g) > 1 and not raw.startswith("unconnected-"):
            out[g] = raw
    return out


def check(stage):
    """The carried work against their files, as a gate builds it (a report and review-sheet items, never a stop: a
    difference is what a fix at a gate looks like, and the owner sees it listed).
      P   the netlist the pipeline exported against their schematic's, group of pins by group of pins
      A   every pad of the placed board against where it sat on theirs"""
    import board_cfg as BCmod
    name = BCmod.load(PRJ).name
    rec = json.load(open(os.path.join(IMP, "import.json"), encoding="utf-8"))
    items_p = os.path.join(IMP, "gate_items.json")
    items = json.load(open(items_p, encoding="utf-8")) if os.path.exists(items_p) else {}
    if stage == "P":
        tc, tn = read_netlist(os.path.join(IMP, "their.net"))
        oc, on = read_netlist(os.path.join(PRJ, f"{name}.net"))
        a, b_ = _groups(tn, set(tc)), _groups(on, set(tc))
        gone, new = [a[g] for g in a if g not in b_], [b_[g] for g in b_ if g not in a]
        parts = dict(missing=sorted(set(tc) - set(oc)), added=sorted(set(oc) - set(tc) - set(rec.get("board_only", {}).values())),
                     value=sorted(r for r in set(tc) & set(oc) if tc[r]["value"] != oc[r]["value"]))
        same = not (gone or new or any(parts.values()))
        line = (f"Imported circuit: {len(tc)} parts and {len(a)} nets, pin for pin as their schematic "
                "(import/their_schematic.pdf beside this gate's PDF)" if same else
                f"Imported circuit: CHANGED since the import: {len(gone)} of their nets no longer join the same pins "
                f"({', '.join(gone[:8])}), {len(new)} new groupings ({', '.join(new[:8])}); parts removed "
                f"{parts['missing'][:8]}, added {parts['added'][:8]}, value changed {parts['value'][:8]}")
        items["P"] = [line, f"Imported symbols: {rec.get('symbols', 0)} box symbols carry the pins as their schematic "
                      f"drew them (scripts/symbols_{name}.py): each one checked against its datasheet",
                      "Imported order codes: every part's manufacturer part number and LCSC number came from their "
                      "fields; parts without one are in the stock gate's list"]
        json.dump(dict(same=same, nets_gone=gone, nets_new=new, parts=parts),
                  open(os.path.join(IMP, "circuit_check.json"), "w", encoding="utf-8"), indent=1)
        print("import check: " + line)
    else:
        import pcbnew
        TO = pcbnew.ToMM
        tb, rv = _their_board()
        dx, dy, _, _ = frame(tb)
        ren = rec.get("board_only", {})
        b = pcbnew.LoadBoard(os.path.join(PRJ, f"{name}.kicad_pcb"))
        ours = _pads(b)
        n = same = 0
        moved, placed_new = set(), set()
        for fp in tb.GetFootprints():
            ref = ren.get(fp.GetReference(), fp.GetReference())
            inside = rv["board"]["fps"].get(fp.GetReference(), {}).get("inside")
            for p in fp.Pads():
                o = _same_pad(ours, ref, p, dx, dy)
                if o is None:
                    continue
                if not inside:
                    placed_new.add(ref)
                    continue
                n += 1
                if o is False:
                    moved.add(ref)
                else:
                    same += 1
        line = (f"Imported placement: {same} of {n} pads where their board had them"
                + (f"; moved since: {', '.join(sorted(moved)[:20])}" if moved else "")
                + (f"; placed here (outside their outline before): {', '.join(sorted(placed_new)[:20])}" if placed_new else ""))
        os.makedirs(os.path.join(PRJ, "gateA"), exist_ok=True)
        json.dump(dict(pads=n, same=same, moved=sorted(moved), placed_here=sorted(placed_new)),
                  open(os.path.join(PRJ, "gateA", "import_placement.json"), "w", encoding="utf-8"), indent=1)
        items["F"] = ["Imported outline and connector positions: theirs, as their board had them "
                      "(import/their_top.png beside this gate's render)"]
        print("import check: " + line)
    json.dump(items, open(items_p, "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=("review", "apply", "copper", "check"))
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--no-render", action="store_true")
    a = ap.parse_args()
    if a.mode == "review":
        if not a.arg:
            raise SystemExit("give the copy of their project: a folder, its .kicad_pro, or a .zip")
        review(os.path.abspath(a.arg), render=not a.no_render)
    elif a.mode == "apply":
        apply(a.arg or "")
    elif a.mode == "check":
        check(a.arg or "P")
    else:
        copper()
