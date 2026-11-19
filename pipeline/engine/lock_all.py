"""Gate B: every track, via and copper zone locked (list 9 F: the gate B package says what is locked from here on; the
fan-out, patches, joins and pours left their copper unlocked). The routing stage only adds copper round it. Run with
KiCad's python on the gate B board, before the DRC and freeze-b (both boards: cs_io through run.py)."""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import power_stage as PS                                      # noqa: E402


def main():
    b = load_board(PS.DST)
    n = 0
    for t in b.GetTracks():
        if not t.IsLocked():
            t.SetLocked(True); n += 1
    for z in b.Zones():
        if not z.GetIsRuleArea() and not z.IsLocked():
            z.SetLocked(True); n += 1
    save_board(PS.DST, b)
    print(f"lock_all: {n} item(s) locked; every track, via and copper zone on {os.path.basename(PS.DST)} is locked")


if __name__ == "__main__":
    main()
