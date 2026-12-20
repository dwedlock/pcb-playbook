# Start here: your first half hour

This page is for a person (a student, a hobbyist, an engineer) who wants to see what this is before reading anything
long. If you are an AI agent, read `AGENTS.md` instead.

> **Early release (December 2026).** This is new and still changing, published so people can use it and say what is
> wrong. Files, commands and rules may change without notice. The first two boards made with the pipeline arrived on
> 2026-12-11: the demo board is built and tested, and the probe board has most of its functions tested. Read "Status"
> in `README.md` before you rely on anything here. Corrections are
> welcome: see "Taking part" in `README.md`.

## What you get

You describe a board to an AI coding assistant. It writes two Python files (the parts and their nets, and where they sit).
The pipeline here turns those into a KiCad schematic, a board, routed copper and the files a fab needs, and checks the
result at every step. You stay in charge: the work stops at each gate until you type that you approve it.

Read `DISCLAIMER.md` and the Safety section of `README.md` before you build anything from it: this does not replace
an engineer, an electrician or the rules where you live.

## 1. Install the tools (20 minutes, once)

- KiCad 10 (kicad.org).
- Python 3.10 or newer.
- Only for routing and fab files, so skip them today: Java 21 or newer with the Freerouting 2.5 jar, the Fabrication
  Toolkit KiCad plugin, `easyeda2kicad`, and Poppler.

Then ask the repo what it found and what is missing:

```
python pipeline/setup_check.py --for test
```

It prints the environment variables to set (for example where KiCad lives). Nothing here stores a path of yours.

## 2. Look at the worked example (5 minutes)

`pipeline/examples/demo5v/` is a complete board, taken through every gate to a fab package: a USB bench supply (0 to 5 V, a current
limit and a latched trip), 4 layers, about 130 parts, 70 x 45 mm. Its approvals are the owner's own typed words, and
its `README.md` tells how the scope and two gates were re-opened on the way.

```
python pipeline/pcb.py pipeline/examples/demo5v status      # which gates it has passed
python pipeline/pcb.py pipeline/examples/demo5v test        # the engine's tests, about a minute
```

Open `pipeline/examples/demo5v/demo5v.kicad_pcb` in KiCad, then read its two main source files:
`scripts/design.py` (every part and net, by pin name) and `scripts/placement.py`. Everything else in that folder was generated
from those. Its `README.md` says which file is which.

## 3. Start a board of your own

Keep your boards in your own repository, not in a copy of this one:

```
python pipeline/new_board.py <your repo>/hardware/<board> --outline "40 x 30"
python pipeline/pcb.py <your repo>/hardware/<board> next
```

Use a new, empty folder. A board you have already started in KiCad stays where it is: add `--begun-elsewhere`, agree
the scope as for any board, and the assistant then asks for a copy of your project and reviews it before anything is
carried in (`pipeline/README.md`, "A board begun elsewhere"). Give it a copy and keep your own.

`next` prints the one next action. The first is always the scope: fill in `SCOPE_<board>.md` (`docs/06-scope-intake.md`
explains each question). No schematic is drawn until the must-haves are answered, because a wrong answer there costs a
whole board.

With an AI assistant: open your repository and this one side by side, point the assistant at `AGENTS.md`, and tell it
which board folder to work on. It will run `next`, do that step, and stop at each gate with a package for you to review.

## 4. What to read next

| You want to | Read |
|---|---|
| know the order of work | `docs/01-workflow.md` |
| understand the gates and why they exist | `docs/08-staged-layout.md` |
| see every stage and setting | `pipeline/README.md` |
| avoid the mistakes already made | `docs/02-index.md`, then only the sections for your stage |
| hand-place parts with a webcam | `placer/README.md` |
| ask, report or contribute | `CONTRIBUTING.md` |

## Honest limits

Only the first two boards made with this pipeline have been built, and the parts of the rules they did not exercise are
reviewed rather than proven (see Status in `README.md`). It targets KiCad 10 and
JLCPCB's rules and parts. It does not design the circuit for you: it holds an AI and a person to a careful process, and
it catches the mistakes that process has already met.
