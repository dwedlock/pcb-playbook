"""Tests for gerber_zip.py (any Python 3, no KiCad): the demo board's real zip passes, and zips with a layer taken out,
a mask with no openings, or the wrong copper count fail.

    python test_gerber_zip.py
"""
import glob
import os
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gerber_zip as G  # noqa: E402

DEMO = sorted(glob.glob(os.path.join(HERE, "..", "examples", "demo5v", "fab", "jlc", "*.zip")))
# the demo board's copper count, from its own zip (rev A had 2 layers, rev B has 4)
N = 2 + (sum(1 for n in zipfile.ZipFile(DEMO[0]).namelist() if n.rsplit(".", 1)[-1][:1] == "g"
             and n.rsplit(".", 1)[-1][1:].isdigit()) if DEMO else 0)       # inner copper: .g1, .g2, ...


def rewrite(src, dst, drop=(), replace=None):
    """A copy of zip src at dst without the members whose names end in `drop`, and with replace(name, data) applied."""
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(dst, "w") as b:
        for n in a.namelist():
            if any(n.endswith(d) for d in drop):
                continue
            data = a.read(n)
            b.writestr(n, replace(n, data) if replace else data)


def test_demo_complete():
    assert DEMO, "the demo board's fab zip is missing"
    assert G.check(DEMO[0], N) == [], G.check(DEMO[0], N)


def test_missing_layers():
    with tempfile.TemporaryDirectory() as d:
        z = os.path.join(d, "z.zip")
        rewrite(DEMO[0], z, drop=("F_Mask.gts", "PTH.drl", "Edge_Cuts.gm1"))
        bad = " | ".join(G.check(z, N))
    assert "top solder mask" in bad and "plated drill" in bad and "outline" in bad, bad
    assert "NPTH" not in bad, "the non-plated file is still there"


def test_mask_without_openings():
    def strip_flashes(name, data):
        if name.endswith(".gts"):
            return b"\n".join(ln for ln in data.split(b"\n") if not (ln.endswith(b"D03*") or ln.endswith(b"D3*")
                                                                     or ln.startswith(b"G36")))
        return data
    with tempfile.TemporaryDirectory() as d:
        z = os.path.join(d, "z.zip")
        rewrite(DEMO[0], z, replace=strip_flashes)
        bad = G.check(z, N)
    assert len(bad) == 1 and "no openings" in bad[0], bad


def test_copper_count():
    bad = G.check(DEMO[0], N + 2)
    assert any(f"inner copper {N}" in b for b in bad) and any(f"inner copper {N + 1}" in b for b in bad), bad
    with tempfile.TemporaryDirectory() as d:
        z = os.path.join(d, "z.zip")
        with zipfile.ZipFile(DEMO[0]) as a, zipfile.ZipFile(z, "w") as b:
            for n in a.namelist():
                b.writestr(n, a.read(n))
            b.writestr(f"demo5v-In{N - 1}.g{N - 1}", b"%FSLAX46Y46*%\nX0Y0D03*\nM02*\n")
        assert any(f"beyond a {N}-layer" in x for x in G.check(z, N))
        assert G.check(z, N, paste=True) != [] and G.check(z, N + 1) == []


def test_no_paste_for_bare_order():
    with tempfile.TemporaryDirectory() as d:
        z = os.path.join(d, "z.zip")
        rewrite(DEMO[0], z, drop=("F_Paste.gtp",))
        assert any("top paste" in b for b in G.check(z, N))
        assert G.check(z, N, paste=False) == []


if __name__ == "__main__":
    bad = 0
    for name, t in list(globals().items()):
        if name.startswith("test_") and callable(t):
            try:
                t()
                print("ok", name)
            except AssertionError as e:
                bad += 1
                print("FAIL", name, e)
    sys.exit(1 if bad else 0)
