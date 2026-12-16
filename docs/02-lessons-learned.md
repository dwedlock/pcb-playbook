# Lessons learned (read this before you touch a board)

> Paths under `legacy/` name the first board's one-off scripts. They are not published; each rule stands without them.

Everything here cost real time once. Each item says what went wrong and what to do instead. Grouped by stage.

## 0. Ground rules that paid off

- **One source of truth.** A single `design.py` holds every part, footprint and pin-to-net assignment. The schematic, netlist, PCB, BOM, pin map
  and test script are all *generated*. Never hand-edit a generated file: fix the script and regenerate.
- **Prove, don't eyeball.** After every generation step run a mechanical check (netlist equals design, spec equals netlist, spec equals
  routed PCB, DRC has zero errors and zero unconnected items). Eyeballing a 165-part board misses shorts a script finds in a second.
- **Name pins, not numbers, when you wire a big part.** `named("BQ25798", {"SYS": "SYS", ...})` refuses to build if any pin is left
  unassigned or a name is wrong. Typing 97 pin numbers by hand for a module is how nets get swapped.
- **Write assumptions down while you make them** (a README next to the design). The human reviews in the morning; a decision with no
  written reason is a bug report waiting to happen.
- **Advisory-only hardware, offline first** (project rules for the boat project): nothing you design may actuate a load without an
  explicit decision recorded in the scope doc. Ask before adding anything that switches power to the outside world.

## 1. Research: datasheets, stock, footprints

- **Manufacturer sites block bots.** DigiKey and Mouser returned 403 or save-dialogs to plain fetches. Use the manufacturer PDF directly,
  or a mirror (mikroe hosts many TI PDFs), or `?ts=` style URLs from the product page. Do not retry a URL that triggered a browser download dialog.
- **Stock check through an aggregator.** Findchips search pages contain `data-instock` attributes per distributor row: parse the raw HTML.
  A summarising web-fetch model gave wrong stock numbers; the raw attributes were right. DigiKey can show 0 while Mouser has stock: check both,
  and say which you checked and when.
- **Web-fetch summaries hallucinate specs.** A store page summary claimed the wrong MCU for a module and the wrong size for another.
  The datasheet is the only source of truth for pinouts, sizes and ratings.
- **`pdftotext -layout` then grep the pin table; render the figure pages with `pdftoppm`.** Component values in application diagrams are
  often only in the image (the AS3935 tank values are not in the text at all). Look at the picture.
- **Read the ordering table.** LM74700 stock existed only as the 8-pin DDF package whose pin numbering differs from the 6-pin DBV the symbol
  libraries show. A charger IC that "is in stock" may be a different suffix than the one in the reference design.
- **Check absolute maximums against what protects them.** TPS16632's fixed 39 V clamp is above a 30 V absolute-maximum charger: rejected
  for the adjustable-OVP TPS16630 plus a TVS. Do this arithmetic for every rail.
- **KiCad's stock symbols can hide pins.** BQ25798's symbol hides two stacked duplicate pins. Altium drops hidden/stacked pins on import, so
  the generator refuses any symbol with hidden or stacked pins and you draw a custom one.
- **Same-looking parts, different pinouts.** SK6812-2020 (Normand) and WS2812B-2020 (KiCad footprint) number their pads differently.
  Take the pin table from the datasheet of the exact vendor part, not from a footprint with a similar name.
- **Footprints not in KiCad:** see `docs/03-footprints-from-datasheets.md`. Always mark reconstructed footprints "verify against the vendor
  DXF" in the README and the footprint description; some vendors only give the DXF behind a login.
- **No HotRod, BGA or WLCSP: every joint must be one the owner can see or reach (the owner, 2026-10-26).** He debugs boards at
  home with an iron and hot air. An audit of every board found no BGA or WLCSP, but 17 TI HotRod parts (VQFN-HR, WQFN-HR,
  VSON-HR: flip-chip on a lead frame, no thermal pad, fingers under the body) on six boards, and he asked for all of
  them to be replaced. Reject any package with "-HR" in its name or "HotRod" in the datasheet. Modules with pads underneath and LGA
  sensors only when nothing else exists, named at gate A. Rules and known swaps: `docs/04-research-datasheets-stock.md`, Packages.

## 2. Schematic generation (KiCad 10 files, Altium-safe)

- **Real wires, real pins.** The target CAD (Altium AD 22.4.2) rejects label-only nets, hidden pins and stacked pins. The generator routes
  every net with orthogonal wires (grid A* router), draws a power symbol on rails, and fails the build on hidden/stacked symbol pins.
- **Router lessons:** (a) reserve the first 2-3 cells outside every pin for that pin's own net before routing anything, otherwise an earlier net
  parks a wire in front of a later pin and it becomes unroutable; (b) text boxes (reference/value) over a pin row block its escape path:
  lift the text when a symbol has top pins; (c) put related passives in a grid near their IC with generous spacing (20-24 mm x 20-26 mm);
  (d) block the PWR_FLAG row or a wire will run through a flag and short two nets; (e) if any pin of a net fails, label every pin of that net
  so the netlist is still right, then fix the layout.
- **A0 sheet** for a ~165 part board with a 97-pin module; the 97-pin module needs its own tall symbol (one pin per row, GND pads included).
- **PWR_FLAG** every net driven only through passive pins, but NOT a net an IC output drives (ERC "two power outputs").
- **ERC hygiene:** use `open_collector` for open-drain pins (wired-OR INT + ALERT), leave unneeded outputs unconnected rather than tying
  them to GND, give every test-point net a second pin or ERC flags a dangling net.

## 3. PCB generation

- **Everything in one frame.** Use the product's own frame (here the Pi's: origin lower-left, y up) and convert to KiCad's y-down page
  coordinates in one function. Do not mix frames.
- **Auto-place near anchors, then hand-fix the important parts.** Fixed coordinates for connectors, modules, ICs, inductors; a spiral
  search puts each passive next to the pad it serves (most specific net, smallest net first), rotation 0/90, inside the outline and outside
  keep-outs. Report courtyard overlaps and off-board parts in the build output: both bugs appeared on the first run.
- **Constrain the auto-placer to the outline.** Thin edge keep-out boxes are not enough: a spiral jumps over them and puts parts off the board.
- **Edge connectors:** snap by courtyard, not by origin. A right-angle connector's origin is pin 1, its housing may extend 5+ mm past the
  edge; compute the courtyard bbox after rotation and slide it flush.
- **Board outline arcs:** `SetArcAngleAndEnd` takes a clockwise-on-screen angle. To draw a counter-clockwise arc (in a y-up frame) call it from the
  end point with a negative sweep. A wrong sign silently draws a 270 degree arc.
- **Custom page size:** the Python API does not expose `PAGE_INFO`; patch the `(paper ...)` line in the saved file (`(paper "User" w h)`)
  so `kicad-cli` exports fit the board.
- **Net classes come from the `.kicad_pro`.** `LoadBoard` and the DSN export read them from the project file, so write the JSON (without a BOM)
  before generating. Nets drawn with labels get a leading `/` in the netlist (`/SW1`), power-symbol nets do not.
- **Rule areas are dropped by the Specctra DSN export.** Inject keep-outs into the DSN text yourself (both `keepout` and `via_keepout`).
- **Freerouting:** run headless with a modern JRE; results are non-deterministic so loop until zero unrouted; it can drop locked
  pre-routed tracks (re-add them afterwards); it can neck tracks below the class width (widen after import); it treats plane layers
  only if you patch their type to `power` in the DSN. A 6-layer 165-part board took many minutes per attempt: run it in the background.
- **A hung `pcbnew` script is usually a modal dialog you cannot see.** `ExportSpecctraDSN` froze forever (0 CPU, no output) on a board whose
  outline had a zero-length Edge.Cuts segment: KiCad raised "Board outline is malformed" as a modal message box in a hidden process.
  Diagnose by starting the script *not hidden* and reading the window text through UI Automation
  (`System.Windows.Automation` from PowerShell: window "Message" -> child text). Prevent it: never emit zero-length outline segments (an arc that
  starts exactly where a straight run ends), and run a headless smoke test (`ExportSpecctraDSN` with a 30 s timeout) right after generating the board.
  Also keep long `pcbnew` jobs unbuffered (`python -u`) and redirect their output to files so a stall is visible.
- **Zone polygons must follow the arcs.** A zone outline built from the outline's "corner" points but skipping the arc end points cut a slanted
  chord across the board edge: perimeter stitching vias fell outside every plane and DRC reported them as unconnected. Build the zone polygon from the
  same primitives as the outline, arcs sampled into 8+ segments, and test a few edge points for containment.
- **Bare copper opening (heat pad) + through vias = solder-mask bridges.** A rectangular B.Mask opening exposes the annular ring of every via
  under it. 199 DRC errors ("aperture bridges items with different nets") came from signal vias routed through the pad area. Keep the opening free of
  other-net vias (DSN `via_keepout` over the pad, no parts on top of it), and only put GND vias inside. Size the pad to what the heat source needs, not the biggest square that fits.
- **Fan-out and stitching helpers need the real outline.** A bounding-box edge test lets vias land against notch edges and inside antenna
  keep-outs (rule areas are invisible to the DSN export). Give every helper an `inside(x, y)` predicate and the keep-out list.
- **Freerouting was deterministic** for identical input (two attempts gave identical results), so one attempt is enough; change the input to change the result.
  ~12 minutes for 165 parts / 6 layers with 18 passes; the first run of a bad board burns 20 minutes, so smoke-test everything else first.
- **wxWidgets debug asserts also freeze headless scripts.** `PCB_VIA::GetWidth()` without a layer argument raises a modal "wxWidgets Debug Alert"
  in the hidden process (0 CPU for 17 minutes). Always call `via.GetWidth(pcbnew.F_Cu)`. Same diagnosis trick as above (UI Automation on the process's window).
- **DRC custom rules (`<project>.kicad_dru`).** To let an edge-launch SMA connector reach the board edge, define a rule area named `SMA_edge` and
  `(rule "..." (constraint edge_clearance (min -1mm)) (condition "A.insideArea('SMA_edge') || B.insideArea('SMA_edge') || A.Reference == 'J7'"))`.
  A minimum of `0mm` is treated as "not set": use a negative minimum for items that overlap the outline. Test that a rule file is read at all by
  temporarily setting an absurd global value and watching the error count change.
- **Same-priority overlapping zones are DRC errors even on the same net** ("zones_intersect"): give every pour rectangle its own priority. Inner-layer pour pieces that no via
  touches become isolated copper: only pour on layers where you also place stitching vias.
- **Anchor decoupling parts to the pin they serve.** An auto-placer that anchors a capacitor to "the first pad of its net" put the REGN cap 6 mm from the REGN pin and the pin was
  then boxed in by other nets' tracks and could not be routed. Give explicit anchors (`role -> (part role, pad)`) for every decoupling/config part of the fine-pitch ICs.
- **Leftover connections: patch, do not re-route.** A 100-line grid router (`legacy/mother_hat_revA/scripts/patch_route.py`: F.Cu + inner layers, vias sized against every layer they pierce, own-net
  goal, final snap onto the target copper) joins a stray pad in seconds; a pad boxed in by other routes needs a pre-route (`preroute.HAND`: computed from real pad positions,
  locked, re-applied after the autorouter) and a fresh 10-minute run instead. Python's `GetRatsnestForNet` returns an unusable SWIG handle; get the open connections from
  the DRC JSON (`unconnected_items`) instead.
- **Unrouted RF nets wander.** With no via limits Freerouting took a 915 MHz antenna line through two inner layers and three vias. Pre-route RF nets by hand on the top layer
  (or forbid vias in a region) and give them their own 50 ohm net class.
- **Net-class widths vs fine pitch.** A 0.5 mm / 0.2 mm-clearance class on nets that touch a 0.4 mm-pitch QFN produced ~250 violations and
  34 unrouted connections after 20 minutes of Freerouting. Route with narrow classes (0.25-0.3 mm) and add the current-carrying copper
  afterwards as pours (see `legacy/mother_hat_revA/scripts/power_pours.py`: MST corridors of same-net zones with higher priority than the GND pour, plus stitching vias).
- **SWIG traps:** `board.Remove(item)` leaves orphans that crash later, use `Delete`; keep Python references alive while you use footprint
  pads; footprints loaded with `FootprintLoad` need `SetFPID` and `SetPath` for a clean schematic link.
- **Fine pitch (0.4 mm QFN) cannot take wide router tracks.** Give the high-current nets short fan-out stubs and copper pours, not a 1 mm
  class width on the pins. Hot loops (charger/buck) are pre-routed by hand with coordinates.

## 4. Verification stack (all scripts are in `toolkit/` and `legacy/mother_hat_revA/`)

1. `check_netlist.py`: schematic netlist equals `design.py` (catches opens, shorts, renamed nets).
2. `verify_spec.py`: the software-visible spec (`hat_spec.py`: GPIO map, I2C addresses, connectivity groups, must-not-short pairs) equals the
   schematic netlist AND the routed PCB pad nets.
3. `sim_selftest.py`: runs the real Pi test script against a virtual board built from the netlist/PCB: a device only "answers" if the board
   wires it to the header pins the script uses. Mutation-test it: break one net and confirm it fails.
4. ERC and DRC from `kicad-cli` (zero errors, zero unconnected items). Convert DRC to JSON for automation.
5. Renders (`render.ps1`, `crop.py`) for the human review: top, bottom, and zoomed windows. Look at them; scripts do not see a silkscreen
   over a pad.

## 5. Altium 22.4.2 hand-off

- Altium 22.4.2 reads KiCad **6** files only: export a KiCad 6 copy (`to_kicad6.py`, `k6_finalize.py`) and keep the KiCad 10 files as source.
- Give every layer a descriptive name (`L1_Top_Signal`, `L2_GND_Plane`, `Top_Overlay`...) so the import maps without guessing; print the
  layer table on a fab-notes layer.
- Generate an Altium library from the same footprints (`make_altium_lib.py`).

## 5b. Altium: power nets from a KiCad 6 export

- KiCad 10 power symbols name their net by the **Value** field and have a blank hidden pin; one library symbol (power:+12V) is reused for several nets
  (+12V_RAW, VIN_D...). KiCad 6 power symbols name the net by the **hidden pin name**. Altium's KiCad importer followed the pin/symbol and produced blank or
  merged power nets that the owner had to rename by hand. Fix in the down-converter: one power symbol per net whose symbol name, pin name and Value all equal
  the net name, and drop PWR_FLAG symbols (ERC-only, no Altium equivalent) with their stub wires. Escape any string you build in Python before
  the S-expression writer sees it (an unescaped quote in a Description made the whole KiCad 6 schematic unloadable), and gate the export by
  loading it with kicad-cli and diffing its netlist against the source (`k6_check.py`).

## 6. Windows / shell / environment gotchas (this project ran on Windows 11 + PowerShell 5.1)

- `Set-Content -Encoding utf8` writes a BOM in PowerShell 5.1: JSON and some KiCad files then fail to parse. Write those from Python.
- Passing quotes to native programs (`python -c "..."`, `ssh host "..."`) gets mangled: write a script file and run it.
- The C: drive was nearly full: point `TMP` at a folder on a drive with room before builds, and put big toolchains there too.
- Commands that take more than a few minutes must run in the background; the harness blocks `sleep` loops. Freerouting alone is 10-30 minutes.
- Never type passwords or credentials into fields; `sudo` on the Pi is run by the human. Keep IPs, key paths and serials in a git-ignored
  local file, never in a repo that may be shared.
- A repo that stores datasheets, DXF or STEP files needs `.gitattributes` with `* -text` BEFORE its first commit. With
  `core.autocrlf=true` (the Windows default) git treated a PDF, a DXF and two STEP models as text and stored them with CRLF
  turned into LF: the working copy looked fine, a fresh clone would have had corrupt files. Prove it with a clone and a hash check.
- kicad-cli SVG exports carry the render time and CRLF line ends: strip both before committing previews, or every re-render is
  a full-file diff.
- Context windows fill up: keep a memory note with the current state, the tool paths, and the next step; write decisions into the design README as you go.

## 6b. Module footprints and pin assignment

- **Look at the pad geometry before you assign pins.** The BL5340PA (97 pads, 0.55 mm at 0.8 mm pitch) has an outer ring and a staggered inner row. Inner-row pads have 0.25 mm gaps
  around them: standard-rule tracks cannot leave, only via-in-pad or dog-bone vias can. Two of four UART/I2S pins on inner pads routed, one did not. Because nRF5340 peripherals are freely
  mappable to GPIOs, the fix was to move that signal to an outer-ring pad (`kb/parts/bl5340pa.json` lists which). Do this in the pin-assignment step, not after a 10-minute route.
- **Count escape routes for every fine-pitch part** (QFN 0.4 mm pitch included): the pin needs a free 0.6 mm-wide corridor outward or room for a 0.87 mm-wide via next to it.
  Decoupling parts must sit at the pin they serve (explicit anchors) or the pin gets boxed in.
- **Every GND pad needs a via to the plane, including tie-to-GND config pins** (BQ25798 ACDRV1/2 on a 0.4 mm QFN). A pad that only touches a top-layer pour becomes an "unconnected: zone vs zone"
  DRC error when the pour piece around it is an island. Keep a small free escape area under such pins in the placer's keep-outs, and finish with an island-stitching pass
  (`patch_route.stitch_gnd_islands`: finds filled-zone islands that touch a GND pad but no via, drops a via at a spot that clears every layer's copper, hole clearance included).
- **Run the same route twice only if the input changed**: Freerouting is deterministic, small placement nudges give very different results (5 vs 10 unrouted for a 1 mm change),
  so finish with a DRC-driven repair step (`patch_route.py` / `repair.py`) instead of hoping for a lucky seed.

## 6c. Connectors, alternatives, split planes (from the owner's review)

- **Work out every connector's mating direction from the footprint geometry, and state it.** Right-angle/side-entry connectors mate on the side the
  body extends to, away from the solder tails: Molex Micro-Fit 43045 horizontal mates toward local -y (pins at y 0/+3, body to -8.9, peg at -4.3);
  JST PH S2B-PH-SM4-TB mates toward local +y (signal tails at -2.85, body to +4.4). Local -y at rotation 90 points to screen-left, local +y at 90 points to screen-right.
  The NTC JST was placed at 90 like its Micro-Fit neighbours and ended up facing INTO the board; the owner caught it. KiCad's library has no 3D model for
  several of these, so a 3D render will not show it either. Print "mouth faces: <edge>" for every edge connector in the placement report.
  `placement.SIDE_ENTRY` is in the board frame (y up), so KiCad's local +y is "-y" there: JST PH, SH and GH side-entry sockets (nails on
  the mouth side) are "-y" for a top-side part. cs_probe had "+y" (copied from cs_io's bottom-side socket, where the flip makes it right), and the
  check passed with the battery socket facing into the board; caught on the EasyEDA 3D bodies seen from the edge (cs_probe, 2026-10-25).
- **Owners name parts by reference.** Ask for the reference designator when a request could mean two parts ("battery terminal" meant the pack NTC JST, J3, not the pack power Micro-Fit, J2).
- **Dual footprints (fit A or B):** add the alternative part LAST in design.py so existing references do not shift; mark it DNP (schematic `dnp yes` + PCB `FP_DNP`
  + excluded from position files + DNP column in the BOM); allow the courtyard/silk overlap with a named DRC rule
  (`(constraint courtyard_clearance (min -20mm))` scoped to the two references). Holes still need real clearance: check PTH pad to the other part's NPTH peg (hole clearance 0.25 mm).
- **Split power plane generator** (`legacy/mother_hat_revA/scripts/split_planes.py`): weighted nearest-seed partition on a 0.4 mm grid, where seeds are each rail's pad centres plus points along
  the MST between them (so the region follows the current path); weights let heavy rails win contested cells; the unclaimed rest is GND. Drop components under 4 mm2 or
  without one of the rail's own pads. Build zone outlines as the union of row-run rectangles (`SHAPE_POLY_SET.Simplify()`), give every zone a unique priority
  (smallest = highest), and cast numpy floats to `float` before `pcbnew.FromMM` (it rejects `numpy.float64`). During autorouting remove the layer's GND background
  zone (it overlaps every split and would confuse the router's plane model), keep the splits (KiCad exports them as DSN planes, so Freerouting connects rails by dropping
  vias into them), and re-add the background before the final fill. Fan-out vias into a split must land fully inside that rail's region (check the via disc against the outline).
  Render a colour map of the filled regions (`plane_map.py`) for the human review; a single-colour copper plot is unreadable.

## 6d. Cross-checking against datasheets the owner supplies (round 2)

- **Ask the owner for the datasheets you could not get**, then run one checker per part group plus two adversarial verifiers per finding (one re-reads the
  datasheet, one re-measures geometry). 41 findings -> 35 confirmed, 3 refuted, 3 disputed; the refuted ones would have caused needless changes.
- **Same family name, different package.** "SK6812 2020" from Normand is 4 pads; Xinglight's XL-2020RGBC-SK6812B is 6 pads with a backup data input
  (DI2) and an NC pad that must be tied to DI1. Build the footprint from the datasheet of the exact MPN you will buy, never from a look-alike.
- **Read the voltage rating of protection parts.** A "5 A resettable fuse" family (Eaton PTSLR1812) was 6 V max for every value; on a 12 V input it must be a
  one-time fuse (Littelfuse Nano2 0451005.MRL, 125 V). PTC hold current also derates to ~70 % at 60 C.
- **TVS clamp vs eFuse OVP delay.** An eFuse's overvoltage cut-off is not instant (TPS1663: 8.5-14 us). During that window the downstream part sees the
  upstream TVS clamp (SMBJ18A: 29.2 V against a 30 V abs max). Add a second TVS after the eFuse with VBR above the OVP threshold; the eFuse current limit caps its current.
- **Kelvin shunts need their own sense nets.** If INA IN+/IN- are on the power nets, the router or a pour will tap them anywhere (a via plus a 0.3 mm track is as much
  as the 5 mOhm shunt). Use a 4-pad footprint (`Device:R_Shunt` pins 1/4 power, 2/3 sense): split each land into an L-shaped power pad and a small sense pad at
  the terminal's inner edge, 0.2 mm apart, joined only by the resistor's terminal. No net-tie needed, DRC and Freerouting are happy.
- **Custom-shape pads report only their anchor size.** `pad.GetSize()` of a `custom` pad is the 0.1 mm anchor: use the bounding box when a script
  decides "is this a fine-pitch pad".
- **Edge-launch SMA footprints (KiCad `SMA_Amphenol_132289_EdgeMount`) have the board edge 2.54 mm in from the origin** (Fab edge line at x = +2.54):
  place the origin 2.54 mm inboard so the pads end at the edge. Void L2 under a 1.5 mm-wide centre pad on thin-prepreg stackups (~11 ohm stub otherwise).
- **Phoenix MKDS horizontal terminal blocks: the wire entry is on the footprint's +y side** (pins 4.6 mm from the entry face, 5.2 mm from the rear).
- **Power FET lands:** Infineon "FL" TDSON-8 variants merge pins 1-3 into one source bar; the KiCad TDSON-8-1 footprint has four separate pads.
- **HAT+ EEPROM:** the class comes from the address (0x50 Standard, 0x52/0x53 Power MODE0/1), not from being on GPIO0/1. Program it with
  `utils/eeptools` (eepmake keys: product_uuid, product_id, product_ver, vendor, product, current_supply, dt_blob) over the bit-banged bus 9
  (`dtoverlay i2c-gpio i2c_gpio_sda=0 i2c_gpio_scl=1 bus=9`), not i2c_vc. A Standard-class HAT that powers the Pi still needs `usb_max_current_enable=1`.
- **A KiCad footprint name can fit several vendor packages.** `HTSSOP-16-1EP_4.4x5mm_..._Mask2.46x2.31mm` is drawn for TI PWP0016C;
  the TPS2H160-Q1 is PWP0016J, whose example layout wants a 2.46 x 3.55 mm mask opening, so the stock footprint exposes only ~65 % of the
  pad. Compare thermal-pad copper, mask and paste with the drawing for the exact package code on the part's own datasheet (found by the
  parts-library cross-check after NAV54 rev D was ordered).
- **Check that a downloaded datasheet is a PDF.** One `.pdf` in `ref/` was a saved "access denied" web page; it was auto-linked as the
  part's datasheet until a reviewer opened it. Test the `%PDF-` header when collecting files.
- **Pi 5 GPIO default pulls:** GPIO22/24 power up with ~50k pull-downs; a module reset line through a 1k series resistor needs a 10k pull-up, not 100k.

## 6e. Power layout: "DRC clean" is not "carries the current" (round 3)

- **A DRC-clean board can hang 4-6 A rails on 0.2 mm tracks.** The autorouter routed power nets with the net-class width, the DRC-driven
  repair closed the rest with 0.2 mm inner tracks through single vias, and every connectivity check passed. A resistance solve of the real
  copper found +5V at 147 mOhm (header below the Pi's undervoltage limit at 5 A), VIN_EF at 197 mOhm, BAT at 43 mOhm. Always gate power
  on DC resistance and via current, not on connectivity: `legacy/mother_hat_revA/scripts/power_check.py` (raster resistor network per net; zones refilled,
  vias as plated barrels, THT pins tied across layers) with a limit per path, run after every route.
- **Placement is the power layout.** The fix started with re-placing the power stages so each current path is a short straight hop
  (judge-panel workflow: three placements in sandbox copies, one shared metric = amp-weighted link length + parts blocking a 2 mm corridor
  + loop-cap distance). Rotating the charger 180 deg made BAT face the shunt and VBUS face the eFuse; the ORing FET moved next to the header's
  5 V pins. Metric 3124 -> ~690.
- **Draw the power trunks yourself, before routing** (`power_copper.py`): wide locked tracks from the placed pads (stubs off 0.2 mm QFN pins
  onto bars, fans that separate before widening, via clusters where a path changes layer). KiCad exports locked tracks as fixed wires, so
  Freerouting keeps other nets out and only routes the small branches.
  Zones on signal layers do NOT work for this: they are exported as planes and Freerouting ran other nets straight through them.
- **A wide inner trunk is a wall.** Signals cannot cross it on that layer, and they need via room beside it to hop. Before duplicating a
  trunk on a second inner layer, check which signals must cross it: here an L3 copy of the L4 SYS trunk would have sealed off every
  signal leaving the charger westward. It never appeared only because the script's "already drawn?" key ignored the layer, so the second
  copy was silently skipped. Put the layer in every de-duplication key.
- **Stub from the pad's anchor, not its bounding-box centre.** QFN corner pads are often L-shaped. The box centre of the BQ25798's SDRV
  pad lies in the empty corner of the L, so a stub started there never touched copper, and DRC reported it as unconnected.
- **When a small part cannot sit at its pin, move it to open copper and pre-route the link.** The router gave up on SDRV to its 1 nF cap
  because the auto-placer had put the cap on top of the L4 trunk, where no via could drop. It worked once the cap was fixed in the GND
  pour beside the inductor and an L3 path was drawn between the locked vias.
- **Bare NPTH holes are invisible to copper-based obstacle maps.** Tag-Connect locating holes have no copper and no net. The repair
  router dropped a via 0.2 mm from one (hole_clearance). Add NPTH drills to the via and track keep-outs explicitly.
- **A spiral auto-placer is order-dependent: freeze it once the layout is good.** Taking one capacitor out of the auto-place queue
  moved R7 onto the SYS trunk, where its GND pad was cut off in a pour island. Pinning R7 moved five more parts, and pinning those
  moved two more. After three rounds the placement matched the good run again. Diff every part's position against the last good
  board after any placement change, and move settled auto-placed parts into the fixed table.
- **Re-adding pre-routes after the router import needs a tolerant match.** The imported coordinates differ by microns, so an
  exact-to-0.01 mm key split values like 21.315 / 21.3149. That doubled a via ("holes co-located") and a track. Compare within
  0.02 mm instead.
- **Fan-out must check its stubs against other nets' vias, and remember its own stubs.** It checked new vias against existing
  tracks, but not a new stub against vias, and it never added its stubs to the obstacle list. So a +5V stub ran 0.12 mm from a GND
  fan-out via. It passed some runs and failed others, depending on pad order.
- **Freerouting is not repeatable in dense corners.** The buck feedback divider (R17/R18 between the buck, its VCC cap and the
  charger's bootstrap cap) routed in one run and not the next. Pre-route these small, crowded, must-connect clusters (sense
  divider tops, BIAS pins, GND pads with no pour access) as locked copper, and leave the router only the open-field nets.
- **Gate the feeders too, not just the main power path.** Adding "+5V to the 3V3 buck input" and "+5V to the LED row" to the
  resistance gate found 162 and 168 mOhm: a 0.24 V drop at 1.5 A through 32 mm repair tracks. The first DRC-clean boards had
  passed. The L5 +5V region was cut in two where the 3V3 buck's +3V3_H patch crossed its corridor, which a plane split
  cannot avoid. A 1.7 mm L4 trunk fixed it (6.8 mOhm).
- **Repair joins should start and end on any layer.** A pre-routed escape via that is boxed in on F.Cu is still reachable on
  L3/L4. Also model round pads as circles: a join that ended in the corner of a round header pad's bounding box missed the copper.
  And never auto-delete a locked "dangling" via: it is an escape the router did not use yet.
- **Pre-routes may only use parts that are already pinned.** The placer asks the pre-route geometry for keep-out boxes while it is
  still placing. A pre-route that read two not-yet-placed resistors ran a track to the origin, and its box swallowed half the board,
  leaving 15 parts unplaced. Pin every part a pre-route touches.
- **Power planes: draw islands, don't grow them.** Growing one region per rail from its pads (distance map on a grid) gave blobby,
  stair-stepped planes, hairline necks, rail copper at the edge, a void where a fill island was removed, and 100+ split crossings.
  - Once the heavy currents run in their own trunks, L5 only needs chamfered rectangles under the load clusters, with GND everywhere
    else and a GND frame at the edge.
  - Keep holes when writing zone outlines. Copy them into `zone.Outline()`, because `SetOutline()` takes ownership of a
    Python-owned set and crashed the save.
  - Remove unused inner-layer pads on connectors (`SetUnconnectedLayerMode`). A 2.54 mm-pitch header with 1.7 mm pads on every
    layer leaves 0.35 mm plane channels.
- **Record gate results against the file hashes.** Every gate's exit code now goes into gates.json with the SHA256 of the
  board, schematic and gerbers (borrowed from another AI's project). Previously the checklist was a hand copy nothing checked.
- **Sense pins are not current sinks.** Listing the charger's VAC2 sense pin as a sink made the power gate push load current through
  its escape via and report a 1.7 A via. Only list the pins that carry the load.
- **Mind the pin order of switching ICs.** The BQ25798 bottom row is SYS, SW2, PGND, SW1, PMID at 0.45 mm pitch: centre the inductor's pad gap
  under PGND so SW2 fans left, SW1 right and PGND drops straight onto a via column between the inductor pads; HF caps stand upright (power pad
  toward the pin) so their own GND pad is not in the trunk's way.
- **A through via touching another net's inner copper gets silently relabelled.** `BOARD.BuildConnectivity()` gave an SDRV escape via the
  SYS net because the round end of a 2.5 mm L4 trunk reached it; the DRC then reported a pad-to-track clearance, not a short. Keep trunk ends
  narrow near foreign vias and check pre-routes with a DRC on a copy before routing.
- **Fan-out must know about vias that already exist.** It only checked its own new vias for hole spacing and dropped vias 0.36 mm from
  pre-routed ones (hole_to_hole errors). Seed its via list with the board's vias.
- **Repair joins on power nets**: after the gate exists, allow thin repair tracks for branches (test points, sense resistors) - a missing
  trunk still fails the resistance gate instead of hiding behind the repair.

## 6f. Adding bench test pads to a finished board (round 6)

The owner asked for spare pins on small pads, to wire other electronics up over the coming months (40 pads on the Pi 5 HAT).
- **Study first, on a copy.** One agent per device listed the spare pins and their datasheet limits, one mapped the free space
  (top and bottom), one paired them, and two verified: a datasheet re-check, and a trial with the real pads, stubs and vias on a
  copy of the routed board plus kicad-cli DRC. The trial found two pads legal only because they shared a net with the via beside
  them (0.09 mm to another net's via): test every pad on a unique net as well.
- **One table drives everything.** A `test_pads.py` table (role, label, net, side, spot, source pad, F.Cu path, via, B.Cu path)
  feeds:
  - design.py: nets and TP parts, appended last so no designator shifts;
  - gen_pcb: pinned spots, hidden references, silk labels;
  - the pre-route: locked stubs and vias, restored after Freerouting like the power copper;
  - an independent spec: pad-number checks per pad.

  A `check()` fails the run if a source pad moved away from its absolute stub geometry.
- **Where the pads can go.** Spare pads on the outer ring of an LGA module escape with a ~1 mm F.Cu stub to a tented via between
  the pad rows, then a B.Cu stub to a pad under the module (the RF overhang is open underneath). Inner-row pads, NFC, crystal and
  FEM-control pads cannot. Castellated modules are easier: F.Cu stubs straight out to two staggered columns.
- **Pairs in a tight gap need a tight courtyard.** KiCad's 1.0 mm test pad has a 1.0 mm courtyard radius; two pads 1.65 mm apart
  beside a header fail on courtyard overlap alone. A project copy with 0.75 mm (pad + IPC 0.25) fixed it.
- **Adding pinned parts and placer boxes moves auto-placed parts.** The auto-placer's margins around the new vias pushed 12 parts
  off spots where the copper trial had shown they fit, then two more in the next pass. Diff the placement against the last good
  run after every gen_pcb and pin the movers there until the diff is empty.
- **Silk labels: measure, don't estimate.** "1.12" at 0.8 mm is 2.4 mm wide in KiCad's font. Count each silk ring once (an exact
  square), not also as a bounding box plus margin, or labels between staggered pads never fit.
- **"First free spot" labels are ambiguous; weight the mix-ups by what they cost.** An independent review found a "G" label
  0.05 mm from the DO pad, in a column with 5V below: a reader who assumes labels sit above their pad would short the Pi's
  5 V to GND.
  - Score each candidate spot by how much nearer it is to its own pad than to any other test pad.
  - Add a penalty when the neighbour is a different rail (1.0 mm) or a rail next to a signal (0.3 mm), and take the best
    clear spot.
  - Where no spot passes (staggered columns 1.25 mm apart), put the labels in one column, each level with its pad, with thin
    silk leaders from the inner column.
  - Draw them in a named PCB group, so finish.py can redraw them on a routed board without touching copper.
- **Never rip-up-reroute a board with locked pre-routes.** An incremental Freerouting pass (keep the wiring, finish the opens), run
  to close one open link, re-imported without the locked power trunks: 1 open became 120. Close a dropped link by pre-routing
  it from the last good run's geometry (a signal pre-route kept out of the power-copper list, because the plane builder reads
  those vias), then rebuild from scratch.

## 6g. The fab's capability table, checked as a whole, on order day (round 7)

- **Gate on every published fab limit, layer by layer.** The board passed its own rules (0.25 mm hole clearance everywhere), but
  JLCPCB asks 0.30 mm from a through-hole pad's hole to inner-layer copper (vias 0.20). A one-off DRC with the full JLC table on a
  copy found the 40-pin header 0.25 mm from both planes. Keep the table in one script with its sources (`jlc_rules.py`) and write
  the stricter limits into the KiCad custom rules, so the zone fill and every DRC use them. KiCad's python `ZONE_FILLER` honours
  `.kicad_dru` rules (checked: the refill moved the planes to 0.30).
- **Two independent readers for the table.** Two agents read the capability page and the help articles separately; they agreed on
  every number and listed the pages that disagree (old Q&A posts, blog values). Values from WebFetch summaries were wrong twice;
  read the live page text.
- **Module antenna keep-outs come from the vendor's footprint file**, not the PDF figure: Ezurio's DXF has the exact rectangle.
  Carry it to the board edge when the module end sits near it, keep the PCB (copper cut-away, not a slot) when the vendor tuned
  the antenna with FR-4 under it, and say plainly when the extra keep-out a HAT cannot give will cost range.
- **A KiCad 6 copy silently broke for a round.** KiCad 10 writes groups as `(uuid ...)`; KiCad 6 wants `(id ...)` with bare uuids,
  and refuses the whole board otherwise. The pipeline printed the error but no gate checked it: make "KiCad 6 loads the board" a gate.
  KiCad 6 also refills zones with its own rules, so give the copy a custom-rules file in KiCad 6 syntax (no `memberOfFootprint`).
- **Altium `.RUL` files are UTF-8**: each record ends with the pilcrow (bytes C2 B6) + CRLF, as in 17 genuine exports. A copy that
  had been transcoded to a single 0xB6 byte almost became the template. Lengths are mil strings, clearance matrices integers in
  units of 0.0001 mil (upper triangle only), and `ClearanceObj_Hole` cells must be written explicitly. A KiCad 6 project keeps its
  net classes in `.kicad_pro`, so a rules file for the Altium import should not depend on net classes.

## 6h. The 6-layer stack: inner signal layers are for signals (2026-10-09)

- **Power trunks on the inner signal layers cost routing room and current.** Mother_hat rev A ran its SYS and +5V trunks on L4
  and +3V3_H on L3 and L4. Each wide trunk was a wall the signals had to hop round (6e), it ran against L4's vertical direction,
  and it sat on 15.2 um (0.5 oz) inner copper, less than half the 35 um of the outer layers. The owner's stack for new boards keeps
  L3/L4 for signals only, puts every rail on L5 islands, and sends the overflow power to L1 or L6, where the copper is thicker.
  L6 becomes a signal layer that may carry parts, the same as L1. Rule and gate: `docs/08-staged-layout.md`, "Default 6-layer
  stack", and `legacy/mother_hat_revA/scripts/check_layer_rules.py` (rev A fails it, as expected: it was built to the old stack).

## 7. Physical-design lessons specific to a Pi HAT

- A HAT carries a female 2x20 receptacle on its BOTTOM side. Keep its footprint clear, and the area of the exposed GND heat pad
  over the SoC (with a gap filler: the stacking height is ~9-15 mm). On the default 6-layer stack (L6 carries parts,
  `docs/08-staged-layout.md`) other bottom-side parts are allowed where their height fits the stacking gap over the Pi's tallest
  parts; that is checked at gate A. The THT socket is still soldered by hand, after both reflow passes.
- Nothing may block the camera/display FFC connectors: cut a notch in the outline.
- A module with a PCB antenna needs no board, copper or parts around the antenna: put it at an edge with an outline notch.
- Keep the HAT's 3.3 V regulator enabled from the Pi's own 3V3 rail so it switches off in STANDBY.
- HAT+ ID EEPROM lives on GPIO0/1 only and must not share the user I2C bus.

## 8. Hand assembly with a camera (the placer, 2026-10-13; now `placer/` in this repo)

- Lock the camera view to the board on its drilled holes (copper rings), measured in an R - B image. Correlating a rendered
  board image failed (flux glare and tinned pads), and a dark-hole template locked onto the gaps between header pads.
- Use every hole, not just the mounting holes: those sit on two lines on a HAT, so they alone cannot fix the perspective.
  The 40 header pads plus 3 or more mounting holes fit to about 0.05 mm.
- Fix the focus on the board with a lens sweep. Webcam autofocus hunts when hands or packets come into view.
- Packet labels: DigiKey Data Matrix carries the DigiKey and manufacturer numbers as ISO 15434 fields (`P`, `1P`), and zxing
  shows the separators as U+241D-style symbols. LCSC QR codes carry `pc:` (LCSC number) and `pm:` (MPN). Put substitute order
  codes in the board's `config.json`; a bag printed with the substitute does not match the CAD BOM otherwise.
- On u-blox SAM-M10Q modules the red u-blox logo on the label marks pin 1 (data sheet UBX-22013293, figure 4).

**Numbering (2026-11-03).** Sections 9 onward were written on six board branches at the same time, so numbers repeated.
When the branches were merged into main they were renumbered in file order, and the references inside the lessons and in
the engine were updated. Older numbers in commit messages, board notes and chats map like this: main's 13, 14, 15, 16
and 18 are now 21, 22, 26, 27 and 30; pour-first GND (17 on PR #9) is 29; cs_probe's 19, 20, 21 and 22 (the gate B tidy
review, "lesson 22") are 32, 33, 34 and 35; NAV54L's 20 and 21 are 36 and 37; cs_rad's gate B (22 or 23) is 38;
cs_ptz's 20 and 21 are 39 and 40; cs_obd's 27 and 28 are 31 and 41. Cite a lesson by its title as well as its number.

## 9. Gate A on a 150 x 100 mm 6-layer board (cs_core, 2026-10-13)

The core board took 8 fix lists from its first placement (2026-10-11) to gate A approval (2026-10-13), after a 90 x 76 mm
draft was thrown away. Lessons are added here after each gate (owner, 2026-10-14).

- **Size the outline for routing, not for placement fit.** 436 parts on both sides of 90 x 76 mm (68 cm2) placed cleanly, but
  Freerouting stopped at 172 opens on 8 layers and left a board too dense for the owner to hand-finish. The redo at
  150 x 100 mm, 6 layers, all parts on top, reached gate A with no density problem. At scope, budget about 1.5 times the area
  placement needs, and prefer one-sided assembly when the enclosure allows it.
- **Hash a canonical form of the board, not the file.** The generator gives every item a fresh UUID, so the file hash changed
  on every rerun. KiCad writes a font thickness into hidden fields on its first save (1091 lines read as a moved placement).
  Opening a renamed frozen copy makes KiCad rewrite the project's `meta.filename` without a save. The lock (the field sensor boards' repo,
  `hardware/core/scripts/canon.py`, `approvals.py`) hashes the board with UUIDs removed, items sorted, hidden-field thickness
  dropped and `meta.filename` mapped back. Ask the owner to close a frozen copy without saving.
- **Re-open a gate for part numbers only.** When only order codes change (a fuse one size up, zero-ohm parts), a field diff
  between the pending copy and the approved one proves nothing moved, so the owner re-approves a short list, not the placement.
- **Anchor protection and decoupling parts to their pads, and check escapes at placement.** One auto-placer move left an ESD
  array 16 mm from its connector, a resistor landed under a module's pins and a DC/DC pin was boxed in. `escape_check.py`
  checks at gate A that every pin has a way out, and a mutation test (five planted faults, five caught) proves it bites.
- **Settle reference designators before the review rounds start.** List 2 renumbered 183 designators, and one brief sent a
  part to the wrong connector. Name each part in a brief by designator, value and position, so a slip shows.
- **JLC placement corrections come from each part's own footprint.** Public JLC rotation tables disagree (SOT-23: -90 or 180
  degrees). Fitting the part's EasyEDA footprint (by LCSC number) onto ours gives its rotation and offset; checked against the
  Fabrication Toolkit plugin's own output, 443 rows matched. The same fit aligns the LCSC 3D bodies, which JLC's assembly
  preview needs on every part.
- **Shrink the review as the findings shrink.** Multi-agent checks (8 to 18 checkers per list) found the most in the early
  lists and were expensive. Once a check finds only wording, one reviewer is enough, and a finding that comes back twice
  becomes a scripted check.
- **Numbers typed into several documents drift.** The decisions log, power budget, design notes and review sheet carried the
  same figures by hand, and each rerun left some stale (six wording fixes after one list). Generate them from the gate outputs.
- **Split work needs self-contained briefs.** The session that ran KiCad on the owner's PC acted only on the owner's own typed
  words and could not be messaged by the reviewing session, so every fix list had to stand alone, and approvals are recorded
  with the owner's words verbatim next to the hash. Running KiCad where the reviewer runs removes the hand-off.

## 10. Gate B on the same board (cs_core and its I/O board, 2026-10-14)

Gate B (power copper) took six fix lists after the first scratch runs (lists 9 to 14) and was approved on 2026-10-15.

- **Lay power trunks as tracks, not as a track with a zone over it.** The first build drew each L6 trunk twice: a wide track (so
  later routers go round it) and a link zone filled over the same path. The fill hugged everything nearby, so the edges were
  ragged, the widths stepped (5.0 / 3.75 / 1.58 mm on one rail) and the runs went at whatever angle the waypoints gave; the
  owner's verdict was "It looks messy". Rebuilt as tracks only: one width per trunk from its current and drop limit,
  horizontal and vertical runs with 45 degree corners, the long trunks side by side in one corridor, one short neck from each
  array via the run does not cover, and a trunk that does not fit at its width stops the gate instead of narrowing quietly.
  Keep a zone only where tracks cannot pass (a rectangle, said on the review sheet).
- **A grid A* draws staircases.** With eight directions at their true lengths, a slanted run comes out as single-cell steps
  (164 segments of 0.1-0.14 mm on one 5 V join). Pull the grid path into H / V / 45 degree runs over the same free cells, and
  keep the grid path as the fallback when the straightened copper fails the exact check. Copper that copies an A* path as a
  fixed pre-link carries the staircase with it: straighten it too.
- **Zones hide via current.** With the L6 zones gone, two solar via arrays went over 1.5 A per 0.3 mm drill: the trunk ended on
  the nearest via. Run a bar of the trunk's width over every via of an array and feed it in the middle.
- **A trunk takes via room from every part above it.** One run down beside a module corner left a pour piece on L1 without a
  via. Trial each trunk at full width on the board as it stands before the routers (a few seconds), then rerun the whole
  gate, and expect a moved trunk to move other copper.
- **Make run-to-run copper deterministic with pre-links.** A join that one run makes and the next misses (a VSYS tap, a sense
  bridge) is laid as a fixed pre-link before any router, so every later step goes round it.
- **Fallback routers hide narrow copper.** A far-island fallback laid an LED anode link at 0.15 mm for 8.8 mm on a 0.91 A path
  (29 of the 50 mV budget). Fallbacks try the net-class width first and print anything they lay under it.
- **Bind accepted exceptions tightly.** A via over its current rule is accepted by board, net, drill and position, with a cap
  set from the run plus 5 % and a stop limit; the gate's headline counts the accepted ones. Every gate output carries the
  board's approval hash, and a mutation test (each field broken in turn, 53 cases) proves the record check fails.
- **A dense 2-layer board cannot be power-gated first: its power copper boxes the signals in.** The I/O board's approved gate
  B (power pre-links, routed rails, GND pours with a 1.2 mm stitching grid) left 25 of 51 signal nets open after the
  autorouter and an A* finisher; tried alone on that copy, 15 had no route at any width. Each was opened by moving one power
  net (VBUS round the USB-C pins, a 3V3 rail, a crystal line round a pull-up). Re-pouring without the stitching did not help
  (an earlier note here blamed it). What worked: lay the USB-C D+/D- crossovers and CC lines by script before any power
  copper, route power and signals in one pass, keep the bottom (GND) layer vertical and dearer so its pour stays in
  unbroken strips, and check the GND return path after routing, not only at gate B. Where the placement is that dense, go to
  4 layers (solid L2 GND) at gate A; and on any board lay only sparse stitching (4 mm) before routing, the dense grid
  after it: through-vias block the inner signal layer too. (cs_io, list 14, 2026-10-15.)
- **A corridor along the board edge is not always possible.** On this board the bottom edge made the main charger feed too
  long for its 50 mV, and the top edge had the antenna keep-out. Say where the corridor runs and why on the review sheet.

## 11. Gate B and routing on a 4-layer I/O board with an isolated side (cs_io and core, 2026-10-15)

- **An isolated-ground region copied from another layer can put isolated ground under host parts.** The 4-layer I/O board
  took its inner layers' VE region from the bottom layer (`VE_SIDE["In1"] = VE_SIDE["B"]`). The bottom region had a notch
  round the VE connector's SMD pads, and L1 above that notch held host parts: the USB host port's ESD array and its D+/D-
  pair, the IR receiver and their caps. So L2 under them was VE_GND across the moat (host L1 GND over L2 VE_GND about
  42.5 mm^2). Every gate check passed; a reviewer reading the copper found it. Give each inner layer its own region,
  drawn for what really is VE side on that layer (here no notch: the notch held only SMD pads on L4), and check every
  inner-layer region against the L1 and L4 parts above and below it before gate B.
- **Check an isolated region per layer, not only per side.** Name in the review which host parts sit over or under each
  layer's isolated ground, and that the USB pairs and other fast lines run over solid host ground.
- **Give the router the power copper and the placement keep-outs.** A 6-layer routing pass that saw gate B's L1 link zones
  only as planes ran signals through them (VSYS to its 3V3 feed went 25.1 -> 52.4 mV, limit 50), put tracks, vias and
  later GND stitching into placement keep-out boxes (escape lanes, silk-label spots), and the GND stitching grid cut
  holes in the L5 rail islands. Every approved item was still on the board; only the fills and the boxes showed it. Make
  the outer power zones and the boxes obstacles for every signal pass (and for every finishing script), keep stitching out
  of inner islands, and rerun the power gate on the routed board, not only at gate B.
- **Routing-stage scripts must not write gate records.** A dangling-copper sweep on the routed board rewrote gate B's own
  `dangling.json`; committed, it would have failed the gate B record when the owner came to approve it. Routing-stage runs
  write to `route/`.
- **Gate records that hash their tools lock the tools too.** A one-line trial option added to the power-gate script changed
  its hash and every gate B record, approved ones included, stopped verifying. Put trial options in a scratch copy of the
  tool, or rerun and refreeze every gate that recorded it.
- **KiCad counts a thermal's spokes in the fill, not tracks.** A spoke-width track from a starved through-hole pad into the
  pour does not clear `starved_thermal`; a solid connection on that one pad (named in the record) does.
- **Record an approval only on the owner's own words for it.** A relayed reading of a terse "1. Approved. 2. Approved." was
  not enough to run the approval tool; it ran when the owner said "run the two approval commands" in the thread.

## 12. Hand finishing: stitching order, the owner's questions, inner-layer checks (field sensor boards, 2026-10-16)

- **GND stitching is the last copper on the board** (owner, 2026-10-15: "can you please open the core board and remove
  all the ground stitching vias, this step should always be after the routing is successful"). The 6-layer core's routing
  stage laid a 1.2 mm stitching grid before the last signal links were in: 1983 through vias that walled in the inner
  signal layers for the A* finisher and for the owner's hand routing. A via that no pad and no track lands on is
  stitching; taking all of them out (keeping fan-out vias, the nRF54 VIPPO and the vias a power-gate GND path carries
  0.1 A or more through) left no GND island, because every GND pad had its own fan-out via, and the power gate's GND
  returns read 12.0 and 11.9 mV against gate B's 15.8 and 16.6 mV (limits 20 and 18). Order now: route, hand-finish,
  stitching (refused while any signal link is open), final pour, finish gates; a finish gate checks the stitching ran
  on the very board it checked. Check first whether the approved gate B copy holds stitching vias (here it held none).
- **Hand edits break rules quietly; ask about every one** (owner, 2026-10-15: "I did break a few rules, lets make it a
  rule to always ask me these questions incase I make a mistake"). One hand-finish session on the 4-layer I/O board moved
  two approved parts (re-opening gate A), redrew 38 approved power items at the same widths (re-opening gate B), put 32
  signal tracks on the solid L2 GND plane, dropped 9 vias in SMD pads, ran a host USB line through the isolated side on
  L2 and split both USB pairs across layers. DRC showed 0 errors. After each capture the finish gates run and the
  hand-finish sheet opens with a keep / revert / fix question per breach; nothing is kept or reverted silently. A scripted
  clean-up proposal (move chains off the plane, vias out of pads with a neck, tie GND pieces) is tried on a copy and
  offered as the "fix" answer: here only 6 of 19 items had a clean scripted fix, because the plane-layer runs were there
  for want of room on every other layer.
- **A check that names inner-layer regions must read inner-layer copper.** The isolation check listed the 4-layer
  board's L2/L3 regions but tested F.Cu and B.Cu only, so a host USB line on L2 inside the isolated side passed. Test
  each region on its own layer, and add a mutation case per layer.
- **A trial must not be able to reach the real board.** A finishing tool ignored the trial-file variable the router
  honours, ran on the real board and saved it with every track locked (restored from git). Every tool that saves takes
  the same trial path, or refuses to run when one is set and it would ignore it.
- **Give the hand-finisher a fine grid.** KiCad 10's PCB editor starts on 0.5 mm, too coarse for 0.4-0.5 mm pitch parts
  (the owner, 2026-10-16: "the grid in KiCad has .5mm defaults"). Set a 0.1 mm working grid, fast grids 0.05 and 0.025 mm,
  and the connected-items override at 0.05 mm (tracks and vias snap finer, parts stay put). KiCad 10 keeps the grid in
  its app-wide pcbnew.json, not in the project, so change it with KiCad closed and keep a backup. The routers do not use
  it (Freerouting is gridless; an A* finisher has its own steps).
- **A blocked pad escape needs a rip-up nearby, not more layers** (the owner, 2026-10-16: "Youll notice thats what i had
  to do with the io board"). The 6-layer core's last 41 links each failed where they leave their pad: no clean spot for a
  through via within 2 mm, because routed copper on L1 and on the layers the via crosses walls the pad in. Adding two
  signal layers (8-layer trial, every copper item kept) closed none of them: Freerouting did not converge and the A*
  finisher joined 1. What helped: unlock only the AUTOROUTED copper within 1 mm of the open links' ends (never gate B,
  hand or scripted copper), let Freerouting route those nets with the open ones, then the A* (41 -> 36). Freerouting
  must see the placement keep-out boxes and the outer power-zone outlines as keep-outs in that pass: without them the
  first trial "closed" links through both, and taking that copper out put the count back to 40. A wider radius (2 mm)
  made it worse; keep a round only if it lowers the count with no new DRC error and every approved item still there.
  The routing stage now does this before any link goes to a person (rip_reroute.py).
- **Watch the router's own log.** A Freerouting pass with dropped nets logged a warning for every dropped wire at every
  write: a 5 GB log that filled the disk and slowed passes to 10 minutes each. Log errors only.


## 13. Gate A through the pipeline on a 4-layer motor board (cs_ptz, 2026-10-16)

- **Check a drawn footprint against the part's EasyEDA land before gate A.** The barrel jack's land, drawn from the
  maker's PCB layout view, put two of its three slots at each other's distance from the mouth. Nothing in ERC, DRC or the
  courtyard checks could see it. The tell was the CPL fit: a 2.4 mm residual "by geometry" where the pad numbers should
  have matched. Treat any custom footprint whose fit is geometry-only or above about 0.3 mm as unverified until the
  drawing and EasyEDA's land are compared pin by pin.
- **Mark hand-loaded parts in design.py, not in the fab files.** On a one-sided JLC load the owner fits the through-hole
  parts by hand. `hand=True` (design_lib.add) keeps them in the gate A BOM ("Fitted by: HAND-LOADED") and sets KiCad's
  "exclude from BOM / position files", so the JLC BOM, the CPL and the CPL check all skip them, and the fit never writes
  a TABLE row for a part JLC will not place.
- **A split land fools the geometry fit.** A 2-pad 2512 shunt on a 4-pad Kelvin land fitted 0.735 mm off centre, because
  the fit compares pad anchors and the Kelvin power pads have their anchor off the land centre. Work it out from the land
  outline and write a HAND row with the measured residual (the check's tolerance comes from it).
- **PADMAP cannot express a footprint that repeats a pad number.** KiCad's SOT-223-3_TabPin2 numbers the tab "2"; EasyEDA
  numbers it "4". Mapping 4 to 2 puts two EasyEDA pads on one averaged centre and the fit falls back to geometry anyway.
  Rely on the geometry fit plus the pin-name check (VOUT on both), and say so in the row.
- **Polarised parts with numbered pins need a person once.** JST SH, GH and XH connectors and a TVS array carry no pin
  names in EasyEDA, so the check asks for a HAND row. Look for EasyEDA's pin-1 mark at its pad 1, confirm the fit put it
  on our pad 1, and record that in the row; the next board with the same LCSC number passes without asking.
- **A two-pad diode can be numbered backwards in EasyEDA.** Its SMBJ51A (C1973217) numbers the anode 1 and the
  cathode 2, the reverse of KiCad's diodes, so the pad-number fit turned it 180 degrees: JLC would have fitted the
  clamp backwards across a 48 V input. The pin-name check caught it (0 names agree, 2 differ); a PADMAP swap
  ({"1": "2", "2": "1"}, as for the KT-0603R LED) refits it at 0 with both names agreeing. Read every POLAR row
  whose names differ before `--write`: a difference is either such a swap or two spellings of one pin (TI's
  OUTA / -INA against our OUT1 / IN1-, now in NAME_SYN) (cs_probe D46 and U35, 2026-11-13).

## 14. Gate A on a small one-sided camera board (cs_cam, 2026-10-16)

- **Check the courtyard sum before placing.** At 55 x 50 mm the top courtyards alone filled the whole board; 70 x 60 mm
  holds them at 58 %, with room to route. Sum the courtyards at scope when every part must go on one side.
- **JLC's Preferred Extended parts carry no extended-part fee.** The parts mirror flags them (`is_preferred`), and many
  UNI-ROYAL 1 % resistors moved there from Basic. `passives.py` now picks Basic, then Preferred, then other Extended
  parts; with four value swaps cs_cam went from 13 fee-paying resistor types to 6 (US$3 each per order).
- **An EasyEDA drawing can be mirrored, and so can a clone's land.** The Jushuo FPC's EasyEDA land has its contact row
  and nails the other way round from the datasheet's top view, and a JST GH clone at JLC has its land flipped. Draw the
  footprint from the datasheet, fit JLC's footprint by geometry (a `jlc_cpl.py` HAND row), and prefer the genuine part.
- **Not every part has a body to fetch.** JLC's own entry for the SG2002 has no EasyEDA model (`build_footprints.py`
  writes a simple body), and KiCad 10 ships no model for four more stock footprints (USB-C HRO TYPE-C-31-M-12, the
  MSK12C02 switch, Texas DSG0008A, WSON-8 8 x 6 mm): `models3d.py` gives them JLC's. The cloud has no stock models at
  all, so a render there needs them fetched, or every passive shows bare pads.
- **Lay the cap leads before asking for gate A on a fine-pitch part.** cs_cam's gate A was approved, then re-opened
  twice: the charger's PMID cap was 3 mm from its pin with the VBUS cap in the way (TI's first rule: PMID cap closest),
  and at the SG2002's 0.35 mm pitch caps sat in front of signal pins, so the microSD lines, the SD lines to the C6 and
  the camera lines had no way out and two caps could not be joined at all. Run `decap_links` on a copy of the gate A
  board and look at every signal pin's escape before the owner sees the package.
- **Give each fine-pitch supply pin a spur.** Its lead runs out along the pin's own line, then the rail via, the cap
  and the cap's ground via; the signal pins leave between the spurs. With 0.15 / 0.13 mm rules a 0402 pad needs 0.52
  mm from the next signal's centre, so three signals between two spurs need 1.6 mm where the pins give 1.4: nudge a
  spur line after the pins' escape strips. Hold the lanes (camera lines to the FPC, SD lines, USB, crystal) with
  `KEEPOUT_BOXES` so the auto-placer stays out. A box must reach within 0.1 mm of the pin tips (`BOX_PAD_TOL`), or
  the pins' own leads are refused inside it.
- **Re-open a gate A without moving the rest.** cs_cam's `scripts/pin_from_board.py` writes every approved spot to a JSON that
  `placement.PINNED` reads; unpin only the parts in the way. Then give the re-placed parts hand spots once reviewed:
  the auto-placer's choices shift with every other change (the reset FET group jumped 20 mm between two runs).
- **A clear strip is not a way out: test-route the fine-pitch part's signals alone before gate A.** cs_cam's second
  re-open passed the escape-strip check, yet caps just past the strips boxed in the audio, IR-cut and spare pins, a
  resistor sat on a planned trunk via, and three microSD lines had 0.945 mm between two supply caps where 0.15 mm lines
  need 0.97. A Freerouting run on that part's nets alone (every other part an obstacle, 20 passes, about 10 minutes)
  and a check of the 0.7 mm past each strip (where its via goes) found them before the owner did.
- **Freerouting won't pack a bus tighter than the pins.** Between two caps it fitted two lines where the rules fit
  three, and a different few pins failed each run. Prove a tight group by drawing it on a copy and running KiCad's DRC
  (at 0.35 mm pitch a bus can't turn 45 degrees together: stagger the jogs, one line at a time), and script the
  escapes at routing. A FinePitch class (0.1 mm lines) buys the room; set the board's `min_connection` to match with
  `placement.BOARD_RULES`, or the template's 0.127 mm flags every 0.1 mm joint.
- **Keep the rails out of the signal lanes.** route_fr's power pass ran 1V8 up the SG2002's camera lanes; with
  `FR_BOXES=1` the placement keep-out boxes bar the rails too, except a box that holds the rail's own pin and cap.

## 15. Gate A on a multi-bus OBD2 dongle (cs_obd, 2026-10-16)

- **Add up the courtyards before promising a shell.** The scope picked a plug-in OBD2 shell (a 64.8 x 41 mm board less the
  plug neck, screw slots and antenna gap). Every bus with its protection came to about three quarters of both sides,
  which means two reflows and parts in an unmeasured space under the board. Sum the courtyard area per side against the
  usable area at the parts stage, and offer the owner the shape choice (bigger box, longer case, fewer features) then.
- **A box on a pigtail beats a crowded plug.** Soldering a 16-wire OBD2 pigtail into 2.54 mm holes in J1962 order (with
  two cable-tie holes) keeps the board one-sided for JLC; the pigtail and any DigiKey-only part are hand-fitted and kept
  out of JLC's BOM and CPL (`no_bom`). 100 x 64 mm costs the same at JLC as 90 x 60 (both under 100 x 100).
- **A JLC rotation row belongs to one footprint library.** `jlc_cpl fit --write` keys TABLE by LCSC number, so a second
  board drawing its own copy of a part another board already uses rewrites that board's row. Borrow the first board's
  footprint (`FP_LIBS`) instead of drawing it again.
- **Pin a part EasyEDA has no footprint for.** When the stock pick has no EasyEDA footprint, its JLC rotation cannot be
  checked; pick another maker's part with one (a resistor here) and say why in design.py.
- **Dense placement: crystals and pin-anchored caps first, and anchor anything on a shared rail.** The default anchor
  (the most specific shared net) sent parts on the 5 V net to a diode by the USB connector 60 mm away. Explicit
  (part, pin) anchors and an order of crystals, then pin-anchored caps, then the rest placed all 310 parts.
- **Hand-fitted parts still need a 3D body.** No vendor model exists for a pigtail or a radial supercap lying flat; a few
  boxes and cylinders written as VRML (units 2.54 mm, +y up) by the footprint builder are enough for the render and STEP.
- **Count Extended lines early.** 75 unique Extended parts cost US$225 per order in loading fees, more than the parts.
  JLC's Basic resistors in 0603 cover about 80 values against 30 in 0402; moving 11 values to Basic ones (or to 0603)
  took 12 types off the fee (US$36 per order) with no change in function.
- **Two-sided placement: sort by height, not by group alone.** For the plug-in case the owner picked (85 x 45 mm, the
  right-angle J1962 plug soldered at the front edge), every part 2 mm or less went to a bottom-first group list (bus front
  ends, CAN FD controllers, expander, sensors, connector passives) and everything taller, every connector, the module,
  RF and the power stages stayed on top (`TOP_ONLY` from a height table). Result: 179 parts on the bottom, 102 on top,
  55 % / 26 % of each side. Mark hand-fitted parts as `no_bom` plus an MPN: a `lcsc`-based test catches every passive,
  because passives get their LCSC numbers later in the run.
- **A THT part reserves both sides of its whole courtyard.** The supercap lying flat blocked the bottom under its can,
  so the legacy-bus supply went elsewhere; plan bottom groups away from THT parts.
- **Pin-1 marks of bottom parts are on B.SilkS.** `gen_pcb.pin1_marks` read F.SilkS only, so two bottom parts' pin-1
  triangles landed on neighbours' pads (DRC silk_over_copper); it now reads both silk layers.

## 16. Gate B on a two-sided 4-layer dongle, and re-opening gate A (cs_obd, 2026-10-16, approved 2026-10-17)

- **Gate B can re-open gate A, and that is cheaper than forcing copper.** The first routed runs on the approved copy
  left 20 power pins open; the causes were placement calls (below), so gate A was re-opened (`REOPEN_GATE_A=1 gate-a
  --rerun`) and gate B was tried on the new copy with the approval checks skipped before asking the owner again.
- **Turn each converter so its switch pin faces its inductor.** The placer kept the gate A rotations, which put three
  switch nodes 4-8 mm long round their own chips. A 180 degree turn of each chip (and up to 4 mm on the inductors) made
  every switch node about 1 mm, laid as a scripted pre-link before the router. Check this at gate A: switch pin to
  inductor pad, by distance, for every converter.
- **A keep-out must not cover its own part's pads.** A vent keep-out drawn round a pressure sensor's whole footprint
  stopped every supply track reaching its pads; keep it to the box under the body, inside the pad ring.
- **Rails that reach fine-pitch parts need a class off the outer-only list.** route_fr keeps HighCurrent, Power and
  SwitchNode on the outer layers; a 0.5 mm Power rail could not reach 0.5 mm-pitch parts on the bottom. Rails for small
  loads get their own classes (0.4 and 0.3 mm here) that may use the inner signal layer, and are named in
  `POWER_NETS_EXTRA` / `GATE_B_POWER_EXTRA` so they are still joined and checked as power.
- **Do not let supply copper wall a part's ground pads in.** Scripted links, and then the router, joined a sensor's three
  supply pins round the outside of its package and left its two inner-column ground pads as a pour island. Lay the
  ground pads' own via and link before the router, and give the far supply pin its own via.
- **A MEMS mic's ground ring leaves a narrow corner gap.** 0.1 mm is the widest track through it with the class
  clearance; that is under KiCad's 0.127 mm connection-width floor, so it is an accepted warning with its reason.
- **Freerouting keeps only about 0.115 mm from the board boundary, whatever the clearances say.** The DSN boundary was
  inset by the edge rule less the pass's default clearance (0.28 mm), so 0.3 mm rails ran 0.22 mm from the edge under
  JLC's 0.3 mm rule. route_fr now insets by the edge rule plus margin less a measured 0.1 mm (`FR_EDGE_KEEP_UM`).
- **Fan-out vias must honour a pad's own clearance.** fanout2 used class clearances only, so ground vias landed inside
  the fiducials' 0.6 mm; it now takes a pad's local clearance as power_patch's exact check does.
- **Let power_join use the empty inner layer, with direction costs.** On a 4-layer board the join A* on L1/L4 only
  failed on every long gap; `JOIN_LAYERS=F.Cu,In2.Cu,B.Cu` plus `JOIN_DIR=1` (new: each layer's step cost from
  `ROUTE_LAYER_COSTS`, so joins run along each layer's direction) closed them. A 40 mm join needs a wider window
  (`JOIN_PAD`) and more A* nodes (`ASTAR_MAX_NODES`), set per board in `STEP_ENV["power_join"]`.
- **A join that ends on an enclosed pad is blocked whatever the window.** The DRC's nearest pair for one rail ended on a
  mic's supply pad inside its ground ring (its only exit a scripted 0.1 mm leg). A short scripted stub from the pad's
  cap to an open via makes the via the nearest item and the join's goal.
- **A pour island reads as Zone -> Zone at the zone's first corner.** When fan-out finds no via room for a ground pad
  and supply copper then walls it in, the DRC's unconnected pair is the two pours, placed at the zone outline's first
  corner (here inside the antenna keep-out), so power_join tries to route there and fails. Find the island
  (fill piece with no via) and script that pad's own via and link before the router. The routed recipe now runs
  `pour_ties` on gnd_pour's pours (`POUR_TIES_ZONES=*_pour`): a piece with no via and no track gets one via where one
  fits, a pad's ground tie rather than stitching; a piece too crowded for any via (a cap over a bottom part's pads)
  still needs the scripted link.
- **Every scripted link moves Freerouting's whole result.** One new pre-link changes the DSN, so the next run can open a
  different pin elsewhere. Fix each open item with a scripted link, then rerun the whole trial; budget several rounds.
- **A rail the router puts on JLC's 4-layer inner copper (15 um) drops two to three times as much.** The 5 V run to
  the pod switch was 0.4 mm, partly on In2: 190 mV against 100. `power_assist` (`RAIL_WIDEN`, from cs_ptz) widened it
  to 0.6-1.2 mm (85 mV); size every pre-link via that carries a whole rail by its current (a 2 A input needs a
  0.4 mm drill by the 1.5 A per 0.3 mm rule), since `VIA_TWIN` finds no room beside a via between fine-pitch pads.
- **A rail whose router route detours is cheaper to script than to widen.** Widening the 12 V input's 0.5 mm detour
  round a bottom transceiver to 1 mm only took it from 61 to 55 mV (limit 50); a scripted run straight from the
  diode (two vias beside its pad, 1 mm on the bottom under the transceiver's body, one 0.8 / 0.4 mm via at the buck)
  gave 35 mV.
- **Freerouting leaves the odd staircase in a rail.** Five 0.03-0.17 mm segments shifted a 3V3 run 0.13 mm sideways
  between two parallel 45-degree lines; copper_style fails it. `destair.py` (gate_b_routed, after power_assist)
  replaces each stair by the lines either side extended to meet, or by one 0/45/90-degree jog when they are parallel,
  checked exactly.
- **The power gate's ground path is slow on a two-sided board** (about 20 minutes of a trial here, the other seven
  paths under a minute in all): run the cheaper checks first and read their results while it solves.
- **A clean trial is not the real gate B's numbers** (approved 2026-10-17, `fd611a97`). Freerouting's power pass laid
  523, 532 and 556 items on identical inputs over three runs; the real run passed first time, but the 3V3 drop to the
  module went from 36 to 58 mV (limit 60). Leave margin in the trial (a path near its limit there can fail for real),
  or script the rails that matter so the router cannot change them.
- **The owner reviews in KiCad from one zip.** Project files are not on the owner's PC, so each gate (and the final
  board) goes out as a stand-alone project zipped and attached: the frozen board renamed to the project name, the
  schematic, the project's symbol and footprint libraries, any borrowed library copied in with its table entry
  rewritten to `${KIPRJMOD}`, and the 3D bodies only (models3d's EasyEDA working files carry machine paths). Check that
  every `${KIPRJMOD}` path resolves and that no machine path is left (cs_obd's `review_copy.sh`, in its own repo).
  Say which KiCad DRC warnings the owner will see there (parity field differences, board-only fiducials, silk clipped
  at the edge), so they are not read as faults.

## 17. Gate B on a 4-layer motor board through the pipeline (cs_ptz, 2026-10-16)

- **Freerouting keeps a neck for the whole trace.** Where a rail starts at a small pad, Freerouting narrows the track to
  the pad and often keeps that width to the next corner: VSERVO ran at 0.75 mm for 9.3 mm and 3V3 at 0.3 mm for 4.9 mm,
  and copper_style failed eight width steps. `neck_fix.py` (gate_b_routed, after route_fr) widens each narrow stretch
  back to the trunk width, or all of it but the last 0.95 mm before its next node, and checks every change exactly.
- **One 0.6 / 0.3 mm via per layer change is not a rail.** The router dropped single vias where 2-3 A changes layer
  (5 V at 2.9 A through two in series, VIN to both steppers at 2.0 A) against the 1.5 A via rule, and laid the camera's
  5 V at 1 mm over 62 mm (107 mV). `power_assist.py` twins the vias of the rails in board.VIA_TWIN (beside or along their
  tracks, else one size up) and widens whole runs of the nets in board.RAIL_WIDEN where they fit.
- **A pre-link reroutes the whole rail.** A 0.8 mm pre-link at the camera eFuse's input, meant to shorten a 0.3 mm
  neck, sent Freerouting a different way and the 5 V drop went from 52 to 79 mV. Pre-link only where the router cannot
  make the connection; for drop, fix the copper after the router (power_assist widths and vias).
- **Start a pre-link's neck inside the pad.** A 0.25 mm link from a 2.4 mm-long eFuse pad's centre was 1.55 mm long and
  failed copper_style's 1 mm neck limit; starting it 0.65 mm up the pad keeps the copper and passes.
- **Give the router a via pair where a load hangs off a trunk on the other layer.** The servo buck's input sat over the
  L4 VIN trunk with no via, so the router fed it round through the INA226's 0.3 mm sense via. Two pre-placed 0.8 / 0.4 mm
  vias, joined on both layers, fixed it.
- **Narrow pre-links set the power gate's raster.** The cell is the narrowest track in the crop / 8: with 0.15 mm links in
  a board-wide crop one path ran for over 20 minutes. Give paths whose sinks spread over the board h=0.1 and GND paths
  h=0.2 (cs_core's value), and crop them to the whole board when the router may go round the edge (an OPEN in the crop is
  not an open on the board: check the DRC).
- **The DRC reports a zone island at the zone's first corner,** not at the island, so power_join drew a track to the board
  corner. JOIN_NO_ZONES=1 leaves pour pieces to gnd_pour; find islands from the fill outlines, and give a boxed-in ground
  pad an escape via (a pre-link) or a link to a neighbouring pin of its own net.
- **Rehearse gate B on a copy, one run at a time.** `gate-b` refuses until gate A is approved (GATE_A_PENDING is for
  re-approvals of an approved gate A), so the rehearsal ran the same steps from a script; two rehearsals writing one board
  file at once spoiled both, so it now takes a lock.
- **A USB-C crossover does not always fit.** usbc_cross placed nothing on the 0.5 mm-pitch TYPE-C-31-M-12 at the 0.3 mm
  USB width; the pair is left to signal routing.
- **Approved gate B copper can wall in the signals.** The first routing run on cs_ptz left 58 links open: VIN ran on L1
  between each TMC2209's pin column and its connector and sense resistors, and 5 V twin vias sat in the lens connector's
  pin lanes. A driver whose supply pins share a pin column with its outputs (TMC2209 VS 22 / 28 among OA1, BRA, OB1,
  BRB) gets its output lines laid at gate B by script (`placement.PRE_LINKS`, closed per `GATE_B_SIGNALS`): out of the
  column at the pin width, widened clear of the pins, straight to the resistors and connector, one crossover per driver
  on L4 between two 0.8 / 0.4 mm vias, and the supply brought to its caps by vias from L3. Putting those lines into
  Freerouting's power pass instead did not help: it looped VIN right round the connector. Look at the routing room
  around every connector before gate B, not only at the drop.
- **Fix an approved rail's trunk before reworking around it.** After the stepper lines changed, Freerouting found
  another way for 5 V (round by the camera eFuse to the lens drivers, 79 mV against 50) instead of the approved L4
  diagonal. When gate B is reworked, lay the approved trunks as pre-links so the router keeps them, and keep new
  lines out of a rail's way out of its inductor (cs_ptz's pan OB2 crossed on L4 instead of cutting across it on L1).
- **Twin only vias fed by wide tracks.** power_assist twinned the 5 V rail's 0.3 mm escape vias too, and the twins
  blocked the lens connector's pins. A via fed by a narrow track carries no more than that track: board.VIA_TWIN_MIN_TRACK
  (0.45 mm) now gates the twin.
- **USB-C through a 6-pin ESD array by hand.** With the array's two DN pins facing the receptacle (DN B7, DP A6, DN A7,
  DP B6 in a row): both DN lines straight up to their pins, necked to 0.2 mm while they flank A6; each DP down to L3 by a
  via just above its pin, the two joined on L3 and taken up under the array to a via on the bar between its DP pins.
- **A Kelvin pair can need a crossover.** The INA226 has IN- left of IN+ while the shunt's sense pad for IN- is the
  nearer one, so one sense line crosses under the other on L3; keep its vias clear of the shunt's notched power pads.

## 18. Fine-pitch drivers by their connectors: gate A re-opened (cs_ptz, 2026-10-17)

- **Place a fine-pitch driver where its outputs can fan straight out.** Gate A put the two TMI8150B lens drivers (QFN-20,
  0.4 mm pitch, 10 output pins each) side by side behind their connectors, each with its own caps beside the output
  pins; routing left 25 of their lines open and gate A was re-opened. One driver now sits centred under its connector,
  turned so its output pins face it, and fans straight up on L1; the other, with no room under its own connector, sits
  beside the next one and takes its lines to L4.
- **Order a connector's pins round its driver's pin ring.** With the connector's pins following the driver's output
  pins in ring order, a 45-degree fan at 0.12 mm needs no crossing. Choose that order in design.py when the far end is
  free to suit (a lens harness is made to order); the old order put IR-cut at the far end and its lines had to wrap
  round the driver.
- **A driver's caps never sit over its output pins.** VDDIO by its own pin, the VM HF cap by a VM pin on a side with no
  outputs, the VM bulk on the supply branch.
- **0.4 mm pins into a via field: two staggered columns.** A via per pin in one line does not fit at 0.4 mm. Two
  columns 1.3 mm apart, 0.6 mm steps and a 5 V via in the middle let each 0.12 mm line pass between two vias of the
  other column (0.45 / 0.2 mm vias, about 0.2 mm gaps), and the L4 lines leave the field at 0.6 mm pitch.
- **A band of lines turning at 45 degrees stays planar when the outermost line turns first.** Close the band up (0.6 to
  0.5 mm) with 45-degree jogs, turn it past the connector's end, then fan out at 0.3 mm to a row of vias below the
  connector's 1 mm pins.
- **Freerouting joins wires at their ends only.** A pre-link that ends on the middle of another pre-link (a cap's stub
  on a via-to-via line, a stub on a bus) is connected in KiCad but open to Freerouting, which then ran a 1 mm 5 V loop
  to it. Give every line a vertex where another meets it.
- **Lay a dense fan by script with the power copper, then check the islands.** The scripted lens lines ringed a cap's
  GND pad and its pour piece became an island: turn the cap so its GND end reaches a via clear of the lines.
- **Pin an IC's logic supply when it sits by a connector.** Left to the router, a lens driver's 3V3 ran on L1 between
  the camera port's pins and its mounting pads and cut the L1 pour there: the camera's return was left one GND via at
  1.13 A of its 1.0 A. Lay that supply by script (here on L3 / L4 to the expander's 3V3 pin).
- **New scripted copper moves the router's other power routes.** With the lens lines in, Freerouting took the barrel
  jack's feed round by the screw terminal (25.4 mm against 19.9; 55.8 mV against a 30 mV limit). Pin every approved
  trunk the power gate is tight on, not only the ones in the way.
- **A hand-placed part can push auto-placed neighbours.** Two pull-ups 0.55 mm from the IMU's courtyard moved the IMU
  1.4-1.75 mm and broke a pre-link via at its cap. Read the placement diff for auto-placed parts that moved, and give the
  hand-placed part room instead.
- **Stitching only after routing.** The route stage's gnd_repair added 701 stitching vias to a board with 34 links still
  open; it now leaves the grid out while any other connection is open (GND_STITCH=auto), so the grid goes in on the
  route run after the owner's captured hand-finish.

## 19. Routing cs_ptz: vias Freerouting packs too close, necks, and smaller vias moving power copper (field sensor boards, 2026-10-17)

- **Move a too-close via; don't drop it.** Freerouting put 22 vias 0.002-0.09 mm under JLC's 0.5 mm hole-to-hole rule,
  and dropping them all left 11 links open. `route_fr.nudge_bad_vias` moves each one, with its track ends, up to
  FR_NUDGE_MM (0.25) in 16 directions (both vias half the step when both are new) and keeps the first spot that passes
  KiCad's own clearance; only 2 were still dropped and 5 links stayed open.
- **A widened neck can touch its neighbour by a micron.** Freerouting necked a track to 0.063 mm; widened back to 0.1 mm
  it was 0.0013 mm too close. `shift_widened` slides it sideways in 0.002 mm steps. `t.GetStart()` is a live reference:
  copy the point (`pcbnew.VECTOR2I(...)`) before moving anything, or the neighbours move with it. Compare SWIG objects by
  `m_Uuid`, never with `is`.
- **Smaller signal vias move the power copper too.** With 0.35 / 0.2 pre-link vias, Freerouting's power pass laid some
  rail segments differently (all gate B checks still passed). A board that changes its signal via re-opens gate B and
  should show the owner what moved (a before / after copper map).
- **The owner's gate B review (cs_ptz, 2026-10-17 22:50Z), four placement and copper lessons:**
  - *A pre-link through a via must end at it.* cs_ptz's own L3 VIN feed ran straight through two of the four stepper VS
    vias, so Freerouting saw them as open and added a second VIN line on L4 with a dogleg between them. `pre_links.py`
    now splits every pre-link at its net's pre-vias (`split_at`), so this cannot recur on any board.
  - *GND pads join the pours at gate B.* Only the power gate's SMD GND terminals need a via before routing (board.py
    `POWER_GND_PINS` with `STEP_ENV {"power_fanout": {"GND_FANOUT": "pins"}}`); everything else is tied down by the
    stitching after routing. cs_ptz went from 174 gate B fan-out vias to about 15. Then run the power gate and a DRC
    before calling it done: the input TVS's GND pad was left on an L1 pour piece that VIN copper boxed in (unconnected),
    and the camera link's two GND pins, one 0.2 mm via each (1.0 A), had carried 2.2 A only because a dozen nearby GND
    vias shared it. An entry can ask for more vias: `("j_cam", "3", 2)`.
  - *Put the bulk input cap's VIN pad on the trunk; leave the HF cap across VIN and PGND.* The trunk had dipped from TP1
    down to C5 and back; with C5 moved up under it the feed is one line, with a branch down to C6. Moving C6 up as well
    would have put its GND pad beside the VIN pin, away from PGND (the datasheet puts the input cap across the two), so
    it stayed. A moved cap can also take the router's trunk away: pin the trunk as a pre-link (with C5 up, the router
    dropped VIN to L4 through one 0.4 mm via at 3.9 A of its 2.0 A).
  - *A test point sits on its trunk or at the start of its branch.* TP3 ended a 9 mm VSERVO stub; hand-place test points
    (the auto-placer shifts them, and here it pushed a neighbouring one 0.35 mm when a cap moved next to it).
  - *The owner's 10-18 rules (section 26) apply to `GND_FANOUT=pins` too.* A `POWER_GND_PINS` pad over 1 x 1 mm takes
    its vias inside it (a 2 x 2 in a pad 2 mm or more across), vias already in it (a VIPPO array) count, and a neck is
    used only when no spot in the pad is clear (the run prints it). cs_ptz lost five necked vias (the two bucks' exposed
    pads, already carrying 2 x 2 VIPPO arrays, and the input TVS), and the ESP32-C6 module's 3 x 3 centre pad, whose GND
    pins the solid L1 pour already joins, took five thermal vias, its centre square and corners (`("u_mcu", "49", 5)`:
    a pad number with several squares spreads its count over them, `fanout2.spread`).
  - *Removing a parallel path can put a via at its limit.* With the L4 VIN dogleg gone, both stepper drivers' 2 A came
    up to the L3 line through one 0.8 / 0.4 mm via: 2.00 of 2.00 A, a pass with no margin. A 0.5 mm hole in the same
    0.8 mm pad (2.5 A) fitted where a 1.0 mm pad would have touched the next cap.

## 20. Moving a two-sided dongle from 4 to 6 layers (cs_obd, 2026-10-17)

- **Pick the layer count from density at scope, not after gate B.** 310 parts on both sides of an 85 x 45 mm board
  (281 loaded by JLC) passed gate B on 4 layers, but Freerouting then stalled at about 150 open links on every pass and
  the owner chose 6 layers: both gates went round again. Above about 7 parts per cm2 of board (both sides counted), plan
  the rule-9 6-layer stack from the start.
- **Moving to 6 layers keeps the placement, so pin it.** `pin_placed.py` writes every auto-placed part's approved spot
  to `scripts/pinned_revA.json`; placement.py loads it below its hand-placed table, so only the parts a fix names move
  (19 here) and `placement_diff.txt` lists exactly those.
- **Compare an RF match with the datasheet net by net, not value by value.** The CC1101 balun had the right parts and
  values, but the 220 pF DC block sat on the RF_N branch, so the RF_P inductor went straight to ground (RF_P shorted at
  DC). Check each node of the reference schematic (SWRS061I s7.2: L121-BAL-C124-GND) against the netlist.
- **Script the RF chain's placement as one line at its pins.** Auto-placed match parts gave 13-20 mm scripted lines;
  laying the chain as cs_core's (series parts on the line, shunts beside it, the pi and the u.FL at the end, offsets from
  the chip in placement.py) gave 1.4-4.6 mm with no via.
- **A crystal is not polarised: swap its pads rather than cross its lines.** Each CAN controller's OSC1 pin sat above
  OSC2 while the crystal's upper pad was OSC2, so the lines crossed: a via-pair hop (`SCRIPTED_VIA_HOP`, which must
  wait until the other scripted pairs are in) worked but walled a ground pad in. Swapping the crystal's pads 1 and 3 in
  the schematic (with the load caps) uncrossed them: 4.7-6.4 mm on one layer, no via. At gate A, check each
  oscillator's pin order against its crystal's diagonal.
- **USB on a two-sided board needs the bottom.** route_fr kept HighSpeed off L6, but the USB ESD part and series
  resistors sat on the bottom; `NOT_BOTTOM` is now a board key (cs_obd allows L6 for USB).
- **A pad under another part's pad on the far side cannot take a via.** The K-line chip's 3V3 pin sat under the input
  diode's pad, and the VSC inductor on top covers CAN controller U8 on the bottom: no via fits anywhere in such an
  overlap. Run the pin on its own side to a shared via clear of both (a pre-link), and route power round the stack.
- **A cluster-rectangle L5 island swallows other rails' pins.** The 12 V island was the rectangle round its input parts
  (11 x 15 mm) and covered the K-line chip's 3V3 pins: their pour pieces had no spot over the 3V3 fill (pour_ties: "0
  spots"). Draw such a rail by H/V corridors only (`ISLAND_CORRIDOR_ONLY`, ported from cs_probe), routed round other
  rails' pins. The region under a both-sides stack (an inductor over an IC) is via-free on L5: a clean corridor for a
  rail whose ends sit either side of it (3V3_MAIN here).
- **A long join the A* found once is not found every time: lay it.** A 36 mm 3V3_PER feed (to an unfitted LoRa
  footprint) joined on one trial and failed on the next after unrelated changes. It is now a pre-link along the path
  the A* found (H/V/45 legs, one via), so later steps route round it.
- **On a plane layer the tidy-up's neck stub must be a zone.** copper_tidy fixed a 0.1 mm neck where a 5 V via sat at
  its island's edge with a 0.2 mm track on L5, and check_layer_rules (rule 9: nothing but zones on L5) failed it. A neck
  on L2 or L5 now gets a small zone of the fill's net one priority up (`_zone_stub`).
- **A via two pads share carries both pads' current.** The buck's VIN pin got a 0.45 / 0.2 mm patch via into the L5
  block, the VLEG switch's source then joined the same via, and the power gate found 1.19 A in it (limit 1.0 A). Give
  such a via its size on purpose: pre-link both pads to one 0.6 / 0.3 mm `PRE_VIAS` via (1.5 A) and list the pad in
  `FANOUT_SKIP`, or fan-out adds a second via with its own lead.
- **Fan-out and join leads come out skewed; tidy them before the copper-style gate.** fanout2 runs its stub from the
  pad corner nearest the via, power_patch's last leg meets the pad off-grid, and group_join's bridge between two vias
  is one straight line: 5 leads failed copper_style's angle check on the first passing power gate. copper_tidy (with
  `COPPER_OCTILINEAR`) now redraws each as two or three 0/45/90 segments that pass the exact check; port another
  board's engine fixes (here cs_probe's) before a 45-minute gate B run, not after it fails.

## 21. Re-approving gates after hand edits (cs_io, 2026-10-17)

- **KiCad's DRC hides a track's second error.** By default kicad-cli reports only the first violation on each track. On
  the 4-layer I/O board a host USB line on L3 already had an accepted clash with a 3V3 via; its 0.13 mm clash with an
  isolated-ground via (the barrier rule asks 0.6 mm) showed only with `--all-track-errors`, and the owner had been told
  the closest isolated copper was 0.21 mm of FR-4 away. Every DRC that a gate, a question to the owner or a keep /
  revert decision rests on runs with `--all-track-errors`.
- **An owner's exception is one item, not a rule.** The owner, 2026-10-17: "keep all, this is an exception not a rule."
  Each kept breach is a line in the board's own file (DRC: type and both items' positions, 0.05 mm; layer rules: net
  and layer; via in pad: ref and pad; isolation region: region, net and spot), read by one shared reader in every gate,
  the hand-finish sheet and the fab README; no class or global rule is loosened, and the sheet stops asking once an
  item is kept.
- **A cut-off GND pad: search the piece itself, then the smallest change.** Two GND pads lost their pour piece's tie
  when the owner moved a part (its GND via went with it). A ring search round the pad found nothing; a scan of the
  pad's own fill piece on a 2 um grid against every layer's copper and drill found one spot at 0.006 mm over the rule
  (fine: it is the rule) and none for the other pad. The single-move analysis then showed one change that frees a spot:
  flipping the corner of a 3.4 mm crystal jog on L4 (straight-then-45 instead of 45-then-straight, same ends and
  length). Offer that as the "fix" answer, with the copy it was checked on, before any re-route.
- **The approval hash includes the zone fill, so freeze the file you posted.** Two refills of the same rebuilt gate B
  copy (identical items) differed by one collinear point in a pour outline, so their hashes differed. Post the hash of
  a file you keep, and freeze that file (no rebuild, no refill) once the owner approves; the runner refuses to freeze a
  copy whose hash is not the one he approved.
- **One message re-approves both gates when a part moves.** Gate B is built on a gate A approval, so a part moved by
  hand re-opens both. Build the new gate A copy from pinned positions (pin the neighbours too, or the placer nudges
  them), sync the routed board's silk to it, and rebuild gate B from the approved copy: the copper the owner removed
  out, his replacements in exactly, the copy compared with the new gate A (copper ignored), every gate B check rerun
  as a preview. Then one page with both hashes, the diffs and the power-gate table, and one line for the owner to send.
- **Never edit a shell script while it runs.** Bash reads a script as it goes; copying a newer version over the
  running file ended the run with a syntax error halfway (the board was unharmed, the later outputs were stale). Edit a
  copy, or wait for the run to end.
- **Loading a frozen copy can rewrite its project file.** Approval tooling that loads the frozen gate A and gate B
  boards rewrote their .kicad_pro meta filename. The hash ignores that field, but restore the files from git after any
  step that loads them, so the frozen folders stay byte-identical to what was approved.

## 22. Signal vias 0.2 / 0.35 mm (the owner, 2026-10-17)

- **Every signal via is 0.2 mm hole, 0.35 mm pad.** the owner's rule for all boards, made for routing room: the old 0.45 mm
  pad (0.2 hole) blocked channels between fine-pitch pins. `engine/vias.py` is the one place the size lives;
  `netclasses.py` (Default class), `route_fr.py` (Freerouting's via padstack), `route_finish.py` and `gen_pcb.py` (board
  rules and the `.kicad_dru` via hole minimum) all read it. A board sets `SIGNAL_VIA` in `board.py` only to differ.
- **0.15 / 0.25 mm only with the owner's approval.** A board may go down to JLC's multilayer minimum (0.15 hole,
  0.25 pad) when the owner approves it for that board: his words and the date go in `board.py` as `FINE_VIA_APPROVED`, then
  `SIGNAL_VIA = (0.25, 0.15)`. Without that key the engine stops on any signal via under 0.2 / 0.35, and the board rules
  keep 0.2 / 0.35 as their minimum.
- **Power, ground and thermal vias keep their own sizes.** Fan-out, pour ties, stitching, island arrays, power links and
  scripted DC vias are sized for current (at most 1.5 A per 0.3 mm via) and are not touched by this rule.
- **The hole clearance drops to JLC's 0.2 mm, or the smaller pad gains nothing.** JLC (capabilities page, seen
  2026-10-17): via hole to track 0.2 mm, inner-layer via hole to copper 0.2 mm, via hole to hole 0.2 mm, via pad at
  least 0.1 mm (0.15 preferred) over the hole. The board rule `min_hole_clearance` is now 0.2 (was 0.25). The THT hole
  to copper rule (0.3 mm) and the 0.5 mm hole-to-hole rule in the `.kicad_dru` stay as they are.
- **The via tier is a cost question: ask it at scope.** JLC prices a board by its smallest via, per order (not per
  board). The quote form has no free option for a 0.2 mm hole, whatever its pad, so count any hole under 0.3 mm as the
  paid tier (the capabilities page's "under 0.45 mm pad costs more" wording does not show on the quote). Every tier
  under 0.3 mm forces the 4-wire Kelvin test, and on 6 layers also FR4 TG155 (8 layers already use TG155). Quotes the
  owner took 2026-10-17: 100 x 100 mm, 1.6 mm, 5 off, OSP, 1 oz outer / 0.5 oz inner, epoxy filled and capped vias,
  standard build time (6 layers 8-9 days, 8 layers 10-11 days):

  | JLC "min via hole/diameter" | Added on 6 layers (TG155 + Kelvin + via) | 6-layer price | Added on 8 layers (Kelvin + via) | 8-layer price |
  |---|---|---|---|---|
  | 0.3 mm / (0.4 / 0.45 mm) | none | A$45.97 | Kelvin A$24.71 (always on 8 layers) | A$153.99 |
  | 0.25 mm / (0.35 / 0.4 mm) | 5.11 + 24.71 + 24.95 | A$100.74 | 24.71 + 24.95 | A$178.94 |
  | **0.2 mm / (0.3 / 0.35 mm)** (default) | 5.11 + 24.71 + 25.54 | A$101.33 | 24.71 + 25.54 | A$179.53 |
  | 0.15 mm / (0.25 / 0.3 mm) (owner approves) | 5.11 + 24.71 + 51.08 | A$126.87 | 24.71 + 51.08 | A$205.07 |
  | 0.1 mm / (0.2 / 0.25 mm) (1.0 mm board only) | 5.11 + 24.71 + 76.03 | A$151.82 | 24.71 + 76.03 | A$230.03 |

  So 0.2 / 0.35 mm costs A$55 an order over 0.3 mm on 6 layers and A$26 on 8 layers (which pay the Kelvin test
  anyway); 0.2 costs A$0.59 more than 0.25, so once under 0.3 mm use 0.2. 0.15 mm adds about A$26 more and 0.1 mm
  about A$51 more and needs a 1.0 mm board. The extra is per order, so it shrinks per board with quantity (about A$11 a
  board at 5 off on 6 layers). A board that routes with 0.3 / 0.45 mm vias saves it: set `SIGNAL_VIA = (0.45, 0.3)` in
  its `board.py`. Going from 6 to 8 layers costs about A$108 at 0.3 mm and A$78 at 0.2 mm. Pick the tier that matches
  the board's smallest via on the quote.
- **Approved boards re-open their gates when they adopt it.** The rules live in `.kicad_pro` and `.kicad_dru`, which
  the approval hash covers, so a board that changes its vias after an approval needs the owner's words again. Each
  board thread changes its own board.
- **Power classes keep their own via in Freerouting.** With the 0.35 mm signal via, a Power class asking for a larger
  via was given the signal via instead (cs_ptz). `route_fr.class_via` now gives Power, SwitchNode and the board's
  `POWER_CLASSES` (cs_ptz: Motor) their own via, HighCurrent its 0.6 / 0.3, and every other class the signal via (or
  its own when smaller); `KEEP_CLASS_VIAS = True` keeps every class's own via. The via-to-via spacing counts only the
  classes a pass routes, so a power pass keeps its own spacing.
- **Score route trials by what the A* finish leaves.** Scored straight out of Freerouting, cs_ptz's four trials picked
  one with 8 opens that route_finish left at 6, while a 9-open trial finished at 4. The routed recipe now runs
  route_finish inside each trial (`FR_TRIAL_FINISH`) and scores after it; trials.json keeps each trial's Freerouting
  count as `fr_open`.
- **A via on every GND pad at gate B blocks the routing that follows.** cs_ptz's gate B put a stub and via on each of a
  module's 13 side-by-side GND pads and on its ground pads underneath, a wall of vias across the routing channels before
  any signal was routed. The pour already joins them. Gate B now gives each group of a part's GND pads one via
  (`docs/08`, "Ground pads join the pours").

## 23. Routing a dense two-sided 6-layer dongle on its approved gate B (cs_obd, 2026-10-17)

- **The routing stage must see gate B's fills, not its own refill.** The route stage refills zones with KiCad's
  python, which ignores the project's rules: small gate B pours flooded (a 5 V pour at the USB ESD part grew round
  U16's pins), Freerouting's keep-outs came from those floods and walled in CAN3's pads. route_fr's keep-outs,
  zone_clear and route_finish's A* obstacles now come from the frozen gate B copy's fills.
- **A gate B pour between two far pads of a rail walls in every signal pad between them.** power_pours joins an open
  rail pair with a pour covering both ends: a 5 V pour from D18.2 to the J1850 reference R63.1 (11 mm) held 20 other
  pads, 6 of them unroutable; two 3V3 pours joined an expander's pins 21 and 23 round pin 22 and walled in its I2C and
  INT pins. At gate B, list every pour's other-net pads (`pours.py`-style) and fix each by a pre-link and a pre-via (a
  rail with an L5 island: an `ISLAND_CORRIDORS` leg under the far pad, then the pad's own via) before asking the owner.
- **A pre-via needs the exact check's margin, not just DRC.** A via 0.2 mm from a QFN pad passed a plain spot search
  and failed pre_links (0.22 mm); one 0.025 mm from its own pad failed the 0.05 mm via-in-pad margin. Search spots at
  clearance + 0.02 mm and own-pad + 0.05 mm.
- **Under a module's pin row, nothing goes through.** The expander sat on the bottom under the ESP32 module's pin row
  (0.85 mm pitch on top): no via fits between those pads, so every expander pin on that side must leave on L6 past the
  row before it can change layer. Check fine-pitch parts under another part's pads at gate A, not at routing.
- **A narrow L5 corridor gives power_patch no target.** power_patch shrinks an island by half the via plus 0.3 mm
  (0.55 mm) before placing a via, so a 1.8 mm corridor leg to one far pad leaves nothing and gate B falls back to a
  pour. Give that pad a pre-via in the corridor and a pre-link to it instead.
- **A rail pad group with no via of its own gets one from group_join, wherever it fits.** R88.2 and R89.2 (3V3, joined
  by a pre-link) got a via under the expander's pin 22, walling it in again; one pre-via per pre-linked group, placed
  where it blocks nothing, fixed it.
- **Shared ground vias (`GND_FANOUT=cluster`) can overload a converter's ground.** One via for the buck's two ground
  pins carried 1.13 A of its 1.0 A at the fuse rating; list converter ground pins on a power-gate path in
  `POWER_GND_PINS` so they keep a via each (cs_obd: U1, U2, U3; 232 ground vias went to 217, not fewer, because most
  parts have one ground pad).
- **Stitching vias keep the DRC's pair clearance.** gnd_pour's 0.17 mm via clearance broke the Power class's 0.2 mm
  (3 DRC errors); it now uses each pair's clearance plus the margin.
- **The A* finish on all four signal layers with an 8 mm window** took a trial from 94 to 78 open links
  (`FINISH_LAYERS=F.Cu,In2.Cu,In3.Cu,B.Cu`, `FINISH_PAD=8`); on the inner layers it now keeps each layer's direction
  (`FINISH_DIR`).
- **Most "wrong-way" copper is Freerouting's 45-degree runs.** route_report counts diagonals as wrong way; on this board
  L3 had 252 mm diagonal and 13 mm vertical, L4 182 mm diagonal and 17 mm horizontal (29 % and 37 %, rule 15 %).
  Freerouting reads `(snap_angle ninety_degree)` in the DSN structure (board-wide, outer layers included), untried.

## 24. Gate A on a 4-layer pocket probe, every part on top (cs_probe, 2026-10-16)

The probe (ESP32-S3, RP2350, meter, 16-channel logic probe, USB-C pass-through, three radios) went from scope to gate A
in one day on the pipeline: 426 parts on one side of 120 x 80 mm, 4 layers. The courtyard sum, the Extended-part fee and
parts with no EasyEDA footprint bit here as on cs_cam, cs_obd and cs_ptz (sections 13 and 14); what was new:

- **One-sided boards need about 55 % courtyard cover.** The scope's 100 x 60 mm was 86 % covered by courtyards alone;
  one side worked at 54 % (120 x 80), as on the core board (52 %). Offer the owner that size at scope.
- **Re-solve dividers and limits with Basic values before placement.** Eleven resistor and capacitor values moved to JLC
  Basic parts (a 3V3 feedback pair, an over-voltage divider, a charger input limit, USB series and termination
  resistors) and cut the Extended types from 83 to 72, about US$7 a board at 5 off. Each swap moved a set point a little
  (OVLO 22.8 to 22.1 V, 3V3 to 3.32 V, input limit to 1.67 A): record each in the decisions log.
- **KiCad's own stock footprints do not all ship a 3D body.** kicad-packages3d 10.0.7 has none for the HRO
  TYPE-C-31-M-12, RP2350's QFN-80, the WS2812B-2020, a 2.54 mm SO-4 and three TI QFNs. List the package with `dpkg -c`
  and add the part's EasyEDA body in `models3d.py`.
- **Take 3D rotations from the fit, never by eye.** Three of four hand-entered rotations were wrong. `fetch_3d.py --align`
  prints them (KiCad's model rotate-z turns clockwise; the CPL fit's angle is counter-clockwise).
- **Vendor pin-name typos go in the synonym table.** JLC's footprints for the BQ25628E and the TLP176GA name pins `PMD`
  and `CAT`; a `NAME_SYN` entry keeps the name check, where a HAND row would have dropped it.
- **Place regular strips by hand.** The 16 identical probe-pin protection cells under the header scattered when
  auto-placed; laid as a strip in `PLACE`, they line up with their pins and leave room for the bus beside them.
- **A tap on a card is not a recorded approval.** The owner tapped Approve on a project-chat card; the approval tool
  records only the owner's own typed words, in the board's thread. Give the exact line to type with the gate package.
- **Anchor every converter part and every supply cap to its pin, and try the power copper before the gate A package.**
  The approved placement had the charger's, buck-boost's and VIO converter's caps and inductors 3 to 8 mm from their
  pins and a flash decoupling cap 22 mm from the flash: they had no `ANCHOR` row, and the auto-placer's checks only
  measure anchored parts. A copy of the power copper found it after approval and gate A was re-opened. List every
  capacitor with a GND pad and no anchor at gate A, and reuse a proven converter cell (`_cell()`) where one exists.
- **Re-open gate A without moving what was approved.** `pin_placed.py` holds every auto-placed part at its approved
  spot (`PINNED`), the re-open re-lays only what it names, and `render_moves.py` shows the owner each moved area before
  and after: 69 of 429 parts moved, re-approved from four pictures.
- **Four layers did not carry 426 parts on 120 x 80 mm.** The power-copper trial left 56 supply links open and a signal
  trial did not finish one Freerouting pass in 22 minutes (547 links open); on 6 layers (playbook rule 9) the same trial
  left 14 before any hand-set link. At about 4.4 parts per cm2 with a QFN-80 and two QFN radios, start at 6 layers.

## 25. Gate B and routing on the 6-layer pocket probe (cs_probe, 2026-10-17)

Gate B went through on 6 layers with every power run as tracks; routing then hit Freerouting limits that the pipeline
now works round. What carries to the next board:

- **Freerouting routes through zones it was not told about.** KiCad's DSN export writes a zone as a `(plane ...)` of
  its net; a pass that drops that net drops the plane, and the router lays signals through the approved pours. The
  refill then cut 3V3 necks and `zone_clear` removed 242 items. `route_fr` now writes the filled polygons of every
  zone whose net the pass does not route as `(keepout ...)`s.
- **Test approved zones by their fill, not their outline.** `zone_clear` by outline deleted good tracks in the gaps
  of a pour; it now matches each zone to its gate B copy and tests that fill.
- **Route a high-clearance class in its own pass.** The DSN has one default clearance, the worst pair of the classes
  in the pass, so a 0.6 mm meter class made every rule 0.63 mm (3197 violations, 30 minutes a pass). Route signals
  first without it, then a barrier pass for it, with the cross-class rule written as keep-outs.
- **Keep rails off the inner signal layers in the router.** Rail nets in signal classes went down L3/L4 and failed the
  layer rules (rule 9). `route_fr` puts them in a `<class>__rail` DSN class on the outer layers only.
- **Freerouting does not know the hole clearance.** It keeps a class's clearance from a via's pad, not the board's
  hole-to-copper rule, and `route_fr` widens necked tracks after the import. `drc_clear` runs KiCad's DRC after the
  routers and removes routing-stage items in clearance errors (never gate B copper), and `route_finish` lays those
  links again.
- **Set limits per pass, and reuse a finished pass.** The signal pass took about 9 minutes a pass and levelled off
  near 50 open by pass 12; the plane-net pass never finished here. `FR_PASSES_<PASS>` / `FR_TIMEOUT_<PASS>` (in the
  board's `STEP_ENV`) set each pass, and `FR_REUSE=1` reuses the old session file when the patched DSN is byte for
  byte the same. Freerouting is deterministic for the same DSN.
- **No GND stitching in the routing stage** (`GND_STITCH=0`): a stitching grid before routing added 1286 vias that
  the router then had to go round (section 12's rule, now a board setting).
- **Signal vias 0.35/0.2 mm** (owner, 2026-10-17): JLC charges more for holes under 0.3 mm, so a 0.2 mm hole costs
  nothing extra and a 0.35 mm pad routes far better than 0.45. `board.SIGNAL_VIA` and `MIN_HOLE_CLEARANCE` drive
  `approvals.via_rule` (every non-power class of the routing copy) and the router's signal padstack. Power and
  thermal vias keep their sizes; 0.25/0.15 needs the owner's approval each time.
- **Never edit a trial's config while a long run reads it.** The pipeline re-reads `board.py` per step, so an edit
  mid-run mixes two configurations in one result.

## 26. Fan-out vias in the pad (the owner, 2026-10-18)

- **A GND or power fan-out via goes in the pad when the pad is larger than 1 x 1 mm.** Hand-routing cs_core rev A, the
  owner: "This section has ground pads connected via tracks, the via could have gone directly into a pad and saved room
  for other tracks." The gate B fan-out put each via beside its pad with a short neck, which spends the channel between
  pads that signal links need later. His standing rule (2026-10-17) accepts vias in pads over 1 x 1 mm (order filled and
  capped via-in-pad), so the fan-out tries the pad first and a neck only when the pad is smaller or the via does not fit.
- **A local GND pour, not a track and via per pin, round modules and fine-pitch chips.** Same session, round the
  companion module's GND pins and its 9-square exposed pad: "This section has lots of vias and tracks. It could have been
  a polygon pour with less tracks." A small L1 GND zone over the GND pins and the exposed pad (thermal relief where a pin
  must solder), with a few vias into the pad, joins them all and leaves the channels round the part for signals.
- **Every scripted route is straightened too, not only power.** Same session, at the NFC antenna filter's lines: "This is
  a bit messy, why not 45 or straight like previous routing instuctions?" The scripted-net router (RF, NFC, crystals,
  sense) kept its A*'s 0.1 mm grid jogs because the straightening pass was switched off for it. Pull every A* route into
  H, V and 45 degree runs, then check it exactly against its class's clearance.

## 27. Re-freezing gate B after hand finishing, the GND clean-up, fab variants (cs_core, 2026-10-19)

- **A gate check follows every rule the owner changes.** The escape check still placed 0.45 / 0.2 mm vias two days
  after the owner made every signal via 0.35 / 0.2, and it refused a via touching its own pad that he had kept by name.
  On the re-frozen gate B copy that alone failed pins the board had routed. When a rule changes, grep the checks for
  the old value; when the owner keeps a breach by name, every check reads the same named-exception file.
- **Build an approval copy from the routed board with the board's own outer fills.** Refilled on a copy that has no
  signal tracks, the outer GND pour floods the pins' escape channels and the outer power zones grow into them, up to
  the GND fill (a clearance error that is not on the board). Take the L1 fill from the routed board; refill the rest.
- **Pour first, then delete what the pour already does.** With L1 / L6 GND pours in place, 820 of 821 GND tracks and
  half the GND vias joined nothing the pour did not. Remove them all, refill under the project's rules, run a full DRC,
  and put back only what it then shows unconnected or newly in error. Keep the vias that do a job: in a GND pad, the
  power stage, one per decoupling cap, RF ground, and the only via tying a pour piece to the plane (28 pieces floated
  without them).
- **Connectivity is KiCad's DRC, not a script's own trace.** The stitching script's group trace covered only the outer
  layers, so every pour piece tied to the L2 plane by its own via looked apart, and it spent two hours trying to route
  GND tracks back in. Decide "joined" by the DRC's unconnected list.
- **Distributor sites are read by people.** DigiKey asks for a human check and Mouser refused lookups after about 45
  parts: never push past either. A shopping list keyed by manufacturer part number uploads to both sites' BOM tools,
  which show live stock to the person; Chinese-brand parts JLC uses come from LCSC with the exact part.
- **Fab variants from one board.** A "JLC loads everything" package and a "Basic parts only" package differ by the
  extended-part feeder fee (US$3.07 per line on Economic PCBA) against the parts the owner must buy and hand-fit. On a
  dense board the second pays for itself only if the owner can place fine-pitch parts; Standard PCBA charges a fee on
  every line, so price both.

## 28. Gate B on the small camera board (cs_cam, 2026-10-17)

- **Lay a fine-pitch part's rails by hand before the routers.** On the SG2002 (QFN-88, 0.35 mm pitch) the routed
  gate B left 17 power links open: the power pass and `power_join` could not reach supply pins that sit between signal
  pins. Every rail is now a pre-link: a via at the end of each supply pin's spur (on the spot the gate A escape plan
  left for it), the 0V9 core rail as a 1.2 mm ring on L4 under the chip fed by a 1.4 mm trunk, the I/O rails as bars on
  L3 between the VIPPO via rows. Plan the spots on a copy with the neighbours' escape strips drawn, then let the pre-link
  check (`pre_links.py`) prove them; it stops at the first failure, so a scratch copy that lists every failure saves runs.
- **A rail the router joins in pieces needs one fixed feed.** 1V8 came out as three islands (the LDO and one pin, the
  chip's other pins, a level shifter) with nothing wrong in DRC but the opens. A single pre-linked trunk from the
  regulator to the main group, with the stray pin's via tied to it, fixed all three.
- **Check the other side's footprints.** An unfitted bottom-side U.FL and LoRa module still own their pads and
  courtyards on L4; two planned vias failed against them.
- **A trunk under a connector's pad row blocks its second VBUS pair.** USB-C A9/B4 could reach VBUS only through a
  via north of its pad, inside the PTZ input trunk's L4 corridor; the trunk moved north under D1 and the pair now drops
  to L3 under the pad row and comes back up on the A4/B9 lead. Leave the strip just past a USB-C pad row free on every
  layer for the VBUS pairs.
- **`decap_links` must keep to the 45-degree grid.** Its direct pin-to-cap candidate was laid at any angle and failed
  `copper_style`; it is now offered only when it already lies on the grid.
- **Freerouting's neck-downs fail the one-width rule.** At a small pad Freerouting narrows a track (0.1874 mm against
  the 0.25 mm Rail_SG class) and keeps the narrow piece going past the pad, up to 2 mm; its optimizer also leaves
  zig-zags of 0.01-0.3 mm segments. `copper_tidy` now widens the narrow side of each width step `copper_style` finds
  (round after round, until the step reaches a pad or via, or only a short neck at a pinch is left) and redraws each
  stair as a straight line or one dog-leg, every change checked exactly. On cs_cam's trial it cleared 9 of 11 width
  steps and all 3 stairs; the other two were pre-link steps at a joint that is not a branch, fixed in `placement.py`
  by splitting the trunk where its branches leave.
- **Signal lanes need the GND pour kept out too.** The routed gate B's L1 GND pour filled the SG2002's camera, SDIO
  and microSD lanes (placement keep-out boxes) and `keepout_check` failed 16 fills. The gate B pour now cuts every box
  that keeps tracks off its layer and allows no GND pad (`gnd_pour` POUR_CUT_BOXES=1); a pour already on the board is
  not redrawn after routing, so the lanes stay free of L1 GND fill.
- **FR_BOXES opens a whole box to the rails when one supply pin's spur is in it.** Freerouting has no per-net keep-out,
  so a box with an allowed supply pad is left out of the power pass's keep-outs; the router then fed the NAND flash's
  3V3_SG from a cap through two SD-line lanes. Give every load beyond a lane its own pre-linked feed.
- **DRC a scratch board with its own rules.** `kicad-cli pcb drc` on a lone `.kicad_pcb` uses default rules (243 false
  errors here); copy the `.kicad_pro` and `.kicad_dru` beside it first.
- **Give the owner a KiCad project to open.** `review_pack.py` zips the project (board, schematic, rules, libraries,
  3D models, other projects' footprints copied in) so the owner can review a gate in KiCad on his own PC.

## 29. Pour-first GND: the ground is planned at gate B (the owner, 2026-10-18; cs_core and cs_cam, 2026-10-19)

- **The ground was wired four times, and the last time made the other three redundant.** On cs_core rev A, gate B's
  fan-out, Freerouting's planes pass and the routing stage's second fan-out each joined every GND pad to the plane; only
  then did the L1 / L6 pour arrive, and it bridged 814 of the 818 L1 GND tracks on its own. Every one of those stubs and
  vias had been an obstacle for the autorouter and for the hand routing. The owner: "Think hard about how we can capture
  this earlier in the power routing so that we dont end up with the messy GND tracks and vias that also make routing
  tricky." Rule: pour-first GND (`docs/08` section 1, `engine/gnd_roles.py`): gate B gives each GND pad one rule, draws
  the outer GND pours and proves they reach every pad left to them; routing never wires GND; `pcb.py <board> tidy` cleans
  up after hand finishing.
- **One rule per GND pad, decided once and read by every later step.** In order: a via in a pad over 1 x 1 mm; a stub
  inward to the exposed pad for a fine-pitch pin beside one (escapes go outward, so inward is free); its own via for a
  power-stage part and a `POWER_GND_PINS` pad; its own via near RF; one via per decoupling cap, shared when two caps' GND
  pads sit close; the pour for everything else. Three traps found writing the classifier: a connector's side tabs are
  big GND pads but not an exposed pad (the pad must hold the footprint's centre); a board that keeps its switch nodes in
  the Power class needs them found by topology (an inductor pad's net that is not a power gate rail); and a heavy sink
  with many GND pads (a radio module) is not a power stage, its pads stay on the pour.
- **Predict the pour before trusting it.** The reach check fills the GND pours on a scratch copy with every IC pin's
  escape strip kept as copper of its net, and counts a fill piece as tied only when it holds a GND via, a through-hole
  GND pad or a pad that has its own via. A pour pad on an untied piece gets a decoupling-style via at gate B, and the
  ground map shows the owner every pad's rule over the predicted pour.
- **Check every GND pad that has no copper of its own, not just the pour pads.** cs_cam's first pour-first gate B passed
  the reach check with eight decoupling caps' GND pads on pour pieces no via tied: the fan-out had found no room for
  their vias, and the check only looked at the pads whose rule was "pour". KiCad's DRC listed the pieces as unconnected
  GND, but the gate B summary only counts power nets. Rules now: the reach check covers every GND pad without its own
  via or track; an unreached pad gets a decoupling via, then one via inside its predicted pour piece (the fan-out's size,
  then the 0.35 / 0.2 mm signal via; clear of rail islands when it can be, through one when the piece lies over it); and
  `gnd_reach.py --verify` runs again on the finished gate B board, so the gate B record's `gnd_reach` check reads a
  result that carries the board's hash. When a rail lead would wall a cap's GND pad in (two caps on cs_cam: a 3V3 lead
  looped round each), place that pad's GND via with the pre-links, before the rails are routed, and the router goes
  round it.
- **The tidy proves each removal with KiCad's DRC and the power gate.** It removes every free outer-layer GND track,
  refills and puts back what the DRC then shows unconnected or newly in error, then does the same for the GND vias no rule
  keeps (in a pad, power stage, decoupling, RF, stitching, the only via of its pour piece). If the power gate fails after
  the tidy the board is put back as it was. `BOX2I.Distance` returns 0 through KiCad 10's python bindings: inflate the
  box and test `Contains` instead.
## 30. Hand finishing, long runs and the finish gates (cs_core, 2026-10-18 and 19)

- **A script's fix runs every rule, not only the one it fixes.** The first fix for an overloaded VSYS via put a new via
  in a 1.0 mm pad, which the via-in-pad rule (pads over 1 x 1 mm only, section 26) does not allow. Every via a script
  adds goes through the via-in-pad test. An overloaded power via first tries a bigger drill in the same place: the power
  gate rates a via by its drill.
- **Hand finishing re-opens the gates.** A moved part re-opens gate A and re-drawn power or GND copper re-opens gate B.
  After each capture, list every moved part (ref and distance) and every changed gate B net, ask the owner keep, revert
  or fix for each, and ask for both gates in one typed line at the end.
- **Vias in small pads creep in by hand.** Each hand-finish round added a few more (17, then 4). The capture report
  lists every new via in a pad under 1 x 1 mm by name, so the owner keeps or moves each one.
- **Rebuilding gate B from a hand-finished board** (with section 27's outer fill): the nets the owner re-drew take the
  board's copper exactly, every other net keeps its approved copper, and the inner layers are refilled. Taking L6's fill
  from the board as well gave a 0.117 mm clearance error, so only L1 comes from the routed board.
- **Checks on big pours need a fast path.** The escape check took hours on the outer GND pour. One pass per tile, with
  the pour's edges in blocks, gives the same answer in about a minute. Time a check on the biggest board before it
  becomes a gate.
- **Long runs outlive the session.** The PC session parks when idle and lost the run in progress. Run the power gate,
  the escape check and Freerouting detached, writing a result file; a restarted session reads that file first, then
  reports it or reruns.
- **KiCad rewrites `.kicad_pro` on save** (DRC exclusions, ERC severities, a trailing newline). Restore the approved
  project file after each capture, and close a gate copy without saving.
- **Every track is H, V or 45 degrees, at the finish gate.** The owner, hand-finishing cs_core: wobbly gap-fill tracks
  passed DRC and every gate, because the copper style check covered only the rails. The finish stage now also runs
  `copper_style.py --layers all --nets .` (angle and staircase items, every net and layer; `board.COPPER_STYLE_ALL`),
  and lists each leftover by position for the owner. Straighten after each capture before the gate runs.
- **Each fab folder carries the owner's shopping list.** The owner (2026-10-18): "include in each fab folder a shopping
  list of parts that I need to order. Preference will be digikey or mouser". The fab stage writes `SHOPPING_LIST.md`
  from the gate A BOM and board.py (`FAB_CONSIGNED`, `FAB_HAND_FIT`, any line with no LCSC number; `FAB_QTY` boards
  plus spares), with DigiKey and Mouser BOM-upload files keyed by manufacturer part number and an LCSC file for parts
  neither carries. Nothing is looked up or put in a cart (section 27); a line with no MPN is flagged before order day.

## 31. Pour-first GND on a two-sided board (cs_obd, 2026-10-19)

- **The planes recipe's own power steps wired the pour pads.** `power_patch` and `power_join` predate pour-first and joined
  every GND pad they found: 145 GND tracks on cs_obd, 15 of them from the nRF54 module's GND pins to its own centre pad.
  Rule: on a pour-first board `power_patch` leaves the `pour` and `in_pad` GND pads to the pour (counted as `pour`) and
  `power_join` skips GND pairs; the pour and the reach check's vias carry GND. GND copper at gate B went from 206 vias /
  339 tracks to about 120 / 160 with that change alone.
- **On a two-sided board a big pad's centre via is often refused**: a part on the other side sits under the pad's centre
  and the via would be too close to its pad. The fan-out then put a via beside the pad and a stub to it, the neck the
  owner's rule forbids (section 26). Rule: `fanout2` scans the whole pad, nearest the centre first in 0.05 mm steps,
  for a spot that clears everything; when there is none the pad goes to the pour (`in_pad -> pour`), never to a stub. On
  cs_obd 3 of 9 such pads found a spot off-centre and 6 rely on the pour (a crystal's and a connector's GND pads, two
  caps, one module pad); the reach check treats them as pour pads and maps them grey.
- **A track that ends on a pad's rounded corner is still on the pad.** The reach check counted a pad as wired only when a
  GND track ended inside it, so an 0402 whose stub ended on its rounded corner looked unwired. Count an end within half
  the track's width (`pad.HitTest(end, width // 2)`).
- **An A* power join can wall a small GND pin in, and moves between runs.** On run 5 a 0.2 mm 3V3_PER join from the LoRa
  footprint ran beside a SOT-353's pin row instead of over the 3V3_PER trunk 0.7 mm away, and with that part's own supply
  lead it boxed its GND pin in: the reach check failed on a pin every earlier run had reached. A pin that was reached
  before and is not now points at a join that moved. Rule: lay such power links as `PRE_LINKS`, so later runs can't move
  them; where a GND pin sits between two leads of its own part, check its way out to the pour on the ground map.
- **Check the width of every power join, not just the drop.** With fewer GND vias the joins found new paths, and the
  later rounds narrow to 0.2 mm: the pod switch's 0.68 A 5 V feed came out as 25 mm of 0.2 mm track (the Rail class is
  0.4 mm). The power gate still passed (65.9 of 100 mV), so only a look at the copper caught it. Rule: a feed that
  carries a real load is a `PRE_LINKS` entry at its class width (or the board sets `JOIN_CLASS_W=1`); compare each
  rail's copper with the last gate B package before sending a new one.
- **Run a routing trial's power gate before asking for gate B: the pours that carry the return at gate B are cut by
  routing.** On cs_obd the buck's ground return spread over the whole L1 / L6 pour at gate B (busiest GND via 0.77 of
  1.0 A), but on the routed trial the signals had cut the pours and 1.05 A gathered in the one 0.45 / 0.2 mm via in the
  buck's exposed pad. The fan-out could place only one via there (the bottom parts' pads sit under the pad), and
  `VIPPO_ARRAY`'s square grid hit those pads too. Rule: a converter's exposed pad gets several vias at gate B
  (`board.VIPPO_PAD` plus `PRE_VIAS` at spots that clear the other side's pads, and `FANOUT_SKIP` for the pad); on
  cs_obd four 0.5 / 0.25 mm vias took the busiest GND via to 0.32 of 1.25 A.
- **Result on cs_obd** (gate B, 6 layers, parts on both sides): GND at gate B went from 217 vias / 313 tracks (one via per
  group of a part's GND pads) to 117 vias / 125 tracks, all vias from 321 to 216, and the ground return drop from OBD
  pins 4/5 to the buck fell from 5.4 to 1.8 mV at 2 A; the reach check gave one pad a via of its own.

## 32. Gate B review of the pocket probe (cs_probe, 2026-10-25)

- **Gate B copper meets the finish stage's every-track rule.** Gate B passed every check with 21 staircases on the
  scripted RF and crystal lines (route_scripted keeps the A* path as laid) and 19 skewed GND and bench-output leads, all
  frozen copper the finish stage's `copper_style_all` would fail and nobody may change after the approval. With
  `board.COPPER_TIDY_ALL`, copper_tidy runs its octilinear pass and stair fix on every net and layer, and gate B checks
  every track before the power solve (cs_probe: all 37 fixed, 0 left).
- **A tidy keeps every pad its line runs through.** The first every-net stair fix joined a run's two tips with one
  straight line, and the RFDET_RF run passed through C129.1, a shunt cap's pad on the line: the straight line missed the
  pad and opened the net (gate B run 13; the scripted-net check caught it). Run 14 then cut a T: the run was seeded at
  CC_RF_P's junction with both branches, so its two tips were the branch ends and the straight line dropped the third leg
  to U37. copper_tidy now seeds a run with one track (a junction ends it), walks the run in order, keeps one vertex inside
  each pad it crosses, straightens piece by piece between them, and keeps a fix only if the new copper still reaches
  every same-net pad, via and track the old copper did (touches()). Check a tidy with a per-net island count, not the DRC
  unconnected list: kicad-cli caps that at 499 items before routing. Two stairs can meet at one junction and be reported
  at the same point (run 17: CC_RF_P's L4 leg was fixed, its C116 leg never tried, and the every-track check stopped the
  run), so each run is tried once by its tips, every short leg at the point in turn, not once per reported point.
- **A pre-link ends on a pad.** A signal stub to a lone via is joined on one layer only, so the dangling step deletes it
  with its via (run 11 lost both new exits). Carry the link through: via, the other layer, a second via, the pad.
- **A power pour's bars box in the pins beside it.** power_pours draws a pour from a power pin that found no join to the
  nearest one of its net, ends plus 0.8 mm; its inner and outer bars run along the pin row. The per-pin escape check passes
  each pin alone while two or four neighbours share one exit (the RP2350's LINK SPI pins, then its USB pair). Pre-link such
  pins (and their decaps) to pre-placed vias so no pour is drawn, and run a group test at the nets' class rules (a
  max-flow or a greedy pin router over the part) as well as the per-pin one.
- **Run the group pin test on every frozen gate B, not once.** power_join takes its pairs from kicad-cli's DRC, which
  lists different end points from run to run, so which joins fail, and where pours land, changes with every rerun. On
  cs_probe, runs 14 and 18 drew a VSYS pour that boxed the charger's /PWR_INT pin, run 16 a 3V3 pour that boxed the VIO
  converter's feedback pin, and the runs between them drew neither; each passed every gate B check. A pour that shows up
  once is a join to lay as a pre-link, so the next run cannot draw it.
- **Nothing heavy beside the power solve.** Review agents' own power solves on the same 4 CPUs pushed a run past the
  2-hour background limit before its power gate finished. Reviews of a run read copies and run niced, cheap checks only.
- **Lay a current monitor's Kelvin legs as pre-links, and test them by cutting the pad out.** The first cs_probe gate B
  passed every check while one INA226 read its shunt through the target-supply copper (about 13-15 % high), one through
  the L5 islands and one had no sense copper at all: the power links and pours reached the sense pads first. Each leg is
  now a pre-link from the shunt's inner pad edge to the monitor's pin (an L6 hop where it crosses its own IN- link), with
  the shunt and sense pads in FANOUT_SKIP so no fan-out via joins them to a plane. A plain island count says nothing
  here, because the power copper overlaps the shunt pad: subtract the shunt pad's polygon from every item and check that
  each sense net then touches its power net nowhere (cs_probe run 21, all six legs).
- **Give a switched supply that is not a gate B rail a class of its own.** QW_3V3 (0.2 A to the Qwiic and Lepton
  sockets) went into a "Supply" class at 0.3 mm with `placement.OUTER_ONLY_EXTRA`, so the router keeps it on L1/L6. A
  class added after gate A lives only in placement.NETCLASSES (route_fr rebuilds the DSN classes from it): the
  .kicad_pro classes are frozen with gate A, so KiCad and check_layer_rules see the net as Default. Declare it in the
  board's `LAYER_RULES_ALLOW` file as `supply <net>` so the finish stage's layer check flags it on L3/L4.
- **Measure every converter's hot loop at gate B.** `board.SWITCHER_LOOPS` lists each loop's pads; gate_b_report adds
  the loop table. On cs_probe it showed the charger's PMID cap returning through a via and L2 (about 3.6 mm2), because
  the locked switch-node bar ran between the cap and the GND pin; it is the cs_core rev A cell, fixed only in rev B.

## 33. Power islands necked by other nets' vias (the owner, cs_probe, 2026-10-31)

- **A one-piece island can still be cut off.** On cs_probe's 8-layer gate B, the TVS D4's four GND fan-out vias sat in
  a row across the 4 mm PT_VOUT island on L5. Their clearances overlapped, and the island's far end hung on 0.35 to
  0.7 mm necks. DRC passed it (no open) and so did the power gate (3.8 of 30 mV). The owner spotted it in KiCad.
- **Now checked:** `engine/island_necks.py` is a gate B check (the default with `board.LAYER_STACK`). It erodes each
  island's fill at a growing width and fails the island when its own vias and pads split apart below
  `board.ISLAND_NECK_MM` (1.0 mm). It writes `gateB/island_necks.png`, one tile per neck. `ISLAND_NECK_ACCEPT` takes
  a neck only on the owner's decision. The same board also had a decap GND via notching the VSYS_BB strip to 0.35 mm,
  and a 0.8 mm VSYS tail at the board edge.
- **Prevented at the source:** fanout2 moves a via that would land in another rail's island up to 0.6 mm further out
  when that clears it. A 1 mm-wide exposed pad under its part's centre (TVS2200's 1.0 x 1.6 mm WSON pad) now takes
  the GND via itself, and its fine pins stub to it (`gnd_roles.is_ep`; via_in_pad accepts it).

## 34. Fan out every IC at placement, before the power stage (the owner, cs_probe, 2026-11-01)

- **What happened:** cs_probe's 8-layer route stopped at 110 opens, about as many as on 6 layers. Nearly all of them
  were at the pins of the fine-pitch ICs (RP2350, LM74900s, BQ25619, CC1101). The inner layers next to those pins
  were empty. The wire-demand map (below) was only 0.3 of capacity at the 95th percentile, so the board was not
  short of area. What was missing was room for a via beside each pin: the decaps packed at 0.1 mm, then gate B's
  power vias, keep-outs and pours took the space that was left.
- **Rule:** fan out every fine-pitch IC when it is placed (the owner: "Often engineers will do fanout of every IC early to
  allow for later routing"). `board.FANOUT_AT_PLACEMENT = True` makes gen_pcb reserve a via and stub for every
  signal pin of each IC with 5 or more pads at 0.65 mm pitch or less, as soon as the IC is placed (`engine/fanout_ic.py`).
  Below 0.65 mm pitch the vias go in two staggered rows 0.6 mm apart, so each inner via has a channel between two
  outer ones. Vias are 0.7 mm apart centre to centre (JLC: 0.5 mm between holes) and clear every other-net pad on
  every layer. Stubs run straight or jog at 45 degrees. The vias go on the board locked, in a group named FANOUT.
  Gate B keeps them (dangling.py and gate_b_summary skip the group), and the router starts from them.
- **Decaps:** with the vias first, an IC's decaps sit just outside the via rows (their pin-anchor limit grows by
  `FANOUT_CAP_EXTRA`, 0.5 mm). An IC whose hand-pinned decaps should stay at the pins (cs_probe's RP2350 at 0.4 mm
  pitch) goes in `FANOUT_KEEP_PINNED` / `FANOUT_CAPS_FIRST`, and its fan-out is planned round them. Pins with no spot
  are listed at gate A (`gateA/fanout.json`).
- **Check the size at gate A:** `engine/route_budget.py` now runs in every gate A. It maps the wire demand (each
  signal net's Steiner-corrected length spread over its box, horizontal and vertical apart) against what the signal
  layers carry, and writes `gateA/route_budget.png`. A smoothed ratio over 1 is where a router will leave opens.
  Spreading the placement by s divides the ratio by about s. Read it with the fan-out record: a low ratio with opens
  at the pins means via room, not area.
- **Growing a placed board:** scale each hand-placed spot from the lower-left corner. Keep edge parts at their edge,
  move compact groups (up to 34 mm across: RF matches, converter cells) as one block, and move each pinned decap
  with its IC. Then re-place the auto parts. Map gate B's hand coordinates by the nearest hand-placed part's move
  (cs_probe `placement.py` spread block, 170 x 80 to 184 x 86).

## 35. Gate B tidy review: one pour per pin group, straight power leads (the owner, cs_probe, 2026-11-02)

The owner approved cs_probe's 184 x 86 gate B (a734c637) after one review round. Every check had passed, but his
screenshots showed copper a person would never draw. Check each of these on every gate B before asking for approval.

- **Parallel tracks inside a pour.** power_patch and power_join lay a track from each power pad before power_pours
  and the link zones exist. A pad that ends up inside its own net's pour then keeps a patch that runs beside the
  others through that pour (PT_VD2 at Q3's drain pins, VBUS_OWN at the charger, VSYS round L1.2). The owner: "tracks can
  be simplified into one pour". **Rule:** `engine/link_prune.py` runs after `power_links zones` in the planes recipe.
  It removes an unlocked outer-layer power track when its whole outline lies inside a fill of its own net, or when
  taking it off leaves KiCad's unconnected count unchanged (greedy, fills as they are). Locked copper (pre-links,
  trunks, array leads, gate A fan-out) and tracks that end on a via stay. dangling.py then takes off the stubs.
  The zones are refilled and the unconnected count is printed again. On cs_probe it removed 207 tracks with 872
  unconnected items before and after, and the power gate still passed on all 40 paths. `LINK_PRUNE=0` turns it off.
- **Kinks and overshoots on trunks.** A trunk that starts beside its via array and doubles back (BAT_CONN on L8 bent
  east towards J2's GND vias), or overshoots a via and hooks back in at 45 degrees (the R78 VSYS trunk), is longer
  and closer to other nets than it needs to be. **Rule:** start a trunk on its via column and come into a via at a
  right angle along the shortest path.
- **Leads that go the long way.** A patch from R9.1 went west to a via and back at 45 degrees to the trunk's far
  leg, while the trunk's other leg ran right under the pad. **Rule:** when a power pad sits over its trunk, give it
  a pre-link and a pre-via straight down onto the nearest leg.
- **Several pads, several patches.** R39.1 and R40.1 (PT_VD1) each got a patch that ran parallel to U10's VD1 vias.
  **Rule:** link small pads of one net to each other and to the nearest line of that net with pre-links, so
  power_patch finds them connected.
- **RF dog-legs.** The scripted RF router bent RFDET_INHI around with no RF reason, though C155.2 sat straight above
  U42.1. **Rule:** an RF line between two aligned pads is a straight pre-link.
- **Fan-out vias of the same net never give way.** A gate A fan-out via yields to a pre-link only when the pre-link's
  exact check fails, so a same-net via stays even when it necks an island (U4.14's PG_3V3 via in the L5 VSYS_BB band).
  `placement.FANOUT_DROP = [(net, (x, y))]` (board frame) drops the listed ones at gate B. gate B stops if one is
  not there.
- **Supply-class nets stay on the outer layers.** On the new8s stack an LED cathode (LCD_LEDK) is in the supply class,
  so its link goes on L1 or L8. Reroute any other supply trunk it would cross.
- **A via over its current needs room to grow.** The power gate's via upgrade found no room for 0.7 / 0.35 at Q5.1.
  A 0.6 / 0.3 pre-via beside the pin, plus the upgrade on the next via, brought it to 1.42 of 1.5 A.

Review list for any board's gate B: look for parallel same-net tracks inside a pour, trunks that kink or overshoot,
leads that leave a pad away from the trunk under it, RF lines with bends between aligned pads, and same-net fan-out
vias in an island band. Check pre-link ends with a connectivity script, not by eye.

## 36. Gate A for a revision of an older board (NAV54L, NAV54 rev D made a pure sensor board, 2026-10-20)

- **The parts mirror lost its stock counts.** jlcsearch.tscircuit.com now answers `stock: null, in_stock: false` for
  every part, so `passives.py` matched nothing (22 of 22 missing). It now asks JLC live (`stock_check.lookup_jlc`,
  cached per day) whenever the mirror has no count, Basic parts included.
- **A tolerance in the value is a requirement.** `"10k 0.1%"` used to get the best-stocked 1 % part; `passives.py`
  now filters by the tolerance the value names. Precision parts are still best given an explicit `lcsc=` (and `mpn=`).
- **Internal slots change the outline area.** A routed slot drawn on Edge.Cuts (NAV54's BME688 thermal island) made
  gen_pcb's outline check fail; the board's `placement.SLOT_AREA` (mm²) is now taken off the expected area.
- **A module the owner fits by hand gets `no_bom=True`.** Otherwise it reaches the CPL with no LCSC number and the CPL
  check fails; list it in `board.FAB_HAND_FIT` too, and the shopping list names it under "Not in the BOM".
  `FAB_CONSIGNED` and `FAB_HAND_FIT` take references (U2), not roles.
- **One TABLE row per LCSC number.** `jlc_cpl.py fit --write` re-keys a shared part (here the TS-1187A button) to the
  board being fitted; restore the first board's row when the land is the same, or the other board loses its
  correction.
- **The cloud image's wx is built for Python 3.12.** The CPL check loads the Fabrication Toolkit (imports wx), so
  `KICAD_PY` must be `/usr/bin/python3.12` there; pcbnew imports under 3.12 and 3.13.

## 37. Gate B on a 4-layer sensor board with a routed slot (NAV54L, 2026-10-26)

- **The edge holes and the inner plane** (section 38, found on cs_rad the same day): NAV54L's six GND holes lost copper on
  every layer too; the cut stays on the outer layers.
- **A routed slot is an edge.** KiCad writes an internal Edge.Cuts cutout into the DSN as an all-layer keepout, which
  Freerouting keeps only its default clearance from: two +3V3 tracks ran under JLC's 0.3 mm copper-to-edge rule at the
  tip of the BME688 island's U-slot. route_fr grows each cutout keepout by the edge rule plus margin (as the outer
  boundary moves in), and power_assist's widened runs are checked against the board polygon, holes included.
- **Lay a 1 A line before the router.** The router laid VBAT at the Power class's 0.4 mm (40 mV at 1 A, limit 30 mV)
  beside a +3V3 run it had already placed, so RAIL_WIDEN could not widen it (a run is widened whole or not at all). A
  1.0 mm `placement.PRE_LINKS` line (as cs_rad's trunks, section 38) from the XIAO's VBAT pad to the battery plug (15 mV) let the router go round it;
  RAIL_WIDEN then took the long +3V3 run to the compass from 0.4 to 0.8 mm (34 to 26.5 mV at 0.2 A).
- **The routing finish needs the slot too.** route_finish's A* (power_join) kept off the outer edge by its window's
  bounding-box inset only, so it laid I2C and PPS copper 0.1-0.2 mm from the U-slot (4 copper_edge_clearance errors,
  identical in all 6 trials). Each hole of the board polygon, grown by the edge rule, margin and half the track or via,
  is now an A* obstacle on every layer, and the exact check rejects copper within the edge rule of a cutout.
- **Pour-first GND is not a signal-pass keep-out** (cs_rad found and fixed it in route_fr the same day): the L1 and L4 GND
  fills went into the DSN as power-zone keep-outs, so Freerouting had L3 alone and left 51 of 53 nets unrouted.
- **Escape lanes on the routed recipe too** (2026-10-27): the approved gate B's +3V3 walled in four signal pins (the IMU's
  SDA and SCL, the GNSS RESET_N and EXTINT on the XIAO's underside pads), and routing left them open. `FR_ESCAPES=1` on
  route_fr_power (board.STEP_ENV, as cs_cam) keeps the rails router off every IC signal pin's escape strip; gate B was
  rebuilt and went back to the owner.
- **Stitch pitch on a small board:** gnd_repair's 1.2 mm default put 962 GND vias on this 120 x 35 mm 4-layer board;
  `STITCH_PITCH` 4.0 (as cs_io) gave 84, and every finish check still passed.
- **The cs_probe tidy review (the owner, 2026-11-02) applies to routed rails as well.** link_prune does not run on the routed
  recipe (no link zones), and this gate B passed every check with: the XIAO's two 3V3_OUT pads joined by 13 mm of meander
  round the module; the IMU's pins 2 and 3 patched side by side, pin 5 looped under the part to C6 and C7's feed bent into
  a V; the L4 trunk turning back round J3's pins (and left at 0.4 mm there, since a run is widened whole or not at all);
  the BME688's pin 6 led twice; the I2C pull-ups fed from the XIAO a second time by a line that overshot the module's
  corner and came back. A short script finds parallel same-net pairs and acute joints; the rest is a look at each power
  net on its own. The fix is pre-links (`placement.PRE_LINKS` / `PRE_VIAS`): one comb or Y per part's supply pins, the
  trunk as one straight line on its layer between pre-vias, leaf loads (pull-ups, test points) dropped straight off it.
  Each fix moves the router's other choices: with only the XIAO and IMU scripted, the router's new trunk took the compass
  drop from 26.9 to 29.5 of 30 mV, and a TP2 line squeezed VBUS to 0.3 mm (copper style stopped it). With the trunk and
  VBUS scripted too, the drops are 17.3 (GNSS) and 23.8 mV (compass), down from 20.5 and 26.9. **Break a pre-link at every via on it:**
  Freerouting joins a via to a line's ends only. The L3 run passed through pad 39's via in one piece, so the router read
  pad 39 as open and led it down to the trunk a second time, in every rebuild until the run was split there.

## 38. Gate B on a 4-layer travel logger (cs_rad, 2026-10-26; review 2026-11-02)

- **A 4-layer board needs its own `power_paths.py`.** The template's PATHS list is empty, so the power gate passed with
  "0 paths". Write one path per rail from the scope's current table before the first gate B run; a path whose copper
  runs outside the 6 mm crop round its terminals (here 3V3_AUX, the converter at one end of the board and the GPS switch
  at the other) reads OPEN until it gets `extra=` points covering the run.
- **An inductor above a boost IC walls VIN in.** The TPS61170's inductor sits over the chip, so its switch node passes
  the VIN pin in the 0.7 mm gap to the input cap. Lay the switch node first, at 0.3 mm (0.4 left 0.16 mm to the pins
  and failed the exact check), and hop VIN under it on the bottom layer with two vias, keeping the cap at its pin.
- **Rails that cross the board get pre-laid trunks.** On 4 layers with no power plane, the router's 0.4 mm top-layer
  run for the cell's 0.8 A charge line measured 56 mΩ (45 mV against 30), with no room to widen (`RAIL_WIDEN` widens a
  whole run or none of it). A 1 mm bottom-layer trunk with 0.6 / 0.3 mm vias at its ends replaced it; the 3V3_AUX,
  3V3_X and USB input trunks went the same way.
- **Freerouting moves something each time the pre-links change.** Each new pre-link left a different power pin open
  (3V3_AUX, then two pull-ups, then a divider top, then the eFuse IN pins, then the eFuse IN island against the
  connector). `GATE_B_FR_TRIALS` gave the same result each trial on this board, so it did not help. Fix each open with a
  deterministic pre-link and rerun; tie a QFN's pins of one rail round its corners as the datasheet layout does.
- **Mounting-hole cuts belong on the outer layers only.** `gnd_pour.corner_holes` cut the 4-layer board's L2 plane too,
  leaving its six GND holes with no copper; it now returns early for inner layers.
- **`pre_links` skips a link already on the board.** The routed recipe runs `pre_links` and then `route_scripted`,
  which lays the board's pre-links too, so each was laid twice; `_on_board` now matches existing tracks and vias.
- **A pre-link that only passes over a same-net pad leaves it unconnected.** KiCad joins a track to a pad only where the
  track ends in it. The TPS63020's VOUT lead ran down through C13, C10 and C11 without a vertex in them, so the router
  laid a second 0.4 mm C11-C12 track 0.17 mm beside it. `pre_links._segments` now puts a vertex inside every same-net
  pad a segment crosses. Likewise end a pre-link on a vertex of another (or at a via), not mid-segment.
  `route_scripted.escape_stubs` also skips a pin a pre-link already leads out (its 0.2 mm stub lay inside the switch
  node's 0.4 mm leads as a second patch).
- **Checking a routed-recipe board against section 35 (cs_probe's tidy review).** `pipeline/engine/tidy_scan.py`
  (read-only: tracks wholly inside their own pour, same-net parallel tracks under 1.2 mm apart, turns sharper than 90
  degrees) on cs_rad's approved gate B found five spots, each fixed with a pre-link: the GNSS backup pin fed by two parallel leads (the router's, and the
  power join's 0.2 mm link, which also ran 22 mm inside the L4 3V3_AUX trunk); the switch node L2 as a stair of
  overlapping stubs (one lead per pin and one bar to the inductor); an I2C pull-up run dipping into R55.1 and out again
  in a V; a 0.1 mm jog where the GNSS VCC lead met its run; the VOUT duplicate above. The 73 short GND leads inside
  the GND pour are pad-to-via leads (section 29), not patches: leave them. On a 4-layer board with no power pours,
  items 1 and 6 of section 35 do not apply; RF item 5 does not either with a patch-antenna module.
- **A keep-out box that allows parts is no router keep-out, so vias can land in it.** Every Freerouting trial on cs_rad
  put an LED net's via 0.006 mm into the GNSS module's box, and the end check failed. `placement.VIA_KEEPOUT_BOXES`
  (box tags) now exports a via keep-out for such a box (the module's own nets still reach their pads on L1), and
  `route_trials` counts box hits like DRC errors when it picks the winner.

## 39. Swapping a HotRod eFuse on a gated board (cs_ptz, 2026-10-26)

The owner ruled out TI HotRod packages on every board (docs/04 Packages); cs_ptz's camera eFuse went from the
TPS259470ARPWR to the TPS25942ARVCR (`kb/parts/tps25942a.json`). Both gates re-open: a new footprint is gate A, its
copper is gate B.

- **Read the alarm pins' whole truth table, not only "fault".** The TPS25942A pulls FLT low whenever EN is low. On
  cs_ptz it shared PWR_FAULT_N with the INA226 ALERT, so with the camera off the shared line would read "fault" for
  ever and hide the current alarm. A replacement part keeps the old part's pin names but not always their meaning:
  check each status pin's conditions in the datasheet before wiring it as the old one was. FLT now has its own
  expander pin and pull-up, read with the camera on.
- **Add a new part at the end of its group.** References are numbered in design order: a pull-up added in the middle
  of the camera group renumbered six resistors after it (`placement_diff.txt` showed `ref R50 -> R51` and so on),
  which breaks the BOM history, the test-code tables and the owner's notes. Defined last, it took the next free number
  and nothing else moved.
- **A test pad's role follows its net.** `TP(f"tp_{net.lower()}")` renamed the spare pad's role when its net became
  CAM_FLT_N; carry its placement hint over to the new key or the auto-placer moves it.
- **A boxed-in pour piece.** C51, R46 and R48's GND pads shared one L1 pour piece walled in by the new 5 V copper. DRC
  reports the unconnected piece at the zone's first corner, far from the piece itself; find it by listing pour islands
  by area, then give it one GND via (placement.py `PRE_VIAS`).

## 40. A sibling part's wiring copied over (cs_ptz, 2026-10-26)

cs_ptz's LM74502 had its charge pump cap from VCAP to SRC, the LM74700's wiring (VCAP to ANODE, its FET source). The
LM74502 takes it across VCAP and VS (SNOSDE5A 8.3.2). Another board's thread caught it in review before any order.

- **Wire each pin from the exact part's own pin table and typical application,** not from a sibling with the same pin
  names: "VCAP" meant a different reference on the two parts. The kb entries now say so (`kb/parts/lm74502.json`).
- **When one board finds a wiring error in a shared part, every board using that part checks it the same day.**

## 41. The gate B tidy review (section 35) on a two-sided, pour-first board (cs_obd, 2026-11-02)

cs_obd's approved gate B (85 x 45 mm, 6 layers, parts on both sides, GND poured on L1 and L6, L5 islands) was
reviewed against section 35 with the cs_probe engine merged in.

- **GND leads inside a GND pour are not "parallel tracks inside a pour".** On a pour-first board (sections 29 and 31)
  the short leads from GND pads to their vias run inside the L1 and L6 GND pours on purpose: they keep each pad on
  its via when routing later cuts the pour. 128 such tracks were flagged and all were left. link_prune already skips
  GND; a review script should too.
- **An exposed pad's in-pad GND via can neck an island.** fanout2's `in_pad` role put the via at the free spot
  nearest the pad's centre, with none of the island detour that stub vias get (section 33). The MCP2518FD U8 sits on
  the bottom over the 3V3_MAIN corridor on L5, and its exposed-pad via cut the corridor to 0.45 mm. A `PRE_VIAS`
  spot can't fix it: pre_links refuses any via in a pad. **Now:** `in_pad` tries spots clear of other rails'
  islands first (the standard spots, then the nearest clear one in the pad), and keeps the old choice only when the
  pad has no clear spot, for island_necks to judge. U8's via moved to the pad's north end, 0.1 mm from the GND pad
  of C13 on the top (same net; spot_ok keeps 0.08 mm).
- **When a decap's via has nowhere else to go, move the island.** C39.2's GND via necked the 1.8 mm 5V strip to
  0.55 mm. A crystal on the top and a transceiver's pins below left no other spot. Widening the corridor away from
  the via (to 2.6 mm) keeps more than 1 mm beside it, and it needs no accepted neck.
- **Pre-links that branch off a bar.** A 0.3 mm pre-link from U1.2's 0.5 mm VIN bar ran 0.4 mm beside the bar for
  0.9 mm to reach C3.1. A straight tap across from the bar to the pad fixes it. When two decaps of one IC pin each
  get their own via in opposite directions (U20.8 and C53.1), link pin to cap and put one via between them.
- **island_necks reports the narrowest neck of each island.** After fixing one, run it again: a second via in the
  same strip shows up only then.

## 42. Approvals came too late and in pieces too large (process review, 2026-11-03)

A review of the nine boards that reached gate A (cs_core, cs_io, cs_probe, cs_obd, cs_cam, cs_ptz, cs_rad, NAV54L,
mother_hat rev B) found that every one re-opened at least one gate, for five reasons: a new rule arrived after the work
(fourteen between 2026-10-15 and 11-03, most after a board had passed the gate they touch), a part or value changed after
placement (the HotRod sweep, cs_rad's divider, cs_ptz's lens drivers and its LM74502 wired like the LM74700), the outline was
too small (cs_cam, cs_ptz, cs_rad, cs_probe), gate B walled in signals (NAV54L; first routes left 58, 44 and 49 open on
cs_ptz, cs_obd and cs_probe), and a hand-finish stalled (cs_ptz). The owner picked "S, P, A, B, R plus floorplan".

- **Approve each decision before the work that is costly to redo.** Gate S (scope), gate P (parts and schematic, with
  one independent schematic review), a one-tap floorplan check F, gate A (placement only), gate B with a trial route, and
  gate R (final copper) before any fab file. `board.py` `GATES = "SPFABR"` on new boards; `engine/gates_spfr.py` holds
  the locks and `pcb.py` the stages (`gate-s`, `gate-p`, `floorplan`, `trial`, `gate-r` and their `approve-*`). Boards
  begun before keep `GATES = "AB"` (the default).
- **Each gate stands on the one under it.** Gate A refuses parts that differ from gate P (values, footprints, nets, net
  classes; order codes stay free) and an outline or connector edge that differs from the floorplan; `approve-b` waits for
  a trial route of the copy it approves; `fab` builds only from the board gate R approved.
- **Review item by item.** Each gate package is a numbered sheet (`gate<X>/REVIEW_SHEET.md`) the owner answers OK, change
  or question by number before one typed line approves it.
- **Ask five more things at scope:** each connector's worst-case voltage with hot-plug (must-have 9, which replaced the
  downstream CAD tool), how far the outline may grow, cost per board at the expected quantity, who finishes leftover links,
  and the house defaults confirmed as one list.
- **A new rule applies from each board's next gate build.** It re-opens an approved gate only for safety or function, or
  on the owner's word; the lesson says which.

## 43. A BOM line went DNP and took two fitted resistors with it (mother_hat rev B, 2026-11-03)

mother_hat rev B went to JLC on 2026-10-31 without R3 (the eFuse's OVP divider bottom) and R18 (the 5 V buck's feedback
divider bottom). Its own `make_bom.py` grouped parts by value and footprint and marked a line DNP when any part on it was
DNP: R3, R10 and R18 are all 10k 0402, R10 is the NTC stand-in left off, so the whole line went DNP and JLC fitted none of
them. Without R18 the buck makes about 1 V; without R3 the eFuse never turns on and its sense pins see 12 V. Found three
days after the order by the arrival pack (`docs/10`), before the boards arrived; the owner fits both by hand before first
power. Every gate had passed: none of them read the BOM the fab got.

- **A BOM line keys on DNP (and on who fits it), never only on value and footprint.** The pipeline's `make_bom.py` already
  does; a board's own BOM script must too.
- **The orphan check runs before every order.** A part fitted in the design (not DNP, not pad-only) must be in the fab's
  assembly BOM or on the owner's fit list (board.py `FAB_HAND_FIT`, `inspect.json` `not_fitted` or `fit_before_power`).
  The fab stage runs it on `fab/jlc/bom.csv` (the arrival pack in `fab/arrival/`) and the package is not ready to order
  while any part is in neither. A BOM made any other way, or edited at the fab, gets `pcb.py <board> arrival` with
  `inspect.json` `fab_bom` naming the file actually uploaded.

## 44. Voltage spacing for hot-plugged chargers (the owner, cs_probe, 2026-11-03)

Before approving cs_probe's gate B, the owner asked whether anything checks the gap between power and ground for the
voltage and current in it. A colleague had seen a laptop charger hot-plugged into USB-C spark and kill a board.
Nothing checked it: the fab rules (0.1 to 0.2 mm) were the only clearance, and the GND pours kept 0.2 mm from 28 V
copper.

- **What a gap can and cannot do.** Below about 300 V clean air does not break down across any gap (Paschen), so a
  20 to 40 V board is not killed by a spark across its copper. Hot-plug damage comes from overvoltage on parts: cable
  inductance rings the input up to about twice its voltage, and an angled plug can short VBUS onto CC or SBU. **Rule:**
  the input TVS clamp sits below the absolute maximum of every part on that rail, CC and SBU parts are rated for VBUS
  (cs_probe: TVS2200 on J3 at 28.4 V; SD24C on CC), and the input has damping (bulk capacitance or an RC). Spacing
  still matters for dirt, damp and solder splashes, so it is checked too.
- **Declare every net that can exceed 15 V.** board.py `NET_VOLTAGE = {pattern: (volts, reason)}` (fnmatch, first
  match wins, the rest count as 5 V; `{}` says no net exceeds 15 V). Use the worst case in use: a hot-plugged USB-C
  PD input at its TVS clamp, 1.5 x nominal without a TVS, a gate drive or charge pump at input + 12 V, a bootstrap at
  switch node + VCC, a 12 V car input at its load-dump clamp. `VSPACE_GROUPS = [(patterns, volts, reason)]` caps the
  voltage between nets that move together (a gate and its own FET, a bootstrap and its switch node).
- **The gap (IPC-2221B Table 6-1, uncoated assembly).** Copper under solder mask (tracks, pours): B4. An exposed pad or
  via at either end: A6. Inner layers: B1. At 16 to 30 V that is 0.05, 0.25 and 0.05 mm; at 31 to 50 V, 0.13, 0.4 and
  0.1 mm. `VSPACE_MASK=0` uses the bare-board B2 column instead. A part's own pin gap sets the gap within 0.5 mm of
  the part (its escapes can do no better), and no-connect pins are left out. `VSPACE_AMPS_BAND = True` adds a
  hobbyist margin: one band up beside a net carrying 2 A or more. `VSPACE_ACCEPT` takes owner-accepted pairs.
- **Where it applies.** `approvals.install_rules` appends the rules to the gate A rules beside the board (like the
  via rule), so pcbnew and kicad-cli pour fills, gate B's DRC and routing's DRC keep the gaps. power_patch's
  pair_clearance (all power tools and route_finish's A*) and pre_links' exact check keep them, and Freerouting gets a
  DSN class per gap. gate B runs `engine/voltage_spacing.py` as the `voltage_spacing` record check when NET_VOLTAGE
  is declared, and warns when it is not. On a finished board run it alone: `PCB_PROJECT=<board> VSPACE_OUT=<dir>
  python run.py voltage_spacing <board.kicad_pcb>` (`VSPACE_REFILL=1` refills the pours under the rules first).
- **A custom rule replaces the class clearance, even when smaller.** KiCad's last matching custom rule wins over the
  net class (tested: a 0.05 mm rule hid a 0.3 mm class violation), so the rules are written per hot net and other net
  class, only where the gap beats both classes and any cross-class rule; groups go largest cap first, per hot member;
  no-connect pins are left out; a part's own pin gap gets its own rule (cs_rad: J1's VBUS beside GND at 0.2 mm).
  Declare a divider tap at its divided voltage, not the rail's (cs_probe's 2.6 V VBUS monitor at 28.4 V split four
  3V3 patch pours).
- **How it measures.** One KiCad custom rule per high-voltage net and gap kind on a scratch copy with every other DRC
  check off; kicad-cli measures every gap, zone fills included. kicad-cli stops at about 500 clearance hits, so the
  nets run in groups that split until none is capped. pre_links now lists every failing pre-link at once.
- **cs_probe gate B 9c921d2c** failed on nearly 500 gaps, almost all the GND pours' 0.2 mm. With the rules installed
  the pours keep their gaps by themselves, and 13 scripted links at U10, U17, U18 and the USB OVP needed redrawing
  (19 with the 2 A band, and one spot at U10 that only moving parts at gate A would fix). Declare NET_VOLTAGE at scope
  (must-have 9), so the gaps shape the pre-links and placement from the start.

## 45. Every routed board passed its gates and still had assembly faults IPC names (IPC survey, 2026-11-03)

A read-only scan of the seven routed boards found three gaps no gate looked at, all about assembly rather than copper.
About half the 0402 and 0201 chips on every pour-first board had one end joined solid to a pour and the other on a
track: the tombstoning case. Vias sat open in the GND pads of the SAM-M10Q on two 4-layer boards, where JLC fills vias
only for a fee. And two exposed pads had paste outside 50 to 80 %. The impedance check later found USB and camera lines
over L5 island splits or with no plane under them at all, which the layer rules ("RF on L1 over L2") had not measured.
The owner picked six checks and seven review items and applied them to every in-flight board (docs/11).

- **Pads meet pours through spokes when the chip is 0402 or smaller.** `chip_spokes.py` sets it after every pour, and
  `tombstone.py` checks it. A pad whose spokes would starve stays solid and goes on the review sheet.
- **A via in a pad needs a filled-and-capped order.** It is free on 6 layers and up, but it has to be in `FAB_SETTINGS`.
  Under 6 layers the via moves off the pad, or the owner pays for filling or accepts the pad.
- **An impedance line is checked on its copper, not its layer.** It needs its class width, one plane net under it for
  its whole length, and a via budget.
- **Paste is checked at gate A,** because the pads are fixed from there on.


## 46. A board that reached the last gate with links nobody could finish (the owner, cs_probe, 2026-11-04)

cs_probe's route 4 (184 x 86 mm, 8 layers) passed every gate but left 66 connections open: 30 GND pour pieces (stitched
once routing succeeds) and 36 signals. Sorted by cause, 14 were at the RP2350, whose hand-drawn under-body links and
pre-placed vias had taken the room its own pins needed; 12 were short local links at the converters and eFuses (boot
caps, gate resistors, sense and bias parts) that gate B's power fan-out, patches and pours had walled in before any
router saw them; 8 were small rails no gate B tool owned; and five USB lines failed the impedance check because
Freerouting had necked them to 0.15 mm. The owner: "We cant get all the way to the last gate and find blockers that even a
human cant fix. Lets make the fanout and vias an early priority to get correct."

- **Fan out on the top side, and nudge the small parts out of the way.** "All ICs can be routed ontop, it might just
  need some of the supporting components nudged outward" (the owner). Gate A's fan-out (`fanout_ic.nudge`,
  board.FANOUT_NUDGE) moves the decaps and passives that sit on a fine-pitch IC's via rows straight out (0.8 mm or less
  on cs_probe, 19 parts at the RP2350, 2 at each USB part), shoving a neighbour along its side when it blocks, and keeps
  every pin's top-layer lane clear. No under-body links.
- **Every pin proves its way out at gate A.** The escape check (`fanout_ic.escape_check`) passes a pin only with its
  own via, a clear top-layer lane past its tip, the exposed pad (GND) or a same-net pad beside it; gate A fails on any
  other.
- **Lay the short local links before the power copper.** A person routes a boot cap, a gate resistor or a sense divider
  first, at the part. `local_links.py` (board.LOCAL_LINKS) lays every short open signal pair on its parts' layer at
  gate B, before the power fan-out: 363 of 405 on cs_probe's first run. A pair walled in by its own earlier links gets
  them taken up and laid again, and a pair no one layer holds is sunk through signal vias on the inner signal layers,
  away from the power islands.
- **Aim a link at the copper, not at the DRC marker.** KiCad's DRC places an unconnected track item at the track's
  start, which for a fan-out stub is inside the pin row. A link aimed there has nowhere to land; `local_links.py` now
  follows the track's own copper to the end nearest the other side (its via, if it has one). 6 of the last 13 links on
  cs_probe were failing only on this.
- **A pad walled in by another net is not the only way in.** U19's boot cap sat inside SW2's copper, so BOOT2 could not
  reach it; the boot diode on the same BOOT2 copper stood in the clear. The via phase now tries the other pads, vias and
  track ends of either end's copper island too.
- **Put a sense or filter ladder's parts in a ring, each net at one corner.** U10's RSET, RISCP and their two caps stood
  in two rows with the VD1 feed between them, so CS+ and ISCP each had to cross it; ISCP went round RSET and walled its
  CS+ pad in, with no room for a via. Four 0402s in a pinwheel put VD1, ISCP, CS- and CS+ at its four corners, each
  part between its two nets, the corners facing where each net goes next (the feed, pin 18, pin 19's via, pin 20):
  every link on L1, no via, and the caps' CS- via and L8 hop gone.
- **A via deep in another rail's island necks nothing.** The via phase barred every other net's L5 island outright,
  so the charger's BATSNS pin and the bench supply's VT_EN resistor, both over an island, had no way out at all. A via
  whose clearance ring stays ISLAND_NECK_MM (plus 0.1 mm) from the island's edge and from every hole already in it
  leaves that much copper all round and passes island_necks; only the edge band and the bands round holes are barred.
- **Check a via against the island it cuts, not against a band.** The edge band still barred a via 0.6 mm inside a
  3.6 mm strip, where 2.6 mm of copper would have been left. When the banded search finds no way, the via phase now lets
  a via go anywhere and runs gate B's own neck rule on the island with the via's hole cut in it (`via_necks`): a via
  that necks the island is barred with 0.5 mm round it and the pair is tried again. Gate B's rule groups the island's
  own vias, and before the power fan-out an island holds few of them, so `via_necks` also fails a via that splits the
  eroded copper into more pieces than it had. On cs_probe it showed that every via in the charger's BATSNS pocket necked
  the VBAT strip to 0.75-0.85 mm (two fan-out vias already stood beside it): a placement problem, not a via problem.
- **Two links that share a gap must not have to cross.** U2's BATSNS pin sits between its TS and CE pins, so BATSNS and
  TS both leave through the 0.9 mm gap between R7 and R8, TS on the west side. TS's thermistor stood south of their run
  east and BATSNS's 0R north of it, so the two had to cross, and there was no via room. Stood upright, with the BATSNS
  pad on the near side of the 0R and the TS pad on the far side of the thermistor, each net's pad is on its own side of
  the other's route. Then lay both as pre-links in fixed lanes (placement.PRE_LINKS): the link trial's A* took the
  middle of the gap for the first and left the second no lane. Check each pair of pins that leave through one gap: their
  far pads must come in the same order as the pins.
- **Place each decap's GND via with the decap, before any link.** Gate B laid the 400 short links before the power
  fan-out, and with them took the via room of 16 decap GND pads: sunk links' inner-layer tracks ran under the pads, and
  L1 links ringed their pour pieces. The GND reach check tied 6 of them and left 10 with no way to ground. On a
  pour-first board `local_links.py` now lays every GND pad's via by its role first (fanout2's GND fan-out, GND pads
  only), then its links round them, and gate B's power fan-out lays no GND after it.
- **The fixed power copper goes down before any via.** With the GND vias moved ahead of the links, they also went
  ahead of the via arrays and trunks (power_links arrays), and 5 VSYS trunk runs and 3 necks on the bottom layer no
  longer fitted: GND vias sat in their corridors. The order is now the one a person works in: arrays and trunks (fixed
  paths, the owner's review), then each decap's GND via, then the short signal links, then the rest
  (`pcb.gate_b_steps`); gate A's link trial lays the arrays and trunks too.
- **A ray search misses spots between its rays.** The fan-out tries 10 directions from a pad's centre in 0.1 mm steps;
  eight decap GND pads beside fan-out via rows (C3, C19, C32, C34, C36, C49, C111, U42.2 on cs_probe) found nothing,
  yet each had clean spots 0.3 mm off its pad's corner or end. When every ray fails, `fanout2.py` now tries every spot
  on a 0.05 mm grid within 1 mm of the pad, nearest first, with an H, V or 45 degree stub: first with its own 0.2 mm
  clearance floor, then with the board's rules alone (class clearance plus margin, as gate B's exact check). Pads still
  without room get a second look once every other pad has its via: C19 came before C32, and the one spot between them
  later took C32's via, which C19 can share.
- **A pin whose link is laid no longer needs its escape strip.** The strips keep each IC pin's way out free until its
  own link is drawn; U2.10's only via spot sat in its two neighbours' strips after both neighbours were linked. The
  strips of linked pins now go after the class-width round.
- **Turn a part so its pads face the pins they join.** R80, the FB divider's top resistor, had its FB pad toward the
  VOUT pins; the FB link then wrapped round its VOUT pad and VOUT could not get in. Turned 180 degrees in place it
  needed no other change. Check each divider and boot cap: pad on net X faces the pin on net X.
- **Try gate B's first copper at gate A.** `pcb.py <board> link-trial` (and board.GATE_A_LINK_TRIAL inside gate A)
  lays the power stage, the scripted nets and the short local links on a scratch copy of the placement, under gate B's
  rules. Every pair it leaves is walled in by the placement: move or turn the part before the approval, not after
  gate B.
- **Give every small rail an owner.** A rail that is neither in the power classes nor a router's job is left open by
  both; board.POWER_NETS_EXTRA hands it to gate B's power tools.
- **Freerouting necks lines down unless told not to.** Its automatic neckdown took 0.2 mm USB lines to 0.15 mm for up to
  3.9 mm. Where every pin of an impedance class is at least as wide as its line, `--router.automatic_neckdown=false`
  (placement.ROUTER_ARGS).
- **Look at the routing room the way a person does.** `routability.py` rasterises the free space per layer, joins it at
  via sites and names the nets nobody could join and the pins with no via within reach, at gates A and B. On route 4's
  gate B board it named 9 nets as blocked before any router ran; they covered 16 of the 36 open signals.
- **More passes are not more routing.** Route 4's Freerouting signal pass left 160 unrouted after pass 1 and 144 after
  pass 12, six hours later; the A* finish took what was left. cs_probe now runs 3 passes.
- **Solve the power gate's paths side by side.** The paths are independent, so `power_gate.py` solves them in a process
  pool (PG_WORKERS); the results are the same digit for digit, and an 8-layer run no longer takes an hour.

## 47. No copper under an IC's body (the owner, cs_probe, 2026-11-05)

The owner (2026-11-04): "please dont route underbody where possible. All ICs can be routed ontop, it might just need some
of the supporting components nudged outward." Gate A's fan-out already leaves every pin outward, but the tools that
came after it did not know the rule: on cs_probe's gate B run 8, 20 ICs had other copper inside their bodies. The
short-link tool ran DIR2 to DIR6 between the rows of the five 74LVC1T45s, U19's FB, MODE, CS and PG under the LM5175,
the INA226s' sense legs under their own bodies; the scripted crystal router ran the RP2350's XIN 4 mm along the inner
ends of its west pins, under the body, and out at the corner, because a decap stood across XIN's lane outside.

- **An IC's core is its body inside its edge pads.** `bodies.py` takes the Fab outline (else the courtyard) and pushes
  each edge back to the inner end of the pads on that side (the pad's long axis gives the side), so the core holds no
  pad but the centre ones (an exposed pad, a module's ground field). Exempt per IC: its centre pads' net (QFN GND pins
  to the pad) and a net on two of its pads (a USBLC6's flow-through line from pin 1 to pin 6, paralleled pins).
- **Every router keeps out, not just the fan-out.** With board.NO_UNDER_BODY the short links (tracks and vias), the
  scripted RF / crystal / switch router, Freerouting's signal passes (a keepout on the core's side) and the route
  stage's A* finish keep new copper out of the cores. Gate B and finish write `under_body.txt`: what is still there
  (pre-links, power copper, the exempt nets), for the owner's review.
- **A lane out of the pin row is not a way to the part.** XIN had its 0.8 mm lead past the via rows (gate A's escape
  check passed it), but C26 stood across the lane 1.5 mm out, and with the via rows on both sides the only other way
  was under the body. Gate A's link trial lays the scripted nets under the same rule, so such a pin shows at gate A,
  where the part can move: C26 stands just north of the lane now.

## 48. Gate B's last seven opens, each at its source (cs_probe, 2026-11-05)

Gate B runs 11 and 12 on cs_probe (8 layers, 184 x 86, the owner away and the gates his to skip) stopped at the summary on
seven power and ground opens and 16 connection-width warnings. Each had one cause a tool could fix for every board:

- **Decaps before the short links.** The short signal links (local_links) went first and ringed C29 with RP_ADC_AVDD
  between the RP2350's pin row and the cap; the decap link then found no way and the power join failed too. The decap
  links now run before the short links (gate B and gate A's link trial); a pin and cap a pre-link already joins are
  left as they are.
- **A lead that passes the clearance check can fail the board.** At 0.4 mm pitch the decap leads fitted between the
  neighbours' 0.35 mm fan-out vias only at 0.10 mm, under the board's 0.127 mm minimum connection, and each was a
  connection-width warning. The leads now stop at the board's minimum connection (read from the .kicad_pro), and the
  last try is the lane gate A's fan-out planned (fanout_ic's lead width, 0.14 mm) checked at the class clearance plus
  0.004 mm instead of the 0.02 mm working margin: legal under the board's rules, and 8 of 9 leads laid at 0.14-0.18.
- **Predict the ground with the board's own fill.** KiCad's Python zone filler ignores the .kicad_dru custom rules, so
  the ground reach check saw the L1 pour reach pads that the real fill (voltage-spacing rules) left in via-less pieces.
  It now refills a copy with kicad-cli, counts a pad as wired only if its tracks reach a GND via, a pad with a via in
  it or a through-hole GND pad, and runs again after the tidy and the chip spokes, which can cut a piece off.
- **A rail's far, small load is a scripted link.** U30 (the Lepton buffer, 5 mA from the Qwiic rail) sits 75 mm from
  the rail's switch, and the motor shunt's ADC leg (a Kelvin sense, R126) 24 mm from the shunt: the power join's
  window reaches neither, and its nearest-copper join would not be Kelvin anyway. Both are pre-links on L8 (the
  stack's layer for rails L5 cannot carry, no parts there), the long one found by the power join's A* on the board
  as gate B's pre-links see it and frozen as coordinates.
- **A signal pre-via waits for the router.** The dangling sweep took the RP2350's USB DP via and U20's VBUS sense via,
  whose legs are the router's, so their pins' lanes were open again. A signal net's pre-via is now kept at gate B like
  a gate A fan-out via (the summary does not count it); one the router leaves unused is a dangling-via warning that the
  finish lists.
- **A quick clearance check keeps the voltage spacing's pad gap too.** With the reach check fixed, run 13 gave U17.13
  and U18.13 (the eFuses' GND pins) their own vias, and the fan-out put them 0.34 and 0.39 mm from the gate-drive pads
  beside them (declared 40 V): the fan-out's own spot check took the masked-copper gap (0.13 mm) for every item, where an exposed
  pad needs the pad gap (0.40 mm), so DRC stopped the summary on two clearance errors. The fan-out now takes the pad gap
  against pads (and against everything for a via on a board with untented vias), as the exact check always did. A
  chip-spoke pad still settling after the fourth round goes back to a solid join too, instead of staying starved.
  Take the rule DRC applies, not the bigger one: run 15 then refused U10.13's GND via 0.42 mm from U10's own HGATE pin
  (U10.14), where the board's rule is U10's pin gap, 0.25 mm (a part's pins can do no better, so voltage_spacing writes
  that gap for copper against the part). A link took the spot and the reach check stopped the run; the fan-out now
  keeps the part's pin gap against its own pads, and U10.13 got back run 13's via (which DRC had passed).
- **Every tool keeps a rail by name off the inner signal layers.** A preview of the checks after the summary, on run
  13's board, failed the layer check on 23 items: the short-link tool's via phase had sunk links of 1V1, CC_VDD,
  RP_ADC_AVDD and BN_VCC through L3 and L4. Those are supplies by the layer check's name test but sit in classes that
  may use L3/L4, so only the routers tested the name. The via phase now takes such a net down to the far outer layer
  only (in the link trial all nine went over L8 and the layer check passed), and a pre-link of a rail uses L1 or L8.
  Preview the late checks on a copy while the next run starts: a check after the power solve costs a whole run.

## 49. Early short links that cut the power bands (cs_probe, 2026-11-05)

A preview of cs_probe's power gate on gate B run 15's board (8 layers, 184 x 86) failed 4 of its 40 paths, all of
which had passed on the board laid before the short-link tool (section 46). Each failure came from copper laid early
that the power copper laid later could not see:

- **Early copper goes round the bands laid later.** The short signal links go down before the power copper, so the
  converters' boot, gate and bias links are not walled in (section 46). The L1 link zones (power_links) are filled
  last, round whatever is there: a PT_CC2 link across J3's 5.5 A PT_VIN band, and a REGN link and via across the
  charger's VBUS_OWN band, cut both. The current then took the vias to the islands, and three paths failed on vias
  carrying 1.7 to 2.1 A against their 1.0 to 1.5 A limits. The bands' outlines are known before any copper (their
  anchors and the via arrays laid first), so power_links.bands builds them exactly as the zones step will, and the
  short links keep the zone's clearance off them: a track on the band's layer, a via on any layer. A pin's own
  escape channel stays open, because the zones leave it out already.
- **On a net the power gate solves, a thin link may only feed a dead end.** The bench supply's 11 nets are in no
  power class, so the short-link tool took them for signals and laid 67 thin links. One of them, between the FETs
  and the sense resistor, carried 0.89 A in 0.15 mm x 11.4 mm (+24 degC, IPC check 5). Leaving those nets out
  altogether would hand their sense and filter legs (an eFuse's drain sense divider, an INA226's VBUS pin) back to
  the router, which had left such legs walled in. So the tool now joins only the legs on those nets: a pair whose
  two ends the power copper will join (the paths' sources and sinks, the power links' and arrays' anchor pads, pads
  inside the net's own band) is held for that copper, and so is a pair that would give a leg a second way to it. On
  cs_probe 35 of the 67 pairs are legs and 32 are held.
- **A solver pool needs one maths thread per process.** The power gate's four worker processes each started
  OpenBLAS's four threads on a 4-core container, and the solve ran over two hours. With one thread per process (set
  before numpy loads) it took 30 minutes.

A link trial on the gate A placement with both changes laid 363 of 365 short links (395 of 397 before; the same two
left open), and the zones step then filled every power link zone in as many pieces as before. The largest loss was
0.5 mm2 of VSYS_BB to a GND decap via, which the board that passed before section 46 had too.

## 50. Joins the finish could not make, and pins with no via (cs_probe, 2026-11-05)

A route preview of cs_probe's gate B run 16 board (8 layers, 184 x 86; Freerouting and the A* finish on a scratch
copy) left 17 signal pairs open after Freerouting. Taking each obstacle class out of the A*'s masks in turn showed
what stopped each:

- **The A* could not change layer at a via it was joined to.** The bench supply's four gate drives ran between the
  fan-out vias gate B had sunk at U19's pins and at the FETs' gates, with the inner layers between them almost empty,
  and stayed "blocked" with every obstacle class out. A via's own hole sits in the via block (hole to hole), so the
  search could never change layer there and had to find room for a new via beside each end. The finish now also
  starts on the through vias joined to the end it leaves from and may end on those joined to the end it goes to, on
  every join layer (power_join VIA_ENDS, set by route_finish; FINISH_VIA_ENDS=0 turns it off): 10 of the 17 joined
  in its first round.
- **An inner layer the direction costs leave out keeps the stack rule's direction.** cs_probe's ROUTE_LAYER_COSTS
  name only its outer layers, so the finish laid diagonal runs on L3 and L4, whose wrong-way copper was at 16 and
  15 % of the 15 % rule before it. Such a layer now takes local_links' factors for its direction. With that, a 12 mm
  window and 3 million nodes the finish joined 14 of the 17.
- **The last three were pins with no via.** OUT_FAULT_N at U8.58, LA11_A at U53.6 and PTI_DN at U14.2, each walled
  in on L1 by Freerouting before it was routed. The fan-out had skipped OUT_FAULT_N because the line sits on three
  SOT-23 FET drains (a power-size pad, so a power-stage net by its rules) and U14's USB lines (left to scripted
  copper), and gate B had taken LA11_A's fan-out via for a power link. A board can now name pins the fan-out takes
  whatever its net rules say (board.FANOUT_NETS_ADD; cs_probe: OUT_FAULT_N and U14's four west pins, and the nudge
  made the room), and the route stage gives each fine-pitch pin still to route that has no via one before
  Freerouting (pin_escape.py: the finish's obstacles, the nearest spot within 2, 3 then 4 mm, the most crowded pins
  first, a spot that would neck another net's power island barred). On run 16's pre-route board 22 of 26 such pins
  got one.
- **The routing stage sweeps only its own unused copper.** Gate B keeps every fan-out via for the router. The routing
  stage now sweeps the dangling copper after the finish (pcb.py dangling_route): pin_escape's vias and the router's
  stubs on nets that are joined go, and a net still open keeps its copper, where the hand finish starts. Its first
  version took 48 items on the preview board, and 40 of them (32 gate A fan-out vias and 8 stubs) were copper of the
  frozen gate B copy, so the route's end check (canon.py --kept, approved copper kept) would have failed after the
  whole route. The sweep now keeps every item of the frozen copy (dangling.frozen_copper): an unused approved via
  stays, a dangling-via warning the finish lists, as section 48's signal pre-vias do.
- **The routed signals can cut a pour the power gate counted on.** The routed preview board failed one power path:
  the bench output's return, J5.2 to R74.2, put 1.06 A through C87's 0.45 / 0.2 mm in-pad GND via (limit 1.00 A),
  which carried under 0.45 A at gate B, because the routed L8 signals had cut the L8 GND pour beside R74. That via is
  now 0.6 / 0.3 mm at gate B (POWER_VIA_UPGRADE). A route preview before gate B is frozen finds such a path while the
  fix is still a gate B change.

## 51. Gate B's last three items: a dead via, a walled pad and a pour neck (cs_probe, 2026-11-05)

cs_probe's gate B run 19 (8 layers, L5 islands over a 3V3 background fill) ended with two 3V3 pads open and one copper
warning; each came from a different tool:

- **A background-rail via inside another rail's island joins nothing.** The island layer's background rail (the stack's
  power_fill, here 3V3) has the whole board for its region, so the fan-out's region test passed a 3V3 via under the
  ADC's DVDD pin that sat in the AVDD island round the pin beside it: the island filled round it and the pin's L1
  piece was left open. The fan-out now refuses a background-rail spot whose centre is inside another rail's island and
  counts the refusals ("spot(s) refused inside another rail's island"); a spot near an island's edge, centre outside,
  still touches the background and stays a preference.
- **A pin between two pins of another rail needs its own pre-link.** The same pin had no L1 way to its decap (the decap
  and two fan-out vias in the way) and the island covered every via spot under it, and a pull-up's 3V3 end was cut off
  from the pour by a short RUN link and ringed by decap GND vias. Both now drop into vias laid first (placement
  PRE_LINKS and PRE_VIAS, the decap joined on L8): the routability map and the link trial show such a pin before gate B.
- **A thermal relief can leave a pour neck, and DRC does not say where.** The small-chip spokes (section 45's IPC check
  2) gave C125.2 a 0.2 mm relief; its corner and a via's clearance left a sliver of L1 GND pour that the fill's
  minimum-width pass grew back as a 0.095 mm neck, under the board's 0.127 mm minimum connection width. kicad-cli's
  JSON gives a warning's items only, and a zone's position is its outline's first corner, so the summary showed the
  pour's anchor 150 mm away. necks.py is a copy of KiCad 10's own test (its 2 x (epsilon + max error + fill margin)
  allowance, 0.115 mm for 0.127, its outline walk and its "substantial" sides), matched to a warning by its actual
  width: over all 420 nets and 8 layers it finds the one neck run 19's DRC had, where a first version without the
  allowance found 114 (most of them across 0.12 mm sense tracks). chip_spokes now puts a spoke pad beside such a neck
  back to a solid join, as it does a starved one (C125.2 solid: the warning gone, no new item), and the gate B
  summary prints each neck's place.

## 52. A rail's cluster island over an IC's pin row (cs_probe, 2026-11-06)

- **A cluster rectangle round one supply pin covers the IC's other pins and its fan-out via row.** The island layer
  draws a rectangle round each cluster of a rail's pads, 1 mm past them. Round the ADS1220's AVDD pin and its two
  decaps it also covered the next pins and the row of signal fan-out vias just past the pin ends, with the rail's own
  two vias on either side of the row, so the island's copper between them ran through the row's gaps. Section 51's
  pre-link then gave the DVDD pin beside it (the background 3V3) its via in the widest gap, and island_necks found a
  0.45 mm neck (limit 1.0) at the end of gate B. No spot in that row could leave 1 mm: the gap was 2.35 mm centre to
  centre, and a 1 mm neck beside a 0.35 mm via with its 0.25 mm clearance needs 1.85 mm on one side of it.
- **Leave such a cluster without its rectangle.** `board.ISLAND_CLUSTER_SKIP = [(rail, part role or reference, why)]`
  (power_stage) drops the rail's cluster that holds that part's pads, keeps its other clusters, and stops the stage
  when an entry matches no cluster. The pads keep their L1 copper and the rail's links (the island was 4 x 5 mm and
  fed by one L8 link from the regulator anyway), and the background fills under the pin row, where the DVDD via now
  meets 3V3. Look for it at gate A: a supply-pin cluster whose rectangle covers pins of the background rail, or the
  fan-out row of the same IC, necks the island or strands the pin, and the neck check only runs at the end of gate B.

## 53. A pin escape that takes its neighbour's only via spot (cs_probe, 2026-11-06)

- **Cause.** The route stage's pin escapes (pin_escape.py) give each fine-pitch pin still without a via the nearest
  spot, the pins with the fewest spots first. Three neighbours on the 74LVC8T245's 0.65 mm pin row (U53.5, U53.6,
  U53.7) had no via, and the board's 1.5 mm L8 VSYS trunk ran under that row, so no via fitted in front of any of
  them. U53.6 went first and took the one spot west of the trunk with a stub that crossed in front of U53.5; U53.5
  then had none within 4 mm, Freerouting never reached it, and LA10_A was still open after the A* finish (the route
  preview of gate B run 18's board).
- **Retry the walled-in pin first.** A pin left without a via now takes up the escapes this run laid within 2.5 mm
  of its pad, escapes first, and those pins escape again after it, in each order (up to three of them); the new set
  is kept only when every pin has a via again, else the old one goes back exactly. On run 20's board U53.5 took the
  west spot and U53.6 went round it to a second one (4 mm reach). Greedy nearest-first escapes need a second look
  wherever a trunk or a pour bars vias from the front of a pin row.

## 54. A layer lost in the Altium hand-off: rev A's pads came as bare copper (mother_hat rev A and B, the owner, 2026-11-06)

mother_hat rev A was ordered from Altium's files. Its boards came back with bare copper pads and no solder finish on
them: something in the hand-off did not carry a layer across (the owner), and nothing read the zip the fab got before the
order. Rev B was ordered from KiCad's own files (rule 2 of the first project's briefing: KiCad only to fab files, 2026-10-09) and
arrived with ENIG on every pad. Rev A was hand-built on that copper and still has its unexplained 5 V short; bare copper
wets poorly, which makes bridges and cold joints more likely, so it is one more suspect there, not a proven cause.

- **Order exactly the files the gates checked, from KiCad.** No translation step between the gates and the fab.
- **The fab stage reads the zip it built.** `gerber_zip.py`, run by `pcb.py <board> fab`, stops the package on a missing
  copper, mask, silkscreen, outline, top paste (for an assembled order) or plated drill file, an inner layer count that
  does not match the board, a copper or outline file that draws nothing, and a solder mask with no openings.
- **Look at the fab's own render before paying.** Every pad should show in the finish colour; a board that shows green
  or copper where the pads are has lost a layer.
- **On arrival the pads show the ordered finish** (`docs/10` step 1). Copper-coloured pads: stop and ask the fab.

## 55. Long joins past the search limit, and ends walled in by routing copper (cs_probe, 2026-11-06)

- **Cause.** On the route preview of gate B run 18's board the A* finish left four signal pairs of 25-54 mm open.
  On the 0.025 mm grid each ran past its 3 million node limit (the search fills every cell nearer than the goal), and
  on the 0.1 mm grid it could not leave its 0.4-0.65 mm pin row. A wider window or a heavier heuristic (ASTAR_HW=2)
  joined none of them.
- **Corridor.** A long pair (over 8 mm) the plain search leaves blocked or at its limit, from the second round on,
  first finds its way on a 4 times coarser copy of its masks (a coarse cell is free where any of its fine cells is, so
  the gaps between pins stay open), then searches the 0.025 mm grid only within 1 mm of that way and 2.5 mm of each
  end (power_join.CORRIDOR; FINISH_CORRIDOR=0 turns it off). LINK_IRQ, 54 mm, which Freerouting never routed, joined
  this way. A wall thinner than two coarse cells can vanish on the coarse copy; real walls (a track and its
  clearances, about 0.4 mm) are four coarse cells or more.
- **Rip-up.** A pair still open after the rounds takes up the routing stage's own copper of other signal nets within
  1.5 mm, then 2.5 mm, of an end (its pin end first), joins, and the nets taken up join again; the new copper is kept
  only when every one of them joins, else the board goes back exactly as it was (also on any error). Never touched:
  the frozen gate B copy's copper, hand routes, and GND, power, plane, impedance, scripted and sense nets. LA10_A at
  U53.5 joined after six items of LA9_A, LA11_A, LA12_A and LA15_A were taken up and laid again. Two pins with no via
  room at all (OUT_FAULT_N at U8.58, PTI_DN at U14.2) stayed open: the rip-up cannot make room that gate B copper
  takes, which is why they are fanned out at gate A (FANOUT_NETS_ADD). Each try costs up to four A* runs, so
  FINISH_RIPUP_S (45 min) bounds the rip-up; on this board it took 13 min for three pairs. The board after both:
  0 DRC errors, 2 of the 4 pairs open, plus the unstitched GND pour pieces that stitching joins.

## 56. GND pour pieces the route left untied (cs_probe, 2026-11-06)

- **Cause.** On a pour-first board (`GND_POUR_FIRST`) gate B draws the L1 and last-layer GND pours, so the route
  tail's `gnd_pour` found them already on the board and only refilled them: no stitching grid and no joins. Route 21
  joined every signal (0 DRC errors) and still had 11 GND pour pieces unconnected.
- **The tail runs `gnd_repair` on such a board,** with GND among its repour nets: it joins the pieces the signals cut
  apart and lays the stitching grid once no other link is open (`GND_STITCH=auto`, as before; the grid keeps out of
  the inner power islands). On a copy of route 21's board: 11 unconnected to 2.
- **Pieces already tied.** `gnd_pour.groups` traces the outer copper only, so a piece tied to the L2 plane by its own
  via looked apart: 15 pieces where the DRC showed 11, and 5 where it showed 2 after the grid; `join_orphans` laid
  vias and tracks for them. It now leaves a piece alone when one of its vias reaches an inner fill of the net that
  the main group reaches too (`plane_tied`).
- **Pads the routing walls in need their via before routing.** The two left were pour pads with no fill round them
  and no via room after routing: U14.5 (with U14.6, which no track can pass) between USB pairs on L1 and L3, and
  R219.2 inside a signal's loop. The route's rip-up never takes up USB, GND or gate B copper, so the fix is at gate B:
  board.py `POWER_GND_PINS` gives each its own via there (a gate B change: the gate re-opens).
- **Small-chip spokes go solid before the joins.** `chip_spokes` (IPC check 2) sets a 0402/0201 pad solid when the
  routing or the grid starved its spokes, but it ran only at the route end, after the joins: R194.2, an 0402 between
  two L1 signals, then went solid into a piece with no via. `gnd_repair` runs `chip_spokes` before `join_orphans`
  now; on the same copy the route end then had nothing left to change (0 DRC errors, only the two walled pads apart).
- **Also from that run.** `dangling.py`'s six rounds left one via of a dead-end chain (one link goes per round): up to
  20 now (`DANGLING_ROUNDS`). The voltage-spacing block of the `.kicad_dru` came out in a new order on each run (the
  net names arrive from a set; 133 lines changed between gate B and the route with the same rules): sorted by name now.
- **Joins stay clear of the power islands, or are listed.** `island_vias` (list 15) runs after `gnd_repair` and takes
  out every routing-stage GND via through another net's inner island, so route 22 lost five of `gnd_repair`'s joins
  (in the L5 VIO and PU_RAIL islands) and ended with six GND pieces apart; the dry run on route 21's copy had never
  run `island_vias`. `join_orphans` (`via_tie`) now sorts its spots: clear of the islands first, nearest the piece's
  pads, the stitching via before the 0.35 / 0.2 mm signal via. A spot also counts when its disc lies over an inner
  fill the main group reaches (the L2 plane), not only over the main group's fill on the other outer layer (on 8
  layers that side is often parts and signals), and none is taken inside another net's fill on that layer. A piece
  over an island with no spot clear of it takes its via through the island, as gate B's `gnd_reach` does, where gate
  B's neck rule still passes (`local_links.via_necks`); each such via goes in `route/gnd_island_ties.json`, which
  `island_vias` keeps and a fresh route start clears. On route 22's board R184.2 + R182.2 and D37.1 joined clear of
  the islands, and R216.2 (PU_RAIL), R194.2 and D29.1 (VIO) through one, each a 0.45 / 0.2 mm via. The neck test
  first got two things wrong there. It cleared each via by the 0.2 mm zone default, not the L5 islands' own 0.25 mm,
  so R194.2's first via passed it and `island_necks` then measured the VIO island at 0.95 mm; the zone's own clearance
  counts now. Its sliver test (an eroded piece with none of the island's items in it), which gate B's early links use
  because the island's later items are not laid yet, barred R216.2's via at the island's edge, where no current flows;
  the routing stage takes the gate's own rule alone (`items_only`: the island's items split).
- **A piece with no via spot at all: the routing copper moves.** C49.2's piece (U10's timer cap) was walled in on L1
  by U10's signal leads, and every spot in it lay over three L4 signals (QW_SCL, QW_SDA, PT_DVDT) and two L3 ones; no
  track reached the main group. `gnd_ripup` (run by `gnd_repair` and `gnd_pour` on what the joins leave apart) lists
  the spots where only the routing stage's own signal copper is in the way, takes that copper up at the cheapest
  (fewest nets, then the least length), lays the via, joins those nets again with `route_finish`'s A* under its
  rip-up rules, sweeps the stubs the cut leaves, refills and checks that the piece is tied. A try is kept only when
  all of that holds; otherwise the board goes back exactly as it was. The joins need the board's own finish settings
  (`STEP_ENV["route_finish"]`): on the outer layers alone the A* could not start from a cut L4 run, and all six tries
  failed. With them, 7.9 mm of PT_DVDT's L4 run moved and a 0.35 / 0.2 mm via joined C49.2. All six pieces were then
  joined on a copy of route 22's board, with 0 DRC errors, 0 unconnected and every island neck passing.
- **Point tests on a board-wide fill are slow.** The L2 plane is one polygon with thousands of holes, so each
  `Contains` on it costs milliseconds: `spot_grid` cuts every board-wide fill to the piece's box first.
  `test_gnd_ties.py` covers the spot rules and the ties file.
- **A pour neck to copper that joins nothing is trimmed.** Route 22 kept one connection-width warning in a fill: a
  0.06 mm neck in the L1 GND pour above J8 pins 7 and 8, between the LEP_MISO and LEP_CS leads, to a 0.13 mm2 finger
  with no pad, via or track on it. That is under the board's 0.127 mm minimum connection and under the 0.09 mm finest
  copper JLC makes on 6 and more layers; the zone's 0.2 mm minimum width does not catch a pinch between two corners.
  DRC names only the zone (its position is the outline's first corner, 196.3 / 27.7 here), so `necks.py` finds the
  neck. `pour_necks.py` (route end after the small-chip spokes, and again after the GND tidy) cuts the fill there: a
  side that holds none of the net's items gets a rule area that forbids fills only, over it and the neck; a neck
  whose sides meet round the other way gets a disc of it; a neck with items on both sides stays. A round that adds a
  DRC error or an unconnected item is put back.

## 57. Impedance lines: doubled pad leads read as narrowing, and a line with too many vias (cs_probe, 2026-11-06)

- **Cause.** Route 22's finish stage passed every gate but IPC check 6 (`ref_plane.py`, impedance lines), which
  stopped the fab package on four USB90 nets. OWN_DP, PT_DP and PT_DM each had a 0.15 mm, 1.01 mm pad lead laid twice
  by gate B, lying wholly under the net's own 0.2 mm line. The width check summed the two copies (2.02 mm, past the
  2 mm neck-down from a pad) and never asked whether wider copper of the net covered them. PTI_DN had 6 vias where
  the budget is 4: Freerouting laid it as three L1 / L3 hops, one under its partner PTI_DP beside J3, one past U34's
  pin fan-outs at U15, one under U14.
- **The width check measures copper, not segments.** A run of off-width segments (joined at shared ends, a doubled
  segment counted once) is as long as the area of its copper outside the net's own on-width tracks and pads on that
  layer, over its narrowest width (`ref_plane.width_runs`). A narrow segment inside the line or a pad narrows nothing;
  one partly inside counts only the part outside. `test_ref_plane_runs.py` covers covered, doubled, pad and partial
  runs. The three nets pass with their gate B copper unchanged, so gate B stays closed.
- **A line over its via budget is joined again with dear vias.** `zline_vias.py` (route tail, after the dangling step,
  before the GND pour) takes up the routing stage's own copper of each such net (never the frozen gate B copy's
  copper or hand routes), joins it again with route_finish's A* at the class width on the fast layers, and raises the
  via cost each try (100, 300, 1000 grid steps; route_finish uses 30), then tries the pair's two lines together in
  each order. At 100 and 300 the A* still bought vias to stay off L3's wrong-way cost (factor 5 on the horizontal
  layer): PTI_DN went to 5. At 1000 it ran 3.
- **The A* can double a pin row.** It stops on any point of the goal's copper, so PTI_DN's re-join ran 2.9 mm along
  U15's own flow-through track from pin 3 to pin 4. New segments whose two ends are held by the net's pads, vias or
  other tracks, and without which the board is no less joined, are taken out (`zline_vias.prune`): a segment is
  tested off the net and moved off the board, since a net-less track in place still bridges, and a track's landing
  on a via's centre stays.
- **A re-join can cut a GND pin off its pour.** The first 3-via PTI_DN wrapped round U15's west pin column on L1 to
  stay off PTI_DP, which leaves the chip's other column the same way, and cut GND pin 2 off the L1 pour that tied it
  to a via 1.2 mm away. The piece held no room for a via, so the GND steps after the join (`gnd_repair`, `gnd_ripup`)
  left it apart. A try that cuts a GND piece off is now joined again with the net's tracks and vias kept out of the
  ground round that piece as it was poured before (`ZLINE_GUARD` 1.5 mm round it, up to two rounds). PTI_DN then left
  U15 by the east end of its flow-through track, through a via to L3 as Freerouting had: 3 vias, 57.4 mm on the
  finished board against PTI_DP's 52.3 mm (11.3 mm apart before), L3's wrong-way share 11.1 to 12.6 % (under 15 %).
- **A try is kept only when it costs nothing.** Every net in it joined and within budget, a refilled DRC with no more
  errors, unconnected items or GND pieces, each inner layer's wrong-way copper under 15 %, and the power gate still
  passing; else the board goes back exactly as it was. The power gate takes about 21 minutes on cs_probe, so the board
  as it was is gated only when a try fails it.
- **On a board already past the GND steps,** re-run the route tail from the step (`ROUTE_FROM=zline_vias pcb.py
  <board> route`), so the GND pour, `gnd_repair` and the route end's checks follow, then part numbers, tidy and finish.
  The route end's checks then meet the part-numbers stage's order codes (cs_probe's C155 and C156) and the pour-neck
  trim its own last pass laid, which a fresh route never shows them. Its placement and rules checks now take a Value,
  LCSC or MPN field that is what design.py names now (`placement_diff` and `approvals rules`, both
  `--codes-from-design`), and the comparisons after gate B leave the `pour_neck_trim_*` rule areas out with the copper
  (`canon.canonical(copper=False)`); the approval hashes keep both.
- **A new order code needs its CPL row before the fab stage.** `jlc_cpl apply` gives a code with no TABLE row no
  fields and says nothing, so C576715 (C155 and C156's new code) was found only by the fab stage's CPL check, after the
  tidy and the finish had run. The part-numbers stage now runs that check itself and stops on it, naming the codes.
  `jlc_cpl.py fit <board> --only <LCSC> --write` fits and merges only those rows (the rest of TABLE stays as it is;
  a polarised part whose pin names cannot be compared still needs a HAND row); then run part-numbers again, since
  `apply` writes the new rows' fields onto the board.

## 58. Order notes that nothing checked against the board (cs_probe, 2026-11-06)

- **What happened.** The fab README's order-day settings come from `board.py` `FAB_SETTINGS`, typed by hand early on
  and never checked again. cs_probe's said the screen panel plugs into J11, which became a banana socket when the
  connectors were renumbered (the panel's socket is J15). They also left out the edge rails, the PCBA remark and the
  part to source before the order, all of which the 2026-10-26 JLC assembly check had worked out on an older
  placement. The owner's parts list carried the same old numbers: antenna sockets J8 to J10 for J12 to J14, and the
  probe header J12 for J16. The owner found the gap by asking for a map of what JLC loads and what he loads.
- **Rule now.** Before the fab stage, re-measure the order settings on the final board and write them into
  `FAB_SETTINGS`:
  - the assembly type, with any part the fab places only on its dearer service;
  - edge rails clear of the edge connectors: no tab beside a connector's mouth, and no rail on an edge a part
    overhangs;
  - the PCBA remark: overhanging parts, plated legs with no paste opening (cs_probe's 12 USB-C shell legs), parts to
    bake;
  - parts to source before the order.
- **Check every designator** the notes and the owner's parts list name against the board's values. Then give the owner
  a who-loads-what map of the board: what the fab places from stock, hand-solders or needs sourced, what is not fitted,
  and every socket the owner plugs something into.

## 59. One part number split over several BOM lines: JLC leaves the whole group off (cs_probe, 2026-11-07)

- **What happened.** The Fabrication Toolkit groups BOM lines by value and footprint, so one LCSC part can sit on
  several lines. On cs_probe, the "1uF 50V", "1uF 16V" and "1uF 10V" capacitors were all picked as C15849, and the six
  switches SW1 to SW6 each had their own label. That made 11 part numbers spread over 28 lines, 105 parts in all,
  including the USB-C, banana and U.FL sockets. JLC's parts page (November 2026) drew each such group as one merged
  row. It left every line of the group unselected with a quantity of 0 and a warning icon. The header still read
  "180 Parts confirmed", so the counts looked fine. An order placed from that page would have left those parts off.
  The owner did not catch it; the screen check of the parts page did, by the unticked boxes.
- **Rule now.** Give the fab one BOM line per part number. The fab stage runs `jlc_bom.py merge` on the Fabrication
  Toolkit's `bom.csv`. Each merged line carries every designator, the summed quantity, and the group's distinct values
  joined by " / ". Lines with no part number and DNP lines stay as they are. `jlc_bom.py check` fails a BOM that
  still repeats a part number.
- **At the parts page,** check the Select column as well as the header counts. Every fitted line must be ticked with a
  quantity above 0; an unticked line is a part the fab will not place.

## 60. First power on a real board: the bench supply, the charger with no pack, and the score sheet (mother_hat rev B, 2026-11-13)

- **What happened.** Board 1 passed steps 2 and 3 of `docs/10`, but the score sheet marked V1 to V5 FAIL. The owner's
  supply was a fixed 12 V, 1 A brick that read 12.19 V, and the 12 V input and the rails that follow it had ranges of
  11.9 to 12.1 V. BAT read 12.17 V with no pack fitted, where the notes said 0 to 8.4 V; the D2 STAT LED blinked; Q4's
  gate read 0.88 V.
- **Why BAT read 12 V.** The BQ24133 holds its BATFET (BATDRV) on while ACN minus SRN stays under 220 mV. With no pack
  nothing pulls SRN down, so BAT follows SYS through the FET. That is normal, not a fault. With a 2S pack fitted, BAT
  read the pack (7.24 V) and the FET turned off as expected. STAT blinking at 0.5 Hz with no pack is the datasheet's
  "battery absent" fault indication, also normal.
- **Why charging hummed.** A 2.1 A charger on a 1 A supply drew 380 mA, SYS sagged to 7.29 V and the inductor hummed:
  the input collapsed and restarted. The charge test needs a supply rated over the charge power (about 1.4 A at 12 V
  here), so it waits for a real bench supply.
- **Rule now.** A power step names its input net (`"input": "+12V_RAW"` in `inspect.json`). When the measured input is
  within 5 % of its range's centre but outside the range, `arrival.py score` moves that range, and the range of every
  rail in the step that shares its upper bound, by the same offset, and says so on the line. Regulated rails keep
  their own ranges. Write each charger's no-pack BAT and STAT states from the datasheet into the step's notes.
- **Pictures past the attachment cap.** A long bring-up thread runs out of attachments. Put each step's pictures on one
  page (a tab per check) and send its link.

## 61. A bridge under a hand-fitted LGA module, found only after the whole set went on (mother_hat rev B, 2026-11-14)

- **What happened.** Board 1 passed arrival steps 0 to 3 with +3V3_H at 122 kOhm to GND. The owner then hot-air fitted
  four modules (SAM-M10Q, AS3935, BL5340PA, ME25LS03) and ran the Pi self-test. The GNSS was silent and every pull-up to
  the 3.3 V rails read low. TP7 then read 0.6 Ohm to GND. Lifting the two ferrites that feed the radios cleared neither,
  so the short was on +3V3_H. The SAM-M10Q sat off centre; lifted, it showed a solder bridge underneath. A new part
  cleared the short.
- **Cost.** A Pi run against a dead short, a thread of guesses, two ferrites lifted and refitted, and one module.
- **Rule now.** After each hand-fitted module, measure its supply rail to GND before fitting the next (`docs/10` step 4).
  An LGA that does not sit square after reflow gets lifted, not pushed. Lift ferrites to split a rail before lifting a
  module.
- **Second bridge, same part.** The replacement SAM-M10Q then held I2C SCL low: pin 12 bridged to pin 11 (GND), found
  with `pinctrl get 2,3` (SCL lo, SDA hi) and lifted again. The ceramic patch on top soaks up the hot air, so the pads
  under it reflow late and unevenly.
- **Owner's call (the owner, 2026-11-14).** On future boards with GPS, do not hand-fit a patch-antenna module: use a GNSS
  module with an external antenna (u.FL or SMA), or have the fab place the patch module in its reflow oven.

## 62. Gate B on a corrected board at 7.6 A: vias off their island, a grazing lead, a fenced-in join, an octagon neck, via leads read as one track, a band short of its load, joins under IC bodies (cs_probe, 2026-11-14)

- **Array vias off their island.** For 7.6 A (the review's row C10) J4's two VBUS arrays took 0.8 / 0.4 mm vias.
  `place_array` took the free spots nearest the pad. Within its 1.5 mm search one via fitted at each pad, 0.6 mm
  east of the L5 PT_VOUT corridor, so neither met any L5 copper, and the dangling step removed both: the
  pass-through's 7.6 A would have had no via at J4. Rule now: an array whose vias feed a zone of their net on an
  inner layer (not an L8 or inner-layer trunk link) takes the spots at least 0.2 mm inside that zone first
  (`power_links.INSIDE`), nearest first, and its log line names any via it had to leave off the zone. Give the
  search radius room to reach the zone (J4: 3.5 mm).
- **A lead that grazed the next pad.** The test lead from the pad to a candidate via started 0.1 mm inside the pad's
  edge, so a 0.4 mm lead stuck out 0.1 mm past it. Beside J4.A4 it passed 0.05 mm from the SBU2 pad, and every spot
  north of the pad's centre line failed on the lead alone. A lead that fails now gets one more try from lead/2
  inside the pad's edges (the first try is unchanged, so arrays that fitted before keep their vias). J4 then took
  three vias at each pad, all over L5.
- **A join fenced in by hand copper.** Gate A's new L8 pre-links (the USB-C IN cut-off) walled in the Qwiic and
  Lepton corner. `group_join`'s A* window of 4 mm round the two nearest pads of QW_3V3's two halves had no way out,
  and the join failed at once. When that search fails, `group_join` now starts from the nearest track or via ends
  of the two halves, layer by layer, in an 8 mm window (`OPEN_PAD`, at most `OPEN_TRIES` 4 pairs): QW_3V3 joined
  in 2 s along L8, under J3 and J4.
- **Two band ends that crossed.** `power_links` draws each band's ends as octagons. A 0.85 mm band that started
  0.15 mm inside the end of a 0.6 mm stub had its octagon's corners cross the stub's, which left a 0.04 mm neck.
  Start the wider band where its octagon's flat end lies on the narrower one's (here 0.125 mm further in: the
  difference of the two half widths). Its octagon then holds the stub's whole end.
- **Via leads read as one track.** The power gate's heating check (IPC check 5) joined every touching track of one
  layer and one width into one run. Three 0.8 mm leads from one point inside Q6.2's pad to its vias (0.6 to 1.5 mm
  each, all inside the L1 band's fill) became one 3.17 mm run, over the 3 mm minimum, and failed at 32 C on the
  whole-net solve. Where three or more tracks meet on a pad or a via of the net, each one's run now ends there: that
  copper takes their heat. Three tracks that meet on nothing (a bare tee) are still one run.
- **A band that stopped short of its load.** The bench input's 2.2 mm L1 band ran 30 mm over its L8 trunk and
  ended at the clamp D14, 1.4 mm short of the first input capacitor. Its share of the 7.6 A went down D14's vias to
  L8 and up again at the capacitors, and the via nearest the trunk's turn carried 1.99 A of its 2.0 A on the
  whole-net solve. A third 0.8 / 0.4 via beside it took only 0.87 A. A 1.4 mm L1 link from D14's pad to the
  capacitor's took D14's vias to 0.4 A or less and the path's drop from 32 to 27 mV. End a band on the load's own
  copper, and put vias only where the current has to change layers.
- **Power joins under IC bodies.** Since 2026-11-04 the routers keep new copper out from under IC bodies
  (`bodies.py`, the owner: "please dont route underbody where possible"), but gate B's own joins had no such obstacle.
  On the corrected board `power_join`'s A* ran 3V3_S3 from the ESP32-S3 module's 3V3 pin 17.1 mm west on L1 under
  the module, and AVDD 6.0 mm under U9 to a via inside its body: the under-body report grew from 10 ICs to 13.
  `power_join.CORES` (set by `power_join`'s rounds and by `group_join`) now makes each IC's core an A* obstacle on
  its own side and a via block on both, and `bodies.hits()` adds the same rule to the exact check of every join
  laid there. Cut from a copy of the board and joined again, both took a via beside the body and ran under it on
  L8, the far side.

## 63. Route escapes: pair ends matched by their copper, and joins that ran back along their own net (cs_probe, 2026-11-14)

- **The DRC names either item of a pad with a track on it.** `route_escape` (route_finish with `FINISH_REFS`, before
  Freerouting) keeps the open pairs with an end at the listed parts, and found them by "of U15" in the DRC's
  description of each end. For an end on a pad with a track on it, the DRC names the pad or the track, and which one
  changed from one DRC of the same board to the next. On the corrected cs_probe the two USB lines from J3 to U15
  (PTI_DP and PTI_DN, about 10 mm each) were found 2, 2, 2 and 1 times out of 2 in four DRCs, and not at all in the
  route's own escape step, which left them to Freerouting. An end now also counts when a listed part has a pad on
  the copper piece the end lies on (`route_finish.piece_refs`, through the board's connectivity).
- **A join can run back along its own copper.** The A* starts on the point of its net's copper that the DRC named,
  and its own net's copper is open ground to it. It may run back along that copper before it leaves, as it may run
  along a pin row before it stops (section 57). PTI_DN's escape ran 3.9 mm back along U15's flow-through track, and
  PTI_DP wound round J3's A6 to B6 pre-link 0.05 mm beside it. Section 57's `prune` (now `power_join.prune`) runs on
  each finish round's new copper: a segment whose two ends are held by the net's pads, vias or older tracks, and
  without which the board is no less joined, is taken out. cs_probe's escape step (U8, U17, U10, U15): 12 and then
  2 pairs, all joined, 19 segments taken out, in 3 minutes; the DRC's error count is unchanged.

## 64. A gate B join over the via room of pins whose fan-out via a trunk took (cs_probe, 2026-11-14)

- **What happened.** Gate B's VSYS trunk runs on L8 under U53's pin row (a 74LVC8T245, 0.65 mm pitch) and took the
  fan-out vias of the three pins above it, LA10_A, LA11_A and LA12_A (`fanout_ic.yield_to`). Nothing gave them new
  vias until the routing stage's pin escapes, which run after all of gate B's copper. On gate B 3b4fd0d2
  `power_join` laid AVDD's join on L1 along that pin row, 14.4 mm long and 2.3 mm from the pads' centres, over the
  only room left for their vias. On the gate B before it (4189d516) that join had gone another way. Every gate B
  check passed. The route's pin escapes then found no via spot within 4 mm, Freerouting and the A* finish could not
  reach the pins, and all three lines were still open when the route ended.
- **Rule now.** A pin whose fan-out via a pre-link or trunk takes gets a new one at once. Gate B step `pin_escape_b`
  (`pin_escape.py --gate-b`, right after the via arrays and trunks, with `PIN_ESCAPE`) takes each pin that had a
  via on the approved gate A copy and has none now. It gives each one the route stage's escape: the nearest spot
  within 2, 3 or 4 mm, island necks kept, no copper under IC bodies, neighbours laid again for a walled-in pin. The
  stub and via go on locked in the FANOUT group, so the rest of gate B's copper goes round them. On the same board
  it gave 17 of the 19 such pins a via, all three at U53 among them (U53.5 through its neighbours' retry). The
  other two, U4.14 and U10.20, had no spot within 4 mm; both were joined on 3b4fd0d2's route all the same. The
  route stage's pin escapes still run, for every pin left without a via.
- **Why it was missed.** A gate B check proves the power copper, not the signals' room. The trial route
  (`pcb.py trial`, on with gate R) shows such opens before the owner's review. A board on the older A and B gates
  has no trial, so a walled-in pin first shows up in the route.

## 65. Two opens the route made after it had joined them: a dead-end sweep through a joined line, and an escape over a GND pin's pour path (cs_probe, 2026-11-14)

- **The dead-end sweep cut a joined line.** The route tail's `dangling_route` deletes every track end and via the
  DRC calls dangling, round after round. On cs_probe's route on gate B 3b4fd0d2, `zone_clear` took Freerouting's
  via at the end of BB_PS's 44.7 mm L7 run (it sat in a power island), and the A* finish joined the line again with
  a new via 0.3 mm short of the run's end, on the run's side. The run's last 0.3 mm and its 45 degree tail were now
  a dead end. The sweep took the tail in one round, then the whole run in the next, as its end was still free, and
  BB_PS was open when the route ended.
- **Rule now.** The sweep never opens a net. Each round it moves its items off the board, reads KiCad's
  connectivity, and takes a net whose pads then fall into more groups item by item. An item whose deletion alone
  would split its net stays (reported as kept), or, for a track that carries the join with its body, is cut back
  from its free end to the first copper of its net along it (`dangling.trim`). On a copy of that board the sweep
  took the tail, cut the run back 0.18 mm, and BB_PS stayed joined (`test_dangling.py`). Setting the item's net to
  none and reading the connectivity does not show the split: KiCad joins copper by shape, and a netless track still
  links its net's pieces.
- **An escape over a GND pin's only pour path.** U15.2, the pass-through ESD part's GND pin, reaches GND only
  through the L1 pour to C111.2's GND via 1.9 mm west of it, between pins 1 and 3. The route's escape step
  (`route_escape`, the A* before Freerouting) ran PTI_DN up that gap. The pin's pour piece stayed apart to the end,
  and `gnd_ripup` never moves an impedance line. `route_escape` and `pin_escape` now keep out of
  `placement.ROUTE_KEEPOUTS` (ROUTE_KEEPOUTS_ON), as Freerouting and the route tail did already, and cs_probe has
  a box over the gap (`u15_gnd_pour`, as `r74_gnd_pour` holds R74.2's pour, section 56). With it the escape took
  PTI_DN east on L3, and the gap stayed free for the pour.
- **Why it was missed.** Gate B's GND reach check proves each GND pin's way through the pour before routing, and
  nothing holds that way open after it. A pin with role `pour` and a narrow way to its via needs a route keep-out
  over that way, set by hand for now; a check that lists such pins at gate B would find them before the route.

## 66. A finish that chased a piece with no pad: a line the router laid through another net's approved pour (cs_probe, 2026-11-14)

- **What happened.** On cs_probe's route on gate B 50411cd2, Freerouting ran PT_DVDT (C48.1 to R41.2, the
  pass-through switch's dV/dt cap) from an L3 run down an L7 run, with both of the L7 run's vias inside PT_VEF's
  approved L1 pour. `route_fr` keeps a gate B pour out of a pass only for nets the pass does not route, and PT_VEF
  (class HighCurrent) was in the signal pass's network, so its pour reached Freerouting as a plane that other nets
  may cross. `zone_clear` then took both vias and the two L1 tracks to R41.2 out of the pour, as it must. The L7 run
  was left as a piece with no pad, and the DRC's ratsnest went from C48's piece to it and from it to R41.2. All
  three A* rounds and the rip-up tried to reach the piece's ends, 0.4 and 0.8 mm away, both inside the pour where no
  via may go, and PT_DVDT was open when the route ended.
- **Rule now.** A pair still open after the A* rounds whose end lies on a floating piece (routing copper of its net
  with no pad and no zone, none of it the frozen gate B copy's or the owner's hand routes) has that piece taken out,
  and the rounds run again (`route_finish.floating`, `FINISH_FLOATING`). The dead-end sweep would take the piece out
  anyway. On a copy of that board the finish took the 2 tracks out and joined C48's piece to R41.2 in its first
  round, on L8 and a via south of the pour (`test_route_finish.py`).
- **Not done yet.** A routed net's approved outer-layer pour could be kept out for the other nets at the source. A
  DSN keepout binds every net, the pour's own net too, so this needs the net taken out of the pass when gate B has
  joined all its pads.

## 67. A ground pad whose own fill holds no via: the fill as it would grow, and a pad-to-via track (cs_probe, 2026-11-14)

- **What happened.** On cs_probe's route on gate B 50411cd2, C49.2 (U10's timer cap, an 0402 GND pad) was a GND
  piece apart after the joins again (lesson 56), for a new reason. Copper boxed the pad in on L1: PT_FLT_N's lead
  to the west and its via to the north-west, R47's PT_FLT_N pad to the east, R41's PT_HG pad to the north, C49.1 and
  PT_ILM to the south, and a BN_PG routing via 0.8 mm to the south-east. Its fill was a sliver round the pad, and
  every one of the 112 spots inside it lay within 0.05 mm of the pad itself (the no-via-in-pad margin, list 11).
  `gnd_ripup` had no clean spot to try, and the DRC listed one unconnected item.
- **What a designer does.** Moves the signal via that pinches the fill, so the fill comes back round the pad, and puts
  the ground via in the room that opens; or runs a short track from the pad out to a via beside it.
- **Rule now.** When no spot inside the piece's fill is clean, `gnd_ripup` looks at the fill as it would be once a
  spot's own victims are taken up (`grown_spots`). The piece's fill and the main group's fills each take in the
  victims' shadows (a via on every layer, a track on its own), cut to the pour's outline and kept only where they
  touch the fill they grow from. A spot counts when its via lies inside the grown piece and inside a grown main fill
  on another layer, only movable routing copper is in the way, and it is not under an IC body. If that finds nothing
  clean, `stub_spots` lays a straight track (H, V or 45 degrees from the pad's centre, at most 1.5 mm of 0.25 mm) out
  to a via that clears the pad by the margin. Each spot is checked exactly with its victims moved off, then tried as
  before: take up, lay (locked), join again under the finish's rip-up rules, refill, sweep, and check the piece is
  tied. On this board the stub found three spots and none was clean (frozen gate B copper and BN_PG's clearance holes
  in the plane were in the way), so the grown fill comes first.
- **A shadow is the room the fill gets back.** The first grown test grew each shadow by GND's pair clearance
  (0.15 mm). The pour keeps its own clearance (0.2 mm on L1) and drops anything under its minimum width (0.2 mm), so
  each shadow stayed apart from the fill by a strip the fill never closes, and no spot fitted. A shadow now grows by
  the zone's clearance plus half its minimum width, or the pair clearance if that is larger, plus the margin.
- **Result.** On a copy of that board as `gnd_repair` left it, the rip-up took up BN_PG's via and its two short
  leads (1.4 mm), laid a 0.35 / 0.2 mm GND via in the via's place and joined BN_PG again: 92.9 mm with 4 vias became
  105.7 mm with 5 (it is a slow power-good line). The DRC went from 1 unconnected item to none, with every other line
  of its report unchanged, and the under-body list stayed as it was. `test_gnd_ripup.py` (12 checks on a synthetic
  board) covers the shadows, a grown spot that names a movable via as its only victim and passes the exact check
  with it moved off, no spot for a via outside the fixed copper that walls the pad in, and the stub's rays, pad gap
  and victims.

## 68. A ground return the routing squeezed into too few vias: relief vias beside the hot ones (cs_probe, 2026-11-14)

- **What happened.** cs_probe's bench input return (7.6 A from the USB-C input J3 to the 8 mOhm sense resistor R74)
  passed gate B with C74.2's 0.2 mm via at 0.47 A of its 1.00 A. The route then ran BN_VCC on L1 between the pads of
  C74, C87 and R74, BN_SW1's bootstrap lead across the same pour, and the bench converter's leads on L8. That cut the
  outer pours round R74 into pieces, so the current that had spread through them climbed from the L2 plane through
  the few vias left inside R74's piece. The route's end gate failed on that one path: C74.2's via at 1.56 A on the
  crop solve (1.11 A on the whole net), and two more 0.2 mm vias at 1.06 A. Route 1 (2026-11-03) had cut the same
  pour, and gate B then took four 0.3 mm vias into R74.2's pad. The cut comes back each time the router passes there.
- **What a designer does.** Puts another via, or two, beside the one that runs hot, inside the same piece of pour, and
  checks the current again.
- **Rule now.** A route step, `power_vias`, runs after the copper tidy. It solves the paths of GND and the board's
  ground nets as the power gate does (crop and whole net). Each via over its current gets
  ceil(I / (0.7 x limit)) - 1 relief vias of its net, at least one, within 2.5 mm, nearest first, 0.6 / 0.3 mm
  before 0.45 / 0.2 mm. A spot must:
  - hold the via inside the hot via's piece on every outer layer the hot via is in, and inside the net's copper on
    its inner layers (or, if too few spots pass that, inside its smallest outer piece: the cut-off one, where the
    current has to cross the via);
  - sit wholly inside a pad (only where VIA_IN_PAD allows it) or clear of it by the margin, never astride its edge;
  - keep out of other nets' inner islands and from under IC bodies;
  - pass `exact_violations`.
  After a kicad-cli refill the paths are solved again, for up to three rounds. A drop, an open or a hot track is
  reported and left alone, since no via fixes those. The end checks' power gate stays the record. The limit is
  unchanged: 1.5 A per 0.3 mm of drill (the owner's rule). Set `POWER_VIAS_NETS` for other nets, or "all".
- **Result.** On a copy of route 8's board the step solved GND's six paths (about 12 minutes a round with four
  workers), found the bench input return's three hot vias and laid four relief vias, each inside the hot via's
  pieces of both outer pours and clear of the pads: two 0.45 / 0.2 mm beside C74.2's, one beside C75.2's and one
  0.6 / 0.3 mm beside C78.2's. In the second round all six paths passed: the bench input return's busiest via is at
  0.95 of its limit on the crop (one of the new ones) and 0.75 on the whole net. `test_power_vias.py` (6 checks on
  a synthetic board) covers the count, the solver finding the one hot via, spots inside the cut piece and never
  astride a pad's edge, the vias laid clean with every via of the path under its limit after the refill, and no
  via where the piece has no room.
- **Not done yet.** Stopping the cut, rather than mending it: keeping routed lines out of the outer pours where a
  power path's return runs dense. It would cost routing room, and this board's route is done.

## 69. A rebuilt fab package whose gate record named the zip it had deleted (cs_probe, 2026-11-15)

- **What happened.** cs_probe's second fab package (the corrected board) carried a `gates.json` that named a Gerber
  zip, by its SHA-256 5623f671, that was not in the package: it was the 2026-11-06 package's zip. The finish stage
  hashed whatever zip lay in `fab/jlc` when it ran. On a board's first package there is none; on a rebuild it is the
  old one, which the fab stage deletes before it makes the new one. Nothing read the entry, so nothing failed, but
  the record that ties the gates to the ordered files named a file no one would order.
- **Rule now.** The finish stage's record names only the design files the gates ran on (board, schematic, project,
  rules). The fab stage writes `fab/gates.json` from it (`fab_readme.package_record`): it drops any zip entry left
  from an earlier package and names the zip it has just made, but only when the board file's SHA-256 is the one the
  gates passed on. If the board changed after the finish gates, the package is marked not ready to order ("run
  finish again"). `test_fab_readme.py` covers the four cases.
- **Result.** cs_probe's package rebuilt on the same board (120dffdd), with every finish gate passing again: its
  `fab/gates.json` names the four design files and the new zip (54eb33b6), the hash `fab/fab_files.sha256` lists
  for it, and no other zip.

## 70. A via array one short: a quick check that kept less than the board's rule, a repair step that deleted the proof, and a path that tied two pads as one (cs_probe, 2026-11-15)

- **What happened.** cs_probe's corrected board passed gate B with five of the six 0.8 mm vias its USB-C OUT socket
  J4 was given for 7.6 A: three by the A9/B4 VBUS pad, two by the A4/B9 pad. The change list said "three each". A
  second reviewer counted the vias on the frozen board against `gateB/power_links.json` and found one missing. Three
  faults had lined up:
  1. The arrays step lays each via after a quick check on a window of the board (`power_links.local_violations`),
     written as "the same rules" as the exact check. It kept the class clearance (0.15 + 0.02 mm) and left out the
     voltage spacing's pad gap (0.25 mm between PT_VOUT and any other net's pad, IPC-2221B A6) and a pad's own
     clearance. So it laid the third via 0.219 mm from a ground pad of the TVS beside the socket, and four leads at
     the socket 0.17 to 0.24 mm from pads they keep 0.20 or 0.25 mm from.
  2. The pours step runs a DRC and takes off "the grid routers' power tracks and vias" it flags, before it pours.
     It took any flagged power item, locked or not: the via, the three leads of the socket's other array and a
     ground lead. Its log said "removed 5 flagged tracks/vias". The next step printed "array ptout_j4a: 1 of its
     vias are gone from the board" in the stage log and went on.
  3. The power gate's path for the socket named both VBUS pads as one end. The solver tied them, the current went
     to the pad with three vias, and the path passed at 1.02 of 2.0 A a via. A plug's contacts do not share like
     that. Solved with each pad as its own end, the two vias carried 1.95 A each at an even split and 2.34 A at
     60 / 40.
  The change list's "three each" came from the arrays step's own line ("3/3 vias"), printed before the via went.
- **What a designer does.** Counts the vias at each pin of a high-current connector on the finished board, and
  checks each pin on its own: the mating contacts decide the split, not the board.
- **Rule now.**
  - One function, `power_patch.gap_to`, gives the gap a new track or via keeps from other copper. The exact check
    and the arrays step's check both read it (`test_local_gaps.py`: the two agree at every gap from 0.10 to
    0.70 mm, with and without voltage spacing, with tented and open vias, at a part's own pin gap and at a pad's
    own clearance).
  - `power_pours.clean` never deletes locked copper. In a flagged pair the unlocked item goes. A pair of two
    locked items keeps its DRC error, which stops the gate B summary. The log names each item it removes or
    spares (`test_power_pours.py`).
  - `power_arrays.py`: the gate B report lists every array with fewer vias of its net on the board than `board.py`
    asks, and the gate B record refuses the board while one is short (`test_power_arrays.py`). There is no
    accepted list: a board that cannot fit a count lowers it in `board.py`, where the change shows.
  - A connector's separate pads are separate ends of a power path. cs_probe's `power_paths.py` solves each USB-C
    socket twice, with 60 % of the current at one VBUS pad and then at the other (`usbc()`). The 60 % is an
    assumption, not a measurement; the result gives the share at which a via would reach its limit.
  - A lead that would lie along the lead of an array via already laid starts at that via
    (`test_array_leads.py`). With the right gaps, two of the three vias at J4's A9/B4 pad stand on the one line
    from the pad that clears both its neighbours. Their two leads from the pad lay over each other, and the power
    gate read them as one 4.95 mm run at the current of the pad's end: +55 C, a fail.
  - A number in a change list comes from the frozen board's own records (the report, the power gate's JSON),
    never from a step's log line.
  - Before a long gate B run, try its first steps on a scratch copy: `power_stage`, `route_scripted`,
    `power_links arrays`, `power_links zones`, a DRC, and the power gate for the net in question
    (`PG_ONLY=<net>`). On cs_probe that takes five minutes and found the two faults in the fix itself.
- **Result.** cs_probe's gate B ran again and froze as 8ebeaa31: 54 arrays whole (72 vias), the pours step
  removed nothing, 44 paths pass. USB-C OUT with 60 % at either pad: 12.3 and 8.6 mV of 30 mV, busiest via 1.61 of
  2.0 A (1.88 A at 70 %, a second reviewer's solve). The route on it joined every line and the fab package passed
  every finish gate. A scratch watcher listed every locked track and via after each gate B step: eight vias
  replaced by larger ones on the same spots, about 32 tracks redrawn by the tidy, 10 dead ends taken by the
  dangling sweep (named in its record), and nothing else gone.
- **Not done yet.**
  - `vs_part_gap` relaxes the gap to a part's own pin gap for any copper inside the part's box; the DRC's "VS
    part" rule relaxes it only against that part's own pads. No case on cs_probe (the gate's DRC is clean).
  - The heating check reads track runs only. A neck in a pour, such as the 0.65 mm channel out of a USB-C VBUS pad,
    is measured only where a lead lies in it.
  - Nothing in the engine checks that the other copper locked early in gate B (trunks, leads) is still there at the
    end. The array check covers the vias and the power gate solves every path on the copper that is left. The
    watcher above was a scratch script; as a gate B step it needs a rule for copper a step redraws on purpose.
  - The route stage's tidy wrote its record over `gateB/copper_tidy.json`, part of the frozen package (found by
    the second reviewer). It now writes `route/copper_tidy.json` (`COPPER_TIDY_OUT`).
  - `place_array`'s no-lead-twice rule holds for the leads it lays; the tidy's 0/45/90 redraw of three skewed
    leads at J4's other pad put them on one line again (listed three times by the heating check, never failed).

## 71. A schematic no person could read (cs_probe, 2026-11-16)

- **What happened.** The owner asked whether the generated schematics are readable. They were not. `gen_sch.py`
  draws every part on one sheet (cs_probe: 1491 x 1468 mm, 660 parts), ends every pin in a short stub and a net
  label, and packs the passives in a grid beside their group's ICs. There is no wire between two parts, so a reader
  has to match label names by eye to follow a circuit. It was electrically right (ERC, the netlist check), so no
  gate said anything. Owner's pick 2026-11-16: fix our own generator rather than adopt an outside tool.
- **Rule now.** A board can draw its schematic as pages (`SCH_STYLE = "pages"` in `board.py`;
  `engine/gen_sch_pages.py`); new boards should. The one-sheet style stays the default so no approved board's
  hashes move.
  - A page per functional group of `design.GROUPS`, split over A3 pages when a group is larger; a contents page
    lists them. The split is by size, not by circuit, so give a circuit that must read as one (a power stage, one
    motor port) its own page with `design.SCH_GROUPS = {page: [roles]}`; placement keeps `design.GROUPS`
    (cs_satpower, 2026-11-18: the independent review found L1 and its four FETs on two pages, each motor port over
    two pages, and the cut-out's hysteresis resistor beside the expander). A symbol with names on both sides takes
    `w=` in its `SYMS` entry when the names meet (U3 LM5176).
  - Each two-pin part is drawn at the IC pin it serves, with real wires: a pull-up goes up to its rail, a
    filter cap down to ground, a series part sits in line and its far net carries on beside it. Supply caps sit
    at the pin `placement.ANCHOR` places them beside on the board; the rest in strips by rail.
  - A net that stays on one page carries a local label; one that leaves its page a global label (a flag).
  - KiCad names a net local to a page `/<page>/NAME`. The engine looks nets up by bare name (`netnames.find`,
    `netclasses.resolve`, both refuse a bare name two pages share), and `check_netlist.py` now compares full names,
    so one design net drawn as two page nets is an open.
- **Result.** cs_probe drawn as 37 pages: KiCad's netlist of it equals `design.py` on 660 parts, 2084 pins and
  378 nets; ERC 0 errors. The demo board on the paged style went through gate A, gate B, the route and every
  finish gate with the page files in the gate record (`route/gates.json`). `test_sch_pages.py` redraws the board
  under test twice (same bytes), checks the netlist, ERC, one page per part and the name lookups.
- **Not done yet.** Parts with pins on the top and bottom of their symbol (stock FETs, references) get their
  labels beside the body, not wires to their neighbours. cs_probe keeps its one-sheet schematic for rev A (its
  gates are approved on it); a board moves to pages at its next re-opened gate P or A.

## 72. A cold start by a smaller model: what the instructions assumed (playbook, 2026-11-16)

- **What happened.** The owner wants the whole package to work on any model. A smaller model was given a clean copy
  with no other context and one job on the demo board: setup check, tests, change one resistor value, rebuild as far
  as it could. It passed setup and the tests, edited the right source file and stopped correctly at the approval. It
  also showed six places where the instructions leaned on a strong model's guesses:
  - it changed `r_led` from 1k to 1.1k and left `lcsc="C11702"` (the 1k part) beside it; no check noticed, and the
    BOM would have ordered the wrong part;
  - four files gave four different answers on re-opening a gate (set a switch, add a flag, "it re-opens", stop and
    ask);
  - `docs/01` named scripts that exist only in the first board's folder;
  - rule 1 told every agent to read all of this file (43,000 words) before any work; it read five sections and
    skipped the ones the index lists for its change;
  - the skill used steps that exist only in one vendor's apps (tap cards, threads, a browser side panel);
  - the rules lived in a file only one family of tools reads.
- **Rule now.**
  - A typed-in order code must be the part its value says: `engine/value_codes.py` runs with the passives at gate P,
    gate A and `part-numbers`. It fails a resistor or capacitor whose LCSC number is another value, another package
    or a lower voltage rating by the fab's own description, and two values on one code; a code it cannot look up is
    listed NOT CHECKED, never passed.
  - One re-open rule, in `pipeline/README.md` ("Re-opening a gate"): stop, tell the owner what changed, wait; the
    switch comes after their yes. Every refusal message says so.
  - `pcb.py <board> next` prints the one next action from the gate records (a command, or STOP with the line the
    owner types) and the sections of this file to read first, so nobody plans the process from the documents.
  - `AGENTS.md` holds the rules for any assistant and names the sections to read by stage; `CLAUDE.md` points at it.
    Vendor-specific how-to is in `skills/pcb-design/references/claude-app.md`.
- **A message that refuses must say what to do next.** "Refusing" with a switch name reads as an instruction to set
  the switch. Say STOP, who decides, and what to tell them.
- **Not done yet.** One run, one model, a 13-part board: it shows where the instructions were weak, not that a small
  model can design a large board. Repeat the cold start after each change to the instructions, and add one that
  starts a new small board from scope. The lessons themselves are still prose: each one turned into a check is one
  fewer to read.

## 73. A board every gate passed that an engineer would still send back (cs_probe, 2026-11-17)

**What happened.** cs_probe's final board passed DRC (0 errors, 0 unconnected), the power gate on 44 paths, the copper
style gate and an independent review. The owner opened it in KiCad and gave the feedback he gives engineers at work:
"electrically fine but there are stubs, double tracks, unnecessary changes in track direction", with nine pictures. A
first count over the whole board found 28 stubs, 1 overshoot, 303 doubled tracks and 42 needless bends; the tool as
finished fixed 10 stubs, 1 overshoot, 174 doubled tracks and 58 bends on 342 nets (the first count still took a
lead that starts on a pad's edge, and a joint between two overlapping track ends, for faults).

**Why no gate saw them.**
- KiCad's DRC calls a track end dangling only when it touches nothing. An end left inside a pad, on another track or
  in a pour of its own net is clean to it, so a track that runs on 3 mm past its pad is not reported.
- Nothing looked for two tracks doing one job. Each stage lays its own copper (pre-links at gate B, pin escapes,
  Freerouting, the A* finish) and each proves its own links: a pad the gate B link already reached got a second lead
  from the router, and a router track laid along a gate B lead was a second copy of it.
- The tidy tools ran at gate B on power nets. After routing only ground was tidied (`gnd_tidy.py`).
- The copper style gate checks angles and staircases per segment, not whether a run between two fixed points turns more
  often than it needs.

**Rules.**
- **A board is not finished when it is electrically right.** After routing, every net is checked as a graph (pads,
  vias and track ends as nodes, tracks as edges) for four faults: a free end (stub), a track past its pad's centre
  (overshoot), two paths between the same two points (loop), and a short run with more turns than the
  straight-then-45 route needs (bend). `engine/track_tidy.py` fixes them; `finish` fails while a stub, overshoot or
  loop is left in the routed copper (`track_tidy.py --check`).
- **Use the fab tool's own rule for "connected".** The first version of the tidy called a wide trunk ending between
  two vias a stub, because the trunk's end point was in neither via. KiCad joins a track to a via or pad whose centre
  lies anywhere inside the track's copper, and a track end to a pad it overlaps. The graph now splits tracks at those
  centres and uses the same rule.
- **Prove every removal on the board, not only on the graph.** Each net's changes are checked with KiCad's own
  connectivity (the open-link count may not rise); a net that fails is put back and done again one change at a time.
  A final count guards the whole run: on a rise, nothing is saved.
- **A power net keeps every via.** Two leads to two vias of an array are current sharing, not a doubled track; on a
  net with a pour or a track 0.4 mm or wider the tidy never takes a via or a via's only lead. The power gate then
  runs again on every path.
- **Approved copper changes only on the owner's word.** In the route stage and at `finish` the tidy runs with
  `--keep <gate B board>`: gate B copper is not touched. Most of cs_probe's faults were in gate B copper (pre-links
  and fan-out leads the router then duplicated), so the owner re-opened gate B for the tidy. `track_tidy.py --approved
  <gate B board> --ops` tidies the routed board and lists the approved items that changed; `engine/regate.py` carries
  that list onto the gate B board, whose own open-link count must not rise; gate B's checks and record are then run
  again on it (`pipeline/README.md`, "Tidying approved copper after routing").
- **Stubs are judged on the routed board, never at gate B.** At gate B a fan-out via with one lead is waiting for the
  router; the same via after routing is dead copper. A first try at tidying the gate B board alone called 200 fan-out
  leads stubs.
- **A track resting on a pad's edge or on another track is joined there.** A lead that starts on the rim of its pad,
  or an end that lies on another track's copper, is not a free end, and the short piece from the rim to the centre is
  not a second path. Taking them off left necks KiCad's `connection_width` test then failed at gate B.
- **Lines whose route is the design are left alone.** A bend re-laid on an RF line put a stair in it. Scripted RF,
  crystal and switch-node nets and the impedance lines and pairs are skipped; `board.py` `TRACK_TIDY_SKIP` adds more.
- **Compare board items by what they are, not with `==` or `id()`.** KiCad's python compares two tracks by geometry,
  so `list.remove(track)` took a different track with the same ends, and `id()` of the wrapper changes between two
  calls of `GetTracks()`. The tidy keeps one list of wrappers and removes by identity.
- **A re-run of an old gate can find an old fault.** Running gate B again for the tidy failed BENCH_OUT on track
  heating, in copper the tidy had not changed. The power gate read each track's current from the voltage a quarter
  in from each end; an 18.3 mm trunk shared its first 8 mm with a band on L1 through four vias and carried all 6.35 A
  alone after them, and as one piece the two halves averaged under the limit. The tidy had cut the track at the vias,
  and the pieces read +29.3 degC against 20. The gate now cuts every track at the net's vias and track ends before it
  reads it (`power_gate.cut_at_taps`), so the answer does not depend on how the copper is drawn. The trunk got an L8
  zone beside it (`power_links.py zone "<link>"` lays one link's zone on a board that is already routed): +11.4 degC.
  **A check that reads a value "along a track" must first cut the track wherever something joins it.**
- **Not done yet.** Bends are fixed only for runs up to 8 mm on one layer with no via; a detour round an obstacle that
  has since moved is left. Two fat tracks into one pad from one trunk are kept as current sharing even where one would
  do. A lead of approved copper that runs on inside its own pour stays (the gate B board's links count on it).
  Ground is still `gnd_tidy.py`'s.

## 74. A neck the router could not widen, and a gap nothing could close (cs_ptz, 2026-11-18)

**What happened.** cs_ptz's route left both TMC2209 charge-pump links (CPO_PAN, CPO_TILT) open. Freerouting had laid
each lead from the driver's CPO pin to its pump cap with a 0.095 mm piece beside the cap's CPI pad. The two nets are
30 V apart (`VSPACE_GROUPS`, the pump cap sits across them), so the exact check would not widen the piece to the
0.1 mm minimum. `route_fr` took the piece out for `route_finish`, which then had to join two lead ends 0.23 mm apart in
the same tight spot, and failed in every round.

**Rule.** When a neck cannot widen, take out the whole short wire it sits in (`route_fr.neck_wire`: this pass's tracks
of the net on that layer, end to end, out to a pad, a via, a branch or older copper; at most `NECK_WIRE_MM`, 3 mm by
default), so the finish lays the pair from pad to pad under the exact rules. A longer wire keeps everything but the
neck, as before. Both charge-pump links routed on the next run.

## 75. Gate S frozen three times: the scope grew after the cards (cs_satpower, 2026-11-08)

- **What happened.** cs_satpower (remote power for a Starlink Mini) was the first board taken through gate S from a
  blank scope. The owner tapped all five scope cards within a minute, each on Claude's pick, and gate S was frozen.
  Over the next four minutes he added external motor-driver control with outputs sized for it, then wheels on the
  case and a PTZ camera nearby, then "break out all of the ESPs available pins". Gate S was frozen three times
  (49887a15, 96b6d6f0, de269a7b) before he approved it. The changes were large: the 12 V outputs went from 3 A to
  10 A each, the input from 15 A to 30 A, the outer copper from 1 oz to 2 oz, and the outline from 100 x 70 to
  110 x 75 mm. At scope each one cost a few minutes. After gate A each would have cost a placement round.
- **Rule now.** At scope, the ask-or-lose-a-round items get a card each, not a default. Spare-pin breakouts were on
  that list (`skills/pcb-design` scope note); Claude wrote a default for them, and the owner raised them himself. End
  the card set with one open card, "anything else this board should power, drive or break out?", and freeze gate S
  only after it is answered. A gate S hash covers the scope file only: board.py keys such as `LAMINATE_TG` can change
  without a new hash.
- **While cards are pending,** write each open answer as `___` in the scope, so `scope-check` stops until the tap
  lands.
- **Engine.** `scope-check` read a block-diagram line inside a fenced block that ended in ":" as an open must-have.
  It now skips fenced blocks; a real blank in the text still fails.

## 76. Gate P: late parts renumbered a reviewed schematic, and a sheet full of blanks (cs_satpower, 2026-11-08)

- **What happened.** After the independent review the owner picked two changes the scope reserved for him: a fed stop
  loop that also gates STEP and DIR (four AND gates), and a higher cut-out return level. The 14 new parts took
  designators in netlist order and shifted about 70 others (U28 became U30, R73 onward, the GND test pads), all named
  in the review record, board.py notes and the bring-up firmware. Separately, the gate P sheet read `PART_NOTES`,
  `PART_TESTS` and `RAILS` by exact key, and board.py used grouped keys ("U1, Q1, Q2", "U15-U24"): the first draft had
  39 blank notes, 51 blank tests and 23 blank rails.
- **Rule now.** Parts added after the review take the next free numbers, so every reviewed designator stays: a
  `renumber_last(prefix, roles)` after the scope's `renumber()` calls in design.py (cs_satpower has it). A key of the
  three sheet tables may list or range parts or nets; the sheet expands it (a part's own key wins). Cost against the
  target, the owner's picks and known limits go in board.py `SHEET_ITEMS["P"]`, after the generated items. Build the
  sheet and count blanks before the owner sees it.
- **Schematic lessons.** A stop loop wired to GND reads "closed" when its wire shorts to ground: feed one pin (3V3
  through a Schottky and 1k, so a wire on it cannot reach the rail) and sense the other through a Schmitt buffer with
  a pull-down; then an open loop, a ground fault on either wire or a dead rail all read stop. The stop must hold every
  motion signal (STEP and DIR as well as EN). A low-battery reconnect below the battery's resting voltage cycles the
  load on and off: put it above rest (13.3 V for 12 V LiFePO4, so only a charging battery brings the loads back) and
  run the bench supply above it.
- **Datasheets.** Where the maker's site refuses an automated fetch or returns an empty file, LCSC's copy for the
  exact LCSC part (`wmsc.lcsc.com/ftps/wm/product/detail?productCode=C...`, its `pdfUrl`) is the part as ordered;
  check `%PDF-` and read the pinout and ratings from it.
- **Engine.** `toolpaths` defaulted to `kicad-cli.exe` and `python.exe` on Linux: off Windows it now uses
  `bin/kicad-cli` and `python3` under `KICAD_DIR` (`KICAD_DIR=/usr` in the cloud). `gate-p` refuses until gate S is
  approved, so a scope re-frozen mid-gate-P means the sheet can only be drafted in a scratch copy; the real `gate-p`
  after `approve-s` gave the same parts hash.

## 77. Gate P on a two-motor FOC controller: what the independent review caught (a two-motor controller board, 2026-11-08)

The first board taken through gates S and P with the new process (a 6-layer, two-motor FOC drive: two DRV8323 gate
drivers, 14 power FETs, a brake chopper, 7 cabled 5 V encoders). Gate P approved at the third build, after three
review rounds.
- **Stock picks the variant, not just the part.** JLC held 6 DRV8323RS (SPI) but 1837 DRV8323RH (the same die with
  resistor straps). Search the whole family, every suffix and package, before calling a part out of stock, and give
  the owner the trade (here: no SPI fault registers) at gate P.
- **The independent review earns its cost.** Round 1 (only the PDF, BOM and datasheets) found 5 majors the designer
  had missed: an e-stop that only dropped ENABLE (DRV8323 8.4.1.1: the gates follow the inputs for 50 us, then float),
  a JTAG reset pull-up (STM32 PB4) that half-enabled a gate driver, a mux threshold overlapping a buck's tolerance,
  a chopper reference taken from a rail that moves with the power source, and unidirectional TVS parts drawn with the
  bidirectional symbol. Run the review on every gate P, and re-run it on the fixed build.
- **A fix can be the bug: re-review the fix.** Redrawing the TVS parts with the Zener symbol put the cathode on GND in
  all three, because `design_lib.D()` takes the cathode first and the call passed GND first. As drawn they would have
  shorted VBUS, USB VBUS and the e-stop line. Round 2 caught it. For every diode, read pin 1 back from the netlist
  (`D1 pin 1 = VBUS`) before gate P.
- **Every protection reference comes from a rail that is the same in every power mode.** A comparator reference on +5V
  moved with USB versus buck power and could hold the chopper on at the top of the PSU trim. Take it from the LDO
  output, gate the driver on that rail, and use 0.1 % parts where the threshold sits between two hard limits (here the
  28.8 V PSU maximum and the 33.3 V TVS minimum).
- **Cable logic at 5 V needs its own level plan.** An AS5047P in 5 V mode needs VIH 3.5 V; check every MCU input that
  sees 5 V for FT against TT pins (STM32G4 PB14 is TT_a). Buffers at 5 V out, a 3.3 V LVC buffer in.
- **A safety input must not share a node with an MCU pin.** A pin left driving low clamps the e-stop FET gates: feed the
  MCU taps through a series resistor, and note any reset pull-up on those pins for the firmware.
- Engine: `gate-p` now creates `gateA/` before make_bom and stock_check write there (it stopped on a new board).

## 78. A gate P sheet with no room for the board's own calls (cs_hive, 2026-11-10)

- **What happened.** cs_hive was the first board run on the six-step gates from the start. Its gate P stage stopped
  at the BOM: `make_bom.py` writes into `gateA/`, which does not exist before gate A. Once that ran, the sheet listed
  every part, rail and strap, but nothing else. The calls the owner most needed to see had no item: four parts that
  differ from the approved scope (a two-way TVS, a buck for a HotRod buck-boost, a current-limited Qwiic switch, no
  USB over-voltage switch), and a cost about US$90-100 a board at 5 off against the scope's US$45-60. They sat only in
  the design notes, which an owner answering by number may never open.
- **Rule now.** `make_bom.py` makes its folder. `board.py` takes `SHEET_ITEMS = {"P": [...]}`: each string becomes a
  numbered item after the parts, rails and straps of that gate's sheet. At gate P, give it at least:
  - every change from the approved scope, with why;
  - the cost per board against the scope's budget at both quantities, with the levers and a recommendation;
  - the test code results;
  - datasheets behind a login, and what was taken from elsewhere instead.


## 79. A 0.35 mm pitch chip that the house signal via cannot fan out (cs_hive, 2026-11-18)

- **What happened.** cs_hive's floorplan check (`FANOUT_AT_PLACEMENT`) found 21 of the SG2002's pins (0.35 mm pitch
  QFN) with no way out. At the house 0.35 / 0.2 mm signal via (section 22) the fan-out keeps 0.5 mm between holes, so
  vias sit 0.7 mm apart, two pitches each, and two staggered rows still leave pins with no site. Same chip on cs_cam:
  it escaped those pins on top-layer lanes, and its route left 51 links to hand-finish.
- **The first answer was wrong: the fan-out ignored the hole rule.** A trial on a scratch copy said 0.3 / 0.2 mm vias
  left only 2 pins, so the owner picked them (and approved their 0.05 mm ring, JLC's minimum, under its preferred
  0.075 mm). A KiCad DRC of the floorplan board then showed 34 `hole_clearance` errors: `fanout_ic` kept the class
  copper clearance (0.13 mm) from the via's pad but not JLC's 0.2 mm from its hole to other copper. At 0.35 / 0.2 the
  first implies the second (0.205 mm); at 0.3 / 0.2 it does not (0.18 mm). With the hole rule kept, a 0.3 / 0.2 via
  needs the room of a 0.35 / 0.2 one: 21 pins again. Only the hole size helps. Measured with the fix: 0.35 / 0.2 and
  0.3 / 0.2 leave 21; 0.25 / 0.15 leaves 11 to 13 (its 0.05 mm ring needs 0.15 mm of copper clearance to keep the
  hole rule); **0.3 / 0.15 leaves 0** (ring 0.075 mm, JLC's preferred, in its 0.15 mm hole tier: about A$26 more an
  order, section 22's table).
- **Rule now.** `fanout_ic` keeps the larger of the class clearance and the hole clearance less the ring
  (`Planner.vclr`), from pads, stubs, lanes and other vias. Any chip under 0.4 mm pitch: run the escape check at the
  floorplan (it runs there by default), and when pins have no way out, put the via size to the owner on a card with
  these counts per option before check F, measured with every fab rule on (run a KiCad DRC of the trial board, not
  only the planner). Each option below 0.35 / 0.2 needs his words in `FINE_VIA_APPROVED`. Never answer it with
  `FANOUT_REFS_SKIP`: that hides the pins until routing, where they cost the most. Better still, ask the via tier at
  scope for any such chip.
- **A ring under 0.075 mm is the owner's call, and only for signal vias.** JLC: "Via diameter should be 0.1mm (0.15mm
  preferred) larger than Via hole size". The `.kicad_dru` keeps 0.075 mm for every via; with `FINE_VIA_APPROVED` and a
  signal via whose ring is smaller, `gen_pcb.signal_ring_rule` lets that ring through for vias outside the classes that
  keep their own via (Power, SwitchNode, HighCurrent, `POWER_CLASSES`). Checked on a two-via KiCad board: the signal
  via passes at 0.05 mm, the Power one is flagged.
- **Ask it before gate P, not after.** Gate P freezes the `.kicad_pro` net classes, and each class carries the signal
  via, so each via pick after gate P re-opened it: cs_hive took three cards and two approval lines for changes that
  touched no part or pin. The paged schematic also draws each decap at its placement anchor (`gen_sch_pages` reads
  `placement.ANCHOR`), so floorplan anchor changes re-split cs_hive's SG2002 pages and renamed five page-local nets:
  settle the IC anchors before gate P, or expect the gate P hash to move with them.
- **What else the fan-out needed, without an exception.** The SoC's own rails (net class `Rail_SG`) were fanned as
  signals, because only the Power class counts as a supply: listed in `POWER_NETS_EXTRA` (as cs_cam does), a supply pin
  with a decap anchored within 2 mm (`supply_near`) links to its cap instead of taking a via. The USB pair: at 0.35 mm
  pitch with its 0.15 mm clearance, a row-1 via's lead never clears the partner's row-0 via, so the pair takes no vias
  (`FANOUT_SKIP_NETS`) and leaves on its top-layer lane, which the escape check still judges.
- **A vendor courtyard round the body, not the pads.** The same DRC found the A7670 4G module (LCSC's EasyEDA footprint)
  with its courtyard on its 24 mm body while its edge pads run 1 mm past it, so the placer put four not-fitted parts
  on its pads and the courtyard check passed. A vendor footprint's courtyard is rebuilt round its pads plus 0.25 mm
  (cs_hive `build_footprints._courtyard_round_pads`); check every EasyEDA copy for it.

## 80. An order-code swap the rules allow, refused by CI's gate A rerun (playbook demo5v, 2026-11-19)

- **What happened.** On order day the demo board's green LED (C72043) had no stock at JLC, so `design.py` took the same
  Everlight LED on another reel (C2986059) and the `part-numbers` stage wrote it: same footprint and pins, so no gate
  re-opens (the owner's card 2026-10-19 "At fab time"), and the route and finish checks already treat such a code as
  taken. CI's `demo-gate-a` job then rebuilt gate A from `design.py` and refused: its placement diff and the freeze
  step compared the new codes with the approved copy's old ones as if the placement had changed.
- **Rule now.** One exception, applied the same way at every stage that compares with an approved copy. Against an
  APPROVED gate A copy, `placement_diff.py` and `approvals.py freeze` count a Value, LCSC or MPN field as unchanged when
  it is exactly what `design.py` names for that part now; the approved frozen copy is kept and its hash still holds.
  A field that is not what `design.py` names, a move, a turn, a footprint, a pad net or a rule change still refuses.
  Before approval every field change stays a difference, so the reviewer sees it.
- **Check it.** After any `part-numbers` run on the demo board, `python pipeline/pcb.py pipeline/examples/demo5v
  gate-a --rerun` must end "frozen copy kept" with the approved hash, as CI runs it.

## 81. Gate A stopped on net names that only moved to a new schematic page (playbook demo5v rev B, 2026-11-20)

- **What happened.** Gate P was approved with an empty `placement.ANCHOR`. At gate A the decoupling anchors went in,
  and `gen_sch_pages.py` draws each anchored cap beside its supply pin (it reads `placement.ANCHOR`). The MCU page grew
  past A3 and split into `mcu_1` and `mcu_2`, so 11 local nets became `/mcu_1/...` and `/mcu/BOOT0` became the global
  `BOOT0`. The gate P match listed 24 differences, yet all 91 nets kept exactly their pins and classes.
- **Rule now.** The gate P match (`gates_spfr.match_parts`) pairs a removed and an added net when both have the same
  pins, the same class and the same name after the sheet path; that is a re-paged net, not a change (the owner's pick
  2026-11-20). A pin, class or base-name change still stops gate A. On an SPFABR board, expect the schematic drawing
  (and its PDF) to change at gate A as the anchors arrive; the gate A package carries the new PDF.
- **Also met.** KiCad's stock DPAK (`TO-252-2`) has 90 % tab paste in four windows; the 50-80 % exposed-pad rule is
  for bottom-terminated parts, so the owner accepted Q1.2 in `IPC_ACCEPT["paste"]`. JLC's KT-0603 yellow LED
  (C2287) numbers its anode 1, like the red one: it needs the PADMAP swap, or the pad-number fit turns it backwards.

## 82. Gate B on a small linear supply: router variance, an empty paths list and a bare transistor tab (playbook demo5v rev B, 2026-11-21)

- **What happened.** Seven power opens fell to one over a day of runs, and the last one moved: each run's Freerouting
  winner joined a different pair of +3V3 groups (the MCU's three supply pins, the trip latch, the test pad), so a fix
  for one run's open left another open in the next. Separately, the gate B record failed with "0 paths ok" once every
  copper check passed: the board's `scripts/power_paths.py` still held only the template's commented example. And the
  DPAK pass transistor's tab had only its own pad and a 0.5 mm track, although gate P said a DPAK manages 1.0 to 1.5 W
  "and the layout decides which".
- **Rule now.** When a rail's joins move between runs, stop chasing them: lay a fixed spine with `placement.PRE_LINKS`
  (here one L3 run under the QFP's body, through vias by each supply pin's cap, to fixed copper only: pads and the
  board's own pre-vias, never a router trunk). Put a vertex where another pre-link tees in (Freerouting joins wires
  at their ends only). Fill `power_paths.py` from the scope's rail table before the first gate B run (peak amps, each
  rail's drop split between its legs). Give a hot tab heat copper with `placement.HEAT_COPPER`
  (engine `heat_copper.py`, both gate B recipes): zones on the outer layers and a checked via ring just off the pad,
  never one rectangle over neighbours: the first try boxed in a feedback resistor's pad and, reaching under the next
  parts, left their via escapes and one signal open in the trial route.
- **Also met.** On KiCad 10 the destair step crashed when the wrapper of a track it had removed was garbage-collected
  (every later SWIG call returned a bare `SwigPyObject`): `destair.py` now keeps removed tracks in a module list and
  restores ends from saved points. A pre-link via 0.53 mm from a pad corner let the L1 GND pour run a 0.01 mm sliver
  between them (a connection-width warning): 0.39 mm, under two pour clearances, keeps the pour out.

## 83. Gate B copper the owner called messy: width steps, loops and doubled cap links (playbook demo5v rev B, 2026-11-21)

- **What happened.** Gate B passed every check, and the owner still sent back five screenshots: "big to small to big
  is messy" (a 0.5 mm VBUS run necked to 0.3 mm past a GND pad), a pass-transistor source track jogging round the gate
  resistor, +3V3 runs looping between the LDO, its caps and the MCU corner, and the analogue supply pin with two links
  side by side to the same caps. The doubled links were a pipeline bug: `decap_links.track_joined` compared a net object
  with a net code, so it never saw a pre-link and every pre-linked cap got a second link beside it.
- **Rule now.** The checks measure resistance and clearance, not neatness, so look at each rail's copper at gate B as
  the owner will. Where the router wanders, lay the run as fixed copper in `placement.PRE_LINKS`: one width from end to
  end, straight runs with 45 degree corners, a vertex at every tee. Design it against the real pad outlines (rotated
  pads: read each pad's bounding box from the board, not its unrotated size) with 0.22 mm to other nets, and keep clear
  of gate A's fan-out vias: a 0.25 mm link that pushed a fan-out via aside left that signal open in the trial route,
  where 0.21 mm let the via stay. Once a run is fixed, the router no longer makes the joins it used to make nearby:
  fix those as well (here VBUS on to the read-back divider, and the loop op-amp's supply to its cap), or gate B stops on
  new power opens.
- **Also met.** With the old joins blocked, the router took the 0.6 A rail from the bead to the sense resistor 105 mm
  round the board, and the power gate failed it as an open (its solve crops the board round the path's two ends, so a
  join that leaves the crop does not count). A rail's main path gets a fixed trunk of its own: here one L4 run with a via
  at each end, entering the sense resistor's pad from the side its Kelvin taps leave free.
  Fixed copper can also box in signal pins: an L1 run down the side of an op-amp's pad row (its supply pin to its cap)
  left one of the next pins open in the trial route, so that join went to L3 with a via at each end. Run the trial
  route after every tidy, before the package goes to the owner.

## 84. Closing the last opens without the owner, and a fan-out stub drawn from a pad's corner (playbook demo5v rev B, 2026-11-22)

- **What happened.** The route stage left two opens (a USB-C CC line and a comparator reference). The owner asked the
  thread to route them rather than finish them in KiCad. A grid A* over the routed board (every other net's pads,
  tracks and vias grown by clearance plus half the new track's width; vias blocked on every copper layer) found a path
  for each with one or two vias; each new item was checked with `power_patch.exact_violations` before it was added, the
  router stubs that ended in the gap were deleted, and `capture` kept the result as hand routes. The finish gates then
  failed seven router runs (off-45 jogs, small staircases, a USB line necked to 0.15 mm beside a via): each was redrawn
  the same way and captured. One fail was left in the approved gate B copper: two GND via stubs at the USB-C socket
  ran from the pad's corner at 51 and 82 degrees.
- **Cause.** `fanout2.first_spot` tries a ray from the pad's centre towards the ground mass at any angle and drew the
  stub from the pad-edge point nearest the via, so a corner via got a stub at whatever angle the ray had. Gate B's
  copper-style check covers the rails, not these stubs, so it passed; finish's every-track check caught it.
- **Rule now.** A fan-out stub is H, V or 45 degrees (`stub_from`), and a spot with no such stub is skipped. Fix router
  leftovers by redrawing them as hand routes and capturing them, never by editing the generated copper without a
  capture. Refill the zones (`kicad-cli pcb drc --refill-zones --save-board`) after adding copper, or finish's DRC
  counts the stale pour against the new tracks. Capture before the tidy, or only after a fresh route: `capture`
  compares the board with the route's snapshot, so a capture after `tidy` also keeps the tidy's own edits as hand
  routes. Here three of them (short pieces of a signal's reshaped jog) came back as islands on the next route and left
  three opens, until they were taken out of `hand_routes.json`.

## 85. A wrong schematic passes every gate: trace sheets and the datasheet's typical application (playbook, 2026-11-26)

- **What happened.** A review of the whole process (2026-11-26) found its weakest point: every gate after P checks the
  board against the schematic, so a schematic that is wrong but consistent (a supply pin on the wrong rail, TX to TX,
  a pull-up missing, a regulator wired unlike its datasheet) passes ERC, the netlist check, DRC and every finish gate.
  The one independent review reads a PDF and can miss the same thing. The owner's own habit at work is two paper
  checks: trace each kind of net on a print with a highlighter (each rail, ground, I2C, SPI, the programming header),
  and clip the datasheet's "typical application" figure beside each major IC.
- **Cause.** Nothing in the pipeline showed the owner where a net goes. The schematic PDF shows every net at once in
  one colour, and a net that leaves a page continues under a label somewhere else; the gate P sheet listed parts,
  rails and classes as text. Datasheets were read for pins and ratings, not compared as circuits.
- **Rule now.** `pcb.py <board> trace` (gate-p runs it) writes `trace/TRACE_SHEETS.html`: the schematic pages with one
  group lit at a time (each rail in the order power flows, ground, USB, I2C, SPI, UART, the programming header, reset
  and boot pins, the remaining signals page by page, the pins left open), the list of every pin each group reaches,
  and what a machine can see is odd (a supply pin on no rail, a rail with loads and no capacitor, two pull-ups on an
  I2C line, a net with one pin). Each group is a numbered item on the gate P sheet. For each micro, radio and power
  IC, `scripts/typical.py` holds what the datasheet shows on every pin, with the page, and the same page puts the
  datasheet figure beside the board's circuit with a row a pin: as the datasheet, differs with the recorded reason,
  or look at. Write `typical.py` from the datasheet of the exact order code while the schematic is drawn, never from
  memory of the part; a difference with no reason is left for the owner, not explained away.
- **Also met.** The first run, on a board already approved through gate R, found one difference nobody had recorded:
  the microcontroller's analogue supply had 100 nF and 1 uF where the datasheet's supply figure shows 10 nF and 1 uF.
  Two others it showed were already on the gate P sheet (a ceramic where the regulator's datasheet names a tantalum,
  a smaller input capacitor than the boost converter's figure because of the USB plug-in limit). Datasheet figures
  are the vendors' drawings: the tool clips them on the owner's machine into `trace/figs/` (git-ignored) and the
  repository keeps only the document, the page and the address. A wire gets its net from KiCad's own netlist through
  the pins it touches, and the tool stops if one wire group reaches two nets: a sheet that lights the wrong wire is
  worse than no sheet.

## 86. A name in two PDFs, a machine path in a review zip, and a scope with no hazards line (playbook, 2026-11-27)

- **What happened.** An independent review of the repository before it went public found the owner's first name in two
  committed fab PDFs (a part's description carried it before the source was changed to "the owner") and a home folder
  path 55 times inside the demo board's gate R review zip. `tools/privacy_check.py` passed both: it skipped PDF, zip and
  STEP files as unreadable. The same review found the disclaimer and AGENTS.md rule 10 (professional review for risky
  boards) in the README only: the scope template, `scope-check` and the skill never asked.
- **Cause.** A KiCad PDF carries every field of every part, compressed, written as `\\u0028`-escaped strings: a fix to the
  source does not reach a PDF until it is exported again. The zip's paths came from easyeda2kicad, which points each
  footprint's 3D model at its own temporary output folder; `jlc_cpl.py fetch` kept that line in its cache, and gate R
  zipped the whole `<name>.3dshapes/` folder, cache included. The same zip left out the schematic's pages, so the review
  copy of a paged schematic opened with empty sheets.
- **Rule now.** The privacy check opens zips (members and their names, nested zips) and PDFs (the inflated streams, the
  dictionaries, with escapes undone) and reads STEP as text; a zip it cannot read is a finding. On main, CI fails when the
  `PRIVACY_BLOCKLIST` secret holds no pattern. A generated file that fails is regenerated from its source, never patched.
  `jlc_cpl.py fetch` drops the `(model ...)` block it caches; gate R's zip and `review_pack.py` leave out the EasyEDA cache
  and `<name>.kicad_prl`, and gate R's zip carries every page in `sch_pages.json`. Must-have 10 of the scope has a hazards
  line and a professional review line; `scope-check` holds the schematic until they are answered, and while a named
  hazard (mains, lithium cells, over about 50 V, a vehicle or boat, safety or medical, for sale) says "not needed".
- **Also met.** The history check still skips old PDFs and zips: their blobs stay in git history after the files are
  fixed. Rewriting history is the owner's call; the fixed files are what a clone shows.

## 87. A board begun elsewhere: the first two commands wrote over it (playbook, 2026-12-02)

- **What happened.** A friend of the owner asked to put a board about half done in KiCad through the process. The check
  used a stand-in drawn by hand in KiCad (a 94-part, 2-layer USB hub with its own libraries, arc tracks and pours, the
  copper of half its nets removed). `new_board.py` run on its folder overwrote its README and both library tables, so
  its own symbols and footprints no longer resolved. `gate-p` then wrote a 2-part generated schematic over its
  23,000-line one and changed its `.kicad_pro`, with no warning; `gate-a` refuses only a board that already has tracks.
- **Cause.** The stages own `<name>.kicad_sch` and `<name>.kicad_pcb` and write them from `design.py` and
  `placement.py`; `new_board.py` guarded only against an existing `board.py`. Two smaller faults showed on the way: the
  stock gate spent about a minute of empty retries on every BOM line with no LCSC number (31 lines, about 30 minutes),
  and `gen_pcb.py`'s placement report crashed on a logo footprint with no pads.
- **Rule now.** `new_board.py` refuses a folder that holds a KiCad (or EAGLE / KiCad 5) design or any file it would
  write: start in an empty folder and keep the old project beside it as the reference (`pipeline/README.md`, "A board
  begun elsewhere"). The stock gate fails a line with no LCSC number at once, without a lookup. A footprint with no pads
  is left out of the placement report.
- **Also met.** With a throwaway import script the circuit and placement carried exactly (45 of 45 nets pin for pin,
  278 of 278 pads in place, the shaped outline through `placement.outline()`); the copper did not: `hand_routes.json`
  holds no arcs or pours, and gate B lays its own power copper before hand routes come back. The gates also listed what
  the old project's settings had hidden (45 courtyard overlaps, 0.6 mm silk text, 0.15 mm tracks).

## 88. Importing a board begun elsewhere: scope first, a copy only, a review before anything is carried (playbook, 2026-12-02)

- **What happened.** After section 87 the owner asked for an import step, in this order: talk through the scope as for
  any board, then take the person's file and look at it, then recommend which gate it enters (a wrong schematic may mean
  drawing it again). The person uploads a copy and keeps their own saved project, in case the tools break it.
- **Rule now.** `new_board.py <dir> --begun-elsewhere`, gate S as usual, then `pcb.py <board> import <copy>`: a review
  only (`import/IMPORT_REVIEW.md`). It copies the upload into `import/source/`, never writes to the folder given (hashed
  before and after) and never opens their files in place. The owner then picks a level on a tap card and
  `import-apply <level>` writes the sources: `redraw` (nothing), `circuit` (`design.py`, their references kept),
  `placement` (plus `placement.py`, their outline and drawings), `copper` (plus their tracks, vias and zones laid locked
  at gate B). Every gate after it still runs and still needs the owner's words; the import only decides what the gates
  start from. `pipeline/README.md`, "A board begun elsewhere".
- **The review recommends, the owner decides.** The level is the highest one nothing blocks: parts with no reference
  number block everything; schematic and board apart block the placement; a placement the house rules refuse on more
  than a fifth of the parts, or copper that fails them on more than a quarter of its items, blocks the copper. The sheet
  lists what each later gate will stop on (order codes, courtyards, silk, track widths), found by running the house
  rules (`engine/house_rules.py`, the same ones `gen_pcb.py` writes) on their board as it came.
- **What the check proves.** Gate P compares the regenerated netlist with theirs pin for pin, gate A the pads with
  theirs, and both go on the review sheet as items. Tested on the playbook's own example (151 parts, 72 nets, 4 layers,
  411 pads, 840 tracks, 499 vias, 7 zones carried) and on a hand-drawn 94-part 2-layer board through gate P.
- **Traps met.** (a) A footprint may hold several pads with one number: match a pad by number and position, or parts
  are reported as moved. (b) KiCad's board-edge box includes the line width: measure the outline on the line centres or
  a 70 mm board becomes 70.1. (c) In `pcbnew`, after `BOARD.Remove()` or a zone fill the track and zone lists can come
  back as bare pointers: count before, or reload the board. (d) An empty `.pretty` folder needs
  `PCB_IO_MGR.FindPlugin(PCB_IO_MGR.KICAD_SEXP)` to save a footprint into. (e) A footprint exported from their board
  keeps their extra fields; strip them, or the gate A lock sees a difference. (f) Their net names differ between
  schematic and board on a paged design: compare how the pins group, not the names.
- **Not carried.** Their design rules (the house rules replace them; their net classes are kept) and copper on a net whose part moved since their placement (listed in `gateB/import_copper.json`).
  A project that is not KiCad 6 or later must be opened and saved in KiCad 10 by its owner first.

## 89. Bench results lived in chat and scattered logs: one hardware test report per board (playbook, 2026-12-03)

- **What happened.** Three boards had been on the bench (mother_hat rev A and rev B, NAV54 rev D). Their results sat in
  a bring-up log in one repository, a worked example in `docs/10`, a shared folder and chat messages; rev A's README
  still said "not built" weeks after its +5V short. `arrival score` printed its table and kept
  nothing. Nobody could answer "what has been tested on this board, when, and did it pass" from the repository alone,
  and the other dozen boards had no page saying they had not been built.
- **Rule now** (the owner's, 2026-12-03). Every repository that holds boards keeps a `Hardware Test Reports` folder at
  its root: one report per board revision, with every hardware test, its date, the unit, its result and the file that
  holds the details, the faults still without a fix, what is left to test and the test code ready to run. The source
  is the board's `HW_TESTS.json`; the report is generated (`engine/hw_tests.py`) and never edited. `new_board.py`,
  `fab` and `arrival` write it, so every board has one from its first day; `arrival score` keeps each scored sheet in
  `arrival/scores/` and records it; everything else goes in with `pcb.py <board> test-report add` as it happens,
  `--log` for the test code's output (its PASS, FAIL and WARN lines are counted) and `--resolution` when a FAIL is fixed.
  A FAIL never leaves the record; it gains the fix.
- **How to apply.** Record a test the day it runs, in the board's own thread, with the unit (`board 1`) and the record
  file, not only in the chat. A board from before the pipeline gets a `HW_TESTS.json` by hand. On the main branch,
  `hw_tests.py repo <repo> --branches` writes every report and the index, including boards still on their own branches;
  per-board runs leave the index alone so two board branches never clash on it. The folder name has spaces because the
  owner named it so: quote it in a shell.

## 90. The scope said 0.3 mm vias, the copper had 0.2 mm, and the quote showed it on order day (playbook demo5v rev B, 2026-11-27)

What happened. The demo board had passed every gate and had a fab package. On order day the owner opened the fab's
quote: 5 boards, 4 layers, 70 x 45 mm. With the via option the board needed (0.2 mm holes) it read about A$75; with
0.3 mm holes, A$19.68. The small-hole option also forces the 4-wire test and a dearer laminate. The scope sheet had said
"Signal via tier: 0.3 / 0.45 mm (no extra cost)" from the start. Nothing compared that line with the board: `board.py`
set no via, so the engine's default (0.35 / 0.2 mm) was used, and the gate sheets stated the default without the
scope beside it. An independent pre-order review found the scope line the same afternoon, and also that the silk
labels the scope lists (output polarity, the rating, pin names) had never been drawn.

What the rework cost. The owner's words re-opened gates A, B and R. One line in `board.py`, `VIA_MIN_HOLE = 0.3`, and
every step that makes a via sized it again (`engine/vias.py` `fit()`). The approved placement was held with
`pin_placed` (`pipeline/README.md`, "Re-opening a gate"), and no part moved: the fan-out rows went from 0.6 to 0.65 mm
apart and fitted round the parts as they stood. The worked example in `pipeline/README.md` has the times.

Rules.

- **The via tier is a cost question: ask it at scope, and write the answer as "Signal via tier: hole / pad mm".** Gate A
  runs `engine/via_tier.py`, which stops when the board's signal via is smaller than the scope's.
- **Set `VIA_MIN_HOLE` in `board.py` when the tier is the fab's free one.** It raises every via the pipeline makes and
  the rules file's smallest via hole, so DRC fails a smaller one at every later gate.
- **Staggered fan-out rows follow the hole size.** Two neighbouring pins' vias sit one pitch apart sideways and one row
  step apart; their holes need the fab's hole-to-hole distance (`fanout_ic.row_step`).
- **Via size is approved at gate A, not gate P** (the owner's pick): the gate P comparison leaves a class's via pad and
  hole out, and gate A's sheet states them.
- **Labels the scope lists go in `placement.py` `SILK_LABELS`.** `gen_pcb.pin_labels` finds each a clear spot (on the
  part's own side just outside its courtyard, on the other side of a through-hole part beside the pad) and gate A
  fails when a label that is not optional has none. Pin names of through-hole connectors fit on the bottom of a
  one-sided board. A dense board has no room for test pad names: decide at the floorplan whether they get a lane.
- **Read the quote before the last gate, not after it.** The fab's price page is the only place some costs show. Put
  the board's size, layers and smallest hole into the quote form at check F.
- **The quote form's defaults are not the board's.** This one opened on leaded HASL; the board wants lead-free.

What the larger via did to the routing (the same day). Three things the gates did not stop:

- **A fan-out via can give way to a pre-link, and gate B only logs it.** U5 pin 10's 0.45 mm via no longer cleared the
  fixed +3V3A run beside it by 0.02 mm, so the pin was left with no via and the trial route's "2 open" was that pin
  every time. Read the gate B log for "gives way" before the owner reviews, and lay that pin's escape as a hand route
  (`hand_routes.json`, applied before Freerouting): here a via under the chip's body and a run on L3.
- **Hand routes from the old copper are stale after a re-open.** The 43 captured links of the 0.2 mm board gave the
  first trial 17 DRC errors, one of them a short. After a gate A or B re-open, delete `hand_routes.json` and capture
  again from the new board.
- **`gnd_repair` pours the inner GND fill and the stitching grid only when no link is open.** The last link was closed
  by script after the route stage, so the first frozen gate R copy had neither: 223 vias where the old board had 564,
  and L3 at 9 % copper against L2's 93 %. The review sheet's via count and copper balance lines showed it. After
  closing links by hand run `pcb.py <board> run --kicad gnd_repair`, then `tidy` and `finish`; the finish stage now
  fails a board whose `INNER_GND_FILL` layer has no fill.

- **Read the DRC warnings before gate R, not only the errors.** A script-laid link kept in `hand_routes.json` joined
  the router's track of one run; the next run's router joined at the link's via instead, and 0.36 mm of the link was
  left as a dead end. DRC called it a `track_dangling` warning, the track tidy check did not see it (the link is
  locked), and it reached the owner's gate R approval. The fab README now lists the warnings by type.

Also: the gate A hash is not the same between two runs on the same inputs (the fan-out groups get new ids each run), so
never run `gate-a` again between the freeze and the owner's approval. And a route run is not repeatable: each of three
runs on the same gate B copper left a different link open. Capture what closes a run before running again.

## 91. "It does not do compact boards well": half rules, half tooling (playbook, 2026-12-09)

A reviewer of the public repository said the pipeline does not make very compact boards. The first answer was "that is
the manufacturing rules". A throwaway smartwatch board (QFN-52 at 0.4 mm, 52 parts of 0201 size, 89 parts) put through
the placement and a trial route showed that answer was half right. What was found, and what changed:

- **A rule can be tighter than the fab without anyone having chosen it.** The rules file held one 0.5 mm hole-to-hole
  rule. JLC's 0.45 mm is for pad holes; for via holes it asks 0.2 mm, and section 22 already said so. New boards get a
  second rule, via to via 0.25 mm, after the general one (the last matching rule wins in KiCad's DRC). When a limit
  costs room, check which of the fab's figures it came from.
- **The placer gave up with the board mostly empty.** A part with no free spot within its reach was reported as not
  placed although courtyards covered 36 % of the board. The house profile now gives it the nearest free spot anywhere
  and lists it, then slides small parts toward their anchors. The smallest board that placed went from 34 to 32 mm.
- **0201 parts were passed over by the stock lookup without a word.** The package list stopped at 0402, so a board of
  0201 parts printed "0 missing". The lookup now knows 0201 and names anything it cannot size.
- **The small parts were not the problem.** 52 parts of 0201 size were 5 % of the board; two FPC connectors were 15 %.
- **Density is the owner's decision, with its price stated.** `DENSITY = "compact"` tightens vias, gaps and packing; it
  needs the owner's words in `COMPACT_APPROVED` and in the scope, after the warning list in `docs/12-compact-boards.md`
  (dearer fab and assembly, no hand assembly, hard rework). A board with no `DENSITY` key keeps its approved rules
  byte for byte.
- **Not solved:** through vias block both sides, so a two-sided compact board runs out of fan-out spots. That needs
  HDI or vias in pads, which the pipeline does not do yet.

## 92. One chip on the smallest board: plan the pin escape before the parts (playbook, 2026-12-10)

A second compact fixture: an nRF54L15 QFN48 with its reference parts, a 6-bump regulator, a U.FL socket, 32 edge pads
of 1 x 1 mm and SWD on a break-off tab. The parts fit on 10 x 10 mm. The copper did not, and two faults in the compact
profile showed on the way. Numbers and the full list are in `docs/12-compact-boards.md`, "The second test".

- **The escape sets the size.** Between a 0.4 mm pitch pin row and a ring of pads the board needs 0.45 mm for a via
  row and 0.2 mm per lane of sideways track. Count the lanes first; they gave 11 mm where the parts alone gave 10.
- **Freerouting does not fan a chip out to a pad ring.** Alone it left 43 of about 80 links open at every size tried.
  With the escapes computed in `placement.py` and laid as `PRE_LINKS`, 23 were left, with the rule check clean.
- **The router was not on the compact rules.** `route_fr` wrote the house 0.127 mm track and 0.13 mm gap into every
  Default-class rule, whatever the profile. Check the router's rule file (`route/*.dsn`), not only the board's rules,
  when a tighter profile routes no better.
- **A via's ring changes its clearance.** With a 0.05 mm ring and a 0.2 mm hole-to-copper rule, a via needs 0.15 mm to
  other copper. The router set them at 0.10 mm and the check failed 32 of them. The rule file now carries the wider
  gap for vias only.
- **Through vias and bottom parts want the same spots.** Unsolved here: the last 23 links need the via positions and
  the bottom-face parts planned together by hand, or vias in pads, or HDI.

## 93. The router ignored the scripted fan-out by 0.01 mm (playbook, 2026-12-10)

The second go at the nRF54L15 fixture (lesson 92), after the owner asked why the pins were not fanned out through vias
first. On 6 layers at 11.1 x 11.1 mm, with a ring of through vias scripted outside the pin ends, every link closed and
the rule check had no errors. Numbers are in `docs/12-compact-boards.md`, "The second go".

- **Scripted copper must clear the router's rule, not only the board's.** Freerouting calls fixed copper closer than
  its own clearance a violation that was there before it started, and will not connect to it: the link stays open with
  no message. Its rule is the board's gap plus a margin (`route_fr.POLY_MARGIN`, 0.02 mm) for tracks, and the via gap
  from `route_fr.via_copper_gap` for vias. Lanes at the board's 0.10 mm and vias at 0.15 mm left about 20 links open;
  lanes at 0.12 mm and vias 0.21 mm from the pin ends left none. When scripted vias stay unconnected, compare
  `PRE_LINKS` spacing with the rule in `route/*.dsn` first.
- **Fan out through vias before anything else is routed.** A via beside every pin that leaves the top layer, laid as
  `PRE_VIAS` with its stub, gives the router a board it can finish. Left to itself it spends the ring round the chip
  on the first few nets.
- **The via ring did the work, not the layers.** The two inner signal layers ended nearly empty: one carried the
  supply ring, the other one track. Count on the ring and the lanes when sizing a board, and add layers for supply
  and for crossings, not as a way to shrink it.
- **Power-class vias are larger.** The rules file gives the Power class a 0.075 mm ring, so its via is 0.3 / 0.15 mm.
  A decoupling-only net (a regulator's capacitor pin) in the Power class takes a via spot the size of two. Keep the
  class to nets that carry supply current.
- **Three tool faults showed.** The router's via gap was computed from the through-hole pad figure (0.3 mm) instead of
  the via figure (0.2 mm), which made it 0.26 mm and closed the ring. The scripted-copper check held two vias to the
  general hole-to-hole figure where the rules file allows the via-to-via one. A corner radius smaller than the pour's
  inset made the pour outline cross itself, one stray zone per corner. All three are fixed.


## 94. Writing the firmware the day the boards came: three promises the papers made that nothing could keep (playbook demo5v rev B, 2026-12-11)

- **What happened.** demo5v's firmware was written once the boards had passed their arrival check, against the
  approved gate P sheet and scope. Three things on paper could not be built as written:
  1. Gate P item 59 says a press of the OFF button "also tells the firmware to clear a 'tripped' light". The button
     pulls CLRn straight to ground, and the microcontroller cannot read CLRn (U8's own test note says so). With the
     output already off, a press changes nothing the firmware can see.
  2. The scope caps the USB port's load by output power: "1.5 W (5.0 V at 300 mA, or 500 mA up to 3.0 V)". A linear
     output draws its current from the rail above it whatever its own voltage, so 500 mA at 3 V draws as much from
     the port as 500 mA at 5 V, about 0.7 A: more than an old port gives. The firmware caps the current instead.
  3. Gate P item 60 rests on the watchdog being "switched on in its option bytes", which is a write to the chip that
     no stage owned. The first flash leaves the option bytes as they left the factory.

  Two traps on the way, for the STM32F0 with TinyUSB: the USB block's clock and the clock recovery (CRS) are the
  application's job (the driver's header lists them; the first build forgot the clock), and a `NOLOAD` `.bss` placed
  after a `> RAM AT > FLASH` `.data` gets a load address in flash, on top of a CRC word placed after it.
- **Rule now.** At gate P, every item that says "the firmware does X" names the signal the firmware reads for it and
  the pin; the schematic reviewer checks that pin in `design.py`. A cap that protects a source is written as the
  current drawn from that source, not as output power. A chip setting a gate relies on (option bytes, fuses, a
  bootloader lock) goes on the revision's "Still to test" list (`HW_TESTS.json` `open`) when the gate is approved, so
  it is not lost between gate P and bring-up.
- **How to apply.** Write the firmware before the boards arrive where you can, against `board.py` PART_TESTS, and keep
  its arithmetic in a file with no register access so it can be tested on a PC (demo5v: `firmware/src/model.c`,
  108 checks). Say in the bring-up log which choices differ from the papers, for the owner to overrule. Put a
  check-sum in the image and have the self-test check it, so a part-flashed chip shows as a FAIL on U5, not as odd
  readings.

## 95. "Off" read 0.15 V: an anti-wind-up clamp fed the output through its feedback divider (playbook demo5v rev B, 2026-12-11)

- **What happened.** Board 1's first self-test held the output latch off (D10 then clamps the loop's DRIVE line low)
  and raised the voltage set point to 1.0 V (2.5 V out) for 300 ms. The output, 0.009 V a moment before with the set
  point at 0, read 0.153 V. The board was built right; the design let it happen. The voltage amplifier U7A, finding FB
  below its set point, turned on its anti-wind-up transistor Q4, which feeds FB through D7 so that the amplifier does
  not run to its rail while something else holds DRIVE. With DRIVE held for good, U7A pushed FB all the way to the set
  point through Q4 and D7, and FB reaches the output through R32 (15k). The standing load (Q3, D6) stopped it near
  0.2 V. A simulation of that state (`pipeline/examples/demo5v/research/sim/latch_off.cir`) shows FB at the set point
  with DRIVE at 0.16 V; with D7 taken out the output stays at 0.017 V. The gate P simulation covered the loop switched
  on, a load step and a short, never "held off with a set point up". The next check (R34, the latch on with both set
  points 0) then read 0.130 V: the creep from the step before, still on the output capacitors.
- **Rule now.** Current fed into a feedback node (an anti-wind-up clamp, a bias, a soft-start) comes out at the output
  through the divider whenever something overrides the loop. At gate P, simulate each state in which something other
  than the loop holds the drive (a latch, a supervisor, the other loop) with the set point at its highest, and read
  the output. Where it is not 0, either the signal that holds the drive also holds the set point at 0, or the papers
  say that "off" relies on the firmware writing 0.
- **How to apply.** In a self-test, a check that reads a slow node (an output with tens of microfarads on it) first
  waits for that node to settle from the step before, and a step that leaves charge behind is followed by a
  bleed-down wait. Test a clamp by the line it clamps (here DRIVE, read through DRIVE_MON), not only by what is
  downstream of it.

## 96. A backup over-current check tripped when the limit was lowered under load (playbook demo5v rev B, 2026-12-12)

- **What happened.** The demo5v firmware has a backup check behind the analog current limit: more than 1.05 x the
  limit + 30 mA for 5 ms means the limit loop failed, so the output goes off. Board 1's self-test held 0.135 A into a
  33 ohm resistor under a 0.300 A limit, then lowered the limit to 0.100 A with the output on. The check used the new
  limit at once (threshold 0.135 A, where the current already was), and the loop took more than 5 ms to pull the
  current down: ISET's 1 ms filter, then the limit amplifier coming out of saturation, then the ADC's own filter. The
  output went off and the step read 0 A. The same limit from a fresh switch-on held fine. Every PC test of the check
  had a fixed limit.
- **Rule now.** A protection threshold that follows a set point follows it the way the hardware does. When the set
  point is lowered, the check comes down over a few loop time constants (demo5v: 10 ms), since what flowed under the
  old limit was allowed a moment ago; when it is raised, the check uses the new value at once. Test both directions,
  and a dead loop (it must still trip, later), on the PC.
- **How to apply.** In a self-test, change a set point the way a user would (here: lower the limit while the load
  draws more) at least once, and print why the output went off whenever a step finds it off.

## 97. A second fab: PCBWay's published rules set beside the house rules, read but not built (playbook, 2026-12-16)

- **What happened.** Someone showed the owner a good flex board made at PCBWay, and the playbook knew only JLCPCB.
  PCBWay's public pages for rigid, flex and rigid-flex boards, its order forms and its assembly pages were read on
  2026-12-16 and set beside the house rules in `docs/13-pcbway-rules.md`. No board has been made there, so every
  finding here is read, not measured.
- **The house via is not portable.** 0.35 / 0.2 mm leaves a 0.075 mm ring: inside JLC's limit, in PCBWay's review
  column (its normal is 5 mil, and its capability table asks 0.15 mm). Via to via is 0.28 mm there against the house
  0.25 mm. A via chosen for one fab's price tier can fail another fab's rules, so the fab is chosen at scope, before
  the via size.
- **One fab's pages disagree with each other.** The drill floor, copper to edge, castellated hole size, coverlay bridge,
  flex tolerances and bend radius all differ between PCBWay pages read the same day. Take the order form first (it is
  what gets priced and built), then the stricter figure, and keep the page and the date beside every number.
- **A "standard" stack is not standard across fabs.** PCBWay's regular 6-layer 1.6 mm build has 1 oz inner copper and
  0.1195 mm of prepreg under L1, where JLC's has 0.5 oz and 0.0994 mm. Line widths sized on one do not hold on the
  other: redraw the stack, or ask for the other fab's stack, and order impedance control either way.
- **Flex is not a setting.** Bend areas, stiffeners and coverlay are outside every script, and the rules for them (no
  vias or parts in a bend, tracks across it at right angles, coverlay webs of 0.25 mm) have no check yet.
- **How to apply.** At scope, when the owner names a fab other than JLCPCB, read its pages again, list each house rule
  that falls outside the fab's normal column, and settle the via size and the stack before placement.
