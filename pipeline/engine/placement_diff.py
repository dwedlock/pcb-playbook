"""Placement diff: a board's footprints against a gate A reference copy (lists 5-7), for either board of the set
(PCB_PROJECT picks it: cs_core, or cs_io through hardware/io-consumer/scripts/run.py).

gen_pcb's footprint UUIDs change on every run, so boards cannot be compared byte for byte; this compares what gate A
approves instead, matched by ROLE (the footprint's 'Role' field; boards without it fall back to today's design.py
designators): footprint, position, rotation, side, value, LCSC, MPN and the net on every pad. Two footprints with one
Role fail the diff (list 7 item 9). The report names the reference (commit or file) and both boards' approval hashes
(canon.py) and raw file SHA-256s.

Reference copy:
  - gate A approved (approvals.py): the APPROVED copy, read from its approval commit in git (list 7 item 9: a
    REOPEN_GATE_A run rewrites the frozen file on disk; the approved copy stays in git)
  - not approved yet: the frozen copy in the last commit (git HEAD), not the file on disk (each run rewrites that)
  - --commit <rev>: that commit's frozen copy, or (a commit from before the board had one) the board file itself,
    e.g. f9c11f6, the copies the owner last saw; --against <file>: any copy

    python placement_diff.py [<board.kicad_pcb>] [--commit <rev> | --against <file>] [--out <txt>] [--codes-from-design]

--codes-from-design (the route stage's end check): a Value, LCSC or MPN field that differs from the reference but is
what the board's design.py names for that part now is the part-numbers stage's order-code merge (the owner's card
2026-10-19 "At fab time": it keeps the footprint and pins and re-opens no gate), listed and not counted. A route resumed
from a step (ROUTE_FROM) on a board the part-numbers stage already ran on carries those codes. Against an APPROVED
gate A copy (no --against / --commit) this is always on, so a gate A rerun after a part-numbers change still
reproduces the approved placement (CI's demo-gate-a job); before approval every field change is a difference.

Exit 0 before approval (information for the reviewer). After approval: exit 1 on any difference from the approved copy
unless REOPEN_GATE_A=1 (run_gate_a.sh, run_gate_b.sh and run_route.sh then stop).
"""
import argparse
import hashlib
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:                     # run.py (cs_io) puts its own design/placement first
    sys.path.append(HERE)
import approvals as AP                       # noqa: E402
import canon                                 # noqa: E402

PRJ = AP.PRJ
FROZEN_REL = AP.ME.rel(AP.ME.frozen)
LIVE_REL = AP.ME.rel(AP.ME.live)


def parts(text, what="board"):
    """{role: dict(ref, fp, x, y, rot, layer, value, lcsc, mpn, pads)} from a .kicad_pcb's text. Fails on a duplicate
    Role (two footprints would silently share one row)."""
    from design import ROLE
    inv = {v: k for k, v in ROLE.items()}
    out, dup = {}, []
    for m in re.finditer(r'\n\t\(footprint "([^"]+)"(.*?)\n\t\)', text, re.S):
        body = m.group(2)
        props = dict(re.findall(r'\n\t\t\(property "([^"]+)" "([^"]*)"', body))
        ref = props.get("Reference")
        at = re.search(r'\n\t\t\(at ([-\d.]+) ([-\d.]+)(?: ([-\d.]+))?\)', body)
        if not ref or not at or ref.startswith("FID"):
            continue
        lay = re.search(r'\n\t\t\(layer "([^"]+)"\)', body)
        pads = sorted((pm.group(1), (re.search(r'\(net (?:\d+ )?"([^"]*)"\)', pm.group(2)) or [None, ""])[1])
                      for pm in re.finditer(r'\n\t\t\(pad "([^"]*)"(.*?)\n\t\t\)', body, re.S))
        role = props.get("Role") or inv.get(ref, ref)
        if role in out:
            dup.append(f"{role} ({out[role]['ref']}, {ref})")
        out[role] = dict(ref=ref, fp=m.group(1), x=float(at.group(1)), y=float(at.group(2)),
                         rot=round(float(at.group(3) or 0) % 360, 1), layer=lay.group(1) if lay else "",
                         value=props.get("Value", ""), lcsc=props.get("LCSC", ""), mpn=props.get("MPN", ""),
                         pads=tuple(pads), role_field="Role" in props)
    if dup:
        raise SystemExit(f"placement diff: duplicate Role in the {what}: {dup[:10]}")
    return out


def fiducials(text):
    """[(layer, x, y)] of the fiducial footprints (KiCad mm)."""
    out = []
    for m in re.finditer(r'\n\t\(footprint "Fiducial[^"]*"(.*?)\n\t\)', text, re.S):
        lay = re.search(r'\n\t\t\(layer "([^"]+)"\)', m.group(1))
        at = re.search(r'\n\t\t\(at ([-\d.]+) ([-\d.]+)', m.group(1))
        if lay and at:
            out.append((lay.group(1), float(at.group(1)), float(at.group(2))))
    return sorted(out)


def _hashes(text, rules):
    raw = hashlib.sha256(text.encode("utf-8")).hexdigest()
    ah = canon.approval_hash(None, text=text, rules=rules) if rules else None
    return ah, raw


def _git_ref(rev):
    """(label, text, rules) of the frozen copy at `rev`, else the board file at `rev`, else None."""
    for rel, what in ((FROZEN_REL, "frozen copy"), (LIVE_REL, "board file (no frozen copy at that commit)")):
        t = AP.git_text(rev, rel)
        if t is not None:
            return f"{what} {rel} at {rev}", t, AP.git_rules(rev, rel)
    return None


def reference(against=None, commit=None):
    """(label, text, rules, approved?) of the reference copy."""
    e = AP.entry()
    if commit:
        g = _git_ref(commit)
        if g is None:
            raise SystemExit(f"placement diff: no {FROZEN_REL} or {LIVE_REL} at {commit}")
        return (*g, e is not None)
    if against:
        return (os.path.basename(against), open(against, encoding="utf-8").read(),
                canon.rules_text(against) if os.path.exists(os.path.splitext(against)[0] + ".kicad_dru") else None,
                e is not None)
    if e is not None:
        ph = AP.pending_hash()
        if ph:          # list 11 item 5: a pending part-number copy (checked: part fields only) is the reference
            AP.pending_check(AP.ME, ph)
            label, t, r = AP.ref_text()
            return f"{label} {ph[:12]}", t, r, True
        label, t, r = AP.approved_text()
        return label, t, r, True
    g = _git_ref("HEAD")
    if g is not None:
        return (*g, False)
    if not os.path.exists(AP.FROZEN):
        return None                               # a new board's first gate A: no earlier copy to compare with
    return (f"{FROZEN_REL} (not in git yet)", open(AP.FROZEN, encoding="utf-8").read(), canon.rules_text(AP.FROZEN),
            False)


def design_codes():
    """{role: {value, lcsc, mpn}} as the board's design.py names them now (part_numbers.py writes these fields)."""
    from design import PARTS, ROLE
    return {role: {k: PARTS.get(ref, {}).get(k, "") for k in ("value", "lcsc", "mpn")} for role, ref in ROLE.items()}


def diff(a, b, codes=None, taken=None):
    """Lines describing every difference, largest moves first; plus the moved-part list [(role, mm)]. With codes
    (design_codes()), a part field that differs but is what design.py names now goes to `taken` instead."""
    import placement as PL
    rows = []
    for role in sorted(set(a) | set(b)):
        if role not in b:
            rows.append((99, f"- {a[role]['ref']} ({role}) only in the reference")); continue
        if role not in a:
            rows.append((99, f"+ {b[role]['ref']} ({role}) only in the new board")); continue
        p, q = a[role], b[role]
        d = math.hypot(q["x"] - p["x"], q["y"] - p["y"])
        what = []
        if d > 0.0005:
            what.append(f"moved {d:.3f} mm ({p['x']:.3f}, {p['y']:.3f}) -> ({q['x']:.3f}, {q['y']:.3f})")
        if p["rot"] != q["rot"]:
            what.append(f"rot {p['rot']:g} -> {q['rot']:g}")
        for k in ("layer", "fp", "value", "lcsc", "mpn"):
            if p[k] != q[k]:
                if codes is not None and k != "layer" and k != "fp" and q[k] and codes.get(role, {}).get(k) == q[k]:
                    if taken is not None:
                        taken.append(f"{q['ref']} {k} {p[k] or '-'} -> {q[k]}")
                    continue
                what.append(f"{k} {p[k] or '-'} -> {q[k] or '-'}")
        if p["ref"] != q["ref"]:
            what.append(f"ref {p['ref']} -> {q['ref']}")
        if p["pads"] != q["pads"]:
            pa, qa = dict(p["pads"]), dict(q["pads"])
            ch = [f"{n}: {pa.get(n, '-')} -> {qa.get(n, '-')}" for n in sorted(set(pa) | set(qa)) if pa.get(n) != qa.get(n)]
            what.append("pad nets " + "; ".join(ch[:6]) + (" ..." if len(ch) > 6 else ""))
        if what:
            how = ("hand-placed" if role in PL.PLACE else "pinned at its auto spot" if role in getattr(PL, "PINNED", {})
                   else "auto-placed")
            rows.append((d, f"~ {q['ref']} ({role}, {how}): " + ", ".join(what)))
    rows.sort(key=lambda r: (-r[0], r[1]))
    moved = [(r[1].split(" ")[1], r[0]) for r in rows if r[0] < 99 and r[0] > 0.0005]
    return [r[1] for r in rows], moved


def fid_diff(ta, tb):
    """Fiducial changes (FID footprints are skipped by parts(): no Role)."""
    fa, fb = fiducials(ta), fiducials(tb)
    if fa == fb:
        return []
    k = lambda f: f"{'bottom' if f[0].startswith('B') else 'top'} ({f[1]:.2f}, {f[2]:.2f})"
    return [f"fiducials: {', '.join(k(f) for f in fa)} -> {', '.join(k(f) for f in fb)}"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board", nargs="?")              # given (gate B, routing): never writes gateA/placement_diff.txt
    ap.add_argument("--against")
    ap.add_argument("--commit")
    ap.add_argument("--out")
    ap.add_argument("--codes-from-design", action="store_true")
    args = ap.parse_args()
    default_run = args.board is None and not args.out     # list 9 item 6: only run_gate_a's own call writes the file
    args.board = args.board or AP.ME.live
    out = args.out or (os.path.join(PRJ, "gateA", "placement_diff.txt") if default_run else None)
    ref = reference(args.against, args.commit)
    if ref is None:
        print(f"placement diff ({AP.BOARD}): first gate A, no earlier copy in git or gateA/ to compare with")
        return
    label, ref_text, ref_rules, approved = ref
    new_text = open(args.board, encoding="utf-8").read()
    a, b = parts(ref_text, "reference"), parts(new_text, "new board")
    taken = []
    # after approval the refusal counts only what re-opens gate A: an order code that is what design.py names now (the
    # part-numbers stage's merge, the owner's card 2026-10-19 "At fab time") is listed, not counted, as on the route stage's
    # end check (CI's gate A rerun of the demo after a part-numbers change, 2026-11-19); before approval every field
    # change stays a difference for the reviewer
    codes = args.codes_from_design or (approved and not (args.against or args.commit))
    lines, moved = diff(a, b, design_codes() if codes else None, taken)
    if taken:
        print(f"placement diff ({AP.BOARD}): {len(taken)} part-number field(s) as design.py names them now (the "
              f"part-numbers stage's order codes; they re-open no gate): " + "; ".join(taken))
    lines += fid_diff(ref_text, new_text)
    ra, rr = _hashes(ref_text, ref_rules)
    nr = canon.rules_text(args.board) if os.path.exists(os.path.splitext(args.board)[0] + ".kicad_dru") else None
    na, nraw = _hashes(new_text, nr)
    head = [f"placement diff ({AP.BOARD}): {label} -> {os.path.basename(args.board)}",
            f"reference: approval hash {ra or 'n/a (no rules beside it)'} (computed with today's canon.py), file sha256 {rr}",
            f"new board: approval hash {na or 'n/a'}, file sha256 {nraw}",
            "matched by role" + ("" if all(v["role_field"] for v in a.values()) else
                                 " (the reference has no Role fields: matched through today's design.py designators)"),
            f"{len(lines)} difference(s); {sum(1 for _, d in moved if d > 1.0)} part(s) moved more than 1 mm"]
    if taken:
        head.append(f"order codes as design.py names them now (part-numbers stage; they re-open no gate): "
                    + "; ".join(taken))
    if out:
        open(out, "w", encoding="utf-8", newline="\n").write("\n".join(head + lines) + "\n")
    print(f"placement diff ({AP.BOARD}) vs the {label}: {len(lines)} difference(s)"
          + (f" -> {os.path.relpath(out, PRJ)}" if out else ""))
    if approved and lines and not (args.against or args.commit) and os.environ.get("REOPEN_GATE_A") != "1":
        for ln in lines[:20]:
            print("  ", ln)
        raise SystemExit(f"placement differs from the {'PENDING' if AP.pending_hash() else 'APPROVED'} gate A copy: "
                         f"refusing (REOPEN_GATE_A=1 re-opens gate A)")


if __name__ == "__main__":
    main()
