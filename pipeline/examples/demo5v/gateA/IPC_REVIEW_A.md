# demo5v: IPC review items, gate A

Each item needs a person's eye; the board's own figures are filled in. Tick each box in the review reply. Source: playbook docs/11-ipc-rules.md.

**R1. Laminate temperature** (IPC-4101, IPC-6012). The hottest place the board lives, plus its copper's allowed rise, must sit a margin under the laminate's glass transition (Tg).
- Hottest ambient 70.0 degC + allowed copper rise 20 degC (IPC check 5) + house margin 25 degC = a Tg of at least **115 degC**.
- Laminate Tg not recorded (board.py LAMINATE_TG). JLC offers FR-4 at TG135, TG155 and TG170: confirm on the order page which one the order gets, and pick one at or above the figure.
- [ ] Reviewed

**R2. Coating plan** (IPC-CC-830, IPC-HDBK-830; J-STD-001 for cleaning). Every board is coated after testing; mask these before coating, and clean flux off first.
- Keep bare: J1 (USB-C 5V), J2 (OUT), TP1 (VBUS), TP2 (+3V3), TP3 (GND)
- Sensors that breathe or see (gas, humidity, pressure, light, microphones, cameras) stay bare or get their maker's cover; buttons and connectors stay bare.
- Spacing: the voltage-spacing check judges bare pads at the uncoated column; a coated pad may use IPC-2221B's coated column (A7) only after the board is coated.
- [ ] Reviewed

**R3. Moisture-sensitive parts** (J-STD-020, J-STD-033). The moisture level (MSL) of each part reflowed at home or sent to the fab from your own stock. Bake a part whose bag has been open longer than its floor life (level 3: 168 hours) before reflow.
- No hand-fitted or consigned ICs or modules.
- [ ] MSL filled in for each, bake plan noted

**R4. Polarity and pin-1 marks** (IPC-7351 silkscreen guidance, IPC-A-610). A mark beside every polarised part, visible once it is placed: it is what the JLC preview check and hand fitting look for.
- 2 polarised part(s); with no silkscreen mark of their own: none.
- Check the gate A renders: each mark visible beside its part (not under it), pin 1 and the cathode unambiguous.
- [ ] Reviewed
