"""JLCPCB 2-layer 1.6 mm FR-4, 1 oz copper, HASL lead-free (cheapest standard)."""
MASK = 0.01
LAYERS = [("F.Cu", "copper", 0.035, None, None), ("dielectric 1", "core", 1.51, "FR4", 4.5), ("B.Cu", "copper", 0.035, None, None)]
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
