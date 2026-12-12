"""Tests for arrival.py's board-independent parts (any Python 3 with numpy; no KiCad needed).

    python test_arrival.py

Covers: meter and part value parsing, the resistor-only DC network (dividers, 0R links, inductors, DNP and the owner's
fit list), "fitted on arrival" from a fab BOM, the orphan rule that found mother_hat rev B's R3 and R18, bare net
names in inspect.json, and scoring a readings file for two boards.
"""
import json
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arrival as A  # noqa: E402


def part(ref, value, nets, dnp=False, nobom=False, fpid="Resistor_SMD:R_0402"):
    return dict(ref=ref, value=value, dnp=dnp, nobom=nobom, fpid=fpid,
                pads=[dict(num=str(i + 1), net=n) for i, n in enumerate(nets)])


def cfg_of(**kw):
    c = dict(gnd=["GND"], not_fitted={}, fit_before_power={})
    c.update(kw)
    return c


def test_values():
    v = A.parse_value
    assert v("51.2k") == 51200 and v("4k7") == 4700 and v("1.2M") == 1.2e6
    assert math.isinf(v("OL")) and math.isinf(v(">20M")) and math.isinf(v("open"))
    assert abs(v("18mA", "v") - 0.018) < 1e-12 and v("5.13V", "v") == 5.13 and v("0.52", "v") == 0.52
    assert v("garbage") is None
    r = A.resistor_ohms
    assert r("10k 1%") == 10000 and r("41.2k") == 41200 and r("0R") == 0 and abs(r("5m 1%") - 0.005) < 1e-12
    assert r("2R2") == 2.2 and r("100") == 100 and r("DNP") is None


def test_divider_and_links():
    # +5V -> L1 -> +5V_OUT -> R1 10k -> FB -> R2 10k -> GND, and a 0R link joining +5V_OUT and +5V_ALT
    model = dict(parts={
        "L1": part("L1", "1uH", ["+5V", "+5V_OUT"], fpid="Inductor_SMD:L_1210"),
        "R1": part("R1", "10k 1%", ["+5V_OUT", "FB"]),
        "R2": part("R2", "10k 1%", ["FB", "GND"]),
        "R3": part("R3", "0R", ["+5V_OUT", "+5V_ALT"]),
        "R4": part("R4", "10k", ["+5V", "GND"], dnp=True),          # DNP: open
        "R5": part("R5", "1k", ["+5V", "GND"]),                     # on the owner's fit list: open on arrival
    })
    cfg = cfg_of(not_fitted={"R5": "the owner fits it"})
    U, edges, notes, joins = A.dc_network(model, cfg, "arrival")
    assert U.find("+5V") == U.find("+5V_OUT") == U.find("+5V_ALT"), "inductor and 0R link join their nets"
    assert abs(A.effective_resistance(U, edges, "+5V", "GND") - 20000) < 1, "R1 + R2 only"
    Uf, ef, _, _ = A.dc_network(model, cfg, "full")
    r = A.effective_resistance(Uf, ef, "+5V", "GND")
    assert abs(r - 1 / (1 / 20000 + 1 / 1000)) < 1, f"full board adds R5 in parallel: {r}"
    model["parts"]["R2"]["dnp"] = True                              # bottom resistor missing: no path
    U, edges, _, _ = A.dc_network(model, cfg, "arrival")
    assert math.isinf(A.effective_resistance(U, edges, "+5V", "GND"))


def test_fab_bom_and_fit_before_power():
    with tempfile.TemporaryDirectory() as d:
        bom = os.path.join(d, "jlc_bom.csv")
        with open(bom, "w", encoding="utf-8") as f:
            f.write('Comment,Designator,Footprint,LCSC\n10k,"R1,R2",0402,C25744\n1uH,L1,1210,C1\n')
        refs = A.read_fab_bom(bom)
    assert refs == {"R1", "R2", "L1"}
    cfg = cfg_of(_fab_refs=refs, fit_before_power={"R18": "BOM missed it"})
    assert A.fitted(part("R1", "10k", ["A", "B"]), cfg)
    assert not A.fitted(part("R7", "10k", ["A", "B"]), cfg), "not in the fab BOM: not fitted on arrival"
    r18 = part("R18", "10k", ["FB", "GND"])
    assert not A.fitted(r18, cfg) and A.fitted(r18, cfg, "power"), "fit-before-power parts count from first power on"
    assert not A.fitted(part("TP1", "", ["A"], nobom=True), cfg_of())


def test_orphans():
    """mother_hat rev B: R3 and R18 fitted in the design, in neither the JLC BOM nor the owner's list."""
    parts = {r: part(r, "10k 1%", ["A", "B"]) for r in ("R1", "R3", "R10", "R18", "U10", "TP1")}
    parts["R10"]["dnp"] = True
    parts["TP1"]["nobom"] = True
    model = dict(parts=parts)
    unknown, orphans = A.fab_bom_problems(model, cfg_of(_fab_refs={"R1", "R99"}, not_fitted={"U10": "owner"}))
    assert orphans == ["R3", "R18"] and unknown == ["R99"], (orphans, unknown)
    _, orphans = A.fab_bom_problems(model, cfg_of(_fab_refs={"R1"}, not_fitted={"U10": "owner"},
                                                  fit_before_power={"R3": "x", "R18": "y"}))
    assert orphans == [], "on the owner's fit-before-power list: not orphans"
    assert A.fab_bom_problems(model, cfg_of(_fab_refs=None)) == ([], [])


def test_resolve_names():
    local = "/BAT_CONN"                       # Eeschema's spelling of a local net; inspect.json says BAT_CONN
    nets = {"GND", local, "3V3", "/X/VSYS", "VSYS"}
    cfg = cfg_of(pairs=[["BAT_CONN", "3V3"]], net_notes={"BAT_CONN": "n"},
                 power=[dict(expect={"BAT_CONN": [3.7, 3.9], "VSYS": "off", "NOPE": "off"}, probe_at={"BAT_CONN": "F1.1"})])
    A.resolve_names(cfg, nets)
    assert cfg["pairs"] == [[local, "3V3"]] and local in cfg["net_notes"]
    exp = cfg["power"][0]["expect"]
    assert local in exp and "VSYS" in exp and "NOPE" in exp, exp     # exact name wins; unknown names stay
    assert cfg["power"][0]["probe_at"] == {local: "F1.1"}


def test_score_two_boards():
    data = dict(board="t", probes=[dict(id="P1", net="+5V", r_expect=20000.0, short_below=5.0),
                                   dict(id="P2", net="+3V3", r_expect=None, short_below=5.0)],
                pairs=[dict(id="X1", r_expect=None)],
                vchecks=[dict(id="V1", net="+5V", kind="range", range=[4.95, 5.3]),
                         dict(id="V2", net="+3V3", kind="off", range=[None, None])],
                power_steps=[dict(idle=dict(id="I1", range=[0.002, 0.08]))])
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "arrival"))
        with open(os.path.join(d, "arrival", "arrival.json"), "w") as f:
            json.dump(data, f)
        rd = os.path.join(d, "readings.txt")
        with open(rd, "w") as f:
            f.write("board 1\nP1 19.8k\nP2 OL\nX1 OL\nV1 5.12\nV2 0.01\nI1 18mA\nP1b OL\n"
                    "board 2\nP1 18.9k  # second board\nP2 OL\n")
        worst, rows = A.score(d, rd)
        assert worst == "PASS", rows
        with open(rd, "w") as f:
            f.write("board 1\nP1 31k\nV1 4.2\nI1 120\nboard 2\nP1 1.2\nP9 3\n")
        worst, rows = A.score(d, rd)
    got = {(b, c): v for b, c, _, v, _ in rows}
    assert got[("1", "P1")] == "CHECK", "above the resistors alone: a resistor is missing"
    assert got[("1", "V1")] == "FAIL" and got[("1", "I1")] == "FAIL"
    assert got[("2", "P1")] == "FAIL", "under 5 ohm is a short"
    assert got[("2", "P9")] == "?" and got[("all", "P1")] == "CHECK" and worst == "FAIL"


def test_measured_ohm_overrides_resistor_model():
    """A rail whose chips load it well below its resistors (demo5v rev B's 3.3 V rails, 2026-12-11: 2.56k from the
    resistors, 220 and 270 ohm on two good boards) takes its range from the boards once they are measured."""
    p = dict(id="P3", net="+3V3", r_expect=2556.0, short_below=5.0, measured=dict(ohm=[220.0, 270.0], note="x"))
    assert A.verdict_r(p, 240)[0] == "PASS"
    assert A.verdict_r(p, 100)[0] == "CHECK" and A.verdict_r(p, 900)[0] == "CHECK"
    assert A.verdict_r(p, 2)[0] == "FAIL"
    assert "measured on good boards" in A.pass_text(p)
    q = dict(p, measured=None)
    assert A.verdict_r(q, 240)[0] == "CHECK", "without a measurement the resistor model still asks for a comparison"


def test_score_follows_measured_input():
    """mother_hat rev B board 1 (2026-11-13): a 12 V brick at 12.19 V failed V1 to V5 against 12.0 V ranges. A step that
    names its input moves the ranges of the rails that follow the input; regulated rails keep theirs."""
    data = dict(board="t", probes=[], pairs=[],
                vchecks=[dict(id="V1", step=1, net="+12V", kind="range", range=[11.9, 12.1]),
                         dict(id="V2", step=1, net="SYS", kind="range", range=[11.4, 12.1]),
                         dict(id="V3", step=1, net="+5V", kind="range", range=[4.95, 5.3])],
                power_steps=[dict(n=1, idle=None, checks=["V1", "V2", "V3"], input="V1")])
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "arrival"))
        with open(os.path.join(d, "arrival", "arrival.json"), "w") as f:
            json.dump(data, f)
        rd = os.path.join(d, "readings.txt")
        with open(rd, "w") as f:
            f.write("V1 12.19\nV2 12.17\nV3 5.31\n")
        worst, rows = A.score(d, rd)
        got = {c: v for _, c, _, v, _ in rows}
        assert got["V1"] == "PASS" and got["V2"] == "PASS", rows
        assert got["V3"] == "FAIL", "a regulated rail keeps its own range"
        with open(rd, "w") as f:
            f.write("V1 13.5\nV2 13.4\n")              # supply more than 5 % off: judged as written
        worst, rows = A.score(d, rd)
        assert {c: v for _, c, _, v, _ in rows} == {"V1": "FAIL", "V2": "FAIL"}, rows
        data["power_steps"][0].pop("input")              # no input named: old behaviour
        with open(os.path.join(d, "arrival", "arrival.json"), "w") as f:
            json.dump(data, f)
        with open(rd, "w") as f:
            f.write("V1 12.19\n")
        worst, rows = A.score(d, rd)
        assert rows[0][3] == "FAIL", rows


if __name__ == "__main__":
    bad = 0
    for name, t in list(globals().items()):
        if name.startswith("test_") and callable(t):
            try:
                t()
                print("ok", name)
            except AssertionError as e:
                bad += 1
                print("FAIL", name, e)
    sys.exit(1 if bad else 0)
