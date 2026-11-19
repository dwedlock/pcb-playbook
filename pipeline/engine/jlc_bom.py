"""One line per LCSC part number in a JLC assembly BOM (docs/02 section 59).

    python jlc_bom.py merge <bom.csv> [--out <path>]      merge in place (or write --out)
    python jlc_bom.py check <bom.csv>                     exit 1 if a part number is on more than one fitted line

The Fabrication Toolkit groups BOM lines by value and footprint, so two lines can carry the same LCSC part: "1uF 50V"
and "1uF 16V" both picked as C15849, or six switches with their own labels. JLC's parts page (2026-11) shows such
lines as one merged group, leaves every line of it unselected with a quantity of 0 and a warning, and an order placed
like that leaves those parts off the board (cs_probe: 11 part numbers on 28 lines, 105 parts). Merging fixes it at the
source: each part number gets one line with every designator, the summed quantity and its distinct values and
footprints joined by " / ". Lines without a part number and DNP lines are left as they are, in place; a merged line
takes the place of its group's first line. The file keeps its encoding (UTF-8 with or without a byte-order mark),
its line ends and its quoting."""
import csv
import io
import re
import sys

DNP = {"DNP", "DNF", "NF", "NC"}


def _natural(ref):
    m = re.match(r"([A-Za-z_]*)(\d*)(.*)", ref)
    return (m.group(1), int(m.group(2)) if m.group(2) else -1, m.group(3))


def _read(path):
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    eol = "\r\n" if "\r\n" in text else "\n"
    rows = list(csv.reader(io.StringIO(text, newline="")))
    return rows, bom, eol


def _cols(hdr):
    low = [h.strip().lower() for h in hdr]

    def find(*names):
        for n in names:
            for i, h in enumerate(low):
                if h == n:
                    return i
        for n in names:
            for i, h in enumerate(low):
                if n in h:
                    return i
        raise SystemExit(f"jlc_bom: no {names[0]} column in {hdr}")
    return (find("designator", "reference"), find("footprint", "package"), find("quantity", "qty"),
            find("value", "comment"), find("lcsc part #", "lcsc", "jlcpcb part #"))


def fitted(row, c):
    return row[c[4]].strip() != "" and row[c[3]].strip().upper() not in DNP


def duplicates(rows):
    """{part number: [row indices]} for every part number on more than one fitted line (header excluded)."""
    c = _cols(rows[0])
    seen = {}
    for i, r in enumerate(rows[1:], 1):
        r += [""] * (len(rows[0]) - len(r))
        if fitted(r, c):
            seen.setdefault(r[c[4]].strip(), []).append(i)
    return {k: v for k, v in seen.items() if len(v) > 1}


def merge_rows(rows):
    """The rows with every repeated part number on one line; returns (rows, {part: (lines, parts)})."""
    hdr = rows[0]
    c = _cols(hdr)
    dup = duplicates(rows)
    first = {v[0]: k for k, v in dup.items()}
    drop = {i for v in dup.values() for i in v[1:]}
    out, report = [hdr], {}

    def distinct(vals):
        seen = []
        for v in vals:
            v = v.strip()
            if v and v not in seen:
                seen.append(v)
        return " / ".join(seen)
    for i, r in enumerate(rows[1:], 1):
        if i in drop:
            continue
        if i not in first:
            out.append(r)
            continue
        group = [rows[j] for j in dup[first[i]]]
        refs = sorted({x.strip() for g in group for x in g[c[0]].split(",") if x.strip()}, key=_natural)
        qty = sum(int(g[c[2]]) for g in group)
        if qty != len(refs):
            raise SystemExit(f"jlc_bom: {first[i]} quantity {qty} but {len(refs)} designators")
        m = list(r)
        m[c[0]] = ", ".join(refs)
        m[c[1]] = distinct(g[c[1]] for g in group)
        m[c[2]] = str(qty)
        m[c[3]] = distinct(g[c[3]] for g in group)
        out.append(m)
        report[first[i]] = (len(group), qty)
    return out, report


def write(path, rows, bom, eol):
    buf = io.StringIO(newline="")
    csv.writer(buf, lineterminator=eol).writerows(rows)
    open(path, "wb").write((b"\xef\xbb\xbf" if bom else b"") + buf.getvalue().encode("utf-8"))


def main(argv):
    if len(argv) < 2 or argv[0] not in ("merge", "check"):
        raise SystemExit(__doc__)
    path = argv[1]
    rows, bom, eol = _read(path)
    if argv[0] == "check":
        dup = duplicates(rows)
        for k, v in sorted(dup.items()):
            print(f"  {k}: {len(v)} lines ({', '.join(rows[i][0] for i in v)})")
        print(f"jlc_bom check: {len(dup)} part number(s) on more than one line" + (" FAIL" if dup else ": PASS"))
        return 1 if dup else 0
    out = argv[argv.index("--out") + 1] if "--out" in argv else path
    merged, report = merge_rows(rows)
    write(out, merged, bom, eol)
    lines = sum(n for n, _ in report.values())
    parts = sum(q for _, q in report.values())
    print(f"jlc_bom merge: {len(report)} part number(s) were on more than one line ({lines} lines, {parts} parts), "
          f"now one line each; {len(rows) - 1} lines -> {len(merged) - 1}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
