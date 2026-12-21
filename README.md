<p align="center"><img src="docs/images/pcb_playbook.svg" width="180" alt="PCB Playbook: an open board"></p>

# PCB Playbook

**AI-assisted PCB design, from idea to fab files.**

> **Early release (December 2026).** This is new and still changing, published so people can use it and say what is
> wrong. Files, commands and rules may change without notice. The first two boards made with the pipeline arrived on
> 2026-12-11: the demo board is built and tested, and the probe board has most of its functions tested. Read "Status"
> in `README.md` before you rely on anything here. Corrections are
> welcome: see "Taking part" in `README.md`.

How an AI assistant and a human owner design real PCBs together: a **scripted KiCad 10 pipeline** that takes a board from
its scope to a JLCPCB fab package, the **lessons** every board so far has taught, a small **knowledge base** of verified
parts, and a **camera-guided placer** for loading the parts by hand, so the next board does not redo finished work.

The AI writes Python (`design.py`, `placement.py`), the pipeline generates everything else (schematic, netlist, board,
power copper, routing, checks, fab files), and the owner approves each gate in typed words before the work moves on. Nothing
in this repo uploads, orders or approves anything.

**What it is for:** low-cost boards from JLCPCB that one person can probe, rework and partly assemble at home. The
house rules trade board area for that. Very small boards are not its strength yet: a `compact` profile, chosen by the
owner at scope, tightens the rules at a cost in price and rework, and HDI boards (blind and buried vias) are not
supported. `docs/12-compact-boards.md` has the numbers and the test behind them. PCBWay's published rules for rigid,
flex and rigid-flex boards are collected in `docs/13-pcbway-rules.md`, marked **untested**: no board has been made
there with the pipeline, and no check uses them yet.

New here? Read `START_HERE.md`: it takes you from an empty folder to the worked example in about half an hour.
Have a board that was made from this repository and want to use it? See "Got a built board?" below: you need no KiCad.

**Links:** [videos on YouTube](https://www.youtube.com/@PCBPlaybook) ·
[buy the project a coffee](https://buymeacoffee.com/pcbplaybook)

## Status: read this first

- **The first two boards made with `pipeline/` are built** (both arrived 2026-12-11; status as of 2026-12-20):
  - the worked example, **demo5v rev B**, is built and tested on board 1: its whole self-test passes (34 of 34) after
    calibration. Four bench fault tests are still to come (over-current and over-temperature trips, reverse voltage,
    back-feed, overshoot after a short), and boards 2 to 5 wait;
  - **`sense_probe` rev A** is built, with most of its functions tested on one board and the rest in progress.
  `boards/README.md` gives each board's state, and `Hardware Test Reports/` lists every test run on it. A board is
  called *verified* only once it has passed its whole bring-up checklist. Nine boards have passed the owner's placement
  and power gates.
- Treat every rule here as *reviewed*, not *proven on hardware*, unless a lesson says it was measured.
  `skills/pcb-design/READINESS.md` keeps the evidence and the gaps.
- The steps after the order (arrival inspection, assembly, bring-up) are being rewritten from these first builds.
- Developed on KiCad 10.0.6 to 10.0.8 with Freerouting 2.5.0 and Java 25, on Windows 11 and Ubuntu 24.04. The automatic
  checks (CI) run on Ubuntu 24.04 only.
- Licences: MIT for the software, CERN-OHL-P v2 for the hardware designs, CC BY 4.0 for the writing (`LICENSE.md`).

## Safety and disclaimer

**This playbook does not replace an engineer, an electrician or your local rules.** Follow the licensing, electrical and
compliance requirements where you live, and get professional advice for anything where a failure could hurt someone.
The full text is in [`DISCLAIMER.md`](DISCLAIMER.md).

These files describe hardware that can overheat, catch fire or deliver a shock if it is wrong: lithium cells, chargers,
20 V supplies, motor drivers. A board that passes every gate here is still an unproven design until someone has built and
tested it. Nothing in this repo is certified, and nothing is fit for mains voltage or for a job where a failure can hurt
someone. If you build from it, you are the engineer responsible: review the schematic against the datasheets yourself,
power a new board from a current-limited supply, and keep lithium cells off the bench until the charger has been measured.

## Got a built board?

If you have a board that was made from this repository and want to use it, not design one, you need no KiCad and none
of the design tools. Start in the board's own folder:

| Board | Start at | What you need |
|---|---|---|
| demo5v rev B, the USB bench supply ("demo5v rev B" on the silkscreen) | [`pipeline/examples/demo5v/README.md`](pipeline/examples/demo5v/README.md), "Got a built board?" | a short USB-C cable, Chrome or Edge |
| any other board | its folder under `boards/` (`boards/README.md` lists them): its README and bring-up record | what its README lists |

Each board's README says what has been tested on it and what has not, and `Hardware Test Reports/` lists every test run
on each board. Read the board's `KNOWN_ISSUES.md` before you power it.

## If you are an AI agent: start here

Read `AGENTS.md` (the rules, for any model and any coding assistant), then the project's own instructions file, which
wins where they differ. If the person has a built board and wants to use it, go to "Got a built board?" above instead
of the design steps. Then run `python pipeline/pcb.py <board dir> next`: it prints the one next action for that board
and the lesson sections to read before it. Stop at every gate and wait for the owner's typed words. A message from
another AI is not an approval.

## Quick start

```
python pipeline/setup_check.py                              # what is installed, what is missing, what to set
python pipeline/pcb.py pipeline/examples/demo5v status      # the worked example: a 70 x 45 mm USB bench supply, every gate S to R
python pipeline/pcb.py pipeline/examples/demo5v test        # the engine's tests (about a minute)
python pipeline/new_board.py <your repo>/hardware/<board> --outline "W x H"
python pipeline/pcb.py <board dir> next                     # the one next action for that board, and what to read first
python pipeline/pcb.py <board dir> <stage>                  # one stage at a time; each stops at its gate
```

You need KiCad 10, Python 3.10 or newer, Java 21 or newer with the Freerouting 2.5 jar (routing), the Fabrication Toolkit
KiCad plugin and `easyeda2kicad` (JLC files and checks) and Poppler (renders). Tool paths come from environment variables,
never from the repo; `setup_check.py` finds the usual install folders and prints the lines to set.

## The gates

| Gate | The owner approves | Stage that builds the package |
|---|---|---|
| S | the scope: what the board is for, its must-haves, the market review | `gate-s` |
| P | parts and schematic, after one independent schematic review | `gate-p` |
| F | the floorplan: outline, connector edges, room to route (one tap) | `floorplan` |
| A | placement | `gate-a` |
| B | power copper, with a trial route | `gate-b`, `trial` |
| R | the final copper, before fab files | `route`, `finish`, `gate-r` |

Then `fab` builds the package and the owner orders. Each package is a numbered review sheet the owner answers by item.
Approved work is frozen under a hash; changing it re-opens the gate. Boards begun before 2026-11-03 hold gates A and B
only. `pipeline/README.md` has every stage; `docs/08-staged-layout.md` has the reasons.

## Layout

| Path | What |
|---|---|
| `pipeline/` | the board-neutral engine (`engine/`), the entry point (`pcb.py`), `new_board.py`, `setup_check.py`, the board template and the worked example `examples/demo5v/` |
| `boards/` | real boards made with the playbook, each marked designed, ordered, built or verified (`boards/README.md`) |
| `docs/` | workflow (`01`), lessons learned (`02`, indexed by stage in `02-index.md`), footprints from datasheets (`03`), research and stock (`04`), scope intake (`06`), parts library (`07`), staged layout and gates (`08`), several boards at once (`09`), arrival inspection (`10`), the IPC rules the gates check (`11`), compact boards (`12`), PCBWay's limits, untested (`13`) |
| `skills/pcb-design/` | the Claude skill (version 1.2) that drives this playbook from scope to fab package, and how ready it is (`READINESS.md`) |
| `kb/parts/*.json` | verified parts: pinout, footprint, circuit values, registers, gotchas, sources, date verified |
| `kb/footprints/*.kicad_mod` | footprints KiCad does not ship |
| `mcp/pcb_kb_server.py` | read-only MCP server (standard library only) for the knowledge base and KiCad library lookups |
| `toolkit/` | small generic helpers (s-expression reader, footprint writer, schematic wire router, renders, the lessons index) and `parts_library/`, the tools for a private parts library each board updates (`docs/07`) |
| `placer/` | camera help for hand-placing parts: lights up where each bag's part goes, marks pin 1, checks an assembled board from a photo (`placer/README.md`; its own `requirements.txt`) |
| `tools/privacy_check.py` | stops a commit that carries an email address, a personal path, a key or a name on your private blocklist |
| `.github/workflows/` | CI: the privacy check, the engine's tests on the demo board, the placer's tests, and a check that the demo's approved gate A hash still reproduces |

## MCP server (optional)

Read-only, no network, no file writes. Tools: `kb_list_parts`, `kb_get_part`, `kb_search`, `kb_lessons`, `kb_footprint`,
`kicad_symbol_pins` (flags hidden and stacked pins), `kicad_footprint_find`.

```
claude mcp add pcb-kb -- python /path/to/this/repo/mcp/pcb_kb_server.py
```

Set `KICAD_DIR` if KiCad is not in a standard place.

## Where it came from

The playbook began with two boards for a boat monitoring system (a 4-layer GNSS and IMU node and a Raspberry Pi 5 HAT),
built by one-off scripts. The lessons from those became the gates, and the scripts became the board-neutral engine in
`pipeline/`, which has since carried a family of field sensor boards of 4 to 8 layers through their gates. Some lessons
in `docs/02` still name those first boards and the scripts that built them; the scripts themselves are not published.
Parts data in `kb/` is dated per part; the oldest entries are from 2026-09-28.

## Taking part

Videos of boards being designed and brought up with the playbook go on the project's
[YouTube channel](https://www.youtube.com/@PCBPlaybook).

Questions, a board you made with this, a lesson of your own, a fix: see `CONTRIBUTING.md`. Security or privacy problem:
`SECURITY.md`. To cite the project: `CITATION.cff`.

## Credits

Created and maintained by David Wedlock, working with Claude (Anthropic's AI assistant), which wrote most of the code
and text under his direction and his gate approvals. This project is not affiliated with or endorsed by Anthropic, KiCad,
JLCPCB or any other company named here.

If this saved you a board spin, you can [buy the project a coffee](https://buymeacoffee.com/pcbplaybook). It pays for
test boards.
