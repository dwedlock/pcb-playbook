"""fab/SHOPPING_LIST.md for one board: the parts the owner buys himself (the owner, 2026-10-18 19:56Z: "include in each fab
folder a shopping list of parts that I need to order. Preference will be digikey or mouser"). Run by the fab stage
(pipeline/pcb.py <board> fab) before fab_readme.py. Nothing is looked up online, put in a cart or ordered.

    python fab_shopping.py <board dir> [<board name>]

The lines: the board's consigned parts (board.FAB_CONSIGNED: the owner buys them and sends them to the fab), its
hand-fit parts (board.FAB_HAND_FIT, {ref: why} or a list: the fab does not load them), and every fitted BOM line with
no LCSC number (the fab cannot source it). The parts come from gateA/BOM_<name>.csv (make_bom.py).

Distributor sites are read by people (docs/02 section 27: DigiKey asks for a human check, Mouser refuses lookups after
a few dozen parts), so the lists are keyed by manufacturer part number for each site's BOM upload, which shows live
stock and price to the person: shopping_digikey.csv and shopping_mouser.csv carry every line, shopping_lcsc.csv the
lines with an LCSC number (the exact part the fab uses, for parts neither western distributor carries). Quantity:
board.FAB_QTY boards (default 5) plus 10 %, at least 2 extra for small parts. The price is the fab's unit price from
the BOM (an estimate: the distributor's own price shows on upload)."""
import csv
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board_cfg                               # noqa: E402

SMALL = re.compile(r"^(R|C|L|FB|D|Q|TH|LED)\d")
REF = re.compile(r"[A-Z]+[0-9]+")


def qty_for(refs, boards):
    need = len(refs) * boards
    extra = math.ceil(need * 0.10)
    if all(SMALL.match(r) for r in refs):
        extra = max(extra, 2)
    return need, need + extra


def refs_of(entries):
    """{ref: why} from a board.py list or dict; a list item is a ref, or a sentence that starts with one."""
    if isinstance(entries, dict):
        return {str(k): str(v) for k, v in entries.items()}
    out = {}
    for e in entries or []:
        m = REF.match(str(e).strip())
        if m:
            out[m.group(0)] = "" if m.group(0) == str(e).strip() else str(e)
    return out


def col(row, prefix):
    k = next((k for k in row if k and k.startswith(prefix)), None)
    return (row.get(k) or "").strip() if k else ""


def lines(bom, consigned, hand):
    """[{refs, value, footprint, lcsc, mpn, manufacturer, usd, why}] the owner buys."""
    out = []
    for r in csv.DictReader(open(bom, encoding="utf-8")):
        if col(r, "DNP"):
            continue
        refs = col(r, "References").split()
        lcsc, mpn = col(r, "LCSC"), col(r, "MPN")
        base = dict(value=col(r, "Value"), footprint=col(r, "Footprint"), lcsc=lcsc, mpn=mpn,
                    manufacturer=col(r, "Manufacturer"), usd=col(r, "USD each"))
        groups = {}
        for ref in refs:
            if ref in consigned:
                why = "consigned: you buy it and send it to the fab, the fab fits it"
                note = consigned[ref]
            elif ref in hand:
                why, note = "you fit it by hand", hand[ref]
            elif not lcsc:
                why, note = "the fab cannot source it (no LCSC number): you buy it and fit it or consign it", ""
            else:
                continue
            groups.setdefault((why, note), []).append(ref)
        for (why, note), rr in groups.items():
            out.append(dict(base, refs=rr, why=why + (f" ({note})" if note else "")))
    return out


def main():
    bd = os.path.abspath(sys.argv[1])
    cfg = board_cfg.load(bd)
    name = sys.argv[2] if len(sys.argv) > 2 else cfg.name
    owner = cfg.get("OWNER", "the owner")
    boards = int(cfg.get("FAB_QTY", 5))
    fab = os.path.join(bd, "fab")
    os.makedirs(fab, exist_ok=True)
    bom = os.path.join(bd, "gateA", f"BOM_{name}.csv")
    if not os.path.exists(bom):
        print(f"shopping list: no {os.path.relpath(bom, bd)} (make_bom.py at gate A); not written")
        return 1
    consigned, hand = refs_of(cfg.get("FAB_CONSIGNED", [])), refs_of(cfg.get("FAB_HAND_FIT", {}))
    rows = lines(bom, consigned, hand)
    missing = sorted((set(consigned) | set(hand)) - {r for x in rows for r in x["refs"]})
    for r in rows:
        r["need"], r["qty"] = qty_for(r["refs"], boards)
        try:
            r["line"] = round(float(r["usd"]) * r["qty"], 2)
        except ValueError:
            r["line"] = None
    tot = sum(r["line"] or 0 for r in rows)
    L = [f"# {name} rev {cfg.rev}: shopping list ({boards} boards + spares)", "",
         f"The parts this package leaves to {owner}: consigned parts (sent to the fab, which fits them), hand-fit parts, "
         "and parts the fab cannot source. Nothing has been looked up online, put in a cart or ordered.", "",
         "- **DigiKey first, then Mouser.** Upload `shopping_digikey.csv` to DigiKey's BOM Manager or "
         "`shopping_mouser.csv` to Mouser's BOM import: both are keyed by manufacturer part number and show live "
         "stock and price.",
         "- **LCSC** for a part neither carries (Chinese-brand parts): `shopping_lcsc.csv`, the exact part the fab "
         "uses.",
         f"- Quantity: {boards} boards' worth plus 10 %, at least 2 extra for small parts. Unit $ is the fab's price "
         "from the gate A BOM, an estimate.", ""]
    if missing:
        L += [f"**Not in the BOM** (board.py names them, gateA/BOM_{name}.csv does not): {', '.join(missing)}.", ""]
    if not rows:
        L += ["Nothing to buy: the fab sources and loads every part.", ""]
    else:
        L += [f"**{len(rows)} line(s), about US${tot:.2f}.**", "",
              "| Refs | MPN | Manufacturer | Value | LCSC | Qty | Unit $ (est.) | Line $ | Why |",
              "|---|---|---|---|---|---:|---:|---:|---|"]
        for r in rows:
            mpn = r["mpn"] or "**no MPN: find one before ordering**"
            line = "" if r["line"] is None else f"{r['line']:.2f}"
            L.append(f"| {' '.join(r['refs'])} | {mpn} | {r['manufacturer']} | {r['value']} | {r['lcsc']} | {r['qty']} | "
                     f"{r['usd']} | {line} | {r['why']} |")
    open(os.path.join(fab, "SHOPPING_LIST.md"), "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    with open(os.path.join(fab, "shopping_digikey.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Manufacturer Part Number", "Manufacturer", "Quantity", "Customer Reference"])
        for r in rows:
            w.writerow([r["mpn"], r["manufacturer"], r["qty"], " ".join(r["refs"])])
    with open(os.path.join(fab, "shopping_mouser.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Mouser Part Number", "Mfr Part Number", "Manufacturer", "Quantity", "Customer Part Number"])
        for r in rows:
            w.writerow(["", r["mpn"], r["manufacturer"], r["qty"], " ".join(r["refs"])])
    with open(os.path.join(fab, "shopping_lcsc.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["LCSC Part Number", "Manufacture Part Number", "Manufacturer", "Quantity", "Customer NO."])
        for r in rows:
            if r["lcsc"]:
                w.writerow([r["lcsc"], r["mpn"], r["manufacturer"], r["qty"], " ".join(r["refs"])])
    nompn = [r["refs"][0] for r in rows if not r["mpn"]]
    print(f"shopping list: {len(rows)} line(s), about US${tot:.2f} (fab/SHOPPING_LIST.md)" +
          (f"; no MPN: {nompn}" if nompn else "") + (f"; not in the BOM: {missing}" if missing else ""))
    return 1 if nompn or missing else 0


if __name__ == "__main__":
    sys.exit(main())
