"""The board's density profile: how tightly the pipeline packs and routes it (docs/12-compact-boards.md).

board.py DENSITY names one of three profiles. Every engine script that sizes a via gap, a courtyard margin or a net
class reads its number here, so a board is one profile throughout and never a mix.

    (key missing)   "legacy": boards begun before 2026-12-09 keep the numbers their gates were approved with
    "house"         the default for a new board (new_board.py writes it): low cost, one side, easy to probe and rework
    "compact"       the owner's choice at scope: smaller vias and gaps, parts packed closer and on both sides. It costs
                    more to make, cannot be hand-assembled and is hard to rework. board.py COMPACT_APPROVED carries the
                    owner's words and date; without it every stage stops.

A compact board is still a JLC through-via board. Blind and buried vias (HDI) and stack-ups thinner than 1.6 mm are not
supported: hdi_note() is what the scope stage tells the owner.

    PCB_PROJECT=<board dir> python run.py density          print the board's profile and what it changes
    PCB_PROJECT=<board dir> python run.py density check    exit 1 when the scope and board.py disagree

Sources for the numbers (JLCPCB capabilities pages, read 2026-12-08; check them again on order day): via hole to via
hole 0.2 mm, pad hole to pad hole 0.45 mm, multilayer track / space 0.09 mm, via 0.25 / 0.15 mm (pad / hole), copper to
a routed edge 0.2 mm, SMD pad to pad 0.15 mm, filled and capped vias standard on 6 layers and more, Standard assembly
places 0201 on both sides and needs a board or panel of 70 x 70 mm or more with rails and fiducials."""
import glob
import os
import re
import sys

import board_cfg as BC

PROFILES = {
    # via_gap: hole edge to hole edge between two vias, mm (None: the one 0.5 mm rule for every hole)
    # track / clearance: the Default net class, mm.  edge: copper to board edge, mm.  place_edge: courtyard to edge, mm
    # moat_fine / moat: free ring the auto-placer keeps round an IC other parts anchor to (fine pitch = 0.65 mm or
    #   less, which needs room for its fan-out vias), mm.  part_gap: extra room round every auto-placed part, mm
    # pack: a part with no spot within its reach takes the nearest free one anywhere (and is listed), then each small
    #   auto-placed part slides toward its anchor
    # fine_via: the 0.25 / 0.15 mm signal via is allowed without a separate FINE_VIA_APPROVED
    "legacy": dict(via_gap=None, track=0.15, clearance=0.13, edge=0.3, place_edge=0.4, moat_fine=2.0, moat=2.0,
                   part_gap=0.1, pack=False, fine_via=False),
    "house": dict(via_gap=0.25, track=0.15, clearance=0.13, edge=0.3, place_edge=0.4, moat_fine=1.2, moat=0.6,
                  part_gap=0.1, pack=True, fine_via=False),
    "compact": dict(via_gap=0.25, track=0.10, clearance=0.10, edge=0.2, place_edge=0.25, moat_fine=0.8, moat=0.3,
                    part_gap=0.05, pack=True, fine_via=True),
}
PAD_HOLE_GAP = 0.5            # mm, hole to hole for anything that is not via to via (JLC 0.45 mm, kept at 0.5)
FINE_PITCH = 0.65             # mm: an IC this fine or finer gets the moat_fine ring

# what the owner is told before choosing compact (the scope sheet and docs/12 carry the same list)
WARNING = (
    "Fab cost: holes under 0.3 mm put the order on the fab's dearer via option with its 4-wire test, and a compact "
    "board usually needs 6 layers with filled and capped vias.",
    "Assembly cost: 0201 parts and parts on both sides need JLC Standard assembly (a fee on every part line), and a "
    "board under 70 x 70 mm has to be ordered as a panel with rails and fiducials.",
    "No hand assembly: 0201 parts, close packing and two-sided loading are for a pick-and-place line, not hot air.",
    "Hard to rework and probe: parts sit 0.3 mm apart, test pads shrink, and a fault under a part needs X-ray.",
    "Rules that change: signal via 0.25 / 0.15 mm (house 0.35 / 0.2), track and gap 0.10 mm (house 0.15 / 0.13), "
    "copper to edge 0.2 mm (house 0.3), courtyards 0.1 mm apart (house 0.2), free ring round an IC 0.3 to 0.8 mm "
    "(house 0.6 to 1.2), parts expected on the bottom side.",
    "Rules that do not change: datasheet land patterns, voltage spacing, the power gate, the IPC checks, every "
    "approval gate. A check that fails at the tighter numbers is fixed, never switched off.",
    "Not supported yet: blind and buried vias (HDI), stack-ups thinner than 1.6 mm, vias inside small pads. A board "
    "that needs them is beyond this pipeline today.",
)


def name(cfg=None):
    """The board's profile name. A board.py without DENSITY is a board begun before the profiles: "legacy"."""
    cfg = cfg or BC
    n = cfg.get("DENSITY", None)
    if n is None:
        return "legacy"
    if n not in PROFILES:
        raise SystemExit(f"board.py DENSITY = {n!r}: not one of {sorted(PROFILES)}")
    if n == "compact" and not str(cfg.get("COMPACT_APPROVED", "") or "").strip():
        raise SystemExit("board.py DENSITY = 'compact' needs COMPACT_APPROVED = \"<the owner's words, date>\": compact is "
                         "the owner's choice at scope, after the warning in docs/12-compact-boards.md "
                         "(python run.py density prints it)")
    return n


def get(key, cfg=None):
    """One number of the board's profile; board.py DENSITY_SET = {key: value} overrides a single one (say why there)."""
    cfg = cfg or BC
    p = dict(PROFILES[name(cfg)])
    extra = cfg.get("DENSITY_SET", None) or {}
    bad = sorted(set(extra) - set(p))
    if bad:
        raise SystemExit(f"board.py DENSITY_SET: unknown key(s) {bad}; known: {sorted(p)}")
    p.update(extra)
    return p[key]


def via_gap():
    """Hole edge to hole edge between two vias, mm: the profile's, or the single 0.5 mm rule on a legacy board."""
    g = get("via_gap")
    return PAD_HOLE_GAP if g is None else float(g)


def moat(pitch_mm):
    """The free ring (mm) the auto-placer keeps round an IC with this pin pitch (None: no pitch, a 2-pad part)."""
    return get("moat_fine") if pitch_mm is not None and pitch_mm <= FINE_PITCH + 1e-6 else get("moat")


def compact():
    return name() == "compact"


def hdi_note():
    return WARNING[-1]


# ---------------------------------------------------------------- the scope line
LINE = re.compile(r"^\W*density[^:\n]*:\s*\**\s*(house|compact)\b", re.I | re.M)


def scope_density(text):
    """'house' or 'compact' from the scope's "Density: ..." line, or None when the scope has none."""
    m = LINE.search(text)
    return m.group(1).lower() if m else None


def verdict(scope, board):
    """'' when the scope's density and board.py's agree, else what to fix. A scope with no line passes for a house or
    legacy board and fails a compact one: compact is never chosen by the tool."""
    if board == "compact" and scope != "compact":
        return ("board.py says DENSITY = 'compact' but the scope sheet does not say \"Density: compact\": the owner "
                "chooses compact at scope, in their words")
    if scope == "compact" and board != "compact":
        return ("the scope says \"Density: compact\" but board.py does not: set DENSITY = \"compact\" and "
                "COMPACT_APPROVED = \"<the owner's words, date>\"")
    return ""


def main(argv):
    prj = os.environ.get("PCB_PROJECT", os.getcwd())
    n = name()
    files = sorted(glob.glob(os.path.join(prj, "SCOPE_*.md")))
    scope = scope_density(open(files[0], encoding="utf-8").read()) if files else None
    if argv[1:2] == ["check"]:
        bad = verdict(scope, n)
        if bad:
            print("density FAIL:", bad)
            return 1
        print(f"density: {n}" + (f" (scope: {scope})" if scope else " (the scope names none)")
              + (f"; approved: {BC.get('COMPACT_APPROVED')}" if n == "compact" else ""))
        return 0
    print(f"density profile: {n}")
    for k in sorted(PROFILES[n]):
        print(f"  {k:15s} {get(k)}" + ("" if get(k) == PROFILES['house'][k] else f"   (house: {PROFILES['house'][k]})"))
    if n != "compact":
        print("\nChoosing compact (the owner, at scope) means:")
    else:
        print("\nThe owner chose compact knowing:")
    for w in WARNING:
        print("  -", w)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
