"""Build the lookup from packet barcode text to BOM lines for one board.

A BOM line is every footprint that takes the same part. Its aliases are the
strings a packet label can carry for that part: manufacturer part number,
distributor numbers (DigiKey, Mouser, LCSC) and accepted alternates.

Sources, all optional except the board model, merged in this order:
  1. footprint fields in the .kicad_pcb (MPN, LCSC, DigiKey, Mouser, ...)
  2. a picks file (list of {"result": {"lines": [...]}} groups, the format
     a shopping list tool can write): designators, mpn, digikey_pn,
     mouser_pn, alternate_mpn
  3. a BOM CSV with a "Designators" (or "Reference") column: value,
     footprint, DNP, per-ref notes ("C1: what it does | C40: ...") and
     part-number columns (MPN, LCSC Part #, DigiKey, Mouser, ...)
  4. a board config JSON: {"aliases": {"U7": ["TPS62A01ADRLR"]},
     "dnp": {"R10": "why it is not fitted"}}

Usage: python build_index.py model.json out.json [--picks F] [--bom F] [--config F]
"""
import argparse
import csv
import json
import re

PN = re.compile(r"[A-Z0-9][A-Z0-9\-./#]{4,}[A-Z0-9#]")
NOT_PN = {"DIGIKEY", "MOUSER", "MURATA", "SAMSUNG", "ACTIVE", "STOCK", "NOT", "VERIFIED", "TAPE", "REEL",
          "MARKETPLACE", "SAME", "PART", "PINOUT"}
# footprint fields that hold an orderable part number
PN_FIELD = re.compile(r"(^|[ _])(MPN|LCSC|DIGI-?KEY|MOUSER|JLC|PART ?(NO|NUMBER|#)|MANUFACTURER[_ ]PART|MFR[_ ]?PN|PN)($|[ _])",
                      re.I)
NO_PART = re.compile(r"^(TP|H|FID|MH|LOGO|G)\d*$|^#")


def expand_refs(text):
    refs = []
    for tok in re.split(r"[,\s]+", text.strip()):
        if not tok:
            continue
        m = re.fullmatch(r"([A-Z]+)(\d+)-([A-Z]*)(\d+)", tok)
        if m:
            refs += [f"{m.group(1)}{i}" for i in range(int(m.group(2)), int(m.group(4)) + 1)]
        else:
            refs.append(tok)
    return refs


def aliases_from(text):
    out = []
    for tok in PN.findall((text or "").upper()):
        if tok in NOT_PN or not re.search(r"\d", tok) or not re.search(r"[A-Z]", tok):
            continue
        out.append(tok)
    return out


def bom_picks(rows):
    """BOM CSV rows that carry part numbers, as one picks group."""
    out = []
    for row in rows or []:
        des = row.get("Designators") or row.get("Designator") or row.get("Reference") or ""
        pns = [(k, v.strip()) for k, v in row.items()
               if k and v and v.strip() and PN_FIELD.search(k) and not re.search(r"family|desc|qty|note|url|stock", k, re.I)]
        if not des or not pns:
            continue
        maker = [v for k, v in pns if re.search(r"MPN|MANUFACTURER|MFR", k, re.I)]
        out.append({"designators": des, "mpn": (maker or [pns[0][1]])[0],
                    "alternate_mpn": " ".join(v for k, v in pns)})
    return [{"result": {"lines": out}}] if out else []


def ref_sort(r):
    return re.sub(r"\d", "", r), int(re.sub(r"\D", "", r) or 0)


def build(model, picks=None, bom_rows=None, config=None):
    config = config or {}
    on_board = {p["ref"]: p for p in model["parts"] if p["ref"] and p["pads"] and not NO_PART.match(p["ref"])}
    line_of = {}            # ref -> line dict
    lines = []

    def new_line(mpn, refs):
        ln = {"mpn": mpn, "maker": "", "description": "", "refs": [], "aliases": set()}
        lines.append(ln)
        for r in refs:
            move(r, ln)
        return ln

    def move(ref, ln):
        old = line_of.get(ref)
        if old is ln:
            return
        if old is not None:
            old["refs"].remove(ref)
        ln["refs"].append(ref)
        line_of[ref] = ln

    # 1. footprint fields: group by part number, else by value + footprint
    groups = {}
    for ref, p in on_board.items():
        pns = [v.strip().upper() for k, v in p.get("props", {}).items() if PN_FIELD.search(k) and v.strip()]
        key = ("pn", pns[0]) if pns else ("vf", p["value"], p["footprint"])
        g = groups.setdefault(key, {"refs": [], "aliases": set()})
        g["refs"].append(ref)
        for v in pns:
            g["aliases"].add(v)
    for key, g in groups.items():
        ln = new_line(key[1] if key[0] == "pn" else "", g["refs"])
        ln["aliases"] |= g["aliases"]

    # 2. picks: these lines are authoritative for which refs share a packet. A BOM CSV's
    # part-number columns (MPN, LCSC Part #, DigiKey, ...) count as picks, before the real ones.
    for group in bom_picks(bom_rows) + (picks or []):
        for pk in group.get("result", {}).get("lines", []):
            refs = [r for r in expand_refs(pk.get("designators", "")) if r in on_board]
            if not refs:
                continue
            mpn = (pk.get("mpn") or "").split(",")[0].strip()
            target = next((ln for ln in lines if mpn and ln["mpn"].upper() == mpn.upper()), None)
            if target is None:
                target = new_line(mpn, [])
            for r in refs:
                move(r, target)
            target["mpn"] = target["mpn"] or mpn
            target["maker"] = target["maker"] or pk.get("manufacturer") or ""
            target["description"] = target["description"] or pk.get("description") or ""
            if len(mpn) >= 5:
                target["aliases"].add(mpn.upper())
            for field in ("mpn", "digikey_pn", "mouser_pn", "alternate_mpn", "lcsc"):
                target["aliases"].update(aliases_from(pk.get(field)))

    # 3. BOM CSV: values, footprints, notes, DNP
    info = {}
    for row in bom_rows or []:
        des = row.get("Designators") or row.get("Designator") or row.get("Reference") or ""
        notes = {}
        for chunk in (row.get("Description") or "").split(" | "):
            m = re.match(r"([A-Z]+\d+): (.*)", chunk.strip())
            if m:
                notes[m.group(1)] = m.group(2)
        for ref in expand_refs(des):
            info[ref] = {"value": row.get("Value") or "", "footprint": row.get("Footprint") or "",
                         "note": notes.get(ref, ""), "dnp": bool((row.get("DNP") or "").strip())}

    # 4. config: extra order codes and parts not fitted
    for ref, extra in config.get("aliases", {}).items():
        if ref in line_of:
            line_of[ref]["aliases"].update(a.upper() for a in extra)
    dnp = dict(config.get("dnp", {}))
    for ref, p in on_board.items():
        if ("dnp" in p.get("attrs", []) or info.get(ref, {}).get("dnp")) and ref not in dnp:
            dnp[ref] = "Not fitted (marked DNP)."

    out = []
    for ln in lines:
        if not ln["refs"]:
            continue
        ln["refs"].sort(key=ref_sort)
        first = ln["refs"][0]
        bi = info.get(first, {})
        ln["value"] = bi.get("value") or on_board[first]["value"]
        ln["footprint"] = bi.get("footprint") or on_board[first]["footprint"]
        ln["notes"] = {r: info.get(r, {}).get("note", "") for r in ln["refs"]}
        ln["dnp"] = {r: dnp[r] for r in ln["refs"] if r in dnp}
        ln["side"] = sorted({on_board[r]["side"] for r in ln["refs"]})
        ln["aliases"] = sorted({a for a in ln["aliases"] if len(re.sub(r"[^A-Z0-9]", "", a)) >= 5},
                               key=len, reverse=True)
        ln["key"] = re.sub(r"[^A-Z0-9]", "", ln["mpn"].upper()) or first
        ln["placeable"] = any(r not in ln["dnp"] for r in ln["refs"])
        out.append(ln)
    out.sort(key=lambda ln: ref_sort(ln["refs"][0]))
    return {"lines": out}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("out")
    ap.add_argument("--picks")
    ap.add_argument("--bom")
    ap.add_argument("--config")
    a = ap.parse_args()
    model = json.load(open(a.model))
    picks = json.load(open(a.picks, encoding="utf-8")) if a.picks else None
    bom = list(csv.DictReader(open(a.bom, newline="", encoding="utf-8"))) if a.bom else None
    config = json.load(open(a.config, encoding="utf-8")) if a.config else None
    idx = build(model, picks, bom, config)
    json.dump(idx, open(a.out, "w"), indent=1)
    n = sum(len(ln["refs"]) for ln in idx["lines"])
    print(f"{len(idx['lines'])} lines, {n} refs, {sum(1 for ln in idx['lines'] if not ln['aliases'])} without a part number")


if __name__ == "__main__":
    main()
