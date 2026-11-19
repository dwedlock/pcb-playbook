"""The board being built, for every engine script: <board dir>/board.py read with defaults.

The engine never names a board. A board folder (PCB_PROJECT, set by pcb.py / run.py) holds board.py with the board's
name, outline, gate recipes and the per-board tables the scripts need (gate B record checks, keep-out counts, power
gate paths, fab notes, ...). A key the board does not set takes the default given where it is read.

    import board_cfg as BC
    BC.PRJ, BC.NAME, BC.SCRIPTS            the board folder, its KiCad project name, its own scripts folder
    BC.get("KEY", default)                 a board.py value
    BC.load(<other board dir>)             another board's config (gate A sets approved together)
    BC.fp_lib_dirs()                       {nickname: .pretty folder}: the board's own library and any it borrows
"""
import importlib.util
import os
import subprocess
import types


def _module(prj):
    path = os.path.join(prj, "board.py")
    if not os.path.exists(path):
        return types.ModuleType("board")
    spec = importlib.util.spec_from_file_location(f"board_{abs(hash(os.path.abspath(prj)))}", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Board:
    """One board folder's configuration."""

    def __init__(self, prj):
        self.prj = os.path.abspath(prj)
        self.mod = _module(self.prj)
        self.name = getattr(self.mod, "NAME", None) or os.path.basename(self.prj)
        self.outline = getattr(self.mod, "OUTLINE", "")
        self.rev = getattr(self.mod, "REV", "A")
        self.scripts = os.path.join(self.prj, "scripts")

    def get(self, key, default=None):
        return getattr(self.mod, key, default)

    def path(self, rel):
        """A path board.py gives relative to the board folder, made absolute."""
        return rel if os.path.isabs(rel) else os.path.normpath(os.path.join(self.prj, rel))

    def root(self):
        """The repository the board lives in (git top level), else the folder two up (repo/hardware/<board>)."""
        r = subprocess.run(["git", "-C", self.prj, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return os.path.normpath(r.stdout.strip())
        return os.path.dirname(os.path.dirname(self.prj))

    def fp_lib_dirs(self):
        """{nickname: .pretty folder} the board's footprints come from: its own <name>.pretty, then board.FP_LIBS
        ({nickname: folder relative to the board}, e.g. a sibling board's library for shared cable headers)."""
        out = {self.name: os.path.join(self.prj, self.name + ".pretty")}
        for nick, rel in (self.get("FP_LIBS") or {}).items():
            out[nick] = self.path(rel)
        return out


def load(prj):
    return Board(prj)


_PRJ = os.environ.get("PCB_PROJECT")
if _PRJ:
    ME = Board(_PRJ)
    PRJ, NAME, OUTLINE, REV, SCRIPTS = ME.prj, os.environ.get("PCB_LIB") or ME.name, ME.outline, ME.rev, ME.scripts
    get = ME.get
    path = ME.path
    fp_lib_dirs = ME.fp_lib_dirs
else:
    def __getattr__(name):        # load() works without a board; the board being built needs PCB_PROJECT
        raise SystemExit(f"board_cfg.{name}: PCB_PROJECT is not set (run engine scripts through pipeline/pcb.py "
                         f"or pipeline/engine/run.py)")
