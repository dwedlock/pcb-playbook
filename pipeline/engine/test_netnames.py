"""Tests for the one net-name helper (lists 5-6): every script compares bare net names through netnames.py.

    python test_netnames.py            the helper, the scan of every script, an import of every script (system python
                                       imports what it can; scripts that need pcbnew are left to KiCad's python)
    <KiCad python> test_netnames.py    all of that (every script imported) plus power_join.join on a raw '/NAME' net,
                                       on a scratch copy of the board loaded through kio (pcbnew.LoadBoard fails headless)

run_gate_a.sh and run_gate_b.sh run it under KiCad's python and stop on a failure.

The scan (AST, every *.py here except netnames.py and this file) fails on:
  - .strip('/') / .lstrip('/') / .rstrip('/') and .replace('/', '') (hand-rolled bare names)
  - .rsplit('/', ...) (a second bare(): use netnames.bare)
  - name[1:] on something named like a net/name, or on GetNetname() (drops the '/' of '/NAME' only)
  - a raw GetNetname() compared with anything but '' (compare NN.bare(...))
  - bare() called with other than one argument (power_patch.py had NN.bare(out.setdefault(name), []), a TypeError on
    every gate B run that no import or name scan saw)
  list 7 item 10.8, the other hand-rolled strips:
  - .removeprefix('/...')
  - .split('/')[-1] (and [1:] / [1] after a split on '/')
  - .partition('/') / .rpartition('/')
  - re.sub() whose pattern has a '/' in it (re.sub(r'^/', '', name), re.sub('.*/', '', name))
  - a '/NAME' literal (or '/' + name) in a comparison: n == '/BAT_F', n in ('/BAT_F', ...), '/' + n in nets
"""
import ast
import glob
import importlib
import io
import contextlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import netnames as NN  # noqa: E402

SKIP_SCAN = {"netnames.py", "test_netnames.py"}
NAMEISH = ("net", "name")


def scripts():
    return sorted(glob.glob(os.path.join(HERE, "*.py")))


def _getnetname(n):
    return isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("GetNetname", "GetShortNetname")


def _bare_call(n):
    f = getattr(n, "func", None)
    return isinstance(n, ast.Call) and ((isinstance(f, ast.Attribute) and f.attr == "bare")
                                        or (isinstance(f, ast.Name) and f.id == "bare"))


def _nameish(n):
    if isinstance(n, ast.Name):
        return n.id in ("n", "nm") or any(k in n.id.lower() for k in NAMEISH)
    if isinstance(n, ast.Attribute):
        return any(k in n.attr.lower() for k in NAMEISH)
    return _getnetname(n)


def _str(n):
    return isinstance(n, ast.Constant) and isinstance(n.value, str)


def _slash_name(n):
    """A '/NAME' net literal ('/BAT_F'). ('/' + name built to look a listed name up among the netlist's real names, as
    netclasses.resolve does, is a resolution, not a comparison of hand-made names: not flagged.)"""
    if _str(n):
        v = n.value
        return len(v) > 1 and v.startswith("/") and "/" not in v[1:] and " " not in v and "." not in v
    return False


def _split_slash(n):
    """x.split('/') / x.rsplit('/')"""
    return (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("split", "rsplit")
            and n.args and _str(n.args[0]) and n.args[0].value == "/")


def scan(path):
    """[(line, problem)] for one file."""
    out = []
    tree = ast.parse(open(path, encoding="utf-8").read(), path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            a = node.args
            if node.func.attr in ("strip", "lstrip", "rstrip") and a and isinstance(a[0], ast.Constant) and a[0].value == "/":
                out.append((node.lineno, f".{node.func.attr}('/')"))
            if (node.func.attr == "replace" and len(a) >= 2 and isinstance(a[0], ast.Constant) and a[0].value == "/"
                    and isinstance(a[1], ast.Constant) and a[1].value == ""):
                out.append((node.lineno, ".replace('/', '')"))
            if node.func.attr == "rsplit" and a and isinstance(a[0], ast.Constant) and a[0].value == "/":
                out.append((node.lineno, ".rsplit('/') (a second bare())"))
            if node.func.attr == "removeprefix" and a and _str(a[0]) and a[0].value.startswith("/"):
                out.append((node.lineno, ".removeprefix('/')"))
            if node.func.attr in ("partition", "rpartition") and a and _str(a[0]) and a[0].value == "/":
                out.append((node.lineno, f".{node.func.attr}('/')"))
            if (node.func.attr == "sub" and isinstance(node.func.value, ast.Name) and node.func.value.id == "re"
                    and a and _str(a[0]) and "/" in a[0].value):
                out.append((node.lineno, "re.sub() on a '/' pattern"))
        if isinstance(node, ast.Subscript) and _split_slash(node.value) and node.value.func.attr == "split":
            s = node.slice
            last = (isinstance(s, ast.UnaryOp) and isinstance(s.op, ast.USub) and isinstance(s.operand, ast.Constant)
                    and s.operand.value == 1) or (isinstance(s, ast.Constant) and s.value in (-1, 1))
            if last or isinstance(s, ast.Slice):
                out.append((node.lineno, ".split('/')[...] (a second bare())"))
        if isinstance(node, ast.Compare):
            sides = [node.left] + list(node.comparators)
            lits = [e for s in sides for e in ([s] if not isinstance(s, (ast.Tuple, ast.List, ast.Set)) else s.elts)]
            if any(_slash_name(e) for e in lits):
                out.append((node.lineno, "'/NAME' literal in a comparison (compare NN.bare names)"))
        if _bare_call(node) and (len(node.args) != 1 or node.keywords):
            out.append((node.lineno, f"bare() called with {len(node.args)} argument(s)"))
        if (isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice) and node.slice.upper is None
                and node.slice.step is None and isinstance(node.slice.lower, ast.Constant) and node.slice.lower.value == 1
                and _nameish(node.value)):
            out.append((node.lineno, "[1:] on a net name"))
        if isinstance(node, ast.Compare):
            sides = [node.left] + list(node.comparators)
            if any(_getnetname(s) for s in sides):
                rest = [s for s in sides if not _getnetname(s)]
                if not all(isinstance(r, ast.Constant) and r.value == "" for r in rest):
                    out.append((node.lineno, "raw GetNetname() comparison"))
    return out


def test_bare():
    assert NN.bare("/BAT_F") == "BAT_F" and NN.bare("BAT_F") == "BAT_F" and NN.bare("/sub/LED_A") == "LED_A"
    assert NN.bare("") == "" and NN.bare(None) == ""


def test_require_names():
    NN.require_names(["BAT_F", "/SOLAR_D"], {"/BAT_F", "SOLAR_D", "GND"})
    try:
        NN.require_names(["BAT_F", "NOPE"], {"/BAT_F"})
    except SystemExit as e:
        assert "NOPE" in str(e)
    else:
        raise AssertionError("require_names passed a missing net")


def test_scan_catches():
    """The scan itself: each pattern it must catch, and the helper call it must pass."""
    import tempfile
    src = ("a = n.lstrip('/')\nb = name.replace('/', '')\nc = net[1:]\nd = p.GetNetname() == 'GND'\n"
           "e = NN.bare(out.setdefault(z.GetNetname()), [])\nf = x.rsplit('/', 1)[-1]\nok = NN.bare(p.GetNetname()) == 'GND'\n"
           "ok2 = p.GetNetname() == ''\n"
           # list 7 item 10.8: lines 9-16 must be flagged, 17-21 not
           "g = n.removeprefix('/')\nh = n.split('/')[-1]\ni = n.partition('/')[2]\nj = re.sub(r'^/', '', n)\n"
           "k = n == '/BAT_F'\nl = n in ('/BAT_F', '/SOLAR_D')\nm = {'/BAT_F'} == s\nq = n.rpartition('/')[-1]\n"
           "ok3 = os.path.join(a, 'b/c')\nok4 = s.split(',')[-1]\nok5 = re.sub(r'\\s+', ' ', t)\nok6 = path == './x'\n"
           "ok7 = '/' + n in nets\n")
    p = os.path.join(tempfile.mkdtemp(), "t.py")
    open(p, "w").write(src)
    got = {ln for ln, _ in scan(p)}
    want = {1, 2, 3, 4, 5, 6} | set(range(9, 17))
    assert got == want, f"scan missed {sorted(want - got)} or over-flagged {sorted(got - want)}"


def test_scripts_use_helper():
    bad = []
    for p in scripts():
        if os.path.basename(p) in SKIP_SCAN:
            continue
        bad += [f"{os.path.basename(p)}:{ln}: {what}" for ln, what in scan(p)]
    assert not bad, "hand-rolled net-name handling:\n  " + "\n  ".join(bad)


def test_import_all():
    """Import every script once (a script that cannot even import fails here, not half-way through a gate B run).
    Without pcbnew (system python) the scripts that need it are listed as skipped."""
    try:
        import pcbnew  # noqa: F401
        have_pcbnew = True
    except ImportError:
        have_pcbnew = False
    bad, skipped = [], []
    for p in scripts():
        m = os.path.splitext(os.path.basename(p))[0]
        if m == "test_netnames":
            continue
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                importlib.import_module(m)
        except ImportError as e:
            if not have_pcbnew and "pcbnew" in str(e):
                skipped.append(m)
            else:
                bad.append(f"{m}: {type(e).__name__}: {e}")
        except BaseException as e:            # SystemExit at import is a failure too
            bad.append(f"{m}: {type(e).__name__}: {e}")
    assert not bad, "scripts that do not import:\n  " + "\n  ".join(bad)
    if skipped:
        print(f"  (no pcbnew: {len(skipped)} scripts not imported here: {', '.join(skipped)})")


def test_join_raw_name():
    """power_join.join must accept '/NAME' (route_scripted passed raw DRC names and all 39 joins failed)."""
    import shutil
    import tempfile
    import pcbnew
    import kio
    import power_join as PJ
    src = os.path.join(os.environ["PCB_PROJECT"], os.environ.get("PCB_LIB", os.path.basename(os.environ["PCB_PROJECT"])) + ".kicad_pcb")
    tmp = os.path.join(tempfile.mkdtemp(), "t.kicad_pcb")
    shutil.copyfile(src, tmp)
    b = kio.load_board(tmp)
    nets = {}                        # top-side SMD pads of local ('/NAME') two-pad nets
    for fp in b.GetFootprints():
        for p in fp.Pads():
            n = p.GetNetname()
            if n.startswith("/") and p.IsOnLayer(pcbnew.F_Cu) and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                nets.setdefault(n, []).append((pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y), "pad"))
    cands = sorted((abs(ps[0][0] - ps[1][0]) + abs(ps[0][1] - ps[1][1]), n, ps) for n, ps in nets.items() if len(ps) == 2)
    PJ.W, PJ.CLR, PJ.LAYERS, PJ.VIA_COST, PJ.STEP = 0.15, 0.15, (pcbnew.F_Cu, pcbnew.F_Cu), 1e9, 0.05
    PJ.EXTRA = []
    n = None
    for d, n, (a, c) in [x for x in cands if 1.0 < x[0] < 4.0][:12]:   # first pair the bare name routes ...
        if PJ.join(b, NN.bare(n), a, c, []):
            break
    else:
        raise AssertionError("no test pair routes")
    b = kio.load_board(tmp)                                            # ... must route the same from '/NAME'
    assert PJ.join(b, n, a, c, []), f"join failed on raw name {n}"
    print(f"  join on raw '{n}' ok")


if __name__ == "__main__":
    tests = [test_bare, test_require_names, test_scan_catches, test_scripts_use_helper, test_import_all]
    try:
        import pcbnew  # noqa: F401
        tests.append(test_join_raw_name)
    except ImportError:
        print("(no pcbnew: skipping the join test)")
    failed = 0
    for t in tests:
        try:
            t()
            print("ok", t.__name__)
        except AssertionError as e:
            failed += 1
            print("FAIL", t.__name__, e)
    if failed:
        raise SystemExit(f"test_netnames: {failed} test(s) failed")
