"""Tests for jlc_cpl.drop_models (run through pcb.py <board> test, which sets PCB_PROJECT).

easyeda2kicad points a footprint's 3D model at its own temporary output folder, which names the machine and is deleted
straight after: the cached copy keeps every pad and line and drops the (model ...) block, brackets inside its quoted
path included."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jlc_cpl as J  # noqa: E402

TMP = "/" + "tmp/cs_jlc_x(1)/lib.3dshapes/R0603.wrl"
FP = ('(module easyeda2kicad:R0603 (layer F.Cu)\n'
      '\t(pad 1 smd rect (at -0.8 0) (size 0.9 0.95) (layers F.Cu F.Paste F.Mask))\n'
      '\t(fp_line (start 0.80 0.40) (end -0.80 0.40) (layer F.CrtYd) (width 0.05))\n'
      f'\t(model "{TMP}"\n\t\t(offset (xyz 0 0 0))\n\t\t(scale (xyz 1 1 1))\n\t\t(rotate (xyz 0 0 270))\n\t)\n'
      ')\n')


def test_model_block_dropped():
    out = J.drop_models(FP)
    assert "(model" not in out and "cs_jlc_" not in out, out
    assert out.count("(") == out.count(")")
    assert out.endswith("(width 0.05))\n)\n"), out


def test_pads_and_lines_kept():
    out = J.drop_models(FP)
    assert "(pad 1 smd rect (at -0.8 0)" in out and "(fp_line (start 0.80 0.40)" in out


def test_no_model_unchanged():
    t = "(module a (pad 1 smd rect (at 0 0)))\n"
    assert J.drop_models(t) == t


def test_two_models():
    t = '(module a\n\t(model "a.wrl")\n\t(pad 1 smd rect)\n\t(model "b.step" (offset (xyz 0 0 0)))\n)\n'
    assert J.drop_models(t) == "(module a\n\t(pad 1 smd rect)\n)\n"


def test_escaped_quote_in_path():
    t = '(module a\n\t(model "odd \\" name).wrl" (offset (xyz 0 0 0)))\n\t(pad 1 smd rect)\n)\n'
    assert J.drop_models(t) == "(module a\n\t(pad 1 smd rect)\n)\n", J.drop_models(t)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("test_jlc_drop_models: all passed")
