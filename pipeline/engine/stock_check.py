"""Stock gate for the fitted BOM (the owner's list 2 item 24): every fitted line's LCSC number is looked up LIVE at JLC
(jlcsearch.tscircuit.com, the JLC parts mirror passives.py uses), and the line fails when
- the stock is below STOCK_MIN (1000), or
- the BOM's MPN is empty or is not the MPN JLC lists for that LCSC number (item 27: MPN and LCSC must be one part).
Writes gateA/STOCK_CHECK.csv (dated) and exits 1 on any failure.

Run: python stock_check.py [BOM.csv]
"""
import csv
import datetime
import json
import os
import re
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.environ.get("PCB_PROJECT") or os.path.dirname(HERE)    # the board folder
JLC_API = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"   # JLC's own
API = "https://jlcsearch.tscircuit.com/components/list.json?search="
LCSC = "https://wmsc.lcsc.com/ftps/wm/product/detail?productCode="     # fallback when the JLC mirror has no hit
STOCK_MIN = 1000
UA = "pcb-playbook-stock-check/0.1"         # says what it is: never pose as a browser


def lookup(lcsc, tries=4):
    for k in range(tries):
        try:
            req = urllib.request.Request(API + lcsc, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.loads(r.read().decode("utf-8"))
            for c in d.get("components", []):
                if f"C{c['lcsc']}" == lcsc:
                    return c
        except Exception:
            pass
        time.sleep(2 * (k + 1))           # empty answers come back under load: retry before calling it 'not found'
    return None


def lookup_jlc(lcsc, tries=4):
    """JLC's parts library (the assembly stock): {'stock', 'mfr', 'brand', 'is_basic', 'src'} or None."""
    body = json.dumps({"keyword": lcsc, "currentPage": 1, "pageSize": 10}).encode()
    for k in range(tries):
        try:
            req = urllib.request.Request(JLC_API, data=body, headers={"User-Agent": UA,
                                                                       "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.loads(r.read().decode("utf-8"))
            for c in ((d.get("data") or {}).get("componentPageInfo") or {}).get("list") or []:
                if c.get("componentCode") == lcsc:
                    return {"stock": c.get("stockCount"), "mfr": c.get("componentModelEn"),
                            "brand": c.get("componentBrandEn"),
                            "is_basic": c.get("componentLibraryType") == "base", "src": "JLC",
                            "price10": price_at(c.get("componentPrices") or [], 10)}
            return None
        except Exception:
            time.sleep(2 * (k + 1))
    return None


def price_at(breaks, qty):
    """JLC's unit price (USD) at `qty` from its price breaks, or '' (list 6 item 11: the BOM carries real prices)."""
    for b in breaks:
        if b.get("startNumber", 0) <= qty and (b.get("endNumber", -1) in (-1, None) or qty <= b["endNumber"]):
            return b.get("productPrice", "")
    return ""


# The owner's calls on lines below the gate, from the board's own board.py:
#   STOCK_WAIVED = {"C123456": "U7 (804 at JLC): stock gate waived for 5 boards (owner, 2026-01-01)"}
# A waiver covers low or missing stock only, never a part number that does not match.
WAIVED = BC.get("STOCK_WAIVED", {})


def lookup_lcsc(lcsc, tries=3):
    """LCSC product API: {'stock', 'mfr', 'brand', 'src'} (LCSC stock: JLC assembly stock tracks it closely)."""
    for k in range(tries):
        try:
            req = urllib.request.Request(LCSC + lcsc, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.loads(r.read().decode("utf-8")).get("result") or {}
            if d.get("productCode") == lcsc:
                return {"stock": d.get("stockNumber"), "mfr": d.get("productModel"), "brand": d.get("brandNameEn"),
                        "is_basic": "", "src": "LCSC"}
        except Exception:
            pass
        time.sleep(2 * (k + 1))
    return None


def norm(m):
    return re.sub(r"[^A-Z0-9]", "", (m or "").upper())


def main(argv):
    sys.stdout.reconfigure(errors="replace")
    import glob
    boms = sorted(glob.glob(os.path.join(CORE, "gateA", "BOM_*.csv")))
    bom = argv[0] if argv else (boms[0] if boms else os.path.join(CORE, "gateA", "BOM.csv"))
    rows = list(csv.DictReader(open(bom, encoding="utf-8")))
    today = datetime.date.today().isoformat()
    out, bad = [], 0
    for r in rows:
        if r.get("DNP"):
            continue
        lcsc = r["LCSC"].strip()
        c = None
        if lcsc:                           # a line with no LCSC number has nothing to look up: it fails at once (an
            c = lookup_jlc(lcsc)           # imported board's BOM can hold dozens, each ~1 min of empty retries)
            if c is None:
                c = lookup(lcsc)
                if c is not None:
                    c["src"] = "JLC mirror (jlcsearch)"
                else:
                    c = lookup_lcsc(lcsc)
            time.sleep(0.3)
        stock = c.get("stock") if c else None
        jmpn = (c.get("mfr") or "") if c else ""
        flags = []
        if not lcsc:
            flags.append("no LCSC number")
        elif c is None:
            flags.append("not found")
        elif (stock or 0) < STOCK_MIN:
            flags.append(f"stock {stock} < {STOCK_MIN}")
        if not r["MPN"].strip():
            flags.append("no MPN")
        elif (c is not None and norm(jmpn) and norm(r["MPN"]) != norm(jmpn) and norm(r["MPN"]) not in norm(jmpn)
              and norm(jmpn) not in norm(r["MPN"])
              and not any(len(norm(t)) >= 4 and norm(jmpn).startswith(norm(t)) for t in r["MPN"].split())):
            # (a BOM MPN may carry the maker's name in front: "BOOMELE 2.54-1*8P" vs JLC's "2.54-1*8PFemale ...")
            flags.append(f"MPN '{r['MPN']}' is not JLC's '{jmpn}'")
        if flags and lcsc in WAIVED and all(f.startswith(("stock", "not found")) for f in flags):
            flags = [f"WAIVED: {WAIVED[lcsc]} ({'; '.join(flags)})"]
            waived = True
        else:
            waived = False
        bad += bool(flags) and not waived
        out.append({"References": r["References"], "Qty": r["Qty"], "LCSC": lcsc, "BOM MPN": r["MPN"], "JLC MPN": jmpn,
                    f"Stock {today}": stock, "Source": c.get("src") if c else "", "Basic": c.get("is_basic") if c else "",
                    "USD @10": c.get("price10", "") if c else "", "Result": "; ".join(flags) or "OK"})
        if flags and not waived:
            print(f"  FAIL {lcsc:10s} {r['References'][:40]:40s} {'; '.join(flags)}")
    path = os.path.join(CORE, "gateA", "STOCK_CHECK.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader(); w.writerows(out)
    print(f"stock gate {today}: {len(out)} fitted lines, {bad} failing (min stock {STOCK_MIN}) -> {path}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
