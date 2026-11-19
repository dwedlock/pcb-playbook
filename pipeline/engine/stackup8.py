"""8-layer variant of stackup.py (cs_core from 2026-10-10). Original note: JLCPCB JLC06161H-3313 6-layer (copied from pcb-ai-playbook reference; mother_hat note below) 1.6 mm stackup (jlcpcb.com/impedance, read 2026-09-29) and ENIG finish.

One table for the KiCad 10 board (gen_pcb) and the KiCad 6 copy for Altium (to_kicad6), so the gerber job file, IPC-2581
and the Altium import all carry the stackup the 50 ohm LoRa line was sized for (0.16 mm on 0.0994 mm 3313 prepreg).
"""
MASK = 0.01
LAYERS = [   # (name, type, thickness mm, material, epsilon_r) - JLC 8-layer 1.6 mm, outer 3313 prepreg as on the 6-layer
    # (so the 0.16 mm 50 ohm line on L1 over L2 stands); inner prepreg/core thicknesses ASSUMED to make 1.6 mm:
    # confirm the exact build (e.g. JLC08161H-3313) in JLC's impedance calculator when ordering.
    ("F.Cu", "copper", 0.035, None, None),
    ("dielectric 1", "prepreg", 0.0994, "3313", 4.1),
    ("In1.Cu", "copper", 0.0152, None, None),
    ("dielectric 2", "core", 0.34, "FR4", 4.6),
    ("In2.Cu", "copper", 0.0152, None, None),
    ("dielectric 3", "prepreg", 0.1088, "2116", 4.16),
    ("In3.Cu", "copper", 0.0152, None, None),
    ("dielectric 4", "core", 0.34, "FR4", 4.6),
    ("In4.Cu", "copper", 0.0152, None, None),
    ("dielectric 5", "prepreg", 0.1088, "2116", 4.16),
    ("In5.Cu", "copper", 0.0152, None, None),
    ("dielectric 6", "core", 0.34, "FR4", 4.6),
    ("In6.Cu", "copper", 0.0152, None, None),
    ("dielectric 7", "prepreg", 0.0994, "3313", 4.1),
    ("B.Cu", "copper", 0.035, None, None),
]
FINISH = "ENIG"


def total():
    return sum(t for _, _, t, _, _ in LAYERS) + 2 * MASK


def sexpr(indent="\t\t"):
    """The (stackup ...) block, KiCad 6-10 syntax."""
    i, j = indent, indent + "\t"
    rows = [f'{j}(layer "F.SilkS" (type "Top Silk Screen"))', f'{j}(layer "F.Paste" (type "Top Solder Paste"))',
            f'{j}(layer "F.Mask" (type "Top Solder Mask") (thickness {MASK}))']
    for name, typ, t, mat, er in LAYERS:
        if typ == "copper":
            rows.append(f'{j}(layer "{name}" (type "copper") (thickness {t}))')
        else:
            rows.append(f'{j}(layer "{name}" (type "{typ}") (thickness {t}) (material "{mat}") (epsilon_r {er}) (loss_tangent 0.02))')
    rows += [f'{j}(layer "B.Mask" (type "Bottom Solder Mask") (thickness {MASK}))', f'{j}(layer "B.Paste" (type "Bottom Solder Paste"))',
             f'{j}(layer "B.SilkS" (type "Bottom Silk Screen"))', f'{j}(copper_finish "{FINISH}")', f'{j}(dielectric_constraints no)']
    return f"{i}(stackup\n" + "\n".join(rows) + f"\n{i})"
