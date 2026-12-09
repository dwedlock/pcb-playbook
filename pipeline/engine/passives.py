"""Pick a JLC/LCSC part number for every resistor and capacitor in design.py (Basic parts first, then JLC's Preferred
Extended parts, which carry no extended-part fee, then the most stocked).

Values are parsed from the design's value strings: resistors '10k', '4.99k 1%', '0R'; capacitors '100nF 16V', '22uF 10V'.
Lookups go to jlcsearch.tscircuit.com and are cached in research/passives_cache.json (date-stamped) so a re-run is offline.
Usage: python passives.py   -> fills research/passives.json {ref: {lcsc, mfr, stock, basic, desc}} and prints misses.
"""
import json
import os
import re
import sys
import urllib.request

import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

HERE = os.path.dirname(os.path.abspath(__file__))
# the board's research folder (board.py RESEARCH_DIR, relative to the board; a board can share a sibling's cache)
RES = os.environ.get("RESEARCH_DIR") or BC.path(BC.get("RESEARCH_DIR", "research"))
CACHE = os.path.join(RES, "passives_cache.json")
API = "https://jlcsearch.tscircuit.com"
PKG = {"0201": "0201", "0402": "0402", "0603": "0603", "0805": "0805", "1206": "1206", "1210": "1210", "2512": "2512"}
MULT = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "": 1.0, "k": 1e3, "M": 1e6, "R": 1.0}


def parse_res(val):
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*([kKMR]?)(\d*)", val)
    if not m:
        return None
    a, unit, frac = m.groups()
    v = float(a + ("." + frac if frac else ""))
    return v * {"k": 1e3, "K": 1e3, "M": 1e6, "R": 1.0, "": 1.0}[unit]


def parse_cap(val):
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*([pnuµ])F", val)
    if not m:
        return None, None
    c = float(m.group(1)) * MULT[m.group(2)]
    v = re.search(r"(\d+(?:\.\d+)?)\s*V\b", val)
    return c, (float(v.group(1)) if v else None)


def pkg_of(fp):
    m = re.search(r"_(" + "|".join(PKG) + r")_", fp)
    return m.group(1) if m else None


def skipped(parts):
    """[(ref, value, footprint)]: resistors and capacitors with no order code that the lookup cannot size (a package
    outside PKG), so nothing checks their stock. Before 2026-12-09 these were passed over without a word: a board of
    0201 parts reported "0 missing" with none of them looked up."""
    out = []
    for ref, p in parts.items():
        if p.get("lcsc") or p.get("dnp"):
            continue
        if p["lib"].split(":")[1] in ("R", "C") and not pkg_of(p["fp"]):
            out.append((ref, p["value"], p["fp"].split(":")[-1]))
    return out


STOCK_MIN = 1000          # JLC stock gate (the owner's list 2 item 24)


def get(url, cache):
    """One mirror query, cached. The mirror answers some queries with a passing HTTP 500 (cs_satpower 2026-11-08: the
    same query read fine a minute later), so a server error or a dropped connection is retried after 2, 4, 8 s."""
    if url in cache:
        return cache[url]
    import time
    import urllib.error
    for wait in (2, 4, 8, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "pcb-playbook-stock-check/0.1"}), timeout=60) as r:
                data = json.loads(r.read().decode("utf-8"))
            break
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            if wait is None or (isinstance(e, urllib.error.HTTPError) and e.code < 500):
                raise
            time.sleep(wait)
    cache[url] = data
    return data


def jlc_stock(lcsc, cache):
    """Live JLC assembly stock for an Extended pick (the mirror's stock lags): cached per LCSC number and day."""
    import datetime
    key = f"jlc:{lcsc}:{datetime.date.today().isoformat()}"
    if key not in cache:
        from stock_check import lookup_jlc
        c = lookup_jlc(lcsc)
        cache[key] = c.get("stock") if c else None
    return cache[key] or 0


def _mirror_ok(r):
    """The mirror's own stock passes the gate, or it has none (since 2026-10 it often reports stock None: the live
    JLC check in _first_stocked decides those)."""
    return r.get("stock") is None or (r.get("in_stock") and r["stock"] >= STOCK_MIN)


def _first_stocked(rows, basic, cache):
    """Basic parts are always stocked at JLC; an Extended candidate, or any part the mirror shows no stock for, must
    show >= STOCK_MIN live. Sets the row's stock to the live count where it was checked."""
    for r in rows:
        if basic == "true" and r.get("stock") is not None:
            return r
        live = jlc_stock(f"C{r['lcsc']}", cache)
        if live >= STOCK_MIN:
            return dict(r, stock=live)
    return None


def parse_tol(val):
    """'10k 0.1%' -> 0.001; None when the value names no tolerance."""
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", val)
    return float(m.group(1)) / 100 if m else None


def pick_res(ohms, pkg, cache, tol=None):
    for basic in ("true", "false"):
        d = get(f"{API}/resistors/list.json?resistance={int(ohms) if float(ohms).is_integer() else ohms}&package={pkg}&is_basic={basic}", cache)   # not :g (1e+06: the + reads as a space), not :.0f (0.13 R)
        rows = [r for r in d.get("resistors", []) if _mirror_ok(r) and abs(r["resistance"] - ohms) < 1e-6 * max(1, ohms)
                and (tol is None or (r.get("tolerance_fraction") or 1) <= tol * 1.0001)]   # '0.1%' must not get 1 %
        if rows:   # Preferred first (no extended-part fee), then 1 % or better, then the most stocked
            r = _first_stocked(sorted(rows, key=lambda r: (not r.get("is_preferred"), (r.get("tolerance_fraction") or 1) > 0.01,
                                                           -(r.get("stock") or 0)))[:8], basic, cache)
            if r is None:
                continue
            return dict(lcsc=f"C{r['lcsc']}", mfr=r["mfr"], stock=r["stock"], basic=r["is_basic"],
                        preferred=bool(r.get("is_preferred")), desc=f"{ohms:g} ohm {pkg} tol {r.get('tolerance_fraction')}")
    return None


def pick_cap(farads, volts, pkg, cache):
    for basic in ("true", "false"):
        d = get(f"{API}/capacitors/list.json?capacitance={farads:.3e}&package={pkg}&is_basic={basic}", cache)
        rows = [c for c in d.get("capacitors", []) if _mirror_ok(c)
                and abs(c["capacitance_farads"] - farads) < 0.02 * farads
                and (volts is None or (c.get("voltage_rating") or 0) >= volts)
                and (c.get("temperature_coefficient") in ("X7R", "X5R", "C0G", "NP0", "X6S", "X7S", None))]
        if rows:
            # Preferred first (no extended-part fee), then X7R/C0G, then the voltage closest above the need, then stock
            def key(c):
                tc = c.get("temperature_coefficient") or ""
                return (not c.get("is_preferred"), tc not in ("X7R", "C0G", "NP0"), (c.get("voltage_rating") or 99), -(c.get("stock") or 0))
            c = _first_stocked(sorted(rows, key=key)[:8], basic, cache)
            if c is None:
                continue
            return dict(lcsc=f"C{c['lcsc']}", mfr=c["mfr"], stock=c["stock"], basic=c["is_basic"],
                        preferred=bool(c.get("is_preferred")), desc=f"{farads:.3g} F {c.get('voltage_rating')} V {c.get('temperature_coefficient')} {pkg}")
    return None


def main():
    sys.path.append(HERE)
    import design
    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    prj = os.environ.get("PCB_PROJECT", os.path.dirname(HERE))
    # list 4 item 8: an approved board must not change LCSC numbers because the parts mirror changed (another day,
    # offline): reuse the existing pick for the same part (role) with the same value and package unless --repick
    repick = "--repick" in sys.argv
    old = {}
    op = os.path.join(prj, "passives.json")
    if os.path.exists(op) and not repick:
        for r_, v_ in json.load(open(op, encoding="utf-8")).items():
            old[v_.get("role") or design.PARTS.get(r_, {}).get("role")] = v_
    out, miss = {}, []
    for ref, p in design.PARTS.items():
        if p.get("lcsc") or p.get("dnp"):
            continue
        name = p["lib"].split(":")[1]
        pkg = pkg_of(p["fp"])
        prev = old.get(p.get("role"))
        if prev and prev.get("key") == f"{p['value']}|{pkg}":
            out[ref] = prev
            continue
        if name == "R" and pkg:
            ohms = parse_res(p["value"])
            got = pick_res(ohms, pkg, cache, parse_tol(p["value"])) if ohms is not None else None
        elif name == "C" and pkg:
            f, v = parse_cap(p["value"])
            got = pick_cap(f, v, pkg, cache) if f else None
        else:
            continue
        if got:
            got.update(role=p.get("role"), key=f"{p['value']}|{pkg}")
            out[ref] = got
        else:
            miss.append((ref, p["value"], pkg))
    os.makedirs(RES, exist_ok=True)
    json.dump(cache, open(CACHE, "w", encoding="utf-8"), indent=0)
    json.dump(out, open(os.path.join(prj, "passives.json"), "w", encoding="utf-8"), indent=1)
    ext = [r for r, v in out.items() if not v["basic"] and not v.get("preferred")]
    pref = [r for r, v in out.items() if not v["basic"] and v.get("preferred")]
    print(f"passives: {len(out)} matched ({len(out) - len(ext) - len(pref)} Basic, {len(pref)} Preferred, {len(ext)} Extended), "
          f"{len(miss)} missing")
    skip = skipped(design.PARTS)
    if skip:
        print(f"passives: {len(skip)} resistor(s) / capacitor(s) NOT LOOKED UP (package not one of {', '.join(PKG)}): "
              "give each an lcsc code in design.py, or add the package to passives.PKG")
        for m in skip[:40]:
            print("  NOT LOOKED UP", m)
    for m in miss:
        print("  MISSING", m)
    for r in ext:
        print("  extended", r, design.PARTS[r]["value"], out[r]["lcsc"])


if __name__ == "__main__":
    main()
