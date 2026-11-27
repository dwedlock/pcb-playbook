"""Gate A / gate B approval locks for one board (from the field sensor rev A boards, lists 5-7; pipeline/engine).

An approval is identified by BOARD, OUTLINE and the APPROVAL HASH of the frozen copy it approves, never as "the last
'A' entry" (the 2026-10-09 entries belong to the superseded 90 x 76 board). List 7 item 5: the approval hash is the
canonical hash (canon.py: every uuid/tstamp removed, footprints in Role order, plus the frozen .kicad_pro/.kicad_dru),
so a gate A rerun on an unchanged placement gives the same hash; the raw file SHA-256 is kept in the record as well.
Gate A covers the board's whole set (list 7 item 4): the board itself plus the boards its board.py GATE_A_SET names
(folders relative to it, e.g. a core board and its I/O board); one approve command quotes every board's hash, this
board's first. The board's name, outline and rev come from its board.py (board_cfg).

    python approvals.py freeze               the gate-a stage (PCB_PROJECT picks the board): copy the
                                             live board (+ .kicad_pro/.kicad_dru) to gateA/<board>_placement.*. Once
                                             gate A is approved: the live board must match the approved copy (canonical,
                                             copper ignored) and the frozen copy is kept, not rewritten; any difference
                                             is refused unless REOPEN_GATE_A=1 (then the frozen copy becomes the new
                                             candidate and gate B refuses until the owner re-approves)
    python approvals.py approve <hash> [<hash of each GATE_A_SET board>] "<words>"
                                             record the owner's gate A approval of the set's frozen copies (each hash must be
                                             the copy's approval hash; refuses another hash, a short hash, empty words);
                                             marks older gate A entries and every approved gate B entry superseded;
                                             adds one docs/DECISIONS.md row
    python approvals.py check                exit 0 only if the frozen copy is the approved one AND the live board is the
                                             same placement (canonical, tracks/vias/copper zones ignored) with the same
                                             rules (power_stage.py, gate B and routing use it)
    python approvals.py rules <pcb>          copy the approved .kicad_pro/.kicad_dru beside <pcb> (gate B DRC)
                     [--codes-from-design]   (the route end) part-number fields that are what design.py names now
                                             (the part-numbers stage's order codes) do not count as a placement change
    python approvals.py hash [<pcb> ...]     print approval and raw hashes (default: this board's frozen copy)
    python approvals.py freeze-b             the gate-b stage: copy the gate B board to gateB/<name>_power.* (refused
                                             once gate B is approved and the copy changed; REOPEN_GATE_B=1)
    python approvals.py approve-b <hash> "<words>"
                                             record the owner's gate B approval of the frozen gate B copy, with the gate A
                                             approval hash it was built on
    python approvals.py check-b              exit 0 only if gate A is approved (check) and the frozen gate B copy is the
                                             approved one, built on the CURRENT gate A approval (the route stage)
2026-11-03 (the owner's pick of gates S, P, A, B, R plus floorplan; engine/gates_spfr.py): on a board whose board.py
GATES holds S, P or F, approve also needs those gates approved and current and the gate A copy to carry the approved
parts and floorplan; with GATE_B_TRIAL (default on with gate R), approve-b needs gateB/trial_route.json for the copy.

List 9: approve-b and check-b also require the frozen gate B copy's gate_a stamp (its .sha256) to be the current gate A
approval hash, and freeze-b, approve-b and check-b compare the gate B board with the approved gate A copy (canonical,
copper ignored), so a hand-run step cannot approve an edited placement. approve and approve-b refuse placeholder words
('<your words>'). A re-approval of gate A says plainly that the gate B approval is superseded. check and check-b note a
frozen .kicad_pro that KiCad rewrote (meta.filename only; the hash ignores it) and name the git command that restores it.
PCB_PROJECT picks the board (pipeline/pcb.py sets it).
List 10 item 8: freeze-b refuses unless every gate B check passed on that exact board (gate_b_record.py: summary, power
gate, layer rules, escape check or VE region, dangling copper, each output carrying the board's approval hash) and
writes gateB/gate_b_record.json; approve-b and check-b verify the checks again on the frozen copy and the record.
List 11 item 5: a gate A copy re-opened for part numbers only (REOPEN_GATE_A=1 run_gate_a*.sh) is PENDING: not
approved. GATE_A_PENDING=<its approval hash> lets check (and so power_stage, gate B and freeze-b) accept it when the
frozen copy has that hash and differs from the approved copy in part-number fields only (canon.field_diff: MPN, LCSC,
Value, FT*) or in stencil openings only (IPC check 3's paste fixes, 2026-11-03); freeze-b and the gate B record stamp that hash. approve-b and check-b never take GATE_A_PENDING: the stamp
must be the APPROVED gate A hash, so one message from the owner approves both in order: approve (gate A, the pending hash),
then approve-b. The gate B stage stops at the start once gate B is approved (approvals.py b-approved), unless
REOPEN_GATE_B=1.
"""
import datetime
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:                     # run.py puts the board's own design/placement first
    sys.path.append(HERE)
import canon                                 # noqa: E402
import board_cfg as BC                       # noqa: E402  the board being built (board_cfg.py)

PRJ = BC.PRJ


class Board:
    """One board folder: its name, outline and rev from its board.py, its approval record and frozen copies."""

    def __init__(self, prj):
        self.cfg = BC.load(prj)
        self.prj = self.cfg.prj
        self.name = BC.NAME if os.path.normcase(self.prj) == os.path.normcase(BC.PRJ) else self.cfg.name
        self.outline = self.cfg.outline
        self.root = self.cfg.root()             # the repository it lives in: records name files relative to it
        self.appr = os.path.join(self.prj, "APPROVALS.json")
        self.live = os.path.join(self.prj, self.name + ".kicad_pcb")
        self.frozen = os.path.join(self.prj, "gateA", self.name + "_placement.kicad_pcb")
        self.frozen_b = os.path.join(self.prj, "gateB", self.name + "_power.kicad_pcb")

    def rel(self, path):
        return os.path.relpath(path, self.root).replace(os.sep, "/")


ME = Board(PRJ)
BOARD = ME.name
ROOT = ME.root
OWNER = BC.get("OWNER", "the owner")
APPR, FROZEN, FROZEN_B, OUTLINE = ME.appr, ME.frozen, ME.frozen_b, ME.outline
DECISIONS = BC.path(BC.get("DECISIONS_FILE")) if BC.get("DECISIONS_FILE") else os.path.join(ROOT, "docs", "DECISIONS.md")


def gate_a_set():
    """This board, then each board of its board.py GATE_A_SET (folders relative to it): approved together."""
    return [ME] + [Board(BC.path(p)) for p in BC.get("GATE_A_SET", [])]


def short(h):
    return (h or "?")[:12]


def sha(path):                                # raw file SHA-256 (kept in the records)
    return canon.raw_sha(path)


def ahash(pcb):
    """Approval (canonical) hash of a board and the .kicad_pro/.kicad_dru beside it."""
    return canon.approval_hash(pcb)


def load(bd=ME):
    if not os.path.exists(bd.appr):
        return {"board": bd.name, "rev": bd.cfg.rev, "approvals": []}
    return json.load(open(bd.appr, encoding="utf-8"))


def save(j, bd=ME):
    open(bd.appr, "w", encoding="utf-8", newline="\n").write(json.dumps(j, indent=1) + "\n")


def _entries(bd, gate, key):
    return [a for a in load(bd).get("approvals", [])
            if a.get("board") == bd.name and a.get("outline") == bd.outline and str(a.get("gate", "")) == gate
            and a.get("status") == "approved" and a.get(key)]


def entry(bd=ME):
    """The approved gate A entry (canonical approval hash) for this board and outline, or None."""
    e = _entries(bd, "A", "approval_sha256")
    return e[-1] if e else None


def entry_b(bd=ME):
    """The approved gate B entry for this board, built on the CURRENT gate A approval, or None."""
    a = entry(bd)
    for e in reversed(_entries(bd, "B", "approval_sha256")):
        if a is not None and e.get("gate_a_sha256") == a["approval_sha256"]:
            return e
    return None


# ------------------------------------------------------------------------------------------------ git
def _git(*args):
    r = subprocess.run(["git", "-C", ROOT, *args], capture_output=True)       # one repository per set
    return r.stdout if r.returncode == 0 else None


def git_text(rev, rel):
    out = _git("show", f"{rev}:{rel}")
    return None if out is None else out.decode("utf-8")


def git_rules(rev, pcb_rel):
    """(canonical pro, dru) of a frozen copy's rules in a commit, or None."""
    base = os.path.splitext(pcb_rel)[0]
    pro, dru = git_text(rev, base + ".kicad_pro"), git_text(rev, base + ".kicad_dru")
    if pro is None or dru is None:
        return None
    return (canon.pro_canonical(pro, pcb_rel), dru.replace("\r\n", "\n"))     # meta.filename as canon (list 9 6b)


def find_commit(bd, want, path=None, depth=40):
    """Newest commit (of the last `depth` touching the frozen copy or its rules) whose frozen copy has approval hash
    `want`. The rules files count: a rules-only re-freeze (cs_probe's via sizes) changes only the .kicad_pro."""
    rel = bd.rel(path or bd.frozen)
    base = os.path.splitext(rel)[0]
    revs = _git("log", f"-{depth}", "--format=%H", "--", rel, base + ".kicad_pro", base + ".kicad_dru")
    for rev in (revs or b"").decode().split():
        t, r = git_text(rev, rel), git_rules(rev, rel)
        if t is not None and r is not None and canon.approval_hash(None, text=t, rules=r) == want:
            return rev
    return None


def approved_text(bd=ME):
    """(label, text, rules) of the APPROVED gate A copy: from its approval commit in git (list 7 item 9: REOPEN_GATE_A
    rewrites the file on disk, the approved copy stays in git), else the file on disk if it still is the approved one."""
    e = entry(bd)
    if e is None:
        return None
    rel = bd.rel(bd.frozen)
    rev = e.get("commit") or find_commit(bd, e["approval_sha256"])
    # the path the approval recorded comes second: a board folder renamed after its approval (demo5v rev B was approved
    # in examples/demo5v_revB and took rev A's place later) has another board's copy at today's path in that commit
    for path in dict.fromkeys([rel, e.get("frozen") or rel]) if rev else ():
        t, r = git_text(rev, path), git_rules(rev, path)
        if t is not None and r is not None and canon.approval_hash(None, text=t, rules=r) == e["approval_sha256"]:
            return f"approved copy at {rev[:9]}", t, r
    if os.path.exists(bd.frozen) and ahash(bd.frozen) == e["approval_sha256"]:
        return "approved copy (on disk)", open(bd.frozen, encoding="utf-8").read(), canon.rules_text(bd.frozen)
    raise SystemExit(f"{bd.name}: the approved gate A copy {short(e['approval_sha256'])} is neither in git nor on disk")


# ------------------------------------------------------------------------------------------------ gate A
def pending_hash():
    """GATE_A_PENDING (list 11 item 5): the approval hash of a pending (part-number) gate A copy gate B may build on."""
    h = os.environ.get("GATE_A_PENDING", "").strip().lower()
    if h and (len(h) != 64 or any(c not in "0123456789abcdef" for c in h)):
        raise SystemExit("GATE_A_PENDING must be the full 64-character approval hash of the pending gate A copy")
    return h or None


def ref_text(bd=ME, strict=False):
    """(label, text, rules) of the gate A copy the live board must match: the approved one, or (GATE_A_PENDING, not
    strict) the pending frozen copy on disk."""
    if not strict and pending_hash():
        return "pending gate A copy (on disk)", open(bd.frozen, encoding="utf-8").read(), canon.rules_text(bd.frozen)
    return approved_text(bd)


def pending_check(bd, ph):
    """The frozen gate A copy is the pending one and differs from the approved copy in part-number fields only."""
    if not os.path.exists(bd.frozen) or ahash(bd.frozen) != ph:
        raise SystemExit(f"{bd.name}: GATE_A_PENDING is {short(ph)}, the frozen gate A copy is "
                         f"{short(ahash(bd.frozen)) if os.path.exists(bd.frozen) else 'missing'}")
    _, t, r = approved_text(bd)
    fields, other = canon.field_diff(t, open(bd.frozen, encoding="utf-8").read())
    bad = canon.part_fields_only(fields, other)
    if r != canon.rules_text(bd.frozen):
        bad.append(".kicad_pro or .kicad_dru differs from the approved one")
    if bad:
        raise SystemExit(f"{bd.name}: the pending gate A copy {short(ph)} differs from the approved one in more than "
                         f"part-number fields:\n  " + "\n  ".join(bad[:12]))
    return fields


def design_codes_text(text, ref_text):
    """`text` (a board) with each part-number field (Value, MPN, LCSC) that differs from `ref_text` and is what the
    board's design.py names for that part now put back to the reference's value (taken out where the reference has
    none): the part-numbers stage's order codes (the owner's card 2026-10-19 "At fab time": a part number that keeps the
    footprint and pins re-opens no gate). (text, ['REF field old -> new'])."""
    import sexp
    from design import PARTS, ROLE

    def props(fp):
        return {c[1]: c for c in fp if isinstance(c, list) and len(c) > 2 and c[0] == "property"}
    ref = {}
    for c in sexp.parse(ref_text)[1:]:
        if isinstance(c, list) and c and c[0] == "footprint":
            ref[canon._fp_key(c)] = {k: v[2] for k, v in props(c).items()}
    tree = sexp.parse(text)
    taken = []
    for c in tree[1:]:
        if not (isinstance(c, list) and c and c[0] == "footprint"):
            continue
        pr, old = props(c), ref.get(canon._fp_key(c))
        part = PARTS.get(ROLE.get(pr["Role"][2])) if "Role" in pr else None
        if not part or old is None:
            continue
        for f in ("Value", "MPN", "LCSC"):
            want = part.get(f.lower(), "")
            if f in pr and pr[f][2] != old.get(f) and want and pr[f][2] == want:
                ref_d = pr["Reference"][2] if "Reference" in pr else "?"
                taken.append(f"{ref_d} {f} {old.get(f) or '-'} -> {want}")
                if f in old:
                    pr[f][2] = old[f]
                else:
                    c.remove(pr[f])
    return (sexp.dump(tree) + "\n" if taken else text), taken


def live_diff(bd=ME, live=None, strict=False, codes=False):
    """Differences between the live board (or `live`) and the gate A copy it must match (approved, or pending when
    GATE_A_PENDING is set and not strict), copper ignored. [] = same. codes: part-number fields that are what
    design.py names now are not differences (design_codes_text; the route end of a resumed route)."""
    _, t, r = ref_text(bd, strict)
    live = live or bd.live
    lr = canon.rules_text(live) if (os.path.exists(os.path.splitext(live)[0] + ".kicad_pro")
                                   and os.path.exists(os.path.splitext(live)[0] + ".kicad_dru")) else None
    vs_mark = "\n# voltage spacing (voltage_spacing.py"
    if r is not None and lr is not None and vs_mark in lr[1]:
        # The owner's voltage spacing block (voltage_spacing.install) appended to an installed copy is not a gate A
        # rules change either: compare what is above it
        base = (lr[0], lr[1].split(vs_mark)[0].rstrip() + "\n")
        if base[1] == r[1].rstrip() + "\n" and base[0] in (r[0], via_ruled(r, bd.cfg)[0]):
            r = lr
    if r is not None and lr is not None and lr != r and lr == via_ruled(r, bd.cfg):
        # The owner's signal-via rule (via_rule) on a working or installed copy is not a gate A rules change, and only
        # exactly what via_rule writes is accepted (the owner 2026-10-25, decision card "Fix the check": cs_probe gate A
        # 88633510 froze its FinePitch class at a 0.45 mm via, power_stage installs the rule's 0.35 mm)
        r = lr
    text = open(live, encoding="utf-8").read()
    if codes:
        text, taken = design_codes_text(text, t)
        if taken:
            print(f"{bd.name}: {len(taken)} part-number field(s) as design.py names them now (the part-numbers stage's "
                  f"order codes; they re-open no gate): " + "; ".join(taken))
    return canon.compare(t, text, r, lr)


def check(bd=ME, live=True, strict=False, codes=False):
    """Gate A approved for this board: the frozen copy on disk is the approved one (approval hash), and the live board
    is the same placement with the same rules (canonical, tracks/vias/copper zones ignored). Returns the hash. With
    GATE_A_PENDING set (and not strict): the frozen copy is that pending copy, part-number fields apart the approved
    placement, and the live board matches it; returns the pending hash."""
    e = entry(bd)
    if e is None:
        raise SystemExit(f"no approved gate A entry for {bd.name} {bd.outline} in {bd.rel(bd.appr)}")
    ph = None if strict else pending_hash()
    if ph and ph == e["approval_sha256"]:
        ph = None                        # list 12 item 24: the pending copy has been approved: plain check below
    if ph:
        pending_check(bd, ph)
        if live and os.path.exists(bd.live):
            d = live_diff(bd)
            if d:
                raise SystemExit(f"{bd.name}: the live board differs from the pending gate A copy {short(ph)} "
                                 f"(copper ignored):\n  " + "\n  ".join(d))
        print(f"{bd.name}: gate A PENDING {short(ph)} (part numbers re-opened; approved {short(e['approval_sha256'])}): "
              f"gate B may build on it, approve-b waits for its approval")
        return ph
    if not os.path.exists(bd.frozen):
        raise SystemExit(f"approved gate A copy missing: {bd.rel(bd.frozen)} (restore it from git)")
    try:
        h = ahash(bd.frozen)
    except SystemExit as x:
        raise SystemExit(f"frozen gate A copy: {x}")
    if h != e["approval_sha256"]:
        raise SystemExit(f"{bd.name}: the frozen copy is {short(h)}, not the approved {short(e['approval_sha256'])} "
                         f"(gate A re-opened or changed): re-approve, or restore it from git")
    if live and os.path.exists(bd.live):
        d = live_diff(bd, codes=codes)
        if d:
            raise SystemExit(f"{bd.name}: the live board differs from the approved gate A copy "
                             f"{short(h)} (copper ignored):\n  " + "\n  ".join(d))
    _meta_note(bd, bd.frozen, e.get("commit"))
    return h


def _meta_note(bd, frozen, rev):
    """List 9 item 6b: a KiCad open rewrites the frozen .kicad_pro's meta.filename. The approval hash ignores it; say so
    and name the restore command, so git status in the gate folder can be made clean again."""
    pro = frozen.replace(".kicad_pcb", ".kicad_pro")
    old = git_text(rev or "HEAD", bd.rel(pro)) if os.path.exists(pro) else None
    if old is not None and canon.pro_meta_only(old, open(pro, encoding="utf-8").read()):
        print(f"note: {bd.rel(pro)} differs from git only in meta.filename (KiCad rewrites it when the copy is opened; "
              f"the approval hash ignores it). Restore it with: git checkout -- {bd.rel(pro)}")


def _gate_a_stamp(frozen_b):
    """The gate A approval hash a frozen gate B copy was built on (freeze-b writes it into the .sha256), or None."""
    f = frozen_b.replace(".kicad_pcb", ".sha256")
    if not os.path.exists(f):
        return None
    for ln in open(f, encoding="utf-8"):
        k = ln.split()
        if len(k) == 2 and k[0] == "gate_a":
            return k[1]
    return None


def _placement_same(bd, pcb, what, strict=False):
    """List 9 item 3: refuse unless `pcb` is the approved gate A placement (canonical, copper ignored, same rules); with
    GATE_A_PENDING (not strict), the pending copy."""
    d = live_diff(bd, pcb, strict)
    if d:
        raise SystemExit(f"{bd.name}: {what} is not the approved gate A placement (copper ignored):\n  " + "\n  ".join(d))


POWER_CLASSES = ("Power", "HighCurrent", "SwitchNode")


def via_rule(pro_path, cfg=None):
    """board.py SIGNAL_VIA (diameter, drill) mm and MIN_HOLE_CLEARANCE mm, the owner's routing-stage via rule, written
    into a .kicad_pro after the gate rules: every class but the power ones (POWER_CLASSES) takes the signal via, the
    board minimum via diameter drops to it, and the hole clearance becomes MIN_HOLE_CLEARANCE (the owner 2026-10-17: signal
    vias 0.35/0.2 mm, JLC charges the fine-hole tier below 0.3 mm anyway; JLC asks 0.20 mm from a via hole to copper,
    docs/02 s6g). The frozen gate copies keep their own rules; this lands on the working and installed copies only.
    Returns a line saying what changed, or '' when the board sets no SIGNAL_VIA."""
    j = json.load(open(pro_path, encoding="utf-8"))
    done = _apply_via_rule(j, cfg or BC)
    if done:
        open(pro_path, "w", encoding="utf-8", newline="\n").write(json.dumps(j, indent=2))
    return done


def _apply_via_rule(j, cfg):
    """via_rule on a parsed .kicad_pro, changed in place; returns what changed, or '' when the board sets no SIGNAL_VIA."""
    sv = cfg.get("SIGNAL_VIA")
    if not sv:
        return ""
    d, h = float(sv[0]), float(sv[1])
    r = j["board"]["design_settings"]["rules"]
    r["min_via_diameter"] = min(r.get("min_via_diameter", d), d)
    if cfg.get("MIN_HOLE_CLEARANCE") is not None:
        r["min_hole_clearance"] = float(cfg.get("MIN_HOLE_CLEARANCE"))
    n = 0
    for c in j["net_settings"]["classes"]:
        if c["name"] not in POWER_CLASSES:
            c["via_diameter"], c["via_drill"] = d, h
            n += 1
    return (f"signal via {d}/{h} mm on {n} class(es), min via {r['min_via_diameter']} mm, hole clearance "
            f"{r.get('min_hole_clearance')} mm")


def via_ruled(rules, cfg=None):
    """(canonical .kicad_pro, .kicad_dru) as canon.rules_text gives them, with via_rule applied to the .kicad_pro."""
    j = json.loads(rules[0])
    if not _apply_via_rule(j, cfg or BC):
        return rules
    return json.dumps(j, sort_keys=True, separators=(",", ":")), rules[1]


def install_rules(dst_pcb, bd=ME, frozen=True, codes=False):
    """Copy the approved frozen .kicad_pro/.kicad_dru beside `dst_pcb`, so kicad-cli DRC on it uses the gate A rules
    (plus the owner's later signal-via rule, via_rule()). frozen=False (gate A's link trial, a scratch copy of a
    placement not yet approved): the live .kicad_pro/.kicad_dru already copied beside it get the same additions."""
    base = os.path.splitext(dst_pcb)[0]
    if frozen:
        check(bd, codes=codes)
        for ext in ("kicad_pro", "kicad_dru"):
            shutil.copyfile(bd.frozen.replace(".kicad_pcb", "." + ext), f"{base}.{ext}")
    v = via_rule(f"{base}.kicad_pro", bd.cfg)
    vs = ""
    if bd.cfg.get("NET_VOLTAGE") and os.environ.get("VSPACE_RULES", "1") != "0":
        # The owner's voltage spacing (the owner 2026-11-03), on top of the gate A rules like the via rule: the pours,
        # gate B's DRC and routing's DRC keep each high-voltage net's gap (voltage_spacing.py)
        import voltage_spacing
        vs = voltage_spacing.install(dst_pcb)
    print("gate A rules installed beside", os.path.basename(dst_pcb) + (f"; {v}" if v else "") + (f"; {vs}" if vs else ""))


def _write_frozen(src_pcb, frozen, extra=""):
    os.makedirs(os.path.dirname(frozen), exist_ok=True)
    for ext in ("kicad_pcb", "kicad_pro", "kicad_dru"):
        src = os.path.splitext(src_pcb)[0] + "." + ext
        if not os.path.exists(src):
            raise SystemExit(f"cannot freeze: {os.path.basename(src)} is missing")
        shutil.copyfile(src, frozen.replace(".kicad_pcb", "." + ext))
    h, raw = ahash(frozen), sha(frozen)
    open(frozen.replace(".kicad_pcb", ".sha256"), "w", newline="\n").write(
        f"approval {h}\nfile     {raw}\n{extra}")
    return h, raw


def freeze(bd=ME):
    e = entry(bd)
    h_live = ahash(bd.live)
    if e is None:
        h, raw = _write_frozen(bd.live, bd.frozen)
        print(f"frozen gate A copy written ({bd.name}): approval hash {h} (file {short(raw)})")
        return h
    if h_live == e["approval_sha256"]:
        if not os.path.exists(bd.frozen) or ahash(bd.frozen) != e["approval_sha256"]:
            # back to the approved placement after a re-open: the frozen copy is the approved placement again
            _write_frozen(bd.live, bd.frozen)
            print(f"{bd.name}: the live board is the approved placement ({short(h_live)}) again: frozen copy rewritten "
                  f"(same approval hash; the approved file itself is in git at {(e.get('commit') or '?')[:9]})")
            return h_live
        print(f"{bd.name}: the live board is the approved gate A placement ({short(h_live)}): frozen copy kept")
        return h_live
    d = live_diff(bd)
    if os.environ.get("REOPEN_GATE_A") != "1":
        if not live_diff(bd, codes=True):
            # the approved placement with the order codes design.py names now (the part-numbers stage's merge: the owner's
            # card 2026-10-19 "At fab time", a part number that keeps the footprint and pins re-opens no gate)
            print(f"{bd.name}: the live board is the approved gate A placement ({short(e['approval_sha256'])}) with "
                  f"today's order codes from design.py: frozen copy kept")
            return e["approval_sha256"]
        raise SystemExit(f"{bd.name}: the placement differs from the APPROVED gate A copy {short(e['approval_sha256'])} "
                         f"(now {short(h_live)}), refusing:\n  " + "\n  ".join(d or ["(rules or copper only)"]) +
                         f"\nSTOP: tell {OWNER} what changed and wait for their word; only then REOPEN_GATE_A=1 re-opens gate A (gate B then "
                         f"refuses until {OWNER} re-approves; pipeline/README.md, Re-opening a gate)")
    h, raw = _write_frozen(bd.live, bd.frozen)
    print(f"{bd.name}: GATE A RE-OPENED: frozen copy is now {short(h)}, not the approved {short(e['approval_sha256'])} "
          f"(kept in git at {(e.get('commit') or '?')[:9]}); gate B refuses until {OWNER} re-approves")
    return h


def _cell(s):
    """the owner's words as one markdown table cell: '|' escaped, line breaks folded."""
    return " ".join(str(s).replace("|", "\\|").split())


def _decision_row(text):
    """Append a row to the docs/DECISIONS.md table (CLAUDE.md: approvals are recorded in docs/)."""
    if not os.path.exists(DECISIONS):
        print(f"WARNING: {os.path.relpath(DECISIONS, ROOT)} not found (board.DECISIONS_FILE names another decisions log); "
              "approval recorded in APPROVALS.json only")
        return
    t = open(DECISIONS, encoding="utf-8").read().rstrip("\n")
    open(DECISIONS, "w", encoding="utf-8", newline="\n").write(t + "\n" + text + "\n")


def _quoted(q, what):
    q = (q or "").strip().lower()
    if len(q) != 64 or any(c not in "0123456789abcdef" for c in q):
        raise SystemExit(f"approval refused: give the full 64-character approval hash for {what}")
    return q


def _verify_frozen(bd, quoted, frozen=None):
    frozen = frozen or bd.frozen
    if not os.path.exists(frozen):
        raise SystemExit(f"approval refused: {bd.rel(frozen)} is missing")
    for ext in ("kicad_pro", "kicad_dru"):
        f = frozen.replace(".kicad_pcb", "." + ext)
        if not os.path.exists(f):
            raise SystemExit(f"approval refused: {bd.rel(f)} is missing (the rules are approved with the placement)")
    h = ahash(frozen)
    if h != quoted:
        raise SystemExit(f"approval refused for {bd.name}: the frozen copy is {short(h)}, not the quoted {short(quoted)} "
                         f"(it changed after the review: re-review the current copy)")
    return h


PLACEHOLDERS = {"your words", "words", "approved words", "the owner's words", "..."}


def _words(words):
    """The owner's words, or refuse: empty, or a placeholder left from a usage line or review sheet (list 9 item 5)."""
    w = (words or "").strip()
    if not w:
        raise SystemExit(f"approval refused: {OWNER}'s words are empty")
    if (w.startswith("<") and w.endswith(">")) or w.strip("<>\"' ").lower() in PLACEHOLDERS:
        raise SystemExit(f"approval refused: '{w}' is a placeholder, not {OWNER}'s words")
    return w


def approve(hashes, words):
    """Gate A for the set: every board's frozen copy (this board first, then GATE_A_SET), each by its approval hash."""
    words = _words(words)
    bset = gate_a_set()
    if len(hashes) != len(bset):
        raise SystemExit(f"approval refused: quote {len(bset)} approval hash(es), one per board of the set "
                         f"({', '.join(b.name for b in bset)}), in that order")
    boards = [(bd, _quoted(h, bd.name)) for bd, h in zip(bset, hashes)]
    recs = []
    for bd, q in boards:                     # verify everything before writing anything
        h = _verify_frozen(bd, q)
        if bd is ME and any(g in str(BC.get("GATES", "AB")).upper() for g in "SPF"):
            import gates_spfr                # the owner's pick 2026-11-03: gate A stands on approved S, P, F
            gates_spfr.before_a(bd.frozen)
        rev = find_commit(bd, h)
        if rev is None:
            raise SystemExit(f"approval refused: no commit holds the {bd.name} frozen copy {short(h)}: commit and push "
                             f"the reviewed copy first")
        old = entry(bd)
        if old is not None and old.get("approval_sha256") == h:
            # list 14: a board whose frozen copy is the approved one is left as it is (no second entry, and its gate B
            # approval stands): approving cs_io's 4-layer gate A must not supersede cs_core's gate B
            print(f"{bd.name}: gate A {short(h)} is already approved and unchanged: left as it is")
            continue
        recs.append((bd, h, rev))
    if not recs:
        raise SystemExit("approval refused: every board's frozen copy is already approved; nothing to record")
    today = datetime.date.today().isoformat()
    superseded, parts = [], set()
    for bd, h, rev in recs:                  # list 12 item 24: what this approval supersedes, and whether it is a
        old = entry(bd)                       # part-number re-approval (only MPN / LCSC / Value fields differ)
        if old is not None and old.get("approval_sha256") != h:
            superseded.append(short(old["approval_sha256"]))
            try:
                _, t, _ = approved_text(bd)
                fields, other = canon.field_diff(t, open(bd.frozen, encoding="utf-8").read())
                if not canon.part_fields_only(fields, other):
                    parts |= {(bd.name, k) for k, _, _, _ in fields}
                else:
                    parts.add(None)
            except SystemExit:
                parts.add(None)
    for bd, h, rev in recs:
        j = load(bd)
        for a in j.get("approvals", []):
            st = str(a.get("status", ""))
            if st.startswith("superseded"):
                continue
            g = str(a.get("gate", ""))
            if a.get("outline") != bd.outline and (g.startswith("A") or g in ("B-decisions", "stack-up option")):
                if g.startswith("A"):
                    a["status"] = f"superseded ({a.get('outline')} board)"
            elif g == "A" and st == "approved":
                a["status"] = f"superseded (re-approved {today})"
            elif g == "B" and st == "approved":                    # gate B is built on one gate A approval
                a["status"] = f"superseded (gate A re-approved {today})"
                print(f"{bd.name}: the gate B approval {short(a.get('approval_sha256'))} is SUPERSEDED by this gate A "
                      f"re-approval: gate B must be run again on the new placement and {OWNER} must approve it again")
        j.setdefault("approvals", []).append({
            "gate": "A", "board": bd.name, "outline": bd.outline, "date": today, "words": words, "status": "approved",
            "approval_sha256": h, "placement_sha256": sha(bd.frozen),
            "pro_sha256": sha(bd.frozen.replace(".kicad_pcb", ".kicad_pro")),
            "dru_sha256": sha(bd.frozen.replace(".kicad_pcb", ".kicad_dru")),
            "frozen": bd.rel(bd.frozen), "commit": rev})
        save(j, bd)
        print(f"gate A approval recorded for {bd.name}: {h} (commit {rev[:9]})")
    note = ""
    if superseded:
        what = (f"re-approval of {len(parts)} part number{'s' if len(parts) != 1 else ''}" if parts and None not in parts
                else "re-approval")
        note = f" ({what}; supersedes {' / '.join(superseded)})"
    what = ", ".join(f"{bd.name} ({bd.outline} mm) approval hash {h}" for bd, h, rev in recs)
    _decision_row(f"| {today} | Gate A approved for the rev {ME.cfg.rev} set: {what} (canonical hashes of the frozen "
                  f"gateA/*_placement copies at {recs[0][2][:9]}){note}. {OWNER}: \"{_cell(words)}\" | {OWNER} |")


# ------------------------------------------------------------------------------------------------ gate B
def _gate_b_checks(bd, pcb, verb):
    """List 10 item 8: every gate B check (gate_b_record.py: summary, power gate, layer rules, escape check or VE
    region, dangling copper) passed on this exact board, by its approval hash; refuse otherwise."""
    import gate_b_record as GBR
    rec = GBR.verify(bd.name, pcb, os.path.join(bd.prj, "gateB"))
    if not rec["ok"]:
        raise SystemExit(f"{verb} refused: the gate B checks did not all pass on {bd.rel(pcb)} "
                         f"({short(rec['approval_sha256'])}); run the gate-b stage to its end:\n" + GBR.show(rec))
    return rec


def _record_matches(bd, h, verb):
    """The written gate B record (freeze-b) is for the frozen copy's hash and says every check passed."""
    f = os.path.join(bd.prj, "gateB", "gate_b_record.json")
    j = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else None
    if not j or j.get("approval_sha256") != h or not j.get("ok") or j.get("board") != bd.name:
        raise SystemExit(f"{verb} refused: {bd.rel(f)} is missing or not a passing record for {short(h)} "
                         f"(freeze-b writes it after the checks pass)")
    return j


def freeze_b(bd=ME):
    a = check(bd, live=False)
    _placement_same(bd, bd.live, "the gate B board")              # list 9 item 3
    e = entry_b(bd)
    h_live = canon.approval_hash(bd.live)
    if e is not None and os.environ.get("REOPEN_GATE_B") != "1":
        if not os.path.exists(bd.frozen_b) or canon.approval_hash(bd.frozen_b) != e["approval_sha256"]:
            raise SystemExit(f"gate B is approved ({short(e['approval_sha256'])}) but the frozen gate B copy is missing "
                             f"or changed: restore it from git. To change it, tell {OWNER} what changed and wait for their word; only then REOPEN_GATE_B=1")
        if h_live != e["approval_sha256"]:
            raise SystemExit(f"the gate B board differs from the APPROVED gate B copy ({short(h_live)} != "
                             f"{short(e['approval_sha256'])}): refusing. STOP: tell {OWNER} what changed and wait for their word; only then "
                             f"REOPEN_GATE_B=1 re-opens gate B (pipeline/README.md, Re-opening a gate)")
        print(f"frozen gate B copy is the approved one ({short(h_live)}): kept")
        return h_live
    rec = _gate_b_checks(bd, bd.live, "freeze-b")                 # list 10 item 8
    h, raw = _write_frozen(bd.live, bd.frozen_b, extra=f"gate_a   {a}\n")
    if h != rec["approval_sha256"]:
        raise SystemExit(f"freeze-b: the frozen copy {short(h)} is not the board the checks passed on "
                         f"({short(rec['approval_sha256'])})")
    import gate_b_record as GBR
    rec = dict(rec, gate_a_sha256=a, gate_a_pending=a != entry(bd)["approval_sha256"])     # list 11 item 5
    GBR.write(rec, os.path.join(bd.prj, "gateB"))
    print(GBR.show(rec))
    print(f"frozen gate B copy written: approval hash {h} (file {short(raw)}), built on gate A {short(a)}"
          + (f" (PENDING: approve-b refuses until {OWNER} approves that gate A copy)" if rec["gate_a_pending"] else ""))
    return h


def _b_built_on(bd, a, verb):
    """List 9 items 1 and 3: the frozen gate B copy must carry the CURRENT gate A approval hash as its gate_a stamp and
    be the approved gate A placement (copper ignored). Strict: a pending gate A stamp is refused (list 11 item 5)."""
    stamp = _gate_a_stamp(bd.frozen_b)
    if stamp != a:
        raise SystemExit(f"{verb} refused: the frozen gate B copy was built on gate A {short(stamp)}, the approved gate A "
                         f"is {short(a)}: approve that gate A copy first (approvals.py approve), or run gate B again")
    _placement_same(bd, bd.frozen_b, "the frozen gate B copy", strict=True)


def approve_b(quoted, words, bd=ME):
    a = check(bd, live=False, strict=True)
    words = _words(words)
    q = _quoted(quoted, "the gate B copy")
    h = _verify_frozen(bd, q, bd.frozen_b)
    _b_built_on(bd, a, "gate B approval")
    if BC.get("GATE_B_TRIAL", "R" in str(BC.get("GATES", "AB")).upper()):
        # the process review 2026-11-03: the gate B package carries a trial route of the copy the owner approves
        tr = os.path.join(bd.prj, "gateB", "trial_route.json")
        t = json.load(open(tr, encoding="utf-8")) if os.path.exists(tr) else {}
        if t.get("gate_b_copy") != h or t.get("open") is None:
            raise SystemExit(f"approval refused: no trial route of gate B copy {short(h)} (pcb.py <board> trial; "
                             f"gateB/trial_route.json)")
    rec = _gate_b_checks(bd, bd.frozen_b, "gate B approval")       # list 10 item 8: re-verified on the frozen copy
    _record_matches(bd, h, "gate B approval")
    rev = find_commit(bd, h, path=bd.frozen_b)          # list 12 item 24: as gate A entries do
    if rev is None:
        raise SystemExit(f"approval refused: no commit holds the {bd.name} frozen gate B copy {short(h)}: commit and push "
                         f"the reviewed copy first")
    today = datetime.date.today().isoformat()
    j = load(bd)
    for x in j.get("approvals", []):
        if str(x.get("status", "")).startswith("superseded"):
            continue
        if (x.get("gate") in ("B-decisions", "stack-up option") and x.get("outline") != bd.outline) or \
                (x.get("gate") == "B" and x.get("status") == "approved"):
            x["status"] = (f"superseded ({x.get('outline')} board)" if x.get("outline") != bd.outline
                           else f"superseded (re-approved {today})")
    j.setdefault("approvals", []).append({
        "gate": "B", "board": bd.name, "outline": bd.outline, "date": today, "words": words, "status": "approved",
        "approval_sha256": h, "power_sha256": sha(bd.frozen_b), "gate_a_sha256": a,
        "pro_sha256": sha(bd.frozen_b.replace(".kicad_pcb", ".kicad_pro")),
        "dru_sha256": sha(bd.frozen_b.replace(".kicad_pcb", ".kicad_dru")), "frozen": bd.rel(bd.frozen_b),
        "commit": rev, "checks": {n: c["ok"] for n, c in rec["checks"].items()},
        "check_details": {n: c["detail"] for n, c in rec["checks"].items()}})
    save(j, bd)
    # list 12 item 24: the gate B record now stands on an approved gate A
    rf = os.path.join(bd.prj, "gateB", "gate_b_record.json")
    if os.path.exists(rf):
        r = json.load(open(rf, encoding="utf-8"))
        r["gate_a_pending"] = False
        open(rf, "w", encoding="utf-8", newline="\n").write(json.dumps(r, indent=1) + "\n")
    _decision_row(f"| {today} | Gate B approved for {bd.name} ({bd.outline} mm): power copy `{bd.rel(bd.frozen_b)}` "
                  f"approval hash {h}, built on gate A {a}. {OWNER}: \"{_cell(words)}\" | {OWNER} |")
    print(f"gate B approval recorded: {h}")


def pending_b():
    """list 14: GATE_B_PENDING=<full hash> names a frozen gate B copy rebuilt after an approval and waiting for the owner's
    re-approval; the routing stage may start from it (check-b says PENDING). Never accepted by approve-b."""
    return os.environ.get("GATE_B_PENDING") or None


def check_b(bd=ME):
    a = check(bd, live=False, strict=True)
    stale = [x for x in _entries(bd, "B", "approval_sha256") if x.get("gate_a_sha256") != a]
    e = entry_b(bd)
    pend = pending_b()
    if pend and not (e and e["approval_sha256"] == pend):
        h = canon.approval_hash(bd.frozen_b) if os.path.exists(bd.frozen_b) else None
        if h != pend:
            raise SystemExit(f"GATE_B_PENDING={short(pend)} is not the frozen gate B copy ({short(h) if h else 'missing'})")
        _b_built_on(bd, a, "check-b")
        _gate_b_checks(bd, bd.frozen_b, "check-b")
        _record_matches(bd, h, "check-b")
        return h
    if e is None:
        if stale:
            raise SystemExit(f"gate B was approved on gate A {short(stale[-1].get('gate_a_sha256'))}, gate A is now "
                             f"{short(a)}: re-run gate B and re-approve it")
        raise SystemExit(f"no approved gate B entry for {bd.name} {bd.outline} (approvals.py approve-b)")
    if not os.path.exists(bd.frozen_b) or canon.approval_hash(bd.frozen_b) != e["approval_sha256"]:
        raise SystemExit(f"the frozen gate B copy is missing or not the approved one ({short(e['approval_sha256'])})")
    _b_built_on(bd, a, "check-b")
    _gate_b_checks(bd, bd.frozen_b, "check-b")                     # list 10 item 8
    _record_matches(bd, e["approval_sha256"], "check-b")
    _meta_note(bd, bd.frozen_b, None)
    return e["approval_sha256"]


if __name__ == "__main__":
    m = sys.argv[1] if len(sys.argv) > 1 else "check"
    if m == "freeze":
        freeze()
    elif m == "approve":
        n = len(gate_a_set())
        if len(sys.argv) < 3 + n:
            raise SystemExit(f'usage: approvals.py approve <approval hash> x {n} (this board, then GATE_A_SET) "<words>"')
        approve(sys.argv[2:2 + n], " ".join(sys.argv[2 + n:]))
    elif m == "rules":
        install_rules(sys.argv[2], codes="--codes-from-design" in sys.argv[3:])
    elif m == "via-rule":
        print("via rule:", via_rule(os.path.splitext(sys.argv[2])[0] + ".kicad_pro") or "none (no board.SIGNAL_VIA)")
    elif m == "hash":
        for p in sys.argv[2:] or [FROZEN]:
            print(f"{os.path.basename(p)}: approval {ahash(p)}  file {sha(p)}")
    elif m == "freeze-b":
        freeze_b()
    elif m == "approve-b":
        if len(sys.argv) < 4:
            raise SystemExit('usage: approvals.py approve-b <approval hash> "<words>"')
        approve_b(sys.argv[2], " ".join(sys.argv[3:]))
    elif m == "check-b":
        h = check_b()
        e = entry_b()
        print(("approved gate B power copy:" if e and e["approval_sha256"] == h else
               f"PENDING gate B power copy (GATE_B_PENDING; not approved, {OWNER}'s re-approval pending):"), h)
    elif m == "b-approved":                     # list 11 item 20: exit 0 when an approved gate B entry is current
        e = entry_b()
        print(f"gate B approved: {e['approval_sha256']}" if e else "gate B not approved")
        sys.exit(0 if e else 1)
    else:
        h = check()
        e = entry()
        pend = pending_hash() and not (e and e.get("approval_sha256") == pending_hash())
        print(("PENDING gate A placement (GATE_A_PENDING; not approved):" if pend else "approved gate A placement:"), h)
