"""Value against order code: a resistor or capacitor whose LCSC number is typed into design.py must be the part its
value says (docs/02 section 72).

passives.py re-picks a part number when a value changes, but only for parts design.py leaves without one. A part with
`lcsc="C11702"` typed in keeps that number when its value is edited from 1k to 1.1k: the schematic says 1.1k, the BOM
orders the 1k part, and no netlist, ERC or stock check sees it (the stock gate compares the MPN with the LCSC number,
and both are still the old part's).

For every fitted Device:R and Device:C with an LCSC number in design.py:
  - one LCSC number carries one value and one package across the design (no network needed);
  - the fab's own description of that number (jlcsearch.tscircuit.com, then JLC's own parts library; cached in research/value_codes_cache.json so a
    re-run is offline) gives the same resistance or capacitance (1 %), the same package, and for a capacitor a voltage
    rating no lower than the value string asks for.
A mismatch fails the stage: change the order code with the value (or drop the code and let passives.py pick). A number
the mirror does not answer for is listed as NOT CHECKED, never passed silently: check those by hand.

    python value_codes.py            (through pcb.py: gate P, gate A and part-numbers run it)
"""
import datetime
import json
import os
import re
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
API = "https://jlcsearch.tscircuit.com/components/list.json?search="
JLC_API = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"   # JLC's own
MULT = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "": 1.0, "k": 1e3, "K": 1e3, "M": 1e6}


def desc_ohms(desc):
    """'... 1kΩ 50V ...' -> 1000.0; None when the description names no resistance."""
    m = re.search(r"(?<![\w.])(\d+(?:\.\d+)?)\s*([mkKM]?)\s*[ΩΩ]", desc or "")
    return float(m.group(1)) * MULT[m.group(2)] if m else None


def desc_farads(desc):
    m = re.search(r"(?<![\w.])(\d+(?:\.\d+)?)\s*([pnuµμ])F\b", desc or "")
    return float(m.group(1)) * MULT[m.group(2)] if m else None


def desc_volts(desc):
    m = re.search(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(k?)V\b", desc or "")
    return float(m.group(1)) * (1e3 if m.group(2) else 1) if m else None


def want_ohms(value):
    """The design's resistance: passives.parse_res, plus the milliohm spelling shunts use ('5m 1%', '10mR')."""
    import passives as PA
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*m(?![A-Za-z])|^\s*(\d+(?:\.\d+)?)\s*m(?:R|ohm)\b", value)
    return float(m.group(1) or m.group(2)) * 1e-3 if m else PA.parse_res(value)


def judge(kind, value, pkg, rec):
    """Problems (a list of strings) for one part: kind 'R' or 'C', the design's value string and package, and the
    fab's record {'description', 'package'}. An empty list is a pass; None means the record cannot be judged."""
    import passives as PA
    desc, bad = rec.get("description") or "", []
    if kind == "R":
        want, got = want_ohms(value), desc_ohms(desc)
        if want is None or got is None:
            return None
        if abs(want - got) > 0.01 * max(want, 1e-3):
            bad.append(f"value {value} but the order code is a {got:g} ohm part")
    else:
        want, volts = PA.parse_cap(value)
        got = desc_farads(desc)
        if want is None or got is None:
            return None
        if abs(want - got) > 0.01 * want:
            bad.append(f"value {value} but the order code is a {got:.3g} F part")
        rated = desc_volts(desc)
        if volts and rated and rated < volts:
            bad.append(f"value asks for {volts:g} V but the order code is rated {rated:g} V")
    rp = str(rec.get("package") or "")
    if pkg and rp and re.fullmatch(r"\d{4}", rp) and rp != pkg:
        bad.append(f"footprint {pkg} but the order code is a {rp} part")
    return bad


def lookup(lcsc, tries=3):
    for k in range(tries):
        try:
            req = urllib.request.Request(API + lcsc, headers={"User-Agent": "pcb-playbook-stock-check/0.1"})
            with urllib.request.urlopen(req, timeout=40) as r:
                d = json.loads(r.read().decode("utf-8"))
            for c in d.get("components", []):
                if f"C{c['lcsc']}" == lcsc:
                    return {"mfr": c.get("mfr"), "package": c.get("package"), "description": c.get("description"),
                            "date": datetime.date.today().isoformat()}
            return None
        except Exception:
            time.sleep(2 * (k + 1))
    return None


def lookup_jlc(lcsc, tries=3):
    """The same record from JLC's own parts library, for a number the mirror does not carry."""
    body = json.dumps({"keyword": lcsc, "currentPage": 1, "pageSize": 10}).encode()
    for k in range(tries):
        try:
            req = urllib.request.Request(JLC_API, data=body, headers={"User-Agent": "pcb-playbook-stock-check/0.1",
                                                                       "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=40) as r:
                d = json.loads(r.read().decode("utf-8"))
            for c in ((d.get("data") or {}).get("componentPageInfo") or {}).get("list") or []:
                if c.get("componentCode") == lcsc:
                    return {"mfr": c.get("componentModelEn"), "package": c.get("componentSpecificationEn"),
                            "description": c.get("describe"), "date": datetime.date.today().isoformat(), "src": "JLC"}
            return None
        except Exception:
            time.sleep(2 * (k + 1))
    return None


def same_code(parts):
    """Problems where one LCSC number carries two values or two packages in the design."""
    import passives as PA
    seen, bad = {}, []
    for ref, kind, value, pkg, lcsc in parts:
        v = want_ohms(value) if kind == "R" else PA.parse_cap(value)[0]
        first = seen.setdefault(lcsc, (ref, v, pkg, value))
        if v is not None and first[1] is not None and (abs(v - first[1]) > 0.01 * max(abs(v), 1e-15) or pkg != first[2]):
            bad.append(f"{ref} ({value} {pkg}) and {first[0]} ({first[3]} {first[2]}) share order code {lcsc}")
    return bad


def listed(design):
    """[(ref, 'R'|'C', value, package, lcsc)] for the fitted resistors and capacitors design.py gives an LCSC number."""
    import passives as PA
    out = []
    for ref, p in design.PARTS.items():
        kind = p["lib"].split(":")[-1]
        if kind in ("R", "C") and p.get("lcsc") and not p.get("dnp"):
            out.append((ref, kind, p["value"], PA.pkg_of(p["fp"]), p["lcsc"].strip()))
    return out


def main():
    sys.stdout.reconfigure(errors="replace")
    sys.path.append(HERE)
    import design
    import passives as PA
    parts = listed(design)
    cpath = os.path.join(PA.RES, "value_codes_cache.json")
    cache = json.load(open(cpath, encoding="utf-8")) if os.path.exists(cpath) else {}
    bad, unchecked = [f"  FAIL {b}" for b in same_code(parts)], []
    for ref, kind, value, pkg, lcsc in parts:
        if lcsc not in cache:
            rec = lookup(lcsc)
            if not rec or not rec.get("description"):
                rec = lookup_jlc(lcsc) or rec
            if rec:
                cache[lcsc] = rec
        rec = cache.get(lcsc)
        res = judge(kind, value, pkg, rec) if rec else None
        if res is None:
            unchecked.append(f"{ref} {value} {lcsc}")
        for b in res or []:
            bad.append(f"  FAIL {ref} {lcsc}: {b} ({(rec.get('description') or '')[:70]})")
    if cache:
        os.makedirs(PA.RES, exist_ok=True)
        json.dump(cache, open(cpath, "w", encoding="utf-8"), indent=1, sort_keys=True, ensure_ascii=False)
    for b in bad:
        print(b)
    if unchecked:
        print(f"  NOT CHECKED (no description from the parts mirror; check by hand): {', '.join(unchecked[:40])}")
    print(f"value codes: {len(parts)} resistor(s) and capacitor(s) with an order code in design.py, {len(bad)} failing, "
          f"{len(unchecked)} not checked")
    if bad:
        print("  fix: change the order code with the value in design.py, or remove lcsc= and mpn= so passives.py picks")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
