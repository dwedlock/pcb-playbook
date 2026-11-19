"""Canonical form and approval hash of a gate A board (list 7 item 5).

gen_pcb gives every item a new UUID on each run, and KiCad writes footprints in UUID order, so two runs on the same
placement never had the same file SHA-256 (0 UUIDs shared between the f9c11f6, 8d0d0ea and bfce81c frozen copies): any
gate A rerun changed the hash the owner reviewed. The approval hash is taken over a canonical form instead:

  - every (uuid ...) and (tstamp ...) removed; the file-format header atoms (version, generator, generator_version) too
  - footprints in Role order (the hidden 'Role' field gen_pcb writes; Reference when a footprint has none), every other
    top-level item in a fixed order (kind, then its text); inside a footprint its items sorted by their text
  - copper=False (comparisons after gate B) also drops tracks (segment/arc), vias and zones that are not rule areas: the
    power and signal copper that gate B and routing add, footprints' 3D models (models3d runs at route),
    each pad's pour connection (chip_spokes.py's thermal spokes, gate B) and the route end's fill-only rule areas
    over dead-end pour fingers (pour_necks.py's pour_neck_trim_*: they forbid pours only, and a route resumed with
    ROUTE_FROM meets the ones its last pass laid). The approval hash keeps them all. Everything else stays: footprints and their pads (size, net,
    DNP/attributes, fields), silk, Edge.Cuts, fiducials, rule areas (keepout zones), board setup and stack-up
  - hidden property fields (Role, LCSC, MPN, the FT fields) carry no font thickness: a hidden field prints nothing,
    and KiCad writes its default (thickness 0.15) into them on the first load and save of a generated board (list 8:
    the gate B scratch dry run's lock saw 1091 such lines as a changed placement)
  - the board's .kicad_pro (JSON, keys sorted) and .kicad_dru (text, LF) are hashed with it. The .kicad_pro's
    meta.filename is taken as the live project's name (cs_core.kicad_pro, also for gateA/cs_core_placement.kicad_pro
    and gateB/cs_core_power.kicad_pro): KiCad rewrites it to the file's own name when the frozen copy is opened (list 9
    item 6b; on 2026-10-13 the owner opened the approved copy and its hash went from dd62604c to 5999b0a9)

    approval_hash(pcb)            sha256 hex of the canonical board (copper included) + .kicad_pro + .kicad_dru
    compare(pcb_a, pcb_b)         [] when the two boards are the same apart from copper, else the first differences
    python canon.py <board.kicad_pcb> [...]   print each board's approval hash and raw file sha256
    python canon.py --kept <approved gate B board> <routed board>
                                  exit 1 unless every copper item of the approved gate B board (tracks, vias, zone
                                  outlines; fills ignored) is still on the routed board (run_route.sh, list 7 item 9)
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:                     # run.py (cs_io) puts its own design/placement first
    sys.path.append(HERE)
import sexp                                  # noqa: E402

DROP = {"uuid", "tstamp"}
HEADER_DROP = {"version", "generator", "generator_version"}
COPPER = {"segment", "arc", "via"}
GATE_SUFFIXES = ("_placement", "_power", "_final")   # frozen gate A / B / R copies: <board><suffix>.kicad_pcb


def _strip(node):
    """Copy of an s-expression list without (uuid ...)/(tstamp ...) children, recursively; a hidden property field
    without its font thickness."""
    out = [_strip(c) if isinstance(c, list) else c for c in node
           if not (isinstance(c, list) and c and c[0] in DROP)]
    if out and out[0] == "property" and _hidden(out):
        out = [_no_thickness(c) if isinstance(c, list) and c and c[0] == "effects" else c for c in out]
    return out


def _hidden(prop):
    """A property field that is not shown: (hide yes) in the field, or a bare 'hide' in its effects (older files)."""
    for c in prop:
        if isinstance(c, list) and c and c[0] == "hide" and len(c) > 1 and str(c[1]) == "yes":
            return True
        if isinstance(c, list) and c and c[0] == "effects" and any(not isinstance(x, list) and str(x) == "hide" for x in c):
            return True
    return False


def _no_thickness(effects):
    return [[x for x in c if not (isinstance(x, list) and x and x[0] == "thickness")]
            if isinstance(c, list) and c and c[0] == "font" else c for c in effects]


def _text(node):
    """One-line, unambiguous text of a node (strings quoted, bare atoms as written)."""
    if isinstance(node, list):
        return "(" + " ".join(_text(c) for c in node) + ")"
    if isinstance(node, sexp.Sym):
        return str(node)
    return '"' + str(node) + '"'


def _is_rule_area(z):
    return any(isinstance(c, list) and c and c[0] == "keepout" for c in z)


NECK_TRIM = "pour_neck_trim"     # pour_necks.NAME: the route end's fill-only rule areas


def _is_neck_trim(z):
    return _is_rule_area(z) and any(isinstance(c, list) and len(c) > 1 and c[0] == "name"
                                    and str(c[1]).startswith(NECK_TRIM) for c in z)


def _fp_key(fp):
    props = {c[1]: c[2] for c in fp if isinstance(c, list) and len(c) > 2 and c[0] == "property"}
    return (0 if "Role" in props else 1, props.get("Role") or props.get("Reference") or "")


PAD_CONN = ("zone_connect", "thermal_bridge_width", "thermal_gap", "thermal_bridge_angle")


def canonical(text, copper=True):
    """Canonical text of a .kicad_pcb (one item per line)."""
    tree = sexp.parse(text)
    head, fps, rest = [], [], []
    for c in tree[1:]:
        if not isinstance(c, list):
            head.append(_text(c))
            continue
        k = c[0]
        if k in HEADER_DROP:
            continue
        if not copper and (k in COPPER or (k == "zone" and (not _is_rule_area(c) or _is_neck_trim(c)))):
            continue
        if not copper and k == "group" and len(c) > 1 and str(c[1]).strip('"') == "FANOUT":
            continue                     # gate A's fan-out vias (fanout_ic.py): copper, later stages may drop some
        c = _strip(c)
        if k == "footprint":
            atoms = [x for x in c if not isinstance(x, list)]
            # comparisons (copper=False) also skip a footprint's 3D model: the route stage's models3d gives bodies to
            # footprints listed after their gate A (cs_cam 2026-11-03: J7/J8's JST SM04B), and a body is no placement
            # ... and each pad's pour connection (zone_connect, thermal spoke width and gap): gate B's chip_spokes.py sets
            # them on 0402 / 0201 pads (IPC check 2), copper the gate B hash covers, not placement (NAV54L 2026-11-03:
            # the spokes made the gate B lock see 34 changed pads against the approved gate A copy)
            subs = sorted(_text(x if copper or x[0] != "pad" else [y for y in x if not (isinstance(y, list) and y
                                                                                       and y[0] in PAD_CONN)])
                          for x in c if isinstance(x, list) and (copper or x[0] != "model"))
            fps.append((_fp_key(c), " ".join(_text(a) for a in atoms) + "\n  " + "\n  ".join(subs)))
        elif k in ("general", "paper", "title_block", "layers", "setup", "property", "net"):
            head.append(_text(c))             # file order (KiCad writes these in a fixed order)
        else:
            rest.append(_text(c))
    keys = [k for k, _ in fps]
    if len(set(keys)) != len(keys):
        dup = sorted({k[1] for k in keys if keys.count(k) > 1})
        raise SystemExit(f"canonical form: duplicate Role/Reference among footprints: {dup[:10]}")
    out = [str(tree[0])] + head + [t for _, t in sorted(fps)] + sorted(rest)
    return "\n".join(out) + "\n"


def _sib(pcb, ext):
    return os.path.splitext(pcb)[0] + "." + ext


def live_name(pcb):
    """The live project's .kicad_pro name for a board path: the file's own stem with a gate suffix removed."""
    stem = os.path.splitext(os.path.basename(pcb))[0]
    for suf in GATE_SUFFIXES:
        if stem.endswith(suf):
            stem = stem[:-len(suf)]
    return stem + ".kicad_pro"


def pro_canonical(text, pcb):
    """Canonical .kicad_pro JSON (keys sorted, compact) with meta.filename set to the live project's name."""
    j = json.loads(text)
    if isinstance(j.get("meta"), dict) and "filename" in j["meta"]:
        j["meta"]["filename"] = live_name(pcb)
    return json.dumps(j, sort_keys=True, separators=(",", ":"))


def pro_meta_only(text_a, text_b):
    """True when two .kicad_pro texts differ in meta.filename only (what a KiCad open rewrites)."""
    a, b = json.loads(text_a), json.loads(text_b)
    if a == b:
        return False
    for j in (a, b):
        if isinstance(j.get("meta"), dict):
            j["meta"].pop("filename", None)
    return a == b


def rules_text(pcb):
    """(canonical .kicad_pro, .kicad_dru text) next to a board; a missing file raises SystemExit with its name."""
    pro, dru = _sib(pcb, "kicad_pro"), _sib(pcb, "kicad_dru")
    for f in (pro, dru):
        if not os.path.exists(f):
            raise SystemExit(f"{os.path.basename(f)} is missing beside {os.path.basename(pcb)}")
    pj = pro_canonical(open(pro, encoding="utf-8").read(), pcb)
    dt = open(dru, encoding="utf-8").read().replace("\r\n", "\n")
    return pj, dt


def approval_hash(pcb, text=None, rules=None, copper=True):
    """SHA-256 (hex) of the canonical board + its .kicad_pro + .kicad_dru. `text` / `rules` (pro, dru) override the
    files (a copy read from git)."""
    t = text if text is not None else open(pcb, encoding="utf-8").read()
    pj, dt = rules if rules is not None else rules_text(pcb)
    h = hashlib.sha256()
    h.update(canonical(t, copper).encode("utf-8"))
    h.update(b"\n--kicad_pro--\n" + pj.encode("utf-8"))
    h.update(b"\n--kicad_dru--\n" + dt.encode("utf-8"))
    return h.hexdigest()


def keepout_boxes_sha(pl):
    """SHA-256 of placement.KEEPOUT_BOXES as written (list 12 item 22: keepout_boxes.json carries it, the record checks it)."""
    return hashlib.sha256(repr(getattr(pl, "KEEPOUT_BOXES", [])).encode()).hexdigest()


def ve_regions_sha(pl):
    """SHA-256 of placement.VE_SIDE and BARRIER_STRIP as written (list 12 item 22: ve_region.json carries it)."""
    return hashlib.sha256(repr((getattr(pl, "VE_SIDE", None), getattr(pl, "BARRIER_STRIP", None))).encode()).hexdigest()


def raw_sha(path):
    """SHA-256 of the file's bytes with CRLF as LF (list 11 item 23: the working copies here are CRLF, every checkout
    is LF, and the recorded file hashes have to match a checkout)."""
    return hashlib.sha256(open(path, "rb").read().replace(b"\r\n", b"\n")).hexdigest()


def compare(text_a, text_b, rules_a=None, rules_b=None, limit=12):
    """Differences between two boards ignoring copper (tracks, vias, non-rule-area zones), plus their rules. [] = same."""
    a, b = canonical(text_a, copper=False).splitlines(), canonical(text_b, copper=False).splitlines()
    out = []
    if a != b:
        sa, sb = set(a), set(b)
        only_a = [ln for ln in a if ln not in sb]
        only_b = [ln for ln in b if ln not in sa]
        out += [f"- {ln[:160]}" for ln in only_a[:limit]] + [f"+ {ln[:160]}" for ln in only_b[:limit]]
        if not out:
            out.append("same items in a different order (canonical sort broken?)")
        out.insert(0, f"{len(only_a)} line(s) only in the approved copy, {len(only_b)} only in this board")
    if rules_a is not None and rules_b is not None:
        if rules_a[0] != rules_b[0]:
            out.append(".kicad_pro differs from the approved one")
        if rules_a[1] != rules_b[1]:
            out.append(".kicad_dru differs from the approved one")
    return out


PART_FIELDS = ("MPN", "LCSC", "Value", "paste")   # list 11 item 5: what a part-number re-open may change (plus FT*
# fields); "paste": a footprint whose stencil openings alone changed (IPC check 3, docs/11: copper, mask and placement
# untouched, so gate B's power copper still stands)
PASTE = {"F.Paste", "B.Paste"}


def _no_paste(items):
    """A footprint's non-field items with every stencil opening taken out: paste-only pads dropped, the paste layers
    taken off the other pads."""
    out = []
    for x in items:
        if isinstance(x, list) and x and x[0] == "pad":
            lay = next((c for c in x if isinstance(c, list) and c and c[0] == "layers"), None)
            names = {str(v) for v in lay[1:]} if lay else set()
            if names and names <= PASTE:
                continue
            x = [[c[0]] + [v for v in c[1:] if str(v) not in PASTE] if c is lay else c for c in x]
        out.append(x)
    return sorted(_text(x) for x in out)


def field_diff(text_a, text_b):
    """(fields, other) between two boards, copper ignored. fields: [(Role or Reference, property, old, new)] for
    footprints whose only differences are property values or added/removed properties; other: every other difference
    (canonical lines, as compare gives them). A part-number re-open (list 11 item 5) must give other == []."""
    def fps(text):
        tree = sexp.parse(text)
        out = {}
        for c in tree[1:]:
            if isinstance(c, list) and c and c[0] == "footprint":
                c = _strip(c)
                out[_fp_key(c)[1]] = c
        return out
    A, B = fps(text_a), fps(text_b)
    fields, other = [], []
    for k in sorted(set(A) | set(B)):
        a, b = A.get(k), B.get(k)
        if a is None or b is None:
            other.append(f"footprint {k} only in {'the second' if a is None else 'the first'} board")
            continue
        pa = {c[1]: c for c in a if isinstance(c, list) and len(c) > 2 and c[0] == "property"}
        pb = {c[1]: c for c in b if isinstance(c, list) and len(c) > 2 and c[0] == "property"}
        ra = sorted(_text(x) for x in a if not (isinstance(x, list) and x and x[0] == "property"))
        rb = sorted(_text(x) for x in b if not (isinstance(x, list) and x and x[0] == "property"))
        if ra != rb:
            na = _no_paste([x for x in a if not (isinstance(x, list) and x and x[0] == "property")])
            nb = _no_paste([x for x in b if not (isinstance(x, list) and x and x[0] == "property")])
            if na == nb:
                fields.append((k, "paste", "stencil openings", "changed"))
            else:
                other.append(f"footprint {k}: items other than its fields differ")
        for n in sorted(set(pa) | set(pb)):
            va = pa[n][2] if n in pa else None
            vb = pb[n][2] if n in pb else None
            if va != vb:
                fields.append((k, n, va, vb))
            elif n in pa and n in pb and _text(pa[n]) != _text(pb[n]):
                other.append(f"footprint {k}: field {n} differs in more than its value (position or effects)")
    # everything that is not a footprint, as canonical lines
    def rest(text):
        return [ln for ln in canonical(text, copper=False).splitlines() if not ln.startswith("(footprint")
                and not ln.startswith("  ")]
    ra_, rb_ = rest(text_a), rest(text_b)
    if ra_ != rb_:
        sa, sb = set(ra_), set(rb_)
        other += [f"- {ln[:160]}" for ln in ra_ if ln not in sb][:6] + [f"+ {ln[:160]}" for ln in rb_ if ln not in sa][:6]
    return fields, other


def part_fields_only(fields, other, allowed=PART_FIELDS):
    """[] when a field diff changes only part-number fields (MPN, LCSC, Value, FT*), else the offending entries. A
    Value change counts only on a footprint whose MPN or LCSC changes too (list 12 item 24: a lone Value change, R40's
    FB divider value say, is a design change, not a part number)."""
    bad = list(other)
    bad += [f"{k}: {n}" for k, n, _, _ in fields if n not in allowed and not n.startswith("FT")]
    numbered = {k for k, n, _, _ in fields if n in ("MPN", "LCSC")}
    bad += [f"{k}: Value changed without its MPN or LCSC" for k, n, _, _ in fields if n == "Value" and k not in numbered]
    return bad


ROUTING_ATTRS = {"filled_polygon", "locked"}   # what routing may change on gate B copper without moving it


def copper_items(text):
    """Multiset {item text: count} of a board's copper (segments, arcs, vias, non-rule-area zones), uuids stripped,
    zone fill results (filled_polygon) and the lock flag left out: what gate B approved and routing must keep.
    route_fr hands every track and via back locked (list 9 item 2: "(locked yes)" made every routed board fail)."""
    tree = sexp.parse(text)
    out = {}
    for c in tree[1:]:
        if not isinstance(c, list) or not c:
            continue
        if c[0] in COPPER or (c[0] == "zone" and not _is_rule_area(c)):
            c = [x for x in _strip(c) if not (isinstance(x, list) and x and x[0] in ROUTING_ATTRS)
                 and not (not isinstance(x, list) and str(x) == "locked")]
            t = _text(c)
            out[t] = out.get(t, 0) + 1
    return out


def kept(approved_pcb, board_pcb, limit=10):
    """[] when every copper item of `approved_pcb` is still in `board_pcb`, else the missing ones."""
    a = copper_items(open(approved_pcb, encoding="utf-8").read())
    b = copper_items(open(board_pcb, encoding="utf-8").read())
    miss = [(t, n - b.get(t, 0)) for t, n in a.items() if b.get(t, 0) < n]
    return [f"{k} x {t[:150]}" for t, k in miss[:limit]] + ([f"... {len(miss) - limit} more"] if len(miss) > limit else [])


if __name__ == "__main__":
    if sys.argv[1:2] == ["--kept"]:
        m = kept(sys.argv[2], sys.argv[3])
        n = sum(copper_items(open(sys.argv[2], encoding="utf-8").read()).values())
        print(f"approved copper kept: {n - len(m) if not m else 'NO'} of {n} items" + ("" if not m else ":"))
        for x in m:
            print("  missing", x)
        sys.exit(1 if m else 0)
    for p in sys.argv[1:]:
        print(f"{p}: approval {approval_hash(p)}  raw {raw_sha(p)}")
