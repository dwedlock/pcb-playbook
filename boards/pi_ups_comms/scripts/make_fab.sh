#!/usr/bin/env bash
# Linux twin of make_fab.ps1 for rev B:  scripts/make_fab.sh
# DRC (json + text, with schematic parity), gerbers, drill, position, BOM, netlist, STEP, IPC-2581, ODB++, PDFs, gerber zip.
set -u
cd "$(dirname "$0")"
PRJ=$(cd .. && pwd)
K="${KICAD_CLI:-kicad-cli}"
PCB="$PRJ/mother_hat.kicad_pcb"
FAB="$PRJ/fab/revB"; GB="$FAB/gerbers"; REV=revB      # rev A's ordered files stay in fab/
mkdir -p "$FAB" "$GB"; find "$GB" -maxdepth 1 -type f -delete

echo "== DRC"
"$K" pcb drc --format json --severity-all --all-track-errors --schematic-parity -o "$PRJ/drc.json" "$PCB" >/dev/null
"$K" pcb drc --format report --severity-all --all-track-errors --schematic-parity -o "$PRJ/drc.rpt" "$PCB" >/dev/null

echo "== gerbers + drill"
"$K" pcb export gerbers --layers "F.Cu,In1.Cu,In2.Cu,In3.Cu,In4.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts" \
    --subtract-soldermask -o "$GB" "$PCB" >/dev/null
"$K" pcb export drill --format excellon --excellon-separate-th --generate-map --map-format gerberx2 -o "$GB/" "$PCB" >/dev/null

echo "== position, BOM, netlist"
"$K" pcb export pos --format csv --units mm --side both -o "$FAB/mother_hat_${REV}_pos.csv" "$PCB" >/dev/null
PYTHONPATH="$PRJ/scripts" /usr/bin/python3.12 make_bom.py "$FAB/mother_hat_${REV}_bom.csv"
"$K" sch export netlist --format kicadxml -o "$FAB/mother_hat_${REV}_netlist.kicadxml.net" "$PRJ/mother_hat.kicad_sch" >/dev/null

echo "== STEP, IPC-2581, ODB++"
"$K" pcb export step --force --no-dnp -o "$FAB/mother_hat_$REV.step" "$PCB" >/dev/null
"$K" pcb export ipc2581 --units mm -o "$FAB/mother_hat_${REV}_ipc2581.xml" "$PCB" >/dev/null
"$K" pcb export odb --units mm -o "$FAB/mother_hat_${REV}_odb.zip" "$PCB" >/dev/null

echo "== PDFs"
"$K" sch export pdf -o "$FAB/mother_hat_${REV}_schematic.pdf" "$PRJ/mother_hat.kicad_sch" >/dev/null
"$K" pcb export pdf --mode-multipage --layers "F.Cu,In1.Cu,In2.Cu,In3.Cu,In4.Cu,B.Cu,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts" \
    --common-layers "Edge.Cuts" -o "$FAB/mother_hat_${REV}_layers.pdf" "$PCB" >/dev/null

echo "== zip"
rm -f "$FAB/mother_hat_${REV}_gerbers.zip"
(cd "$GB" && zip -q -j "$FAB/mother_hat_${REV}_gerbers.zip" ./*)
ls -la "$FAB" | grep "$REV"

echo "== JLC assembly BOM + CPL + load map"
/usr/bin/python3.12 "$PRJ/jlc/make_jlc.py" 2>&1 | grep -v -e "duplicate image handler" -e "property.h" | cut -c1-120
