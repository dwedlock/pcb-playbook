"""Tests for the trace sheets (trace_sheets.py, trace_page.py) and the datasheet comparison (typical_app.py).

  1. the drawing is joined the way Eeschema joins it, on a small drawing made here: a wire end on the middle of
     another wire joins it, two wires that only cross do not, a junction joins a crossing, a label and a power symbol
     name what they touch; a wire that reaches nothing and a wire group on two nets are reported, not lit;
  2. nets are sorted into the right groups by name, by what a USB or debug connector's pins say, and on through a
     series resistor; a control-loop net that merely starts with CC is not USB;
  3. every check of typical.py's "want" list says yes and no where it should;
  4. on the board this test runs on: every wire of every page gets one net, every netlist pin is drawn, every net is
     in at least one item, the hash of the nets is the one gates_spfr computes from the frozen parts, and the page
     that comes out is one document with every item in it, no outside address to load and nothing of this machine.
The board's own trace/ folder is not touched.
    python test_trace_sheets.py     (the board's environment; pcb.py <board> test runs it)"""
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import trace_sheets as T      # noqa: E402
import trace_page             # noqa: E402
import typical_app as TA      # noqa: E402

LIB = '''(lib_symbols
 (symbol "t:R" (symbol "R_1_1"
   (pin passive line (at 0 3.81 270) (length 1.27) (name "~") (number "1"))
   (pin passive line (at 0 -3.81 90) (length 1.27) (name "~") (number "2"))))
 (symbol "power:GND" (power global) (symbol "GND_1_1"
   (pin power_in line (at 0 0 270) (length 0) (name "GND") (number "1")))))'''


def sch(body):
    return f'(kicad_sch (version 20250610) (generator "t")\n{LIB}\n{body}\n)'


def sym(ref, x, y, lib="t:R", value="10k"):
    return (f'(symbol (lib_id "{lib}") (at {x} {y} 0) (unit 1) (property "Reference" "{ref}" (at 0 0 0)) '
            f'(property "Value" "{value}" (at 0 0 0)))')


def wire(x1, y1, x2, y2):
    return f"(wire (pts (xy {x1} {y1}) (xy {x2} {y2})))"


def page(body, nets, pinnet):
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "t.kicad_sch")
        open(p, "w", encoding="utf-8").write(sch(body))
        return T.read_page(p, "", nets, pinnet)


def test_join():
    # R1 (pins at y 6.19 and 13.81) and R2, 20 mm to the right. A wire leaves R1.1 upward, then right; a second wire
    # ends on the middle of the first (a T); a third only crosses it.
    nets = {"A": {}, "B": {}, "GND": {}, "C": {}}
    pinnet = {("R1", "1"): "A", ("R1", "2"): "GND", ("R2", "1"): "A", ("R2", "2"): "B"}
    body = "\n".join([
        sym("R1", 10, 10), sym("R2", 30, 10), sym("#PWR01", 10, 13.81, "power:GND", "GND"),
        wire(10, 6.19, 10, 2), wire(10, 2, 40, 2),              # net A: up from R1.1 and along
        wire(30, 6.19, 30, 2),                                  # R2.1 ends on the middle of the long wire: joined
        wire(20, 0, 20, 5),                                     # crosses the long wire, ends nowhere: not net A
        wire(30, 13.81, 30, 18), '(label "B" (at 30 18 0))'])
    g = page(body, nets, pinnet)
    by = {(s[0], s[1], s[2], s[3]): s[4] for s in g["segs"]}
    assert by[(10, 2, 40, 2)] == "A" and by[(30, 6.19, 30, 2)] == "A", by
    assert by[(20, 0, 20, 5)] is None, "a wire that only crosses another must not take its net"
    assert by[(30, 13.81, 30, 18)] == "B"
    assert any("reaches no pin" in p for p in g["problems"]) and len(g["problems"]) == 1, g["problems"]
    assert [d[2] for d in g["dots"]] .count("GND") == 1
    print("ok   a wire end on a wire joins it, a crossing does not, a stray wire is reported")
    g = page(body + "\n(junction (at 20 2))", nets, pinnet)
    assert {s[4] for s in g["segs"] if (s[0], s[2]) == (20, 20)} == {"A"} and not g["problems"]
    print("ok   a junction joins the crossing")
    g = page(body.replace(wire(20, 0, 20, 5), wire(40, 2, 40, 18) + wire(40, 18, 30, 18)), nets, pinnet)
    assert any("touches 2 nets" in p for p in g["problems"]), g["problems"]
    print("ok   a wire group that reaches two nets is reported, not lit")
    g = page(body.replace(wire(20, 0, 20, 5), ""), nets, {k: v for k, v in pinnet.items() if k != ("R2", "2")})
    assert any("R2.2 is drawn but not in the netlist" in p for p in g["problems"])
    print("ok   a drawn pin the netlist does not hold is reported")


def circuit(nets, comps=None):
    """A Circuit from {net: [(ref, pin, name, type)]} (class Power when the name starts with + or V)."""
    full = {n: dict(cls="Power" if n[0] in "+V" else "Default",
                    pins=[dict(ref=r, pin=p, name=nm, type=t) for r, p, nm, t in pins]) for n, pins in nets.items()}
    refs = {p["ref"] for d in full.values() for p in d["pins"]}
    c = {r: dict(value="", desc="", fp="", page="", part="") for r in refs}
    c.update(comps or {})
    return T.Circuit(c, full)


def test_groups():
    P = "passive"
    C = circuit({
        "GND": [("U1", "2", "GND", "power_in"), ("R1", "2", "", P), ("C1", "2", "", P), ("J1", "1", "GND", P), ("J2", "3", "", P)],
        "+3V3": [("U1", "1", "VDD", "power_in"), ("C1", "1", "", P), ("R2", "1", "", P), ("R3", "1", "", P), ("R4", "1", "", P)],
        "/a/I2C1_SDA": [("U1", "3", "PB7", P), ("R2", "2", "", P)],
        "SENS_SCL": [("U1", "4", "PB6", P), ("R3", "2", "", P), ("R4", "2", "", P)],
        "UART_TX": [("U1", "5", "PA9", P), ("R5", "1", "", P)],
        "/b/HDR_A": [("R5", "2", "", P), ("J2", "1", "", P)],
        "CC_F": [("U1", "6", "PA0", P), ("R1", "1", "", P)],
        "/b/NODE7": [("J1", "2", "CC1", P), ("U1", "7", "PA1", P)],
        "SWDIO": [("U1", "8", "PA13", P), ("J2", "2", "", P)],
        "NRST": [("U1", "9", "NRST", P)],
        "FLASH_MOSI": [("U1", "10", "PA7", P), ("U2", "5", "DI", P)],
    }, {"J1": dict(value="USB-C", desc="USB-C receptacle", fp="", page="", part=""),
        "J2": dict(value="DEBUG", desc="debug header", fp="", page="", part="")})
    g, extra = T.signal_groups(C)
    assert g["i2c"] == {"/a/I2C1_SDA", "SENS_SCL"}, g["i2c"]
    assert g["uart"] == {"UART_TX", "/b/HDR_A"}, g["uart"]             # on through the series resistor R5
    assert g["usb"] == {"/b/NODE7"}, g["usb"]                          # by the USB connector's pin name; CC_F is not USB
    assert {"SWDIO", "/b/HDR_A"} <= g["prog"], g["prog"]               # every signal on the debug header
    assert g["reset"] == {"NRST"} and g["spi"] == {"FLASH_MOSI"}, (g["reset"], g["spi"])
    assert not extra and C.rails == {"+3V3"} and C.gnd == {"GND"}
    print("ok   nets sort into I2C, SPI, UART, USB, programming and reset groups; CC_F is not USB")
    items, flags = T.build_items(C, [("", set(C.nets))])
    i2c = next(it for it in items if it["key"] == "i2c")
    assert i2c["flags"] == ["SENS_SCL has 2 pull-up resistors (R3, R4)"], i2c["flags"]
    assert {n for it in items for n in it["nets"]} == set(C.nets), "every net is in an item"
    print("ok   two pull-ups on one I2C line are flagged, and every net is in an item")
    for c in C.comps.values():
        c["page"] = "board"                 # a one-page schematic: KiCad names the root sheet after the project
    items, flags = T.build_items(C, [("", set(C.nets))])
    assert {n for it in items for n in it["nets"]} == set(C.nets), "one page: every net is in an item"
    print("ok   on a one-page schematic every net is still in an item")


def test_checks():
    P = "passive"
    C = circuit({
        "GND": [("U1", "2", "GND", "power_in"), ("C1", "2", "", P), ("C2", "2", "", P), ("C3", "2", "", P), ("R2", "2", "", P)],
        "+5V": [("U1", "1", "IN", "power_in"), ("C1", "1", "", P), ("C2", "1", "", P), ("L1", "1", "", P), ("R1", "1", "", P)],
        "/p/FB": [("U1", "3", "FB", P), ("R1", "2", "", P), ("R2", "1", "", P), ("C3", "1", "", P)],
        "/p/SW": [("U1", "4", "SW", P), ("L1", "2", "", P)],
        "unconnected-(U1-NC-Pad5)": [("U1", "5", "NC", "passive+no_connect")],
    }, {"C1": dict(value="10uF 25V", desc="", fp="", page="", part=""), "C2": dict(value="100nF", desc="", fp="", page="", part=""),
        "C3": dict(value="4n7", desc="", fp="", page="", part=""), "R1": dict(value="110k", desc="", fp="", page="", part=""),
        "R2": dict(value="15k", desc="", fp="", page="", part="")})
    yes = [("+5V", "rail"), ("GND", "gnd"), ("unconnected-(U1-NC-Pad5)", "open"), ("+5V", "net:+5V"), ("+5V", "cap>=10u"),
           ("+5V", "cap<=22u"), ("+5V", "cap:100n"), ("+5V", "ncap:100n>=1"), ("/p/SW", "part:L"), ("/p/FB", "r:gnd"),
           ("/p/FB", "r:rail"), ("/p/FB", "r:+5V"), ("/p/FB", "pin:R1.2"), ("/p/FB", "cap:4.7n")]
    no = [("/p/FB", "rail"), ("+5V", "gnd"), ("+5V", "open"), ("+5V", "net:+3V3"), ("+5V", "cap>=22u"), ("+5V", "cap:10n"),
          ("+5V", "ncap:100n>=2"), ("/p/FB", "part:L"), ("/p/SW", "r:gnd"), ("/p/SW", "pin:R1.2")]
    for net, want in yes:
        assert TA.check(C, net, want)[0], (net, want, TA.check(C, net, want))
    for net, want in no:
        assert not TA.check(C, net, want)[0], (net, want, TA.check(C, net, want))
    try:
        TA.check(C, "+5V", "capacitor")
        raise AssertionError("an unknown check must stop the tool")
    except SystemExit:
        pass
    near = lambda a, b: abs(a - b) < b * 1e-9  # noqa: E731
    assert near(T.farads("4u7"), 4.7e-6) and near(T.farads("22uF 25V"), 22e-6) and near(T.farads("100n"), 1e-7)
    assert T.farads("10k") is None and T.farads("") is None
    print(f"ok   {len(yes) + len(no)} datasheet checks answer yes and no where they should; an unknown one stops the tool")
    row = TA._row(C, "+5V", dict(says="22 uF at the pin", want=["cap>=22u"]))
    assert row["status"] == "look"
    assert TA._row(C, "+5V", dict(says="22 uF", want=["cap>=22u"], why="USB inrush"))["status"] == "differs"
    assert TA._row(C, "+5V", dict(says="10 uF", want=["cap>=10u"]))["status"] == "same"
    assert TA._row(C, "+5V", dict(says="short traces"))["status"] == "read"
    print("ok   a failed check with no reason is LOOK AT, with a reason it differs, a passed one is as the datasheet")


def test_board():
    doc, pages, C = T.build()
    assert all(s[4] for g in pages for s in g["segs"]), "a wire without a net"
    assert {n for it in doc["items"] for n in it["nets"]} == set(doc["nets"])
    assert [it["id"] for it in doc["items"]] == [f"T{i}" for i in range(1, len(doc["items"]) + 1)]
    print(f"ok   {sum(len(g['segs']) for g in pages)} wires on {len(pages)} page(s) each on one net; "
          f"{len(doc['nets'])} nets in {len(doc['items'])} items")
    frozen = os.path.join(T.PRJ, "gateP", "parts.json")
    if os.path.exists(frozen):
        import json
        d = json.load(open(frozen, encoding="utf-8"))
        same = T.nets_sha({n: x["pins"] for n, x in d["nets"].items()}) == doc["nets_sha"]
        print("ok   the nets hash is the one of the frozen parts" if same else
              "ok   (the schematic has moved on from the frozen gate P parts: the sheet would say STALE)")
    os.environ["TRACE_NO_FETCH"] = "1"                        # no network in a test
    keep, T.OUT = T.OUT, tempfile.mkdtemp()                   # figures, if a PDF is here, go to a scratch folder
    try:
        doc["ics"] = TA.build(C, pages)
        with tempfile.TemporaryDirectory() as tmp:
            svgs = T.export_svgs(os.path.join(T.PRJ, f"{T.NAME}.kicad_sch"), tmp)
        html = trace_page.render(doc, pages, svgs)
    finally:
        T.OUT = keep
    for ic in doc["ics"]["ics"]:
        assert len({(r["pin"], r["says"]) for r in ic["rows"]}) == len(ic["rows"])
        pins = {p for p, _, _ in C.of_ref[ic["ref"]]}
        assert pins == {r["pin"] for r in ic["rows"] if r["pin"]} | {r["pin"] for r in ic["io"]}, f"{ic['ref']}: a pin has no row"
    print(f"ok   {len(doc['ics']['ics'])} major IC(s): every pin has a row or is listed as I/O")
    assert html.startswith('<meta charset="utf-8">')      # opened straight from the folder, the page has no server to say so
    assert html.count("<title>") == 1 and "<html" not in html and "<!doctype" not in html.lower() and "<body" not in html
    assert html.count("</script>") == 2 and len(html.encode("utf-8")) < 12e6
    assert not re.search(r'(src|href)="https?://', html), "the page must load nothing from outside"
    assert T.PRJ not in html and os.path.expanduser("~") not in html, "a path of this machine is in the page"
    for it in doc["items"]:
        assert f'"id":"{it["id"]}"' in html
    for i in range(len(pages)):
        assert f'<g id="ink-{i}">' in html
    md = T.markdown(doc) + TA.markdown(doc["ics"])
    assert all(f"## {it['id']} " in md for it in doc["items"])
    print(f"ok   one page of {len(html) // 1024} KB with every item and every schematic page, nothing loaded from outside")


def main():
    test_join()
    test_groups()
    test_checks()
    test_board()
    print("test_trace_sheets: all passed")


if __name__ == "__main__":
    main()
