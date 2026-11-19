#!/usr/bin/env bash
# Linux twin of after_route.ps1 for rev B (KiCad only: no KiCad 6 / Altium copy). Runs everything after a finished route.py:
# JLC rules, finish, DRC repair, fab outputs, the gates (DRC, power, via in pad, ERC, spec, simulation, mutation) and gates.json.
#   scripts/after_route.sh [--fresh]     --fresh: the board on disk is just routed (back it up); default: restart from the backup
# Needs python3 with pcbnew (KiCad 10), kicad-cli, numpy and opencv (power_check.py), pdftoppm for the renders.
set -u
cd "$(dirname "$0")"
PRJ=$(cd .. && pwd)
export PYTHONPATH="$PRJ/scripts" PYTHONUNBUFFERED=1 KICAD_PYTHON="${KICAD_PYTHON:-python3}" TMP="${TMP:-/tmp}"
K="${KICAD_CLI:-kicad-cli}"
PCB="$PRJ/mother_hat.kicad_pcb"
quiet() { grep -v -e "duplicate image handler" -e "property.h" -e "memory leak" || true; }
step() { printf '\n=== %s\n' "$1"; }

if [ "${1:-}" = "--fresh" ]; then step "backup routed board"; cp "$PCB" "$PRJ/mother_hat_routed_backup.kicad_pcb"
else step "restore routed board from backup"; cp "$PRJ/mother_hat_routed_backup.kicad_pcb" "$PCB"; fi

step "JLCPCB limits -> mother_hat.kicad_dru"
python3 jlc_rules.py

step "finish.py (labels, RF path, pours, patches, rule areas)"
python3 -u finish.py 2>&1 | quiet

step "DRC-driven repair of open connections (max 6 rounds)"
for round in 1 2 3 4 5 6; do
    "$K" pcb drc --format json --severity-all --all-track-errors -o "$PRJ/drc_round.json" "$PCB" >/dev/null 2>&1
    out=$(python3 -u repair.py "$PRJ/drc_round.json" 2>&1 | quiet); echo "$out"
    echo "$out" | grep -q "repair joins: 0" && break
done

declare -A G; ORDER=()
gate() { ORDER+=("$1"); G["$1"]=$2; }

step "fab outputs + DRC (make_fab.sh)"
./make_fab.sh 2>&1 | tail -30
python3 drc_summary.py "$PRJ/drc.json" --show 2; gate "DRC (0 errors, 0 unconnected, 0 parity)" $?

step "power-path gate (DC resistance and via current of every high-current path)"
python3 power_check.py "$PCB" 2>&1 | tail -21; gate "power paths (R and via current)" ${PIPESTATUS[0]}

step "via-in-pad gate"
python3 via_in_pad.py "$PCB" 2>&1 | quiet; gate "via-in-pad" ${PIPESTATUS[0]}

step "schematic ERC"
"$K" sch erc --format report -o "$PRJ/erc.rpt" "$PRJ/mother_hat.kicad_sch" 2>&1 | tail -1
grep -q "ERC messages: 0 " "$PRJ/erc.rpt"; gate "schematic ERC" $?

step "spec vs PCB pad nets, simulated self-test vs PCB, mutation test"
python3 "$PRJ/test/verify_spec.py" --pcb --drc "$PRJ/drc.json" 2>&1 | quiet; gate "spec vs PCB pad nets" ${PIPESTATUS[0]}
python3 "$PRJ/test/sim_selftest.py" --pcb 2>&1 | quiet | tail -6; gate "simulated Pi self-test on the PCB" ${PIPESTATUS[0]}
python3 "$PRJ/test/mutation_test.py" 2>&1 | tail -2; gate "mutation test" ${PIPESTATUS[0]}

step "gates"
python3 - "$PRJ" <<EOF
import hashlib, json, os, sys, time
prj = sys.argv[1]
res = {$(for k in "${ORDER[@]}"; do printf '"%s": %s, ' "$k" "$([ "${G[$k]}" = 0 ] && echo True || echo False)"; done)}
files = {}
for f in ("mother_hat.kicad_pcb", "mother_hat.kicad_sch", "fab/revB/mother_hat_revB_gerbers.zip"):
    p = os.path.join(prj, f)
    if os.path.exists(p):
        files[f] = hashlib.sha256(open(p, "rb").read()).hexdigest()
failed = [k for k, v in res.items() if not v]
rec = dict(time=time.strftime("%Y-%m-%dT%H:%M:%S"), rev="B", all_pass=not failed, gates=res, sha256=files)
open(os.path.join(prj, "gates.json"), "w").write(json.dumps(rec, indent=2) + "\n")
for k, v in res.items():
    print(f"  {k:<40} {'PASS' if v else 'FAIL'}")
print(f"GATES: {len(failed)} FAIL -> {', '.join(failed)}" if failed else
      f"GATES: ALL PASS (gates.json, board sha256 {files['mother_hat.kicad_pcb'][:12]})")
EOF
echo; echo "after_route done"
