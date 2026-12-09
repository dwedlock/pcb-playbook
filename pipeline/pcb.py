"""One entry point for every board: scope to a JLCPCB-ready fab package, one stage at a time.

    python pipeline/pcb.py <board dir> <stage> [args]

Stages (in order; each stops at its gate and says what the owner does next). board.py GATES names the gates a board
holds: "SPFABR" for boards begun after 2026-11-03 (the owner's pick: scope, parts and schematic, floorplan, placement,
power, final copper), "AB" (the default) for the boards begun before. engine/gates_spfr.py holds the S, P, F, R locks.
    scope-check   SCOPE_<name>.md: every must-have answered (no schematic before that)
    gate-s        scope-check, then the frozen scope gateS/SCOPE_<name>.md and its review sheet. STOP: the owner
                  reviews the scope
    approve-s <hash> "<words>"                record the owner's gate S approval
    import <copy of their project> [--no-render]
                  a board begun elsewhere (after its scope; README.md, "A board begun elsewhere"): copies a KiCad
                  project (a folder, its .kicad_pro or a .zip; always a COPY, the owner keeps their own) into
                  import/source/ without writing to the path given, and reviews it: their ERC and DRC, DRC under the
                  house rules, schematic against board, how far it is placed and routed. import/IMPORT_REVIEW.md
                  recommends how much to carry. STOP: the owner picks the level
    import-apply redraw|circuit|placement|copper
                  writes scripts/design.py (their parts with their own references), the symbols, footprints and net
                  classes, at "placement" their outline and placed parts, at "copper" the switch that makes gate B
                  start from their copper. Every gate is then built and approved as for any board
    gate-p [--skip-footprints]
                  symbols, footprints, schematic, ERC, netlist and net-class checks, passives, BOM, the live stock gate,
                  schematic PDF, frozen parts gateP/parts.json (parts, values, footprints, nets, classes; order codes
                  stay free) and its review sheet. STOP: one independent schematic review (gateP/SCHEMATIC_REVIEW.md
                  naming the parts hash), then the owner reviews gate P
    approve-p <hash> "<words>"                record the owner's gate P approval (refused without the review)
    trace         the trace sheets, at any time after the schematic is drawn: trace/TRACE_SHEETS.html, the schematic
                  with one kind of net lit at a time (each rail from its source, ground, USB, I2C, SPI, UART, the
                  programming header, reset and boot pins, the other signals page by page, the open pins) and each
                  major IC beside its datasheet's typical application, pin by pin (scripts/typical.py). gate-p runs
                  it and lists every item on the review sheet; on an approved board it writes the sheets and changes
                  no gate (engine/trace_sheets.py, typical_app.py; docs/02 section 85)
    floorplan     the placement as it stands (blocks and connectors), the routing budget, renders, frozen
                  gateF/floorplan.json (outline, connector edges, holes, keep-outs). STOP: one tap from the owner
    approve-f <hash> "<words>"                record the floorplan check (the tap card's answer as the words)
    gate-a [--rerun] [--skip-footprints]
                  symbols, footprints, schematic, ERC, netlist and net-class checks, passives, placement, placement DRC,
                  the board's own gate A checks, renders, group map, BOM, schematic PDF, CPL check, placement diff,
                  frozen copy gateA/<name>_placement.* with its approval hash; with gates P and F, the parts must be
                  the approved gate P ones and the outline and connector edges the approved floorplan. STOP: the owner
                  reviews gate A. With board.GATE_A_LINK_TRIAL, also the link trial below
    link-trial    gate B's first copper (power stage, scripted nets, the via arrays and trunks when the GND pads'
                  vias go first, short local links with their via phase) on a scratch copy of the live placement,
                  gateA/link_trial/: every short pair it leaves is walled in by the placement, to fix before the
                  approval (a report, not a gate; about 15 min on cs_probe)
    approve <hash> [<hash> ...] "<words>"     record the owner's gate A approval (words verbatim; one hash per board of
                  the set: this board, then board.GATE_A_SET)
    gate-b        power copper from the approved gate A copy (board.GATE_B_RECIPE: "planes" for plane/island stacks,
                  "routed" for 2/4-layer boards), every gate B check, the copper style check, renders, report, frozen
                  copy gateB/<name>_power.*. STOP: the owner reviews gate B. GATE_B_FROM=<step> (planes recipe; routed: lock_all)
                  resumes a stopped run from that step on the board as it stands (gate_b_steps). With PIN_ESCAPE, a
                  fine-pitch pin whose fan-out via a pre-link or trunk took gets a new via at once (pin_escape_b)
    trial         a trial route of the frozen gate B copy on a scratch copy of the board (GATE_B_PENDING), before the
                  owner's review: gateB/trial_route.json (open links, DRC errors) and gateB/trial/route_budget.png (where
                  the opens are). board.GATE_B_TRIAL (default on with gate R) makes approve-b wait for it
    approve-b <hash> "<words>"                record the owner's gate B approval (refused before gate A is approved)
    route         from the approved gate B copy: scripted nets, pin escapes, Freerouting, the A* finish (corridor,
                  rip-up), dangling rounds, impedance lines over their via budget joined again, on pour-first boards
                  the GND joins, stitching and pour-neck trim, end checks. ROUTE_FROM=<step> re-runs the tail from
                  that step on the routed board
    capture       the owner's hand-routed copper (saved in KiCad) into hand_routes.json, kept by the next route run
    tidy          the GND clean-up after hand finishing, stitching and the final pour (engine/gnd_tidy.py): GND tracks
                  the pour bridges and GND vias no rule keeps go, each removal proven by DRC; route/gnd_tidy.json
    finish        every gate again on the routed board, route/gates.json with SHA-256s and the tool versions, HAND_FINISH.md
    gate-r        the finished board (every finish gate passed on that exact file) frozen as gateR/<name>_final.*, layer
                  PDF, renders, a KiCad review zip and the review sheet. STOP: the owner reviews the final copper
    approve-r <hash> "<words>"                record the owner's gate R approval; fab builds only from that board
    part-numbers  after an order-code change in design.py (same footprint and pins: the owner's card 2026-10-19 "At fab
                  time"): schematic, ERC, netlist check, the board's Value/MPN/LCSC fields (engine/part_numbers.py,
                  proven to change nothing else), JLC rotation fields and the CPL check (a new code with no
                  jlc_cpl TABLE row stops it: jlc_cpl.py fit <board> --only <LCSC> --write), the gate A BOM and the
                  stock gate; run it after every route (the route starts from the approved copy) and before finish
    fab           (gate R: only from the approved final board) fab/: final DRC, JLC Gerbers + drill zip, BOM + CPL (LCSC numbers, rotation corrections), CPL check,
                  the Gerber zip check (every layer in it, each mask with openings), 3D-body check, STEP, PDFs, renders, interactive BOM, README, fab_files.sha256; with engine/arrival.py,
                  the order check (fab/arrival/: a part fitted in the design but in neither the fab BOM nor the owner's
                  fit list stops the package). Never orders
    arrival [--no-render] | arrival score <readings.txt>
                  when boards come back (docs/10): arrival/ARRIVAL_<name>.md from the board, inspect.json and the fab
                  BOM (probe and visual maps, numbered checks with pass ranges), then the owner's meter readings scored
                  against it. Before any part is fitted or power applied. A scored sheet is kept in arrival/scores/
                  and becomes a test in the board's hardware test record
    test-report [add ... | state ...]
                  the board's hardware test report, <repo>/Hardware Test Reports/<name>_rev<X>.md: every hardware test
                  run on the board (arrival, power-off resistance, first power, the bring-up test code, functional and
                  field tests), its date, result and record, from the board's HW_TESTS.json (engine/hw_tests.py).
                  `test-report add --test "..." --result PASS|FAIL|CHECK|INFO [--unit "board 1"] [--log <output>]
                  [--record <file>] [--summary "..."]` records one test; `test-report state ordered|built|verified`
                  the revision's state. The fab and arrival stages write it too, so every board has one
    status        where the board is: approvals, frozen hashes, gates, fab package
    next          the one next action for this board and what blocks it: a command to run, or STOP with the line the
                  owner types, and the docs/02 sections to read first (from the gate records; start every session here)
    test          every engine test_*.py (and the board's own scripts/test_*.py) under KiCad's python with this board's
                  environment; pass counts per file
    run <script> [args]                       one engine (or board) script with the board's environment

Every output, log, temp file and library table of a board stays in its own folder, and the board's lock file
(.pcb.lock) stops two stages of ONE board running at once, so several boards can run side by side (README.md).
Tool paths come from the environment (KICAD_CLI, KICAD_PY, FREEROUTING_JAR, JAVA_EXE, FT_PLUGIN_DIR; engine/toolpaths.py)
on Linux and Windows alike."""
import collections
import csv
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

PIPE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(PIPE, "engine")
sys.path.insert(0, ENGINE)
import board_cfg                     # noqa: E402
import fab_readme                    # noqa: E402
import run as RUN                    # noqa: E402
import toolpaths                     # noqa: E402
import tool_versions                 # noqa: E402

NOISE = re.compile(r"duplicate image handler|duplicate animation handler|property\.h|PROPERTY_ENUM|m_choices\.GetCount")
ESCAPE_HOOKS = ("ESCAPE_ACCEPT_VIA", "ESCAPE_MARGIN", "ESCAPE_RELAX", "ESCAPE_OUT")


class StageFail(SystemExit):
    pass


# ================================================================================================================ runner
class Board:
    """One board folder and the stage being run on it: environment, log, lock, step runner."""

    def __init__(self, bd, stage):
        self.bd = os.path.abspath(bd)
        if not os.path.isdir(self.bd):
            raise SystemExit(f"no board folder {bd}")
        self.cfg = board_cfg.load(self.bd)
        self.name = self.cfg.name
        self.stage = stage
        self.pcb = os.path.join(self.bd, f"{self.name}.kicad_pcb")
        self.sch = os.path.join(self.bd, f"{self.name}.kicad_sch")
        self.env = RUN.board_env(self.bd)
        for k in ESCAPE_HOOKS:
            self.env.pop(k, None)
        self.cwd = self.cfg.scripts if os.path.isdir(self.cfg.scripts) else self.bd
        os.makedirs(os.path.join(self.bd, "logs"), exist_ok=True)
        self.logf = os.path.join(self.bd, "logs", f"{stage}.log")
        open(self.logf, "w", encoding="utf-8").write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {stage} {self.bd}\n")
        self.py = sys.executable
        self.kpy = toolpaths.kicad_py()
        self.cli_exe = toolpaths.kicad_cli()
        self.t0 = time.time()

    # ---- lock: one stage of one board at a time
    def __enter__(self):
        self.lock = os.path.join(self.bd, ".pcb.lock")
        if os.path.exists(self.lock):
            try:
                pid = int(open(self.lock).read().split()[0])
            except (ValueError, IndexError, OSError):
                pid = None
            if pid and _alive(pid):
                raise SystemExit(f"{self.name}: another stage is running on this board (pid {pid}, {self.lock})")
        open(self.lock, "w").write(f"{os.getpid()} {self.stage}\n")
        return self

    def __exit__(self, *exc):
        try:
            os.remove(self.lock)
        except OSError:
            pass
        return False

    def say(self, *a):
        line = " ".join(str(x) for x in a)
        print(line, flush=True)
        with open(self.logf, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def head(self, text):
        self.say(f"== {text}")

    def run(self, label, cmd, env=None, show=None, tail=0, fatal=True, cwd=None, stdout_file=None):
        """Run one step: full output to the stage log; print the lines matching `show` (regex) and/or the last `tail`
        lines; on a non-zero exit print the last lines and stop (unless not fatal). Returns (exit code, output)."""
        e = dict(self.env)
        for k, v in (env or {}).items():
            if v is None:
                e.pop(k, None)
            else:
                e[k] = str(v)
        t = time.time()
        r = subprocess.run(cmd, cwd=cwd or self.cwd, env=e, capture_output=True, text=True, errors="replace")
        out = "\n".join(ln for ln in (r.stdout + r.stderr).splitlines() if not NOISE.search(ln))
        with open(self.logf, "a", encoding="utf-8") as f:
            f.write(f"\n---- {label} ({time.time() - t:.0f} s, exit {r.returncode}): {' '.join(map(str, cmd))}\n{out}\n")
        if stdout_file:
            open(stdout_file, "w", encoding="utf-8", newline="\n").write(out + "\n")
        lines = out.splitlines()
        shown = [ln for ln in lines if show and re.search(show, ln)]
        if tail:
            shown += [ln for ln in lines[-tail:] if ln not in shown]
        for ln in shown:
            print("  " + ln[:300], flush=True)
        if r.returncode != 0 and fatal:
            print(f"{label} FAILED (exit {r.returncode}); its last lines (full log {os.path.relpath(self.logf)}):")
            for ln in lines[-15:]:
                print("  " + ln[:300])
            raise StageFail(1)
        return r.returncode, out

    def script(self, script, *args, kicad=False, **kw):
        """An engine (or board) script through engine/run.py, with KiCad's python for pcbnew scripts."""
        return self.run(kw.pop("label", script), [self.kpy if kicad else self.py, "-u", os.path.join(ENGINE, "run.py"),
                                                  script, *map(str, args)], **kw)

    def fr(self, pas, label, env=None, gate=False, **kw):
        """One Freerouting pass: route_trials.py (N trials side by side, the best kept) or plain route_fr.py. The route
        stage runs trials by default (FR_TRIALS, else board.py FR_TRIALS, else cpu_count - 2 capped by memory); a gate
        stage only with board.py GATE_B_FR_TRIALS, a fixed N, so the gate's frozen hash repeats on any machine."""
        e = dict(env or {})
        n = self.cfg.get("GATE_B_FR_TRIALS") if gate else (os.environ.get("FR_TRIALS") or self.cfg.get("FR_TRIALS"))
        if gate and not n:
            return self.script("route_fr", pas, kicad=True, env=e, label=label, **kw)
        if n:
            e["FR_TRIALS"] = str(n)
        kw.setdefault("show", r"^route trials|^  t\d\d: ")
        return self.script("route_trials", pas, kicad=True, env=e, label=label, **kw)

    def has(self, script):
        return os.path.exists(os.path.join(self.cfg.scripts, script + ".py"))

    def cli(self, label, *args, **kw):
        return self.run(label, [self.cli_exe, *map(str, args)], **kw)

    def step_env(self, label):
        """board.py STEP_ENV: extra environment for one recipe step, e.g. {"gnd_pour": {"STITCH_PITCH": "4.0"}}."""
        return (self.cfg.get("STEP_ENV") or {}).get(label, {})

    def skip(self, label):
        return label in set(self.cfg.get("SKIP_STEPS", ())) | set(self.cfg.get(f"{self.stage.upper().replace('-', '_')}_SKIP", ()))

    def done(self, what):
        self.say(f"{self.name}: {what} ({time.time() - self.t0:.0f} s; log {os.path.relpath(self.logf)})")


def _alive(pid):
    if os.name == "nt":
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True)
        return str(pid) in r.stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest() if os.path.exists(path) else None


def frozen_hash(B, kind):
    p = os.path.join(B.bd, "gateA" if kind == "A" else "gateB",
                     f"{B.name}_placement.sha256" if kind == "A" else f"{B.name}_power.sha256")
    for ln in (open(p, encoding="utf-8") if os.path.exists(p) else []):
        if ln.startswith("approval"):
            return ln.split()[1]
    return None


def drc_counts(path):
    j = json.load(open(path, encoding="utf-8"))
    err = collections.Counter(v["type"] for v in j["violations"] if v["severity"] == "error")
    warn = collections.Counter(v["type"] for v in j["violations"] if v["severity"] == "warning")
    par = j.get("schematic_parity", [])
    return j, err, warn, [v for v in par if v["severity"] == "error"], par


def gen_schematic(B):
    """board.py SCH_STYLE: "sheet" (one sheet, every pin a label stub; gen_sch.py) or "pages" (a page per group with
    the parts wired at their pins; gen_sch_pages.py). A board keeps the style its gates were approved on."""
    style = B.cfg.get("SCH_STYLE", "sheet")
    if style not in ("sheet", "pages"):
        raise SystemExit(f"board.py SCH_STYLE is {style!r}: use \"sheet\" or \"pages\"")
    B.script("gen_sch_pages" if style == "pages" else "gen_sch", tail=2)


def sch_pages(B):
    """The page files of a paged schematic (none for the one-sheet style)."""
    p = os.path.join(B.bd, "sch_pages.json")
    if B.cfg.get("SCH_STYLE", "sheet") != "pages" or not os.path.exists(p):
        return []
    return json.load(open(p, encoding="utf-8"))["pages"]


def netlist(B):
    B.cli("netlist", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", f"{B.name}.net", B.sch, cwd=B.bd)
    B.script("netlist_src", os.path.join(B.bd, f"{B.name}.net"))       # list 10 item 16: no machine path in it


def copy_set(B, src_base, dst_base):
    for ext in ("kicad_pcb", "kicad_pro", "kicad_dru"):
        shutil.copyfile(f"{src_base}.{ext}", f"{dst_base}.{ext}")


# ================================================================================================================ scope
def scope_check(B):
    """Every must-have of SCOPE_<name>.md answered: no '___' blank, '<...>' placeholder or bare 'yes / no' choice left."""
    cands = [os.path.join(B.bd, f"SCOPE_{B.name}.md")] + sorted(glob.glob(os.path.join(B.bd, "SCOPE_*.md")))
    path = next((p for p in cands if os.path.exists(p)), None)
    if not path:
        raise SystemExit(f"{B.name}: no SCOPE_{B.name}.md (python pipeline/new_board.py writes it from the template)")
    t = open(path, encoding="utf-8").read()
    m = re.search(r"^## Must-haves\s*$(.*?)^## ", t, re.M | re.S)
    if not m:
        raise SystemExit(f"{os.path.basename(path)}: no '## Must-haves' section")
    blocks, item = collections.OrderedDict(), None
    fence = False
    for ln in m.group(1).splitlines():
        if ln.strip().startswith("```"):                       # a block diagram is not an answer to check (docs/02 s75)
            fence = not fence
            continue
        if fence:
            continue
        im = re.match(r"\s*(\d+)\.\s", ln)
        if im:
            item = im.group(1)
        if item:
            blocks.setdefault(item, []).append(ln)
    open_items = []
    for it, lines in blocks.items():
        rows = [ln for ln in lines if ln.strip().startswith("|")]
        data = [r for r in rows[2:] if re.sub(r"[|\s-]", "", r)]          # table rows past the header and separator
        for ln in lines:
            st = ln.strip()
            if "___" in st or re.search(r"<[^>]+>", st) or re.search(r"\byes / no\b|\ball / some / none\b", st) or \
                    (st.endswith(":") and not data):
                open_items.append((it, st[:110]))
    notes = hazard_check(B, [ln for lines in blocks.values() for ln in lines], open_items)
    has_market = re.search(r"^## Market review", t, re.M)
    B.say(f"scope: {os.path.relpath(path)}")
    for it, ln in open_items:
        B.say(f"  {'must-have ' + it if it.isdigit() else it} open: {ln}")
    for ln in notes:
        B.say(f"  note: {ln}")
    if not has_market:
        B.say("  note: no '## Market review' section (playbook docs/09 section 4)")
    else:
        mr = re.search(r"^## Market review.*?$(.*?)(?=^## |\Z)", t, re.M | re.S).group(1)
        rows = [ln for ln in mr.splitlines() if ln.strip().startswith("|")]
        if not [r for r in rows[2:] if re.sub(r"[|\s-]", "", r)] and B.cfg.get("MARKET_REVIEW_REQUIRED", True):
            open_items.append(("market review", "no comparable product listed in the '## Market review' table"))
    if open_items:
        B.say(f"scope-check: {len({i for i, _ in open_items})} item(s) still open: no schematic until they are answered")
        raise StageFail(1)
    B.done("scope-check PASS: every must-have answered")


def hazard_check(B, lines, open_items):
    """AGENTS.md rule 10: must-have 10 names the board's hazards (mains, lithium cells, over about 50 V, a vehicle or
    boat, a safety or medical use, for sale) and, when there is one, who reviews it professionally. A missing line is open
    on a board whose scope was never approved; a scope approved before the rule (2026-11-27) gets a note to add it at
    its next change. Returns the notes; open items go on open_items."""
    def line(word):
        return next((ln.strip() for ln in lines if re.match(rf"\s*(?:\d+\.\s+)?{word}\b", ln, re.I)), None)
    hz, pro = line("Hazards"), line("Professional review")
    appr = os.path.join(B.bd, "APPROVALS.json")
    entries = json.load(open(appr, encoding="utf-8")).get("approvals", []) if os.path.exists(appr) else []
    approved_before = any(str(e.get("gate")) == "S" and e.get("board") == B.name for e in entries)
    missing = [w for w, ln in (("Hazards", hz), ("Professional review", pro)) if ln is None]
    if missing:
        names = "' and '".join(missing)
        why = (f"no '{names}' line{'s' if len(missing) > 1 else ''} in must-have 10 (AGENTS.md rule 10, DISCLAIMER.md): "
               "copy from the template in docs/06-scope-intake.md")
        if approved_before:
            return [why + ", at this scope's next change"]
        open_items.append(("10", why))
        return []
    answer = hz.split(":", 1)[1].strip() if ":" in hz else ""
    if answer and not re.match(r"none\b", answer, re.I) and re.search(r"\bnot needed\b", pro, re.I) and "___" not in hz:
        open_items.append(("10", f"a hazard is named ({answer[:60]}), so it needs professional review and the approvals "
                                 "its country requires (AGENTS.md rule 10): name the reviewer"))
    return []


# ================================================================================================================ gates S, P, F
def has_gate(B, g):
    """board.py GATES (default "AB"): the gates this board holds (engine/gates_spfr.py)."""
    return g in str(B.cfg.get("GATES", "AB")).upper()


def _spfr_hash(B, g):
    p = os.path.join(B.bd, "gate" + g, f"gate{g}.sha256")
    for ln in (open(p, encoding="utf-8") if os.path.exists(p) else []):
        if ln.startswith("approval"):
            return ln.split()[1]
    return None


def _stop(B, g, what, extra=()):
    h = _spfr_hash(B, g)
    B.say("")
    B.say(f"GATE {g} package ({what}): {os.path.relpath(os.path.join(B.bd, 'gate' + g))}  approval hash {h}")
    for ln in extra:
        B.say(ln)
    B.say(f"STOP: the owner answers gate{g}/REVIEW_SHEET.md item by item, then approves. Record it (words verbatim):")
    B.say(f'  python pipeline/pcb.py {os.path.relpath(B.bd)} approve-{g.lower()} {h} "<the owner\'s words>"')
    B.say("  (commit and push the frozen copy first: the approval names the commit that holds it)")
    B.done(f"gate-{g.lower()} done" if g != "F" else "floorplan done")


def gate_s(B, args):
    scope_check(B)
    B.head("frozen scope and review sheet (gateS/), with the IPC review items (docs/11)")
    B.script("ipc_review", "S", tail=1, fatal=False)
    B.script("gates_spfr", "freeze", "S", tail=2)
    _stop(B, "S", "scope")


def import_review(B, args):
    """A board begun elsewhere: the review of a copy of the person's project (engine/import_board.py). The scope comes
    first, as for any board; nothing here writes a source file."""
    paths = [x for x in args if not x.startswith("--")]
    if not paths:
        raise SystemExit("import: give the COPY of their KiCad project (a folder, its .kicad_pro, or a .zip)")
    if has_gate(B, "S"):
        B.head("lock: gate S (scope) approved and current (the scope is agreed before their files are read)")
        B.script("gates_spfr", "check", "S", tail=1)
    else:
        scope_check(B)
    B.head("their project: copied into import/source/, reviewed from a scratch copy (import/IMPORT_REVIEW.md)")
    B.script("import_board", "review", os.path.abspath(paths[0]), *[x for x in args if x.startswith("--")], kicad=True,
             tail=14)
    rv = json.load(open(os.path.join(B.bd, "import", "review.json"), encoding="utf-8"))
    B.say("")
    B.say(f"IMPORT review: {os.path.relpath(os.path.join(B.bd, 'import', 'IMPORT_REVIEW.md'))}  recommended level: {rv['level']}")
    B.say("STOP: the owner picks how much of their board to carry (a tap card: redraw, circuit, placement, copper; give "
          "the review's recommendation and why). Then:")
    B.say(f"  python pipeline/pcb.py {os.path.relpath(B.bd)} import-apply <level>")
    B.done("import review done")


def import_apply(B, args):
    """The owner's level, written into the board's sources (engine/import_board.py apply)."""
    if not args:
        raise SystemExit("import-apply: give the level the owner picked: redraw, circuit, placement or copper")
    B.head(f"their board carried at the owner's level: {args[0]}")
    B.script("import_board", "apply", args[0], kicad=True, tail=30)
    B.done(f"import-apply {args[0]} done; next: python pipeline/pcb.py {os.path.relpath(B.bd)} next")


def _import_step(B):
    """next_step for a board begun elsewhere (board.py BEGUN_ELSEWHERE, or an import/ folder) whose import is not
    finished: (kind, lines), else None."""
    imp = os.path.join(B.bd, "import")
    if not (B.cfg.get("BEGUN_ELSEWHERE") or os.path.isdir(imp)) or os.path.exists(os.path.join(imp, "import.json")):
        return None
    cmd = f"python pipeline/pcb.py {os.path.relpath(B.bd)}"
    if not os.path.exists(os.path.join(imp, "review.json")):
        return "run", ["this board was begun elsewhere. Ask the owner to upload a COPY of their KiCad project (the "
                       "folder or a .zip), never their only one, and to keep their own saved copy in case this "
                       "process breaks their work. The pipeline reads only its own copy and checks theirs is unchanged.",
                       f"then: {cmd} import <path to the copy>",
                       "read first: pipeline/README.md, \"A board begun elsewhere\""]
    rv = json.load(open(os.path.join(imp, "review.json"), encoding="utf-8"))
    return "owner", [f"STOP: their board is reviewed (import/IMPORT_REVIEW.md). The owner picks how much to carry; the "
                     f"review recommends \"{rv['level']}\"" + "".join(f"; {w}" for w in rv.get("why", [])) + ".",
                     "ask with a tap card (redraw, circuit, placement, copper) and the review's reasons; a wrong "
                     "schematic may mean drawing it again (redraw)",
                     f"when they have picked: {cmd} import-apply <level>"]


def _import_check(B, stage):
    """A board begun elsewhere, carried in: the work as this gate built it against their files (a report and review
    sheet items; engine/import_board.py check)."""
    rec = os.path.join(B.bd, "import", "import.json")
    if not os.path.exists(rec) or json.load(open(rec, encoding="utf-8")).get("level") == "redraw":
        return
    if stage == "A" and json.load(open(rec, encoding="utf-8")).get("level") == "circuit":
        return
    B.head("imported work against their files (import/)")
    B.script("import_board", "check", stage, kicad=True, tail=2, fatal=False)


def _no_copper(B, args, stage):
    if os.path.exists(B.pcb) and re.search(r"\(segment\b", open(B.pcb, encoding="utf-8").read()) and "--rerun" not in args:
        raise SystemExit(f"{B.name}: {os.path.basename(B.pcb)} carries copper (gate B or routing): {stage} would regenerate "
                         f"it from the placement. Add --rerun to do that on purpose (route rebuilds the routed board "
                         f"from the approved gate B copy).")


def gate_p(B, args):
    """Parts and schematic before any placement (the owner's pick 2026-11-03): a part or value change then costs a
    regeneration, not a placement round."""
    if has_gate(B, "S"):
        B.head("lock: gate S (scope) approved and current")
        B.script("gates_spfr", "check", "S", tail=1)
    os.makedirs(os.path.join(B.bd, "gateP"), exist_ok=True)
    os.makedirs(os.path.join(B.bd, "gateA"), exist_ok=True)       # make_bom and stock_check write gateA/ first
    _schematic(B, args)
    _import_check(B, "P")
    B.head("BOM, live stock gate, schematic PDF")
    B.script("make_bom", tail=1)
    B.script("stock_check", show=r"FAIL|^stock gate", fatal=False)            # dated gateA/STOCK_CHECK.csv
    B.script("make_bom", tail=1, label="make_bom_stock")
    for f in (f"BOM_{B.name}.csv", "STOCK_CHECK.csv"):
        src = os.path.join(B.bd, "gateA", f)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(B.bd, "gateP", f))
    B.cli("schematic PDF", "sch", "export", "pdf", "-o", os.path.join(B.bd, "gateP", f"{B.name}_schematic.pdf"), B.sch)
    B.head("trace sheets: every net group lit on the schematic, each major IC against its datasheet (trace/)")
    B.script("trace_sheets", tail=3, fatal=False)       # a sheet that cannot be drawn is an item on the review sheet
    B.head("frozen parts and review sheet (gateP/), with the IPC review items (docs/11)")
    B.script("ipc_review", "P", tail=1, fatal=False)
    B.script("gates_spfr", "freeze", "P", tail=2)
    h = _spfr_hash(B, "P")
    _stop(B, "P", "parts and schematic", [
        f"Before the owner's review: one independent reviewer reads only gateP/{B.name}_schematic.pdf, the BOM and the",
        f"datasheets, and writes gateP/SCHEMATIC_REVIEW.md naming the parts hash {h[:8] if h else '?'} (approve-p refuses",
        "without it). Fix what it finds in design.py and run gate-p again."])


def floorplan(B, args):
    """The light check between gates P and A: outline size, connector edges, block areas and fan-out room on one
    picture, before the detailed placement (four boards outgrew their outline after placement started)."""
    _no_copper(B, args, "floorplan")
    if has_gate(B, "P"):
        B.head("lock: gate P approved and current, and the netlist still carries its parts")
        B.script("gates_spfr", "check", "P", tail=1)
        B.script("gates_spfr", "match", "P", tail=12)
    out = os.path.join(B.bd, "gateF")
    os.makedirs(out, exist_ok=True)
    B.head("placement as it stands (blocks and connectors)")
    rc, _ = B.script("gen_pcb", kicad=True, fatal=False, show=r"FAIL|NOT PLACED|^second chance", tail=7)
    if rc:
        B.say("gen_pcb.py failed")
        raise StageFail(1)
    _import_check(B, "A")
    B.head("routing budget: wire demand and IC fan-out room (gateF/route_budget.png)")
    B.script("route_budget", B.pcb, "--out", out, kicad=True, tail=4, fatal=False)
    B.head("renders")
    for side in ("top", "bottom"):
        B.cli(f"{side} render", "pcb", "render", "--side", side, "-w", "1600", "-h", "1100", "-o",
              os.path.join(out, f"floorplan_{side}.png"), B.pcb, fatal=False)
    B.head("frozen floorplan and review sheet (gateF/)")
    B.script("gates_spfr", "freeze", "F", tail=2)
    _stop(B, "F", "floorplan, one tap", ["The owner answers one tap card (outline, connector edges, fan-out room); "
                                         "the tap's label is recorded as the words."])


# ================================================================================================================ gate A
def _schematic(B, args):
    """Symbols, footprints, schematic, ERC, netlist check, net classes and passives (gate P, and gate A again)."""
    cfg = B.cfg
    B.head("symbols, footprints")
    sym = cfg.get("SYMBOLS_BUILDER", "make_symbols")
    if sym and B.has(sym):
        B.script(sym, tail=1)
    fpb = cfg.get("FOOTPRINT_BUILDER", "build_footprints")
    if fpb and B.has(fpb):
        if os.environ.get("PCB_SKIP_FOOTPRINTS") == "1" or "--skip-footprints" in args:
            B.say(f"  {fpb}: skipped (--skip-footprints; the board's committed {B.name}.pretty is used)")
        else:
            B.script(fpb, tail=1)
    for label, script, sargs, kicad in cfg.get("GATE_A_EARLY", []):         # board checks before the schematic
        B.head(label)
        B.script(script, *sargs, kicad=kicad, tail=4)
    if not os.path.exists(os.path.join(B.bd, f"{B.name}.kicad_pro")):
        B.head("new KiCad project (make_project.py: settings from KICAD_PRO_TEMPLATE or engine/templates)")
        B.script("make_project", B.bd, B.name, tail=1)
    B.head("design lint")
    B.script("design", tail=1)
    B.head("schematic, ERC, netlist check")
    gen_schematic(B)
    netlist(B)
    erc = os.path.join(B.bd, "erc.json")
    B.cli("erc", "sch", "erc", "--format", "json", "--severity-all", "-o", erc, B.sch)
    j = json.load(open(erc, encoding="utf-8"))
    v = [x for s in j["sheets"] for x in s["violations"]]
    B.say(f"  ERC violations: {len(v)}")
    for x in v:
        B.say(f"    {x['severity']} {x['type']} {x['description']}")
    if any(x["severity"] == "error" for x in v):
        raise StageFail(1)
    B.script("check_netlist", tail=1)
    B.head("net classes (resolved to the netlist's names, then checked in a re-exported netlist)")
    B.script("netclasses", "write", tail=1)
    netlist(B)
    B.script("netclasses", "check", tail=1)
    B.head("passives (JLC part numbers, cached)")
    B.script("passives", show=r"^passives:")
    B.head("value against order code (a typed-in LCSC number must be the part its value says)")
    B.script("value_codes", show=r"FAIL|NOT CHECKED|^value codes|fix:")
    B.head("via tier (the scope's via option against the board's signal via)")
    B.script("via_tier", show=r"^via tier|fix:")
    B.head("density (the scope's density line against board.py DENSITY)")
    B.script("density", "check", show=r"^density")


def gate_a(B, args):
    cfg = B.cfg
    _no_copper(B, args, "gate-a")
    os.makedirs(os.path.join(B.bd, "gateA"), exist_ok=True)
    for g in "SPF":
        if has_gate(B, g):
            B.head(f"lock: gate {g} approved and current")
            B.script("gates_spfr", "check", g, tail=1)
    _schematic(B, args)
    if has_gate(B, "P"):
        B.head("parts against the approved gate P (refs, values, footprints, nets, classes; order codes free)")
        rc, _ = B.script("gates_spfr", "match", "P", tail=20, fatal=False)
        if rc:
            B.say("  the schematic changed since gate P. STOP: tell the owner what changed and wait for their word; only then "
                  "REOPEN_GATE_P=1 gate-p and a new approval (pipeline/README.md, Re-opening a gate)")
            raise StageFail(1)
    B.head("placement")
    rc, out = B.script("gen_pcb", kicad=True, fatal=False, show=r"FAIL|NOT PLACED|^second chance", tail=7)
    if rc:
        B.say("gen_pcb.py failed")
        raise StageFail(1)
    _import_check(B, "A")
    drc = os.path.join(B.bd, "gateA", "drc_placement.json")
    B.cli("placement DRC", "pcb", "drc", "--format", "json", "--severity-all", "-o", drc, B.pcb)
    j, err, warn, _, _ = drc_counts(drc)
    c = collections.Counter((x["severity"], x["type"]) for x in j["violations"])
    B.say(f"  placement DRC (tracks not routed yet): {dict(c)}")
    for x in j["violations"]:
        if x["severity"] == "error":
            B.say("    " + x["type"] + " " + " / ".join(i["description"][:70] for i in x["items"]))
    if err:
        raise StageFail(1)
    if has_gate(B, "F"):
        B.head("outline and connector edges against the approved floorplan")
        rc, _ = B.script("gates_spfr", "match", "F", B.pcb, tail=20, fatal=False)
        if rc:
            B.say("  the floorplan changed. STOP: tell the owner what changed and wait for their word; only then "
                  "REOPEN_GATE_F=1 floorplan and a new tap (pipeline/README.md, Re-opening a gate)")
            raise StageFail(1)
    for label, script, sargs, kicad in cfg.get("GATE_A_CHECKS", []):        # the board's own checks (escape check, ...)
        B.head(label)
        B.script(script, *sargs, kicad=kicad, tail=6)
    # IPC checks 3 and 4 (docs/11-ipc-rules.md, the owner 2026-11-03): the pads are fixed from here on
    B.head("IPC checks: stencil area ratio and exposed-pad paste, hand-solder lands (gateA/paste_check.json, hand_lands.json)")
    B.script("paste_check", B.pcb, os.path.join(B.bd, "gateA"), kicad=True, tail=2)
    B.script("hand_lands", B.pcb, os.path.join(B.bd, "gateA"), kicad=True, tail=2)
    # routing budget (the owner 2026-11-01: check the board size and the via room at placement, before any copper): the wire
    # demand map against the signal layers' capacity, and the fan-out record when board.FANOUT_AT_PLACEMENT is on
    B.head("routing budget: wire demand map and IC fan-out (gateA/route_budget.png, gateA/fanout.json)")
    B.script("route_budget", B.pcb, "--out", os.path.join(B.bd, "gateA"), kicad=True, tail=4, fatal=False)
    # router visual check (the owner 2026-11-04): walled-in pins, nets nobody can join, dense areas, before any router; a
    # report for the owner's review (gateA/routability/), not yet a gate
    B.head("router visual check (routability map)")
    B.script("routability", B.pcb, "--out", os.path.join(B.bd, "gateA", "routability"), "--stage", "A", kicad=True,
             tail=3, fatal=False)
    if cfg.get("GATE_A_LINK_TRIAL"):
        _link_trial(B)
    B.head("renders, group map, BOM, schematic PDF")
    B.script("render_gate_a", kicad=True, tail=4)
    B.script("draw_map", tail=1)
    B.script("make_bom", tail=1)
    B.cli("schematic PDF", "sch", "export", "pdf", "-o", os.path.join(B.bd, "gateA", f"{B.name}_schematic.pdf"), B.sch)
    B.head("JLC CPL check (every assembled part against its EasyEDA pads)")
    # the EasyEDA footprint cache is not committed (<name>.3dshapes/ is gitignored): fetch what a fresh checkout lacks
    B.script("jlc_cpl", "fetch", B.pcb, kicad=True, label="jlc_cpl_fetch", fatal=False)
    rc, _ = B.script("jlc_cpl", "check", B.pcb, "--csv", os.path.join(B.bd, "gateA", "jlc_cpl_check.csv"), kicad=True,
                     tail=3, fatal=cfg.get("CPL_CHECK_FATAL", True) and os.environ.get("PCB_CPL_CHECK") != "report")
    for label, script, sargs, kicad in cfg.get("GATE_A_LATE", []):          # e.g. close-ups of a change list
        B.head(label)
        B.script(script, *sargs, kicad=kicad, tail=3, fatal=False)
    B.script("ipc_review", "A", B.pcb, kicad=True, tail=1, fatal=False)     # gateA/IPC_REVIEW_A.md (R4; R1-R3 on AB boards)
    B.head("placement diffs, frozen copy")
    for ref in cfg.get("REVIEW_REFS", []):
        B.script("placement_diff", "--commit", ref, "--out", os.path.join(B.bd, "gateA", f"placement_diff_vs_{ref}.txt"), tail=1)
    if _in_git(B.bd):
        B.script("placement_diff", tail=2)      # vs git HEAD before approval; exit 1 after approval on a change
    B.script("approvals", "freeze", tail=2)
    h = frozen_hash(B, "A")
    n = 1 + len(cfg.get("GATE_A_SET", []))
    B.say("")
    B.say(f"GATE A package: {os.path.relpath(os.path.join(B.bd, 'gateA'))}  approval hash {h}")
    B.say(f"STOP: the owner reviews gate A. Approval (the owner's words verbatim, {n} hash(es): this board, then GATE_A_SET):")
    B.say(f'  python pipeline/pcb.py {os.path.relpath(B.bd)} approve {h}{" <hash>" * (n - 1)} "<the owner\'s words>"')
    B.say("  (commit and push the frozen copy first: the approval names the commit that holds it)")
    B.done("gate-a done")


def _link_trial(B):
    """Gate A's link trial (board.GATE_A_LINK_TRIAL; the owner 2026-11-04: "We cant get all the way to the last gate and find
    blockers that even a human cant fix. Lets make the fanout and vias an early priority"): gate B's first copper (the
    power stage, the scripted nets, the short local links with their via phase) laid on a scratch copy of this
    placement, gateA/link_trial/. A pair it leaves is walled in by the placement (cs_probe 2026-11-04: U19's BOOT2 pin
    boxed in by its own fan-out vias and the VCC cap under the 0.4 mm voltage spacing, R80 turned so its FB link
    wrapped round its VOUT pad): move the parts before the approval, not at the last gate. A report, not a gate."""
    B.head("link trial: gate B's scripted nets and short local links on a scratch copy (gateA/link_trial/)")
    d = os.path.join(B.bd, "gateA", "link_trial")
    os.makedirs(d, exist_ok=True)
    for ext in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        src = os.path.join(B.bd, B.name + ext)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(d, B.name + ext))
    # POWER_LINKS_REC: the trial's own via arrays, for every step after them (local_links keeps out of the link bands
    # they anchor, power_links.bands), never the gate B record of another run
    env = {"PCB_FILE": os.path.join(d, B.name + ".kicad_pcb"), "LINK_TRIAL_SRC": B.pcb, "LOCAL_LINKS_OUT": d,
           "POWER_LINKS_REC": os.path.join(d, "power_links.json")}
    s = B.skip
    rc, _ = B.script("power_stage", kicad=True, env=dict({"FANOUT": "0"}, **B.step_env("power_stage"), **env),
                     label="trial power_stage", tail=1, fatal=False)
    if rc == 0 and not s("route_scripted"):
        rc, _ = B.script("route_scripted", kicad=True, env=dict(B.step_env("route_scripted"), **env),
                         label="trial route_scripted", show=r"open:|^dcdc", fatal=False)
    # gate B's order (gate_b_steps): with the GND pads' vias laid first, the via arrays and trunks go before them
    trunks = None
    if rc == 0 and "power_links_arrays" in gate_b_steps(B)[:gate_b_steps(B).index("decap_links")] \
            and not s("power_links_arrays"):
        ra, _ = B.script("power_links", "arrays", kicad=True,
                         env=dict(B.step_env("power_links_arrays"), **env),
                         label="trial power_links_arrays", show=r"does not fit|no neck|^power links", fatal=False)
        trunks = ra == 0               # a trunk segment or neck that does not fit: the board is saved, the trial goes on
    if rc == 0 and B.cfg.get("DECAP_LINKS") and not s("decap_links"):
        rc, _ = B.script("decap_links", kicad=True, env=dict(B.step_env("decap_links"), **env), label="trial decap_links",
                         show=r"^decap links|^  LEFT", fatal=False)
    if rc == 0 and B.cfg.get("LOCAL_LINKS") and not s("local_links"):
        rc, _ = B.script("local_links", kicad=True, env=dict(B.step_env("local_links"), **env), label="trial local_links",
                         show=r"^local links|^  left|^fanout:", fatal=False)
    js = os.path.join(d, "local_links.json")
    if rc or not os.path.exists(js):
        B.say("  link trial did not finish (see the log): no verdict")
        return
    left = json.load(open(js, encoding="utf-8")).get("left", [])
    if trunks is False:
        B.say("  link trial: a power trunk segment or neck does not fit (lines above): gate B would stop there")
    B.say(f"  link trial: {len(left)} short pair(s) left that gate B's first copper could not lay"
          + (": look at each before approving (a part to move or turn), gateA/link_trial/local_links.json" if left else ""))


def _in_git(path):
    return subprocess.run(["git", "-C", path, "rev-parse"], capture_output=True).returncode == 0


# ================================================================================================================ gate B
def _gate_b_start(B):
    if os.environ.get("REOPEN_GATE_A"):
        raise SystemExit("REOPEN_GATE_A is set: gate B never re-opens gate A; unset it")
    rc, _ = B.script("approvals", "b-approved", fatal=False)
    if rc == 0 and os.environ.get("REOPEN_GATE_B") != "1":
        raise SystemExit(f"{B.name}: gate B is approved: the gate-b stage stops. STOP: tell the owner what must change and "
                         f"wait for their word; only then REOPEN_GATE_B=1 (pipeline/README.md, Re-opening a gate)")
    os.makedirs(os.path.join(B.bd, "gateB"), exist_ok=True)


def _chip_spokes(B, gate_b=False):
    """IPC check 2's fix (docs/11): 0402 / 0201 pads meet the pours through thermal spokes; refills under the rules. At
    gate B on a pour-first board a pad whose spokes the ground-reach prediction cuts off stays solid (--reach)."""
    B.head("small-chip pads on thermal spokes (chip_spokes.py; tombstoning, IPC check 2)")
    B.script("chip_spokes", B.pcb, *(["--reach"] if gate_b and pour_first(B) else []), kicad=True, tail=1, fatal=False)


def _pour_necks(B):
    """After the routing stage's last fill: a pour neck under the minimum connection width that leads to copper joining
    nothing (a finger between other nets' copper) is trimmed by a fill-only rule area (engine/pour_necks.py); a neck
    with the net's items on both sides stays. cs_probe route 22: 0.06 mm in the L1 GND pour above J8."""
    B.head("pour necks to copper that joins nothing, trimmed (pour_necks.py)")
    B.script("pour_necks", B.pcb, kicad=True, tail=4, fatal=False)


def _gnd_reach_again(B):
    """Pour-first: the ground reach once more after the tidy and the small-chip spokes, tying any GND pour piece they
    cut off (cs_probe 2026-11-05: gnd_reach passed, then the gate B summary's DRC found two pieces with a GND pin each
    and no via), its vias locked like the rest; gnd_reach.json keeps the first run's vias (GND_REACH_AGAIN)."""
    if not pour_first(B) or B.skip("gnd_reach"):
        return
    B.head("ground reach again after the tidy and the spokes (gnd_reach), its vias locked")
    B.script("gnd_reach", kicad=True, env=dict(B.step_env("gnd_reach"), GND_REACH_AGAIN="1"), tail=1,
             label="gnd_reach_again")
    B.script("lock_all", kicad=True, env=B.step_env("lock_all"), tail=1, label="lock_all_again")


def _gate_b_checks(B, layer_rules=True):
    """The checks after the copper, common to both recipes (from run_gate_b.sh / run_gate_b_io.sh)."""
    B.head("DRC under the frozen gate A rules, summary, layer rules, keep-outs, power gate")
    B.script("gate_b_summary", kicad=True, tail=8)
    if "gnd_reach" in _record_checks(B):
        # pour-first: the reach check again on the finished gate B board (after the tidy, locks and dangling removal),
        # changing nothing; its record carries this board's hash and the ground map is redrawn from it
        B.script("gnd_reach", "--verify", kicad=True, tail=1, label="gnd_reach_verify")
    if "ve_region" in _record_checks(B):
        B.script("ve_region_check", kicad=True, tail=2)
    stack = B.cfg.get("LAYER_STACK")
    if layer_rules and stack and "layer_rules" in _record_checks(B):
        rc, _ = B.script("check_layer_rules", B.pcb, "--stack", stack, "--quiet", fatal=False,
                         stdout_file=os.path.join(B.bd, "gateB", "layer_rules.txt"))
        B.say(f"  layer rules: {'PASS' if rc == 0 else 'FAIL'}")
        if rc:
            raise StageFail(1)
    B.script("keepout_check", B.pcb, kicad=True, tail=2)
    if "island_necks" in _record_checks(B):
        # power islands keep their width: no neck under board.ISLAND_NECK_MM between an island's own vias (the owner
        # 2026-10-31, cs_probe's PT_VOUT island necked by a TVS's GND via row)
        rc, _ = B.script("island_necks", B.pcb, kicad=True, tail=8, fatal=False)
        if rc:
            B.say("  island necks FAIL: " + os.path.relpath(os.path.join(B.bd, "gateB", "island_necks.png")))
            raise StageFail(1)
    if "voltage_spacing" in _record_checks(B):
        # every net above 15 V keeps its IPC-2221B gap, hot-plug margin included (the owner 2026-11-03: a laptop charger
        # hot-plugged into USB-C arcs across small gaps)
        rc, _ = B.script("voltage_spacing", B.pcb, kicad=True, tail=12, fatal=False)
        if rc:
            B.say("  voltage spacing FAIL: " + os.path.relpath(os.path.join(B.bd, "gateB", "voltage_spacing.txt")))
            raise StageFail(1)
    elif B.cfg.get("NET_VOLTAGE") is None:
        B.say("  WARNING: board.py has no NET_VOLTAGE, so no voltage spacing check (declare nets above 15 V; {} = none)")
    if B.cfg.get("COPPER_TIDY_ALL"):
        # gate B copper is frozen, so the finish stage's every-track gate (H/V/45, no staircases) is checked on it here,
        # before the long power solve (copper_tidy's every-net pass straightens what it can first)
        B.head("every track H/V/45, no staircases (the finish stage's check, on the gate B copper)")
        if not copper_style_all(B, os.path.join(B.bd, "gateB", "copper_style_all.json")):
            B.say("  every-track style FAIL: " + os.path.relpath(os.path.join(B.bd, "gateB", "copper_style_all.json")))
            raise StageFail(1)
    B.head("IPC checks: small-chip thermal balance, vias in pads (docs/11)")
    B.script("tombstone", B.pcb, os.path.join(B.bd, "gateB"), kicad=True, tail=2)
    B.script("via_in_pad", B.pcb, os.path.join(B.bd, "gateB"), kicad=True, tail=2)
    B.script("power_gate", B.pcb, tail=4)
    copper_style(B, os.path.join(B.bd, "gateB", "copper_style.json"))
    B.head("footprints against the approved gate A copy")
    B.script("placement_diff", B.pcb, tail=1)
    B.head("renders, plane map, gate B report, routing room")
    B.script("render_gate_b", kicad=True, tail=3)
    B.script("draw_planes", tail=1)
    B.script("gate_b_report", kicad=True, tail=6)
    B.script("draw_room", tail=1)
    # router visual check on the power copper (the owner 2026-11-04): a net the gate B copper walled in shows here, before
    # approval, not as a hand-finish list after the route (gateB/routability/; a report, not yet a gate)
    B.script("routability", B.pcb, "--out", os.path.join(B.bd, "gateB", "routability"), "--stage", "B", kicad=True,
             tail=3, fatal=False)
    B.script("ipc_review", "B", B.pcb, kicad=True, tail=1, fatal=False)     # gateB/IPC_REVIEW_B.md (R5 copper balance)
    # copper under IC bodies (the owner 2026-11-04: "please dont route underbody where possible"; bodies.py): a report
    B.script("bodies", B.pcb, os.path.join(B.bd, "gateB", "under_body.txt"), kicad=True, tail=1, fatal=False)
    B.head("frozen gate B copy (freeze-b refuses unless every gate B check passed on this board)")
    B.script("approvals", "freeze-b", tail=12)
    h = frozen_hash(B, "B")
    B.say("")
    B.say(f"GATE B package: {os.path.relpath(os.path.join(B.bd, 'gateB'))}  approval hash {h}")
    B.say("STOP: the owner reviews gate B. Approval (after gate A is approved):")
    B.say(f'  python pipeline/pcb.py {os.path.relpath(B.bd)} approve-b {h} "<the owner\'s words>"')
    B.done("gate-b done")


def _record_checks(B):
    import importlib
    default = ("summary", "power_gate", "dangling", "keepout_boxes", "report", "copper_style") + \
        (("layer_rules", "island_necks") if B.cfg.get("LAYER_STACK") else ()) + (("gnd_reach",) if pour_first(B) else ()) + \
        (("voltage_spacing",) if B.cfg.get("NET_VOLTAGE") is not None else ())
    return tuple(B.cfg.get("GATE_B_CHECKS", default))


def copper_style(B, out):
    """The copper style check (copper_style.py) on the board's rails: board.COPPER_STYLE {layers, tracks_only,
    enforce, and any of its limits escape / step / stair / neck / nets}. Enforced (a FAIL stops the stage) unless enforce is False; its JSON carries the board's approval hash."""
    cs = dict(dict(layers="F.Cu,B.Cu", tracks_only="", enforce=True), **(B.cfg.get("COPPER_STYLE") or {}))
    limits = [a for k in ("escape", "step", "stair", "neck", "nets") if k in cs for a in (f"--{k}", cs[k])]
    rc, _ = B.script("copper_style", B.pcb, "--layers", cs["layers"], "--tracks-only", cs["tracks_only"], *limits,
                     "--json", out, "--quiet", fatal=False, tail=3)
    if rc and cs["enforce"]:
        B.say("  copper style FAIL (board.COPPER_STYLE enforce): see " + os.path.relpath(out))
        raise StageFail(1)
    if rc:
        B.say("  copper style: FAIL reported, not enforced on this board (board.COPPER_STYLE enforce=False)")


def copper_style_all(B, out):
    """The finish stage's tidy-track gate (the owner, 2026-10-18: every track H, V or 45 degrees, no grid staircases):
    copper_style.py on every net and every copper layer, angle and stair items only (the width, zone and duplicate rules
    stay with the rails check). board.COPPER_STYLE_ALL {layers, nets, kinds, enforce, escape / step / stair}. The
    leftovers it lists go to the owner by position; enforce False reports them without failing the stage."""
    cs = dict(dict(layers="all", nets=".", kinds="angle,stair", enforce=True), **(B.cfg.get("COPPER_STYLE_ALL") or {}))
    limits = [a for k in ("escape", "step", "stair") if k in cs for a in (f"--{k}", cs[k])]
    rc, _ = B.script("copper_style", B.pcb, "--layers", cs["layers"], "--tracks-only", "", "--nets", cs["nets"],
                     "--kinds", cs["kinds"], *limits, "--json", out, "--quiet", fatal=False, tail=4, label="copper_style_all")
    if rc and not cs["enforce"]:
        B.say("  every-track style: FAIL reported, not enforced on this board (board.COPPER_STYLE_ALL enforce=False)")
    return rc == 0 or not cs["enforce"]


GATE_B_STEPS = ("power_stage", "route_scripted", "decap_links", "local_links", "route_fr_rails", "power_links_arrays",
                "pin_escape_b", "power_fanout", "power_patch", "power_join", "power_pours", "power_links_zones",
                "link_prune", "pour_ties", "group_join", "gnd_pour", "gnd_reach", "copper_tidy", "lock_all")


def _links_gnd_first(B):
    """engine/local_links.gnd_first, seen from here: board.LOCAL_LINKS (not skipped) on a pour-first board lays every GND
    pad's via by its role before the short links (cs_probe 2026-11-05: links laid first took 16 decap GND pads' via
    room), so gate B's power fan-out lays no GND of its own. The via arrays and trunks (power_links arrays) then go
    first of all: power_links lays them before any fan-out so the fan-out goes round them (a GND fan-out via once took
    the only spot at U2.6), and cs_probe's run 6 (2026-11-05), with the GND vias laid ahead of them, could not lay 5
    VSYS trunk segments and 3 necks for GND vias in their corridors."""
    c = B.cfg.get("LOCAL_LINKS")
    return bool(c) and pour_first(B) and not B.skip("local_links") and (not isinstance(c, dict) or c.get("gnd_first", True))


def gate_b_steps(B):
    """The planes recipe's steps in the order they run: GATE_B_STEPS, with power_links_arrays (and pin_escape_b after
    it) moved ahead of decap_links and local_links when local_links lays the GND pads' vias first (_links_gnd_first)."""
    st = list(GATE_B_STEPS)
    if _links_gnd_first(B):
        st.remove("power_links_arrays")
        st.remove("pin_escape_b")
        k = st.index("decap_links")
        st[k:k] = ["power_links_arrays", "pin_escape_b"]
    return tuple(st)


def _pin_escape_on(B):
    """board.py PIN_ESCAPE (default board.FANOUT_AT_PLACEMENT): engine pin_escape.py, at gate B for the pins whose
    fan-out via a pre-link or trunk took, and in the routing stage for every fine-pitch pin still without a via."""
    return bool(B.cfg.get("PIN_ESCAPE", B.cfg.get("FANOUT_AT_PLACEMENT", False)))


def _pin_escape_b(B):
    """Gate B, right after the via arrays and trunks: a new via at once for each fine-pitch pin whose gate A fan-out via
    a pre-link or trunk took (fanout_ic.yield_to), so the rest of gate B's copper goes round it instead of over its
    room (cs_probe 2026-11-14, gate B 3b4fd0d2: the AVDD join ran along U53's pin row over the only via room of the
    three pins the VSYS trunk had taken the vias of, and they stayed open to the end of routing)."""
    B.head("pin escapes: a new via for each fine-pitch pin whose fan-out via the pre-links and trunks took")
    B.script("pin_escape", "--gate-b", kicad=True, env=B.step_env("pin_escape_b"), label="pin_escape_b", tail=12)


def gate_b_planes(B):
    """run_gate_b.sh (cs_core): plane/island stacks. GATE_B_FROM=<a step of gate_b_steps(B)> resumes on the gate B
    board as it stands from that step: the steps before it are not run again, power_stage (which starts over from the
    frozen gate A copy) included, and every check after the copper runs as usual (cs_probe 2026-11-05: a container
    restart stopped gate B in group_join, 32 min in, with the board saved after pour_ties)."""
    steps = gate_b_steps(B)
    start = os.environ.get("GATE_B_FROM")
    if start and start not in steps:
        raise SystemExit(f"GATE_B_FROM={start}: not a gate B step ({', '.join(steps)})")
    before = set(steps[:steps.index(start)]) if start else set()
    s = lambda label: B.skip(label) or label in before
    arrays_first = steps.index("power_links_arrays") < steps.index("local_links")
    B.head("net-name tests")
    B.script("test_netnames", kicad=True, show=r"^(ok|FAIL)|failed")
    if "power_stage" in before:
        B.head(f"resume from {start} on the gate B board as it stands (GATE_B_FROM): {len(before)} step(s) not run again")
        # power_stage's own lock: gate A approved and the live board its placement, under its rules
        B.script("approvals", "check", tail=1)
    else:
        B.head("power stage: planes, islands, VIPPO (refuses without an approved gate A)")
        B.script("power_stage", kicad=True, env=dict({"FANOUT": "0"}, **B.step_env("power_stage")), show=r"VIPPO|saved|gate B source")
    if not s("route_scripted"):
        B.head("scripted RF / crystal / switch-node nets")
        B.script("route_scripted", kicad=True, env=B.step_env("route_scripted"), show=r"round|open:|escape stubs|^dcdc")
    if arrays_first and not s("power_links_arrays"):
        B.head("power links: via arrays and trunks, before the GND pads' vias and the short links go round them")
        B.script("power_links", "arrays", kicad=True, env=B.step_env("power_links_arrays"), label="power_links_arrays",
                 tail=1)
    if arrays_first and _pin_escape_on(B) and not s("pin_escape_b"):
        _pin_escape_b(B)
    if B.cfg.get("DECAP_LINKS") and not s("decap_links"):
        # before the short signal links (cs_probe gate B run 12, 2026-11-05: the links laid first ringed C29 with
        # RP_ADC_AVDD between U8's pin row and the cap, and C29 / C34 were left to the power join, which failed)
        B.head("fine-pitch supply pins to their decaps (board.DECAP_LINKS), before the short links and the plane "
               "fan-out take their room")
        B.script("decap_links", kicad=True, env=B.step_env("decap_links"), tail=1)
    if B.cfg.get("LOCAL_LINKS") and not s("local_links"):
        # board.LOCAL_LINKS (the owner 2026-11-04: fan-out and vias an early priority): every short signal pair at its parts
        # (boot caps, gate resistors, sense and bias parts) laid on their layer and locked before the power copper
        B.head("short local signal links (board.LOCAL_LINKS), before the power copper walls them in")
        B.script("local_links", kicad=True, env=B.step_env("local_links"), tail=4)
    if B.cfg.get("PLANES_FR_RAILS") and not s("route_fr_rails"):
        # board.py PLANES_FR_RAILS: Freerouting lays the rails with no L5 island or fill (route_fr "rails"; their
        # classes outer-only through placement.OUTER_ONLY_EXTRA) before the plane fan-out takes the room
        B.head("rails without an island (Freerouting, L1/L6)")
        B.fr("rails", "route_fr_rails", env=dict({"FR_THREADS": "1"}, **B.step_env("route_fr_rails")), gate=True, tail=1)
    B.head("power links (via arrays), plane fan-out, power patches, joins, pours, link zones, pruning, ties, group joins")
    for label, script, sargs in (("power_links_arrays", "power_links", ["arrays"]), ("pin_escape_b", "pin_escape", []),
                                 ("power_fanout", "power_fanout", []),
                                 ("power_patch", "power_patch", []), ("power_join", "power_join", []),
                                 ("power_pours", "power_pours", []), ("power_links_zones", "power_links", ["zones"]),
                                 ("link_prune", "link_prune", []), ("pour_ties", "pour_ties", []), ("group_join", "group_join", []),
                                 ("heat_copper", "heat_copper", []), ("gnd_pour", "gnd_pour", []), ("gnd_reach", "gnd_reach", []),
                                 ("copper_tidy", "copper_tidy", []), ("lock_all", "lock_all", [])):
        if label in ("gnd_pour", "gnd_reach") and not pour_first(B):
            continue
        if label == "power_links_arrays" and arrays_first:
            continue
        if label == "pin_escape_b":
            if not arrays_first and _pin_escape_on(B) and not s(label):
                _pin_escape_b(B)
            continue
        if not s(label):
            # GND pads of one part share a via at gate B (fanout2 GND_FANOUT; the owner 2026-10-17); pour-first boards
            # join GND by pad role, the L1 / L6 GND pours drawn here (no stitching: it follows routing), and the
            # reach check proves the pour can still join every 'pour' pad once the signals are routed (the owner 2026-10-18)
            # (local_links lays the GND pads' vias before its links on a pour-first board: then no GND here)
            gf = "none" if _links_gnd_first(B) else "roles" if pour_first(B) else "cluster"
            e = {"power_fanout": {"GND_FANOUT": gf},
                 "gnd_pour": {"GND_STITCH": "0", "POUR_CUT_BOXES": "1"}}.get(label, {})
            B.script(script, *sargs, kicad=True, env=dict(e, **B.step_env(label)), label=label, tail=1)
    B.script("approvals", "rules", B.pcb, tail=1)
    _chip_spokes(B, gate_b=True)      # before the dangling step: dangling.json carries the board hash the record checks
    _gnd_reach_again(B)
    B.head("dangling vias and tracks removed")
    B.script("dangling", kicad=True, show=r"^dangling|  LEFT")
    if B.has("escape_check") and not s("escape_check_gate_b"):
        B.head("escape check against the gate B copper (the board's own check)")
        B.script("escape_check", "--gate-b", B.pcb, kicad=True, show=r"^escape check|ACCEPTED|  FAIL")
    _gate_b_checks(B)


def gate_b_routed(B):
    """run_gate_b_io.sh (cs_io): 2 / 4-layer boards, the rails by Freerouting from the approved gate A copy."""
    start = os.environ.get("GATE_B_FROM")
    if start and start != "lock_all":
        raise SystemExit(f"GATE_B_FROM={start}: the routed recipe resumes at lock_all only (copper carried onto the "
                         f"live board is locked, checked and frozen; pipeline/README.md, 'Carrying approved copper')")
    s = (lambda label: label != "lock_all" or B.skip(label)) if start else B.skip
    B.head("lock: gate A approved; gate B starts from the approved frozen copy")
    B.script("approvals", "check", tail=1)
    if start:
        # the owner released a copy of approved copper onto this board (pipeline/README.md, 'Carrying approved
        # copper'): no copper step runs again; the placement must still be the approved gate A placement
        B.head("resume at lock_all on the live board as it stands (GATE_B_FROM): no copper step run again")
    else:
        copy_set(B, os.path.join(B.bd, "gateA", f"{B.name}_placement"), os.path.join(B.bd, B.name))
    B.script("placement_diff", B.pcb, tail=1)
    if B.cfg.get("IMPORTED_COPPER") and not start:
        # a board begun elsewhere, carried at "copper": their tracks, arcs, vias and zones go down first, locked, and
        # the steps below add only what is missing (engine/import_board.py copper; gateB/import_copper.json)
        B.head("their copper from import/source/, locked (a board begun elsewhere)")
        B.script("import_board", "copper", kicad=True, tail=14)
    B.head("pre-links, USB-C crossovers, supply rails (route_fr power), isolated side (route_fr barrier), GND vias, pours")
    fr = {"FR_THREADS": "1"}           # one optimizer thread: every pass, and the frozen hash, repeat on a rerun (list 10)
    steps = [
            ("pre_links_1", "pre_links", ["1"], True, fr), ("pre_links_2", "pre_links", ["2"], True, fr),
            ("usbc_cross", "usbc_cross", [], True, fr), ("vippo", "vippo", [], True, {}),   # board.VIPPO_ARRAY (cs_ptz)
            ("route_scripted", "route_scripted", [], True, {}),
            # fine-pitch pins to their decaps (board.DECAP_LINKS), before the short links take their room
            # (cs_probe 2026-11-05), then the short signal pairs at their parts (board.LOCAL_LINKS), then the wide
            # trunks with via arrays (board.POWER_LINK_ARRAYS / POWER_TRUNKS), before any router (cs_cam: the SG2002)
            ("decap_links", "decap_links", [], True, {}),
            ("local_links", "local_links", [], True, {}),
            ("power_links_arrays", "power_links", ["arrays"], True, {}),
            ("route_fr_power", "fr", ["power"], True, fr),
            ("route_fr_barrier", "fr", ["barrier"], True, fr),
            ("neck_fix", "neck_fix", [], True, {}),            # the router's long necks back to full width (copper style)
            ("power_assist", "power_assist", [], True, {}),    # board.VIA_TWIN / RAIL_WIDEN: rail vias twinned, runs widened
            ("destair", "destair", [], True, {}),              # the router's staircases in a rail straightened (copper style)
            # GND pads join the pours: one via per group of a part's GND pads (fanout2 GND_FANOUT), and no stitching
            # grid until routing succeeds (docs/02 s12); the owner 2026-10-17, gate B vias are routing bottlenecks
            ("heat_copper", "heat_copper", [], True, {}),      # placement.HEAT_COPPER: a hot tab's zones and vias
            ("power_fanout", "power_fanout", [], True,
             {"GND_FANOUT": "none" if _links_gnd_first(B) else "roles" if pour_first(B) else "cluster"}),
            # stitching follows routing (docs/02 s12); the pour stays out of the keep-out boxes' signal lanes
            ("gnd_pour", "gnd_pour", [], True, {"GND_STITCH": "0", "POUR_CUT_BOXES": "1"}),
            ("pour_ties", "pour_ties", [], True, {"POUR_TIES_ZONES": "*_pour"}),   # a ground piece with no via: a pad's tie
            ("power_join", "power_join", [], True, {}),
            ("gnd_reach", "gnd_reach", [], True, {})]          # pour-first: will the pour reach every 'pour' pad?
    if _links_gnd_first(B):            # the arrays and trunks before the GND pads' vias local_links lays (_links_gnd_first)
        arr = next(st for st in steps if st[0] == "power_links_arrays")
        steps.remove(arr)
        steps.insert(next(k for k, st in enumerate(steps) if st[0] == "decap_links"), arr)
    for label, script, sargs, kicad, env in steps:
        if label == "power_links_arrays" and not (B.cfg.get("POWER_LINK_ARRAYS") or B.cfg.get("POWER_TRUNKS")):
            continue
        if label == "gnd_reach" and not pour_first(B):
            continue
        # RF, crystal and switch-node nets (route_scripted.py) before the rails, on boards that ask for it
        # (board.GATE_B_SCRIPTED; cs_probe: the converters' switch nodes and the RF lines take their short paths first)
        if label == "route_scripted" and not B.cfg.get("GATE_B_SCRIPTED"):
            continue
        if label == "local_links" and not B.cfg.get("LOCAL_LINKS"):
            continue
        if s(label):
            continue
        if script == "fr":
            B.fr(sargs[0], label, env=dict(env, **B.step_env(label)), gate=True, tail=1)
        else:
            B.script(script, *sargs, kicad=kicad, env=dict(env, **B.step_env(label)), label=label, tail=1)
    # power_join fills with KiCad's python (no .kicad_dru): refill under the project's rules
    rep = os.path.join(B.bd, "gateB", "_refill.json")
    if not start:
        B.cli("refill", "pcb", "drc", "--refill-zones", "--save-board", "--format", "json", "-o", rep, B.pcb, fatal=False)
    if os.path.exists(rep):
        os.remove(rep)
    for label in ("copper_tidy", "lock_all"):
        if not s(label):
            B.script(label, kicad=True, env=B.step_env(label), tail=1)
    B.script("approvals", "rules", B.pcb, tail=1)
    _chip_spokes(B, gate_b=True)      # before the dangling step: dangling.json carries the board hash the record checks
    _gnd_reach_again(B)
    B.head("dangling vias and tracks removed")
    B.script("dangling", kicad=True, show=r"^dangling|  LEFT")
    _gate_b_checks(B)


def gate_b(B, args):
    _gate_b_start(B)
    recipe = B.cfg.get("GATE_B_RECIPE", "routed")
    B.say(f"{B.name}: gate B, recipe '{recipe}'")
    {"planes": gate_b_planes, "routed": gate_b_routed}[recipe](B)


# ================================================================================================================ trial route
def trial(B, args):
    """A trial route of the frozen gate B copy before the owner reviews gate B (the process review 2026-11-03: four
    boards found walled-in signals only after gate B was approved; cs_obd's lesson, docs/02 section 31). The route
    stage runs on a scratch copy of the board folder beside it, from the frozen copy as GATE_B_PENDING, so nothing of
    this board changes but gateB/trial_route.json and gateB/trial/."""
    h = frozen_hash(B, "B")
    if not h:
        raise SystemExit(f"{B.name}: no frozen gate B copy: run gate-b first")
    work = B.bd.rstrip(os.sep) + "__trial"                  # a sibling: board.py's relative paths still resolve
    if os.path.exists(work):
        shutil.rmtree(work)
    B.head(f"scratch copy {os.path.basename(work)}, route from gate B copy {h[:12]}")
    shutil.copytree(B.bd, work, ignore=shutil.ignore_patterns("fab", "route", "logs", "__pycache__", ".pcb.lock",
                                                              ".tmp", "gateR", "*.zip"))
    rc, out = B.run("trial route", [B.py, "-u", os.path.abspath(__file__), work, "route"],
                    env={"GATE_B_PENDING": h, "REOPEN_GATE_A": None}, tail=4, fatal=False, cwd=PIPE)
    rep = os.path.join(work, "route", "drc_routed.json")
    tdir = os.path.join(B.bd, "gateB", "trial")
    os.makedirs(tdir, exist_ok=True)
    res = {"gate_b_copy": h, "date": time.strftime("%Y-%m-%dT%H:%M:%S"), "route_exit": rc, "open": None,
           "drc_errors": None}
    if os.path.exists(rep):
        j, err, _, _, _ = drc_counts(rep)
        res.update(open=len(j["unconnected_items"]), drc_errors=sum(err.values()), drc_types=dict(err))
        shutil.copyfile(rep, os.path.join(tdir, "drc_trial.json"))
        B.script("route_budget", os.path.join(work, f"{B.name}.kicad_pcb"), "--opens", rep, "--out", tdir, kicad=True,
                 tail=3, fatal=False, label="route_budget_trial")
    for f in ("HAND_FINISH.md",):
        if os.path.exists(os.path.join(work, f)):
            shutil.copyfile(os.path.join(work, f), os.path.join(tdir, f))
    open(os.path.join(B.bd, "gateB", "trial_route.json"), "w", encoding="utf-8", newline="\n").write(
        json.dumps(res, indent=1) + "\n")
    if os.environ.get("TRIAL_KEEP") != "1":
        shutil.rmtree(work, ignore_errors=True)
    if res["open"] is None:
        B.say(f"trial route: the route stage stopped (exit {rc}) before its DRC; see logs/trial.log")
        raise StageFail(1)
    B.done(f"trial route of gate B {h[:12]}: {res['open']} connection(s) open, {res['drc_errors']} DRC error(s) "
           f"(gateB/trial_route.json; gateB/trial/route_budget.png marks the opens). Put the count in the gate B package")


# ================================================================================================================ route
def _route_start(B):
    if os.environ.get("REOPEN_GATE_A"):
        raise SystemExit("REOPEN_GATE_A is set: routing never re-opens gate A; unset it")
    B.env.pop("GATE_A_PENDING", None)                    # strict gate A
    os.makedirs(os.path.join(B.bd, "route"), exist_ok=True)
    B.head("locks: gate B approved on the current gate A approval; routing starts from the approved gate B copy")
    B.script("approvals", "check-b", tail=1)
    pend = os.path.join(B.bd, "route", "PENDING.txt")
    if os.environ.get("GATE_B_PENDING"):
        open(pend, "w").write(f"routed from gate B copy {os.environ['GATE_B_PENDING']}, PENDING the owner's gate B re-approval\n")
    elif os.path.exists(pend):
        os.remove(pend)
    copy_set(B, os.path.join(B.bd, "gateB", f"{B.name}_power"), os.path.join(B.bd, B.name))
    ties = os.path.join(B.bd, "route", "gnd_island_ties.json")    # the last routed board's joins (island_vias keeps them)
    if os.path.exists(ties):
        os.remove(ties)
    B.script("approvals", "via-rule", B.pcb, tail=1)     # board.SIGNAL_VIA (the owner's signal-via rule) on the working rules
    B.script("placement_diff", B.pcb, tail=1)


def _route_end(B, routed_name):
    B.head("end checks: placement, approved gate B copper kept, DRC, power gate, keep-outs")
    B.script("placement_diff", B.pcb, "--codes-from-design", tail=2)   # a resumed route may carry part-numbers' codes
    B.script("canon", "--kept", os.path.join(B.bd, "gateB", f"{B.name}_power.kicad_pcb"), B.pcb, tail=1)
    B.script("approvals", "rules", B.pcb, "--codes-from-design", tail=2)
    _chip_spokes(B)
    _pour_necks(B)
    rep = os.path.join(B.bd, "route", "drc_routed.json")
    B.cli("DRC", "pcb", "drc", "--format", "json", "--severity-all", "-o", rep, B.pcb, fatal=False)
    j, err, _, _, _ = drc_counts(rep)
    B.say(f"  DRC errors: {dict(err)}  unconnected: {len(j['unconnected_items'])}")
    B.script("power_gate", B.pcb, env={"POWER_GATE_OUT": os.path.join(B.bd, "route")}, tail=3, fatal=False)
    if "ve_region" in _record_checks(B):
        B.script("ve_region_check", B.pcb, kicad=True, env={"VE_REGION_OUT": os.path.join(B.bd, "route")}, tail=2, fatal=False)
    B.script("keepout_check", B.pcb, kicad=True, env={"KEEPOUT_OUT": os.path.join(B.bd, "route")}, tail=2, fatal=False)
    if err:
        B.say("route: DRC errors on the routed board")
        raise StageFail(1)
    n = len(j["unconnected_items"])
    B.done(f"route done: {n} connection(s) open" + (" (the finish stage lists them in HAND_FINISH.md)" if n else ""))


def route_planes(B):
    """run_route.sh (cs_core). ROUTE_FROM=<a label of the steps after Freerouting> re-runs from that step on the routed
    board as it stands (no fresh copy of gate B, no Freerouting): cs_probe 184 x 86 route 2's finish was re-run with the
    inner layers allowed, so the steps after it had to follow."""
    s, r = B.skip, os.path.join(B.bd, "route")
    start = os.environ.get("ROUTE_FROM")
    if start:
        B.head(f"resume from {start} on the routed board (ROUTE_FROM)")
        B.script("approvals", "check-b", tail=1)
        _route_tail(B, start)
        return
    _route_start(B)
    B.head("bottom-side stubs, the owner's hand routes, sense nets")
    B.script("fast_stubs", kicad=True, tail=1)
    B.script("hand_routes", "apply", kicad=True, tail=3)
    B.script("route_sense", kicad=True, env=B.step_env("route_sense"), tail=12)
    # board.py ROUTE_ESCAPE_REFS: the A* joins those parts' short local links before Freerouting, each from a lead out of
    # its fine-pitch pin (route_finish escape mode; cs_probe 184 x 86 route 1 left 25 of 49 open signals at U8, U10, U17)
    # Both they and the pin escapes below keep out of placement.ROUTE_KEEPOUTS (ROUTE_KEEPOUTS_ON), as Freerouting and
    # the route tail do (cs_probe route 2026-11-14: the escape step ran PTI_DN round U15's GND pin, through the only
    # way its pad's pour piece had to a GND via, and the piece stayed apart to the end)
    esc = B.cfg.get("ROUTE_ESCAPE_REFS")
    if esc and not s("route_escape"):
        B.head(f"escapes: local links at {', '.join(esc)} by the A*")
        B.script("route_finish", kicad=True, label="route_escape", tail=8,
                 env=dict({"FINISH_REFS": ",".join(esc), "FINISH_MAXLEN": "12", "ROUTE_KEEPOUTS_ON": "1"},
                          **B.step_env("route_escape")))
    # board.py PIN_ESCAPE (default: board.FANOUT_AT_PLACEMENT): a via for each fine-pitch pin still to route that has
    # none, gate A's fan-out skipped or gate B took (engine pin_escape.py; cs_probe route preview 2026-11-05: the last
    # five open joins were all at such pins, walled in on L1 with the inner layers beside them empty)
    if _pin_escape_on(B) and not s("pin_escape"):
        B.head("pin escapes: a via for each fine-pitch pin still to route that has none")
        B.script("pin_escape", kicad=True, env=dict({"ROUTE_KEEPOUTS_ON": "1"}, **B.step_env("pin_escape")), tail=12)
    shutil.copyfile(B.pcb, os.path.join(r, f"{B.name}_prerouted.kicad_pcb"))
    B.head("Freerouting: signals first, then the plane nets")
    fr = dict({"FR_FIX_H2H": "1"}, **B.step_env("route_fr"))
    B.fr("signals_first", "route_fr_signals_first", env=fr, tail=3)
    B.fr("barrier", "route_fr_barrier", env=fr, tail=3)       # the cross class (cs_probe's MeterHV), if any
    sig = os.path.join(r, f"{B.name}_signals.kicad_pcb")
    shutil.copyfile(B.pcb, sig)
    rc, _ = B.fr("planes", "route_fr_planes", env=fr, tail=3, fatal=False)
    if rc:
        shutil.copyfile(sig, B.pcb)
    rep = os.path.join(r, "drc_planes.json")
    B.cli("planes DRC", "pcb", "drc", "--format", "json", "--severity-error", "-o", rep, B.pcb, fatal=False)
    n = sum(1 for v in json.load(open(rep, encoding="utf-8"))["violations"] if v["severity"] == "error") if os.path.exists(rep) else 999
    B.say(f"  planes pass DRC errors: {n}")
    if n > 100:
        B.say("  planes pass rejected: back to the signal board")
        shutil.copyfile(sig, B.pcb)
    _route_tail(B, None)


def _route_tail(B, start):
    s = B.skip
    B.head("power fan-out, patches, joins, pours, zone clear, A* finish, GND pour, island vias, relief vias, 3D bodies, "
           "CPL fields, report")
    # zone_clear / island_vias (docs/02 sections 23 and 25): routing-stage copper out of other nets' power zones and keep-out
    # boxes before the A* finish, and routing-stage GND vias out of the inner rail islands after the GND pour
    for label, script, sargs in (("power_fanout", "power_fanout", []), ("power_patch", "power_patch", []),
                                 ("power_join", "power_join", []), ("power_pours", "power_pours", []),
                                 ("zone_clear", "zone_clear", [B.pcb]), ("drc_clear", "drc_clear", [B.pcb]),
                                 ("route_finish", "route_finish", []),
                                 # the routing stage's own copper left unused (pin_escape's vias, the router's stubs) on
                                 # nets that are now joined (dangling.py; a still-open net keeps its copper for the hand
                                 # finish, and the frozen gate B copy's copper stays: canon.py --kept)
                                 ("dangling_route", "dangling", []),
                                 # impedance lines over their via budget (IPC check 6) joined again with dear vias,
                                 # the frozen gate B copper kept (cs_probe 2026-11-06: PTI_DN had 6, budget 4)
                                 ("zline_vias", "zline_vias", [B.pcb]), ("gnd_pour", "gnd_pour", []),
                                 # pour-first: gate B drew the GND pours, so gnd_pour only refills them; gnd_repair
                                 # joins the pieces the routing cut apart and lays the stitching grid once no other
                                 # link is open (GND_STITCH=auto; cs_probe 2026-11-06: 11 GND pieces left untied).
                                 # A join via goes through a rail island only when its piece has no spot clear of one,
                                 # listed in route/gnd_island_ties.json, which island_vias keeps; a piece with no spot
                                 # at all gets one where routing copper is taken up and joined again (gnd_ripup)
                                 ("gnd_repair", "gnd_repair", []),
                                 ("island_vias", "island_vias", [B.pcb]),
                                 # the router's off-angle rail runs to 0/45/90 (copper style; cs_probe's 3V3, AVDD, VSYS)
                                 # stubs, doubled tracks and needless bends of the routing's own copper (docs/02
                                 # section 73); the approved gate B copper is left exactly as it is (--keep)
                                 ("track_tidy", "track_tidy", [B.pcb, "--refill", "--keep", _gate_b_board(B),
                                                               "--json", os.path.join(B.bd, "route", "track_tidy.json")]),
                                 ("copper_tidy", "copper_tidy", []),
                                 # relief vias beside the vias the routing left over their current: GND's paths solved
                                 # as the power gate solves them (cs_probe route 8, 2026-11-14: the pour round R74 cut
                                 # up, C74.2's via at 1.56 of 1.00 A); the end checks' power gate stays the record
                                 ("power_vias", "power_vias", [B.pcb]),
                                 ("models3d", "models3d", [B.pcb]),
                                 ("jlc_cpl_apply", "jlc_cpl", ["apply", B.pcb, "--project", B.bd]),
                                 ("route_report", "route_report", []), ("hand_routes_snapshot", "hand_routes", ["snapshot"])):
        if start and label != start:
            continue
        start = None
        if not s(label) and (label != "gnd_repair" or pour_first(B)):
            # pour-first: the routed signals leave GND to the pour and gate B's vias (no GND fan-out, no GND in the
            # planes pass: route_fr reads board.GND_POUR_FIRST)
            e = {"GND_FANOUT": "none"} if label == "power_fanout" and pour_first(B) else {}
            # placement.ROUTE_KEEPOUTS bind these steps as well as Freerouting (power_patch.keepouts)
            e["ROUTE_KEEPOUTS_ON"] = "1"
            if label == "copper_tidy":
                e["COPPER_TIDY_OUT"] = "route"     # the frozen gate B package keeps its own gateB/copper_tidy.json
            if label == "dangling_route":
                # route/dangling.json; gate B's record and power_links.json stay as frozen. A leftover is a report here
                e.update(DANGLING_OUT=os.path.join(B.bd, "route"), DANGLING_FANOUT="1")
            # power_vias solves with numpy (system python, as power_gate) and places with KiCad's python itself
            B.script(script, *sargs, kicad=label != "power_vias", env=dict(e, **B.step_env(label)), label=label,
                     tail=2, show=r"^power vias: (round|.* relief via )" if label == "power_vias" else None,
                     fatal=label not in ("dangling_route", "zline_vias", "power_vias"))
    _route_end(B, "planes")


def route_routed(B):
    """run_route_io.sh (cs_io)."""
    s = B.skip
    _route_start(B)
    B.head("the owner's hand routes, sense / USB lines by the A*, signals by Freerouting, the A* finish, GND repair")
    if not s("hand_routes_apply"):
        B.script("hand_routes", "apply", kicad=True, tail=3)
    # the A* finish runs inside each Freerouting trial, so trials are scored by what the finish leaves (route_trials,
    # FR_TRIAL_FINISH; cs_ptz: the trial with the fewest Freerouting opens was not the one that finished best)
    fin = dict({"FINISH_PAD": "8"}, **B.step_env("route_finish"))
    in_trials = not s("route_finish") and not s("route_fr_host")
    for label, script, sargs, env in (
            ("route_sense", "route_sense", [], {}),
            ("route_fr_host", "fr", ["host"], {"FR_THREADS": "1", "FR_FIX_H2H": "1"}),
            ("route_finish", "route_finish", [], fin),
            ("gnd_repair", "gnd_repair", [], {})):
        if s(label) or (label == "route_finish" and in_trials):
            continue
        if script == "fr":
            e = dict(env, **B.step_env(label))
            if in_trials:
                e.update(fin, FR_TRIAL_FINISH="route_finish")
            B.fr(sargs[0], label, env=e, tail=3)
        else:
            B.script(script, *sargs, kicad=True, env=dict(env, **B.step_env(label)), label=label, tail=3)
    if not s("hand_routes_snapshot"):
        B.script("hand_routes", "snapshot", kicad=True, tail=1)
    _route_end(B, "routed")


def route(B, args):
    recipe = B.cfg.get("ROUTE_RECIPE", B.cfg.get("GATE_B_RECIPE", "routed"))
    B.say(f"{B.name}: routing, recipe '{recipe}'")
    {"planes": route_planes, "routed": route_routed}[recipe](B)


def pour_first(B):
    """board.py GND_POUR_FIRST: GND joins by pad role at gate B and routing never wires GND (gnd_roles.py)."""
    return bool(B.cfg.get("GND_POUR_FIRST", False))


# ================================================================================================================ tidy
def _gate_b_board(B):
    return os.path.join(B.bd, "gateB", f"{B.name}_power.kicad_pcb")


def tidy(B, args):
    """The GND clean-up (pour-first step 6; every board, after hand finishing, stitching and the final pour)."""
    out = os.path.join(B.bd, "route")
    os.makedirs(out, exist_ok=True)
    B.head("GND tidy: tracks the pour bridges, vias no rule keeps; each removal proven by DRC and the power gate")
    B.script("gnd_tidy", "apply", B.pcb, os.path.join(out, "gnd_tidy.json"), kicad=True, tail=4)
    B.head("track tidy: stubs, doubled tracks and needless bends of the routed copper (approved gate B copper kept)")
    B.script("track_tidy", B.pcb, "--refill", "--keep", _gate_b_board(B), "--json", os.path.join(out, "track_tidy.json"),
             kicad=True, show=r"^track tidy|FAIL|proven on the board")
    _pour_necks(B)                  # the tidy refills: a neck to copper that joins nothing can come back
    B.done("tidy done: run finish next (route/gnd_tidy.json lists what went and what was put back)")


# ================================================================================================================ finish
def finish(B, args):
    """finish_gates.sh: every gate again on the routed board, route/gates.json, HAND_FINISH.md."""
    out = os.path.join(B.bd, "route")
    os.makedirs(out, exist_ok=True)
    G = {}
    B.head("DRC (full, schematic parity)")
    rep = os.path.join(out, "drc_gates.json")
    B.cli("DRC", "pcb", "drc", "--format", "json", "--severity-all", "--schematic-parity", "-o", rep, B.pcb, fatal=False)
    j, err, _, perr, par = drc_counts(rep)
    pw = collections.Counter(v["type"] for v in par if v["severity"] != "error")
    B.say(f"  DRC errors: {dict(err)}  unconnected: {len(j['unconnected_items'])}  parity errors: {len(perr)}  parity warnings: {dict(pw)}")
    G["drc"] = not err and not j["unconnected_items"] and not perr
    B.head("ERC")
    rep = os.path.join(out, "erc_gates.json")
    B.cli("ERC", "sch", "erc", "--format", "json", "--severity-all", "-o", rep, B.sch, fatal=False)
    v = [x for s in json.load(open(rep, encoding="utf-8"))["sheets"] for x in s["violations"]]
    e = [x for x in v if x["severity"] == "error"]
    B.say(f"  ERC violations: {len(v)}  errors: {len(e)}")
    G["erc"] = not e
    B.head("power gate")
    G["power"] = B.script("power_gate", B.pcb, env={"POWER_GATE_OUT": out}, show=r"^POWER GATE:|FAIL", fatal=False)[0] == 0
    stack = B.cfg.get("LAYER_STACK")
    if stack:
        B.head("layer rules")
        allow = B.cfg.get("LAYER_RULES_ALLOW")
        G["layers"] = B.script("check_layer_rules", B.pcb, "--stack", stack, *(["--allow", B.cfg.path(allow)] if allow else []),
                               "--quiet", tail=2, fatal=False)[0] == 0
    B.head("via-in-pad (with IPC check 1: filled and capped, or no via in a pad under 6 layers)")
    G["vip"] = B.script("via_in_pad", B.pcb, out, kicad=True, tail=2, fatal=False)[0] == 0
    B.head("IPC checks 2, 3 and 6: small-chip thermal balance, paste, impedance lines (docs/11)")
    G["tomb"] = B.script("tombstone", B.pcb, out, kicad=True, tail=2, fatal=False)[0] == 0
    G["paste"] = B.script("paste_check", B.pcb, out, kicad=True, tail=2, fatal=False)[0] == 0
    G["zline"] = B.script("ref_plane", B.pcb, out, kicad=True, tail=2, fatal=False)[0] == 0
    B.head("keep-outs")
    G["keepout"] = B.script("keepout_check", B.pcb, kicad=True, env={"KEEPOUT_OUT": out}, tail=2, fatal=False)[0] == 0
    if "ve_region" in _record_checks(B):
        B.head("VE region")
        G["ve"] = B.script("ve_region_check", B.pcb, kicad=True, env={"VE_REGION_OUT": out}, tail=2, fatal=False)[0] == 0
    B.head("approved gate B copper kept")
    G["kept"] = B.script("canon", "--kept", os.path.join(B.bd, "gateB", f"{B.name}_power.kicad_pcb"), B.pcb,
                         tail=1, fatal=False)[0] == 0
    B.head("copper style (rails)")
    try:
        copper_style(B, os.path.join(out, "copper_style.json"))
        G["style"] = json.load(open(os.path.join(out, "copper_style.json"), encoding="utf-8")).get("result") == "PASS" or \
            not dict(dict(enforce=True), **(B.cfg.get("COPPER_STYLE") or {}))["enforce"]
    except StageFail:
        G["style"] = False
    B.head("copper style (every track: H, V or 45 degrees, no staircases)")
    G["tidy"] = copper_style_all(B, os.path.join(out, "copper_style_all.json"))
    B.head("track tidy (no stub, overshoot or doubled track left in the routed copper; docs/02 section 73)")
    G["tracks"] = B.script("track_tidy", B.pcb, "--check", "--keep", _gate_b_board(B), "--json",
                           os.path.join(out, "track_tidy_check.json"), kicad=True, show=r"^track tidy|FAIL", fatal=False)[0] == 0
    esc = sorted(glob.glob(os.path.join(B.bd, "gateA", "escape*.json")))
    if esc:
        G["escape"] = True
    fills = B.cfg.get("INNER_GND_FILL") or ()
    if fills:
        # gnd_repair pours these (and the stitching grid) only once no link is open, so a board whose last links were
        # closed by hand after the route stage can reach here without them (docs/02 section 90)
        B.head("inner GND fill (board.py INNER_GND_FILL; gnd_repair pours it once every link is closed)")
        t = open(B.pcb, encoding="utf-8").read()
        gone = [l for l in fills if f'"{l.split(".")[0]}_GND_fill"' not in t]
        B.say("  inner GND fill: " + (f"FAIL (no fill on {', '.join(gone)}: run 'pcb.py <board> run --kicad gnd_repair', "
                                      "then tidy and finish)" if gone else f"PASS ({', '.join(fills)})"))
        G["fill"] = not gone
    B.head("copper under IC bodies (a report: bodies.py)")
    B.script("bodies", B.pcb, os.path.join(out, "under_body.txt"), kicad=True, tail=1, fatal=False)
    label = {"drc": "DRC (0 errors, 0 unconnected, 0 schematic parity errors)", "erc": "schematic ERC (0 errors)",
             "power": "power gate (every path; trace heating, IPC check 5)", "layers": "layer rules (check_layer_rules.py)",
             "vip": "via-in-pad (via_in_pad.py; IPC-4761)",
             "tomb": "small-chip thermal balance (tombstone.py; IPC-7351)",
             "paste": "stencil and exposed-pad paste (paste_check.py; IPC-7525, IPC-7093)",
             "zline": "impedance lines: width, reference plane, vias (ref_plane.py; IPC-2141A)", "keepout": "keep-outs and screw heads (keepout_check.py)",
             "ve": "VE region (ve_region_check.py)", "kept": "approved gate B copper kept (canon.py --kept)",
             "style": "copper style (copper_style.py)", "escape": "escape check (gate A record)",
             "tidy": "every track H/V/45 (copper_style.py --layers all --nets .)",
             "fill": "inner GND fill and stitching poured (board.py INNER_GND_FILL)",
             "tracks": "no stub, overshoot or doubled track in the routed copper (track_tidy.py --check)"}
    gates = {label[k]: bool(v) for k, v in G.items()}
    # the design files the gates ran on; the Gerber zip is not made yet (the fab stage makes it from this board and adds
    # its hash to fab/gates.json), and a zip already in fab/jlc is the last package's, which the fab stage deletes
    files = {f: sha(os.path.join(B.bd, f)) for f in (f"{B.name}.kicad_pcb", f"{B.name}.kicad_sch", f"{B.name}.kicad_pro",
                                                       f"{B.name}.kicad_dru", *sch_pages(B))}
    pend = os.path.join(out, "PENDING.txt")
    rec = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "board": B.name, "all_pass": all(gates.values()), "gates": gates,
           "gate_a_approval": frozen_hash(B, "A"), "gate_b_approval": frozen_hash(B, "B"),
           "pending": open(pend, encoding="utf-8").read().strip() if os.path.exists(pend) else None,
           "escape_record": os.path.basename(esc[0]) if esc else None, "sha256": files,
           "tools": tool_versions.stamp()}      # playbook commit, KiCad, Freerouting, Java: what made this board
    open(os.path.join(out, "gates.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(rec, indent=1) + "\n")
    for k, ok in gates.items():
        B.say(f"  {k:58s} {'PASS' if ok else 'FAIL'}")
    B.head("HAND_FINISH.md (open connections with both ends, nearest parts, a suggested layer)")
    B.script("hand_finish", B.bd, B.name, kicad=True, tail=1, fatal=False)
    fails = [k for k, ok in gates.items() if not ok]
    B.done(f"GATES: {'ALL PASS' if not fails else str(len(fails)) + ' FAIL'} (route/gates.json, board sha256 "
           f"{(files[B.name + '.kicad_pcb'] or '')[:12]})" + (f"; PENDING: {rec['pending']}" if rec["pending"] else ""))
    if fails:
        raise StageFail(1)


# ================================================================================================================ gate R
def gate_r(B, args):
    """The final copper look before any fab file (the owner's pick 2026-11-03): the finished board every finish gate
    passed on, frozen with its rules; the fab stage builds only from it."""
    out = os.path.join(B.bd, "gateR")
    os.makedirs(out, exist_ok=True)
    B.head("frozen final board (finish gates passed on this exact file, gate B approved) and review sheet")
    B.script("ipc_review", "R", B.pcb, kicad=True, tail=1, fatal=False)     # R5 again on the finished copper
    B.script("gates_spfr", "freeze", "R", tail=2)
    B.head("layer PDF, renders, KiCad review zip")
    t = open(B.pcb, encoding="utf-8").read()
    cu = re.findall(r'\(\d+ "((?:F|B|In\d+)\.Cu)" (?:signal|power|mixed)', t)
    B.cli("layer PDF", "pcb", "export", "pdf", "--mode-multipage", "--layers", ",".join(cu + ["F.SilkS", "B.SilkS", "Edge.Cuts"]),
          "--common-layers", "Edge.Cuts", "-o", os.path.join(out, f"{B.name}_layers.pdf"), B.pcb, fatal=False)
    for side in ("top", "bottom"):
        B.cli(f"{side} render", "pcb", "render", "--side", side, "--quality", "high", "-w", "2400", "-h", "1600", "-o",
              os.path.join(out, f"{B.name}_{side}.png"), B.pcb, fatal=False)
    z = final_review_zip(B, out)
    _stop(B, "R", "final copper", [f"KiCad review copy: {os.path.relpath(z)} (attach it to the gate R reply)"])


def final_review_zip(B, out):
    """Gate R's KiCad review copy: the project, every schematic page, the rules, the board's own libraries and 3D
    models. Left out: <name>.kicad_prl (one PC's window settings) and the EasyEDA footprint cache (jlc_cpl's working
    files, not part of the board; files fetched before 2026-11-27 carry the fetching machine's temp path)."""
    import zipfile
    cache = os.path.normpath(os.path.join(f"{B.name}.3dshapes", "easyeda_fp"))
    pages = []
    if os.path.exists(os.path.join(B.bd, "sch_pages.json")):                 # a paged schematic's sheets
        pages = json.load(open(os.path.join(B.bd, "sch_pages.json"), encoding="utf-8"))["pages"]
    z = os.path.join(out, f"{B.name}_final_review.zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(os.listdir(B.bd)):
            p = os.path.join(B.bd, f)
            if os.path.isfile(p) and f != f"{B.name}.kicad_prl" and (
                    f.startswith(B.name + ".kicad_") or f in ("fp-lib-table", "sym-lib-table") or f in pages):
                zf.write(p, f"{B.name}/{f}")
        for d in (f"{B.name}.pretty", f"{B.name}.3dshapes"):
            for root, dirs, files in os.walk(os.path.join(B.bd, d)):
                dirs[:] = sorted(x for x in dirs if os.path.relpath(os.path.join(root, x), B.bd) != cache)
                for f in sorted(files):
                    zf.write(os.path.join(root, f), os.path.join(B.name, os.path.relpath(os.path.join(root, f), B.bd)))
    return z


# ================================================================================================================ part numbers
def part_numbers(B, args):
    """Order-code merges on an approved or routed board (the owner's card 2026-10-19 20:41Z "At fab time": a part number that
    keeps the footprint and pins re-opens no gate). design.py already carries the new codes: regenerate the schematic,
    check it, write the board's fields (part_numbers.py refuses any change beyond Value, MPN and LCSC) and the BOM the
    fab stage's shopping list reads, and the JLC rotation fields (they follow the LCSC number), then the fab stage's CPL
    check, so a new code with no jlc_cpl TABLE row stops here and not after tidy and finish. Net classes are only
    checked, never rewritten, so the approved rules stay. The route stage rebuilds the board from the approved gate B
    copy, which carries the old codes: run this stage again after every route."""
    B.head("design lint, schematic, ERC, netlist check")
    B.script("design", tail=1)
    gen_schematic(B)
    netlist(B)
    erc = os.path.join(B.bd, "erc.json")
    B.cli("erc", "sch", "erc", "--format", "json", "--severity-all", "-o", erc, B.sch)
    v = [x for s in json.load(open(erc, encoding="utf-8"))["sheets"] for x in s["violations"]]
    B.say(f"  ERC violations: {len(v)}")
    if any(x["severity"] == "error" for x in v):
        raise StageFail(1)
    B.script("check_netlist", tail=1)
    B.script("netclasses", "check", tail=1)
    B.head("passives (cached picks kept; a passive design.py now names drops out of passives.json)")
    B.script("passives", show=r"^passives:")
    B.script("value_codes", show=r"FAIL|NOT CHECKED|^value codes|fix:")
    B.head("board fields: Value, MPN, LCSC from design.py (nothing else may change)")
    B.script("part_numbers", B.pcb, "--apply", kicad=True, tail=40)
    B.head("JLC rotation fields for the new codes (EasyEDA pads per LCSC number)")
    B.script("jlc_cpl", "fetch", B.pcb, kicad=True, label="jlc_cpl_fetch", fatal=False)
    B.script("jlc_cpl", "apply", B.pcb, "--project", B.bd, kicad=True, label="jlc_cpl_apply", tail=2)
    # the fab stage's CPL check, now: a new code with no TABLE row would stop the package only after tidy and finish
    cpl = os.path.join(B.bd, "gateA", "jlc_cpl_check.csv")
    cpl_bad = B.script("jlc_cpl", "check", B.pcb, "--csv", cpl, kicad=True, label="jlc_cpl_check", tail=8,
                       fatal=False)[0] != 0
    B.head("BOM (gateA/BOM_<name>.csv: the shopping list reads it) and the live stock gate on the new codes")
    B.script("make_bom", tail=1)
    B.script("stock_check", show=r"FAIL|^stock gate", fatal=False)            # dated gateA/STOCK_CHECK.csv
    B.script("make_bom", tail=1, label="make_bom_stock")                       # the BOM carries the new stock figures
    sys.path.insert(0, ENGINE)
    import fab_shopping                                                        # consigned parts never come from fab stock
    own = set(fab_shopping.refs_of(B.cfg.get("FAB_CONSIGNED", [])))
    sc = os.path.join(B.bd, "gateA", "STOCK_CHECK.csv")
    low = [r["References"] for r in csv.DictReader(open(sc, encoding="utf-8")) if r["Result"] != "OK"
           and not set(r["References"].split()) <= own] if os.path.exists(sc) else []
    B.done("part numbers written; run finish again before fab" + (f"; the stock gate FAILS on {', '.join(low)} "
           "(gateA/STOCK_CHECK.csv): pick a second source before fab" if low else ""))
    if cpl_bad:
        B.say(f"{B.name}: the CPL check FAILS ({os.path.relpath(cpl)}): fit each new LCSC number it names into "
              "jlc_cpl's TABLE (engine/jlc_cpl.py fit <board> --only <LCSC>[,<LCSC>] --write, from the playbook, "
              "then commit it; a polarised part whose pin names cannot be compared needs a HAND row), then run "
              "part-numbers again")
        raise StageFail(1)


# ================================================================================================================ fab
def _has_arrival(B):
    return os.path.exists(os.path.join(ENGINE, "arrival.py")) or B.has("arrival")


def _arrival_cfg(B, fab_bom=None):
    """The config the arrival pack (engine/arrival.py, docs/10) runs from: the board's inspect.json when there is one,
    the fab's assembly BOM (the order check needs one: fab_bom, else inspect.json's, else fab/jlc/bom.csv), and
    board.py FAB_HAND_FIT as parts the fab does not fit, unless inspect.json lists them under fit_before_power."""
    from fab_shopping import refs_of
    src = os.path.join(B.bd, "inspect.json")
    cfg = json.load(open(src, encoding="utf-8")) if os.path.exists(src) else {}
    cfg.setdefault("board", B.name)
    cfg.setdefault("rev", B.cfg.rev)
    default_bom = os.path.join(B.bd, "fab", "jlc", "bom.csv")
    if fab_bom:
        cfg["fab_bom"] = os.path.relpath(fab_bom, B.bd).replace(os.sep, "/")
    elif not cfg.get("fab_bom") and os.path.exists(default_bom):
        cfg["fab_bom"] = "fab/jlc/bom.csv"
    nf = cfg.get("not_fitted", {})
    nf = dict(nf) if isinstance(nf, dict) else {str(r): "inspect.json" for r in nf}
    for ref, why in refs_of(B.cfg.get("FAB_HAND_FIT", {})).items():
        if ref not in cfg.get("fit_before_power", {}):
            nf.setdefault(ref, why or "board.py FAB_HAND_FIT: the owner fits it")
    cfg["not_fitted"] = nf
    return cfg, os.path.exists(src)


def _arrival_run(B, out, fab_bom=None, render=True):
    """Write <out>/inspect_used.json (what the pack judged against) and build the pack into <out>. Returns
    (exit code, orphan lines): arrival.py exits 1 on any STOP problem, an orphan among them."""
    os.makedirs(out, exist_ok=True)
    cfg, own = _arrival_cfg(B, fab_bom)
    used = os.path.join(out, "inspect_used.json")
    json.dump(cfg, open(used, "w", encoding="utf-8", newline="\n"), indent=1)
    if not own:
        B.say("  no inspect.json in the board folder: GND as ground, board.py FAB_HAND_FIT as the owner's fit list, no "
              "power steps (docs/10 section 1 has the format)")
    if not cfg.get("fab_bom"):
        B.say("  no fab BOM yet (fab/jlc/bom.csv or inspect.json fab_bom): the orphan check cannot run")
    rc, txt = B.script("arrival", B.bd, "--pcb", B.pcb, "--config", used, "--out", out, *([] if render else ["--no-render"]),
                       kicad=True, tail=1, show=r"^PROBLEM", fatal=False)
    return rc, [ln for ln in txt.splitlines() if ln.startswith("PROBLEM")]


def arrival(B, args):
    """The arrival pack (docs/10): what the owner checks on a board from the fab before fitting a part or powering it.
    `arrival` writes <board>/arrival/ from the routed board, inspect.json and the fab BOM; `arrival score
    <readings.txt>` scores the owner's meter readings against it. The fab stage runs the same pack as its order check."""
    if not _has_arrival(B):
        B.say("  engine/arrival.py is not on this playbook yet (docs/10-arrival-inspection.md brings it)")
        raise StageFail(1)
    out = os.path.join(B.bd, "arrival")
    if args and args[0] == "score":
        if len(args) < 2 or not os.path.exists(args[1]):
            B.say("  usage: pcb.py <board> arrival score <readings.txt> (one `<check> <value>` per line; docs/10)")
            raise StageFail(1)
        B.head(f"score {args[1]} against {os.path.relpath(out)}")
        rc, txt = B.script("arrival", B.bd, "score", os.path.abspath(args[1]), "--out", out, tail=60, fatal=False)
        sheet = re.findall(r"^score sheet: (.+)$", txt, re.M)
        if sheet:                                          # the scored sheet becomes a test in HW_TESTS.json
            B.script("hw_tests", "score", B.bd, sheet[-1].strip(), tail=6, fatal=False, label="hardware test record")
        if rc:
            B.say(f"{B.name}: arrival readings NOT all PASS: stop before fitting or powering (docs/10 section 2)")
            raise StageFail(1)
        B.done("arrival readings: all PASS")
        return
    B.head("arrival pack: probe and visual maps, numbered checks with pass ranges (engine/arrival.py)")
    rc, problems = _arrival_run(B, out, render="--no-render" not in args)
    if rc:
        B.say(f"{B.name}: arrival pack written to {os.path.relpath(out)} with {len(problems)} STOP problem(s): fix "
              "inspect.json, the BOM or the board first")
        raise StageFail(1)
    _hw_report(B)
    B.done(f"arrival pack: {os.path.relpath(out)}/ARRIVAL_{B.name}.md")


def _hw_report(B):
    """The board's hardware test report (engine/hw_tests.py), kept current by every stage that changes what it says."""
    B.script("hw_tests", "report", B.bd, tail=3, fatal=False, label="hardware test report")


def test_report(bd, args):
    """The hardware test report and its record (engine/hw_tests.py; the owner's rule 2026-12-03: every repository with
    boards keeps a folder `Hardware Test Reports`, one report per board with every hardware test, its result and a date).
    Plain files only, so it runs without KiCad: on the bench PC, in the cloud, anywhere the repository is."""
    if not os.path.isdir(bd):
        raise SystemExit(f"no board folder {bd}")
    sub = args[0] if args and args[0] in ("add", "state", "score") else "report"
    rest = list(args[1:] if sub != "report" else args)
    for i, x in enumerate(rest[:-1]):                      # a test program's output, given from the caller's folder
        if x == "--log" and os.path.exists(rest[i + 1]):
            rest[i + 1] = os.path.abspath(rest[i + 1])
    if sub == "score" and rest and os.path.exists(rest[0]):
        rest[0] = os.path.abspath(rest[0])
    return subprocess.run([sys.executable, "-u", os.path.join(ENGINE, "hw_tests.py"), sub, os.path.abspath(bd),
                           *rest]).returncode


def fab(B, args):
    """make_fab.sh: fab/ for one board. Only the owner orders; this never uploads or orders anything."""
    if has_gate(B, "R"):
        B.head("lock: the board is the one the owner approved at gate R")
        B.script("gates_spfr", "live-r", tail=2)
    F = os.path.join(B.bd, "fab")
    if os.path.isdir(F):
        shutil.rmtree(F)
    os.makedirs(F)
    B.head("final DRC (full, schematic parity)")
    B.cli("DRC", "pcb", "drc", "--format", "json", "--severity-all", "--schematic-parity", "-o", os.path.join(F, "drc_final.json"), B.pcb, fatal=False)
    B.cli("DRC report", "pcb", "drc", "--format", "report", "--severity-all", "--schematic-parity", "-o", os.path.join(F, "drc_final.rpt"), B.pcb, fatal=False)
    j, err, warn, perr, par = drc_counts(os.path.join(F, "drc_final.json"))
    B.say(f"  DRC errors: {dict(err)}  warnings: {dict(warn)}  unconnected: {len(j['unconnected_items'])}  schematic parity: {len(par)}")
    bad = []                    # what keeps the package from being ready to order (the stage then exits 1)
    if err or j["unconnected_items"]:
        bad.append("final DRC")
    B.head("JLC Gerbers, drill, BOM, CPL (Fabrication Toolkit CLI, automatic translations on)")
    ft = toolpaths.ft_plugin_dir()
    work = os.path.join(F, "_ft")
    os.makedirs(work)
    for ext in ("kicad_pcb", "kicad_pro", "kicad_dru"):
        src = os.path.join(B.bd, f"{B.name}.{ext}")
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(work, f"{B.name}.{ext}"))
    B.run("Fabrication Toolkit", [B.kpy, "-m", os.path.basename(ft) + ".cli", "-p", os.path.join(work, f"{B.name}.kicad_pcb"),
                                  "-t", "-nI", "-nB"], cwd=os.path.dirname(ft), tail=3, fatal=False)
    prod = os.path.join(work, "production")
    if not os.path.isdir(prod):
        B.say("  Fabrication Toolkit wrote no production folder")
        raise StageFail(1)
    shutil.move(prod, os.path.join(F, "jlc"))
    shutil.rmtree(os.path.join(F, "jlc", "backups"), ignore_errors=True)
    shutil.rmtree(work, ignore_errors=True)
    B.say("  " + " ".join(sorted(os.listdir(os.path.join(F, "jlc")))))
    if os.path.exists(os.path.join(F, "jlc", "bom.csv")):
        B.head("BOM: one line per LCSC part number (jlc_bom.py, docs/02 section 59: JLC leaves a split part unselected)")
        B.script("jlc_bom", "merge", os.path.join(F, "jlc", "bom.csv"), tail=1)
        if B.script("jlc_bom", "check", os.path.join(F, "jlc", "bom.csv"), tail=1, fatal=False)[0]:
            bad.append("BOM repeats a part number")
    B.head("CPL against the EasyEDA pads (jlc_cpl.py check)")
    B.script("jlc_cpl", "fetch", B.pcb, kicad=True, label="jlc_cpl_fetch", fatal=False)     # a fresh checkout has no cache
    if B.script("jlc_cpl", "check", B.pcb, "--csv", os.path.join(F, "cpl_check.csv"), kicad=True, tail=3, fatal=False)[0]:
        bad.append("CPL check")
    B.head("3D bodies")
    B.run("3D bodies", [B.kpy, "-u", "-c", (
        "import os, re, sys, pcbnew\nfrom kio import load_board\nb = load_board(sys.argv[1])\n"
        "env = dict(os.environ, KIPRJMOD=os.path.dirname(os.path.abspath(sys.argv[1])))\n"
        "res = lambda p: re.sub(r'\\$\\{(\\w+)\\}', lambda m: env.get(m.group(1), '\\0'), p)\n"
        "parts = [fp for fp in b.GetFootprints() if not (fp.GetAttributes() & (pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_BOARD_ONLY))]\n"
        "miss = [fp.GetReference() for fp in parts if not any(m.m_Show for m in fp.Models())]\n"
        "nofile = [fp.GetReference() for fp in parts if any(m.m_Show for m in fp.Models()) and not any("
        "os.path.exists(res(m.m_Filename)) for m in fp.Models() if m.m_Show)]\n"
        "print(f'3D bodies: {len(miss)} assembled part(s) without a model' + (f': {miss[:40]}' if miss else '') + "
        "f'; {len(nofile)} whose model file is not on this machine (the STEP leaves them out)' + "
        "(f': {nofile[:40]}' if nofile else ''))"), B.pcb], tail=1, fatal=False)
    B.head("STEP, PDFs, renders, interactive BOM")
    B.cli("STEP", "pcb", "export", "step", "--force", "--no-dnp", "--subst-models", "-o", os.path.join(F, f"{B.name}.step"), B.pcb, fatal=False)
    B.cli("schematic PDF", "sch", "export", "pdf", "-o", os.path.join(F, f"{B.name}_schematic.pdf"), B.sch, fatal=False)
    t = open(B.pcb, encoding="utf-8").read()
    cu = re.findall(r'\(\d+ "((?:F|B|In\d+)\.Cu)" (?:signal|power|mixed)', t)
    B.cli("layer PDF", "pcb", "export", "pdf", "--mode-multipage", "--layers", ",".join(cu + ["F.SilkS", "B.SilkS", "F.Mask", "B.Mask", "Edge.Cuts"]),
          "--common-layers", "Edge.Cuts", "-o", os.path.join(F, f"{B.name}_layers.pdf"), B.pcb, fatal=False)
    for side in ("top", "bottom"):
        B.cli(f"{side} render", "pcb", "render", "--side", side, "--quality", "high", "-w", "2400", "-h", "1600", "-o",
              os.path.join(F, f"{B.name}_{side}.png"), B.pcb, fatal=False)
    ibom = os.path.join(os.path.dirname(ft), "org_openscopeproject_InteractiveHtmlBom", "generate_interactive_bom.py")
    if os.path.exists(ibom):
        B.run("iBOM", [B.kpy, ibom, "--no-browser", "--dest-dir", F, "--name-format", f"{B.name}_ibom", "--include-tracks",
                       "--include-nets", "--highlight-pin1", "all", "--extra-fields", "MPN,LCSC", B.pcb],
              env={"INTERACTIVE_HTML_BOM_NO_DISPLAY": "1"}, tail=1, fatal=False)
    else:
        B.say(f"  iBOM: not installed beside the Fabrication Toolkit ({ibom})")
    B.head("finish gates record, README, hashes")
    g = os.path.join(B.bd, "route", "gates.json")
    if os.path.exists(g):
        jg = json.load(open(g, encoding="utf-8"))
        B.say("  gates: " + ("ALL PASS" if jg["all_pass"] else "FAIL " + str([k for k, v in jg["gates"].items() if not v])))
        if not jg["all_pass"]:
            bad.append("finish gates")
        # the package is ordered as the gates checked it: built from the very board file they passed on, and the record
        # it carries names the Gerber zip made from that file here (never a zip from an earlier package)
        rec, problem = fab_readme.package_record(jg, B.name, sha(B.pcb), {os.path.basename(z): sha(z) for z in
                                                                           glob.glob(os.path.join(F, "jlc", "*.zip"))})
        if problem:
            B.say("  " + problem)
            bad.append("board changed after the finish gates")
        open(os.path.join(F, "gates.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(rec, indent=1) + "\n")
    else:
        B.say("  no route/gates.json: run the finish stage first")
        bad.append("no finish gates record")
    B.head("shopping list (the parts the owner buys: consigned, hand-fit, not stocked at the fab)")
    B.script("fab_shopping", B.bd, B.name, tail=2, fatal=False)
    if _has_arrival(B):
        B.head("order check: every fitted part in the fab BOM or the owner's fit list; the arrival pack (docs/10)")
        bom = os.path.join(F, "jlc", "bom.csv")
        if not os.path.exists(bom):
            bad.append("no fab BOM for the order check")
        elif _arrival_run(B, os.path.join(F, "arrival"), fab_bom=bom)[0]:
            bad.append("arrival pack STOP (an orphan part is one the order would leave off)")
    B.head("IPC: paste for the ordered stencil, review items R2, R6 and R7 (docs/11)")
    if B.script("paste_check", B.pcb, F, kicad=True, tail=2, fatal=False)[0]:
        bad.append("paste check")
    B.script("ipc_review", "fab", B.pcb, F, kicad=True, tail=1, fatal=False)
    B.script("fab_readme", B.bd, B.name, tail=1)
    rows = []
    for root, _, files in os.walk(F):
        for f in files:
            if f != "fab_files.sha256":
                p = os.path.join(root, f)
                rows.append(f"{sha(p)}  ./{os.path.relpath(p, F).replace(os.sep, '/')}")
    open(os.path.join(F, "fab_files.sha256"), "w", encoding="utf-8", newline="\n").write("\n".join(sorted(rows, key=lambda r: r[66:])) + "\n")
    zips = sorted(glob.glob(os.path.join(F, "jlc", "*.zip")))
    if not zips:
        bad.append("no Gerber zip")
    else:
        B.head("Gerber zip: every layer in it, each mask with its pad openings (gerber_zip.py, docs/02 section 54)")
        assembled = os.path.exists(os.path.join(F, "jlc", "bom.csv"))
        if B.script("gerber_zip", zips[0], len(cu), *([] if assembled else ["--no-paste"]), tail=4, fatal=False)[0]:
            bad.append("Gerber zip incomplete")
    B.head("hardware test report: the board's report in 'Hardware Test Reports' (engine/hw_tests.py)")
    _hw_report(B)
    if bad:
        B.say(f"{B.name}: fab package written to {os.path.relpath(F)} but NOT ready to order: {', '.join(bad)}")
        raise StageFail(1)
    B.done(f"fab package: {os.path.relpath(F)} ({len(rows)} files; ready for the owner to order)")


# ================================================================================================================ status
def tests(B, args):
    """Every engine test_*.py and the board's own scripts/test_*.py (a board test of the same name replaces the engine's),
    run through engine/run.py under KiCad's python with the board's environment: test_netnames imports every script,
    and the scripts need PCB_PROJECT, the board's design and placement modules and pcbnew."""
    names = sorted({os.path.splitext(os.path.basename(f))[0] for d in (ENGINE, B.cfg.scripts)
                    for f in glob.glob(os.path.join(d, "test_*.py"))})
    if args:
        names = [n for n in names if n in args]
    else:                       # board.py TEST_SKIP: slow tests run only when named (pcb.py <board> test <name>)
        skip = [n for n in names if n in set(B.cfg.get("TEST_SKIP", ()))]
        names = [n for n in names if n not in skip]
        if skip:
            B.say(f"  skipped (board.py TEST_SKIP; name them to run): {', '.join(skip)}")
    bad, oks = [], 0
    for n in names:
        rc, out = B.script(n, kicad=True, fatal=False, label=n)
        ok = sum(1 for ln in out.splitlines() if re.match(r"\s*ok\b", ln))
        fails = [ln.strip() for ln in out.splitlines() if re.match(r"\s*(FAIL|not ok|Traceback)", ln)]
        oks += ok
        where = "board" if os.path.exists(os.path.join(B.cfg.scripts, n + ".py")) else "engine"
        B.say(f"  {n} ({where}): {'PASS' if rc == 0 else f'FAIL (exit {rc})'}, {ok} check(s) ok")
        for ln in fails[:5]:
            B.say(f"    {ln[:200]}")
        if rc:
            bad.append(n)
    B.say(f"tests: {len(names) - len(bad)}/{len(names)} file(s) pass, {oks} check(s) ok" + (f"; failing: {bad}" if bad else ""))
    if bad:
        raise StageFail(1)
    B.done("tests PASS")


def gate_states(B):
    """[(gate, frozen hash or None, state, last approval or None)] for the gates this board holds, in order. state:
    'approved', 'differs' (a frozen copy that is not the approved one), 'waiting' (frozen, no approval), 'not built'."""
    appr = os.path.join(B.bd, "APPROVALS.json")
    entries = json.load(open(appr, encoding="utf-8")).get("approvals", []) if os.path.exists(appr) else []
    out = []
    for kind in ("S", "P", "F", "A", "B", "R"):
        if not has_gate(B, kind) and kind not in "AB":
            continue
        fh = frozen_hash(B, kind) if kind in "AB" else _spfr_hash(B, kind)
        ok = [e for e in entries if str(e.get("gate")) == kind and e.get("status") == "approved" and e.get("board") == B.name]
        last = ok[-1] if ok else None
        state = ("approved" if last and last.get("approval_sha256") == fh else
                 "differs" if last and fh else "waiting" if fh else "not built")
        out.append((kind, fh, state, last))
    return out


STATE_WORDS = {"approved": "approved", "differs": "frozen copy differs from the approval",
               "waiting": "waiting for the owner", "not built": "not built"}


def status(B, args):
    B.say(f"board {B.name} ({B.cfg.outline or 'outline not set'}, rev {B.cfg.rev}) in {os.path.relpath(B.bd)}")
    scope = os.path.join(B.bd, f"SCOPE_{B.name}.md")
    B.say(f"  scope: {'present' if os.path.exists(scope) else 'missing'}")
    B.say(f"  gates held: {str(B.cfg.get('GATES', 'AB')).upper()} (board.py GATES)")
    for kind, fh, state, last in gate_states(B):
        B.say(f"  gate {kind}: frozen {fh[:12] if fh else '-'}; {STATE_WORDS[state]}" + (f" ({last['date']}: \"{last['words'][:60]}\")" if last else ""))
    g = os.path.join(B.bd, "route", "gates.json")
    if os.path.exists(g):
        jg = json.load(open(g, encoding="utf-8"))
        B.say(f"  finish gates: {'ALL PASS' if jg['all_pass'] else 'FAIL'} ({jg['time']})")
    f = os.path.join(B.bd, "fab", "README.md")
    B.say(f"  fab package: {'present' if os.path.exists(f) else 'not built'}")
    hw = os.path.join(B.bd, "HW_TESTS.json")
    n = len(json.load(open(hw, encoding="utf-8")).get("tests", [])) if os.path.exists(hw) else 0
    B.say(f"  hardware tests: {n} recorded ({'HW_TESTS.json' if n else 'none yet'}); report in "
          f"'{os.path.join(B.cfg.root(), 'Hardware Test Reports')}' (test-report)")
    lock = os.path.join(B.bd, ".pcb.lock")
    if os.path.exists(lock):
        B.say(f"  running now: {open(lock).read().strip()}")
    B.say(f"  next step: python pipeline/pcb.py {os.path.relpath(B.bd)} next")


# gate -> (what it freezes, the stage that builds it, the approve stage, the docs/02-index.md stage to read first)
GATE_STEP = {"S": ("the scope", "gate-s", "approve-s", "Scope and process"),
             "P": ("parts and schematic", "gate-p", "approve-p", "Schematic"),
             "F": ("the floorplan", "floorplan", "approve-f", "Placement"),
             "A": ("placement", "gate-a", "approve", "Placement"),
             "B": ("power copper", "gate-b", "approve-b", "Power copper"),
             "R": ("the final copper", "gate-r", "approve-r", "Finish gates and verification")}


def _lessons_for(stage_title):
    """'docs/02 sections 2, 40, 43, 71' for a stage of docs/02-index.md (toolkit/lessons_index.py STAGES)."""
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(PIPE), "toolkit"))
        import lessons_index
        ids = next(ids for title, _, ids in lessons_index.STAGES if title == stage_title)
        return f"docs/02 sections {', '.join(ids)} (docs/02-index.md, \"{stage_title}\")"
    except Exception:
        return f"docs/02-index.md, \"{stage_title}\""


def next_step(B):
    """(kind, lines): the one next action for this board. kind is 'run' (a command the agent runs now), 'owner' (STOP:
    only the owner can move it on) or 'done'."""
    rel, cmd = os.path.relpath(B.bd), f"python pipeline/pcb.py {os.path.relpath(B.bd)}"
    if not os.path.exists(os.path.join(B.bd, f"SCOPE_{B.name}.md")):
        return "run", [f"write SCOPE_{B.name}.md with the owner (docs/06-scope-intake.md), then: {cmd} scope-check",
                       f"read first: {_lessons_for('Scope and process')}"]
    for kind, fh, state, last in gate_states(B):
        what, build, approve, lessons = GATE_STEP[kind]
        if state == "approved":
            continue
        if state == "not built":
            extra = []
            if kind in "PA" and _import_step(B):
                return _import_step(B)
            if kind == "S":
                extra = [f"before it: every must-have in SCOPE_{B.name}.md answered with the owner (docs/06-scope-intake.md)"]
            if kind == "P":
                extra = ["before it: scripts/design.py holds every part, wired by pin name from its datasheet"]
            if kind == "R":
                routed = os.path.exists(os.path.join(B.bd, "route", "drc_routed.json"))
                g = os.path.join(B.bd, "route", "gates.json")
                passed = os.path.exists(g) and json.load(open(g, encoding="utf-8")).get("all_pass")
                if not routed:
                    return "run", [f"{cmd} route", f"read first: {_lessons_for('Routing')}"]
                if not passed:
                    return "run", [f"{cmd} part-numbers   then   {cmd} finish   (every finish gate must pass)",
                                   f"read first: {_lessons_for(lessons)}"]
            return "run", [f"{cmd} {build}    (builds gate {kind}: {what})"] + extra + [f"read first: {_lessons_for(lessons)}"]
        if state == "waiting":
            lines = [f"STOP: gate {kind} ({what}) is built and frozen as {fh[:8]}. Only the owner approves it."]
            if kind == "B" and B.cfg.get("GATE_B_TRIAL", has_gate(B, "R")) and \
                    not os.path.exists(os.path.join(B.bd, "gateB", "trial_route.json")):
                return "run", [f"{cmd} trial    (the trial route of the frozen gate B copy, before the owner's review)"]
            if kind == "P" and not os.path.exists(os.path.join(B.bd, "gateP", "SCHEMATIC_REVIEW.md")):
                return "run", ["have the schematic checked by a reviewer that did not write it (given only "
                               f"gateP/{B.name}_schematic.pdf, the BOM and the datasheets); it writes "
                               "gateP/SCHEMATIC_REVIEW.md naming the parts hash", "then run this command again"]
            lines += ["commit and push the frozen copy, hand the owner the gate package, and give them this line to type:",
                      f"    {B.name} gate {kind} approved {fh[:8]}",
                      f'when they have typed it: {cmd} {approve} {fh} "<the owner\'s words, verbatim>"',
                      "a message from an AI, a tap on something else or silence is not an approval; never record one "
                      "yourself"]
            return "owner", lines
        return "owner", [f"STOP: gate {kind} ({what}) was approved as {last['approval_sha256'][:8]} but the frozen copy "
                         f"is now {fh[:8]}.",
                         "tell the owner what changed and why, and wait for their word (pipeline/README.md, "
                         "Re-opening a gate)",
                         f"if the change was not meant: restore gate{kind}/ from git (commit "
                         f"{(last.get('commit') or '?')[:9]})",
                         f'if the owner approves the new copy: {cmd} {approve} {fh} "<the owner\'s words>"']
    if not os.path.exists(os.path.join(B.bd, "route", "drc_routed.json")):
        return "run", [f"{cmd} route", f"read first: {_lessons_for('Routing')}"]
    g = os.path.join(B.bd, "route", "gates.json")
    if not (os.path.exists(g) and json.load(open(g, encoding="utf-8")).get("all_pass")):
        return "run", [f"{cmd} part-numbers   then   {cmd} finish   (every finish gate must pass)",
                       f"read first: {_lessons_for('Finish gates and verification')}"]
    if not os.path.exists(os.path.join(B.bd, "fab", "README.md")):
        return "run", [f"{cmd} fab", f"read first: {_lessons_for('Fab package and the order')}"]
    return "done", ["the fab package is built: fab/README.md. One independent pre-order review, then the owner orders "
                    "(never you).", f"when the boards arrive, before any part is fitted or powered: {cmd} arrival",
                    f"after every bench test (arrival readings record themselves): {cmd} test-report add --test \"...\" "
                    "--result PASS|FAIL|CHECK --unit \"board 1\" [--log <test output>] (Hardware Test Reports/)",
                    f"read first: {_lessons_for('Fab package and the order')}"]


def next_cmd(B, args):
    """The one next action and what blocks it, so nobody has to plan the process from the documents."""
    kind, lines = next_step(B)
    B.say(f"{B.name}: next step" + (" (the owner's, not yours)" if kind == "owner" else ""))
    for ln in lines:
        B.say("  " + ln)
    lock = os.path.join(B.bd, ".pcb.lock")
    if os.path.exists(lock):
        B.say(f"  a stage is running now ({open(lock).read().strip()}): wait for it")
    B.say("  (this reads the gate records only; it does not know about work in progress in the source files)")


# ================================================================================================================ main
def trace(B, args):
    """The trace sheets and the IC comparisons (trace/), for the owner's highlighter review. A report: it reads the
    schematic as drawn and freezes nothing, so it runs on a board at any stage, approved or not."""
    B.head("trace sheets: every net group lit on the schematic, each major IC against its datasheet")
    B.script("trace_sheets", tail=6)
    B.done(f"trace sheets in {os.path.relpath(os.path.join(B.bd, 'trace', 'TRACE_SHEETS.html'))}: open it in a browser")


def main(argv):
    if len(argv) < 2 or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    bd, stage, rest = argv[0], argv[1], argv[2:]
    if stage == "run":
        B = Board(bd, "run")
        kicad = rest and rest[0] == "--kicad"
        rest = rest[1:] if kicad else rest
        rest = [os.path.abspath(x) if os.path.exists(x) else x for x in rest]   # paths given from the caller's folder
        r = subprocess.run([B.kpy if kicad else B.py, "-u", os.path.join(ENGINE, "run.py"), *rest], cwd=B.cwd, env=B.env)
        return r.returncode
    if stage in ("approve", "approve-b"):
        B = Board(bd, stage)
        with B:
            B.script("approvals", stage, *rest, tail=20)
        return 0
    if stage == "test-report":
        return test_report(bd, rest)
    if stage in ("approve-s", "approve-p", "approve-f", "approve-r"):
        B = Board(bd, stage)
        with B:
            B.script("gates_spfr", "approve", stage[-1].upper(), *rest, tail=20)
        return 0
    stages = {"scope-check": lambda B: scope_check(B), "gate-s": lambda B: gate_s(B, rest),
              "gate-p": lambda B: gate_p(B, rest), "floorplan": lambda B: floorplan(B, rest), "trace": lambda B: trace(B, rest),
              "trial": lambda B: trial(B, rest), "gate-r": lambda B: gate_r(B, rest),
              "link-trial": lambda B: (_link_trial(B), B.done("link-trial done")),
              "gate-a": lambda B: gate_a(B, rest), "gate-b": lambda B: gate_b(B, rest),
              "route": lambda B: route(B, rest), "tidy": lambda B: tidy(B, rest), "finish": lambda B: finish(B, rest),
              "fab": lambda B: fab(B, rest), "arrival": lambda B: arrival(B, rest),
              "part-numbers": lambda B: part_numbers(B, rest),
              "status": lambda B: status(B, rest), "next": lambda B: next_cmd(B, rest), "test": lambda B: tests(B, rest),
              "import": lambda B: import_review(B, rest), "import-apply": lambda B: import_apply(B, rest),
              "capture": lambda B: B.script("hand_routes", "capture", kicad=True, tail=6)}
    if stage not in stages:
        raise SystemExit(f"unknown stage {stage}: {', '.join(list(stages) + ['approve', 'approve-b', 'approve-s', 'approve-p', 'approve-f', 'approve-r', 'run', 'test-report'])}")
    B = Board(bd, stage)
    if stage in ("status", "next"):
        stages[stage](B)
        return 0
    with B:
        try:
            stages[stage](B)
        except StageFail as e:
            B.say(f"{B.name}: {stage} STOPPED ({time.time() - B.t0:.0f} s); log {os.path.relpath(B.logf)}")
            return e.code or 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
