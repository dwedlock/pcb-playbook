# Raspberry Pi UPS and Communications rev B: known issues

What we already know is imperfect on this revision. Something not on this list is a new finding (`../FINDINGS.md`).

## Could affect function

- **The assembly BOM as ordered left R3 and R18 off** (grouped with the unfitted R10). Use the regenerated
  `fab/revB/mother_hat_revB_bom.csv` and check the assembly BOM before ordering.
- **The GNSS module (SAM-M10Q) is hard to fit by hot air:** its patch antenna soaks up the heat. It bridged underneath
  twice on board 1. Later designs use a GNSS module with an external antenna.
- The R14 shunt's small Kelvin sense pads can be left unsoldered by the fab: check them before power.
- Rev B keeps rev A's layer stack, which the playbook's current layer rules would not accept for a new board.
- Not tested yet: charging at full current, both radio modules, GNSS PPS, the status LEDs.

## Layout tidiness

No review of this kind has been done on this board. It was routed by the scripts that came before the pipeline's
copper-style and track-tidy checks, so expect stubs, jogs and uneven fan-outs.
