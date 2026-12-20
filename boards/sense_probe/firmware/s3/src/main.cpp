// cs_probe rev A bring-up firmware, ESP32-S3 side: runs every test in gen_tests.h (the RP2350's through the link),
// prints a RESULT line per test and, at the end, every part on the board with its result (gen_parts.h).
// Console: the S3's native USB on the own USB-C (J1), 115200. Press r on the console (or hold OK for 2 s) to run again,
// b to load the RP2350's image over USB, w for the reset test (it resets the S3 on purpose and reports at the next start).
// Between runs the board is in bench mode (app.cpp): live readings on a Wi-Fi page, read-only.
#include <stdarg.h>
#include <Wire.h>
#include "bringup.h"
#include "gen_parts.h"

static res_t g_res[T_COUNT];
static String g_detail[T_COUNT];
float g_vsys_v = -1;

static const char *RES_NAME[] = {"-", "PASS", "FAIL", "SKIP", "CHECK"};

void result(int test, res_t r, const char *fmt, ...) {
    char buf[400];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    g_res[test] = r;
    g_detail[test] = buf;
    uint32_t seen = wd_resets_seen();
    if (seen != g_wd_noted) {                  // the kick task found the expanders reset and put every output off
        Serial.printf("NOTE watchdog: %u expander reset(s) by " REF_U_WD " during this test; every output was turned off "
                      "(the main task stalled for 8 s, or the watchdog fired before its 1.12 s)\n",
                      (unsigned)(seen - g_wd_noted));
        g_wd_noted = seen;
    }
    Serial.printf("RESULT %s %s %s\n", TEST_ROWS[test].id, RES_NAME[r], buf);
}

res_t result_of(int test) { return g_res[test]; }

void lcd_status(const char *text);
void lcd_summary(int pass, int fail, int skip, int check, const char *fails);

static void header() {
    Serial.println();
    Serial.println("==== cs_probe rev A bring-up ====");
    Serial.printf("tests %d, parts %d. Answer questions with OK (yes) / BACK (no), or y / n / s (skip) here.\n",
                  (int)T_COUNT, (int)PART_ROW_COUNT);
    Serial.println("Before you start: battery fitted, console on the own USB-C (J1); nothing on the probe header, the "
                   "meter, pen, Qwiic, Lepton or bench sockets, USB-C IN and OUT empty; the RP2350 bring-up image "
                   "loaded (README); any debug probe off the SWD pads. The bench supply steps ask for a lab supply "
                   "(5 V, 1 A limit) on USB-C IN through a breakout, a 10 ohm 5 W load (8 to 40 ohm will do) and a scope when they come up.");
}

static void report() {
    int n[5] = {0};
    String fails;
    Serial.println();
    Serial.println("==== tests ====");
    for (int t = 0; t < T_COUNT; t++) {
        n[g_res[t]]++;
        Serial.printf("%-5s %-15s %s%s%s\n", RES_NAME[g_res[t]], TEST_ROWS[t].id, TEST_ROWS[t].title,
                      g_detail[t].length() ? " :: " : "", g_detail[t].c_str());
        if (g_res[t] == R_FAIL) {
            if (fails.length()) fails += ", ";
            fails += TEST_ROWS[t].id;
        }
    }
    // parts: FAIL if any test covering it failed, CHECK if one needs a look, PASS if all its tests passed,
    // SKIP if one was skipped (or not run); parts no firmware test reaches show "look"
    static const char *KIND[] = {"direct", "indirect", "rail", "not tested", "not fitted"};
    int pn[6] = {0};
    Serial.println();
    Serial.println("==== parts (result, part, value, coverage, tests) ====");
    for (size_t i = 0; i < PART_ROW_COUNT; i++) {
        const part_row_t &p = PART_ROWS[i];
        const char *st;
        if (p.kind >= 3) {
            st = p.kind == 3 ? "look" : "dnp";
        } else {
            // a skipped optional test (a bench step with extra kit) does not make a part SKIP when one of its
            // other tests ran
            bool any_fail = false, any_check = false, any_skip = false, any_req = false, req_skip = false;
            for (int t = 0; t < T_COUNT; t++) {
                if (!(p.tests >> t & 1)) continue;
                any_fail |= g_res[t] == R_FAIL;
                any_check |= g_res[t] == R_CHECK;
                bool sk = g_res[t] == R_SKIP || g_res[t] == R_NONE;
                any_skip |= sk;
                if (!TEST_ROWS[t].optional) {
                    any_req = true;
                    req_skip |= sk;
                }
            }
            bool skip = any_req ? req_skip : any_skip;
            st = any_fail ? "FAIL" : any_check ? "CHECK" : skip ? "SKIP" : "PASS";
        }
        int k = !strcmp(st, "PASS") ? 0 : !strcmp(st, "FAIL") ? 1 : !strcmp(st, "CHECK") ? 2 : !strcmp(st, "SKIP") ? 3
              : !strcmp(st, "look") ? 4 : 5;
        pn[k]++;
        String tl;
        for (int t = 0; t < T_COUNT; t++)
            if (p.tests >> t & 1) {
                if (tl.length()) tl += ",";
                tl += TEST_ROWS[t].id;
            }
        Serial.printf("%-5s %-5s %-24s %-10s %s\n", st, p.ref, p.value, KIND[p.kind], tl.c_str());
    }
    Serial.println();
    Serial.printf("TESTS: %d pass, %d fail, %d check, %d skip\n", n[R_PASS], n[R_FAIL], n[R_CHECK], n[R_SKIP] + n[R_NONE]);
    Serial.printf("PARTS: %d pass, %d fail, %d check, %d skip, %d to look at, %d not fitted\n", pn[0], pn[1], pn[2],
                  pn[3], pn[4], pn[5]);
    Serial.println(n[R_FAIL] == 0 && n[R_CHECK] == 0
                       ? "ALL TESTS RUN PASSED. After all tests pass: conformal-coat the board (mask connectors, buttons, "
                         "test pads, antennas and RF parts)."
                       : "Look at each FAIL and CHECK line above; the part list shows which parts each one covers.");
    Serial.println("Keys: r = run again (or hold OK 2 s), b = RP2350 USB boot to load its image, w = reset test (after a "
                   "run).");
    Serial.println("==== end ====");
    lcd_summary(n[R_PASS], n[R_FAIL], n[R_SKIP] + n[R_NONE], n[R_CHECK], fails.c_str());
}

static void test_s3_chip() {
    String model = ESP.getChipModel();
    uint32_t flash = ESP.getFlashChipSize(), psram = ESP.getPsramSize();
    String bad;
    if (model != "ESP32-S3") bad += "chip " + model + "; ";
    if (flash != 16u * 1024 * 1024) bad += String("flash ") + flash / 1024 / 1024 + " MB; ";
    if (psram < 7u * 1024 * 1024) bad += String("PSRAM ") + psram / 1024 + " kB; ";
    if (bad.length())
        result(T_S3_CHIP, R_FAIL, "%s(expected ESP32-S3-WROOM-1-N16R8 " REF_U_S3 ": 16 MB flash, 8 MB PSRAM)", bad.c_str());
    else
        result(T_S3_CHIP, R_PASS, "%s rev %d, %u MHz, 16 MB flash, %u kB PSRAM; running, so 3V3 (" REF_U_3V3 ") is up",
               model.c_str(), ESP.getChipRevision(), (unsigned)ESP.getCpuFreqMHz(), (unsigned)(psram / 1024));
}

// Every output back to its off state at the end of a run (each test also cleans up after itself); the screen stays on.
static void all_off() {
    if (exp_ready()) {
        bench_off();
        for (int bit : {EXP_QW_EN, EXP_VT_EN_REQ, EXP_PU_EN, EXP_RFDET_EN, EXP_USB_SEL}) exp_set(bit, false);
        exp2_set(EXP2_LEP_CS_N, true);
    }
    if (rp_alive()) {
        String r;
        rp_cmd("SAFE", &r);
    }
}

// bench_only ('e' on the console): the I2C group (expanders, DAC codes, bench parts), the RP2350 link and the bench
// supply tests, nothing else: no screen, button, radio or optional questions on the way to the bench questions.
static void run_all(bool bench_only = false) {
    app_pause();           // the tests own the board: the Wi-Fi page says "busy" and keeps its last readings
    for (int t = 0; t < T_COUNT; t++) {
        g_res[t] = R_NONE;
        g_detail[t] = "";
    }
    header();
    if (bench_only) {
        Serial.println("Bench supply tests only.");
        tests_i2c();
        rp_link_begin(3);
        tests_bench();
    } else {
    test_s3_chip();
    tests_s3_pins();       // first: before any bus is set up, so every pin is still an input
    tests_i2c();
    tests_ui();            // screen, buttons, LED: from here on questions show on the screen too
    tests_radios();
    tests_rp();
    tests_supplies();      // RF detector, target supply, probe pull-ups, buzzer
    tests_ports();         // Qwiic port, Lepton data path (no accessory plugged in)
    tests_bench();         // bench supply: asks for a source, a load and a scope
    tests_optional();      // extra bench steps: probe loopback, pass-through, J3 cut-off, charging, pen, accessories,
                           // meter zero with the leads shorted
    }
    all_off();
    result(T_RESET_OFF, R_SKIP, "press w after a run: it resets the S3 on purpose and reports at the next start");
    for (int t = 0; t < T_COUNT; t++)
        if (g_res[t] == R_NONE) result(t, R_SKIP, "not run");
    report();
    app_resume();
}

void setup() {
    safe_at_boot();        // both expanders all inputs, the DAC at its safe codes, no switch channel: everything off
    wd_start();            // expanders set up with every output off (the kick first), then the kick task
    Serial.begin(115200);
    app_begin();           // bench mode's settings only (is a Wi-Fi network saved?); no hardware is touched yet
    uint32_t t0 = millis();
    // give the console time to open; with a Wi-Fi network saved the board is in everyday use and starts at once
    while (!Serial && millis() - t0 < (app_has_wifi() ? 1500u : 8000u)) {
        wd_alive();
        delay(50);
    }
    delay(500);
    // a reset test step was pending: it is reported (before bench mode touches anything), and the keys work as usual
    if (reset_test_resume()) {
        app_resume();
        return;
    }
    if (!app_has_wifi()) run_all();    // a board that has never been set up runs its tests by itself, as before
    else app_resume();                 // in everyday use: straight to bench mode ('r' runs the tests)
}

// 'b' on the console: put the RP2350 in its USB bootloader to load its bring-up image (README). USB-C OUT is switched
// to the RP2350 (the USB switch, expander bit USB_SEL) and RUN is pulsed while the person holds BOOTSEL.
static void rp_usb_boot() {
    if (!exp_ready()) {
        Serial.println("The expander is not up: run the tests once ('r') first.");
        return;
    }
    Serial.println("\nRP2350 USB boot: press and hold BOOTSEL (" REF_SW_BOOTSEL ") now.");
    for (int s = 5; s > 0; s--) {
        Serial.printf("  %d\n", s);
        wd_alive();
        delay(1000);
    }
    exp_set(EXP_USB_SEL, true);
    pinMode(PIN_RP_RUN, OUTPUT);
    digitalWrite(PIN_RP_RUN, LOW);
    delay(50);
    pinMode(PIN_RP_RUN, INPUT);
    Serial.println("Released RUN: let go of BOOTSEL. Connect a PC to USB-C OUT (" REF_J_PT_OUT "); a drive RP2350 appears. "
                   "Copy\ncs_probe_rp.uf2 onto it; the RP2350 restarts by itself. Then 'r' reruns the tests (and switches "
                   REF_J_PT_OUT "\nback to pass-through).");
}

void loop() {
    rp_keepalive();        // also tells the kick task the main task is alive
    if (Serial.available()) {
        int c = Serial.read();
        if (c == '!') {                        // an app command line (Wi-Fi settings): read to the end of the line
            String l = Serial.readStringUntil('\n');
            app_console(l);
            return;
        }
        if (c == 'r' || c == 'R') run_all();
        if (c == 'e' || c == 'E') run_all(true);    // the bench supply tests only
        if (c == 'b' || c == 'B') rp_usb_boot();
        if (c == 'w' || c == 'W') {
            app_pause();                       // the link back at its test speed, the Qwiic port off
            reset_test_start();                // resets the S3 when it goes ahead
            app_resume();
        }
    }
    static uint32_t ok_since = 0;
    if (button_down(PIN_BTN_OK_N)) {
        if (!ok_since) ok_since = millis();
        if (millis() - ok_since > 2000) {
            ok_since = 0;
            while (button_down(PIN_BTN_OK_N)) {
                wd_alive();
                delay(10);
            }
            run_all();
        }
    } else {
        ok_since = 0;
    }
    app_loop();            // one step of the readings round (I2C, the RP2350, the Lepton in turn)
    delay(10);
}
