"""Order-code changes on a routed board: each footprint's Value, MPN and LCSC from the board's design.py (the owner's card
2026-10-19 20:41Z "At fab time": a part-number merge keeps the footprint and pins, so no copper moves and no gate
re-opens). Run by the part-numbers stage (pipeline/pcb.py <board> part-numbers) after design.py changed and the
schematic was regenerated; the fab stage then builds the BOM and CPL from the board's fields.

    python part_numbers.py <pcb>             list the footprints whose Value, MPN or LCSC differ from design.py (exit 1
                                             if any do)
    python part_numbers.py <pcb> --apply     write them, then prove the board changed in those fields only
                                             (canon.field_diff / part_fields_only) and kept every copper item
                                             (canon.copper_items); otherwise the board is restored and the exit is 1

KiCad python; PCB_PROJECT picks the board. Footprints are matched by their Role field (gen_pcb.py writes it), so a
renumbering cannot point a code at the wrong part. A field design.py leaves empty is never cleared."""
import os
import shutil
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import canon                                   # noqa: E402
from kio import load_board, save_board         # noqa: E402
from design import PARTS, ROLE                 # noqa: E402  the board's design.py (run.py puts it first)

FIELDS = ("MPN", "LCSC")


def wanted(fp):
    """(ref in design.py, {field: value}) for one footprint, or (None, {}) when it has no part there."""
    role = fp.GetFieldText("Role") if fp.HasField("Role") else ""
    ref = ROLE.get(role) if role else (fp.GetReference() if fp.GetReference() in PARTS else None)
    if not ref:
        return None, {}
    p = PARTS[ref]
    want = {"Value": p.get("value", "")}
    want.update({k: p.get(k.lower(), "") for k in FIELDS})
    return ref, {k: v for k, v in want.items() if v}


def diffs(b):
    out = []
    for fp in b.GetFootprints():
        ref, want = wanted(fp)
        for k, v in want.items():
            have = fp.GetValue() if k == "Value" else (fp.GetFieldText(k) if fp.HasField(k) else "")
            if have != v:
                out.append((fp, k, have, v))
    return out


def set_field(fp, k, v):
    if k == "Value":
        fp.SetValue(v)
    elif fp.HasField(k):
        fp.GetField(k).SetText(v)
    else:                                        # as gen_pcb.py writes it: hidden, on F.Fab
        f = pcbnew.PCB_FIELD(fp, pcbnew.FIELD_T_USER, k)
        f.SetText(v)
        f.SetVisible(False)
        f.SetLayer(pcbnew.F_Fab)
        fp.Add(f)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    pcb, apply = args[0], "--apply" in sys.argv
    b = load_board(pcb)
    d = diffs(b)
    for fp, k, have, v in d:
        print(f"  {fp.GetReference():6s} {k:5s} {have or '(none)'} -> {v}")
    if not d:
        print("part numbers: the board's Value, MPN and LCSC fields match design.py")
        return 0
    if not apply:
        print(f"part numbers: {len(d)} field(s) differ from design.py (--apply writes them)")
        return 1
    before = open(pcb, encoding="utf-8").read()
    keep = pcb + ".before_part_numbers"
    shutil.copyfile(pcb, keep)
    for fp, k, _, v in d:
        set_field(fp, k, v)
    save_board(pcb, b)
    after = open(pcb, encoding="utf-8").read()
    fields, other = canon.field_diff(before, after)
    bad = canon.part_fields_only(fields, other)
    if canon.copper_items(before) != canon.copper_items(after):
        bad.append("copper items changed")
    if bad:
        shutil.copyfile(keep, pcb)
        os.remove(keep)
        print("part numbers: REFUSED, the change reaches beyond the part-number fields (board restored):\n  " +
              "\n  ".join(bad[:12]))
        return 1
    os.remove(keep)
    print(f"part numbers: {len(fields)} field(s) written on {len({k for k, *_ in fields})} footprint(s); "
          f"nothing else changed (canon.field_diff), copper kept")
    return 0


if __name__ == "__main__":
    sys.exit(main())
