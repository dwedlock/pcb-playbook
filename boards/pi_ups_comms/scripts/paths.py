"""Machine paths for the generators: the project folder is the repo itself, KiCad's libraries come from KICAD_SHARE.

KICAD_SHARE is the KiCad 'share/kicad' folder (set on the owner's PC; /usr/share/kicad on Linux). The old hard-coded
Windows paths stay as the fallback so a run on the PC needs no new setting.
"""
import os

PRJ = os.environ.get("MOTHER_HAT_DIR") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(PRJ, "ref")
_WIN_SHARE = r"C:\Program Files\KiCad\10.0\share\kicad"
KICAD_SHARE = os.environ.get("KICAD_SHARE") or (_WIN_SHARE if os.name == "nt" else "/usr/share/kicad")
KFP = os.path.join(KICAD_SHARE, "footprints")
KLIB = os.path.join(KICAD_SHARE, "symbols")
