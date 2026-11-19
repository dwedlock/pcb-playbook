"""Tests for the paged schematic (gen_sch_pages.py), drawn from the board this test runs on into a temporary folder:
  1. two runs write the same bytes (nothing is placed by chance);
  2. KiCad's own netlist of the drawing equals design.py pin for pin (check_netlist.py: no open, no short, and a net
     that is two nets on two pages counts as open);
  3. ERC has no error;
  4. every part of design.py is on exactly one page, and sch_pages.json lists the page files that exist;
  5. a paged net name ('/<page>/NAME') is found by its bare name (netclasses.resolve), and a bare name two pages
     share is not guessed.
The board's own files are not touched (SCH_OUT).
    python test_sch_pages.py        (KiCad's python with the board's environment; pcb.py test runs it)"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def draw(out):
    env = dict(os.environ, SCH_OUT=out)
    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "gen_sch_pages.py")], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return {os.path.basename(f): open(f, "rb").read() for f in sorted(glob.glob(os.path.join(out, "*")))}


def main():
    import toolpaths
    from design import PARTS, BOARD
    import netclasses
    name = BOARD["name"]
    a, b = tempfile.mkdtemp(prefix="sch_pages_a_"), tempfile.mkdtemp(prefix="sch_pages_b_")
    fa, fb = draw(a), draw(b)
    assert fa == fb, [k for k in fa if fa[k] != fb.get(k)]
    print("ok   two runs write the same files")

    cli, root, net = toolpaths.kicad_cli(), os.path.join(a, f"{name}.kicad_sch"), os.path.join(a, f"{name}.net")
    r = subprocess.run([cli, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", net, root], capture_output=True, text=True)
    assert os.path.exists(net), r.stdout + r.stderr
    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "check_netlist.py"), net], capture_output=True, text=True)
    assert r.returncode == 0 and re.search(r"checked: OK", r.stdout), r.stdout + r.stderr
    print("ok   netlist equals design.py:", r.stdout.strip().splitlines()[-1])

    erc = os.path.join(a, "erc.json")
    subprocess.run([cli, "sch", "erc", "--format", "json", "--severity-all", "-o", erc, root], capture_output=True, text=True)
    errs = [v for s in json.load(open(erc, encoding="utf-8"))["sheets"] for v in s["violations"] if v["severity"] == "error"]
    assert not errs, errs[:5]
    print("ok   ERC: 0 errors")

    pages = json.load(open(os.path.join(a, "sch_pages.json"), encoding="utf-8"))["pages"]
    assert pages and all(os.path.exists(os.path.join(a, p)) for p in pages)
    seen = {}
    for p in pages:                                               # placed symbols only (their instance block names the ref)
        t = open(os.path.join(a, p), encoding="utf-8").read()
        for ref in re.findall(r'\(path\s+"[^"]+"\s+\(reference\s+"([^"#][^"]*)"\)', t):
            seen.setdefault(ref, []).append(p)
    assert set(seen) == set(PARTS), sorted(set(PARTS) ^ set(seen))[:10]
    assert all(len(v) == 1 for v in seen.values()), [r for r, v in seen.items() if len(v) > 1][:10]
    print(f"ok   {len(PARTS)} parts, each on one of {len(pages)} pages")

    paged, local = "/".join(("", "usb_1", "CC1")), "/".join(("", "OLD"))
    nets = {paged: "Default", "VBUS": "Power", "/".join(("", "a", "X")): "Default", "/".join(("", "b", "X")): "Default",
            local: "Default"}
    got = {n: netclasses.resolve(n, nets) for n in ("CC1", "VBUS", "OLD", "X", "NOPE")}
    assert got == {"CC1": paged, "VBUS": "VBUS", "OLD": local, "X": None, "NOPE": None}, got
    print("ok   paged net names resolve by bare name; an ambiguous one does not")
    print("test_sch_pages: all passed")


if __name__ == "__main__":
    main()
