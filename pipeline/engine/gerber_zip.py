"""Check the Gerber zip the fab will get: every layer is in it, and each one carries something.

    python gerber_zip.py <zip> <copper layer count> [--no-paste]

mother_hat rev A came back from the fab with bare copper pads: a layer did not carry across in the Altium hand-off, and
nothing read the zip before the order (docs/02 section 54). This reads the zip by its Protel extensions (what the
Fabrication Toolkit and KiCad's own plotter write) and fails on:
  - a missing outer copper, solder mask, silkscreen, outline or plated drill file, or a missing inner layer for the
    board's copper count (.g1 to .g<n-2>)
  - a missing top paste file when the board is assembled (--no-paste for a bare-board order)
  - a copper or outline file that draws nothing, and a solder mask with no openings (a mask Gerber with no flash or
    region leaves every pad on that side covered, or tells the fab nothing about where its finish goes)
Exit 0 when the zip is complete; 1 with one line per problem.
"""
import os
import re
import sys
import zipfile

OUTER = {".gtl": "top copper", ".gbl": "bottom copper", ".gts": "top solder mask", ".gbs": "bottom solder mask",
         ".gto": "top silkscreen", ".gbo": "bottom silkscreen"}
OUTLINE = (".gm1", ".gko", ".gm", ".gml")
DRAWS = re.compile(rb"D0?[13]\*|G36\*")          # a draw (D01), a flash (D03) or a region (G36)
OPENS = re.compile(rb"D0?3\*|G36\*")             # mask openings are flashes or regions


def layers(names):
    """{extension: file name} for the Gerber and drill files in a zip's name list (directories and maps left out)."""
    out = {}
    for n in names:
        if n.endswith("/") or "drl_map" in n or n.endswith(".gbrjob"):
            continue
        base = os.path.basename(n).lower()
        ext = os.path.splitext(base)[1]
        if ext == ".drl":
            ext = ".npth.drl" if "npth" in base else ".pth.drl"
        out.setdefault(ext, n)
    return out


def check(path, copper, paste=True):
    """Problems with the Gerber zip at path for a board with `copper` copper layers (an empty list when complete)."""
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        got = layers(names)
        need = dict(OUTER)
        need.update({f".g{i}": f"inner copper {i + 1}" for i in range(1, copper - 1)})
        if paste:
            need[".gtp"] = "top paste"
        bad = [f"no {what} ({ext})" for ext, what in need.items() if ext not in got]
        if not any(e in got for e in OUTLINE):
            bad.append("no board outline (.gm1 or .gko)")
        if ".pth.drl" not in got:
            bad.append("no plated drill file (PTH.drl)")
        extra = sorted(e for e in got if re.fullmatch(r"\.g\d+", e) and int(e[2:]) > copper - 2)
        if extra:
            bad.append(f"inner copper file(s) {extra} beyond a {copper}-layer board")
        for ext, what in list(OUTER.items()) + [(e, "inner copper") for e in got if re.fullmatch(r"\.g\d+", e)] + \
                [(e, "board outline") for e in OUTLINE if e in got]:
            if ext not in got or "silkscreen" in what:
                continue                            # an empty silkscreen is allowed (a side with no legend)
            data = z.read(got[ext])
            if "mask" in what:
                if not OPENS.search(data):
                    bad.append(f"{what} ({got[ext]}) has no openings: every pad on that side would be covered")
            elif not DRAWS.search(data):
                bad.append(f"{what} ({got[ext]}) draws nothing")
    return bad


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    path, copper = sys.argv[1], int(sys.argv[2])
    bad = check(path, copper, paste="--no-paste" not in sys.argv)
    for b in bad:
        print("FAIL", b)
    print(f"gerber zip {os.path.basename(path)}: " + ("complete" if not bad else f"{len(bad)} problem(s)"))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
