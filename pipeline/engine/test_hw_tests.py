"""Tests for hw_tests.py, the hardware test record and reports (any Python 3 with git; no KiCad needed).

    python test_hw_tests.py

Covers: a board with no tests gets a report that says so; `add` records a test and the report lists it with its date and
result; a test program's output is counted (PASS / FAIL / WARN) and copied into the board's test_logs/; a scored arrival
sheet becomes one record per board, and scoring the same sheet again replaces those records; a report is not rewritten
when only its date would change; repo mode finds every board (board.py, HW_TESTS.json or a scope), skips templates and
frozen gate copies, writes the index, and --check catches a stale report; a board folder only on another branch is read
from git and marked so; a FAIL with no resolution is listed as open."""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hw_tests as H  # noqa: E402

BOARD_PY = 'NAME = "{name}"\nREV = "{rev}"\nPART_TESTS = {{"U1": "reads its ID", "U2": "reads its ID"}}\n'


def run(cwd, *args):
    subprocess.run(["git", "-C", cwd, *args], check=True, capture_output=True, text=True)


def repo(td):
    """A git repository with one board (hardware/alpha, board.py) and a template that must not count."""
    run(td, "init", "-q", "-b", "main")
    run(td, "config", "user.email", "test@example.com")
    run(td, "config", "user.name", "test")
    a = os.path.join(td, "hardware", "alpha")
    os.makedirs(os.path.join(a, "gateS"))
    open(os.path.join(a, "board.py"), "w").write(BOARD_PY.format(name="alpha", rev="B"))
    open(os.path.join(a, "gateS", "SCOPE_alpha.md"), "w").write("# frozen copy\n")
    open(os.path.join(a, "BRINGUP_alpha.md"), "w").write("# bring-up\n")
    t = os.path.join(td, "pipeline", "board_template")
    os.makedirs(t)
    open(os.path.join(t, "board.py"), "w").write(BOARD_PY.format(name="__NAME__", rev="A"))
    run(td, "add", "-A")
    run(td, "commit", "-q", "-m", "boards")
    return a


def report(td, name):
    return open(os.path.join(td, H.FOLDER, name), encoding="utf-8").read()


def test_no_tests_yet():
    with tempfile.TemporaryDirectory() as td:
        a = repo(td)
        assert H.do_report(a, today="2026-12-03") == 0
        r = report(td, "alpha_revB.md")
        assert "# alpha rev B: hardware test report" in r and "| Report date | 2026-12-03 |" in r
        assert "none yet: no board of this revision has been built" in r
        assert "[BRINGUP_alpha.md](../hardware/alpha/BRINGUP_alpha.md)" in r and "PART_TESTS): 2 entries" in r


def test_add_and_log():
    with tempfile.TemporaryDirectory() as td:
        a = repo(td)
        H.main(["add", a, "--test", "First power, 5 V in", "--result", "PASS", "--date", "2026-12-01",
                "--unit", "board 1", "--kind", "power", "--summary", "idle 12 mA", "--record", "BRINGUP_alpha.md"])
        log = os.path.join(td, "selftest.txt")
        open(log, "w").write("[PASS] i2c bus\n[FAIL] gnss i2c  no response at 0x42\n[WARN] pps 0 pulses\n=== done ===\n")
        H.main(["add", a, "--test", "Self-test", "--log", log, "--date", "2026-12-02", "--unit", "board 1",
                "--kind", "code"])
        rec = json.load(open(os.path.join(a, H.RECORD)))
        assert rec["board"] == "alpha" and rec["revs"]["B"]["state"] == "built" and len(rec["tests"]) == 2
        t = rec["tests"][1]
        assert t["result"] == "FAIL" and "1 PASS, 1 FAIL, 1 WARN" in t["summary"] and "gnss i2c" in t["summary"]
        assert t["record"] == "test_logs/2026-12-02_selftest.txt" and os.path.exists(os.path.join(a, t["record"]))
        r = report(td, "alpha_revB.md")
        assert "| T1 | 2026-12-01 | board 1 | First power, 5 V in | PASS | idle 12 mA |" in r
        assert "| T2 | 2026-12-02 | board 1 | Self-test | **FAIL** |" in r
        assert "## Faults without a recorded fix" in r and "2 recorded, the latest on 2026-12-02" in r


def test_score_sheet_and_rescore():
    with tempfile.TemporaryDirectory() as td:
        a = repo(td)
        os.makedirs(os.path.join(a, "arrival", "scores"))
        sheet = os.path.join(a, "arrival", "scores", "2026-12-02_readings.md")
        open(sheet, "w").write("# alpha readings: FAIL\n\n| Board | Check | Reading | Result | Why |\n|---|---|---|---|---|\n"
                               "| 1 | P1 | 51k | PASS |  |\n| 1 | V2 | 5.13 | PASS |  |\n| 2 | P1 | 0.4 | FAIL | short |\n"
                               "| all | P1 | 51k / 0.4 | CHECK | boards differ by more than 20 % |\n")
        H.main(["score", a, sheet])
        H.main(["score", a, sheet])                               # the same sheet again: replaced, not doubled
        tests = json.load(open(os.path.join(a, H.RECORD)))["tests"]
        assert [(t["unit"], t["result"], t["date"]) for t in tests] == [("board 1", "CHECK", "2026-12-02"),
                                                                         ("board 2", "FAIL", "2026-12-02")]
        assert "FAIL: P1 0.4 (short)" in tests[1]["summary"]
        assert "[arrival/scores/2026-12-02_readings.md](../hardware/alpha/arrival/scores/2026-12-02_readings.md)" in \
            report(td, "alpha_revB.md")


def test_date_only_change_keeps_file():
    with tempfile.TemporaryDirectory() as td:
        a = repo(td)
        H.do_report(a, today="2026-12-01")
        H.do_report(a, today="2026-12-03")
        assert "| Report date | 2026-12-01 |" in report(td, "alpha_revB.md")
        H.main(["state", a, "ordered", "--date", "2026-12-03", "--note", "5 boards"])
        r = report(td, "alpha_revB.md")
        assert "| Board state | ordered (2026-12-03): 5 boards |" in r


def test_repo_index_check_and_branches():
    with tempfile.TemporaryDirectory() as td:
        a = repo(td)
        # a legacy board: no board.py, a test record with two revisions; a scope-only board
        legacy = os.path.join(td, "old_hat")
        os.makedirs(legacy)
        json.dump({"board": "old_hat", "revs": {"A": {"state": "superseded", "date": "2026-10-01"},
                                                "B": {"state": "built", "date": "2026-11-06"}},
                   "tests": [{"date": "2026-11-13", "rev": "B", "unit": "board 1", "test": "First power",
                              "result": "PASS", "summary": "", "record": "LOG.md"}]},
                  open(os.path.join(legacy, H.RECORD), "w"))
        scope = os.path.join(td, "pcb", "next_one")
        os.makedirs(scope)
        open(os.path.join(scope, "SCOPE_next_one.md"), "w").write("# scope\n")
        run(td, "add", "-A")
        run(td, "commit", "-q", "-m", "more boards")
        # a board that exists only on another branch, reached as a remote ref
        run(td, "checkout", "-q", "-b", "board-beta")
        b = os.path.join(td, "hardware", "beta")
        os.makedirs(b)
        open(os.path.join(b, "board.py"), "w").write(BOARD_PY.format(name="beta", rev="A"))
        run(td, "add", "-A")
        run(td, "commit", "-q", "-m", "beta")
        run(td, "checkout", "-q", "main")
        run(td, "update-ref", "refs/remotes/origin/board-beta", "board-beta")
        assert H.do_repo(td, branches=True, today="2026-12-03") == 0
        files = sorted(os.listdir(os.path.join(td, H.FOLDER)))
        assert files == ["README.md", "alpha_revB.md", "beta_revA.md", "next_one_revA.md", "old_hat_revA.md",
                         "old_hat_revB.md"], files
        idx = report(td, "README.md")
        assert "| old_hat | B | built (2026-11-06) | 1 | 2026-11-13 | PASS | 0 |" in idx
        assert "on branch `board-beta` (not merged into this branch)" in report(td, "beta_revA.md")
        assert H.do_repo(td, branches=True, check=True) == 0
        rec = json.load(open(os.path.join(legacy, H.RECORD)))
        rec["tests"][0]["result"] = "FAIL"
        json.dump(rec, open(os.path.join(legacy, H.RECORD), "w"))
        assert H.do_repo(td, branches=True, check=True) == 1          # the report no longer matches its record


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("test_hw_tests: all passed")
