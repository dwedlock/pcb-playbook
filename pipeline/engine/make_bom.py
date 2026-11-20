"""BOM for gate A: grouped by part, with LCSC number, JLC Basic/Extended, stock where known, side (from the placed
board), DNP and, on a board with hand-loaded parts, who fits each line (JLC or HAND-LOADED). Writes
gateA/BOM_<name>.csv and prints a summary. System Python (reads gateA/boxes.json for sides)."""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(HERE)
import design

import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

PRJ = BC.PRJ
RES = os.environ.get("RESEARCH_DIR") or BC.path(BC.get("RESEARCH_DIR", "research"))


def research_index():
    idx = {}
    for g in ("power", "radio", "interfaces", "mech", "mcu", "io"):
        p = os.path.join(RES, g + ".json")
        if os.path.exists(p):
            for r in json.load(open(p, encoding="utf-8")):
                if r.get("lcsc"):
                    for code in str(r["lcsc"]).replace(" ", "").split("/"):
                        idx[code] = r
    return idx


def main():
    pas = json.load(open(os.path.join(PRJ, "passives.json"), encoding="utf-8"))
    sides = {}
    bp = os.path.join(PRJ, "gateA", "boxes.json")
    if os.path.exists(bp):
        sides = {b["ref"]: b["side"] for b in json.load(open(bp))}
    idx = research_index()
    # stock: the live JLC figure from the last stock gate run (gateA/STOCK_CHECK.csv, dated in its header)
    live, live_date, price, jlc_basic = {}, "not checked", {}, {}
    sp = os.path.join(PRJ, "gateA", "STOCK_CHECK.csv")
    if os.path.exists(sp):
        rd = list(csv.DictReader(open(sp, encoding="utf-8")))
        col = next((k for k in (rd[0].keys() if rd else []) if k.startswith("Stock ")), None)
        if col:
            live_date = col[6:]
            live = {r["LCSC"]: (r[col], r.get("Source", "")) for r in rd}
            price = {r["LCSC"]: r.get("USD @10", "") for r in rd}           # JLC unit price at 10 off (list 6 item 11)
            jlc_basic = {r["LCSC"]: r.get("Basic", "") for r in rd if r.get("Source") == "JLC"}
    rows = {}
    for ref, p in design.PARTS.items():
        if p.get("no_bom"):
            continue
        lcsc, mpn, basic, stock = p.get("lcsc", ""), p.get("mpn", ""), "", ""
        if ref in pas:
            cls = "Basic" if pas[ref]["basic"] else ("Preferred" if pas[ref].get("preferred") else "Extended")   # Preferred: no fee
            lcsc, mpn, basic, stock = pas[ref]["lcsc"], pas[ref]["mfr"], cls, pas[ref]["stock"]
        elif lcsc in idx:
            r = idx[lcsc]
            basic = "Basic" if r.get("basic") else "Extended"
            stock = r.get("stock", "")
        if not basic and jlc_basic.get(lcsc) in ("True", "False"):
            basic = "Basic" if jlc_basic[lcsc] == "True" else "Extended"
        if lcsc in live:
            stock = f"{live[lcsc][0]} ({live[lcsc][1]})" if live[lcsc][1] and live[lcsc][1] != "JLC" else live[lcsc][0]
        else:
            stock = f"{stock} (mirror, undated)" if stock != "" else ""
        key = (p["value"], p["fp"], lcsc, mpn, bool(p.get("dnp")), bool(p.get("hand")))
        row = rows.setdefault(key, dict(refs=[], value=p["value"], footprint=p["fp"].split(":")[1], lcsc=lcsc, mpn=mpn,
                                        jlc=basic, stock=stock, usd=price.get(lcsc, ""), dnp="DNP" if p.get("dnp") else "",
                                        sides=set(), desc=p["desc"],
                                        by="" if p.get("dnp") else "HAND-LOADED" if p.get("hand") else "JLC"))
        row["refs"].append(ref)
        row["sides"].add({"F": "top", "B": "bottom"}.get(sides.get(ref, "F")))
    hand = any(r["by"] == "HAND-LOADED" for r in rows.values())     # the column only on boards that have them
    out = os.path.join(PRJ, "gateA", f"BOM_{design.BOARD['name']}.csv")
    os.makedirs(os.path.dirname(out), exist_ok=True)   # gate P runs before any gate A folder exists (SPFABR boards)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Qty", "References", "Value", "Footprint", "LCSC", "MPN", "JLC class", f"Stock {live_date} (JLC live; STOCK_CHECK.csv)",
                    f"USD each @10 (JLC {live_date})", "Side", "DNP"] + (["Fitted by"] if hand else []) + ["Description"])
        for r in sorted(rows.values(), key=lambda r: (r["dnp"], r["by"] == "HAND-LOADED", r["refs"][0][0], -len(r["refs"]))):
            w.writerow([len(r["refs"]), " ".join(sorted(r["refs"], key=lambda s: (s.rstrip("0123456789"), int(''.join(c for c in s if c.isdigit()) or 0)))),
                        r["value"], r["footprint"], r["lcsc"], r["mpn"], r["jlc"], r["stock"], r["usd"], "/".join(sorted(r["sides"])),
                        r["dnp"]] + ([r["by"]] if hand else []) + [r["desc"]])
    fitted = [r for r in rows.values() if not r["dnp"]]
    n_parts = sum(len(r["refs"]) for r in fitted)
    ext = {r["lcsc"] for r in fitted if r["jlc"] == "Extended"}
    nolcsc = [r for r in fitted if not r["lcsc"]]
    print(f"BOM: {len(fitted)} lines, {n_parts} fitted parts, {sum(len(r['refs']) for r in rows.values() if r['dnp'])} DNP; "
          f"unique Extended parts {len(ext)}; lines without LCSC number {len(nolcsc)}: {[r['refs'][0] + ' ' + r['value'] for r in nolcsc]}")
    if hand:
        print("HAND-LOADED (not in the JLC BOM or CPL): " + "; ".join(" ".join(r["refs"]) + " " + r["value"]
                                                                        for r in rows.values() if r["by"] == "HAND-LOADED"))
    print("wrote", out)


if __name__ == "__main__":
    main()
