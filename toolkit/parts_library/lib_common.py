"""Shared helpers for the parts library tools (standard library only).

The library has a short name: the environment variable PCB_LIB_NAME, else "partslib". It names the symbol file
(symbols/<name>.kicad_sym), the two footprint folders (footprints/<name>.pretty and <name>_stock.pretty) and the path
variable KiCad resolves 3D models through (<NAME>_LIB). Set PCB_LIB_NAME to keep an existing library's name."""
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess

LIB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = re.sub(r"[^a-z0-9_]", "", os.environ.get("PCB_LIB_NAME", "partslib").lower()) or "partslib"
STOCK = NAME + "_stock"
LIB_VAR = "${" + NAME.upper() + "_LIB}"            # the KiCad path variable that points at this library
SYM_FILE = os.path.join(LIB, "symbols", NAME + ".kicad_sym")
FP_CUSTOM = os.path.join(LIB, "footprints", NAME + ".pretty")
FP_STOCK = os.path.join(LIB, "footprints", STOCK + ".pretty")
MODELS = os.path.join(LIB, "3dmodels")
DATASHEETS = os.path.join(LIB, "datasheets")
PARTS = os.path.join(LIB, "parts")
PREVIEWS = os.path.join(LIB, "previews")
LOG = os.path.join(LIB, "LOG.md")
BOARDS = os.path.join(LIB, "boards.json")
LOCAL = os.path.join(LIB, "tools", "local.json")      # machine paths, gitignored

# board life cycle, in order; a part's status follows the furthest board that uses it
BOARD_STATES = ["designed", "ordered", "assembled", "tested"]
RAILS = ("power:",)


def local_config():
    cfg = {}
    if os.path.exists(LOCAL):
        cfg = json.load(open(LOCAL, encoding="utf-8"))
    share = cfg.get("kicad_share") or os.environ.get("KICAD_SHARE")
    if not share:
        for cand in (r"C:\Program Files\KiCad\10.0\share\kicad",
                     os.path.expandvars(r"%LOCALAPPDATA%\Programs\KiCad\10.0\share\kicad"),
                     "/usr/share/kicad", "/Applications/KiCad/KiCad.app/Contents/SharedSupport"):
            if os.path.isdir(cand):
                share = cand
                break
    cfg["kicad_share"] = share
    cli = cfg.get("kicad_cli") or os.environ.get("KICAD_CLI") or shutil.which("kicad-cli")
    if not cli and share:
        c = os.path.join(os.path.dirname(os.path.dirname(share)), "bin", "kicad-cli.exe")
        cli = c if os.path.exists(c) else None
    cfg["kicad_cli"] = cli
    return cfg


def today():
    return datetime.date.today().isoformat()


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def slug(s):
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s or "x"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def blocks(text, head, start=0, end=None):
    """Yield (start, end, raw) for every top-level-at-this-depth s-expression that starts with `(head` inside text[start:end].
    Respects quoted strings. `head` is matched right after '(' (e.g. 'symbol "')."""
    end = len(text) if end is None else end
    i = start
    pat = "(" + head
    while True:
        j = text.find(pat, i, end)
        if j < 0:
            return
        depth, k, inq = 0, j, False
        while k < end:
            ch = text[k]
            if inq:
                if ch == "\\":
                    k += 2
                    continue
                if ch == '"':
                    inq = False
            elif ch == '"':
                inq = True
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        yield j, k + 1, text[j:k + 1]
        i = k + 1


def child_blocks(raw, head):
    """Direct children of the block `raw` that start with `(head`."""
    out = []
    depth, k, inq, n = 0, 0, False, len(raw)
    while k < n:
        ch = raw[k]
        if inq:
            if ch == "\\":
                k += 2
                continue
            if ch == '"':
                inq = False
        elif ch == '"':
            inq = True
        elif ch == "(":
            depth += 1
            if depth == 2 and raw.startswith("(" + head, k):
                b = next(blocks(raw, head, k))
                out.append(b[2])
                k = b[1]
                depth -= 1
                continue
        elif ch == ")":
            depth -= 1
        k += 1
    return out


def prop(raw, name):
    m = re.search(r'\(property "' + re.escape(name) + r'" "((?:[^"\\]|\\.)*)"', raw)
    return m.group(1) if m else ""


def normalized(text):
    """Content fingerprint that ignores uuids, timestamps, generator lines and whitespace."""
    t = re.sub(r'\((?:uuid|tstamp)\s+"?[^)\s"]*"?\)', "", text)
    t = re.sub(r'\((?:generator|generator_version|version)\s+[^)]*\)', "", t)
    return re.sub(r"\s+", " ", t).strip()


def load_json(path, default):
    if os.path.exists(path):
        return json.load(open(path, encoding="utf-8"))
    return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=1, ensure_ascii=False, sort_keys=False)
        f.write("\n")
    os.replace(tmp, path)


def part_path(pid):
    return os.path.join(PARTS, pid + ".json")


def all_parts():
    out = {}
    if os.path.isdir(PARTS):
        for fn in sorted(os.listdir(PARTS)):
            if fn.endswith(".json") and not fn.startswith("_"):
                out[fn[:-5]] = json.load(open(os.path.join(PARTS, fn), encoding="utf-8"))
    return out


def log(lines):
    """Append an entry to LOG.md (append-only: corrections are new entries, never edits)."""
    new = not os.path.exists(LOG)
    with open(LOG, "a", encoding="utf-8", newline="\n") as f:
        if new:
            f.write("# Library log (append-only; newest at the bottom)\n\n")
        f.write(f"## {now()} {lines[0]}\n")
        for l in lines[1:]:
            f.write(f"- {l}\n")
        f.write("\n")


def part_status(p):
    """unverified < verified < designed < ordered < assembled < tested; any open erratum overrides."""
    if any(e.get("status") == "open" for e in p.get("errata", [])):
        return "errata"
    best = -1
    for b in p.get("boards", []):
        if b.get("status") in BOARD_STATES:
            best = max(best, BOARD_STATES.index(b["status"]))
    if best >= 0:
        return BOARD_STATES[best] if best >= 1 or p.get("verification") else "designed (unverified)"
    return "verified" if p.get("verification") else "unverified"


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)
