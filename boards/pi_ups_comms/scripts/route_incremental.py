"""Incremental Freerouting pass on an already routed board: keep the wiring, let the router finish what is open (with rip-up), re-import.

    python route_incremental.py [passes] --i-know      reads and rewrites mother_hat_routed_backup.kicad_pcb

DO NOT USE on boards with locked pre-routes (power_copper, battery_path, test_pads, preroute.SIG_ROUTES), which is every board
since round 3. Tried on 2026-09-30 to close one open +3V3_H link: Freerouting's rip-up started from "32 unrouted, 1047
violations", the re-import dropped the locked power trunks (SW1/SW2/BAT/+3V3_H open), and the board came back with 120 opens.
Close a stubborn open by pre-routing it (preroute.SIG_ROUTES) and re-running full_run.ps1 instead.
"""
import os
import shutil
import sys

if "--i-know" not in sys.argv:
    raise SystemExit(__doc__)
sys.argv.remove("--i-know")

import pcbnew
import route
from route import freeroute, OUTER, RT

BACKUP = os.path.join(route.PRJ, "mother_hat_routed_backup.kicad_pcb")
passes = int(sys.argv[1]) if len(sys.argv) > 1 else 8
os.makedirs(RT, exist_ok=True)
shutil.copy(BACKUP, BACKUP.replace(".kicad_pcb", "_before_incremental.kicad_pcb"))
b = pcbnew.LoadBoard(BACKUP)
saved = []
for z in list(b.Zones()):
    if z.GetLayer() in OUTER and not z.GetIsRuleArea():
        saved.append(z)
        b.Remove(z)
freeroute(b, passes, replace_tracks=True)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.BuildConnectivity()
print("unconnected after incremental route (outer pours off):", b.GetConnectivity().GetUnconnectedCount(False), flush=True)
for z in saved:
    b.Add(z)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(BACKUP, b)
print("saved", BACKUP)
