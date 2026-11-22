# demo5v: IPC review items, gate S

Each item needs a person's eye; the board's own figures are filled in. Tick each box in the review reply. Source: playbook docs/11-ipc-rules.md.

**R1. Laminate temperature** (IPC-4101, IPC-6012). The hottest place the board lives, plus its copper's allowed rise, must sit a margin under the laminate's glass transition (Tg).
- Hottest ambient 70.0 degC + allowed copper rise 20 degC (IPC check 5) + house margin 25 degC = a Tg of at least **115 degC**.
- Laminate Tg not recorded (board.py LAMINATE_TG). JLC offers FR-4 at TG135, TG155 and TG170: confirm on the order page which one the order gets, and pick one at or above the figure.
- [ ] Reviewed

**R2. Coating plan** (IPC-CC-830, IPC-HDBK-830; J-STD-001 for cleaning). Every board is coated after testing; mask these before coating, and clean flux off first.
- Plan which parts stay bare; the fab stage lists them from the board.
- [ ] Reviewed
