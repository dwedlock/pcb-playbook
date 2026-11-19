"""__NAME__'s own symbols (symdefs.SYMS): one entry per part type, pins exactly as the exact MPN's datasheet pin table
(number, name, electrical type), the default footprint and the datasheet. A board with many parts generates this file
from research/*.json with a make_symbols.py (board.SYMBOLS_BUILDER); a small board can keep it by hand.

    "AMS1117": dict(pins=[("1", "GND", "power_in"), ("2", "VO", "power_out"), ("3", "VI", "power_in")],
                    left=["3"], fp="Package_TO_SOT_SMD:SOT-223-3_TabPin2", ref="U",
                    ds="https://...", desc="AMS1117-3.3 1 A LDO (DS p.2: 1 GND/ADJ, 2 VOUT + tab, 3 VIN)"),
"""
SYMS = {}
