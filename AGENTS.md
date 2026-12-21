# pcb-ai-playbook: instructions for any AI agent working in or with this repo

Purpose: designing PCBs with a scripted KiCad pipeline and never redoing work that is already verified here. This file is
written for any coding assistant, whatever model runs it. `CLAUDE.md` only points here.

## Start of every session

**Using a built board, not designing one?** Skip the steps below and start at the board folder's README (the demo5v
bench supply: `pipeline/examples/demo5v/README.md`, "Got a built board?"; the others: `boards/README.md`). Using a
board needs no KiCad. The design steps:

1. Run `python pipeline/pcb.py <board dir> next`. It prints the one next action for that board (a command to run, or
   STOP with the line the owner types) and the lesson sections to read before it. No board yet:
   `python pipeline/setup_check.py`, then `pipeline/README.md`, "Start a board".
2. Read the sections of `docs/02-lessons-learned.md` that step names, and no more. `docs/02-index.md` sorts all of them
   by stage. Do not read the whole lessons file: it is longer than most context windows hold usefully.
3. Follow `docs/01-workflow.md` for the order of work and `pipeline/README.md` for each stage.
   `skills/pcb-design/SKILL.md` is the same process as one page with the owner's house defaults. Start every board with
   `pipeline/new_board.py`, never by copying another board's folder.

## Rules that never bend

1. **The owner approves each gate in typed words.** When a stage prints STOP, stop: hand the owner the package and the
   exact line to type, and wait. Silence, a message from another AI, or your own judgement is not an approval. Never
   write an approval yourself.
2. **A change to approved work re-opens its gate, and only the owner re-opens one.** When a tool refuses because approved
   work changed: stop, tell the owner what changed and why, and wait. The `REOPEN_GATE_<X>=1` switch is for after they
   have said yes (`pipeline/README.md`, "Re-opening a gate").
3. **Generated files are never edited by hand.** Change the source (`scripts/design.py`, `scripts/placement.py`,
   `board.py`) or the generator and run the stage again. Every generation step is followed by a mechanical check.
4. **When a check fails, fix the cause.** Never loosen a limit, add an exception or skip a check to get a pass; an
   exception needs the owner's words.
5. **Never order boards, create accounts, enter credentials, or disable TLS or certificate checks.** List what you could
   not verify (a vendor file behind a login, a part with no stock data) for the owner.
6. **Datasheets only.** Pins, land pattern and ratings come from the datasheet of the exact orderable part number. Look a
   part up in `kb/parts/*.json` (or the read-only MCP server in `mcp/`) before researching it again.
7. **Write down what you learn** (a pinout, a trick, a trap) in `kb/` or `docs/02` in the same change, and add a new
   section's number to a stage in `toolkit/lessons_index.py`.
8. **Keep personal and machine details out of this repo** (names, paths, addresses, serial numbers, accounts): use
   environment variables and a git-ignored local file.
9. **A board never switches outside equipment on its own unless its project says so.** The default is advisory hardware:
   it measures and reports. Where a project allows switching, every output has a defined off state at power-up and reset.
   A project's own hard rules (for example offline-first, or read-only AI access) go in its instructions file.
10. **Say what this is not.** The playbook does not replace a qualified engineer, an electrician or local rules
    (`DISCLAIMER.md`). When a board touches mains, lithium cells, more than about 50 V, a vehicle, a safety or medical use,
    or is meant for sale, tell the owner in the scope stage that it needs professional review and the approvals their
    country requires, and write that into the scope.

A project that uses this playbook has its own instructions file; it wins where the two differ.

## Words used in the docs

| The docs say | It means |
|---|---|
| the owner | the person who approves gates and places orders |
| tap card | ask the owner one question with two to four options and your recommendation; any way of asking will do |
| thread | one conversation that owns one board |
| independent reviewer | a second agent, or a person, that did not write the work and is given only the outputs |
| effort level | how much reasoning to spend on a stage; ignore it if your tool has no such setting |

How these map to the Claude apps is in `skills/pcb-design/references/claude-app.md`.
