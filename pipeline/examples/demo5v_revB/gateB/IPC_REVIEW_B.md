# demo5v: IPC review items, gate B

Each item needs a person's eye; the board's own figures are filled in. Tick each box in the review reply. Source: playbook docs/11-ipc-rules.md.

**R5. Copper balance** (IPC-6012 bow and twist, 0.75 % for boards with SMT parts). Lopsided copper between mirrored layers warps the board in reflow, which spoils paste printing and fine-pitch joints.

| Layer | Copper | Mirrored with | Copper | Note |
|---|---|---|---|---|
| L1_Top_Signal_Parts | 82% | L4_Bottom_Signal | 91% | balanced enough |
| L2_GND | 95% | L3_Power_Signal | 6% | **lopsided: pour the lighter layer (GND fill) or thin the heavier** |

- House rule of thumb (not an IPC number): a mirrored pair is lopsided when the two differ by 25 points or more and the lighter carries under half the heavier's copper. 1 pair(s) flagged.
- [ ] Reviewed
