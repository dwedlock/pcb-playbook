"""Is this machine ready to run the pipeline? Looks for each tool, prints what it found, and says what to set.

    python pipeline/setup_check.py              # everything, to the fab package
    python pipeline/setup_check.py --for test   # only what `pcb.py <board> test` needs (what CI installs)
    python pipeline/setup_check.py --for gates  # gate A and gate B        --for route   # + Freerouting and Java
    python pipeline/setup_check.py --json       # the same as JSON

It changes nothing: it never installs, downloads or writes a file. Tool paths come from the environment
(engine/toolpaths.py), never from the repo, so each machine sets them once. Where a variable is not set, this script
looks in the usual install folders on Windows, Linux and macOS and prints the line to copy into your shell profile.
Exit code 0 when everything the chosen level needs is there, 1 otherwise. Standard library only, any Python 3.8+."""
import argparse
import glob
import json
import os
import platform
import re
import shutil
import sys

PIPE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(PIPE, "engine"))
import tool_versions as TV      # noqa: E402

LEVELS = ("test", "gates", "route", "fab")
WIN = platform.system() == "Windows"
MAC = platform.system() == "Darwin"
KICAD_MAJOR = 10
JAVA_MIN = 21


def kicad_dirs():
    """Candidate KiCad 10 install folders, newest first (the folder that holds bin/)."""
    if WIN:
        roots = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramW6432", "")]
        found = [d for r in roots if r for d in glob.glob(os.path.join(r, "KiCad", f"{KICAD_MAJOR}.*"))]
        return sorted(set(found), reverse=True)
    if MAC:
        return [p for p in ("/Applications/KiCad/KiCad.app/Contents/MacOS",) if os.path.isdir(p)]
    return [p for p in ("/usr", "/usr/local", "/opt/kicad") if os.path.exists(os.path.join(p, "bin", "kicad-cli"))]


def first(paths):
    return next((p for p in paths if p and os.path.exists(p)), None)


def guess():
    """{variable: path} for what is not in the environment but sits in a usual place."""
    g = {}
    kd = os.environ.get("KICAD_DIR") or first(kicad_dirs())
    if not kd:
        return g
    g["KICAD_DIR"] = kd
    exe = ".exe" if WIN else ""
    if MAC:
        app = os.path.dirname(kd)                                      # .../KiCad.app/Contents
        g["KICAD_CLI"] = first([os.path.join(kd, "kicad-cli")])
        g["KICAD_PY"] = first(glob.glob(os.path.join(app, "Frameworks", "Python.framework", "Versions", "*", "bin",
                                                     "python3")))
        g["KICAD_SHARE"] = first([os.path.join(app, "SharedSupport")])
    else:
        g["KICAD_CLI"] = first([os.path.join(kd, "bin", "kicad-cli" + exe)])
        # Windows: KiCad ships its own python. Linux: pcbnew and wx are installed for the distribution's python3,
        # which is not always the python3 first on PATH (or even /usr/bin/python3), so take the first python that
        # imports both, else the first that imports pcbnew.
        cands = [os.path.join(kd, "bin", "python.exe")] if WIN else (
            ["/usr/bin/python3"] + sorted(p for p in glob.glob("/usr/bin/python3.*") if re.search(r"3\.\d+$", p))
            + [shutil.which("python3") or ""])
        cands = [c for c in dict.fromkeys(cands) if c and os.path.exists(c)]
        has = [c for c in cands if TV.kicad_python_version(c)]
        g["KICAD_PY"] = next((c for c in has if py_has(c, "wx")), first(has) or first(cands))
        g["KICAD_SHARE"] = first([os.path.join(kd, "share", "kicad")])
    return {k: v for k, v in g.items() if v}


def env_or_guess(var, guesses):
    """(value, where): where is "set" (the environment), "found" (a usual place) or None."""
    if os.environ.get(var):
        return os.environ[var], "set"
    if guesses.get(var):
        return guesses[var], "found"
    return None, None


def py_has(py, module):
    out = TV._out([py, "-c", f"import {module}; print('HAS ' + getattr({module}, '__version__', 'yes'))"]) if py else None
    m = re.search(r"^HAS (\S+)", out or "", re.M)
    return m.group(1) if m else None


def checks():
    """[(level, name, ok, detail, fix)] in the order a new machine is set up."""
    g = guess()
    rows = []

    def row(level, name, ok, detail, fix=""):
        rows.append({"level": level, "name": name, "ok": bool(ok), "detail": detail, "fix": "" if ok else fix})

    cli, cli_src = env_or_guess("KICAD_CLI", g)
    kv = TV.kicad_version(cli) if cli else None
    row("test", "KiCad command line (kicad-cli)", kv and kv.split(".")[0] == str(KICAD_MAJOR),
        f"{kv or 'not found'}" + (f" at {cli}" if cli else ""),
        f"install KiCad {KICAD_MAJOR} and set KICAD_DIR to its folder (or KICAD_CLI to kicad-cli itself)")

    py, py_src = env_or_guess("KICAD_PY", g)
    pv = TV.kicad_python_version(py) if py else None
    row("test", "KiCad's python with pcbnew", pv and pv.split(".")[0] == str(KICAD_MAJOR),
        f"pcbnew {pv or 'does not import'}" + (f" in {py}" if py else ""),
        "set KICAD_PY to the python that can `import pcbnew` (Windows: KiCad's bin\\python.exe; Linux: the system "
        "python3 once the kicad package is installed)")
    for mod, pip in (("numpy", "numpy"), ("PIL", "pillow")):
        v = py_has(py, mod) if pv else None
        row("test", f"{mod} in KiCad's python", v, v or "not installed",
            f'"{py or "<KICAD_PY>"}" -m pip install {pip}')

    wx = py_has(py, "wx") if pv else None
    row("gates", "wx in KiCad's python (the Fabrication Toolkit imports it)", wx, wx or "does not import",
        "point KICAD_PY at the python KiCad was built for (Linux: the distribution's own, for example "
        "/usr/bin/python3.12, with the python3-wxgtk4.0 package)")

    share, _ = env_or_guess("KICAD_SHARE", g)
    libs = share and all(os.path.isdir(os.path.join(share, d)) for d in ("footprints", "symbols"))
    row("gates", "KiCad symbol and footprint libraries", libs, share or "KICAD_SHARE not set",
        "set KICAD_SHARE to KiCad's share/kicad folder (it holds footprints/ and symbols/); on Linux install the "
        "kicad-symbols and kicad-footprints packages")

    ft = os.environ.get("FT_PLUGIN_DIR")
    row("gates", "Fabrication Toolkit plugin (JLC BOM, CPL, Gerbers)", ft and os.path.exists(os.path.join(ft, "cli.py")),
        ft or "FT_PLUGIN_DIR not set",
        "install \"Fabrication Toolkit\" from KiCad's Plugin and Content Manager and set FT_PLUGIN_DIR to its folder "
        "(com_github_bennymeg_JLC-Plugin-for-KiCad), or clone github.com/bennymeg/Fabrication-Toolkit and point at "
        "its plugins/ folder")
    ee = os.environ.get("EASYEDA2KICAD") or shutil.which("easyeda2kicad")
    row("gates", "easyeda2kicad (JLC pad and 3D model lookups; needs the internet)", ee, ee or "not on PATH",
        "pip install easyeda2kicad (or set EASYEDA2KICAD to it)")
    pp = shutil.which("pdftoppm")
    row("gates", "Poppler (pdftoppm, for the gate renders)", pp, pp or "not on PATH",
        "install Poppler (Linux: poppler-utils; Windows: a Poppler build on PATH)")

    java = os.environ.get("JAVA_EXE") or shutil.which("java")
    jv = TV.java_version(java) if java else None
    jmajor = int(re.match(r"\d+", jv).group(0)) if jv and re.match(r"\d+", jv) else 0
    row("route", f"Java {JAVA_MIN} or newer", jmajor >= JAVA_MIN, f"{jv or 'not found'}" + (f" at {java}" if java else ""),
        f"install a Java {JAVA_MIN}+ runtime and set JAVA_EXE to java (or put it on PATH)")
    jar = os.environ.get("FREEROUTING_JAR")
    row("route", "Freerouting jar", jar and os.path.isfile(jar),
        (f"{TV.freerouting_version(jar) or 'version not in the file name'} at {jar}" if jar else "FREEROUTING_JAR not set"),
        "download freerouting-2.5.0.jar from github.com/freerouting/freerouting/releases and set FREEROUTING_JAR to it")

    m3 = os.environ.get(f"KICAD{KICAD_MAJOR}_3DMODEL_DIR") or (os.path.join(share, "3dmodels") if share else None)
    has3 = m3 and os.path.isdir(m3) and any(os.scandir(m3))
    row("fab", "KiCad 3D models (bodies in the STEP file and renders)", has3, m3 or "not found",
        f"install KiCad's 3D model package (Linux: kicad-packages3d), or set KICAD{KICAD_MAJOR}_3DMODEL_DIR to a folder "
        "that holds the *.3dshapes folders the board uses. Without them the fab stage still runs and says which "
        "bodies it left out")
    ibom = ft and os.path.join(os.path.dirname(ft), "org_openscopeproject_InteractiveHtmlBom", "generate_interactive_bom.py")
    row("fab", "Interactive HTML BOM plugin (optional)", ibom and os.path.exists(ibom), ibom or "needs FT_PLUGIN_DIR first",
        "install \"Interactive Html Bom\" from KiCad's Plugin and Content Manager (it sits beside the Fabrication "
        "Toolkit); the fab stage skips it when absent")
    git = TV.playbook_commit()
    row("fab", "this playbook is a git checkout (the commit goes into gates.json)", git, git or "not a git checkout",
        "clone the repo with git, not a zip download")

    hints = {k: v for k, v in g.items() if not os.environ.get(k)}
    return rows, hints


OPTIONAL = {"Interactive HTML BOM plugin (optional)", "KiCad 3D models (bodies in the STEP file and renders)",
            "this playbook is a git checkout (the commit goes into gates.json)"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--for", dest="level", choices=LEVELS, default="fab", help="how far you want to run (default: fab)")
    ap.add_argument("--json", action="store_true", help="print the result as JSON")
    a = ap.parse_args(argv)
    rows, hints = checks()
    want = LEVELS[:LEVELS.index(a.level) + 1]
    rows = [r for r in rows if r["level"] in want]
    missing = [r for r in rows if not r["ok"] and r["name"] not in OPTIONAL]
    if a.json:
        print(json.dumps({"level": a.level, "ready": not missing, "checks": rows, "set": hints}, indent=1))
        return 1 if missing else 0
    print(f"pipeline setup check, up to the {a.level} stage ({platform.system()} {platform.machine()}, "
          f"python {platform.python_version()})")
    for r in rows:
        mark = "ok     " if r["ok"] else ("optional" if r["name"] in OPTIONAL else "MISSING")
        print(f"  {mark:8s} [{r['level']:5s}] {r['name']}: {r['detail']}")
        if r["fix"]:
            print(f"           -> {r['fix']}")
    if hints:
        print("\nFound in the usual place but not set in the environment. Set these once per machine:")
        for k, v in hints.items():
            print(f'  setx {k} "{v}"' if WIN else f'  export {k}="{v}"')
    print("\n" + ("READY: nothing needed is missing." if not missing else
                  f"NOT READY: {len(missing)} thing(s) missing for the {a.level} stage."))
    if not missing:
        print("Next: python pipeline/pcb.py pipeline/examples/demo5v test")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
