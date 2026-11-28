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
- The parts-library tools take the library's name from `PCB_LIB_NAME` (default `partslib`).
