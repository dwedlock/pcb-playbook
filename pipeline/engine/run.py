"""Run one engine script for one board (the model the cs_io board used, without a board name in it).

    PCB_PROJECT=<board dir> python run.py <script> [args...]       (or with KiCad's python for pcbnew scripts)

The board folder's scripts/ (design.py, placement.py, symbols_<name>.py, the board's own checks) goes first on the
path, then this engine folder, so a board module shadows an engine one of the same name; a script the board has in its
own scripts/ runs from there (a board-only check such as an escape check), anything else from the engine.
PCB_LIB and SYMBOLS_MODULE default from the board's board.py. pipeline/pcb.py runs every stage step through here."""
import os
import runpy
import sys

ENGINE = os.path.dirname(os.path.abspath(__file__))


def board_env(prj, env=None):
    """The environment a step of board `prj` runs in: its folder, name, symbols module, module path and temp folder."""
    sys.path.insert(0, ENGINE)
    import board_cfg
    cfg = board_cfg.load(prj)
    env = dict(os.environ if env is None else env)
    tmp = os.path.join(cfg.prj, ".tmp")                   # every temp file of this board stays in its folder
    os.makedirs(tmp, exist_ok=True)
    env.update(PCB_PROJECT=cfg.prj, PCB_LIB=cfg.name, TMPDIR=tmp, TEMP=tmp, TMP=tmp,
               SYMBOLS_MODULE=cfg.get("SYMBOLS_MODULE", f"symbols_{cfg.name}"),
               PYTHONPATH=os.pathsep.join([cfg.scripts, ENGINE]))
    return env


def script_path(prj, name):
    own = os.path.join(prj, "scripts", name + ".py")
    return own if os.path.exists(own) else os.path.join(ENGINE, name + ".py")


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    prj = os.environ.get("PCB_PROJECT")
    if not prj:
        raise SystemExit("set PCB_PROJECT to the board folder (pipeline/pcb.py does)")
    os.environ.update(board_env(prj))
    scripts = os.path.join(os.environ["PCB_PROJECT"], "scripts")
    sys.path[:0] = [scripts, ENGINE]
    name = sys.argv[1]
    sys.argv = [script_path(os.environ["PCB_PROJECT"], name)] + sys.argv[2:]
    runpy.run_path(sys.argv[0], run_name="__main__")


if __name__ == "__main__":
    main()
