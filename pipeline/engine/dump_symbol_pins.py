"""Print pins (number, name, type, hidden?, x, y) of KiCad library symbols: dump_symbol_pins.py Lib:Name [Lib:Name ...]"""
import os
import sys

import sexp

import toolpaths                              # noqa: E402  (list 9 item 22: tool paths from the environment)
KLIB = __import__("os").path.join(toolpaths.kicad_share(), "symbols")
_cache = {}


def load(lib):
    if lib not in _cache:
        with open(os.path.join(KLIB, lib + ".kicad_sym"), encoding="utf-8") as f:
            _cache[lib] = {s[1]: s for s in sexp.find(sexp.parse(f.read()), "symbol")}
    return _cache[lib]


def pins(lib_id):
    lib, name = lib_id.split(":")
    syms = load(lib)
    s = syms[name]
    ext = sexp.first(s, "extends")
    if ext:
        s = syms[ext[1]]
    out = []
    for sub in sexp.find(s, "symbol"):
        for p in sexp.find(sub, "pin"):
            at = sexp.first(p, "at")
            hide = any(isinstance(x, list) and x[0] == "hide" for x in p) or "hide" in p
            out.append((sexp.first(p, "number")[1], sexp.first(p, "name")[1], p[1], hide, float(at[1]), float(at[2])))
    return out


if __name__ == "__main__":
    for lib_id in sys.argv[1:]:
        ps = pins(lib_id)
        print(f"== {lib_id}: {len(ps)} pins")
        for n, nm, kind, hide, x, y in sorted(ps, key=lambda t: (len(t[0]), t[0])):
            print(f"  {n:>3} {nm:<16} {str(kind):<14} {'HIDDEN' if hide else ''} ({x:g},{y:g})")
