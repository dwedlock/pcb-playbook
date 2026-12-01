"""Privacy check: no personal or machine detail may enter this repository.

    python tools/privacy_check.py                 # every file git tracks (or would add), from the repo root
    python tools/privacy_check.py --staged        # only what is staged for the next commit
    python tools/privacy_check.py --history       # every commit's added lines and commit messages as well
    python tools/privacy_check.py <file> ...      # only these files

It fails (exit 1) on:
  - an email address (GitHub's and other no-reply addresses and example.com are allowed);
  - a personal folder path (C:\\Users\\<name>, /home/<name>, /Users/<name>) or a drive-letter path;
  - a private network address (10.x, 192.168.x, 172.16-31.x), a key or token (private key blocks, GitHub, AWS, Slack
    and API-key shapes);
  - anything on the blocklist: one regular expression per line in the environment variable PRIVACY_BLOCKLIST (CI reads
    it from a repository secret, so the words themselves are not published) or in the git-ignored file
    tools/privacy_blocklist.txt;
  - a picture that carries a GPS position, a camera serial number or an owner name in its EXIF data (needs Pillow;
    without it the pictures are listed as not checked and --require-exif makes that a failure).

Files that hold other files are opened, not skipped: every member of a zip (a fab package, a review copy; zips inside
it too) is read as its own file, labelled `<zip>!<member>`; a PDF's text is read from its raw bytes and from each
compressed stream (KiCad writes part properties and the title block there); STEP and VRML files are read as the text
files they are. A name in a schematic note reaches a published PDF this way, and a temporary folder reaches a zip.

--require-blocklist fails when no blocklist pattern was loaded: CI passes it on pushes to main, where the repository
secret must be set (a pull request from a fork never gets secrets, so there the list is empty by design).

A line that must keep a match (the credits name the maintainer once) is allowed in .privacy-allow at the repo root:
one entry per line, `<path glob>: <regular expression the whole match must fit>` (a zip member's path is
`<zip>!<member>`). Keep that file short: every entry is a decision a reviewer can see. Standard library only, plus
Pillow for the pictures.

--history skips the name, address and message of a merge commit (the host's merge button writes the merging account
into it); the lines a merge adds are read like any other commit's.

Limit: --history reads the lines each commit added to text files; it does not open zips and PDFs that an older commit
added and a later one replaced. The files as they stand are always opened.
"""
import argparse
import fnmatch
import io
import os
import re
import subprocess
import sys
import zipfile
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

RULES = [
    ("email address", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")),
    ("personal folder path", re.compile(r"[A-Za-z]:\\+Users\\+[^\\\s<$%\"']+|/[cC]/Users/[^/\s<$]+|/home/(?!runner/|user/|vscode/)[a-z_][\w.-]*/"
                                        r"|/Users/(?!Shared/)[^/\s<$]+/")),
    ("machine path", re.compile(r"(?<![A-Za-z])[D-Zd-z]:\\\\?[A-Za-z][\w.-]*|/home/(?:runner|user)/[\w.-]+|/tmp/claude[\w./-]*|/mnt/[a-z-]+-files/")),
    ("private network address", re.compile(r"(?<![\d.])(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d.])")),
    ("private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY")),
    ("token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}|\bAKIA[0-9A-Z]{16}\b|\bxox[abprs]-[A-Za-z0-9-]{10,}"
                         r"|\bsk-[A-Za-z0-9_-]{24,}|\bAIza[0-9A-Za-z_-]{30,}")),
]
ALLOWED_EMAIL = re.compile(r"(?i)^(?:noreply|no-reply)@|@users\.noreply\.github\.com$|@example\.(?:com|org)$|^git@github\.com$")
# version numbers look like network addresses to the rule above ("KiCad 10.0.8", "10.0.7 package"): a match right after
# these words is a version
VERSION_BEFORE = re.compile(r"(?i)(?:kicad|pcbnew|version|v|packages3d|python|java|freerouting|to|and|,|\"|:)\s*$")
TEXT_SKIP = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".mp4", ".ttf", ".woff2")   # no text to read
CONTAINERS = (".zip", ".pdf")                                    # opened: their members and streams are read as text
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff")
ZIP_MEMBER_MAX = 64 << 20         # a member larger than this (uncompressed) is reported, not read
ZIP_TOTAL_MAX = 512 << 20         # nor more than this from one zip, nested zips included
ZIP_DEPTH_MAX = 3
PDF_STREAM = re.compile(rb"(?<!end)stream\r?\n(.*?)\r?\n?endstream", re.S)
EXIF_GPS, EXIF_IFD = 0x8825, 0x8769
EXIF_PERSONAL = {0x013B: "artist", 0x8298: "copyright", 0xA430: "camera owner", 0xA431: "camera serial number",
                 0xA435: "lens serial number", 0x9C9D: "author"}


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace").stdout


def blocklist():
    words = os.environ.get("PRIVACY_BLOCKLIST", "").splitlines()
    path = os.path.join(ROOT, "tools", "privacy_blocklist.txt")
    if os.path.exists(path):
        words += open(path, encoding="utf-8").read().splitlines()
    out = []
    for w in words:
        w = w.strip()
        if w and not w.startswith("#"):
            try:
                out.append(re.compile(w, re.I))
            except re.error as x:
                raise SystemExit(f"privacy check: a blocklist line is not a regular expression ({x}); the line is not shown")
    return out


def allow_list():
    path = os.path.join(ROOT, ".privacy-allow")
    out = []
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and ": " in line:
                glob, rx = line.split(": ", 1)
                out.append((glob.strip(), re.compile(rx.strip())))
    return out


def allowed(path, match, allow):
    path = path.split(" @ ")[0]                             # a history finding is labelled "<path> @ <commit>"
    return any(fnmatch.fnmatch(path, g) and rx.fullmatch(match) for g, rx in allow)


def scan_text(path, text, block, allow, hits):
    for n, line in enumerate(text.splitlines(), 1):
        for why, rx in RULES:
            for m in rx.finditer(line):
                s = m.group(0)
                if why == "email address" and ALLOWED_EMAIL.search(s):
                    continue
                if why == "private network address" and VERSION_BEFORE.search(line[:m.start()]):
                    continue
                if not allowed(path, s, allow):
                    hits.append(f"{path}:{n}: {why}: {s}")
        for rx in block:
            for m in rx.finditer(line):
                if not allowed(path, m.group(0), allow):
                    hits.append(f"{path}:{n}: blocklist: {m.group(0)}")


def scan_picture(path, full, hits, unchecked):
    try:
        from PIL import Image
    except ImportError:
        unchecked.append(path)
        return
    try:
        with Image.open(full) as im:
            ex = im.getexif()
            gps = ex.get_ifd(EXIF_GPS)
            sub = ex.get_ifd(EXIF_IFD)
    except Exception as x:                                  # not a picture Pillow can open: say so, do not pass it
        hits.append(f"{path}: picture could not be read for its EXIF data ({type(x).__name__})")
        return
    if gps:
        hits.append(f"{path}: picture carries a GPS position in its EXIF data (re-save it without metadata)")
    for tag, name in EXIF_PERSONAL.items():
        v = ex.get(tag) or sub.get(tag)
        if v and str(v).strip():
            hits.append(f"{path}: picture EXIF holds a {name} (re-save it without metadata)")


def _texty(b):
    """True for bytes that are mostly text (a page's drawing operators, a property), not fonts, pictures or noise."""
    if not b:
        return False
    sample = b[:65536].replace(b"\0", b"")                 # UTF-16 text is text
    return sum(32 <= c < 127 or c in (9, 10, 13) for c in sample) >= 0.9 * max(len(sample), 1)


PDF_ESCAPES = re.compile(r"\\+u([0-9A-Fa-f]{4})|\\([0-7]{1,3})|\\([()\\])")
PDF_UTF16 = re.compile(r"<FE ?FF((?:\s*[0-9A-Fa-f]{4})+)\s*>")


def _pdf_unescape(m):
    u, o, c = m.groups()
    return chr(int(u, 16)) if u else chr(int(o, 8)) if o else c


def pdf_text(data):
    """The text a PDF carries: its objects outside the streams (the info dictionary, uncompressed properties) and every
    stream that inflates to text, with zero bytes taken out (UTF-16 strings), escapes undone (KiCad writes a part's
    fields as \\\\u0028-escaped strings, so a name right after one would not start a word) and <FEFF...> strings decoded.
    Compressed bytes, fonts and pictures are left out: read raw they match the path rules by chance."""
    parts = [PDF_STREAM.sub(b"stream\nendstream", data)]
    for m in PDF_STREAM.finditer(data):
        body = m.group(1)
        try:
            body = zlib.decompress(body)
        except zlib.error:
            pass                                            # an uncompressed stream, or another filter
        if _texty(body):
            parts.append(body)
    text = "\n".join(p.decode("latin-1") for p in parts).replace("\0", "")
    text = PDF_UTF16.sub(lambda m: bytes.fromhex(re.sub(r"\s", "", m.group(1))).decode("utf-16-be", "replace"), text)
    return PDF_ESCAPES.sub(_pdf_unescape, text)


def scan_bytes(label, data, block, allow, hits, depth=0, budget=None):
    """One file's bytes: a zip is opened member by member, a PDF read as pdf_text, other binary skipped, text scanned."""
    low = label.lower()
    if data[:4] == b"PK\x03\x04" or low.endswith(".zip"):
        scan_zip(label, data, block, allow, hits, depth, budget)
    elif data[:5] == b"%PDF-":
        scan_text(label, pdf_text(data), block, allow, hits)
    elif not low.endswith(TEXT_SKIP) and b"\0" not in data[:4096]:
        scan_text(label, data.decode("utf-8", errors="replace"), block, allow, hits)


def scan_zip(label, data, block, allow, hits, depth=0, budget=None):
    """Every member of a zip, labelled <zip>!<member>, nested zips too (to ZIP_DEPTH_MAX), within ZIP_TOTAL_MAX bytes."""
    budget = budget if budget is not None else [ZIP_TOTAL_MAX]
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        hits.append(f"{label}: zip could not be read (fix or remove it: an unread file is not a checked one)")
        return
    with z:
        for info in z.infolist():
            if info.is_dir():
                continue
            name = f"{label}!{info.filename}"
            scan_text(name, info.filename, block, allow, hits)          # the member's own name
            if info.file_size > ZIP_MEMBER_MAX or info.file_size > budget[0]:
                hits.append(f"{name}: too large to read ({info.file_size} bytes); check it by hand")
                continue
            if info.filename.lower().endswith(".zip") and depth + 1 > ZIP_DEPTH_MAX:
                hits.append(f"{name}: zips nested deeper than {ZIP_DEPTH_MAX}; check it by hand")
                continue
            budget[0] -= info.file_size
            scan_bytes(name, z.read(info), block, allow, hits, depth + 1, budget)


def files(args):
    if args.files:
        return [os.path.relpath(os.path.abspath(f), ROOT).replace(os.sep, "/") for f in args.files]
    if args.staged:
        return [f for f in git("diff", "--cached", "--name-only", "--diff-filter=ACMR").splitlines() if f]
    return sorted({f for f in git("ls-files", "--cached", "--others", "--exclude-standard").splitlines() if f})


def scan_history(block, allow, hits):
    """Every commit reachable from any ref: its message, author and committer, and each line it added.

    A merge commit (two or more parents) is read for its lines only: the host's merge button writes the merging
    account's name and address into it and the branch name into its message, and it carries no work of its own."""
    for line in git("log", "--all", "--format=%H%x09%P%x09%an <%ae>%x09%cn <%ce>").splitlines():
        sha, parents, *who = line.split("\t")
        if len(parents.split()) > 1:
            continue
        for w in who:
            scan_text(f"commit {sha[:9]} identity", w, block, allow, hits)
        scan_text(f"commit {sha[:9]} message", git("show", "-s", "--format=%B", sha), block, allow, hits)
    path = None
    for line in git("log", "--all", "-p", "--no-color", "--format=commit %H", "--text").splitlines():
        if line.startswith("commit "):
            sha = line[7:16]
        elif line.startswith("+++ b/"):
            path = line[6:]
        elif line.startswith("+") and not line.startswith("+++") and path and not path.lower().endswith(TEXT_SKIP + CONTAINERS):
            scan_text(f"{path} @ {sha}", line[1:], block, allow, hits)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="*")
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--history", action="store_true")
    ap.add_argument("--require-exif", action="store_true", help="fail when Pillow is missing and pictures go unchecked")
    ap.add_argument("--require-blocklist", action="store_true", help="fail when no blocklist pattern is loaded")
    args = ap.parse_args()
    block, allow = blocklist(), allow_list()
    hits, unchecked, n = [], [], 0
    for f in files(args):
        full = os.path.join(ROOT, f)
        if not os.path.isfile(full):
            continue
        n += 1
        scan_text(f, f, block, allow, hits) if block else None          # the file's own name
        low = f.lower()
        if low.endswith(PICTURES):
            scan_picture(f, full, hits, unchecked)
        if low.endswith(TEXT_SKIP):
            continue
        scan_bytes(f, open(full, "rb").read(), block, allow, hits)     # zips and PDFs opened, other binary skipped
    if args.history:
        scan_history(block, allow, hits)
    hits = sorted(set(hits))
    for h in hits[:200]:
        print("  " + h)
    if len(hits) > 200:
        print(f"  ... and {len(hits) - 200} more")
    note = f"{n} file(s), {len(block)} blocklist pattern(s)" + (", history too" if args.history else "")
    if unchecked:
        print(f"  pictures not checked (Pillow is not installed): {len(unchecked)}")
        if args.require_exif:
            hits.append("pictures unchecked")
    if args.require_blocklist and not block:
        print("  no blocklist pattern loaded: set the PRIVACY_BLOCKLIST repository secret (Settings, Secrets and "
              "variables, Actions) or write tools/privacy_blocklist.txt")
        hits.append("blocklist empty")
    if hits:
        print(f"privacy check: FAIL, {len(hits)} finding(s) in {note}")
        return 1
    print(f"privacy check: PASS ({note})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
