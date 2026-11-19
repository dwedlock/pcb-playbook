"""Move a board revision along its life cycle (designed -> ordered -> assembled -> tested) and stamp every part it uses.

    python tools/lib_board.py <board> <rev> <status> [--note "..."]
    python tools/lib_board.py --list

A part's status follows the furthest board that uses it, so "tested" on a board is what promotes its footprints and
symbols to proven. Going backwards is allowed (e.g. a board found faulty) and is logged.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib_common import BOARDS, BOARD_STATES, all_parts, part_path, save_json, load_json, today, log, part_status
import lib_catalog


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board", nargs="?")
    ap.add_argument("rev", nargs="?")
    ap.add_argument("status", nargs="?", choices=BOARD_STATES)
    ap.add_argument("--note", default="")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    boards = load_json(BOARDS, {})
    if a.list or not a.status:
        for b, revs in sorted(boards.items()):
            for r, v in sorted(revs.items()):
                print(f"{b} rev {r}: {v.get('status')} ({v.get('parts')} parts, synced {v.get('synced')})")
        return
    if a.board not in boards or a.rev not in boards[a.board]:
        sys.exit(f"{a.board} rev {a.rev} has never been synced; run lib_sync.py first")
    old = boards[a.board][a.rev].get("status")
    boards[a.board][a.rev]["status"] = a.status
    boards[a.board][a.rev].setdefault("history", []).append(dict(date=today(), status=a.status, note=a.note))
    save_json(BOARDS, boards)
    n = 0
    for pid, p in all_parts().items():
        touched = False
        for b in p.get("boards", []):
            if b["board"] == a.board and b["rev"] == a.rev:
                b["status"] = a.status
                touched = True
        if touched:
            p["status"] = part_status(p)
            save_json(part_path(pid), p)
            n += 1
    log([f"board {a.board} rev {a.rev}: {old} -> {a.status}", f"{n} parts updated", f"note: {a.note or '-'}"])
    lib_catalog.build()
    print(f"{a.board} rev {a.rev}: {old} -> {a.status}, {n} parts updated")


if __name__ == "__main__":
    main()
