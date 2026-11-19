"""Record or resolve a problem found with a library part (wrong pin, bad footprint, missing thermal pad, ...).

    python tools/lib_errata.py add <part-id> --board mother_hat --rev A --summary "..." [--detail "..."] [--found-by "..."]
    python tools/lib_errata.py resolve <ERR-id> --fix "..." --fixed-in "mother_hat rev B"
    python tools/lib_errata.py amend <ERR-id> [--summary "..."] [--detail "..."]   (corrects the record; the log keeps both)
    python tools/lib_errata.py list [--all]

An OPEN erratum sets the part's status to "errata", is listed in ERRATA.md and the catalog, and is printed as a warning by
every lib_sync of a board that uses the part, until it is resolved. Fix the source first (the project's footprint/symbol
generator), regenerate the board (lib_sync then picks up the corrected symbol/footprint), and only then resolve.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib_common import all_parts, part_path, save_json, today, log, part_status
import lib_catalog


def next_id(parts):
    n = 0
    for p in parts.values():
        for e in p.get("errata", []):
            try:
                n = max(n, int(e["id"].split("-")[1]))
            except (IndexError, ValueError):
                pass
    return f"ERR-{n + 1:03d}"


def find_part(parts, key):
    if key in parts:
        return key
    hits = [k for k in parts if key.lower() in k.lower()]
    if len(hits) == 1:
        return hits[0]
    sys.exit(f"part '{key}' {'is ambiguous: ' + ', '.join(hits) if hits else 'not found'}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("add")
    a1.add_argument("part")
    a1.add_argument("--board", required=True)
    a1.add_argument("--rev", required=True)
    a1.add_argument("--summary", required=True)
    a1.add_argument("--detail", default="")
    a1.add_argument("--found-by", default="")
    a2 = sub.add_parser("resolve")
    a2.add_argument("id")
    a2.add_argument("--fix", required=True)
    a2.add_argument("--fixed-in", required=True)
    a4 = sub.add_parser("amend")
    a4.add_argument("id")
    a4.add_argument("--summary", default="")
    a4.add_argument("--detail", default="")
    a3 = sub.add_parser("list")
    a3.add_argument("--all", action="store_true")
    a = ap.parse_args()
    parts = all_parts()

    if a.cmd == "list":
        for pid, p in parts.items():
            for e in p.get("errata", []):
                if a.all or e["status"] == "open":
                    print(f"{e['id']} [{e['status']}] {pid}: {e['summary']}")
        return

    if a.cmd == "amend":
        for pid, p in parts.items():
            for e in p.get("errata", []):
                if e["id"] == a.id:
                    old = {k: e[k] for k in ("summary", "detail")}
                    if a.summary:
                        e["summary"] = a.summary
                    if a.detail:
                        e["detail"] = a.detail
                    p.setdefault("history", []).append(dict(date=today(), event=f"erratum {a.id} amended"))
                    save_json(part_path(pid), p)
                    log([f"erratum {a.id} AMENDED on {pid}", f"was: {old}", f"now: summary={e['summary']} | detail={e['detail']}"])
                    print(f"{a.id} amended")
                    lib_catalog.build()
                    return
        sys.exit(f"{a.id} not found")

    if a.cmd == "add":
        pid = find_part(parts, a.part)
        p = parts[pid]
        e = dict(id=next_id(parts), status="open", date=today(), board=a.board, rev=a.rev, summary=a.summary,
                 detail=a.detail, found_by=a.found_by, fix="", fixed_in="", resolved="")
        p.setdefault("errata", []).append(e)
        p.setdefault("history", []).append(dict(date=today(), event=f"erratum {e['id']} opened: {a.summary}"))
        p["status"] = part_status(p)
        save_json(part_path(pid), p)
        log([f"erratum {e['id']} OPEN on {pid}", f"found on {a.board} rev {a.rev}: {a.summary}", f"detail: {a.detail or '-'}"])
        print(f"{e['id']} opened on {pid}")
    else:
        for pid, p in parts.items():
            for e in p.get("errata", []):
                if e["id"] == a.id:
                    if e["status"] != "open":
                        sys.exit(f"{a.id} is already {e['status']}")
                    e.update(status="resolved", fix=a.fix, fixed_in=a.fixed_in, resolved=today())
                    p.setdefault("history", []).append(dict(date=today(), event=f"erratum {a.id} resolved: {a.fix}"))
                    p["status"] = part_status(p)
                    save_json(part_path(pid), p)
                    log([f"erratum {a.id} RESOLVED on {pid}", f"fix: {a.fix}", f"fixed in: {a.fixed_in}"])
                    print(f"{a.id} resolved")
                    break
            else:
                continue
            break
        else:
            sys.exit(f"{a.id} not found")
    lib_catalog.build()


if __name__ == "__main__":
    main()
