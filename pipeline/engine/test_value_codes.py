"""Tests for value_codes.py (a typed-in order code must be the part its value says). No network: the fab's records
are given here.
    python test_value_codes.py        (pcb.py test runs it)"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

R1K = {"package": "0402", "description": "-55℃~+155℃ 1kΩ 50V 62.5mW Thick Film Resistor ±1% ±100ppm/℃ 0402 Chip Resistor"}
C100N = {"package": "0402", "description": "16V 100nF X7R ±10% 0402 Multilayer Ceramic Capacitors MLCC - SMD/SMT ROHS"}
R4M7 = {"package": "0603", "description": "4.7MΩ 100mW ±1% 0603 Chip Resistor"}
R10M = {"package": "2512", "description": "10mΩ 1W ±1% 2512 Current Sense Resistor"}
NODESC = {"package": "0402", "description": "Chip Resistor - Surface Mount ROHS"}

n = 0


def check(cond, what):
    global n
    assert cond, what
    n += 1
    print("ok  ", what)


def main():
    import value_codes as V
    check(V.desc_ohms(R1K["description"]) == 1000.0, "1 kilohm read from the fab's description")
    check(V.desc_ohms(R4M7["description"]) == 4.7e6 and abs(V.desc_ohms(R10M["description"]) - 0.01) < 1e-9,
          "megohm and milliohm are told apart")
    check(abs(V.desc_farads(C100N["description"]) - 1e-7) < 1e-12 and V.desc_volts(C100N["description"]) == 16.0,
          "capacitance and voltage rating read from the description")
    check(V.judge("R", "1k", "0402", R1K) == [], "1k with the 1k part's code passes")
    bad = V.judge("R", "1.1k", "0402", R1K)
    check(bad and "1000 ohm" in bad[0], "1.1k with the 1k part's code fails (the cold-start trial's mistake)")
    check(V.judge("R", "10m 1%", "2512", R10M) == [] and V.judge("R", "10mR", "2512", R10M) == [] and
          V.judge("R", "10R", "2512", R10M), "a shunt's milliohm value ('10m 1%') is not read as ohms")
    check(V.judge("R", "1k 1%", "0603", R1K), "a 0603 footprint with a 0402 part's code fails")
    check(V.judge("C", "100nF 16V", "0402", C100N) == [], "100nF 16V with its own code passes")
    check(V.judge("C", "1uF 16V", "0402", C100N), "1uF with the 100nF part's code fails")
    check(V.judge("C", "100nF 25V", "0402", C100N), "a 25 V value with a 16 V part's code fails")
    check(V.judge("R", "1k", "0402", NODESC) is None, "a description with no value is not checked, never passed")
    two = V.same_code([("R1", "R", "1k", "0402", "C11702"), ("R2", "R", "1.1k", "0402", "C11702"),
                       ("R3", "R", "1k", "0402", "C11702")])
    check(len(two) == 1 and "R2" in two[0], "two values on one order code fail with no network")
    print(f"test_value_codes: all passed ({n})")


if __name__ == "__main__":
    main()
