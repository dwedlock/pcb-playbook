# Field test 1: hand-loading a 6-layer Pi HAT (2026-10-16)

First real use of the placer: loading a 65 x 84 mm, 6-layer Raspberry Pi HAT (209 parts, 146 spots to place, 64 BOM
lines) by hand with tweezers, leaded paste already on the board, then reflowing with hot air.

## Setup

- Board camera: Logitech C920 (1080p) about 25-30 cm above the board on a black mat. Focus fixed at 20 by the sweep.
- Bag labels: phone photos (12 MP) dropped into a watched folder (`--bag-folder`). A Logitech C270 was tried as a second
  camera first.
- Model from the KiCad board file plus the distributor picks file (`prepare.py`).

## Result

- **47 spots loaded in about 1 h 45 min**, from about 24 bag photos: all the ICs, modules, inductors, the fuse, diodes,
  the shunt, the connector and the 1206/0805 capacitors. One part skipped (U7, see below).
- Stopped at the 0603/0402 passives (99 spots left): the person could not see them well enough by eye, and the camera
  could not check them either (see "Camera" below). The board was reflowed with what was on it (leaded paste, about
  200 C): everything wetted.
- The board lock held the whole session (0.04-0.08 mm fit, 43-47 holes measured) with hands, tweezers and parts over the
  board.

## What worked

- **Scan to highlight in about a second.** Every phone photo of a DigiKey label decoded (Data Matrix). Two needed the
  clean-up retries added that day (a glare band, a smudged print): contrast boost or an adaptive threshold at half size.
- **Wrong parts are caught.** Two bags for the 3.3 V regulator were the wrong variant (a power-save version and an
  automotive one, neither on the BOM). The scan said "none is on this board's BOM" and nothing lit up, which stopped a
  wrong part being fitted.
- **Loaded / Skip.** Big buttons, one press per spot, the next spot of the same part lights up by itself. Multi-spot bags
  (8 x 10 uF, 11 x 22 uF) went quickly.
- **Pin 1 / cathode marks and the magnified view** for every polarised part.
- **Fixed focus**: autofocus hunts on a PCB; a fixed focus found once and saved came back exactly each run.

## What did not work (and what changed)

| Problem | Change |
|---|---|
| The C270 as a bag camera could not read a label 50 cm away (about 1 pixel per Data Matrix dot; fixed focus) | Phone photos into a folder (`--bag-folder`): reliable, and works for anyone with one webcam and a phone |
| Undo twice took back the last IC when the person meant an earlier spot | Undo now acts on the highlighted spot when it is marked, else the last loaded; the button names its target ("Undo C6") |
| "Turn it 35 deg" shown for a part that was not there (a mounting hole 40 mm away) | Turn hints are dropped when the thing found is 8 mm or more from the spot |
| No pictures of the session were kept (only the latest snapshot) | `--record` saves the window at each scan, Loaded and Skip under `boards/<name>/session/` |
| Parts put down but not marked (two modules) were only noticed by eye | Not fixed yet (see "Next") |

## Camera: the main limit

At 25-30 cm the C920 gives about **9 pixels per mm** on the board. That is enough to lock on the board and to check
ICs, modules and 1206/0805 parts, but not enough to:

- see a pin-1 dot on SOT-563, SOT-23, MSOP or small QFN packages, or the band on a small diode;
- check that a 0402 sits on both pads (a 0402 is about 9 x 5 pixels).

For those, aim for **20 pixels per mm or more** at the spot being worked on: a 4K camera at the same height (about
18-20 px/mm), a 1080p camera closer in that sees only part of the board, or a USB microscope for checking. Until then,
use a phone camera in macro mode or a loupe for pin 1 on small parts.

## Next

- A stronger board camera (the person has one on order) and a re-test on the 0603/0402 parts.
- Say the orientation in words for every package ("five legs top and bottom, pin 1 top-right"), not only "pin 1 to the
  red dot".
- Notice a part that appeared on a spot that is not marked, and offer to mark it.
- Let a substitute part be accepted for a spot from the window (today it means editing `config.json`).
- A how-to guide with pictures (`--record` sessions; `howto/`).
