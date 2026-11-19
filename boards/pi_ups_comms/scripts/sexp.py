"""Minimal S-expression reader/writer for KiCad files."""
import re

_tok = re.compile(r'\s*(\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+)')


class Sym(str):
    """Bare (unquoted) atom."""


def parse(text):
    stack, cur = [], []
    for m in _tok.finditer(text):
        t = m.group(1)
        if t == "(":
            stack.append(cur)
            cur = []
        elif t == ")":
            done, cur = cur, stack.pop()
            cur.append(done)
        elif t.startswith('"'):
            cur.append(t[1:-1])   # keep KiCad escapes verbatim
        else:
            cur.append(Sym(t))
    return cur[0]


def dump(node, indent=0):
    if not isinstance(node, list):
        if isinstance(node, Sym):
            return str(node)
        if isinstance(node, (int, float)):
            return fmt_num(node)
        return '"' + str(node) + '"'   # strings are stored pre-escaped
    tab = "\t" * indent
    if not any(isinstance(c, list) for c in node):
        return tab + "(" + " ".join(dump(c) for c in node) + ")"
    # atoms before the first sub-list share the opening line; later atoms keep their position
    first = next(i for i, c in enumerate(node) if isinstance(c, list))
    out = tab + "(" + " ".join(dump(c) for c in node[:first])
    for c in node[first:]:
        out += "\n" + (dump(c, indent + 1) if isinstance(c, list) else "\t" * (indent + 1) + dump(c))
    return out + "\n" + tab + ")"


def fmt_num(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def find(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def first(node, key):
    r = find(node, key)
    return r[0] if r else None
