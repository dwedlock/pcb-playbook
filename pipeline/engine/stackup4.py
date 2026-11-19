"""JLCPCB 4-layer 1.6 mm FR-4, JLC04161H-7628 (list 14): 1 oz outer, 0.5 oz inner copper, HASL lead-free (as the
2-layer board). Thicknesses from JLC's published JLC04161H-7628 stack: 7628 prepreg 0.2104 mm (er 4.4) each side of a
1.065 mm core (er 4.6); inner copper 0.0152 mm."""
MASK = 0.01
LAYERS = [("F.Cu", "copper", 0.035, None, None), ("dielectric 1", "prepreg", 0.2104, "FR4", 4.4),
          ("In1.Cu", "copper", 0.0152, None, None), ("dielectric 2", "core", 1.065, "FR4", 4.6),
          ("In2.Cu", "copper", 0.0152, None, None), ("dielectric 3", "prepreg", 0.2104, "FR4", 4.4),
          ("B.Cu", "copper", 0.035, None, None)]
FINISH = "HAL lead-free"


def sexpr(indent="\t\t"):
    i, j = indent, indent + "\t"
    rows = [f'{j}(layer "F.SilkS" (type "Top Silk Screen"))', f'{j}(layer "F.Paste" (type "Top Solder Paste"))',
            f'{j}(layer "F.Mask" (type "Top Solder Mask") (thickness {MASK}))']
    for name, typ, t, mat, er in LAYERS:
        rows.append(f'{j}(layer "{name}" (type "copper") (thickness {t}))' if typ == "copper" else
                    f'{j}(layer "{name}" (type "{typ}") (thickness {t}) (material "{mat}") (epsilon_r {er}) (loss_tangent 0.02))')
    rows += [f'{j}(layer "B.Mask" (type "Bottom Solder Mask") (thickness {MASK}))', f'{j}(layer "B.Paste" (type "Bottom Solder Paste"))',
             f'{j}(layer "B.SilkS" (type "Bottom Silk Screen"))', f'{j}(copper_finish "{FINISH}")', f'{j}(dielectric_constraints no)']
    return f"{i}(stackup\n" + "\n".join(rows) + f"\n{i})"
