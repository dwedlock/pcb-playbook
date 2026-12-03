"""Start a new board folder for pipeline/pcb.py.

    python pipeline/new_board.py <repo>/hardware/<board> [--name <kicad name>] [--outline "W x H"]
                                 [--scope-template <file with the scope template>]

Writes, from pipeline/board_template/:
    board.py                    the board's settings (name, outline, gate recipes, fab notes), read by every engine script
    scripts/design.py           the netlist source (parts wired by pin name), a skeleton
    scripts/placement.py        the placement plan (outline, fixed parts, groups, net classes), a skeleton
    scripts/symbols_<name>.py   the board's own symbols (SYMS), empty
    fp-lib-table, sym-lib-table the board's own libraries only, by ${KIPRJMOD} (no global KiCad table needed)
    SCOPE_<name>.md             the scope template from docs/06-scope-intake.md, as it stands when this runs
    README.md, .gitignore
    <repo>/Hardware Test Reports/<name>_revA.md   the board's hardware test report (engine/hw_tests.py): none yet
and refuses a folder that already has a board.py, a KiCad (or older EAGLE / KiCad 5) design, or any file it would
write. Next: fill SCOPE_<name>.md with the owner, then
python pipeline/pcb.py <board dir> scope-check.

--begun-elsewhere: the board exists already as someone's KiCad project. The folder is still new and empty, and the
scope still comes first; board.py then says BEGUN_ELSEWHERE, and `pcb.py <board dir> next` asks for a copy of their
project after the scope and runs the import (pipeline/README.md, "A board begun elsewhere")."""
import argparse
import datetime
import os
import re
import sys

PIPE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(PIPE, "board_template")
SCOPE_DOC = os.path.join(os.path.dirname(PIPE), "docs", "06-scope-intake.md")
NAME_OK = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


def scope_template(doc):
    """The fenced markdown block under '## Template' in the scope intake doc."""
    t = open(doc, encoding="utf-8").read()
    m = re.search(r"^## Template.*?^```markdown\n(.*?)^```\s*$", t, re.M | re.S)
    if not m:
        raise SystemExit(f"{doc}: no '## Template' section with a ```markdown block")
    return m.group(1)


def lib_tables(bd, name):
    fp = (f'(fp_lib_table\n\t(version 7)\n\t(lib (name "{name}") (type "KiCad") (uri "${{KIPRJMOD}}/{name}.pretty") '
          f'(options "") (descr "this board\'s footprints"))\n)\n')
    sym = (f'(sym_lib_table\n\t(version 7)\n\t(lib (name "{name}") (type "KiCad") (uri "${{KIPRJMOD}}/{name}.kicad_sym") '
           f'(options "") (descr "this board\'s symbols (generated)"))\n)\n')
    for f, text in (("fp-lib-table", fp), ("sym-lib-table", sym)):
        open(os.path.join(bd, f), "w", encoding="utf-8", newline="\n").write(text)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("board_dir")
    ap.add_argument("--name", help="KiCad project name (default: the folder name, '-' made '_')")
    ap.add_argument("--outline", default="50 x 50", help='board outline "W x H" in mm (default "50 x 50")')
    ap.add_argument("--scope-template", default=SCOPE_DOC, help="file holding the scope template (default the "
                    "playbook's docs/06-scope-intake.md)")
    ap.add_argument("--begun-elsewhere", action="store_true", help="the board exists as a KiCad project: after the "
                    "scope, `pcb.py <board dir> import <a copy of it>` reviews it and carries it in")
    a = ap.parse_args(argv)
    bd = os.path.abspath(a.board_dir)
    if os.path.exists(os.path.join(bd, "board.py")):
        raise SystemExit(f"{bd} already has a board.py: new_board.py never overwrites a board")
    design = sorted(f for f in (os.listdir(bd) if os.path.isdir(bd) else [])
                    if f.endswith((".kicad_pro", ".kicad_sch", ".kicad_pcb", ".pro", ".sch", ".brd")))
    if design:
        # a board begun elsewhere: this would overwrite its library tables and README, and the first gate run would
        # write a generated schematic over its own (a friend's half-finished board, 2026-12-02)
        raise SystemExit(f"{bd} already holds a design ({', '.join(design[:4])}): start the board in an empty folder "
                         f"and keep the existing project elsewhere as the reference (pipeline/README.md, \"A board "
                         f"begun elsewhere\")")
    name = a.name or os.path.basename(bd).replace("-", "_")
    if not NAME_OK.match(name):
        raise SystemExit(f"board name {name!r}: letters, digits and '_' only, starting with a letter (it names the "
                         f"KiCad project and the symbols module)")
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)\s*$", a.outline)
    if not m:
        raise SystemExit(f'--outline {a.outline!r}: give "W x H" in mm')
    w, h = m.groups()
    subs = {"__NAME__": name, "__OUTLINE__": f"{w} x {h}", "__W__": w, "__H__": h,
            "__DATE__": datetime.date.today().isoformat()}

    def fill(text):
        for k, v in subs.items():
            text = text.replace(k, v)
        return text

    targets = [fill(os.path.relpath(os.path.join(r, f), TEMPLATE)) for r, _, fs in os.walk(TEMPLATE) for f in fs
               if not f.endswith(".pyc")] + ["fp-lib-table", "sym-lib-table", f"SCOPE_{name}.md"]
    clash = sorted(f for f in targets if os.path.exists(os.path.join(bd, f)))
    if clash:
        raise SystemExit(f"{bd} already has {', '.join(clash)}: new_board.py never overwrites a file (use an empty folder)")
    written = []
    for root, _, files in os.walk(TEMPLATE):
        for f in sorted(files):
            if f.endswith((".pyc",)):
                continue
            src = os.path.join(root, f)
            rel = fill(os.path.relpath(src, TEMPLATE))
            dst = os.path.join(bd, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            open(dst, "w", encoding="utf-8", newline="\n").write(fill(open(src, encoding="utf-8").read()))
            written.append(rel)
    if a.begun_elsewhere:
        with open(os.path.join(bd, "board.py"), "a", encoding="utf-8", newline="\n") as f:
            f.write("\n# ---- a board begun elsewhere (new_board.py --begun-elsewhere): after the scope, `pcb.py <board> next` asks\n"
                    "#      for a COPY of their KiCad project and runs the import review (pipeline/README.md)\n"
                    "BEGUN_ELSEWHERE = True\n")
    lib_tables(bd, name)
    scope = scope_template(a.scope_template).replace("<Board name>", name)
    open(os.path.join(bd, f"SCOPE_{name}.md"), "w", encoding="utf-8", newline="\n").write(scope)
    written += ["fp-lib-table", "sym-lib-table", f"SCOPE_{name}.md"]
    rel = os.path.relpath(bd)
    print(f"new board {name} in {rel}: {', '.join(sorted(written))}")
    sys.path.insert(0, os.path.join(PIPE, "engine"))
    import hw_tests                                    # its hardware test report exists from the first day (none yet)
    hw_tests.do_report(bd)
    print(f"next: fill SCOPE_{name}.md with the owner (and its market review), then\n"
          f"  python {os.path.relpath(os.path.join(PIPE, 'pcb.py'))} {rel} scope-check")
    if a.begun_elsewhere:
        print("begun elsewhere: their files are not needed yet. After the scope is approved, ask for a COPY of the\n"
              "  project (they keep their own saved copy), then: "
              f"python {os.path.relpath(os.path.join(PIPE, 'pcb.py'))} {rel} import <the copy>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
