#!/usr/bin/env python3
"""pcb-ai-playbook MCP server (stdio, JSON-RPC 2.0, standard library only, READ-ONLY).

Lets any MCP-capable AI look up what earlier boards already worked out, instead of redoing it:
  kb_list_parts        list verified parts
  kb_get_part          full record: pinout, footprint, circuit values, gotchas, sources
  kb_search            free-text search over parts + lessons learned
  kb_lessons           lessons-learned sections (optionally filtered by keyword)
  kb_footprint         a verified custom .kicad_mod (text)
  kicad_symbol_pins    pin numbers/names/types/hidden flags of a symbol in the installed KiCad libraries
  kicad_footprint_find search the installed KiCad footprint libraries by name fragment

It never writes files, never touches the network and never runs project code. Configure with env vars:
  PCB_PLAYBOOK   repo root (default: parent of this file's folder)
  KICAD_DIR      KiCad install dir containing share/kicad (default: auto-detect)
Register (Claude Code):  claude mcp add pcb-kb -- python /path/to/pcb-ai-playbook/mcp/pcb_kb_server.py
"""
import glob
import json
import os
import re
import sys

ROOT = os.environ.get("PCB_PLAYBOOK") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROTOCOL = "2024-11-05"


def kicad_share():
    d = os.environ.get("KICAD_DIR")
    cands = [d] if d else []
    cands += glob.glob(r"C:\Program Files\KiCad\*") + glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Programs\KiCad\*")) \
        + ["/usr", "/usr/local", "/Applications/KiCad/KiCad.app/Contents"]
    for c in cands:
        if c and os.path.isdir(os.path.join(c, "share", "kicad", "symbols")):
            return os.path.join(c, "share", "kicad")
    return None


# ------------------------------------------------------------------ knowledge base
def parts():
    out = {}
    for p in glob.glob(os.path.join(ROOT, "kb", "parts", "*.json")):
        with open(p, encoding="utf-8") as f:
            j = json.load(f)
        out[j.get("id", os.path.basename(p)[:-5])] = j
    return out


def tool_kb_list_parts(_):
    return [f"{k}: {v.get('mpn', '')} - {v.get('role', '')}" for k, v in sorted(parts().items())]


def tool_kb_get_part(a):
    pid = a["id"].lower()
    ps = parts()
    if pid in ps:
        return ps[pid]
    hits = [k for k, v in ps.items() if pid in k or pid in v.get("mpn", "").lower()]
    if len(hits) == 1:
        return ps[hits[0]]
    return {"error": f"no unique part '{a['id']}'", "candidates": hits or sorted(ps)}


def lessons_sections():
    path = os.path.join(ROOT, "docs", "02-lessons-learned.md")
    txt = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    parts_ = re.split(r"\n(?=## )", txt)
    return parts_


def tool_kb_lessons(a):
    q = (a.get("keyword") or "").lower()
    secs = lessons_sections()
    if not q:
        return secs
    return [s for s in secs if q in s.lower()] or ["no lessons mention that keyword"]


def tool_kb_search(a):
    q = a["query"].lower()
    words = q.split()
    hits = []
    for k, v in parts().items():
        blob = json.dumps(v).lower()
        if all(w in blob for w in words):
            hits.append(f"part:{k} - {v.get('role', '')}")
    for s in lessons_sections():
        if all(w in s.lower() for w in words):
            hits.append("lesson: " + s.strip().splitlines()[0])
    return hits or ["no match"]


def tool_kb_footprint(a):
    name = os.path.basename(a["name"])
    for cand in (name, name + ".kicad_mod"):
        p = os.path.join(ROOT, "kb", "footprints", cand)
        if os.path.isfile(p):
            return open(p, encoding="utf-8").read()
    return {"error": "not found", "available": sorted(os.listdir(os.path.join(ROOT, "kb", "footprints")))}


# ------------------------------------------------------------------ KiCad library lookups (tiny s-expression reader)
def tokenize(s):
    return re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+', s)


def parse_sexp(tokens):
    stack, cur = [], []
    for t in tokens:
        if t == "(":
            stack.append(cur)
            cur = []
        elif t == ")":
            done, cur = cur, stack.pop()
            cur.append(done)
        else:
            cur.append(t[1:-1] if t.startswith('"') else t)
    return cur


def find(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def tool_kicad_symbol_pins(a):
    share = kicad_share()
    if not share:
        return {"error": "KiCad libraries not found; set KICAD_DIR"}
    lib, name = a["symbol"].split(":")
    path = os.path.join(share, "symbols", lib + ".kicad_sym")
    if not os.path.isfile(path):
        return {"error": f"no library {lib}"}
    txt = open(path, encoding="utf-8").read()
    i = txt.find(f'(symbol "{name}"')
    if i < 0:
        return {"error": f"no symbol {name} in {lib}"}
    depth, j = 0, i
    while True:                       # slice out this symbol's balanced block
        c = txt[j]
        depth += (c == "(") - (c == ")")
        j += 1
        if depth == 0:
            break
    tree = parse_sexp(tokenize(txt[i:j]))[0]
    if find(tree, "extends"):
        return {"note": f"extends {find(tree, 'extends')[0][1]}: ask for that parent symbol"}
    pins = []

    def walk(n):
        for c in n:
            if isinstance(c, list) and c:
                if c[0] == "pin":
                    at = find(c, "at")[0]
                    hidden = any(x == "hide" or (isinstance(x, list) and x and x[0] == "hide" and x[-1] != "no") for x in c)
                    pins.append(dict(number=find(c, "number")[0][1], name=find(c, "name")[0][1], type=c[1], x=at[1], y=at[2], hidden=hidden))
                else:
                    walk(c)
    walk(tree)
    stacked = {}
    for p in pins:
        stacked.setdefault((p["x"], p["y"]), []).append(p["number"])
    return dict(symbol=a["symbol"], pins=pins, hidden=[p["number"] for p in pins if p["hidden"]],
                stacked=[v for v in stacked.values() if len(v) > 1], altium_safe=not any(p["hidden"] for p in pins) and not any(len(v) > 1 for v in stacked.values()))


def tool_kicad_footprint_find(a):
    share = kicad_share()
    if not share:
        return {"error": "KiCad libraries not found; set KICAD_DIR"}
    q = a["query"].lower()
    out = []
    for d in sorted(glob.glob(os.path.join(share, "footprints", "*.pretty"))):
        lib = os.path.basename(d)[:-7]
        for f in os.listdir(d):
            if q in f.lower():
                out.append(f"{lib}:{f[:-10]}")
    return out[:200] or ["no match"]


TOOLS = {
    "kb_list_parts": (tool_kb_list_parts, "List every verified part in the knowledge base.", {}),
    "kb_get_part": (tool_kb_get_part, "Full verified record for a part id or MPN fragment (pinout, footprint, circuit values, gotchas).",
                    {"id": {"type": "string"}}),
    "kb_search": (tool_kb_search, "Search parts and lessons learned (all words must match).", {"query": {"type": "string"}}),
    "kb_lessons": (tool_kb_lessons, "Lessons-learned sections, optionally only those mentioning a keyword.", {"keyword": {"type": "string"}}),
    "kb_footprint": (tool_kb_footprint, "Text of a verified custom footprint (.kicad_mod) from the knowledge base.", {"name": {"type": "string"}}),
    "kicad_symbol_pins": (tool_kicad_symbol_pins, "Pins of an installed KiCad symbol 'Lib:Name', flagging hidden/stacked pins that Altium drops.",
                          {"symbol": {"type": "string"}}),
    "kicad_footprint_find": (tool_kicad_footprint_find, "Find installed KiCad footprints by name fragment.", {"query": {"type": "string"}}),
}


def schema(props):
    return {"type": "object", "properties": props, "required": [k for k in props if k not in ("keyword",)]}


def handle(msg):
    m, i = msg.get("method"), msg.get("id")
    if m == "initialize":
        return {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}}, "serverInfo": {"name": "pcb-kb", "version": "1.0"}}
    if m == "ping":
        return {}
    if m == "tools/list":
        return {"tools": [{"name": n, "description": d, "inputSchema": schema(p)} for n, (_, d, p) in TOOLS.items()]}
    if m == "tools/call":
        p = msg.get("params", {})
        name, args = p.get("name"), p.get("arguments") or {}
        if name not in TOOLS:
            return {"isError": True, "content": [{"type": "text", "text": f"unknown tool {name}"}]}
        try:
            res = TOOLS[name][0](args)
            text = res if isinstance(res, str) else json.dumps(res, indent=1, ensure_ascii=False)
            return {"content": [{"type": "text", "text": text}]}
        except Exception as e:      # tool errors are reported, never raised
            return {"isError": True, "content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}]}
    return None


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "id" not in msg:            # notification
            continue
        res = handle(msg)
        out = {"jsonrpc": "2.0", "id": msg["id"]}
        if res is None:
            out["error"] = {"code": -32601, "message": f"method not found: {msg.get('method')}"}
        else:
            out["result"] = res
        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
