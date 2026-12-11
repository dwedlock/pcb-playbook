# Arrival inspection: check a board before anything is fitted or powered

What to do when boards come back from the fab, before the owner fits a part, solders a connector or switches anything
on. Written 2026-11-03 for the first three boards made with this process (mother_hat rev B, cs_probe rev A, NAV54L), from
mother_hat rev A's unexplained 5 V short and from a part the rev B order left out.

It sits between the order and the bring-up test code (skill stage 12, before the test firmware): the camera finds what
can be seen, the meter finds what can't, and only a board that passes both gets the owner's hand-fit parts and its first
real power. Each step has a pass range worked out from the board's own files, so a reading is judged against the design,
not against a feeling.

## 1. The pack, made before the boards arrive

Every board gets an arrival pack from its routed board and a short `inspect.json` in the board folder:

```
python pipeline/pcb.py <board dir> arrival                      # writes <board dir>/arrival/ (run from the playbook folder)
python pipeline/pcb.py <board dir> arrival score readings.txt
```

| File | What |
|---|---|
| `ARRIVAL_<board>.md` | the sheet the owner works down: every check numbered, with where to probe and its pass range |
| `arrival.json` | the same checks, machine-readable; `score` and the placer's `inspect_photo.py` read it |
| `map_probe_top.png` | probe points P1.. (red) and GND points G1.. (black) on a drawing of the board with its silkscreen |
| `map_visual_top.png` | pin 1 or cathode of every polarised part (red dots), bridge-risk spots B1.. (yellow), parts the fab's preview turned (magenta), photo windows W1.. (blue) |
| `windows/W<n>.png` | what each close-up photo should look like, with references, pin 1 dots and bridge spots |

Make it when the fab package is built and look at it at the pre-order review: **a STOP problem in the pack is a problem
in the order.** The pack checks that every part fitted in the design is either in the fab's assembly BOM or on the
owner's fit list. On mother_hat rev B it found R3 and R18 (the eFuse's OVP divider and the 5 V buck's feedback divider)
in neither: the BOM script had put them on one line with R10, which is not fitted, and marked the whole line DNP, so the
order went out without them. Without R18 the buck makes about 1 V; without R3 the eFuse never turns on and its sense pins
see 12 V. Found three days after the order, before the boards arrived; the owner fits them by hand before first power.

### inspect.json

```json
{
 "board": "mother_hat", "rev": "B", "pcb": "mother_hat.kicad_pcb",
 "fab_bom": "fab/revB/jlc/mother_hat_revB_jlc_bom.csv",
 "gnd": ["GND"],
 "arrival_state": "one sentence: what the fab fitted, on how many boards, what the owner fits later",
 "not_fitted": {"U10": "the owner fits it after these checks", "J1": "the owner solders it"},
 "fit_before_power": {"R18": "why it must go on before the first power"},
 "fab_rotated": {"Q1": "the fab's placement preview had it turned; corrected before ordering"},
 "pairs": [["+5V", "+3V3_H"]],
 "net_notes": {"+5V": "a line printed with that net's checks"},
 "min_ohm": {"VDD_CORE": 2.0},
 "power": [
  {"title": "12 V in, nothing else", "supply": "where and how to connect it", "limit_ma": 150, "idle_ma": [2, 80],
   "note": "what else to expect", "expect": {"+5V": [4.95, 5.3], "+3V3_H": "off", "BAT": "free text: report it"}}
 ],
 "test_code": "what runs after this sheet passes",
 "photo_window_mm": [24, 18]
}
```

- `fab_bom`: the assembly BOM the fab received. With it, "fitted on arrival" means exactly the parts in that file; without
  it, every part not marked DNP.
- `power`: one entry per power-on step, in order. `expect` gives each net a pass range in volts, `"off"` (under 0.3 V), or
  free text when there is no fixed value. Take the values from the design (divider equations, the datasheet's typical
  output) and say where they came from in the board's notes; an idle current nobody has measured yet is an estimate, and
  the first good board sets it for the second.
- `pairs`: supply pairs to check against each other. The pack adds every pair of supplies with pads close enough to
  bridge.
- Power nets come from the board's net classes (Power, HighCurrent, Supply) and the nets named in `power`; a board without
  power net classes falls back to names (`+5V`, `3V3_*`, `VBAT`, ...).
- Net names may be written bare: `BAT_CONN` finds Eeschema's local `/BAT_CONN`.
- `measured_ohm`: `{"+3V3": {"ohm": [220, 270], "note": "boards 1 and 2, date"}}`, what good boards read at a P
  point. The chips on a rail can load it far below its resistors (demo5v rev B's 3.3 V rails: 2.56 kΩ from the
  resistors, 220 and 270 Ω on two boards that were then confirmed good), and only a measurement gives that number.
  Once set, the pass range is the measured range ±30 % and replaces the resistor model's; record it after the
  first two boards agree and the diode test rules out a short, the same way the first good board sets the idle
  current.
- `input` (in a `power` step): the net the supply feeds. `score` moves that net's range, and every range in the step
  with the same upper bound, to follow the measured input when it is within 5 % of the range's centre (a 12.19 V
  brick on a 12.0 V range). Regulated rails keep their ranges. `docs/02` section 60.
- Without `fab_bom` the orphan check cannot run: set it as soon as the fab package has an assembly BOM.

## 2. Who does what

The owner does the physical work and reports in the board's thread; Claude makes the pack, reviews the photos and scores
the readings. Nothing on the board is changed on Claude's say-so alone: a finding goes to the owner with what it means and
what Claude recommends.

- **Photos** go into the thread. Claude runs the placer's `inspect_photo.py` on them (it runs in the cloud too: OpenCV
  and numpy only), reads the contact sheets, and reports per part.
- **Readings** go into the thread as `<check> <value>` lines (`P3 51.2k`, `P3 OL`, `V2 5.13`, `I1 18mA`), a `board 1` line
  before each board's readings. Claude scores them with `arrival.py score` and answers PASS, CHECK or FAIL per line.
- **Stop at the first FAIL.** A FAIL in steps 0 to 2 means no power; a FAIL in step 3 means power off and back to step 2.

## 3. The steps

### Step 0. Bare boards

If some boards came unassembled, check one first: every supply to GND and every supply pair reads open (OL, over 20 MΩ).
A bare board that reads anything lower has a copper fault (a fab short or contamination), and no amount of part removal on
an assembled board will fix it. This is the step that would have split mother_hat rev A's 5 V short into "fab" or
"assembly" on day one.

### Step 1. Under the camera

1. **Whole board, both sides.** A phone photo straight down, the board filling most of the frame, even light, no flash
   glare. Claude runs `inspect_photo.py --arrival arrival.json` and reads every sheet: part present, pin 1 under the red
   ring, not shifted or standing on end, nothing on pads that should be empty, no solder balls, no damage. A HAT-sized
   board comes out at about 40 px/mm, enough for every part's presence and for IC and diode orientation; 0402 polarity and
   fine-pitch bridges need step 1.3. Empty pads show the ordered finish (gold for ENIG, bright silver for HASL). Pads
   in bare copper mean the finish was left off or a mask layer was lost: stop and ask the fab, with the files that were
   ordered (mother_hat rev A, `docs/02` section 54). Look again from another angle first: a flat HASL pad is a mirror
   and takes the colour of whatever is above the board. On demo5v rev B (2026-12-11) a mounting-hole ring and a
   fiducial looked like bare copper in the whole-board photo and were silver in a close-up of the same corner.
2. **Parts the fab's preview showed turned.** First on the list: the fab's library had them turned once, so check that
   the correction held (mother_hat rev B: Q1, Q2, U5, and U9 to be safe).
3. **Close-ups.** One photo per window (a phone in macro mode at about 10 cm, or a USB microscope), framed like
   `windows/W<n>.png`. Every fine-pitch IC, small diode and bridge-risk spot is in a window.
4. **Bridge risks.** The pack ranks every place where pads of two supplies, or a supply and GND, sit closer than 0.5 mm
   (0.3 mm for a supply and a signal): QFN and SOT rows, 0402 capacitors across a rail. Each B spot gets a look in its
   close-up. Pads of parts the owner fits later count too: a stencil pastes every pad, so they may carry solder now.
5. **Orientation of every polarised part**, from the table: diodes and LEDs by the cathode band or mark, ICs by the dot,
   bevel or notch at pin 1, polarised capacitors by the stripe (minus).
6. **Fit-before-power parts** go on now, if the pack lists any.

The first session (mother_hat rev B, 2026-11-06, two assembled boards in about 50 minutes) ran live: the owner's PC
camera through remote computer use, with Claude reading the camera app's screen and the owner moving the board.

- Name the next part by its neighbours ("Q1, the black FET between F1 and D1"), not by a direction: the board turns
  between views, and "up" on the screen is not "up" on the board.
- The camera app's digital zoom gave about 45 to 70 px/mm on one area: enough for SOT and QFN rows, 0402 joints and the
  0.15 mm bridge spots. Zoomed out, two halves of a HAT-sized board at about 14 px/mm show presence of the larger parts
  only; the photo tool locks on them, but its pad positions drift by up to 1 mm there, too far for 0402s.
- The phone photo (4000 x 3000) locked on 47 to 49 holes at 41 to 46 px/mm. Comparing each pad's colour with bare
  finish then sorted fitted from empty for every part in even light (a fitted pad was under half bare; an empty one over
  60 %); in the darker end of the photo empty pads read as covered, so those were judged by eye.
- Neither the camera nor the phone showed the pin 1 dot on a dark QFN or SO-8 body, an SMB diode's cathode band or an
  0603 LED's polarity. Those wait for the diode test (step 2) and first power (step 3).

### Step 2. Power off: resistance

Meter on auto range, red on the P point, black on the G point the sheet names. Capacitors make the reading climb: wait about
10 s and report where it settles, or `OL`.

- **The expected value is the board's resistors alone** (`arrival.py` builds the board's DC network: resistors, inductors,
  ferrites, fuses and shunts that are fitted, with ICs, diodes and capacitors open). A healthy board reads that value or
  lower, because the chips on the rail add their own paths. So:
  - under 5 Ω (or the net's `min_ohm`): **FAIL, short.** No power. Go to section 4.
  - well under the resistors-only value and under 1 kΩ: CHECK. Compare with the same point on the second board.
  - **above the resistors-only value** (plus 10 %): CHECK. A resistor on that rail is missing or not soldered: a
    feedback divider with its bottom resistor missing reads high here, and on power-up makes the wrong voltage.
- **Two boards** agree within about 20 % at every point; the lower of two that differ has an extra load or a fault.
- **Supply pairs** (X checks) read over 100 Ω and the same on both boards.
- **Diode test** when a reading is in doubt: meter on diode, red on G, black on P. Protection diodes on the rail show 0.3 to
  0.8 V; under 0.15 V is a short; OL means nothing on that rail has a diode to GND.

### Step 3. First power

From a bench supply with a current limit, never from the real source (a battery, a Pi, a USB charger).

1. Set the voltage and the limit before connecting: the limit about twice the expected idle current, and well under
   anything that could burn a track.
2. Switch on and read the supply's current within a second. At the limit: off, back to step 2.
3. Read each V point against its range, in the sheet's order (input, then each converter's output down the chain), to the
   nearest G point. A charger with no pack: read its datasheet for what BAT and STAT do (a BQ24133 holds BAT at SYS
   and blinks STAT). Charging needs a supply rated over the charge power; a smaller brick makes the input collapse and
   the inductor hum.
4. After five minutes: touch-test or IR-read every regulator, inductor and FET. Too hot to keep a finger on (about 60 C)
   at idle is a fault.
5. Later steps in the sheet wake parts that need a host (an enable from a Pi, a USB host) with a stand-in: a 3.3 V source
   through 1 kΩ on the enable, for example.

### Step 4. Hand-fit parts, then the test code

Only a board that passed steps 0 to 3 gets the owner's hand-fit parts (modules, connectors, consigned parts). After
fitting them, repeat step 2 on the rails they touch (a new short now is the new part), then run the board's bring-up test
code (pass or fail per part and per net). A test-code FAIL comes back to this sheet's probe points.

Measure each module's supply rail to GND **after each one goes on, before the next**. A bridge under an LGA or QFN cannot
be seen from above; one at a time, the reading names the part. Fitted all at once, a short has to be found by lifting
ferrites and modules (`docs/02` section 61).

## 4. A shorted rail

1. **Bare or assembled?** Step 0 on a bare board. Shorted bare: copper fault, ask the fab, and check the design's DRC
   (rev A's KiCad board was DRC-clean on its 5 V rail).
2. **Which half?** Where a rail is split by a FET, an inductor or a ferrite, lift or open that part and measure each side.
3. **Push current through it instead of lifting parts.** A bench supply set to 0.5 to 1 A at under 1 V into the shorted
   rail (current-limited, so nothing on the rail can be damaged). The short is where the heat is: a finger, a thermal
   camera, or IPA on the board (it dries first over the hot spot). Or a millivolt map: with the current flowing, the
   voltage along the rail falls towards the short; follow it downhill with a meter on mV.
4. **Then lift suspects in the B-spot order**, cheapest first: 0402 capacitors on the rail, then the small ICs with a
   supply pin next to GND, then the big parts. Measure after each.
5. **Record the root cause and the step that should have caught it** in the bring-up log, then in `docs/02` as a lesson.

**Worked example, mother_hat rev A (2026-10-26, hand-built, root cause still open).** +5V read shorted to GND. The debug
map listed, by hand, these suspects: U7 (SOT-563, VIN next to SW at 0.15 mm), U6 pins 1 and 2 (+5V_BUCK beside GND at
0.15 mm), the eight SK6812 LEDs (VDD and GND on the diagonal: one fitted backwards puts 5 V on GND), U9's VCC, J4 pin 4
beside pin 6, and ten 0402 capacitors at 0.4 mm. On rev B the pack finds them by itself: B5 (U7, SW33 beside +5V at 0.15
mm), B6 (U6, +5V_BUCK beside GND at 0.15 mm) and ten 0402 capacitors across +5V at 0.40 mm (B9, B17, B18, B27, B28, B30,
B32 to B35); the LEDs go on later, and their orientation is checked when they do. What this process adds: step 0 on a
bare board first, and step 2 on every rail before any power, so a short is found before power and on a board where
nothing has been lifted yet.

## 5. Record it

Each board keeps a dated bring-up log in its folder (`BRINGUP_<board>_<rev>.md`): the readings as reported, the scored
table, every finding with its photo, what was fitted or changed, and the time each step took. The lessons go to
`skills/pcb-design/references/fab-assembly-bringup.md` and `docs/02`, and a rule that a check could enforce goes into
`arrival.py` (as the orphan check did) or the fab stage.

Every test also goes into the board's hardware test record, `HW_TESTS.json`, which writes the board's page in the
repository's `Hardware Test Reports` folder (the owner's standing rule, 2026-12-03; `pipeline/README.md`, "Hardware Test
Reports"): one line per test with its date, the unit, the result and the file that holds the details, here the bring-up
log or the scored sheet. `pcb.py <board> arrival score` keeps each scored sheet as `arrival/scores/<date>_<readings>.md`
and records it by itself, one line per board; the camera check, first power, the hand-fit steps and the test code are
recorded with `pcb.py <board> test-report add` (`--log` for the test code's output). A FAIL keeps its line and gains a
`--resolution` once it is fixed, so the report shows every fault the board ever had and how it was cleared.

## 6. Tools

| Tool | Where | Does |
|---|---|---|
| `arrival.py` | this repo, `pipeline/engine/` | the pack from the board and `inspect.json`; `score` judges readings (tests: `test_arrival.py`, any Python with numpy) |
| `inspect_photo.py` | this repo, `placer/` | locks the board model onto a photo by its drilled holes, straightens it, and makes per-part contact sheets (photo, and photo with pads and pin 1) |
| `placer.py` | this repo, `placer/` | the camera guide for hand-fitting parts after the checks pass |
