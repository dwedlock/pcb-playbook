"""Tool locations from the environment (list 9 item 22: no machine paths in the repo). Set them once per machine:

    KICAD_DIR        the KiCad 10 install folder; KICAD_CLI, KICAD_PY and KICAD_SHARE default from it
    FREEROUTING_JAR  Freerouting 2.5 jar          JAVA_EXE   Java 21+ (java on PATH otherwise)
    EASYEDA2KICAD    easyeda2kicad.exe in the project's venv (fetch_3d.py, jlc_cpl.py fetch, build_footprints_io.py)
    NGSPICE_DLL      ngspice.dll (default: KiCad's own, KICAD_DIR/bin)
    FT_PLUGIN_DIR    the Fabrication Toolkit plugin folder (KiCad PCM, com_github_bennymeg_JLC-Plugin-for-KiCad): jlc_cpl.py
    KICAD_PRO_TEMPLATE  a KiCad 10 .kicad_pro to start a new board's project from (make_project.py, once per board)

A missing variable stops the script with a clear message, never a guessed path."""
import os


def need(var, what):
    v = os.environ.get(var)
    if not v:
        raise SystemExit(f"set {var} ({what}): tool paths come from the environment, not the repo")
    return v


def kicad_dir():
    return need("KICAD_DIR", "the KiCad 10 install folder")


EXE = ".exe" if os.name == "nt" else ""        # Linux (the cloud: KICAD_DIR=/usr) has no .exe and no bundled python


def kicad_cli():
    return os.environ.get("KICAD_CLI") or os.path.join(kicad_dir(), "bin", "kicad-cli" + EXE)


def kicad_py():
    return os.environ.get("KICAD_PY") or os.path.join(kicad_dir(), "bin", "python" + EXE if EXE else "python3")


def kicad_share():
    return os.environ.get("KICAD_SHARE") or os.path.join(kicad_dir(), "share", "kicad")


def kicad_footprints():
    return os.environ.get("KICAD_FP_DIR") or os.path.join(kicad_share(), "footprints")


def java_exe():
    return os.environ.get("JAVA_EXE") or "java"


def ngspice_dll():
    return os.environ.get("NGSPICE_DLL") or os.path.join(kicad_dir(), "bin", "ngspice.dll")


def easyeda2kicad():
    return os.environ.get("EASYEDA2KICAD") or "easyeda2kicad"     # on PATH otherwise (the project's venv)


def freerouting_jar():
    return need("FREEROUTING_JAR", "the Freerouting 2.5 jar")


def ft_plugin_dir():
    return need("FT_PLUGIN_DIR", "the Fabrication Toolkit plugin folder, KiCad PCM com_github_bennymeg_JLC-Plugin-for-KiCad")


def kicad_pro_template():
    """KICAD_PRO_TEMPLATE, else the pipeline's own KiCad 10 project (engine/templates/kicad10.kicad_pro: JLC-ready
    settings with no board in it)."""
    if not os.environ.get("KICAD_PRO_TEMPLATE"):
        own = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates", "kicad10.kicad_pro")
        if os.path.exists(own):
            return own
    return need("KICAD_PRO_TEMPLATE", "a KiCad 10 .kicad_pro to copy the settings schema from")
