"""The playbook's house limits for a KiCad project: JLCPCB's capabilities in board setup and in a .kicad_dru.

gen_pcb.py writes them into every board it builds (write_rules, jlc_rules); import_board.py checks a board begun
elsewhere against the same limits before anything is carried, so the review shows what the house rules will flag.
Sources: gen_pcb.jlc_rules() docstring (JLCPCB PCB capabilities) and vias.py (the via floor and hole clearance)."""
import vias


def board_setup(r, vd, vh, edge=0.3):
    """Board setup's floors into the .kicad_pro rules dict r, for a (vd, vh) mm via floor (vias.floor()). JLC's 0.09 mm
    track/space floor lives here, not as an unconditional .kicad_dru rule: in DRC the last matching custom rule wins, so
    a blanket 0.09 mm rule would override every net-class clearance."""
    # the board-setup ring floor follows the via (0.075 mm at 0.35 / 0.2); the .kicad_dru keeps JLC's 0.075 mm (an
    # approved smaller signal via gets its own ring there: gen_pcb.signal_ring_rule)
    r["min_via_annular_width"] = min(r.get("min_via_annular_width", 0.1), round((vd - vh) / 2, 4))
    r.update(min_track_width=0.1, min_clearance=0.1, min_via_diameter=vd, min_through_hole_diameter=vh,
             min_copper_edge_clearance=edge, min_hole_clearance=vias.HOLE_CLEARANCE, min_hole_to_hole=0.25,
             # the template's 0.1 mm via ring would fail every 0.35/0.2 via (0.075, JLC's minimum and the .kicad_dru's)
             min_via_annular_width=min(0.1, round((vd - vh) / 2, 4)))
    return r


def jlc_lines(via_hole, ring_rule="", via_gap=None, edge=0.3):
    """The JLC rules every board's .kicad_dru carries, in order (ring_rule: an approved smaller signal via's ring,
    gen_pcb.signal_ring_rule, which must follow the general ring rule).

    via_gap (the board's density profile, density.py): hole to hole between two vias, as its own rule after the
    general one (in DRC the last matching rule wins). JLC asks 0.45 mm between pad holes and 0.2 mm between via
    holes; one 0.5 mm rule for both (via_gap None, boards begun before 2026-12-09) forces two staggered rows of
    fan-out vias round every fine-pitch IC. edge: copper to the board edge (JLC 0.2 mm routed; house 0.3)."""
    via_rule = "" if via_gap is None else (
        f"(rule \"JLC via to via hole\" (condition \"A.Type == 'Via' && B.Type == 'Via'\") "
        f"(constraint hole_to_hole (min {via_gap:g}mm)))\n")
    return (f"""(rule "JLC via hole" (condition "A.Type == 'Via'") (constraint hole_size (min {via_hole:g}mm)))
""" + """(rule "JLC via annular ring" (condition "A.Type == 'Via'") (constraint annular_width (min 0.075mm)))
""" + ring_rule + """(rule "JLC PTH annular ring" (condition "A.Type == 'Pad' && A.Pad_Type == 'Through-hole'") (constraint annular_width (min 0.15mm)))
(rule "JLC hole to hole" (constraint hole_to_hole (min 0.5mm)))
""" + via_rule + """(rule "JLC THT hole to copper" (condition "A.Pad_Type == 'Through-hole'") (constraint hole_clearance (min 0.3mm)))
""" + f"""(rule "JLC copper to edge" (constraint edge_clearance (min {edge:g}mm)))
""" + """(rule "JLC silk text" (layer "?.Silkscreen") (constraint text_height (min 1.0mm)) (constraint text_thickness (min 0.15mm)))
(rule "JLC silk to pad" (layer "?.Silkscreen") (constraint silk_clearance (min 0.15mm)))
""")
