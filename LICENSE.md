# Licences

Copyright (c) 2026 PCB Playbook contributors.

This repository holds three kinds of work, each under the licence that suits it. The full texts are in `LICENSES/`.

| What | Where | Licence |
|---|---|---|
| Software: the pipeline, the placer, the toolkit, the MCP server, the checks | `pipeline/` (except `examples/`), `placer/`, `toolkit/`, `mcp/`, `tools/`, `.github/` | [MIT](LICENSES/MIT.txt) |
| Hardware designs: the worked example board and its fab files, footprints, the board template | `boards/`, `pipeline/examples/`, `pipeline/board_template/`, `kb/footprints/`, `placer/examples/` | [CERN-OHL-P v2](LICENSES/CERN-OHL-P-2.0.txt) (permissive) |
| Writing, pictures and parts notes: the guides, lessons, the skill, the knowledge base | `docs/`, `skills/`, `kb/parts/`, `README.md` and the other `.md` files, images | [CC BY 4.0](LICENSES/CC-BY-4.0.txt) |

A file that names its own licence in its header keeps that one. Scripts that sit inside a hardware folder (a board's
`scripts/` and `board.py`) are software and are MIT.

In short: use any of it, for anything, including products you sell. Keep the copyright and licence notices, and for the
writing and pictures say where they came from ("PCB Playbook", with a link to this repository).

## No warranty

Everything here is provided as is, with no warranty of any kind. Read the Safety section of `README.md` before you build
anything from it.

## Other people's work

- Vendor datasheets are not stored here; `kb/datasheets.md` says where each one came from.
- KiCad's own symbol and footprint libraries are not copied here. A generated board file embeds the footprints it uses;
  those remain under KiCad's library licence (CC BY-SA 4.0 with its design exception, which puts no condition on a
  design that uses them).
- The names KiCad, JLCPCB, LCSC, Freerouting, Claude and others belong to their owners. This project is not affiliated
  with or endorsed by any of them.
