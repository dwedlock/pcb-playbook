# Sense bench probe rev A: known issues

What we already know is imperfect on this revision. A report of something on this list still helps if it adds a
location or a reason; something not on it is a new finding (`../FINDINGS.md`).

## Could affect function (also in the README and `REV_B_WISHLIST.md`)

- A supply above 23 V that makes contact badly at USB-C IN can reach the input parts before the cut-off opens.
- Charger U2's ground pin does not have the short top-layer loop its datasheet layout asks for.
- Each current monitor sits far from its shunt, so its sense pair is a long run (U20 is 40 mm from R64).
- Nothing has been measured: every value here is a design value until a board passes bring-up.

## Layout tidiness (top layer review, 2026-11-20; none is an electrical fault, every gate passes)

Rev A is left as it is. Each line below is becoming a pipeline check so the next board does not repeat it.

| # | What | How many |
|---|---|---|
| 1 | Tracks that go round a part instead of across (for example round U12, C55, and the CC lines at J4) | by eye |
| 2 | Segments shorter than their own width, some of zero length | 962 |
| 3 | Jogs of 0.1 to 0.3 mm between two longer segments | 212 |
| 4 | Tracks meeting at a sharp angle, some folded back on themselves | 287 |
| 5 | Square corners where a 45 degree corner fits | 107 |
| 6 | Vias joined on one layer only | 33 |
| 7 | Two or three vias of one net in a row on a short lead | by eye |
| 8 | A track that stops inside a pad short of its centre | 17 pads |
| 9 | Wide tracks with a dog-leg inside a pad | by eye |
| 10 | Silk text over a pad, other silk or the board edge | 30 |
| 11 | Fan-out leads of one chip at mixed lengths and angles (U23, U25, D28 to D35) | by eye |
| 12 | Test pad TP21 sits inside the AVDD pour and narrows it to 0.95 mm | 1 |
