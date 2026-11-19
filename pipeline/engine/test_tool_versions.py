"""Tests for tool_versions.py (any Python 3; no KiCad needed).

    python test_tool_versions.py

Covers: the Freerouting version read from the jar's name, a probe that cannot run giving None and never raising, the
playbook commit only at the top of a git checkout, the stamp's keys, and the one-line form for a README."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tool_versions as T  # noqa: E402


def test_freerouting_from_jar_name():
    assert T.freerouting_version("/opt/freerouting/freerouting-2.5.0.jar") == "2.5.0"
    assert T.freerouting_version(r"C:\tools\freerouting-2.4.1-executable.jar") == "2.4.1"
    assert T.freerouting_version("/opt/freerouting/freerouting.jar") is None


def test_missing_tools_give_none():
    gone = os.path.join(tempfile.gettempdir(), "no-such-tool-for-test_tool_versions")
    assert T.kicad_version(gone) is None
    assert T.kicad_python_version(gone) is None
    assert T.java_version(gone) is None


def test_not_the_top_of_a_checkout():
    d = tempfile.mkdtemp()                   # outside any checkout, or (run through pcb.py) a board's .tmp/ inside one
    try:
        assert T.playbook_commit(d) is None
    finally:
        os.rmdir(d)
    assert T.playbook_commit(os.path.dirname(os.path.abspath(__file__))) is None      # engine/: inside, not the top


def test_stamp_keys():
    s = T.stamp()
    assert sorted(s) == ["freerouting", "java", "kicad", "kicad_python", "playbook", "python"]
    assert s["python"].count(".") == 2
    pb = s["playbook"]
    assert pb is None or len(pb.split("+")[0]) == 40


def test_line():
    full = {"playbook": "a" * 40 + "+changes", "kicad": "10.0.8", "kicad_python": "10.0.8", "freerouting": "2.5.0",
            "java": "25.0.5", "python": "3.12.3"}
    assert T.line(full) == "KiCad 10.0.8, Freerouting 2.5.0, Java 25.0.5, playbook aaaaaaa+changes"
    assert T.line({"playbook": None, "kicad": "10.0.8", "freerouting": None, "java": None}) == "KiCad 10.0.8"
    assert T.line(None) == "" and T.line({}) == ""


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("test_tool_versions: all passed")
