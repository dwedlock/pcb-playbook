#!/usr/bin/env python3
"""hw_tests.py: every hardware test run on a board, and its report in the repository's `Hardware Test Reports` folder.

Every repository that holds boards keeps one folder at its root, `Hardware Test Reports/` (the owner's name for it,
2026-12-03), with one report per board revision, `<board>_rev<X>.md`, and an index, `README.md`. A report lists every
hardware test run on that revision (arrival inspection, power-off resistance, first power, the bring-up test code,
functional and field tests, rework checks), each with its date, the unit it ran on, its result and the file that holds
the details. A board that has not been built gets a report that says so, with what is ready to run when it is.

The source is the board's own record, `HW_TESTS.json` in the board folder (written by `add`, `state` and `score`, or by
hand). The reports are generated: never edit one; record the test and run this again. A report is rewritten only when
something other than its date changed, so running it twice changes nothing.

    python hw_tests.py report <board dir>         that board's reports (the index is left to `repo`)
    python hw_tests.py repo <repo dir> [--branches] [--check]
                        every board in the checkout and the index; --branches adds the boards found only on other
                        fetched branches (`git fetch origin` first), read from git without a checkout; --check writes
                        nothing and exits 1 when a report or the index is missing or out of date
    python hw_tests.py add <board dir> --test "<what was tested>" [--result PASS|FAIL|CHECK|INFO] [--date YYYY-MM-DD]
                        [--rev X] [--unit "board 1"] [--kind arrival|power|code|function|field|rework|other]
                        [--summary "<what it showed>"] [--record <file or URL>] [--log <test output>]
                        [--resolution "<what fixed a FAIL>"]
                        one test; --log counts the PASS / FAIL / WARN lines of a test program's output (and copies it
                        into the board's test_logs/ when it is not in the board folder)
    python hw_tests.py state <board dir> <in design|designed|ordered|built|verified|superseded> [--date] [--rev]
                        [--note "..."]                 the revision's state (ordering and building are the owner's)
    python hw_tests.py score <board dir> <scored arrival sheet .md>
                        one record per board in a sheet `arrival.py score` wrote (pcb.py arrival score runs it)

HW_TESTS.json:
    {"board": "mother_hat",
     "revs": {"B": {"state": "built", "date": "2026-11-06", "note": "5 PCBs, 2 assembled by the fab",
                    "open": ["GNSS PPS with a sky view"], "plan": ["test/hat_selftest.py"]}},
     "tests": [{"date": "2026-11-13", "rev": "B", "unit": "board 1", "kind": "power", "test": "First power, 12 V in",
                "result": "PASS", "summary": "idle 1.8 mA, +5V 5.12 V", "record": "BRINGUP_mother_hat_revB.md",
                "resolution": ""}]}

Results: PASS, FAIL, CHECK (needs a look or a second board to compare), INFO (a measurement with no pass range).
Paths in the record are relative to the board folder; a URL or free text (a folder outside the repository) is kept as
text. Standard library only, any Python 3."""
import argparse
import datetime
import glob
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import types
import urllib.parse

FOLDER = "Hardware Test Reports"
RECORD = "HW_TESTS.json"
RESULTS = ("PASS", "FAIL", "CHECK", "INFO")
STATES = ("in design", "designed", "ordered", "built", "verified", "superseded")
KINDS = ("arrival", "power", "code", "function", "field", "rework", "other")
# folders that are never a board of their own: frozen gate copies, outputs, templates, test fixtures, old one-offs
# (.tmp: a test run's scratch boards; deps: libraries a firmware build fetches)
SKIP_DIRS = re.compile(r"^(\.git|\.github|\.tmp|deps|node_modules|__pycache__|board_template|regression|evals|legacy|"
                       r"reference|gate[SPFABR]|fab|route|arrival|logs|renders|research|review|archive.*|test_logs|"
                       + re.escape(FOLDER) + r")$")
DATE_LINE = re.compile(r"^\| Report date \|.*$", re.M)
INDEX_DATE = re.compile(r"^Report date: .*$", re.M)


# ------------------------------------------------------------------------------------------------------------ git
# Paths here are repository paths and git refs, never net names: posixpath and short_ref, not netnames.bare().
def short_ref(ref):
    """'origin/claude/x' -> 'claude/x': a fetched branch's name without its remote."""
    i = ref.find("/")
    return ref[i + 1:] if i >= 0 else ref


def posix_rel(rel):
    """A folder relative to the repository root, with forward slashes; '' for the root itself."""
    p = posixpath.normpath(rel.replace(os.sep, "/")) if rel else ""
    return "" if p == "." else p


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout if r.returncode == 0 else None


def repo_root(path):
    out = git(path, "rev-parse", "--show-toplevel")
    return os.path.normpath(out.strip()) if out and out.strip() else None


def github_base(root):
    """https://github.com/<owner>/<repo> from the origin remote, or None (links to other branches are then text)."""
    url = (git(root, "remote", "get-url", "origin") or "").strip()
    m = re.search(r"github\.com[:/]+([^/\s]+)/([^/\s]+?)(?:\.git)?/?$", url)
    if not m:
        m = re.search(r"/git/([^/\s]+)/([^/\s]+?)(?:\.git)?/?$", url)      # a local proxy remote: .../git/<owner>/<repo>
    return f"https://github.com/{m.group(1)}/{m.group(2)}" if m else None


# ------------------------------------------------------------------------------------------------- one board, read
class View:
    """A board folder as files: in the checkout (branch None), or on another branch read through git. A checkout folder
    may lean on a branch (`fallback`) for what it does not hold itself: the test record is committed here while the
    design is still on the board's own branch."""

    def __init__(self, root, rel, branch=None, fallback=None):
        self.root, self.rel, self.branch = root, posix_rel(rel), branch
        self.dir = os.path.join(root, self.rel) if self.rel else root
        self._names = None
        self.fb = View(root, rel, fallback) if fallback and not branch else None

    def names(self):
        """Every file path under the board folder, relative to it."""
        if self._names is None:
            if self.branch:
                out = git(self.root, "ls-tree", "-r", "--name-only", self.branch, "--", self.rel or ".") or ""
                cut = len(self.rel) + 1 if self.rel else 0
                self._names = [ln[cut:] for ln in out.splitlines() if ln]
            else:
                self._names = []
                for d, subs, files in os.walk(self.dir):
                    subs[:] = [s for s in subs if s not in (".git", "node_modules", "__pycache__")]
                    for f in files:
                        self._names.append(os.path.relpath(os.path.join(d, f), self.dir).replace(os.sep, "/"))
                if self.fb:
                    self._names += sorted(set(self.fb.names()) - set(self._names))
        return self._names

    def here(self, rel):
        """In the checkout folder itself (not only on the fallback branch)."""
        return not self.branch and os.path.exists(os.path.join(self.dir, rel))

    def exists(self, rel):
        if self.branch:
            return rel in set(self.names())
        return self.here(rel) or bool(self.fb and self.fb.exists(rel))

    def read(self, rel):
        if self.branch:
            return git(self.root, "show", f"{self.branch}:{self.rel + '/' if self.rel else ''}{rel}")
        p = os.path.join(self.dir, rel)
        if os.path.exists(p):
            return open(p, encoding="utf-8").read()
        return self.fb.read(rel) if self.fb else None

    def date(self, rel):
        """The date (YYYY-MM-DD) of the last commit that touched a file, else None."""
        if self.fb and not self.here(rel):
            return self.fb.date(rel)
        path = f"{self.rel}/{rel}" if self.rel else rel
        out = git(self.root, "log", "-1", "--format=%cs", *( [self.branch] if self.branch else []), "--", path)
        return out.strip() or None if out else None

    def link(self, rel, reports_dir, base=None):
        """A markdown link target for a file of this board, from the reports folder."""
        if self.fb and not self.here(rel):
            return self.fb.link(rel, reports_dir, base)
        if self.branch:
            if not base:
                return None
            br = short_ref(self.branch)
            path = f"{self.rel}/{rel}" if self.rel else rel
            return f"{base}/{'tree' if rel.endswith('/') else 'blob'}/{urllib.parse.quote(br)}/{urllib.parse.quote(path)}"
        return urllib.parse.quote(os.path.relpath(os.path.join(self.dir, rel), reports_dir).replace(os.sep, "/"))


def board_py(view):
    """board.py's settings as a module (None when the folder has none)."""
    text = view.read("board.py")
    if text is None:
        return None
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "board.py")
        open(p, "w", encoding="utf-8").write(text)
        m = types.ModuleType("board")
        m.__file__ = os.path.join(view.dir, "board.py")
        try:
            exec(compile(text, p, "exec"), m.__dict__)
        except Exception as e:                                   # a board.py that needs its own folder: name and rev only
            print(f"  {view.rel or '.'}{' on ' + view.branch if view.branch else ''}: board.py did not load ({e}); "
                  "reading NAME and REV only", file=sys.stderr)
            for key in ("NAME", "REV"):
                mm = re.search(rf"^{key}\s*=\s*[\"']([^\"']+)[\"']", text, re.M)
                if mm:
                    setattr(m, key, mm.group(1))
    return m


def load_record(view):
    text = view.read(RECORD)
    if not text:
        return {}
    try:
        return json.loads(text)
    except ValueError as e:
        raise SystemExit(f"{os.path.join(view.rel, RECORD)}: not valid JSON ({e})")


def is_board(view):
    """A board folder: board.py with a real NAME, HW_TESTS.json, or the scope a board starts from (SCOPE_<name>.md)."""
    if view.exists(RECORD):
        return True
    if view.exists("board.py"):
        mm = re.search(r"^NAME\s*=\s*[\"']([^\"']+)[\"']", view.read("board.py") or "", re.M)
        return bool(mm and "__" not in mm.group(1))
    return any(re.fullmatch(r"SCOPE_[^/]+\.md", n) for n in view.names() if "/" not in n)


def board_name(view, mod, rec):
    if mod is not None and getattr(mod, "NAME", None):
        return mod.NAME
    if rec.get("board"):
        return rec["board"]
    top = [n for n in view.names() if "/" not in n]
    pro = [n[:-len(".kicad_pro")] for n in top if n.endswith(".kicad_pro")]
    if len(pro) == 1:
        return pro[0]
    scope = [n[len("SCOPE_"):-3] for n in top if re.fullmatch(r"SCOPE_.+\.md", n)]
    if len(scope) == 1:
        return scope[0]
    return os.path.basename(view.rel) or os.path.basename(view.root)


def board_revs(view, mod, rec):
    """The revisions that get a report: the record's, plus board.py REV. With neither, the newest rev a file name gives
    (DESIGN_NOTES_revB.md; a wishlist names the next one, so it does not count), else A."""
    revs = list((rec.get("revs") or {}).keys())
    for t in rec.get("tests", []):
        if t.get("rev") and t["rev"] not in revs:
            revs.append(t["rev"])
    if mod is not None:
        r = str(getattr(mod, "REV", "A"))
        if r not in revs:
            revs.append(r)
    if not revs:
        found = sorted({m.group(1) for n in view.names() if "/" not in n and "WISHLIST" not in n.upper()
                        for m in [re.search(r"_rev([A-Z])\b", n)] if m})
        revs = [found[-1] if found else "A"]
    return revs


def approvals(view, name):
    text = view.read("APPROVALS.json")
    if not text:
        return []
    try:
        data = json.loads(text)
    except ValueError:
        return []
    items = data.get("approvals", []) if isinstance(data, dict) else data if isinstance(data, list) else []
    return [e for e in items if isinstance(e, dict) and e.get("status", "approved") == "approved"
            and e.get("board", name) == name]


def derived_state(view, name, mod):
    """(state, date, note) from the pipeline's own records, for a revision whose state nobody recorded."""
    if view.exists("fab/README.md"):
        return "designed", view.date("fab/README.md"), "fab package built; no order recorded in HW_TESTS.json"
    ok = approvals(view, name)
    if ok:
        gates = sorted({str(e.get("gate", "?")) for e in ok}, key=lambda g: ("SPFABR".find(g) % 9, g))
        latest = max(str(e.get("date", ""))[:10] for e in ok) or None
        return "in design", latest, f"gate{'s' if len(gates) > 1 else ''} {', '.join(gates)} approved"
    return "in design", None, ""


# ------------------------------------------------------------------------------------------------------ the report
def cell(text):
    return str(text or "").replace("|", "\\|").replace("\n", " ").strip()


def link_or_text(view, target, reports_dir, base):
    """A record's file as a link when it is a file of the board (or a URL), else the text as written."""
    if not target:
        return ""
    if re.match(r"https?://", target):
        u = urllib.parse.urlsplit(target)
        name = posixpath.basename(posixpath.normpath(u.path)) if u.path not in ("", "/") else ""
        label = urllib.parse.unquote(name or u.netloc) + (f"#{u.fragment}" if u.fragment else "")
        return f"[{cell(label)}]({target})"
    rel = target.split("#")[0]
    if view.exists(rel) or (not view.branch and os.path.isdir(os.path.join(view.dir, rel))) or \
            any(n.startswith(posixpath.normpath(rel) + "/") for n in view.names()):
        href = view.link(rel, reports_dir, base)
        if href:
            frag = "#" + target.split("#", 1)[1] if "#" in target else ""
            return f"[{cell(target)}]({href}{frag})"
    return cell(target)


def plan_items(view, mod, rec_rev, name):
    """What is ready to run when boards exist: the arrival pack, bring-up checklists and logs, the per-part tests."""
    out = []
    names = sorted(view.names())
    packs = [n for n in names if re.fullmatch(r"arrival/ARRIVAL_[^/]+\.md", n)] or \
        [n for n in names if re.fullmatch(r"fab/arrival/ARRIVAL_[^/]+\.md", n)]
    out += [("Arrival pack (docs/10: camera, power-off resistance, first power)", n) for n in packs]
    for n in names:
        if "/" not in n and re.fullmatch(r"(BRINGUP|BRING_UP)[^/]*\.md", n, re.I):
            out.append(("Bring-up checklist or log", n))
    code = set()                                           # test code kept in the board folder (two levels at most)
    for n in names:
        d = posixpath.dirname(n)
        parts = d.split("/") if d else []
        for i, p in enumerate(parts[:2]):
            if re.search(r"(?i)(bring.?up|self.?test|_test$|^test$)", p):
                code.add("/".join(parts[:i + 1]) + "/")
                break
    out += [("Bring-up test code", c) for c in sorted(code)]
    for p in (rec_rev.get("plan") or []):
        out.append(("Test code or procedure", p))
    pt = getattr(mod, "PART_TESTS", None) if mod is not None else None
    if pt:
        out.append((f"Per-part tests the test code runs (board.py PART_TESTS): {len(pt)} entries", "board.py"))
    return out


def report_text(view, name, rev, rec, mod, reports_dir, base, today):
    revs = rec.get("revs") or {}
    rr = revs.get(rev) or {}
    current = mod is not None and str(getattr(mod, "REV", "A")) == rev
    if rr.get("state"):
        state, sdate, note = rr["state"], rr.get("date"), rr.get("note", "")
    elif current or len(board_revs(view, mod, rec)) == 1:
        state, sdate, note = derived_state(view, name, mod)
    else:
        state, sdate, note = "in design", None, ""
    tests = [t for t in rec.get("tests", []) if str(t.get("rev", rev)) == rev]
    tests.sort(key=lambda t: t.get("date", ""))                 # the record's own order within a day
    where = f"`{view.rel or '.'}`" + (f" on branch `{short_ref(view.branch)}` (not merged into this branch)"
                                       if view.branch else "")
    if view.fb:
        where += (f"; its design is on branch `{short_ref(view.fb.branch)}` (not merged into this branch), its "
                  "test record here")
    units = []
    for t in tests:
        if t.get("unit", "") not in units:
            units.append(t.get("unit", ""))
    if tests:
        last = tests[-1]
        summary = f"{len(tests)} recorded, the latest on {last.get('date', '?')}"
    elif state in ("ordered", "designed", "in design"):
        summary = "none yet: no board of this revision has been built"
    elif state == "superseded":
        summary = "none: this revision was replaced before boards were built" if not tests else ""
    else:
        summary = "none recorded yet"
    L = [f"# {name} rev {rev}: hardware test report", "",
         "| | |", "|---|---|",
         f"| Report date | {today} |",
         f"| Board state | {cell(state)}" + (f" ({sdate})" if sdate else "") + (f": {cell(note)}" if note else "") + " |",
         f"| Board folder | {where} |",
         f"| Hardware tests | {summary} |", ""]
    if tests:
        L += ["## Latest result per unit", "", "| Unit | Tests | Last test | Last result | Faults found (FAIL) |",
              "|---|---|---|---|---|"]
        for u in units:
            ut = [t for t in tests if t.get("unit", "") == u]
            fails = sum(1 for t in ut if t.get("result") == "FAIL")
            fixed = sum(1 for t in ut if t.get("result") == "FAIL" and t.get("resolution"))
            L.append(f"| {cell(u) or '-'} | {len(ut)} | {ut[-1].get('date', '')} | {ut[-1].get('result', '')} | "
                     f"{fails}" + (f" ({fixed} fixed)" if fails else "") + " |")
        L += ["", "## Every test", "", "| # | Date | Unit | Test | Result | What it showed | Record |",
              "|---|---|---|---|---|---|---|"]
        for i, t in enumerate(tests, 1):
            what = cell(t.get("summary"))
            if t.get("resolution"):
                what += f" **Resolved:** {cell(t['resolution'])}"
            res = t.get("result", "")
            L.append(f"| T{i} | {t.get('date', '')} | {cell(t.get('unit')) or '-'} | {cell(t.get('test'))} | "
                     f"{'**' + res + '**' if res == 'FAIL' else res} | {what} | "
                     f"{link_or_text(view, t.get('record'), reports_dir, base)} |")
        open_fails = [(i, t) for i, t in enumerate(tests, 1) if t.get("result") == "FAIL" and not t.get("resolution")]
        if open_fails:
            L += ["", "## Faults without a recorded fix", ""]
            L += [f"- T{i} ({t.get('date', '')}, {cell(t.get('unit')) or 'all units'}): {cell(t.get('test'))}: "
                  f"{cell(t.get('summary'))}" for i, t in open_fails]
        L.append("")
    else:
        L += ["## Tests", "", "No hardware test is recorded for this revision.", ""]
    if rr.get("open"):
        L += ["## Still to test", ""] + [f"- {cell(x)}" for x in rr["open"]] + [""]
    plan = plan_items(view, mod, rr, name)
    if plan:
        L += ["## Test procedures and code", ""]
        L += [f"- {what}: {link_or_text(view, p, reports_dir, base)}" for what, p in plan] + [""]
    disc = "../DISCLAIMER.md" if os.path.exists(os.path.join(view.root, "DISCLAIMER.md")) else None
    L += ["---", "",
          f"Generated by the PCB playbook's `pipeline/engine/hw_tests.py` from `{RECORD}` and the files in the board "
          "folder. Do not edit this file: record a test with `python pipeline/pcb.py <board dir> test-report add ...` "
          f"(or in `{RECORD}`) and run `test-report` again.", "",
          "These are bench records for the boards that were built and tested. They are not a certification of the "
          "design or of any other build, and they do not replace a qualified engineer's review or the rules where the "
          "board is used" + (f" ([DISCLAIMER.md]({disc}))." if disc else ".")]
    return "\n".join(L) + "\n", dict(board=name, rev=rev, state=state, sdate=sdate, tests=len(tests),
                                     last=tests[-1] if tests else None, where=where,
                                     fails=sum(1 for t in tests if t.get("result") == "FAIL" and not t.get("resolution")))


def same_but_date(a, b, pattern):
    return a is not None and pattern.sub("", a) == pattern.sub("", b)


def write_if_changed(path, text, pattern, check=False):
    """Write unless only the date line differs. Returns 'same', 'written' or (check) 'stale'."""
    old = open(path, encoding="utf-8").read() if os.path.exists(path) else None
    if same_but_date(old, text, pattern):
        return "same"
    if check:
        return "stale"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8", newline="\n").write(text)
    return "written"


def report_file(name, rev):
    return f"{name}_rev{rev}.md"


def board_reports(view, reports_dir, base, today, check=False):
    """Write (or check) every report of one board. Returns [(file, status, info)]."""
    mod = board_py(view)
    rec = load_record(view)
    name = board_name(view, mod, rec)
    out = []
    for rev in board_revs(view, mod, rec):
        text, info = report_text(view, name, rev, rec, mod, reports_dir, base, today)
        f = report_file(name, rev)
        out.append((f, write_if_changed(os.path.join(reports_dir, f), text, DATE_LINE, check), info))
    return out


def find_boards(root):
    """Board folders in the checkout, relative to the root."""
    found = []
    for d, subs, files in os.walk(root):
        subs[:] = sorted(s for s in subs if not SKIP_DIRS.match(s))
        rel = os.path.relpath(d, root)
        rel = "" if rel == "." else rel
        if ("board.py" in files or RECORD in files or any(re.fullmatch(r"SCOPE_.+\.md", f) for f in files)) and \
                is_board(View(root, rel)):
            found.append(rel.replace(os.sep, "/"))
    return found


def branch_boards(root):
    """{folder: branch} for board folders on other fetched branches: the branch whose last commit to that folder is
    newest. The checked-out branch and its own remote are left out."""
    cur = (git(root, "rev-parse", "--abbrev-ref", "HEAD") or "").strip()
    refs = (git(root, "for-each-ref", "--format=%(refname:short)", "refs/remotes") or "").split()
    best = {}
    for ref in refs:
        if ref.endswith("/HEAD") or short_ref(ref) == cur or "/" not in ref:
            continue
        names = (git(root, "ls-tree", "-r", "--name-only", ref) or "").splitlines()
        dirs = set()
        for n in names:
            base, f = os.path.split(n)
            if f in ("board.py", RECORD) or re.fullmatch(r"SCOPE_.+\.md", f):
                parts = base.split("/") if base else []
                if not any(SKIP_DIRS.match(p) for p in parts):
                    dirs.add(base)
        for d in dirs:
            v = View(root, d, ref)
            if not is_board(v):
                continue
            t = int((git(root, "log", "-1", "--format=%ct", ref, "--", d or ".") or "0").strip() or 0)
            if d not in best or t > best[d][0]:
                best[d] = (t, ref)
    return {d: ref for d, (t, ref) in sorted(best.items())}


def index_text(rows, today, branches):
    L = [f"# {FOLDER}", "",
         "One report per board revision in this repository: every hardware test run on it, its result, its date and "
         "the file that holds the details. A board that has not been built says so.", "",
         f"Report date: {today}", "",
         "| Board | Rev | State | Tests | Last test | Last result | Faults without a fix | Report |",
         "|---|---|---|---|---|---|---|---|"]
    for f, info in rows:
        last = info["last"]
        L.append(f"| {cell(info['board'])} | {cell(info['rev'])} | {cell(info['state'])}"
                 + (f" ({info['sdate']})" if info["sdate"] else "") + f" | {info['tests']} | "
                 f"{last.get('date', '') if last else '-'} | {last.get('result', '') if last else '-'} | "
                 f"{info['fails'] if info['tests'] else '-'} | [{f}]({urllib.parse.quote(f)}) |")
    L += ["", "How the reports are made: the PCB playbook's `pipeline/engine/hw_tests.py` reads each board folder's "
          f"`{RECORD}` (the tests, written by `python pipeline/pcb.py <board dir> test-report add ...`, by the arrival "
          "scorer, or by hand) and the board's files. Never edit a report: record the test and run it again.", "",
          "Every report and this index: `python <playbook>/pipeline/engine/hw_tests.py repo <this repository>"
          + (" --branches` (after `git fetch origin`: boards whose design is still on another branch are read from "
             "git and marked so)." if branches else "`."),
          "One board: `python <playbook>/pipeline/pcb.py <board dir> test-report`.", ""]
    return "\n".join(L) + "\n"


def do_repo(root, branches=False, check=False, today=None):
    root = os.path.abspath(root)
    groot = repo_root(root) or root
    today = today or datetime.date.today().isoformat()
    reports_dir = os.path.join(groot, FOLDER)
    base = github_base(groot)
    have = find_boards(groot)
    on = branch_boards(groot) if branches else {}
    # a folder here without its design (board.py) leans on the branch that has it; a folder only on a branch is read there
    views = [View(groot, d, fallback=on[d] if d in on and not os.path.exists(os.path.join(groot, d, "board.py"))
                  and View(groot, d, on[d]).exists("board.py") else None) for d in have]
    views += [View(groot, d, ref) for d, ref in on.items() if d not in set(have)]
    rows, bad, seen = [], [], {}
    for v in views:
        for f, st, info in board_reports(v, reports_dir, base, today, check):
            if f in seen:
                print(f"  {f}: two folders give this board and revision ({seen[f]} and {info['where']}); the second "
                      "is left out", file=sys.stderr)
                continue
            seen[f] = info["where"]
            rows.append((f, info))
            print(f"  {f}: {st} ({info['where']}, {info['tests']} test(s), {info['state']})")
            if st == "stale":
                bad.append(f)
    rows.sort(key=lambda r: (r[1]["board"].lower(), r[1]["rev"]))
    st = write_if_changed(os.path.join(reports_dir, "README.md"), index_text(rows, today, branches), INDEX_DATE, check)
    print(f"  README.md: {st} ({len(rows)} report(s))")
    if st == "stale":
        bad.append("README.md")
    if check:
        extra = sorted(set(os.listdir(reports_dir)) - {f for f, _ in rows} - {"README.md"}) \
            if os.path.isdir(reports_dir) else []
        for f in extra:
            print(f"  {f}: no board gives this report any more (remove it, or restore the board)")
        if bad or extra or not os.path.isdir(reports_dir):
            print(f"{FOLDER}: {len(bad) + len(extra)} out of date: run hw_tests.py repo {root}"
                  + (" --branches" if branches else ""))
            return 1
        print(f"{FOLDER}: {len(rows)} report(s) up to date")
    return 0


def do_report(bd, check=False, today=None):
    bd = os.path.abspath(bd)
    root = repo_root(bd) or os.path.dirname(os.path.dirname(bd))
    view = View(root, os.path.relpath(bd, root) if bd != root else "")
    today = today or datetime.date.today().isoformat()
    out = board_reports(view, os.path.join(root, FOLDER), github_base(root), today, check)
    for f, st, info in out:
        print(f"  {os.path.join(FOLDER, f)}: {st} ({info['tests']} test(s), {info['state']})")
    return 1 if any(st == "stale" for _, st, _ in out) else 0


# ------------------------------------------------------------------------------------------------- the record, written
def record_path(bd):
    return os.path.join(bd, RECORD)


def read_rec(bd, name, rev):
    p = record_path(bd)
    rec = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    rec.setdefault("board", name)
    rec.setdefault("revs", {})
    rec.setdefault("tests", [])
    rec["revs"].setdefault(rev, {})
    return rec


def write_rec(bd, rec):
    json.dump(rec, open(record_path(bd), "w", encoding="utf-8", newline="\n"), indent=1, ensure_ascii=False)
    open(record_path(bd), "a", encoding="utf-8", newline="\n").write("\n")


def this_board(bd):
    root = repo_root(bd) or os.path.dirname(os.path.dirname(bd))
    v = View(root, os.path.relpath(bd, root) if bd != root else "")
    mod = board_py(v)
    rec = load_record(v)
    return board_name(v, mod, rec), (str(getattr(mod, "REV", "A")) if mod is not None else board_revs(v, mod, rec)[-1])


def log_counts(path):
    """PASS / FAIL / WARN lines in a test program's output: '[PASS] name', 'PASS: name', '| x | PASS |'."""
    c = {"PASS": 0, "FAIL": 0, "WARN": 0}
    first_fail = []
    for ln in open(path, encoding="utf-8", errors="replace"):
        m = re.search(r"(?<![A-Za-z])(PASS|FAIL|WARN)(?![A-Za-z])", ln)
        if m:
            c[m.group(1)] += 1
            if m.group(1) == "FAIL" and len(first_fail) < 3:
                first_fail.append(ln.strip()[:80])
    return c, first_fail


def add_record(bd, rec, t):
    """Append a test, or replace one with the same date, revision, unit, test and record (a re-run of the same sheet)."""
    key = lambda x: (x.get("date"), x.get("rev"), x.get("unit"), x.get("test"), x.get("record"))
    rec["tests"] = [x for x in rec["tests"] if key(x) != key(t)] + [t]
    write_rec(bd, rec)


def do_add(a):
    bd = os.path.abspath(a.board_dir)
    name, rev = this_board(bd)
    rev = a.rev or rev
    rec = read_rec(bd, name, rev)
    date = a.date or datetime.date.today().isoformat()
    record, summary, result = a.record, a.summary or "", a.result
    if a.log:
        src = os.path.abspath(a.log)
        if not os.path.exists(src):
            raise SystemExit(f"--log {a.log}: no such file")
        if os.path.commonpath([src, bd]) != bd:
            dst = os.path.join(bd, "test_logs", f"{date}_{os.path.basename(src)}")
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            src = dst
        record = record or os.path.relpath(src, bd).replace(os.sep, "/")
        c, fails = log_counts(src)
        counted = f"{c['PASS']} PASS, {c['FAIL']} FAIL, {c['WARN']} WARN"
        summary = f"{summary}; {counted}" if summary else counted
        if fails:
            summary += "; first FAIL: " + " / ".join(fails)
        if not result:
            result = "FAIL" if c["FAIL"] else "CHECK" if c["WARN"] or not c["PASS"] else "PASS"
    if not result:
        raise SystemExit("give --result PASS|FAIL|CHECK|INFO (or --log with a test program's output)")
    t = {"date": date, "rev": rev, "unit": a.unit or "", "kind": a.kind or "other", "test": a.test,
         "result": result.upper(), "summary": summary, "record": record or ""}
    if a.resolution:
        t["resolution"] = a.resolution
    if t["result"] not in RESULTS:
        raise SystemExit(f"--result {result}: one of {', '.join(RESULTS)}")
    rec["revs"][rev].setdefault("state", "built")
    add_record(bd, rec, t)
    print(f"{name} rev {rev}: {t['date']} {t['unit'] or '-'} {t['test']}: {t['result']} ({RECORD})")
    return do_report(bd)


def do_state(a):
    bd = os.path.abspath(a.board_dir)
    name, rev = this_board(bd)
    rev = a.rev or rev
    if a.state not in STATES:
        raise SystemExit(f"state {a.state!r}: one of {', '.join(STATES)}")
    rec = read_rec(bd, name, rev)
    rec["revs"][rev].update({"state": a.state, "date": a.date or datetime.date.today().isoformat()})
    if a.note is not None:
        rec["revs"][rev]["note"] = a.note
    write_rec(bd, rec)
    print(f"{name} rev {rev}: {a.state} ({rec['revs'][rev]['date']})")
    return do_report(bd)


def score_rows(sheet):
    """[(board, check, reading, result, why)] from a scored arrival sheet's table."""
    rows = []
    for ln in open(sheet, encoding="utf-8"):
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) >= 4 and cells[3] in ("PASS", "CHECK", "FAIL", "?") and cells[0] not in ("Board", "---"):
            rows.append(tuple(cells[:5]) if len(cells) >= 5 else tuple(cells[:4]) + ("",))
    return rows


def do_score(a):
    bd = os.path.abspath(a.board_dir)
    sheet = os.path.abspath(a.sheet)
    name, rev = this_board(bd)
    rows = score_rows(sheet)
    if not rows:
        raise SystemExit(f"{a.sheet}: no scored rows (| Board | Check | Reading | Result | Why |)")
    m = re.match(r"(\d{4}-\d{2}-\d{2})_", os.path.basename(sheet))
    date = a.date or (m.group(1) if m else datetime.date.today().isoformat())
    rel = os.path.relpath(sheet, bd).replace(os.sep, "/")
    rec = read_rec(bd, name, rev)
    rank = {"PASS": 0, "?": 1, "CHECK": 1, "FAIL": 2}
    both = [r for r in rows if r[0] == "all"]
    for unit in sorted({r[0] for r in rows if r[0] != "all"}, key=lambda u: (len(u), u)):
        mine = [r for r in rows if r[0] == unit] + both
        worst = max((r[3] for r in mine), key=lambda s: rank[s])
        n = {k: sum(1 for r in mine if r[3] == k) for k in ("PASS", "CHECK", "FAIL", "?")}
        summary = f"{len(mine)} readings: {n['PASS']} PASS, {n['CHECK'] + n['?']} CHECK, {n['FAIL']} FAIL"
        fails = [f"{r[1]} {r[2]} ({r[4]})" if r[4] else f"{r[1]} {r[2]}" for r in mine if r[3] == "FAIL"][:4]
        if fails:
            summary += "; FAIL: " + ", ".join(fails)
        add_record(bd, rec, {"date": date, "rev": rev, "unit": f"board {unit}", "kind": "arrival",
                             "test": f"Arrival readings scored ({os.path.basename(sheet)})",
                             "result": "CHECK" if worst == "?" else worst, "summary": summary, "record": rel})
        print(f"{name} rev {rev}: board {unit}: {worst} ({summary})")
    rec["revs"][rev].setdefault("state", "built")
    write_rec(bd, rec)
    return do_report(bd)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("report")
    p.add_argument("board_dir")
    p.add_argument("--check", action="store_true")
    p = sub.add_parser("repo")
    p.add_argument("repo_dir")
    p.add_argument("--branches", action="store_true")
    p.add_argument("--check", action="store_true")
    p = sub.add_parser("add")
    p.add_argument("board_dir")
    p.add_argument("--test", required=True)
    p.add_argument("--result")
    p.add_argument("--date")
    p.add_argument("--rev")
    p.add_argument("--unit")
    p.add_argument("--kind", choices=KINDS)
    p.add_argument("--summary")
    p.add_argument("--record")
    p.add_argument("--log")
    p.add_argument("--resolution")
    p = sub.add_parser("state")
    p.add_argument("board_dir")
    p.add_argument("state")
    p.add_argument("--date")
    p.add_argument("--rev")
    p.add_argument("--note")
    p = sub.add_parser("score")
    p.add_argument("board_dir")
    p.add_argument("sheet")
    p.add_argument("--date")
    a = ap.parse_args(argv)
    if a.cmd == "report":
        return do_report(a.board_dir, a.check)
    if a.cmd == "repo":
        return do_repo(a.repo_dir, a.branches, a.check)
    if a.cmd == "add":
        return do_add(a)
    if a.cmd == "state":
        return do_state(a)
    return do_score(a)


if __name__ == "__main__":
    sys.exit(main())
