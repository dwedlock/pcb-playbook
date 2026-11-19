"""route_fr's DSN rewriting, without Freerouting (list 11 item 22): KiCad's Default class reaches the DSN as Dflt, never
as kicad_default (Freerouting 2.5 maps a class of that name onto its own default class, clearance class 1, at 140 um),
in the classes and in every class_class rule; canonical_order gives the same text for the same copper in any order.

    <kicad python> test_route_fr.py"""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import route_fr as RF                                          # noqa: E402

DSN = """(pcb test
  (structure
    (layer F.Cu
      (type signal)
    )
    (boundary (path pcb 0  0 0  90000 0  90000 70000  0 70000  0 0))
    (keepout "" (polygon F.Cu 0  5000 5000  6000 5000  6000 6000))
    (keepout "" (polygon F.Cu 0  1000 1000  2000 1000  2000 2000))
  )
  (network
    (net GND
      (pins U1-1)
    )
    (class kicad_default "" GND /VSYS /NOT_IN_ANY_CLASS
      (circuit
        (use_via "Via[0-5]_450:200_um")
      )
      (rule
        (width 127)
        (clearance 127)
      )
    )
  )
  (wiring
%s
  )
)
"""
W1 = "    (wire (path F.Cu 200  10000 10000  20000 10000  20000 20000)(net GND)(type protect))"
W2 = "    (wire (path F.Cu 200  5000 0  0 0)(net GND)(type protect))"


def test_default_class_name():
    txt = DSN % "\n".join((W1, W2))
    out, cls = RF.classes(txt, {"F.Cu": "F.Cu"}, "Via[0-5]_450:200_um", ["F.Cu"])
    assert "kicad_default" in cls, cls                     # the nets with no class are counted under KiCad's name
    assert "kicad_default" not in out, "the DSN still names a class kicad_default"
    assert f"(class {RF.DSN_DEFAULT} " in out, "no Dflt class in the DSN"
    cc = [ln for ln in out.split("\n") if "(class_class" in ln]
    assert cc and all("kicad_default" not in ln for ln in cc), cc
    assert any(RF.DSN_DEFAULT in ln for ln in cc), cc
    print(f"ok   Default written as {RF.DSN_DEFAULT} ({len(cls)} classes, {len(cc)} class_class rules, no kicad_default)")


def test_canonical_order():
    a = RF.canonical_order(DSN % "\n".join((W1, W2)))
    k1 = '    (keepout "" (polygon F.Cu 0  5000 5000  6000 5000  6000 6000))\n'
    k2 = '    (keepout "" (polygon F.Cu 0  1000 1000  2000 1000  2000 2000))\n'
    swapped = (DSN % "\n".join((W2, W1))).replace(k1 + k2, k2 + k1)   # KiCad writes keepouts together, in UUID order
    assert swapped != DSN % "\n".join((W1, W2)) and k2 + k1 in swapped
    b = RF.canonical_order(swapped)
    assert a == b, "the same copper in another order gave another DSN"
    wires = [ln for ln in a.split("\n") if ln.strip().startswith("(wire")]
    assert len(wires) == 3, wires                          # the 3-point wire is split into two segments
    assert "(path F.Cu 200  0 0  5000 0)" in a, "a segment is not written from its lower end"
    print(f"ok   canonical order: same text for the swapped wiring and keepouts, {len(wires)} single-segment wires")


if __name__ == "__main__":
    test_default_class_name()
    test_canonical_order()
    print("PASS: test_route_fr")
