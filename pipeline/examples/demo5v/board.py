"""demo5v: the board's settings for pipeline/pcb.py (written by new_board.py; edit freely, it is a source file).

Every key is optional: a key left out takes the default named beside it. Engine scripts read these through
engine/board_cfg.py; nothing in the engine names a board."""

NAME = "demo5v"                 # KiCad project name: demo5v.kicad_pcb / .kicad_sch / .pretty / .kicad_sym
OUTLINE = "70 x 45"           # for reports: "W x H" mm
REV = "B"
OWNER = "the owner"                   # who approves the gates (the owner's words go into APPROVALS.json verbatim)
GATES = "SPFABR"                  # the gates this board holds (owner's pick 2026-11-03): S scope, P parts and schematic,
                                  # F floorplan (one tap), A placement, B power, R final copper (engine/gates_spfr.py);
                                  # "AB" (the default when the key is missing) is the older two-gate process

# ---- gate P review sheet (gateP/REVIEW_SHEET.md): what the owner checks per part, rail and strap
RAILS = {
    "GND": dict(source="J1 shell and GND pins", v_max="0 V", i_max="0.9 A return", protection="solid plane on L2"),
    "VBUS": dict(source="J1 USB-C", v_max="5.5 V (rings to about 9 V at plug-in; 20 V from a faulty PD charger)",
                 i_max="0.9 A (5.0 V 0.5 A out); firmware holds it to 0.5 A on a port that does not offer more",
                 protection="F1 resettable fuse (1.5 A hold), then D1 clamp on VBUS_F"),
    "VBUS_F": dict(source="VBUS through F1", v_max="10.3 V while D1 clamps a ring (U2 26 V, U1 and the capacitors 25 V)",
                   i_max="0.9 A", protection="D1 SMF6.0A; a steady 20 V overheats D1 until F1 opens (D1 may not survive)"),
    "+6V_SW": dict(source="U2 boost through D2", v_max="6.2 V (6.05 V set by R3 and R4 at 1 %, U2 reference 2 %; 25 V capacitors)", i_max="0.6 A",
                   protection="F1; U2's 4 A switch limit"),
    "+6V": dict(source="+6V_SW through FB1", v_max="6.2 V", i_max="0.6 A", protection="as +6V_SW"),
    "+3V3": dict(source="U3 AMS1117-3.3 from +6V", v_max="3.37 V", i_max="0.05 A (0.14 W in U3)",
                 protection="U3 current limit and thermal shutdown; U4 holds the output stage off below 2.93 V"),
    "+3V3A": dict(source="+3V3 through R5 2.2 ohm", v_max="3.37 V", i_max="0.01 A", protection="as +3V3"),
    "PASS_S": dict(source="+6V through R23 0.1 ohm", v_max="6.2 V", i_max="0.52 A, a few amps for microseconds into a short",
                   protection="the current loop (U7B), the 0.62 A trip (U9A)"),
    "PASS_D": dict(source="Q1 drain", v_max="6.2 V", i_max="0.52 A", protection="D5 blocks anything fed back from J2"),
    "OUT": dict(source="Q1 through D5; or the user's load", v_max="5.0 V set; 12 V either way from a battery on J2",
                i_max="0.5 A",
                protection="D5 blocks a back-feed; Q6 switches the output off on a reverse voltage; 25 V capacitors"),
}
STRAPS = ["U5 BOOT0 (pin 44): R8 10k to GND = start the firmware; SW1 held at plug-in = ROM USB bootloader",
          "U5 PA4 and PA5 (the two DAC set points): R19 and R21 2M to GND, so both set points sit near 0 while the "
          "pins float (the latch keeps the output off regardless)",
          "U5 PB5 (OUT_ARM, the latch clock): R44 100k to GND, so a floating pin cannot switch the output on",
          "U5 PB3 drives CLRn only through D14 (it can switch the output off, never hold it on); PB4 reads OUT_EN "
          "through R57",
          "U5 PA15, PB6, PB7 (ROM bootloader interfaces USART2 and I2C1): R54 to R56 100k to +3V3",
          "U8 latch: D and set tied high, clear on CLRn. CLRn is low (output off) at power-up through U4, and at "
          "every microcontroller reset through D11",
          "U5 PA10 (UART receive, also a bootloader pin): R43 100k to +3V3 so noise is not read as data"]
PART_NOTES = {
    "J1": "the scope's fixed USB-C family; the same receptacle rev A used (16 contacts, JLC stocks 100k+)",
    "F1": "resettable, so a beginner's short on the boost side costs nothing; 24 V rated for a wrong charger",
    "D1": "clamps the plug-in ring below every VBUS_F part's rating; 6 V stand-off so 5.5 V USB never leaks through it",
    "U1, U10": "ST's USB 2.0 ESD array: U1 on D+ and D-; U10 on CC1 and CC2 with its VBUS pin open (on VBUS it "
               "would leak the charger's CC current into VBUS before VBUS is switched on)",
    "D14": "B5819W Schottky, a Basic part: lets the microcontroller pull CLRn low and nothing else",
    "U2": "the cheapest stocked boost that makes 6 V at 0.6 A from 4.4 V; a true 5.0 V out of a linear stage needs it",
    "L1": "shielded, so the sense amplifier 20 mm away stays quiet; 2.7 A saturation against a 1.2 A peak",
    "D2, D5": "SS14, a JLC Basic part: 40 V 1 A Schottky (boost rectifier; output back-feed block)",
    "U3": "Basic part, as rev A; fed from +6V for headroom",
    "U4": "makes 'output off at power-up' a hardware fact, not a firmware promise",
    "D3, D4, D12": "three colours as the scope asks: green power, yellow output on, red limiting or tripped",
    "U5": "USB with no crystal, a ROM USB bootloader (no programmer), two DACs, LQFP-48 a beginner can inspect; "
          "the C8T6 (64 KB) is a drop-in if the CB runs short",
    "SW1, SW2": "one stocked button for both: BOOT (firmware update) and OFF (clears the latch directly)",
    "U6": "high-side sense amplifier, gain 20, common mode to 26 V: gives 2 V per amp for both the loop and the read-back",
    "Q1": "logic-level P-channel in a DPAK: turns fully on from a 6 V rail and spreads 1.5 W into the board",
    "Q2, Q3, Q6": "MMBT3904, a Basic part: gate driver, standing load, reverse-voltage detector",
    "Q4, Q5": "SS8550, a Basic PNP: the two anti-wind-up clamps the simulation showed are needed",
    "D6, D8, D10, D11": "BAT54A dual Schottky (0.3 V drop): steering diodes, one part type for all four",
    "D7, D9, D13": "1N4148W, a Basic part: one-way diodes in the clamps and the reverse detector",
    "U7": "rail-to-rail in and out at 3.3 V, 1 MHz: the loops were simulated with this amplifier's limits",
    "J2": "screw terminal the scope asks for; this one is 5.0 mm pitch, not 5.08 (item below)",
    "J3": "not fitted: holes only, for anyone who wants SWD (with reset) or a UART",
    "U8": "one flip-flop is the whole 'stays off' promise: set by a clock edge only, cleared by any trip "
          "(TI SN74LVC1G74DCUR, VSSOP-8 on TI's own DCU0008A land, 0.3 mm pads 0.2 mm apart: KiCad's generic "
          "VSSOP-8 land left 0.15 mm, under the power clearance; gate P re-opened for it, the owner's card 2026-11-20)",
    "U9": "open-collector outputs wire straight onto CLRn; powered from +6V so it works before 3.3 V is up",
    "TH1": "0603 thermistor against Q1's tab: read by the firmware and by the hardware trip",
    "H1-H4": "M3 holes for stick-on feet or stand-offs",
    "FB1": "keeps boost ripple out of the linear stage; 0.8 A rated, a JLC Basic part",
    "R23": "0.1 ohm 1 %: 50 mV at full current, 25 mW",
}
PART_TESTS = {
    "J1": "self-test reads VBUS (4.4 to 5.5 V) and both CC pins; the PC sees the serial port",
    "F1": "VBUS_F within 0.1 V of VBUS at full load (TP3)",
    "D1": "no test on a good board (VBUS_F reads normally); checked by eye at arrival",
    "U1, U10": "USB enumerates; D+, D-, CC1, CC2 not shorted (arrival probe sheet); self-test reads the CC pins; "
               "bench: the board powers up from a 1.5 A and a 3 A USB-C charger (the CC check)",
    "D14": "self-test: 'off' from the firmware clears the latch (OUT_EN reads low)",
    "U2": "self-test reads +6V at 5.8 to 6.2 V (TP4), at no load and at 0.5 A",
    "L1": "as U2",
    "D2, D5": "D2: +6V present. D5: with 5 V fed into J2 and the output off, the board draws under 15 mA from it",
    "U3": "+3V3 at 3.23 to 3.37 V (TP5); the firmware reads its own supply against the internal reference",
    "U4": "at power-up the output stays 0 V until the first 'on'; pull USB out slowly: no blip on OUT",
    "D3, D4, D12": "self-test lights each in turn and asks the user to confirm",
    "U5": "it answers 'selftest'; a flash check-sum",
    "SW1, SW2": "SW1: hold and plug in, the PC lists a DFU device. SW2: press with the output on, it goes off and stays off",
    "U6": "self-test: with a known resistor on J2 the current read-back matches the voltage read-back to 2 % + 5 mA",
    "Q1": "self-test steps the output 0.5, 2.5, 5.0 V and reads each back within 1 % + 10 mV after calibration",
    "Q2, Q3, Q6": "Q2: as Q1. Q3: the output falls from 5 V to under 0.5 V within 50 ms of 'off' with no load. "
                  "Q6: bench test, -3 V through 100 ohm on J2 with the output on switches it off",
    "Q4, Q5": "bench test: short the output at 5 V, release: overshoot under 0.3 V (scope or the firmware's peak read)",
    "D6, D8, D10, D11": "D8: a short is limited to the set current. D10: output 0 V until armed. D11: reset the "
                        "microcontroller with the output on, it goes off. D6: as Q3",
    "D7, D9, D13": "as Q4, Q5 and Q6",
    "U7": "as Q1 (voltage loop) and D8 (current loop)",
    "J2": "continuity OUT+ and GND to the test holes; polarity against the silk",
    "J3": "not fitted; no test",
    "U8": "self-test: arm, read OUT_EN high through R57; pull CLRn low through D14, read OUT_EN low and staying low. "
          "The firmware sees trips only as OUT_EN falling (it cannot read CLRn)",
    "U9": "bench test, once per board. A: firmware test mode sets the limit DAC above the trip (0.7 A) into a 5 ohm "
          "load at 5 V; the output must switch off by itself near 0.62 A. B: warm Q1's copper with hot air; the "
          "output must switch off at about 88 C on the firmware's temperature read-out",
    "TH1": "self-test reads 15 to 35 C on a cold board",
    "H1-H4": "none",
    "FB1": "+6V equals +6V_SW within 0.2 V at full load",
    "R23": "as U6",
}
SHEET_ITEMS = {"P": [
    "COST, over the scope's budget (the scope says to ask first). My estimate is USD 22 to 25 a board at 5 off "
    "against the USD 15 target: parts USD 7.50 a board (the microcontroller is 3.00 of it), JLC's one-off fees about "
    "USD 62 (17 part types are 'Extended' at USD 3 each, set-up and stencil about 10, the hand-soldered terminal) and "
    "the bare 4-layer boards. At 10 off it is about USD 16 a board. JLC's quote on order day is the real figure. "
    "Recommended: accept at 5 off; the fees are one-off and every part earns its place. Answer 'change' to have me "
    "look for cuts (each cut removes a protection or a light)",
    "CHANGE FROM SCOPE, heat. The scope says 1.5 W continuous in the pass transistor. A DPAK on a 60 x 40 mm board "
    "manages about 1.0 to 1.5 W before its copper passes 70 C, and the layout decides which. The firmware limit is "
    "therefore by measured temperature (TH1), with 1.5 W as the ceiling: at low output voltages the full 500 mA may "
    "last a minute or so, then the limit is lowered. The exact figure is measured at bring-up. Recommended: OK",
    "CHANGE FROM SCOPE, reverse voltage on J2. The scope names 'a clamp diode'. A clamp diode would short-circuit "
    "the user's battery. Instead D5 blocks a back-feed and Q6 switches the output off when J2 goes below about "
    "-1.2 V; nothing on the board then conducts, up to 12 V either way. Recommended: OK",
    "CHANGE FROM SCOPE, the button. The scope says the output turns on 'by a typed command or the button'. Here the "
    "button only switches off (straight into the latch, firmware not needed); on is by typed command only. A press "
    "also tells the firmware to clear a 'tripped' light. Recommended: OK (stricter than the scope)",
    "CHANGE FROM SCOPE, the timed trip. The analogue loop holds the current limit by itself. The 'over the limit "
    "for longer than a set time' trip is counted by the firmware, which then clears the hardware latch. The fixed "
    "hardware over-current trip (0.62 A) sits above the highest limit a user can set, so it catches a failed loop, "
    "not a long overload. If the firmware hangs, the chip's own watchdog (switched on in its option bytes, so it "
    "cannot be left off by a bug) resets it within about 0.5 s, and a reset clears the latch through D11. Without "
    "that, a short could sit at up to about 2.9 W in Q1 until the over-temperature trip (about 88 C). "
    "Recommended: OK",
    "CHANGE FROM SCOPE, J2 pitch. The stocked terminal with a checked KiCad footprint is 5.0 mm pitch (MX126), not "
    "5.08 mm. Same wires, same screwdriver. Recommended: OK",
    "CHANGE FROM SCOPE, test loops. The two meter loops beside J2 are plated holes with no part (clip a probe in, or "
    "solder a wire loop): a fitted loop is an Extended part and adds about USD 1.40 a board. Recommended: OK",
    "ACCURACY needs a one-time calibration. Out of the box the output is within about 2 % + 15 mV and the limit "
    "within about 2 % + 10 mA (the 3.3 V reference, resistor tolerance, amplifier offsets up to 5 mA and 2 mA, "
    "the standing load, the copper in the sense path). The scope's 1 % + 10 mV and 2 % + 5 mA are met after the "
    "firmware's 'cal' step with a multimeter (two voltages, two currents), stored in the chip. The DACs run with "
    "their output buffer off, so both set points reach 0 V. Recommended: OK",
    "KNOWN BEHAVIOUR from the simulation (research/sim/, simple models, not the makers' own): a 0.4 A load step "
    "dips the output about 0.2 V for about 1 ms; a short is limited within about 12 microseconds after a spike of "
    "a few amps; when a short clears at a 500 mA limit the output overshoots about 0.2 V briefly. Voltage loop "
    "9.5 kHz with 69 degrees of margin (32 degrees in the worst corner, or with 4700 uF connected and no load). The "
    "five loop parts (R35, R36, C29, R39, C30) may need tuning on the first board. Recommended: OK, tune at bring-up",
    "KNOWN LIMIT, the standing load. Q3 draws about 9 mA from the output so it can move down. That current also "
    "passes the sense resistor, so the firmware subtracts it; while the output collapses into a short the limit can "
    "be up to 9 mA off for a moment. From a battery left on J2 it draws up to 11 mA plus 1.3 mA in the dividers. "
    "With the output off but a voltage still set, J2 shows about 0.2 V behind 15k; the firmware sets 0 when off",
    "KNOWN LIMIT, a 20 V source. USB-C sources only give 5 V to a board like this (no PD). A faulty charger that "
    "puts 20 V on VBUS drives D1 far past its 1 W rating before F1 trips. A failed TVS usually shorts, and F1 then "
    "opens; if D1 fails open instead, the boost passes about 19 V to the 6 V rail and most of the board is lost. "
    "Adding an over-voltage cut-off switch would close this (about USD 0.50 and one more Extended part). "
    "Recommended: OK, accept the risk (the scope's own answer was 'a 20 V fault opens the fuse')",
    "KNOWN LIMIT, USB inrush. At plug-in VBUS charges about 100 uF on the 6 V side straight through L1 and D2 "
    "(the boost cannot limit that), against USB 2.0's 10 uF figure, and the coil and capacitors ring once. Most "
    "ports and chargers shrug it off; an old hub port may reset. Recommended: OK, measured at bring-up (VBUS dip "
    "and ring on a scope); a soft-start switch is the rev C fix if it matters",
    "KNOWN LIMIT, lights. The red light is driven by the firmware: with the firmware stopped a trip shows as the "
    "yellow 'output on' light going out, not as red. An open (broken) thermistor is caught by the firmware "
    "self-test only. No ESD diode or clamp on J2: 88 uF of output capacitors absorbs a hand's discharge, and the "
    "board survives 12 V either way without one. Recommended: OK",
    "KNOWN LIMIT, U3 (the 3.3 V regulator). Its datasheet shows a 22 uF tantalum output capacitor; this board uses "
    "ceramics, as rev A and the house boards do with this part. Recommended: OK, watch the 3.3 V rail for ringing "
    "at bring-up",
    "FOR GATE A (layout notes from the review): U6's two inputs run as their own tracks from the inner edges of "
    "R23's pads (Kelvin), never through shared rail copper; FB1 and the boost loop (U2, L1, D2, C3, C4) stay "
    "compact and away from U6 and the set-point filters; Q1 sits on the heat copper with TH1 against its tab",
    "TESTS RUN: design lint, ERC, netlist check, value-against-order-code and the JLC stock gate (gateP/); the two "
    "loops simulated (research/sim/RESULTS.md). Not simulated: the boost stage (datasheet circuit), the USB side",
    "INDEPENDENT REVIEW (gateP/SCHEMATIC_REVIEW.md, 23 findings, no wiring error found, every pin table checked "
    "against its datasheet). Changed after it: the microcontroller now only pulls CLRn low through D14 and reads "
    "the latch through R57 (it could have held a trip off); the flip-flop is now TI's SN74LVC1G74DCUR, whose "
    "stock KiCad footprint fits (the Nexperia part's leads were short of the KiCad pads); a second ESD array (U10) "
    "on CC1 and CC2 as the scope asks (its VBUS pin left open, from the re-check); FB1 now rated 0.8 A; DAC "
    "pull-downs 2M; pull-ups on the three floating "
    "bootloader pins (R54 to R56); R58 in the reverse detector; NRST on J3; the hardware watchdog. Accepted as "
    "items above: inrush, a 20 V source, U3's capacitor, calibration. New parts take new numbers (R54 to R58, "
    "D14, U10); no earlier reference changed",
    "STOCK, U8. The flip-flop (SN74LVC1G74DCUR) has 4,341 in JLC stock today: above the 1,000 rule but thin, and "
    "Nexperia's same-outline 74LVC1G74DC has none. If it runs out before the order, the fallback is the Nexperia "
    "74LVC1G74DP (20,000 in stock) on its own drawn footprint, which re-opens this gate. Recommended: OK",
    "DATASHEETS: all fetched from LCSC without a login (research/PARTS.md); none is login-walled. FB1 has no "
    "datasheet on LCSC; its values are from the JLC listing (100 ohm at 100 MHz, 0.8 A, 0.15 ohm)",
]}
# FLOORPLAN_TOL = 2.0             # mm a connector may move from its floorplan position at gate A (same side and edge)
# FLOORPLAN_REFS = r"^(J|P|CN|USB|X|AE|ANT|BT|SW)\d"   # references the floorplan locks (side, edge, position)
# SCHEMATIC_REVIEW_REQUIRED = True  # approve-p needs gateP/SCHEMATIC_REVIEW.md naming the parts hash
# GATE_B_TRIAL = True             # approve-b needs a trial route of the copy (default on when GATES holds R)

# ---- trace sheets (pcb.py <board> trace): the designer's words beside a "look at" line; the line stays on the sheet
TRACE_NOTES = {"U10.5": "left open on purpose: on VBUS_F its diodes would feed the source's CC current into an "
                        "unpowered VBUS (the note on U10 in scripts/design.py)"}

# ---- gate A
GATE_A_SET = []                   # sibling boards approved together with this one (folders relative to this one)
SCH_STYLE = "pages"               # schematic: "pages" (a page per group, parts wired at their pins; docs/02 section 71)
                                  # or "sheet" (one sheet of label stubs, the older boards' style)
# SYMBOLS_MODULE = "symbols_demo5v"      # default symbols_<NAME>: scripts/symbols_demo5v.py (SYMS)
# SYMBOLS_BUILDER = "make_symbols"         # a board script that writes the symbols module from research/ (optional)
# FOOTPRINT_BUILDER = "build_footprints"   # a board script that writes demo5v.pretty (optional)
# GATE_A_EARLY / GATE_A_CHECKS / GATE_A_LATE = [(label, script, [args], kicad python?)]: the board's own steps
# CPL_CHECK_FATAL = True          # jlc_cpl check at gate A stops the stage on a mismatch
# FP_LIBS = {"other": "../other/other.pretty"}   # footprint libraries borrowed from a sibling board
FANOUT_AT_PLACEMENT = True        # every fine-pitch IC's signal pins get their via rows as the IC is placed, before
                                  # any other part, power via or pour takes the room (fanout_ic.py; the owner
                                  # 2026-11-01: fan out every IC at placement); gate A's escape check then fails a pin
                                  # with no way out on the top layer
FANOUT_UNPIN_CAPS = False         # gate A re-open 2026-11-27 (0.3 mm via holes): the decaps stay at their approved spots and
                                  # the wider via rows are planned round them (scripts/placement.py PINNED)
# FANOUT_NUDGE = "all"            # first move small parts straight out of every fanned IC's via rows (fanout_ic.nudge)
# FANOUT_NETS_ADD = [("FAULT_N", "U*")]   # (net, ref) patterns: pins the fan-out's net rules skip whose copper still
#                                 # has to be routed (an open-drain line on FET drains, a USB mux's pins)
# GATE_A_LINK_TRIAL = True        # planes recipe (house default there): gate A also runs `pcb.py <board> link-trial`,
#                                 # gate B's first copper and the short local links on a scratch copy, so a pair the
#                                 # placement walls in shows while a part can still move (docs/02 sections 46 and 49)

# ---- gate B and routing
GATE_B_RECIPE = "routed"          # "routed": 2 / 4-layer boards (rails by Freerouting from the gate A copy);
                                  # "planes": 6+ layer island stacks (power_stage, power_links tables below)
# LAYER_STACK = "new"             # check_layer_rules.py --stack (6-layer: "new"; 4-layer: "io4"); none on 2 layers
# GATE_B_CHECKS = ("summary", "power_gate", "dangling", "keepout_boxes", "report", "copper_style")
# KEEPOUT_COUNTS = dict(boxes=0, holes=2)  # pins keepout_check's counts (a lost keep-out fails gate B)
COPPER_STYLE = dict(layers="F.Cu,B.Cu", tracks_only="", enforce=True)   # copper_style.py on the rails
GND_POUR_FIRST = True             # pour-first GND (engine/gnd_roles.py; the owner 2026-10-18): gate B joins each GND pad by
                                  # its role (via in pads over 1 x 1 mm, stubs to exposed pads, power / RF / decap vias,
                                  # the pour for the rest), draws the L1 / L6 GND pours and proves their reach (ground
                                  # map); routing never wires GND; "pcb.py <board> tidy" cleans up after hand finishing
INNER_GND_FILL = ("In2.Cu",)       # GND fill over L3 after routing (gnd_repair): gate B item 13, IPC R5 copper balance
                                  # (L2 95 % against L3 6 %); the owner approved it with gate B (2026-11-21, again 11-22)
# POWER_GND_PINS = [("u_buck", "4")]   # GND pads that keep their own via whatever their role (a power path's return)
NO_UNDER_BODY = True              # no new signal copper under an IC's body on the outer layers, for every router
                                  # (the owner 2026-11-04: "please dont route underbody where possible"; bodies.py):
                                  # an exposed pad's own net and flow-through lines are exempt; gate B and the route
                                  # list what is still there in under_body.txt (docs/02 section 47)
# LOCAL_LINKS = {"max": 6.0, "pad": 2.0}  # planes recipe (house default there): gate B lays each signal pair whose pads
#                                 # are within max mm at its parts before the power copper walls it in, with a
#                                 # neck-checked signal via where no one layer holds it (local_links.py; docs/02
#                                 # sections 46 and 49)
# PIN_ESCAPE = True               # route stage: a via for each fine-pitch pin still to route that has none, before
#                                 # Freerouting (default FANOUT_AT_PLACEMENT; docs/02 section 50)
# NET_VOLTAGE = {"VBUS_IN": (30.0, "USB-C, a 20 V source hot-plugged, with ringing")}   # every net above 15 V and why:
#                                 # gate B's voltage-spacing check writes its IPC-2221B gaps into the .kicad_dru, and
#                                 # warns while this is missing ({} = no net above 15 V; docs/02 section 44)
# VSPACE_GROUPS = [(["CP_CAP", "VS"], 15.0, "charge pump cap across VS")]   # nets that move together: the most
#                                 # voltage between two nets of one group (the smallest group wins)
# ISLAND_CLUSTER_SKIP = [("AVDD", "u_adc", "why")]   # planes recipe: a rail's cluster left without its rectangle where
#                                 # it would sit over an IC's pin row (docs/02 section 52)
# COPPER_OCTILINEAR = True        # planes recipe: L5 islands and L1 link zones drawn on the 0/45/90 grid, skewed power
#                                 leads made doglegs in copper_tidy (copper_style passes without hand edits)
# ISLAND_CORRIDOR_ONLY = ()       # planes recipe: rails whose L5 copper is only their ISLAND_CORRIDORS (no cluster
#                                 rectangles, which swallow other rails' pins and leave slivers)
# GROUND_NETS = ("ISO_GND",)    # grounds besides GND (an isolated side): never treated as another net's power zone
# STEP_ENV = {"gnd_pour": {"STITCH_PITCH": "4.0"}}   # extra environment for one recipe step (the routed gate B pours
#                                 # with GND_STITCH=0: stitching vias follow routing, docs/02 s12)
STEP_ENV = {"route_fr_power": {"FR_FIX_H2H": "1"}}   # Freerouting put a VBUS via 0.488 mm hole to hole from J1's
#                                 # CC2 fan-out via (2026-11-21): nudge such a via clear with its tracks, as the signal pass does;
#                                 # post_check still fails the run if any stays under 0.5 mm
# POWER_NETS_EXTRA = ()           # supply rails outside the Power / HighCurrent net classes, routed as power at gate B
# VIPPO_PAD = ("u_mcu", "33")     # a pad given filled, capped vias (or a list of them); no via in any other pad
# VIPPO_ARRAY = (4, 1.1)          # n x n vias at a pitch (mm) in every VIPPO_PAD pad, or rows (role, pad, n, pitch):
#                                 # [("u_drv1", "29", 3, 1.0), ("u_buck", "13", 2, 1.2)]; order "via-in-pad, filled and capped"
# VIA_TWIN = {"5V": 2}           # routed gate B, power_assist: each via of the rail gets up to 2 more beside it
# RAIL_WIDEN = {"5V": (2.0, 1.5)} # routed gate B, power_assist: the rail's runs widened to the first width that fits,
#                                 # or dict(widths=..., between=((role, pad), (role, pad))) for one path's runs only
# VIA_IN_PAD = []                # [(role, pad)]: pads a via may sit in (each larger than 1 x 1 mm; the owner 2026-10-17)
DECAP_LINKS = ("u_mcu", "u_latch")   # gate B: each anchored decap linked to its pin at the pin's own width, and
#                                 # same-net pin bridges, before the rails (U5 and U8 are 0.5 mm pitch; 2026-11-21)
GATE_B_SCRIPTED = True          # routed recipe: lay RF / crystal / switch-node nets (route_scripted) before the rails
# FR_TRIALS = 6                   # route stage: Freerouting trials per pass (default FR_TRIALS, else cpu_count - 2)
GATE_B_FR_TRIALS = 8              # gate B: trials per Freerouting pass, a fixed N (default none: one plain run)
# TEST_SKIP = ()                  # slow scripts/test_*.py that `test` runs only when named
# SKIP_STEPS = ()                 # recipe step labels this board does not run (also GATE_B_SKIP, ROUTE_SKIP)
VIA_MIN_HOLE = 0.3                # no via hole under 0.3 mm (pad 0.45): JLC's free via option. The owner, 2026-11-27, with
#                                 # the quote on screen: "Lets Rework to 0.3 mm and save A$55.68 on this order and on
#                                 # every order anyone places from the public example" (engine/vias.py fit())
# SIGNAL_VIA = (0.35, 0.2)        # signal via (pad, hole) mm; default 0.35 / 0.2 (engine/vias.py, docs/02 section 22)
# FINE_VIA_APPROVED = ""          # the owner's words and date, before SIGNAL_VIA may go down to (0.25, 0.15)
# POWER_CLASSES = ("Motor",)      # net classes that keep their own via in Freerouting, besides Power and SwitchNode
# POWER_GND_PINS = [("u_buck", "1"), ("j_out", "2", 2)]  # GND pads (role, pad[, vias]) that keep their own fan-out
#                                 # via at gate B (the power gate's GND terminals); with STEP_ENV {"power_fanout":
#                                 # {"GND_FANOUT": "pins"}} only these get one (default "cluster"), inside a pad over
#                                 # 1 x 1 mm, spread over a multi-square pad ("u_module", "49", 5): its centre + corners
# KEEP_CLASS_VIAS = False         # True: every net class with a via of its own keeps it in Freerouting
MAX_AMBIENT_C = 70.0              # power gate: copper temperature rise is checked at this ambient (SCOPE)

# ---- IPC checks (docs/11-ipc-rules.md; each fails its gate unless accepted here)
# IPC_CHECKS = "enforce"          # "report": print only (trying the checks on an old board); "off": skip
# IPC_ACCEPT = {}                 # {check: [(item, the owner's words and date)]}: via_in_pad "U2.1", tombstone "C12",
#                                 # paste "U10.89", hand_lands "J1", heating "VSYS", ref_plane "LORA_ANT"
IPC_ACCEPT = {"paste": [("Q1.2", "the owner 2026-11-20, card \"Accept it for Q1's tab\": AOD409 DPAK tab, a leaded power part, not bottom-terminated; KiCad's stock TO-252-2 four-window paste (90 %) stays")]}
# SMALL_CHIP_SPOKES = True        # 0402 / 0201 pads meet pours through thermal spokes (chip_spokes.py)
# STENCIL = dict(by="jlc", mm=0.12)   # by="home" when the owner prints paste: openings under 0.66 then fail
# EP_PASTE = (0.5, 0.8)           # exposed-pad paste coverage
# HEAT_WARN_C, HEAT_FAIL_C = 10.0, 20.0   # trace heating in the power gate (IPC-2221 formula)
# IMPEDANCE_CLASSES = ()          # classes held to their width over one plane, besides RF*, USB*, MIPI*, ...
# LAMINATE_TG = 135               # the order's laminate Tg (review item R1)

# ---- fab
FAB_SETTINGS = ["70 x 45 mm, 4 layers, 1.6 mm, JLC standard stack (engine/stackup4.py), HASL lead-free",
                "assembly: Economic PCBA, top side only, one reflow (smallest part 0603, finest pitch 0.5 mm)",
                "J2 (2-way screw terminal) is through-hole: JLC hand-solders it; J3 is not fitted",
                "via option: 0.3mm/(0.4/0.45mm), the smallest hole on the board is 0.3 mm (no extra charge; the 0.2 and "
                "0.25 mm options add a 4-wire test and a dearer laminate)",
                "quantity: 5 boards, all 5 assembled (the scope's 5 off)",
                "assembly remark: \"Please solder the 4 USB-C shell legs on J1 (plated slots with no paste opening). J2 "
                "is a through-hole screw terminal: please hand-solder it with its wire entries facing the board edge. "
                "J3 is not fitted.\""]
CONFORMAL_COAT = False            # the scope: no conformal coat, a demo board that people probe (IPC review R2)
#               + ["vias epoxy filled and capped (JLC: free on 6 layers and up)"] on 6 layers or more (IPC check 1)
FAB_CONSIGNED = []                # parts the owner supplies to JLC
# STOCK_WAIVED = {"C123456": "U7 (804 at JLC): waived for 5 boards (owner, date)"}   # the owner's stock-gate waivers
# COMPANY = ""                    # title block company on the schematic and board (blank by default)
FAB_HAND_FIT = {}                 # {ref: why}: parts the owner fits after the fab (fab/SHOPPING_LIST.md lists both)
# FAB_QTY = 5                     # boards the shopping list buys for (plus spares)
# COPPER_STYLE_ALL = dict(enforce=True)  # finish: every track on every layer H, V or 45 degrees, no staircases
