/* demo5v firmware: the self-test. One result line per part, as board.py PART_TESTS lists them:
 *   [PASS] / [FAIL] / [WARN] (look at it) / [INFO] (a bench test this command cannot do) / [SKIP]
 * The playbook's `test-report add --log` counts the PASS, FAIL and WARN lines of a saved copy.
 *
 * Order: everything with the output off first (no questions), then the three lights (your eyes), then the output
 * with nothing on J2, then with a resistor on J2. Typing stop at any point switches the output off and ends it. */
#include "selftest.h"

#include <math.h>
#include <string.h>

#include "cal.h"
#include "console.h"
#include "hw.h"
#include "supply.h"
#include "version.h"

static int n_pass, n_fail, n_warn;
static bool stopped;

static void tag(const char *t, const char *part)
{
    if (!strcmp(t, "PASS")) n_pass++;
    else if (!strcmp(t, "FAIL")) n_fail++;
    else if (!strcmp(t, "WARN")) n_warn++;
    con_printf("[%s] %s: ", t, part);
}

static const char *pf(bool ok) { return ok ? "PASS" : "FAIL"; }

/* "[PASS] U3: +3V3A 3.291 V (3.230 to 3.370)" */
static bool range(const char *part, const char *what, float v, float lo, float hi, const char *unit, int dec)
{
    bool ok = v >= lo && v <= hi;
    char a[16], b[16], c[16];
    tag(pf(ok), part);
    con_printf("%s %s %s (%s to %s)\n", what, fmt_f(a, v, dec), unit, fmt_f(b, lo, dec), fmt_f(c, hi, dec));
    return ok;
}

static bool wait(uint32_t ms)
{
    if (stopped) return false;
    if (!con_wait(ms)) stopped = true;
    return !stopped;
}

static const char *ask(const char *prompt)
{
    if (stopped) return "stop";
    const char *a = con_ask(prompt, 180000u);
    if (is_stop(a)) stopped = true;
    return a;
}

static bool yes(const char *a) { return !strcmp(a, "y") || !strcmp(a, "yes"); }
static bool no(const char *a) { return !strcmp(a, "n") || !strcmp(a, "no"); }

static void yesno(const char *part, const char *a, const char *what)
{
    if (stopped) return;
    if (yes(a)) { tag("PASS", part); con_printf("%s (you saw it)\n", what); }
    else if (no(a)) { tag("FAIL", part); con_printf("%s: you did not see it\n", what); }
    else { tag("WARN", part); con_printf("%s: no y or n answer\n", what); }
}

/* the accuracy the scope asks for after calibration, and the gate P estimate before it */
static float v_tol(float v) { return cal_volts_done() ? 0.01f * v + 0.010f : 0.02f * v + 0.015f; }
static float i_tol(float i) { return cal_amps_done() ? 0.02f * i + 0.005f : 0.02f * i + 0.010f; }

/* PASS inside the figure; before calibration a miss of up to three times it is WARN (run cal), beyond that FAIL */
static void acc(const char *part, float err, float tol, bool calibrated)
{
    tag(err <= tol ? "PASS" : (!calibrated && err <= 3.0f * tol) ? "WARN" : "FAIL", part);
}

static const char *port_text(int ma)
{
    return ma >= 3000 ? "3 A" : ma >= 1500 ? "1.5 A" : ma >= 500 ? "default USB power" : "nothing readable";
}

/* ---------------------------------------------------------------- output off, no questions */
static void part_checks_off(void)
{
    char a[16], b[16];
    uint32_t stored, computed, len;
    if (hw_fw_crc(&stored, &computed, &len)) {
        tag("PASS", "U5");
        con_printf("firmware %s answers; image check-sum %08x over %u bytes matches\n", FW_VERSION, computed, len);
    } else if (stored == 0xFFFFFFFFu) {
        tag("WARN", "U5");
        con_printf("firmware %s answers, but the image has no stored check-sum (flashed from the .elf?)\n", FW_VERSION);
    } else {
        tag("FAIL", "U5");
        con_printf("image check-sum %08x, stored %08x: the flash does not hold what was built\n", computed, stored);
    }

    float vdda = vdda_from_vref(sup_raw(CH_VREF), hw_vrefint_cal());
    range("U3", "+3V3A (U5's own supply, against its internal reference)", vdda, 3.23f, 3.37f, "V", 3);
    range("J1", "VBUS", meas.vbus, 4.4f, 5.5f, "V", 2);

    bool c1 = meas.cc1 >= 0.2f, c2 = meas.cc2 >= 0.2f;
    if (c1 != c2) {
        tag("PASS", "J1, U10");
        con_printf("CC1 %s V, CC2 %s V: one CC pin sees the source, which offers %s\n", fmt_f(a, meas.cc1, 2),
                   fmt_f(b, meas.cc2, 2), port_text(meas.port_ma));
    } else if (!c1) {
        tag("WARN", "J1, U10");
        con_printf("neither CC pin sees a source (CC1 %s V, CC2 %s V): a USB meter or cable that drops CC? "
                   "The limit stays at 0.300 A\n", fmt_f(a, meas.cc1, 2), fmt_f(b, meas.cc2, 2));
    } else {
        tag("WARN", "J1, U10");
        con_printf("both CC pins see the source (CC1 %s V, CC2 %s V): a CC short, or an unusual cable\n",
                   fmt_f(a, meas.cc1, 2), fmt_f(b, meas.cc2, 2));
    }
    range("U2, L1, D2", "+6V", meas.v6, 5.8f, 6.2f, "V", 2);

    float t = meas.temp;
    if (isnan(t)) {
        tag("FAIL", "TH1");
        con_printf("reads open or shorted: the output will not switch on\n");
    } else if (t >= 15.0f && t <= 35.0f) {
        range("TH1", "temperature at the output transistor", t, 15.0f, 35.0f, "C", 1);
    } else {
        tag("WARN", "TH1");
        con_printf("%s C at the output transistor (15 to 35 on a cold board in a normal room)\n", fmt_f(a, t, 1));
    }

    range("U6", "sense amplifier with the output off", meas.isense_v * 1000.0f, 0.0f, 20.0f, "mV", 1);

    tag(pf(!hw_latch_on()), "U8");
    con_printf("the output latch is %s at the start (OUT_EN read through R57)\n", hw_latch_on() ? "ON" : "off");
    range("Q1, D10", "output while off (nothing should feed J2)", meas.vout, 0.0f, 0.05f, "V", 3);

    /* the set points' own pins, read back, with the latch off. D10 holds DRIVE low, so Q2 and Q1 stay off whatever
     * the set point asks. The output still creeps up a little (board 1, 2026-12-11: 0.153 V): U7A's anti-wind-up
     * (Q4, D7) lifts FB to the set point while DRIVE is held, and FB reaches J2 through R32 (15k); the standing load
     * (Q3, D6) holds it near 0.2 V. In use the firmware writes both set points 0 whenever the output is off, so this
     * step is the only time it shows (KNOWN_ISSUES.md). */
    sup_test_begin();
    uint16_t code = (uint16_t)(1.0f / meas.vdda * ADC_FULL + 0.5f);
    sup_test_dac(code, code);
    if (!wait(300)) return;
    range("U5 DAC1", "VSET_DAC pin, asked 1.000 V", meas.vset_pin, 0.97f, 1.03f, "V", 3);
    range("U5 DAC2", "ISET_DAC pin, asked 1.000 V", meas.iset_pin, 0.97f, 1.03f, "V", 3);
    range("D10", "DRIVE held low with the latch off while the set point asks 2.5 V (Q2 needs about 0.8 V)", meas.drive,
          0.0f, 0.45f, "V", 2);
    /* up to 0.40 V: the creep above, held near 0.2 V by Q3 and D6 (the owner's call, 2026-12-11: accept it on rev B,
     * test D10 by DRIVE). More than that means something else feeds J2. */
    if (range("Q4, D7, R32", "output with the latch off while the set point asks 2.5 V (a known creep, see the "
              "board's KNOWN_ISSUES)", meas.vout, 0.0f, 0.40f, "V", 3) == false)
        con_printf("  above the known creep: Q1 or Q2 conducting with the latch off, or Q3/D6 not loading "
                   "the output\n");
    sup_test_dac(0, 0);

    /* the step above leaves its creep on C24 to C27: R28 bleeds it off before the next check reads the output
     * (0.1.0 read the leftover as an R34 FAIL) */
    uint32_t t0 = hw_ms();
    while (meas.vout > 0.02f && hw_ms() - t0 < 5000u)
        if (!wait(20)) return;
    {
        char a[16];
        bool bled = meas.vout <= 0.02f;
        tag(bled ? "PASS" : "WARN", "R28");
        con_printf("the output bleeds down to %s V in %u ms (0.020 V within 5000 ms)\n", fmt_f(a, meas.vout, 3),
                   (unsigned)(hw_ms() - t0));
    }

    /* the latch: set by a clock edge, cleared through D14, and it stays cleared. Set points 0: J2 stays at 0 V. */
    hw_latch_arm();
    if (!wait(3)) return;
    bool set_ok = hw_latch_on();
    tag(pf(set_ok), "U8, R57");
    con_printf(set_ok ? "a clock edge on OUT_ARM sets the latch (OUT_EN reads high)\n"
                      : "the latch did not set: check TP CLRn reads 3.3 V (a trip, or the OFF button, holds it low)\n");
    if (!wait(60)) return;
    range("R34", "output with the latch on and both set points 0", meas.vout, 0.0f, 0.05f, "V", 3);
    hw_latch_clear();
    if (!wait(3)) return;
    bool clr_ok = !hw_latch_on();
    tag(pf(clr_ok), "D14");
    con_printf(clr_ok ? "the firmware clears the latch through D14\n" : "the latch stayed on after CLR_DRV went low\n");
    if (!wait(100)) return;
    tag(pf(!hw_latch_on()), "U8");
    con_printf("the latch stays off once cleared\n");
    sup_test_end();
}

/* ---------------------------------------------------------------- the three lights */
static void lights(void)
{
    yesno("D3", ask("Is the green light D3 (PWR) on? y/n: "), "green PWR light");
    if (stopped) return;
    sup_test_begin();
    sup_test_red(true);
    yesno("D4", ask("Is the red light D4 on now? y/n: "), "red light, from the firmware");
    sup_test_red(false);
    if (stopped) return;
    hw_latch_arm();     /* both set points are 0, so J2 stays at 0 V while the yellow light shows */
    yesno("D12", ask("Is the yellow light D12 (ON) on now? y/n: "), "yellow ON light, driven by the latch");
    sup_test_end();
}

/* ---------------------------------------------------------------- the output, nothing on J2 */
static void output_no_load(void)
{
    char a[16], b[16], c[16];
    const char *ans = ask("Next the output goes on, up to 5.0 V. Is J2 empty (nothing connected)? y/n: ");
    if (stopped) return;
    if (!yes(ans)) {
        tag("SKIP", "Q1, Q2, U7A, Q3, SW2");
        con_printf("output steps not run (J2 not empty)\n");
        return;
    }
    static const float steps[] = {0.5f, 2.5f, 5.0f};
    sup_set_i(0.100f);
    for (unsigned k = 0; k < 3; k++) {
        sup_set_v(steps[k]);
        if (k == 0) {
            const char *err = sup_on();
            if (err) {
                tag("FAIL", "Q1, U8");
                con_printf("the output would not switch on: %s\n", err);
                return;
            }
        }
        if (!wait(500)) return;
        if (sup_mode() != M_ON) {
            tag("FAIL", "Q1, Q2, U7A");
            con_printf("the output went off at %s V: %s\n", fmt_f(a, steps[k], 1), sup_off_text(sup_off_reason()));
            return;
        }
        float v = meas.vout, tol = v_tol(steps[k]);
        acc("Q1, Q2, U7A", fabsf(v - steps[k]), tol, cal_volts_done());
        con_printf("asked %s V, reads %s V (within %s V%s)\n", fmt_f(a, steps[k], 3), fmt_f(b, v, 3),
                   fmt_f(c, tol, 3), cal_volts_done() ? "" : "; 'cal v' brings it to 1 % + 10 mV");
    }
    range("Q3, R29", "standing load at 5 V (what the board itself draws from OUT)",
          meas.isense_v / ISENSE_V_PER_A * 1000.0f, 5.0f, 16.0f, "mA", 1);
    tag("INFO", "U7");
    con_printf("DRIVE %s V at 5.0 V with no load; +6V %s V\n", fmt_f(a, meas.drive, 2), fmt_f(b, meas.v6, 2));

    uint32_t t0 = hw_ms();
    sup_off();
    while (sup_vout_now() > 0.5f && hw_ms() - t0 < 300u) background();
    uint32_t dt = hw_ms() - t0;
    tag(pf(dt <= 50u), "Q3, D6");
    con_printf("'off' from 5 V: the output is under 0.5 V after %u ms (50 at most)\n", dt);

    if (!wait(200)) return;
    sup_set_v(1.0f);
    sup_set_i(0.050f);
    const char *err = sup_on();
    if (err) {
        tag("FAIL", "SW2");
        con_printf("could not switch on for the button test: %s\n", err);
        return;
    }
    con_puts("The output is on at 1.0 V. Press the OFF button (SW2) now, or type skip: ");
    t0 = hw_ms();
    bool skipped = false;
    while (sup_mode() == M_ON && hw_ms() - t0 < 60000u) {
        background();
        char *l;
        if (con_line(&l)) {
            if (is_stop(l)) stopped = true;
            skipped = true;
            con_line_done();
            break;
        }
    }
    con_puts("\r\n");
    if (stopped) return;
    if (skipped) {
        tag("SKIP", "SW2");
        con_printf("button test skipped\n");
    } else if (sup_mode() == M_ON) {
        tag("WARN", "SW2");
        con_printf("the output stayed on for 60 s (no press?)\n");
    } else {
        bool ok = sup_off_reason() == OFF_EXT && !hw_latch_on();
        tag(pf(ok), "SW2");
        con_printf("the button switched the output off through the latch, and it stays off\n");
    }
    sup_off();
}

/* ---------------------------------------------------------------- the output into a resistor */
static void output_load(void)
{
    char a[16], b[16], c[16], d[16];
    const char *ans = ask("Next a resistor across J2: 2 to 40 ohm, 0.25 W or more (on for about 2 s; 10 ohm is "
                          "best). Connect it and type its value in ohms (measured, if you can), or skip: ");
    if (stopped) return;
    float r;
    /* 2 ohm works too (board 1 had one): the leads and J2's screws then add a few per cent to V / R, inside the
     * pre-calibration tolerance, and Q1 carries about 1 W for under a second */
    if (!parse_f(ans, &r) || r < R_LOAD_MIN || r > R_LOAD_MAX) {
        tag("SKIP", "U6, U7B, D8, U8");
        con_printf("load steps not run\n");
        return;
    }
    /* about 0.2 A (less with a high resistor) held at a set voltage: the current read-back against V / R */
    float vt = load_volts(0.200f, r);
    sup_set_i(0.300f);
    sup_set_v(vt);
    const char *err = sup_on();
    if (err) {
        tag("FAIL", "Q1");
        con_printf("the output would not switch on: %s\n", err);
        return;
    }
    if (!wait(700)) goto done;
    float v = meas.vout, i = meas.iload, want = v / r;
    if (sup_mode() != M_ON || i < 0.02f) {
        tag("FAIL", "U6");
        con_printf("no current read with the resistor on J2 (%s A, %s V): is it connected?\n", fmt_f(a, i, 4),
                   fmt_f(b, v, 3));
        if (sup_mode() != M_ON) con_printf("the output went off: %s\n", sup_off_text(sup_off_reason()));
        goto done;
    }
    float tol = i_tol(want), err_i = fabsf(i - want);
    tag(err_i <= tol ? "PASS" : err_i <= 0.06f * want + 0.010f ? "WARN" : "FAIL", "U6, R23");
    con_printf("current read-back %s A against V / R = %s A (within %s A; a WARN can be the resistor's own "
               "tolerance)\n", fmt_f(a, i, 4), fmt_f(b, want, 4), fmt_f(c, tol, 4));
    tag(pf(fabsf(v - vt) <= v_tol(vt) + 0.02f), "Q1, U7A");
    con_printf("holds %s V at %s A (asked %s V)\n", fmt_f(a, v, 3), fmt_f(b, i, 3), fmt_f(c, vt, 3));
    range("U2", "+6V with the load on", meas.v6, 5.8f, 6.2f, "V", 2);

    /* the current limit at 0.100 A, held (the timed trip paused for this step only). It is lowered while the load
     * draws more, as a user would: 0.1.3 and earlier tripped here on the over-current check (board 1, 2026-12-12) */
    sup_hold_limit_trip(true);
    sup_set_i(0.100f);
    sup_set_v(0.25f * r > 5.0f ? 5.0f : 0.25f * r);
    if (!wait(500)) goto done;
    i = meas.iload;
    v = meas.vout;
    bool lim = meas.limiting;
    if (sup_mode() == M_ON) acc("U7B, D8", fabsf(i - 0.100f), i_tol(0.100f), cal_amps_done());
    else tag("FAIL", "U7B, D8");
    con_printf("limit 0.100 A holds at %s A, the output at %s V (within %s A%s)\n", fmt_f(a, i, 4), fmt_f(b, v, 3),
               fmt_f(c, i_tol(0.100f), 4), cal_amps_done() ? "" : "; 'cal i' brings it to 2 % + 5 mA");
    if (sup_mode() != M_ON) con_printf("the output went off: %s\n", sup_off_text(sup_off_reason()));
    tag(pf(lim), "U5");
    con_printf("the firmware sees the limit (the red light blinks)\n");
    sup_off();
    sup_hold_limit_trip(false);
    if (!wait(300)) goto done;

    /* the timed trip: held at the limit, the output must go off within 50 ms and stay off */
    settings.trip_ms = TRIP_MS_DEFAULT;
    err = sup_on();
    if (err) {
        tag("FAIL", "U8");
        con_printf("could not switch on for the trip test: %s\n", err);
        goto done;
    }
    uint32_t t0 = hw_ms();
    while (sup_mode() == M_ON && hw_ms() - t0 < 500u) background();
    if (sup_mode() == M_TRIPPED && sup_off_reason() == OFF_LIMIT) {
        uint32_t dt = sup_on_to_trip_ms();
        tag(pf(dt <= 50u), "U8, D14");
        con_printf("at the limit for %u ms: off after %u ms (50 at most); the red light stays on\n",
                   (unsigned)settings.trip_ms, dt);
    } else {
        tag("FAIL", "U8, D14");
        con_printf("no timed trip within 500 ms (state %d, %s)\n", sup_mode(), sup_off_text(sup_off_reason()));
    }
    if (!wait(300)) goto done;
    tag(pf(!hw_latch_on() && meas.vout < 0.3f), "U8");
    con_printf("after the trip the output stays off (%s V)\n", fmt_f(d, meas.vout, 3));
done:
    sup_hold_limit_trip(false);
    sup_off();
}

static void bench_only(void)
{
    static const char *const lines[] = {
        "U9: the hardware over-current (0.62 A) and over-temperature (about 88 C) trips: bench tests, once a board",
        "Q6, D13: -3 V through 100 ohm on J2 with the output on switches it off: bench test",
        "D5: 5 V fed into J2 with the output off draws under 15 mA from it: bench test",
        "D11: a reset with the output on switches it off: type 'on', then 'reset', and watch the yellow light",
        "Q4, Q5, D7, D9: overshoot when a short at 5 V is released, under 0.3 V: bench test (a scope)",
        "F1, FB1: VBUS_F and +6V drops at full load: a meter on TP3 and TP4",
    };
    for (unsigned k = 0; k < sizeof lines / sizeof lines[0]; k++) con_printf("[INFO] %s\n", lines[k]);
}

void selftest(bool quick)
{
    float v0 = settings.v_set, i0 = settings.i_set;
    uint32_t t0 = settings.trip_ms;
    n_pass = n_fail = n_warn = 0;
    stopped = false;
    sup_off();
    con_printf("demo5v self-test, firmware %s%s. Type stop at any time: the output goes off and the test ends.\n",
               FW_VERSION, quick ? " (quick: output off, no questions)" : "");
    if (wait(400)) part_checks_off();
    if (!quick) {
        if (!stopped) lights();
        if (!stopped) output_no_load();
        if (!stopped) output_load();
    }
    sup_test_end();
    sup_hold_limit_trip(false);
    sup_off();
    settings.v_set = v0;
    settings.i_set = i0;
    settings.trip_ms = t0;
    if (stopped) con_printf("self-test stopped; the output is off\n");
    else bench_only();
    con_printf("self-test finished: %d passed, %d failed, %d to look at\n", n_pass, n_fail, n_warn);
}
