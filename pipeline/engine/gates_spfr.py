"""Gates S, P, F and R: the owner's approvals around gates A and B (the owner's pick, 2026-11-03: "S, P, A, B, R plus
floorplan"; the process review found most re-opened gates came from scope, parts and outline changes made after placement).

    S  scope              SCOPE_<name>.md as the owner answered it            gateS/SCOPE_<name>.md     typed words
    P  parts, schematic   every part (ref, value, footprint), every net with   gateP/parts.json          typed words
                          its pins and class, the net-class rules; order codes
                          (MPN, LCSC) stay free ("At fab time", 2026-10-19)
    F  floorplan          outline, each connector's side and edge, holes,      gateF/floorplan.json      one tap (light)
                          keep-out areas
    A, B                  approvals.py, unchanged
    R  final copper       the finished board (canonical hash, copper           gateR/<name>_final.*      typed words
                          included) after every finish gate passed on it

board.py GATES names the gates a board holds: default "AB" (boards begun before 2026-11-03 keep their two gates),
"SPFABR" for new boards (board_template). Each gate stands on the one under it: P records the approved S hash, F the
P hash, R the gate B hash, and a gate is current only while the gate under it is still the approved one. Gate A checks
the placed board against the approved P (same parts, values and footprints) and F (same outline, connectors on the
same edge within board.FLOORPLAN_TOL mm); the fab stage builds only from the board gate R approved.

    python gates_spfr.py freeze <S|P|F|R>          write the frozen copy and gate<X>/REVIEW_SHEET.md (the stages call it)
    python gates_spfr.py approve <S|P|F|R> <hash> "<words>"
                                                   record the owner's approval (full hash, words verbatim; refused when
                                                   the frozen copy changed, the gate under it is not approved, the copy
                                                   is not committed, or for P, gateP/SCHEMATIC_REVIEW.md does not name it)
    python gates_spfr.py check <S|P|F|R>           exit 0 when the gate is approved and current
    python gates_spfr.py match <P|F> [pcb]         gate A: the live netlist (P) or placed board (F) against the approval
    python gates_spfr.py live-r                    fab: the live board is the one gate R approved
    python gates_spfr.py before-a <frozen gate A pcb>
                                                   approvals.py approve: every enabled S, P, F approved and current, and
                                                   the gate A copy carries the approved parts and floorplan
    python gates_spfr.py hash <S|P|F|R>            print the frozen copy's approval hash
REOPEN_GATE_<X>=1 lets a freeze replace an approved copy (the new copy waits for the owner's approval)."""
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)
import approvals as AP                       # noqa: E402  board identity, records, the decisions log
import board_cfg as BC                       # noqa: E402
import canon                                 # noqa: E402
import netnames as NN                        # noqa: E402
import sexp                                  # noqa: E402

ME = AP.ME
OWNER = AP.OWNER
NAMES = {"S": "scope", "P": "parts and schematic", "F": "floorplan", "R": "final copper"}
UNDER = {"S": None, "P": "S", "F": "P", "R": "B"}
ORDER_CODES = {"MPN", "LCSC"}                # free after gate P (part_numbers stage); Value is a design choice
CONNECTOR_REFS = r"^(J|P|CN|USB|X|AE|ANT|BT|SW)\d"
HOLE_REFS = r"^(H|MH)\d"
TOL = float(BC.get("FLOORPLAN_TOL", 2.0))


def gates():
    return str(BC.get("GATES", "AB")).upper()


def enabled(g):
    return g.upper() in gates()


def gdir(g):
    return os.path.join(ME.prj, "gate" + g)


def frozen(g):
    return {"S": os.path.join(gdir("S"), f"SCOPE_{ME.name}.md"), "P": os.path.join(gdir("P"), "parts.json"),
            "F": os.path.join(gdir("F"), "floorplan.json"),
            "R": os.path.join(gdir("R"), f"{ME.name}_final.kicad_pcb")}[g]


def stamp_file(g):
    return os.path.join(gdir(g), f"gate{g}.sha256")


def _sha_text(t):
    return hashlib.sha256(t.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def _cjson(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"))


# ================================================================================================================ data
def scope_file():
    cands = [os.path.join(ME.prj, f"SCOPE_{ME.name}.md")] + sorted(
        os.path.join(ME.prj, f) for f in os.listdir(ME.prj) if f.startswith("SCOPE_") and f.endswith(".md"))
    p = next((c for c in cands if os.path.exists(c)), None)
    if not p:
        raise SystemExit(f"{ME.name}: no SCOPE_{ME.name}.md")
    return p


def _field(node, key):
    for c in node:
        if isinstance(c, list) and c and c[0] == key:
            return c[1] if len(c) > 1 else ""
    return None


def parts_data(net_path, pro_path):
    """Parts, nets and net-class rules from the Eeschema netlist and the .kicad_pro (after `netclasses write`)."""
    tree = sexp.parse(open(net_path, encoding="utf-8").read())
    comps, nets = {}, {}
    for sec in tree[1:]:
        if not isinstance(sec, list):
            continue
        if sec[0] == "components":
            for c in sec[1:]:
                if not (isinstance(c, list) and c[0] == "comp"):
                    continue
                props = {_field(p, "name"): _field(p, "value") or "" for p in c if isinstance(p, list) and p[0] == "property"}
                ref = _field(c, "ref")
                comps[ref] = dict(value=_field(c, "value") or "", footprint=_field(c, "footprint") or "",
                                  description=_field(c, "description") or "",
                                  mpn=props.get("MPN", ""), lcsc=props.get("LCSC", ""), dnp="dnp" in props)
        elif sec[0] == "nets":
            for n in sec[1:]:
                if not (isinstance(n, list) and n[0] == "net"):
                    continue
                pins = sorted(f"{_field(x, 'ref')}.{_field(x, 'pin')}" for x in n if isinstance(x, list) and x[0] == "node")
                nets[_field(n, "name")] = dict(cls=_field(n, "class") or "Default", pins=pins)
    classes = []
    if pro_path and os.path.exists(pro_path):
        j = json.load(open(pro_path, encoding="utf-8"))
        skip = ("color", "line_style", "wire_width", "bus_width", "priority", "tuning_profile")
        for c in j.get("net_settings", {}).get("classes", []):
            classes.append({k: v for k, v in c.items() if not any(s in k for s in skip)})
    classes.sort(key=lambda c: c.get("name", ""))
    return dict(board=ME.name, components=comps, nets=nets, classes=classes)


def parts_core(d):
    """What gate P approves: everything but the order codes."""
    comps = {r: {k: v for k, v in c.items() if k not in ("mpn", "lcsc", "description")} for r, c in d["components"].items()}
    return dict(components=comps, nets=d["nets"], classes=d["classes"])


def _num(x):
    return round(float(x), 2)


def floorplan_data(pcb_text):
    """Outline, connectors (side, edge, position), holes, keep-out areas and courtyard area per side of a placed board."""
    tree = sexp.parse(pcb_text)
    outline, pts, keepouts, conns, holes, area = [], [], [], [], [], {"F": 0.0, "B": 0.0}
    for c in tree[1:]:
        if not isinstance(c, list):
            continue
        if c[0] in ("gr_line", "gr_rect", "gr_arc", "gr_circle", "gr_poly") and _field(c, "layer") == "Edge.Cuts":
            geo = []
            for k in ("start", "mid", "end", "center"):
                for s in c:
                    if isinstance(s, list) and s and s[0] == k:
                        geo.append([k, _num(s[1]), _num(s[2])])
                        pts.append((float(s[1]), float(s[2])))
            for s in c:
                if isinstance(s, list) and s and s[0] == "pts":
                    for xy in s[1:]:
                        geo.append(["xy", _num(xy[1]), _num(xy[2])])
                        pts.append((float(xy[1]), float(xy[2])))
            outline.append([str(c[0])] + geo)
        elif c[0] == "zone" and any(isinstance(s, list) and s and s[0] == "keepout" for s in c):
            xy = [(float(p[1]), float(p[2])) for s in c if isinstance(s, list) and s and s[0] == "polygon"
                  for q in s if isinstance(q, list) and q and q[0] == "pts" for p in q[1:]]
            lay = _field(c, "layer") or " ".join(str(x) for s in c if isinstance(s, list) and s and s[0] == "layers"
                                                 for x in s[1:])
            if xy:
                keepouts.append(dict(layers=str(lay), box=[_num(min(x for x, _ in xy)), _num(min(y for _, y in xy)),
                                                           _num(max(x for x, _ in xy)), _num(max(y for _, y in xy))]))
    if not pts:
        raise SystemExit("floorplan: the board has no Edge.Cuts outline")
    x0, y0, x1, y1 = min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts), max(y for _, y in pts)
    for c in tree[1:]:
        if not (isinstance(c, list) and c and c[0] == "footprint"):
            continue
        props = {s[1]: s[2] for s in c if isinstance(s, list) and len(s) > 2 and s[0] == "property"}
        ref = props.get("Reference", "")
        at = next((s for s in c if isinstance(s, list) and s and s[0] == "at"), None)
        x, y, rot = float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0
        side = "B" if str(_field(c, "layer")).startswith("B.") else "F"
        cy = [s for s in c if isinstance(s, list) and s and s[0] in ("fp_line", "fp_rect", "fp_poly")
              and str(_field(s, "layer")).endswith("CrtYd")]
        cx = [(float(p[1]), float(p[2])) for s in cy for p in s if isinstance(p, list) and p and p[0] in ("start", "end")]
        cx += [(float(q[1]), float(q[2])) for s in cy for p in s if isinstance(p, list) and p and p[0] == "pts"
               for q in p[1:]]
        if cx:
            area[side] += (max(a for a, _ in cx) - min(a for a, _ in cx)) * (max(b for _, b in cx) - min(b for _, b in cx))
        if re.match(BC.get("FLOORPLAN_REFS", CONNECTOR_REFS), ref):
            d = {"L": x - x0, "R": x1 - x, "T": y - y0, "B": y1 - y}
            edge = min(d, key=d.get)
            conns.append(dict(ref=ref, value=props.get("Value", ""), side=side, edge=edge, to_edge=_num(d[edge]),
                              x=_num(x), y=_num(y), rot=_num(rot)))
        elif re.match(HOLE_REFS, ref):
            holes.append(dict(ref=ref, x=_num(x), y=_num(y)))
    w, h = x1 - x0, y1 - y0
    return dict(board=ME.name, outline=sorted(outline), size=[_num(w), _num(h)],
                connectors=sorted(conns, key=lambda r: r["ref"]), holes=sorted(holes, key=lambda r: r["ref"]),
                keepouts=sorted(keepouts, key=lambda r: (r["layers"], r["box"])),
                courtyard_use={s: round(a / (w * h), 3) if w * h else None for s, a in area.items()})


def floorplan_core(d):
    """What the floorplan check approves: the outline, each connector's side, edge and position, holes, keep-outs."""
    return dict(outline=d["outline"], connectors=[{k: c[k] for k in ("ref", "side", "edge", "x", "y", "rot")}
                                                  for c in d["connectors"]],
                holes=d["holes"], keepouts=d["keepouts"])


# ================================================================================================================ hashes
def hash_of(g, path=None):
    """Approval hash of a gate's frozen copy (or of `path`, a copy of the same kind)."""
    p = path or frozen(g)
    if not os.path.exists(p):
        return None
    if g == "S":
        return canon.raw_sha(p)
    if g == "P":
        return hashlib.sha256(_cjson(parts_core(json.load(open(p, encoding="utf-8")))).encode()).hexdigest()
    if g == "F":
        return hashlib.sha256(_cjson(floorplan_core(json.load(open(p, encoding="utf-8")))).encode()).hexdigest()
    return canon.approval_hash(p)


def stamp(g):
    """(approval, built_on) written beside the frozen copy at its freeze."""
    out = {}
    for ln in open(stamp_file(g), encoding="utf-8") if os.path.exists(stamp_file(g)) else []:
        k, _, v = ln.strip().partition(" ")
        out[k] = v.strip() or None
    return out.get("approval"), (None if out.get("built_on") in (None, "-") else out.get("built_on"))


def entry(g):
    e = [a for a in AP.load(ME).get("approvals", []) if a.get("board") == ME.name and str(a.get("gate")) == g
         and a.get("status") == "approved" and a.get("approval_sha256")]
    return e[-1] if e else None


def under_hash(g):
    """The approved hash of the gate under g (None when that gate is not held by this board or not approved)."""
    u = UNDER[g]
    if u is None:
        return None
    if u == "B":
        e = AP.entry_b(ME)
        return e["approval_sha256"] if e else None
    if not enabled(u):
        return None
    e = entry(u)
    return e["approval_sha256"] if e and current(u, quiet=True) else None


def current(g, quiet=False):
    """The approved hash when gate g is approved, its frozen copy is still the approved one and the gate under it is
    still the one it was built on; else None (or SystemExit naming why, unless quiet)."""
    def no(msg):
        if quiet:
            return None
        raise SystemExit(f"{ME.name}: gate {g} ({NAMES[g]}): {msg}")
    e = entry(g)
    if e is None:
        return no(f"not approved (pcb.py <board> approve-{g.lower()} <hash> \"<words>\")")
    h = hash_of(g)
    if h != e["approval_sha256"]:
        return no(f"the frozen copy {frozen_rel(g)} is {AP.short(h)}, not the approved {AP.short(e['approval_sha256'])}")
    if UNDER[g] and (UNDER[g] == "B" or enabled(UNDER[g])):
        u = under_hash(g)
        if u != e.get("built_on"):
            return no(f"built on gate {UNDER[g]} {AP.short(e.get('built_on'))}, but gate {UNDER[g]} is now "
                      f"{AP.short(u) if u else 'not approved'}: build gate {g} again")
    return e["approval_sha256"]


def frozen_rel(g):
    return ME.rel(frozen(g))


# ================================================================================================================ freeze
def _reopen(g, old_h, new_h):
    e = entry(g)
    if e and e["approval_sha256"] == old_h and new_h != old_h and os.environ.get(f"REOPEN_GATE_{g}") != "1":
        raise SystemExit(f"{ME.name}: gate {g} ({NAMES[g]}) is approved ({AP.short(old_h)}) and the new copy differs "
                         f"({AP.short(new_h)}). STOP: tell {OWNER} what changed and wait for their word; only then "
                         f"REOPEN_GATE_{g}=1 replaces it. The new copy then waits for {OWNER}'s approval, and every "
                         f"gate built on it is rebuilt (pipeline/README.md, Re-opening a gate)")


def _need_under(g):
    u = UNDER[g]
    if u == "B":
        e = AP.entry_b(ME)
        if e is None:
            raise SystemExit(f"{ME.name}: gate R needs an approved gate B first")
        return e["approval_sha256"]
    if u and enabled(u):
        return current(u)
    return None


def freeze(g):
    os.makedirs(gdir(g), exist_ok=True)
    built_on = _need_under(g)
    old = hash_of(g)
    tmp = frozen(g) + ".new"
    if g == "S":
        shutil.copyfile(scope_file(), tmp)
    elif g == "P":
        d = parts_data(os.path.join(ME.prj, f"{ME.name}.net"), os.path.join(ME.prj, f"{ME.name}.kicad_pro"))
        open(tmp, "w", encoding="utf-8", newline="\n").write(json.dumps(d, indent=1, sort_keys=True) + "\n")
    elif g == "F":
        d = floorplan_data(open(ME.live, encoding="utf-8").read())
        open(tmp, "w", encoding="utf-8", newline="\n").write(json.dumps(d, indent=1, sort_keys=True) + "\n")
    else:
        _finish_record_ok(ME.live)
        shutil.copyfile(ME.live, tmp)
    new = hash_of(g, tmp) if g != "R" else canon.approval_hash(ME.live)
    try:
        _reopen(g, old, new)
    except SystemExit:
        os.remove(tmp)
        raise
    if g == "R":                                 # the rules are approved with the copper, as at gates A and B
        for ext in ("kicad_pro", "kicad_dru"):
            shutil.copyfile(ME.live.replace(".kicad_pcb", "." + ext), frozen(g).replace(".kicad_pcb", "." + ext))
    os.replace(tmp, frozen(g))
    open(stamp_file(g), "w", encoding="utf-8", newline="\n").write(f"approval {new}\nbuilt_on {built_on or '-'}\n")
    write_sheet(g)
    print(f"gate {g} ({NAMES[g]}) frozen: {frozen_rel(g)} approval hash {new}" +
          (f", built on gate {UNDER[g]} {AP.short(built_on)}" if built_on else ""))
    return new


def _finish_record_ok(pcb):
    """Gate R freezes only a board every finish gate passed on (route/gates.json names its exact file hash)."""
    g = os.path.join(ME.prj, "route", "gates.json")
    if not os.path.exists(g):
        raise SystemExit(f"{ME.name}: no route/gates.json: run the finish stage first")
    j = json.load(open(g, encoding="utf-8"))
    if not j.get("all_pass"):
        raise SystemExit(f"{ME.name}: the finish gates do not all pass: {[k for k, v in j['gates'].items() if not v]}")
    want = (j.get("sha256") or {}).get(os.path.basename(pcb))
    if want != canon.raw_sha(pcb):
        raise SystemExit(f"{ME.name}: the board changed after the finish stage ({AP.short(want)} in route/gates.json, "
                         f"{AP.short(canon.raw_sha(pcb))} now): run finish again")
    return j


# ================================================================================================================ approve
def _committed(g, h):
    """The newest commit holding the frozen copy with approval hash h, or None."""
    if g == "R":
        return AP.find_commit(ME, h, path=frozen(g))
    rel = frozen_rel(g)
    revs = AP._git("log", "-20", "--format=%H", "--", rel)
    for rev in (revs or b"").decode().split():
        t = AP.git_text(rev, rel)
        if t is None:
            continue
        p = os.path.join(gdir(g), ".git_copy")
        open(p, "w", encoding="utf-8", newline="\n").write(t)
        try:
            if hash_of(g, p) == h:
                return rev
        finally:
            os.remove(p)
    return None


def _review_names(h):
    p = os.path.join(gdir("P"), "SCHEMATIC_REVIEW.md")
    return os.path.exists(p) and h[:8] in open(p, encoding="utf-8").read()


def approve(g, quoted, words):
    words = AP._words(words)
    q = AP._quoted(quoted, f"the gate {g} copy")
    h = hash_of(g)
    if h is None:
        raise SystemExit(f"approval refused: {frozen_rel(g)} is missing (run the gate's stage)")
    if h != q:
        raise SystemExit(f"approval refused: the frozen gate {g} copy is {AP.short(h)}, not the quoted {AP.short(q)} "
                         f"(it changed after the review: re-review the current copy)")
    st, built = stamp(g)
    if st != h:
        raise SystemExit(f"approval refused: {ME.rel(stamp_file(g))} does not stamp {AP.short(h)}: freeze it again")
    under = _need_under(g)
    if UNDER[g] and under != built:
        raise SystemExit(f"approval refused: the gate {g} copy was built on gate {UNDER[g]} {AP.short(built)}, the "
                         f"approved gate {UNDER[g]} is {AP.short(under)}: build gate {g} again")
    if g == "P" and BC.get("SCHEMATIC_REVIEW_REQUIRED", True) and not _review_names(h):
        raise SystemExit(f"approval refused: gateP/SCHEMATIC_REVIEW.md (the independent schematic review) is missing or "
                         f"does not name the copy it reviewed ({h[:8]})")
    if g == "R":
        _finish_record_ok(ME.live)
        if canon.approval_hash(ME.live) != h:
            raise SystemExit("approval refused: the live board is not the frozen gate R copy (freeze it again)")
    rev = _committed(g, h)
    if rev is None:
        raise SystemExit(f"approval refused: no commit holds {frozen_rel(g)} {AP.short(h)}: commit and push the "
                         f"reviewed copy first")
    old = entry(g)
    if old and old["approval_sha256"] == h and old.get("built_on") == built:
        print(f"{ME.name}: gate {g} {AP.short(h)} is already approved and unchanged: left as it is")
        return
    today = datetime.date.today().isoformat()
    j = AP.load(ME)
    later = {"S": "PF", "P": "F", "F": "", "R": ""}[g]
    for a in j.get("approvals", []):
        if a.get("board") != ME.name or a.get("status") != "approved":
            continue
        if str(a.get("gate")) == g:
            a["status"] = f"superseded (re-approved {today})"
        elif str(a.get("gate")) in later:
            a["status"] = f"superseded (gate {g} re-approved {today})"
            print(f"{ME.name}: the gate {a['gate']} approval {AP.short(a.get('approval_sha256'))} is SUPERSEDED: build "
                  f"gate {a['gate']} again on the new gate {g}")
    if g in "PF" and AP.entry(ME) is not None and old is not None:
        print(f"{ME.name}: gate A was approved on the earlier gate {g}: run gate-a again (it checks the placed board "
              f"against this approval) and {OWNER} re-approves it")
    j.setdefault("approvals", []).append({
        "gate": g, "board": ME.name, "outline": ME.outline, "date": today, "words": words, "status": "approved",
        "approval_sha256": h, "built_on": built, "frozen": frozen_rel(g), "commit": rev})
    AP.save(j, ME)
    AP._decision_row(f"| {today} | Gate {g} ({NAMES[g]}) approved for {ME.name}: `{frozen_rel(g)}` approval hash {h}"
                     + (f", built on gate {UNDER[g]} {built}" if built else "") +
                     f". {OWNER}: \"{AP._cell(words)}\" | {OWNER} |")
    print(f"gate {g} ({NAMES[g]}) approval recorded: {h} (commit {rev[:9]})")


# ================================================================================================================ gate A, fab
def match_parts(d_live):
    """Differences between live parts data and the approved gate P copy (order codes ignored)."""
    e = entry("P")
    a = parts_core(json.load(open(frozen("P"), encoding="utf-8")))
    b = parts_core(d_live)
    out = []
    for r in sorted(set(a["components"]) | set(b["components"])):
        x, y = a["components"].get(r), b["components"].get(r)
        if x is None:
            out.append(f"{r}: added ({y['value']}, {y['footprint']})")
        elif y is None:
            out.append(f"{r}: removed ({x['value']}, {x['footprint']})")
        elif x != y:
            out.append(f"{r}: " + ", ".join(f"{k} {x.get(k)!r} -> {y.get(k)!r}" for k in sorted(set(x) | set(y))
                                            if x.get(k) != y.get(k)))
    # A net the schematic only re-paged is the same approved net: same pins, same class and the same name after its
    # sheet path (/mcu/X -> /mcu_1/X, or /mcu/X -> X when it now crosses pages). The owner's pick 2026-11-20 (demo5v:
    # placement anchors grew the MCU page past A3, it split, 12 names moved, all 91 nets kept their pins).
    base = NN.bare
    key = lambda n, x: (base(n), tuple(sorted(x["pins"])), x["cls"])
    gone = {key(n, x): n for n, x in a["nets"].items() if n not in b["nets"]}
    moved = {n for n, y in b["nets"].items() if n not in a["nets"] and key(n, y) in gone}
    moved |= {gone[key(n, b["nets"][n])] for n in list(moved)}
    for n in sorted((set(a["nets"]) | set(b["nets"])) - moved):
        x, y = a["nets"].get(n), b["nets"].get(n)
        if x != y:
            out.append(f"net {n}: " + ("added" if x is None else "removed" if y is None else
                                       f"class {x['cls']} -> {y['cls']}" if x["pins"] == y["pins"] else
                                       f"pins {sorted(set(x['pins']) ^ set(y['pins']))[:6]}"))
    # A via's pad and hole are layout rules, not parts or nets: gate A's sheet states them and the owner approves them
    # there, so a change of via size alone leaves gate P standing. The owner's pick 2026-11-27, "Via size belongs to
    # gate A" (demo5v: every hole to 0.3 mm for the fab's free via option, with the quote on screen). Clearance, track
    # width and the differential-pair rules of each class are still compared.
    lay = lambda cs: [{k: v for k, v in c.items() if k not in ("via_diameter", "via_drill")} for c in cs]
    if lay(a["classes"]) != lay(b["classes"]):
        out.append("net-class rules changed")
    if e is None:
        out.insert(0, "gate P is not approved")
    return out


def match_board_parts(pcb_text):
    """Gate A copy against the approved gate P: every approved part on the board with the same value and footprint
    (board-only footprints such as fiducials and logos are allowed)."""
    a = json.load(open(frozen("P"), encoding="utf-8"))["components"]
    tree = sexp.parse(pcb_text)
    fps = {}
    for c in tree[1:]:
        if isinstance(c, list) and c and c[0] == "footprint":
            props = {s[1]: s[2] for s in c if isinstance(s, list) and len(s) > 2 and s[0] == "property"}
            fps[props.get("Reference", "")] = (props.get("Value", ""), str(c[1]))
    out = []
    for r, x in sorted(a.items()):
        if r not in fps:
            out.append(f"{r}: on the approved parts list, not on the board")
            continue
        v, fp = fps[r]
        if v != x["value"]:
            out.append(f"{r}: value {x['value']!r} approved, {v!r} on the board")
        if fp.split(":")[-1] != x["footprint"].split(":")[-1]:
            out.append(f"{r}: footprint {x['footprint']} approved, {fp} on the board")
    return out


def match_floorplan(pcb_text):
    """The placed board against the approved floorplan: same outline, holes and keep-outs; each connector on the same
    side and edge, within FLOORPLAN_TOL mm of its approved position (connectors may not be added or dropped)."""
    a = json.load(open(frozen("F"), encoding="utf-8"))
    b = floorplan_data(pcb_text)
    out = []
    if a["outline"] != b["outline"]:
        out.append(f"outline changed: {a['size'][0]} x {a['size'][1]} mm approved, {b['size'][0]} x {b['size'][1]} now")
    ca, cb = {c["ref"]: c for c in a["connectors"]}, {c["ref"]: c for c in b["connectors"]}
    for r in sorted(set(ca) | set(cb)):
        x, y = ca.get(r), cb.get(r)
        if x is None or y is None:
            out.append(f"{r}: {'added' if x is None else 'removed'} since the floorplan")
            continue
        if (x["side"], x["edge"]) != (y["side"], y["edge"]):
            out.append(f"{r}: {x['side']} side, {x['edge']} edge approved; {y['side']} side, {y['edge']} edge now")
        elif max(abs(x["x"] - y["x"]), abs(x["y"] - y["y"])) > TOL:
            out.append(f"{r}: moved {max(abs(x['x'] - y['x']), abs(x['y'] - y['y'])):.1f} mm (limit {TOL} mm)")
    if a["holes"] != b["holes"]:
        out.append("mounting holes changed")
    if a["keepouts"] != b["keepouts"]:
        out.append("keep-out areas changed")
    return out


def before_a(pcb):
    """approvals.py approve (gate A): S, P, F (each enabled one) approved and current; the gate A copy carries the
    approved parts and floorplan."""
    for g in "SPF":
        if enabled(g):
            current(g)
    t = open(pcb, encoding="utf-8").read()
    bad = (match_board_parts(t) if enabled("P") else []) + (match_floorplan(t) if enabled("F") else [])
    if bad:
        raise SystemExit(f"approval refused: the gate A copy differs from the approved gate P / floorplan:\n  "
                         + "\n  ".join(bad[:20]))


def live_r():
    h = current("R")
    live = canon.approval_hash(ME.live)
    if live != h:
        raise SystemExit(f"{ME.name}: the board is {AP.short(live)}, not the gate R approved {AP.short(h)}: the fab "
                         f"package is built only from the approved final copper")
    return h


# ================================================================================================================ sheets
def _md_cell(s):
    return " ".join(str(s or "").replace("|", "\\|").split())


def _sheet_s():
    t = open(frozen("S"), encoding="utf-8").read()
    m = re.search(r"^## Must-haves\s*$(.*?)^## ", t, re.M | re.S)
    items, cur = [], None
    for ln in (m.group(1).splitlines() if m else []):
        im = re.match(r"\s*(\d+)\.\s+(.*)", ln)
        if im:
            cur = [f"Must-have {im.group(1)}: {im.group(2).strip()}"]
            items.append(cur)
        elif cur is not None and ln.strip():
            cur.append(ln.strip())
    out = [" ".join(i)[:400] for i in items]
    mr = re.search(r"^## Market review.*?$(.*?)(?=^## |\Z)", t, re.M | re.S)
    rows = [r for r in (mr.group(1).splitlines() if mr else []) if r.strip().startswith("|")][2:]
    out.append(f"Market review: {len(rows)} comparable product(s) listed")
    oq = re.search(r"^## Open questions\s*$(.*?)(?=^## |\Z)", t, re.M | re.S)
    q = [ln for ln in (oq.group(1).splitlines() if oq else []) if ln.strip().strip("-").strip()]
    out.append(f"Open questions: {len(q)}" + (": " + "; ".join(x.strip("- ") for x in q)[:300] if q else ""))
    return out


def _assembly(ref):
    import fab_shopping as FS                                # consigned / hand-fit lists from board.py
    if ref in set(FS.refs_of(BC.get("FAB_CONSIGNED", []))):
        return "consigned"
    if ref in (BC.get("FAB_HAND_FIT", {}) or {}):
        return "hand-fit"
    return "JLC"


def _by_ref(table):
    """PART_NOTES / PART_TESTS / RAILS keyed per reference or net: a key may name one, a list ("U1, Q1, Q2") or a
    range of references ("U15-U24", "D23-D25"); an item's own key wins over a list or range that also names it."""
    out, own = {}, {}
    for key, v in (table or {}).items():
        names = [x.strip() for x in str(key).split(",") if x.strip()]
        if len(names) == 1 and "-" not in names[0]:
            own[names[0]] = v
            continue
        for x in names:
            m = re.fullmatch(r"([A-Z]+)(\d+)-(?:[A-Z]+)?(\d+)", x)
            for r in ([f"{m.group(1)}{i}" for i in range(int(m.group(2)), int(m.group(3)) + 1)] if m else [x]):
                out.setdefault(r, v)
    out.update(own)
    return out


def _trace_items(parts):
    """The trace sheets and IC comparisons as review items (the owner 2026-11-26: each trace and each IC comparison is
    a numbered gate P item). Listed only while trace/trace.json describes the nets being frozen."""
    p = os.path.join(BC.PRJ, "trace", "trace.json")
    if not os.path.exists(p):
        return ["Trace sheets: MISSING (pcb.py <board> trace; the schematic is traced net group by net group before approval)"]
    t = json.load(open(p, encoding="utf-8"))
    import trace_sheets
    if t.get("nets_sha") != trace_sheets.nets_sha({n: x["pins"] for n, x in parts["nets"].items()}):
        return ["Trace sheets: STALE (trace/trace.json is of another schematic: run pcb.py <board> trace, then gate-p)"]
    where = "trace/TRACE_SHEETS.html"
    out = []
    for it in t["items"]:
        look = f" LOOK AT: {'; '.join(it['flags'])}." if it["flags"] else ""
        pages = f", pages {', '.join(x or 'root' for x in it['pages'])}" if it.get("pages") else ""
        out.append(f"Trace {it['id']}, {it['title']}" + (f" ({len(it['nets'])} net(s){pages})" if it["nets"] else "")
                   + f": {it['ask']}.{look}" + (f" Lit on {where}" if it["nets"] else ""))
    for f in t.get("flags", []):
        out.append(f"Trace, look at: {f}")
    ics = t.get("ics", {})
    for ic in ics.get("ics", []):
        n = {k: sum(1 for r in ic["rows"] if r["status"] == k) for k in ("same", "differs", "look", "read")}
        figs = "; ".join(f"{f['name']}, page {f['page']}" for f in ic.get("figures", []))
        out.append(f"Datasheet check {ic['id']}, {ic['ref']} {ic['value']} against {ic['doc'] or 'NO COMPARISON WRITTEN'}"
                   + (f" ({figs})" if figs else "") + f": {n['same']} row(s) as the datasheet, {n['differs']} differ with a reason, "
                   f"{n['read']} to compare by eye, {n['look']} to look at"
                   + (f". LOOK AT: {'; '.join(ic['flags'])}" if ic["flags"] else "") + f". Side by side on {where}")
    if ics.get("skipped"):
        out.append("ICs left out of the datasheet check, with the reason: " + "; ".join(f"{r} ({why})" for r, why in ics["skipped"]))
    return out


def _sheet_p():
    d = json.load(open(frozen("P"), encoding="utf-8"))
    notes, tests = _by_ref(BC.get("PART_NOTES")), _by_ref(BC.get("PART_TESTS"))
    groups = {}
    for r, c in d["components"].items():
        if re.match(r"^(R|C|FB|TP)\d", r) and r not in notes:
            continue
        key = (c["value"], c["footprint"], c["mpn"], c["lcsc"])
        groups.setdefault(key, []).append(r)
    out = []
    nat = lambda r: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", r)]  # noqa: E731
    for key, refs in sorted(groups.items(), key=lambda kv: nat(sorted(kv[1], key=nat)[0])):
        refs = sorted(refs, key=nat)
        v, fp, mpn, lcsc = key
        r0 = refs[0]
        out.append(f"{' '.join(refs)}: {v}, {fp.split(':')[-1]}, MPN {mpn or '-'}, LCSC {lcsc or '-'}, "
                   f"{_assembly(r0)}. Why: {notes.get(r0, '(PART_NOTES)')}. Test: {tests.get(r0, '(PART_TESTS)')}")
    passive = [r for r in d["components"] if re.match(r"^(R|C|FB)\d", r) and r not in notes]
    if passive:
        out.append(f"Passives: {sum(1 for r in passive if r[0] == 'R')} resistors, "
                   f"{sum(1 for r in passive if r[0] == 'C')} capacitors, {sum(1 for r in passive if r.startswith('FB'))} "
                   f"ferrites: values in gateP/BOM_{ME.name}.csv")
    rails = _by_ref(BC.get("RAILS"))                          # a key may list several nets ("OUT1_GND, OUT2_GND")
    power = sorted(n for n, x in d["nets"].items() if x["cls"] in ("Power", "HighCurrent") or NN.bare(n) in rails)
    for n in power:
        r = rails.get(NN.bare(n))
        out.append(f"Rail {n} ({d['nets'][n]['cls']}, {len(d['nets'][n]['pins'])} pins): " +
                   (", ".join(f"{k} {v}" for k, v in r.items()) if isinstance(r, dict) else str(r) if r else
                    "(RAILS: source, worst-case V, worst-case A, protection)"))
    for s in BC.get("STRAPS", []) or []:
        out.append(f"Strap: {s}")
    for c in d["classes"]:
        out.append(f"Net class {c.get('name')}: clearance {c.get('clearance')} mm, track {c.get('track_width')} mm, "
                   f"via {c.get('via_diameter')} / {c.get('via_drill')} mm")
    sc = os.path.join(gdir("P"), "STOCK_CHECK.csv")
    if os.path.exists(sc):
        import csv
        rows = list(csv.DictReader(open(sc, encoding="utf-8")))
        bad = [r for r in rows if r.get("Result") != "OK"]
        col = next((k for k in (rows[0].keys() if rows else []) if k.startswith("Stock ")), "stock")
        out.append(f"Stock gate ({col}): {len(rows) - len(bad)} of {len(rows)} lines OK" +
                   ("; failing: " + "; ".join(f"{r.get('References')} {r.get('Result')}" for r in bad)[:400] if bad else ""))
    out += _trace_items(d)
    rv = os.path.join(gdir("P"), "SCHEMATIC_REVIEW.md")
    out.append("Independent schematic review: " + ("gateP/SCHEMATIC_REVIEW.md" if os.path.exists(rv) else
                                                   "MISSING (one reviewer, given the schematic PDF and BOM only)"))
    return out


def _sheet_f():
    d = json.load(open(frozen("F"), encoding="utf-8"))
    out = [f"Outline {d['size'][0]} x {d['size'][1]} mm; courtyards use {int(100 * (d['courtyard_use'].get('F') or 0))} % "
           f"of the top and {int(100 * (d['courtyard_use'].get('B') or 0))} % of the bottom"]
    for c in d["connectors"]:
        out.append(f"{c['ref']} ({c['value']}): {'top' if c['side'] == 'F' else 'bottom'} side, "
                   f"{dict(L='left', R='right', T='top', B='bottom')[c['edge']]} edge, {c['to_edge']} mm in")
    if d["holes"]:
        out.append("Mounting holes: " + ", ".join(f"{h['ref']} ({h['x']}, {h['y']})" for h in d["holes"]))
    for k in d["keepouts"]:
        out.append(f"Keep-out on {k['layers']}: {k['box']}")
    rb = os.path.join(gdir("F"), "route_budget.json")
    if os.path.exists(rb):
        r = json.load(open(rb, encoding="utf-8"))
        short = ", ".join(f"{x['ref']} {x['via_sites']}/{x['signal_pads']}" for x in r.get("fanout_short", [])[:12])
        out.append(f"Routing room: demand ratio p95 {r.get('ratio_p95')}, spread needed x{r.get('scale_needed')}; "
                   f"ICs short of fan-out room: {short or 'none'} (gateF/route_budget.png)")
    return out


def _sheet_r():
    t = open(frozen("R"), encoding="utf-8").read()
    tree = sexp.parse(t)
    tracks = [str(_field(c, "layer")) for c in tree[1:] if isinstance(c, list) and c and c[0] in ("segment", "arc")]
    vias = sum(1 for c in tree[1:] if isinstance(c, list) and c and c[0] == "via")
    out = []
    for lay in re.findall(r'\(\d+ "((?:F|B|In\d+)\.Cu)" (?:signal|power|mixed)', t):
        out.append(f"Layer {lay}: {tracks.count(lay)} track segment(s) (gateR/{ME.name}_layers.pdf)")
    out.append(f"Vias: {vias}")
    hr = os.path.join(ME.prj, "hand_routes.json")
    if os.path.exists(hr):
        j = json.load(open(hr, encoding="utf-8"))
        n = len(j.get("routes", j)) if isinstance(j, dict) else len(j) if isinstance(j, list) else 0  # list since capture
        out.append(f"{OWNER}'s hand-routed copper kept: {n} item(s) in hand_routes.json (keep, revert or fix each)")
    g = json.load(open(os.path.join(ME.prj, "route", "gates.json"), encoding="utf-8"))
    for k, v in g["gates"].items():
        out.append(f"Finish gate {k}: {'PASS' if v else 'FAIL'}")
    st = os.path.join(ME.prj, "route", "copper_style_all.json")
    if os.path.exists(st):
        s = json.load(open(st, encoding="utf-8"))
        out.append(f"Copper style, every track: {s.get('result')}")
    cons, hand = BC.get("FAB_CONSIGNED", []) or [], BC.get("FAB_HAND_FIT", {}) or {}
    out.append(f"Parts {OWNER} supplies or fits: consigned {', '.join(map(str, cons)) or 'none'}; hand-fit "
               f"{', '.join(f'{r} ({w})' for r, w in hand.items()) or 'none'}")
    return out


SHEETS = {"S": _sheet_s, "P": _sheet_p, "F": _sheet_f, "R": _sheet_r}


def write_sheet(g):
    """gate<X>/REVIEW_SHEET.md: numbered items the owner answers OK, change or question, then one typed line."""
    h, built = stamp(g)
    items = SHEETS[g]()
    items += [str(x) for x in (BC.get("SHEET_ITEMS", {}) or {}).get(g, [])]   # the board's own calls for the owner
    imp = os.path.join(BC.PRJ, "import", "gate_items.json")     # a board begun elsewhere: what was carried, checked
    if os.path.exists(imp):                                     # against their files (import_board.py check)
        items += [str(x) for x in json.load(open(imp, encoding="utf-8")).get(g, [])]
    ipc = os.path.join(gdir(g), f"IPC_REVIEW_{g}.json")         # ipc_review.py's items (docs/11-ipc-rules.md)
    if os.path.exists(ipc):
        items += [f"IPC {k}, {v} (gate{g}/IPC_REVIEW_{g}.md)" for k, v in json.load(open(ipc, encoding="utf-8")).items()]
    kind = "one tap" if g == "F" else "typed words"
    lines = [f"# {ME.name} gate {g} ({NAMES[g]}) review sheet", "",
             f"Approval hash `{h}`" + (f", built on gate {UNDER[g]} `{AP.short(built)}`" if built else "") + ".", "",
             f"Answer each item OK, change or question (by number), then approve in {kind}:", "",
             f"    {ME.name} gate {g} approved {(h or '')[:8]}, items 1 to {len(items)} OK", "",
             "| # | Item | Answer |", "| --- | --- | --- |"]
    lines += [f"| {i} | {_md_cell(x)} | |" for i, x in enumerate(items, 1)]
    open(os.path.join(gdir(g), "REVIEW_SHEET.md"), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
    return len(items)


# ================================================================================================================ main
def _gate(arg):
    g = (arg or "").upper()
    if g not in NAMES:
        raise SystemExit(f"gate must be one of S, P, F, R (got {arg!r})")
    return g


if __name__ == "__main__":
    m = sys.argv[1] if len(sys.argv) > 1 else ""
    if m == "freeze":
        freeze(_gate(sys.argv[2]))
    elif m == "approve":
        if len(sys.argv) < 5:
            raise SystemExit('usage: gates_spfr.py approve <S|P|F|R> <approval hash> "<words>"')
        approve(_gate(sys.argv[2]), sys.argv[3], " ".join(sys.argv[4:]))
    elif m == "check":
        print(f"gate {sys.argv[2].upper()} approved and current: {current(_gate(sys.argv[2]))}")
    elif m == "match":
        g = _gate(sys.argv[2])
        if g == "P":
            bad = match_parts(parts_data(os.path.join(ME.prj, f"{ME.name}.net"),
                                         os.path.join(ME.prj, f"{ME.name}.kicad_pro")))
        else:
            bad = match_floorplan(open(sys.argv[3] if len(sys.argv) > 3 else ME.live, encoding="utf-8").read())
        for b in bad:
            print("  " + b)
        print(f"gate {g} match: {'SAME as the approval' if not bad else str(len(bad)) + ' difference(s)'}")
        sys.exit(1 if bad else 0)
    elif m == "live-r":
        print(f"the board is the gate R approved copy {live_r()}")
    elif m == "before-a":
        before_a(sys.argv[2])
        print("gates " + "".join(g for g in "SPF" if enabled(g)) + ": approved, current, and the gate A copy matches")
    elif m == "sheet":
        print(f"{write_sheet(_gate(sys.argv[2]))} item(s) in gate{sys.argv[2].upper()}/REVIEW_SHEET.md")
    elif m == "hash":
        print(hash_of(_gate(sys.argv[2])))
    elif m == "enabled":
        print(gates())
    else:
        print(__doc__)
