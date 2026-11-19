"""Filled-and-capped vias (VIPPO) in the board's exposed pads, as n x n arrays: board.VIPPO_ARRAY = (n, pitch mm) for
every board.VIPPO_PAD pad, or rows (role, pad, n, pitch), one per pad (power_stage.vippo_specs), for a routed gate B
(pcb.py gate_b_routed; the planes recipe places them in power_stage.py). A board without VIPPO_ARRAY is left untouched (not even saved). Run with KiCad's python."""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board  # noqa: E402
import power_stage as PS  # noqa: E402


def main():
    if not PS.vippo_specs():
        print("VIPPO: no board.VIPPO_ARRAY pads, nothing to place")
        return
    b = load_board(PS.DST)
    print(f"VIPPO: {PS.vippo_array(b)} vias in all")
    save_board(PS.DST, b)
    print("saved", PS.DST)


if __name__ == "__main__":
    main()
