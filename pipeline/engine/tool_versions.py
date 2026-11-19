"""The versions of the tools a board is built with: this playbook's commit, KiCad, KiCad's python, Freerouting, Java.

    python pipeline/engine/tool_versions.py            # print them as JSON

`stamp()` goes into route/gates.json at the finish stage (key "tools"), so a fab package says which engine and which
KiCad made it: a gate that passed on one KiCad patch release can give other copper on the next (pipeline/README.md, the
gate B rerun note). A probe that cannot run gives None; nothing here ever stops a stage. Standard library only."""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
ENGINE_PATHS = ("pipeline/engine", "pipeline/pcb.py", "pipeline/new_board.py", "pipeline/board_template")


def _out(cmd, timeout=30):
    """stdout + stderr of a command, or None if it cannot run (java -version prints to stderr)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return ((r.stdout or "") + (r.stderr or "")).strip() or None


def playbook_commit(repo=REPO):
    """The playbook's commit, with "+changes" when the engine differs from it. None when `repo` is not the top of a
    git checkout: a playbook copied into another repository's folder must not report that repository's commit."""
    top = _out(["git", "-C", repo, "rev-parse", "--show-toplevel"])
    if not top or os.path.realpath(top.splitlines()[0]) != os.path.realpath(repo):
        return None
    head = _out(["git", "-C", repo, "rev-parse", "HEAD"])
    if not head or not re.fullmatch(r"[0-9a-f]{40}", head.splitlines()[0]):
        return None
    dirty = _out(["git", "-C", repo, "status", "--porcelain", "--untracked-files=all", "--", *ENGINE_PATHS])
    return head.splitlines()[0] + ("+changes" if dirty else "")


def kicad_version(cli=None):
    """kicad-cli's version, for example "10.0.8"."""
    cli = cli or os.environ.get("KICAD_CLI") or _default_cli()
    out = _out([cli, "version"]) if cli else None
    m = re.search(r"\d+\.\d+(\.\d+)?\S*", out or "")
    return m.group(0) if m else None


def _default_cli():
    d = os.environ.get("KICAD_DIR")
    if not d:
        return None
    for name in ("kicad-cli.exe", "kicad-cli"):
        p = os.path.join(d, "bin", name)
        if os.path.exists(p):
            return p
    return None


def kicad_python_version(py=None):
    """pcbnew's version as KiCad's python reports it, for example "10.0.8"; None if pcbnew does not import."""
    py = py or os.environ.get("KICAD_PY")
    out = _out([py, "-c", "import pcbnew; print('PCBNEW ' + pcbnew.Version())"]) if py else None
    m = re.search(r"^PCBNEW (\S+)", out or "", re.M)
    return m.group(1) if m else None


def freerouting_version(jar=None):
    """From the jar's file name (freerouting-2.5.0.jar): starting the jar to ask would open its settings folder."""
    jar = jar or os.environ.get("FREEROUTING_JAR")
    m = re.search(r"(\d+\.\d+(\.\d+)*)", os.path.basename(jar)) if jar else None
    return m.group(1) if m else None


def java_version(java=None):
    """The quoted version in `java -version`, for example "25.0.5"."""
    out = _out([java or os.environ.get("JAVA_EXE") or "java", "-version"])
    m = re.search(r'version "([^"]+)"', out or "")
    return m.group(1) if m else None


def stamp():
    """{"playbook": commit, "kicad": ..., "kicad_python": ..., "freerouting": ..., "java": ..., "python": ...}."""
    return {"playbook": playbook_commit(), "kicad": kicad_version(), "kicad_python": kicad_python_version(),
            "freerouting": freerouting_version(), "java": java_version(),
            "python": ".".join(str(v) for v in sys.version_info[:3])}


def line(tools):
    """One readable line for a README: "KiCad 10.0.8, Freerouting 2.5.0, Java 25.0.5, playbook 34fe35e"."""
    if not tools:
        return ""
    pb = tools.get("playbook")
    parts = [("KiCad", tools.get("kicad")), ("Freerouting", tools.get("freerouting")), ("Java", tools.get("java")),
             ("playbook", (pb[:7] + pb[40:]) if pb else None)]
    return ", ".join(f"{k} {v}" for k, v in parts if v)


if __name__ == "__main__":
    print(json.dumps(stamp(), indent=1))
