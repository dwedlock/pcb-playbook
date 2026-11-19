"""BOM from design.py: grouped by (value, footprint), with the MPN taken from the value text where it carries one, plus sourcing notes.

    python make_bom.py out.csv
Stock notes are dated snapshots from 2026-09-28 (DigiKey via an aggregator; Mouser could not be queried) and, for rev B's new
parts, 2026-10-26 (JLC/LCSC) - RE-CHECK BEFORE ORDERING.
"""
import csv
import sys
from collections import defaultdict

from design import PARTS, ROLE, DNP

STOCK = {
    # rev B (2026-10-26, JLC/LCSC stock from gateA/PARTS_revB.csv): the BQ24133 and LM73606 replace rev A's HotRod parts
    "BQ24133RGYR": "JLC C44478, 4,711 (2026-10-26)",
    "LM73606RNPR": "JLC C544826, 2,552 (2026-10-26)",
    "AO4884": "JLC C485694, 1,098 (2026-10-26): just over the 1000 gate; second source AO4882 (C477943) after a pinout check",
    "AO4407A": "JLC C16072, 9,512 (2026-10-26)",
    "WSL2512R0100FEA": "JLC C844901, 11,434 (2026-10-26)",
    "IHLP2525CZER3R3M01": "JLC C506574, 10,277 (2026-10-26)",
    "LM74700MDDFREP": "DigiKey 816 (2026-09-28) - only the 8-pin DDF package was in stock",
    "BSC014N04LSIATMA1": "DigiKey 27,918 (2026-09-28)",
    "INA226AIDGSR": "DigiKey ~88k (2026-09-28)",
    "TPS16630PWPT": "DigiKey 1,147 (2026-09-28)",
    "TPS62A02ADRLR": "in stock (2026-09-28)",
    "SN74AHCT1G125DBVR": "~6k (2026-09-28)",
    "CAT24C32WI-GT3": ">15k for the CAT24C32 family (2026-09-28)",
    "XL-2020RGBC-SK6812B": "80k at DigiKey (2026-09-28); 6-pad pinout from the Xinglight datasheet. MSL 5: 24 h floor life, max 2 reflows",
    "IHLP2525CZER1R0M01": "JLC C845018, 9,060 (2026-10-26)",
    "0451005.MRL": "Littelfuse Nano2 451, 5 A 125 V: stock NOT checked",
    "WSL25125L000FEA": "Vishay WSL2512 5 mOhm 1 %: stock NOT checked",
    "BLM18KG601SN1D": "Murata, 1.3 A, 0.15 ohm DC power-line bead (BLM18SP601SN1D is an equivalent): stock NOT checked",
    "SRP7028A-R82M": "1,558 (2026-09-28)",
    "MA5532-AE": "NOT on the aggregator: check Mouser/Coilcraft directly",
    "BL5340PA-453-00076": "Mouser (user checked); footprint from Ezurio's official DXF/PcbDoc. Antenna must be from datasheet Table 48 (e.g. EFG2400A3S-10MH4L)",
    "ME25LS03-SX1262-AU915": "Minew; order hardware code 1N62TD-1 (AU915)",
    "SAM-M10Q-00B": "as used on NAV54",
    "AS3935-BQFT": "DigiKey 1,301 (2026-09-28)",
    "SMBJ18A": "Littelfuse SMBJ18A or equivalent: stock NOT checked",
    "SMBJ20A": "Littelfuse SMBJ20A or equivalent: stock NOT checked",
    "1,5/2-5,08": "Phoenix 1715721 (optional, DNP by default): stock NOT checked",
}

MPN_HINTS = ("BQ24133", "LM73606", "AO4884", "AO4407A", "WSL2512R0100FEA", "LM74700", "BSC014", "INA226", "TPS16630", "TPS62A02", "SN74AHCT", "CAT24C32", "XL-2020RGBC-SK6812B", "IHLP",
             "SRP7028", "MA5532", "BL5340PA", "ME25LS03", "SAM-M10Q", "AS3935", "SMBJ18A", "SMBJ20A", "0451005.MRL", "WSL25125L000FEA",
             "BLM18KG601SN1D")


def main(out):
    groups = defaultdict(list)
    tagc = []
    dnp_refs = {ROLE[x] for x in DNP}
    for ref, (lib, value, fp, pins, xy, desc) in PARTS.items():
        if ref.startswith(("H", "TP")):
            continue
        if fp.startswith("Connector:Tag-Connect"):     # programming footprints only, no part fitted
            tagc.append(ref)
            continue
        # DNP is part of the key: one DNP part must never share a line with fitted parts of the same value
        # (rev B's "R3,R10,R18" line went out all DNP because R10 is, and JLC left R3 and R18 off; 2026-11-03)
        groups[(value, fp, value == "DNP" or ref in dnp_refs)].append((ref, desc))
    from make_altium_lib import MPN as ALT_MPN        # connector / module MPNs keyed by schematic value

    def key(g):
        return (g[0][0][0], min(int("".join(c for c in r if c.isdigit())) for r, _ in g[1]))
    rows = []
    for (value, fp, is_dnp), items in sorted(groups.items(), key=key):
        refs = sorted((r for r, _ in items), key=lambda r: (r.rstrip("0123456789"), int("".join(c for c in r if c.isdigit()))))
        mpn = next((h for h in MPN_HINTS if h in value), "") or (ALT_MPN[value][1] if value in ALT_MPN else "")
        toks = [t for t in value.split() if len(t) >= 6]
        note = next((v for k, v in STOCK.items() if any(k == t or k.startswith(t) or t.startswith(k) for t in toks)), "")
        dnp = "DNP" if is_dnp else ""
        descs = {r: d for r, d in items}
        if len(set(descs.values())) == 1:
            desc = items[0][1]
        else:                                           # grouped parts with different jobs: say what each one is for
            desc = " | ".join(f"{r}: {descs[r]}" for r in refs)
        if "j_pi" in {k for k, v in ROLE.items() if v in refs}:
            desc += " | ASSEMBLY: body on the BOTTOM side, tails soldered from the top, after reflow (not in the pick-and-place file)"
            note = note or ("PART TO CHOOSE: THT 2x20 2.54 mm female socket, 0.64 mm square tails, ~8.5 mm body (check the heat-pad gap); "
                            "the Harwin M20-78 SMT part does NOT fit; stock NOT checked")
        rows.append([",".join(refs), len(refs), value, fp.split(":")[-1], mpn, dnp, note, desc])
    rows.append(["H1-H5", 5, "M2.5 mounting hole", "MountingHole_2.7mm_M2.5_Pad4.3", "", "", "",
                 "H1-H4 Pi HAT+ hole pattern, H5 RF-overhang support to the case (nylon hardware) (no part)"])
    rows.append([",".join(tagc), len(tagc), "Tag-Connect TC2030-NL pads", "Tag-Connect_TC2030-IDC-NL", "", "", "",
                 "footprint only, no part fitted (SWD programming cable pads)"])
    tps = [r for r in PARTS if r.startswith("TP")]
    rows.append([",".join(sorted(tps, key=lambda r: int(r[2:]))), len(tps), "Test point pad D1.0", "TestPoint_Pad_D1.0mm", "", "", "", "bare pad"])
    marked = {r for row in rows if row[5] for r in row[0].split(",")}
    want = {r for r in PARTS if r in dnp_refs or PARTS[r][1] == "DNP"}
    if marked != want:                                  # the BOM marks exactly the design's DNP parts, no more, no fewer
        sys.exit(f"BOM DNP marks differ from the design: extra {sorted(marked - want)}, missing {sorted(want - marked)}")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designators", "Qty", "Value", "Footprint", "MPN family", "DNP", "Sourcing note", "Description"])
        w.writerows(rows)
    print(f"BOM: {len(rows)} lines, {sum(r[1] for r in rows)} parts -> {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "bom.csv")
