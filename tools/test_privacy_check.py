"""Tests for privacy_check.py (any Python 3, standard library only).

    python tools/test_privacy_check.py

Covers what the check reads inside files it used to skip: a name or a path in a zip member (nested zips too) and in a
zip member's name, a name in a PDF's compressed stream, in its info dictionary and right after a KiCad \\u0028 escape,
and a STEP file read as text. Also: a picture inside a zip is not read as text, an unreadable zip is a finding, the
allow list matches a zip member by its "<zip>!<member>" label. In the history scan a merge commit's name, address and
message are skipped, and an ordinary commit's are not. The test strings are built by joining pieces, so this
file itself passes the check."""
import io
import os
import re
import subprocess
import sys
import tempfile
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import privacy_check as P  # noqa: E402

NAME = "Ali" + "ce"                                    # a made-up private name for the blocklist
BLOCK = [re.compile(r"\b" + NAME + r"\b", re.I)]
HOME = "/ho" + "me/" + "alice/"                        # a personal folder path


def scan(label, data, allow=()):
    hits = []
    P.scan_bytes(label, data, BLOCK, list(allow), hits)
    return hits


def make_zip(members):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in members.items():
            z.writestr(name, data)
    return buf.getvalue()


def make_pdf(stream_text, info=b"", compress=True):
    body = stream_text.encode("latin-1")
    if compress:
        body = zlib.compress(body)
    return (b"%PDF-1.5\n1 0 obj\n<< /Length " + str(len(body)).encode() + b" /Filter /FlateDecode >>\nstream\n" + body
            + b"\nendstream\nendobj\n2 0 obj\n<< /Producer (KiCad PDF) " + info + b" >>\nendobj\n%%EOF\n")


def test_zip_member_text():
    hits = scan("x.zip", make_zip({"a/board.kicad_mod": "(model \"" + HOME + "lib/R0603.wrl\")"}))
    assert any("x.zip!a/board.kicad_mod" in h and "personal folder path" in h for h in hits), hits


def test_zip_member_name():
    hits = scan("x.zip", make_zip({NAME + "/notes.txt": "nothing here"}))
    assert any("blocklist" in h for h in hits), hits


def test_nested_zip():
    inner = make_zip({"readme.txt": "made by " + NAME})
    hits = scan("outer.zip", make_zip({"inner.zip": inner}))
    assert any("outer.zip!inner.zip!readme.txt" in h for h in hits), hits


def test_zip_picture_not_read_as_text():
    hits = scan("x.zip", make_zip({"photo.png": b"\x89PNG\r\n\x1a\n" + HOME.encode()}))
    assert hits == [], hits


def test_bad_zip_is_a_finding():
    hits = scan("broken.zip", b"PK\x03\x04 not really a zip")
    assert hits and "could not be read" in hits[0], hits


def test_allow_list_names_a_member():
    data = make_zip({"credits.txt": "by " + NAME})
    assert scan("x.zip", data)
    assert scan("x.zip", data, [("x.zip!credits.txt", re.compile(NAME))]) == []


def test_pdf_compressed_stream():
    hits = scan("s.pdf", make_pdf("BT (Drawn by " + NAME + ") Tj ET"))
    assert any("s.pdf" in h and "blocklist" in h for h in hits), hits


def test_pdf_kicad_escape():
    # KiCad writes a part's fields into a JavaScript string: "(" becomes \\u0028, so the name follows an "8"
    hits = scan("s.pdf", make_pdf("var f = \"NOT FITTED \\\\u0028" + NAME + " 2026-10-04\";"))
    assert any("blocklist" in h for h in hits), hits


def test_pdf_info_dictionary():
    hits = scan("s.pdf", make_pdf("BT ET", info=b"/Author (" + NAME.encode() + b")"))
    assert any("blocklist" in h for h in hits), hits


def test_pdf_utf16_string():
    title = "<FEFF" + ("x " + NAME).encode("utf-16-be").hex().upper() + ">"
    hits = scan("s.pdf", make_pdf("BT ET", info=b"/Title " + title.encode()))
    assert any("blocklist" in h for h in hits), hits


def test_pdf_compressed_bytes_not_read_raw():
    # random-looking compressed bytes must not be scanned as text (they match the path rules by chance)
    noise = bytes(range(256)) * 8
    pdf = (b"%PDF-1.5\n1 0 obj\n<< /Filter /DCTDecode >>\nstream\n" + noise + b"\nendstream\nendobj\n%%EOF\n")
    assert scan("p.pdf", pdf) == []


def test_clean_pdf_passes():
    assert scan("s.pdf", make_pdf("BT (R10: stand-in for the 10k NTC, the owner 2026-10-04) Tj ET")) == []


def test_step_read_as_text():
    hits = scan("b.step", ("ISO-10303-21;\nFILE_NAME('b.step','2026-11-27',('" + NAME + "'),(''),'','','');\n").encode())
    assert any("blocklist" in h for h in hits), hits


def test_history_skips_merge_commit_identity():
    """a merge made with the private name is not a finding; the same name on an ordinary commit is"""
    with tempfile.TemporaryDirectory() as d:
        def g(*args, who="bot"):
            env = dict(os.environ, GIT_AUTHOR_NAME=who, GIT_COMMITTER_NAME=who, GIT_AUTHOR_EMAIL=who + "@example.com",
                       GIT_COMMITTER_EMAIL=who + "@example.com")
            subprocess.run(["git", "-C", d, "-c", "commit.gpgsign=false", *args], check=True, capture_output=True, env=env)
        g("init", "-q", "-b", "main")
        g("commit", "-q", "--allow-empty", "-m", "first")
        g("checkout", "-q", "-b", "side")
        g("commit", "-q", "--allow-empty", "-m", "work")
        g("checkout", "-q", "main")
        g("merge", "-q", "--no-ff", "side", "-m", "Merge branch from " + NAME, who=NAME)
        root, P.ROOT = P.ROOT, d
        try:
            hits = []
            P.scan_history(BLOCK, [], hits)
            assert not hits, hits
            g("commit", "-q", "--allow-empty", "-m", "more", who=NAME)
            P.scan_history(BLOCK, [], hits)
            assert any("identity" in h for h in hits), hits
        finally:
            P.ROOT = root


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("test_privacy_check: all passed")
