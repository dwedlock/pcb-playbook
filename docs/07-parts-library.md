# A parts library that the boards keep up to date

`kb/parts/` holds research notes. A parts library holds the finished, placeable things: the symbol and footprint exactly as
used on a board, the 3D model, the datasheet and vendor drawings, the scripts that drew them, and a record of how far each part
has been proven. Keep it in its own **private** repo: it holds vendor PDFs. The tools are in `toolkit/parts_library/`
(standard-library Python, kicad-cli 10).

## Shape

| Path | What |
|---|---|
| `symbols/<lib>.kicad_sym` | Every symbol a board uses, taken from the schematic's `lib_symbols` cache (exactly as placed). Stock ones are renamed `<Lib>_<Name>`. A symbol placed on one footprint everywhere gets that footprint as its default. |
| `footprints/<lib>.pretty`, `footprints/<lib>_stock.pretty` | Your footprints, and KiCad stock ones **frozen as used** so a KiCad upgrade cannot change a proven footprint. Model paths are rewritten to `${<LIB>}/3dmodels/`. |
| `3dmodels/`, `datasheets/` | Copied in; datasheets deduplicated by SHA-256 with an `INDEX.json` (hash, source, boards). |
| `parts/<symbol>__<footprint>.json` | The source of truth: MPN, maker, datasheet files, verification evidence, stock rows, notes, the boards and refs that use it, errata, history. |
| `boards.json`, `LOG.md` | Board life cycle (designed, ordered, assembled, tested) and an append-only log of every change. |
| `CATALOG.md`, `catalog.html`, `ERRATA.md`, `previews/` | Generated views (kicad-cli SVG previews). |
| `tools/drawing/` | The generic drawing toolkit and each board's footprint/symbol generators with the pad data they extracted. |

## Rules that make it trustworthy

- **The library is fed by the boards, never edited by hand.** Fix the generator in the board project, regenerate, sync. The sync
  only reads the project; a changed symbol or footprint is replaced and logged, git keeps the old one.
- **Sync after every generation that passes its gates** (last step of the after-route script), then run the check.
- **Status is computed:** the furthest life-cycle stage of any board using the part; an open erratum overrides it. "Tested" on a real
  board is the only strong evidence a footprint is right; DRC passing is not.
- **Errors become errata first.** When a board shows a wrong pin or pad: open an erratum on the part, fix the generator, regenerate,
  then resolve it naming the revision that fixes it. Every later sync of any board that uses the part warns until then.
- **Facts arrive as logged patches** (`lib_annotate.py patch.json --source ...`), each with evidence (file and line or page). Fill
  `verification` only when a document records the check against the datasheet. Agent-researched facts went through a second agent
  told to refute every claim before they were applied.
- **The check must be able to fail.** `lib_check.py` reads pins and pads from the library files themselves and loads every library in
  kicad-cli. It was break-tested: a renamed pad, a deleted footprint, a corrupted symbol file, an altered datasheet and a model path
  outside the library each exit 1.

## Commands

    python tools/lib_sync.py --project <board dir> --board <name> --rev <rev> [--datasheets <dir> ...]
    python tools/lib_check.py
    python tools/lib_board.py <board> <rev> ordered|assembled|tested [--note "..."]
    python tools/lib_errata.py add <part> --board <b> --rev <r> --summary "..." ; ... resolve ERR-001 --fix "..." --fixed-in "<b> rev <r+1>"
    python tools/lib_annotate.py patch.json --source "..."

Before the first commit add `.gitattributes` with `* -text` (see lessons section 6) and a `pre-push` hook that refuses to push.
In KiCad, add a path variable for the library and global symbol and footprint library entries pointing into it.
