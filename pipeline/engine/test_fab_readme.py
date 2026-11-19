"""Tests for fab_readme.package_record (any Python 3; no KiCad needed).

    python test_fab_readme.py

Covers the record a fab package carries (fab/gates.json): a zip entry left from an earlier package is dropped and the
zip made from the gated board is named; a board that changed after the finish gates names no zip and reports the
problem; a record with no board hash is never taken as a match; the finish record itself is left as it was."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fab_readme as F  # noqa: E402

GATED = "a" * 64


def finish_record(**extra):
    hs = {"b.kicad_pcb": GATED, "b.kicad_sch": "c" * 64, "b.kicad_pro": "d" * 64, "b.kicad_dru": "e" * 64}
    hs.update(extra)
    return {"all_pass": True, "gates": {"DRC": True}, "sha256": hs}


def test_old_zip_dropped_new_zip_named():
    old = finish_record(**{"fab/jlc/b_A.zip": "0" * 64, "fab/jlc/b_old_name.zip": "1" * 64})
    rec, problem = F.package_record(old, "b", GATED, {"b_A.zip": "f" * 64})
    assert problem is None
    assert rec["sha256"]["fab/jlc/b_A.zip"] == "f" * 64
    assert "fab/jlc/b_old_name.zip" not in rec["sha256"]
    assert rec["sha256"]["b.kicad_pcb"] == GATED and rec["gates"] == {"DRC": True}


def test_board_changed_after_finish():
    rec, problem = F.package_record(finish_record(), "b", "9" * 64, {"b_A.zip": "f" * 64})
    assert problem and "aaaaaaaa in route/gates.json, 99999999 now" in problem
    assert not [k for k in rec["sha256"] if k.startswith("fab/")]


def test_no_board_hash_is_no_match():
    rec, problem = F.package_record({"all_pass": True, "gates": {}}, "b", None, {"b_A.zip": "f" * 64})
    assert problem and rec["sha256"] == {}
    rec, problem = F.package_record({"all_pass": True, "gates": {}, "sha256": {}}, "b", GATED, {})
    assert problem


def test_finish_record_left_as_it_was():
    old = finish_record(**{"fab/jlc/b_A.zip": "0" * 64})
    F.package_record(old, "b", GATED, {"b_A.zip": "f" * 64})
    assert old["sha256"]["fab/jlc/b_A.zip"] == "0" * 64


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("test_fab_readme: all passed")
