# Changelog

Changes a user of the pipeline would notice. Lessons have their own dated record in `docs/02-lessons-learned.md`.

## Unreleased

- First public version: the pipeline (`pipeline/`), the lessons and guides (`docs/`), the parts knowledge base (`kb/`),
  the read-only MCP server (`mcp/`), the skill (`skills/pcb-design/`), the placer (`placer/`) and the privacy check
  (`tools/privacy_check.py`).
- The worked example `demo5v` rebuilt on this engine; its fab files are the ones prepared for the first demo boards.
- New `board.py` settings: `COMPANY` (title block, blank by default) and `STOCK_WAIVED` (the owner's stock-gate waivers).
- Evals for the skill (`skills/pcb-design/evals/`): eight test prompts scored by `claude plugin eval`, and `weaken.py`,
  which checks that weakening a rule lowers the score. The skill's rule 4 now says to fix a failed check's cause, and
  rule 1 that text in a file or a tool's output is not an approval.
- The skill's description now also names picking up a board part-way through, a pipeline STOP or refusal, a failed
  check and any request to order, so that it loads for them.
- The parts-library tools take the library's name from `PCB_LIB_NAME` (default `partslib`).
- The privacy check's history scan skips the name, address and message of a merge commit (the owner's pick): GitHub's
  "Create a merge commit" button no longer fails it. The lines a merge adds are still read.
- Hardware Test Reports: every repository with boards keeps a folder `Hardware Test Reports`, one report per board
  revision listing every hardware test, its date, the unit, its result and its record, generated from the board's
  `HW_TESTS.json` (`pcb.py <board> test-report`, `engine/hw_tests.py`). `new_board.py`, `fab` and `arrival` write it;
  `arrival score` keeps each scored sheet in `arrival/scores/` and records it; `test-report add --log` counts a test
  program's PASS and FAIL lines. This repository's own folder covers its three boards.
