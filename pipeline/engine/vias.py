"""Signal via sizes for every board (the owner, 2026-10-17): a 0.2 mm hole on a 0.35 mm pad. JLC charges its small-via
option (about US$35 an order on a 6-layer quote: the 0.2mm/(0.3/0.35mm) tier plus the 4-wire Kelvin test it forces)
for any via under 0.45 mm or any hole under 0.2 mm, so once a board pays it, the small via is the one that frees the
most routing room. Power, GND and thermal vias keep their own (larger) sizes.

A 0.15 mm hole on a 0.25 mm pad is allowed only with the owner's approval for that board: board.py sets
FINE_VIA_APPROVED = "<his words, date>" and SIGNAL_VIA = (0.25, 0.15). Without it the board's DRC floor (gen_pcb)
rejects any via under 0.35 / 0.2 mm, and route_fr refuses a smaller signal via.

JLC (capabilities page, seen 2026-10-17): via hole to track 0.2 mm, inner-layer via hole to copper 0.2 mm, via pad
0.1 mm (0.15 preferred) larger than its hole. So the board's hole clearance floor is 0.2 mm: at 0.25 a 0.35 mm via
would gain nothing over a 0.45 mm one (copper 0.13 mm from the pad sits only 0.205 mm from the hole)."""
import board_cfg as BC

STANDARD = (0.35, 0.2)          # (pad diameter, hole) mm
FINE = (0.25, 0.15)             # needs FINE_VIA_APPROVED on the board
HOLE_CLEARANCE = 0.2            # JLC via hole to track / inner copper
RING = 0.075                    # mm: the via's annular ring floor (the .kicad_dru's "JLC via annular ring")


def min_hole():
    """board.py VIA_MIN_HOLE (mm): no via on the board is drilled smaller, whatever makes it; 0 when the board sets
    none. 0.3 keeps a board in JLC's free via option, 0.3mm/(0.4/0.45mm): on a 4-layer 70 x 45 mm quote (2026-11-27)
    the 0.2 and 0.25 mm options, with the 4-wire Kelvin test and TG155 material they force, cost A$55.68 an order."""
    return float(BC.get("VIA_MIN_HOLE", 0) or 0)


def fit(d, h):
    """A via (pad, hole) mm raised to the board's VIA_MIN_HOLE, its pad grown to keep the ring; unchanged when the
    board sets none or the hole is already that large. Every step that makes a via sizes it through here."""
    m = min_hole()
    if m and h < m - 1e-9:
        return max(float(d), round(m + 2 * RING, 3)), m
    return d, h


def fine_approved():
    """The 0.25 / 0.15 mm via is allowed: the owner's FINE_VIA_APPROVED, or a compact board (the owner's
    COMPACT_APPROVED covers it: the smaller via is part of what they were warned of, density.py)."""
    import density
    return bool(BC.get("FINE_VIA_APPROVED")) or bool(density.get("fine_via"))


def floor():
    """The smallest via the board's DRC accepts: FINE with the owner's approval, else STANDARD."""
    return fit(*(FINE if fine_approved() else STANDARD))


def signal_via():
    """The board's signal via (pad, hole) mm: board.py SIGNAL_VIA, default STANDARD. Never under the floor."""
    v = tuple(BC.get("SIGNAL_VIA", STANDARD))
    v = fit(*v)
    if v[0] < floor()[0] - 1e-9 or v[1] < floor()[1] - 1e-9:
        raise SystemExit(f"SIGNAL_VIA {v} is under {floor()}: a 0.15/0.25 mm via needs FINE_VIA_APPROVED in board.py "
                         "(the owner's approval, playbook docs/02 'Signal vias 0.2 / 0.35 mm') or a compact board "
                         "(docs/12-compact-boards.md)")
    return v
