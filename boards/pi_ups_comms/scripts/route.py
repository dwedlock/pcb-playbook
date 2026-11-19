"""Autoroute: GND fan-out -> DSN (+ keep-outs) -> Freerouting -> SES import -> pours, stitching, heat-pad vias, fill."""
import os
import re
import subprocess
import sys

import pcbnew
from fanout import fanout
import split_planes
from stitch import stitch, heat_vias
from preroute import preroute, restore
import gen_pcb
from gen_pcb import PLACE, BX0, BY0, W, H, K, LAYER_NAMES, ME_ANT_KEEP, BL_ANT_KEEP, HEAT, inside_board
import paths

PRJ = paths.PRJ
PCB = os.path.join(PRJ, "mother_hat.kicad_pcb")
RT = os.path.join(PRJ, "route")
# JAVA_EXE / FREEROUTING_JAR (playbook names) when set; else the owner's PC paths on Windows, java on PATH elsewhere
JAVA = os.environ.get("JAVA_EXE") or (r"C:\Program Files\Eclipse Adoptium\jre-25.0.4.101-hotspot\bin\java.exe" if os.name == "nt" else "java")
FR = os.environ.get("FREEROUTING_JAR") or (os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Programs\freerouting\freerouting.jar")
                                           if os.name == "nt" else "/opt/freerouting/freerouting-2.5.0.jar")
OUTER = (pcbnew.F_Cu, pcbnew.B_Cu)     # outer GND pours come off during routing (a B.Cu plane zone hangs the DSN export) and go back afterwards
TOP = LAYER_NAMES[pcbnew.F_Cu]
SIGNAL_LAYERS = (LAYER_NAMES[pcbnew.F_Cu], LAYER_NAMES[pcbnew.In2_Cu], LAYER_NAMES[pcbnew.In3_Cu])
PLANES = (LAYER_NAMES[pcbnew.In1_Cu], LAYER_NAMES[pcbnew.In4_Cu], LAYER_NAMES[pcbnew.B_Cu])   # GND: no signal routing
_gx, _gy = K(*PLACE["u_gnss"][:2])
GNSS = (_gx - 5.2, _gy - 5.2, _gx + 5.2, _gy + 5.2)          # keep-out inside the SAM-M10Q pad ring (KiCad mm)
ME_KEEP = [(*K(k[0], k[3]), *K(k[2], k[1])) for k in ME_ANT_KEEP + [BL_ANT_KEEP]]   # module antenna keep-outs (ME25LS03, BL5340PA), KiCad (x0, y0, x1, y1)
MIN_SIGNAL = 0.1        # only widen below the board minimum (widening Freerouting's 0.112 mm necks caused clearance errors)
HEAT_K = (BX0 + HEAT[0] - 0.4, BY0 + H - HEAT[3] - 0.4, BX0 + HEAT[2] + 0.4, BY0 + H - HEAT[1] + 0.4)   # KiCad mm
INSIDE = lambda x, y: inside_board(x - BX0, H - (y - BY0))


def patch_dsn(path):
    txt = open(path).read()
    for name in PLANES:   # GND planes: keep signals off them
        txt = re.sub(r"(\(layer " + re.escape(name) + r"\s+\(type )signal", r"\1power", txt)
    x0, y0, x1, y1 = (round(v * 1000) for v in GNSS)
    ko = (f'    (keepout "gnss" (rect {TOP} {x0} {-y1} {x1} {-y0}))\n'
          f'    (via_keepout "gnss_via" (rect {TOP} {x0} {-y1} {x1} {-y0}))\n')
    hx0, hy0, hx1, hy1 = (round(v * 1000) for v in HEAT_K)      # bare heat pad: no vias of any signal net inside the mask opening
    ko += f'    (via_keepout "heatpad" (rect {TOP} {hx0} {-hy1} {hx1} {-hy0}))\n'
    for i, k in enumerate(ME_KEEP):      # LoRa/BLE module PCB antenna: no copper on any layer
        x0, y0, x1, y1 = (round(v * 1000) for v in k)
        for layer in SIGNAL_LAYERS:
            ko += f'    (keepout "meant{i}{layer[:2]}" (rect {layer} {x0} {-y1} {x1} {-y0}))\n'
        ko += f'    (via_keepout "meantv{i}" (rect {TOP} {x0} {-y1} {x1} {-y0}))\n'
    txt = re.sub(r"(\n    \(via \")", "\n" + ko.rstrip("\n") + r"\1", txt, count=1)
    # J4's 1.7 mm pads (1.0 mm holes) seen 0.1 mm larger on the inner layers: JLC wants 0.30 mm from a via's hole to inner
    # through-hole pad copper (jlc_rules.py), i.e. 0.175 mm via copper to pad copper; the router keeps 0.13 + 0.05 = 0.18.
    # Freerouting 2.4.1 put an I2S_BCLK via 0.294 mm from J4 pad 18 on the 2026-10-30 run.
    for inner in PLANES[:2] + SIGNAL_LAYERS[1:]:
        txt = txt.replace(f"(shape (circle {inner} 1700))", f"(shape (circle {inner} 1800))")
    open(path, "w").write(txt)


def freeroute(b, passes, replace_tracks=False):
    dsn, ses = os.path.join(RT, "mother_hat.dsn"), os.path.join(RT, "mother_hat.ses")
    assert pcbnew.ExportSpecctraDSN(b, dsn)
    patch_dsn(dsn)
    if os.path.exists(ses):
        os.remove(ses)
    r = subprocess.run([JAVA, "-jar", FR, "-de", dsn, "-do", ses, "-mp", str(passes), "--gui.enabled=false"],
                       capture_output=True, text=True)
    log = (r.stdout + r.stderr).splitlines()
    with open(os.path.join(RT, "freerouting.log"), "a") as f:
        f.write("\n".join(log) + "\n")
    print([l.split("INFO")[-1].strip()[:120] for l in log if "stage completed" in l][-1:])
    if replace_tracks:                  # incremental run: the session file holds the complete wiring (old + new)
        for t in list(b.GetTracks()):
            b.Delete(t)
    assert pcbnew.ImportSpecctraSES(b, ses), "SES import failed"


def route_once(passes):
    b = pcbnew.LoadBoard(PCB)
    for t in list(b.GetTracks()):
        b.Delete(t)   # Remove() leaves orphans that crash SWIG later
    saved = []
    for z in list(b.Zones()):
        l5_bg = z.GetLayer() == pcbnew.In4_Cu and z.GetNetname() == "GND"       # L5 GND background overlaps the split rails
        if (z.GetLayer() in OUTER or l5_bg) and not z.GetIsRuleArea():
            saved.append(z)
            b.Remove(z)
    preroute(b)
    # the pre-routed power trunks (all layers) are already tracks here, so fan-out keeps its vias and stubs off them
    fanout(b, keepouts=[GNSS, *ME_KEEP], inside=INSIDE, regions=split_planes.region_outlines(b), via_keepouts=[HEAT_K])
    freeroute(b, passes)
    restore(b)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())   # inner planes carry GND
    b.BuildConnectivity()
    return b, saved, b.GetConnectivity().GetUnconnectedCount(False)


def main(passes=100, tries=None):
    tries = tries or int(os.environ.get("ROUTE_TRIES", "2"))
    os.makedirs(RT, exist_ok=True)
    best = None
    for attempt in range(tries):   # Freerouting is non-deterministic: re-route from scratch, keep the best attempt
        b, saved, left = route_once(passes)
        print(f"  attempt {attempt + 1}: {left} unrouted connections", flush=True)
        ses = os.path.join(RT, "mother_hat.ses")
        if os.path.exists(ses):
            import shutil
            shutil.copy(ses, os.path.join(RT, f"attempt{attempt + 1}_{left}unrouted.ses"))
        if best is None or left < best[2]:
            best = (b, saved, left)
        if left == 0:
            break
    b, saved, left = best
    print(f"using the best attempt: {left} unrouted connections", flush=True)

    thin = 0
    for t in b.GetTracks():   # Freerouting occasionally necks signals below the netclass width
        if t.GetClass() == "PCB_TRACK" and t.GetWidth() < pcbnew.FromMM(MIN_SIGNAL):
            t.SetWidth(pcbnew.FromMM(MIN_SIGNAL)); thin += 1
    board = (BX0, BY0, BX0 + W, BY0 + H)
    h5 = (*K(PLACE["h5"][0] - 3.1, PLACE["h5"][1] + 3.1), *K(PLACE["h5"][0] + 3.1, PLACE["h5"][1] - 3.1))   # H5 hardware keep-out
    stitch(b, (_gx, _gy), board=board, keepouts=[GNSS, *ME_KEEP, h5], inside=lambda x, y: inside_board(x - BX0, H - (y - BY0)),
           outline=[K(x, y) for x, y in gen_pcb.board_poly()])
    heat_vias(b, (BX0 + HEAT[0], BY0 + H - HEAT[3], BX0 + HEAT[2], BY0 + H - HEAT[1]))
    for z in saved:   # re-attach outer GND pours
        b.Add(z)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    vias = sum(1 for t in b.GetTracks() if t.GetClass() == "PCB_VIA")
    print("tracks:", len(b.GetTracks()) - vias, "vias:", vias, "widened:", thin)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100)

