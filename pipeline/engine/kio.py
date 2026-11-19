"""Board loading for headless KiCad 10 scripts: pcbnew.LoadBoard() needs the GUI's Pgm() (it returns None and asserts
when run from KiCad's bundled python.exe), so read the file through the KiCad s-expression IO plugin instead."""
import pcbnew


def load_board(path):
    io = pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP)
    b = io.LoadBoard(path, None)
    if b is None:
        raise SystemExit(f"could not load {path}")
    return b


def save_board(path, b):
    io = pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP)
    io.SaveBoard(path, b, None)
