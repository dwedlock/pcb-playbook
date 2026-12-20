// The reset test (key w after a run; review finding 6, project rule "a defined off state at power-up and reset").
// It turns the target supply on at 3.3 V and the bench supply on at 5 V with nothing on the socket, then resets the S3
// two ways: the RESET button, and a forced task watchdog (a software restart). The S3 cannot watch its own reset, so
// each step is kept in NVS and the next start-up reports it: what the expanders and the DAC still held when the
// start-up began, how soon the boot code wrote everything off, and what the two supplies read 10 s after the start.
// The corrected rev A turns the outputs off in hardware: the S3's EN low (RESET, power-up) pulls EXP_RST_N low through
// D48, and the watchdog U60 does the same when the kicks stop, so both expanders and the I2C switch reset and every
// control becomes an input that its pull resistor holds off. The DAC keeps its codes (it has no reset pin), but with
// the converters' EN lines off they switch nothing on. A software restart leaves EN high: the boot code writes the off
// state (or U60 fires first, 1.12 to 2.24 s after the last kick). RESET with BACK held (download mode) needs no step of
// its own: the RESET press resets the expanders at once, and with no code running U60 keeps resetting them.
#include <Preferences.h>
#include <esp_system.h>
#include <esp_task_wdt.h>
#include "bringup.h"

static const char *NS = "cs_probe";

static int nv_step(bool *bench, String *txt, int *bad, int *chk) {
    Preferences nv;
    if (!nv.begin(NS, true)) return 0;
    int step = nv.getInt("rst_step", 0);
    *bench = nv.getBool("rst_bn", false);
    *txt = nv.getString("rst_txt", "");
    *bad = nv.getInt("rst_bad", 0);
    *chk = nv.getInt("rst_chk", 0);
    nv.end();
    return step;
}

static void nv_save(int step, bool bench, const String &txt, int bad, int chk) {
    Preferences nv;
    if (!nv.begin(NS, false)) return;
    nv.putInt("rst_step", step);
    nv.putBool("rst_bn", bench);
    nv.putString("rst_txt", txt);
    nv.putInt("rst_bad", bad);
    nv.putInt("rst_chk", chk);
    nv.end();
}

static void nv_clear() {
    Preferences nv;
    if (!nv.begin(NS, false)) return;
    nv.remove("rst_step");
    nv.remove("rst_bn");
    nv.remove("rst_txt");
    nv.remove("rst_bad");
    nv.remove("rst_chk");
    nv.end();
}

static const char *reason_name(esp_reset_reason_t r) {
    switch (r) {
        case ESP_RST_POWERON: return "power-on or RESET (EN)";
        case ESP_RST_EXT: return "external reset";
        case ESP_RST_SW: return "software restart";
        case ESP_RST_PANIC: return "panic";
        case ESP_RST_INT_WDT: return "interrupt watchdog";
        case ESP_RST_TASK_WDT: return "task watchdog";
        case ESP_RST_WDT: return "other watchdog";
        case ESP_RST_BROWNOUT: return "brown-out";
        case ESP_RST_DEEPSLEEP: return "deep-sleep wake";
        default: return "other";
    }
}

static void everything_off() {
    bench_off();
    vio_off();
    String r;
    if (rp_alive()) rp_cmd("SAFE", &r);
}

// the supplies on for the next reset: the target supply at 3.3 V (must read 3.0-3.6 V on U44), then the bench at 5 V
static bool arm(bool want_bench, bool *bench_on, String *why) {
    *bench_on = false;
    if (!vio_on(3300)) {
        *why = g_dac_ok ? "the target supply did not take 3.3 V (DAC channel C or the expander " REF_U_EXP ")"
                        : "the DAC's power-up codes are not stored (run the tests and answer dac_codes first)";
        return false;
    }
    delay(300);
    float v = ina_bus_v(ADDR_U_VT_INA);
    if (v < 3.0f || v > 3.6f) {
        vio_off();
        *why = String("the target supply reads ") + String(v, 2) + " V on " REF_U_VT_INA " (want 3.3 V)";
        return false;
    }
    *bench_on = want_bench && bench_on_for_reset(5.0f);
    return true;
}

// what U55, U29 and the DAC held when this start-up began, before safe_at_boot() wrote them off. *hw: both expanders
// at their power-on values (reset in hardware); *left_on: a supply control still on
static String found_at_start(bool bench, bool *hw, bool *left_on) {
    const int *a = g_exp_boot[0], *b = g_exp_boot[1];
    *hw = *left_on = false;
    String dac = g_dac_boot[0] >= 0 ? String("; DAC A (bench volts) code ") + g_dac_boot[0] +
                                          " (it keeps its code; with EN off it switches nothing)" : String();
    if (a[0] < 0 || b[0] < 0) return String(a[0] < 0 ? REF_U_EXP : REF_U_EXP2) + " not read at start-up" + dac;
    if (a[0] == 0xFF && a[1] == 0xFF && b[0] == 0xFF && b[1] == 0xFF) {
        *hw = true;
        return REF_U_EXP " and " REF_U_EXP2 " at their power-on values (reset in hardware)" + dac;
    }
    String on;
    if (a[0] == 0x00 && (a[1] >> EXP_VT_EN_REQ & 1)) on += " VT_EN_REQ";
    if (a[0] == 0x00 && (a[1] >> EXP_BN_EN_REQ & 1)) on += " BN_EN_REQ";
    if (a[0] == 0x00 && (a[1] >> EXP_BN_BAT_REQ & 1)) on += " BN_BAT_REQ";
    if (b[0] == EXP2_CONFIG && (b[1] >> EXP2_BN_EN & 1)) on += " BN_EN";
    if (!on.length()) return String(REF_U_EXP " config 0x") + String(a[0], HEX) + " out 0x" + String(a[1], HEX) + ", " +
                             REF_U_EXP2 " config 0x" + String(b[0], HEX) + " out 0x" + String(b[1], HEX) +
                             (bench ? "" : " (bench not on)") + ": nothing left on" + dac;
    *left_on = true;
    return String("still on at start-up:") + on + dac;
}

[[noreturn]] static void force_task_wdt() {
    Serial.println("Step 2: this task stops feeding the task watchdog now; the S3 resets in about 2 s.");
    Serial.flush();
    delay(100);
    esp_task_wdt_config_t cfg = {.timeout_ms = 2000, .idle_core_mask = 1, .trigger_panic = true};
    if (esp_task_wdt_reconfigure(&cfg) != ESP_OK) esp_task_wdt_init(&cfg);
    esp_task_wdt_add(NULL);
    for (;;) delay(10);                         // no esp_task_wdt_reset(): the watchdog fires
}

// wait for the person to reset the S3; returns only if they do not (the reset never returns)
static void wait_for_reset(uint32_t ms) {
    uint32_t t0 = millis();
    while (millis() - t0 < ms) {
        rp_keepalive();                         // the kicks go on: U60 must not turn the supplies off before the reset
        if (Serial.available() && (Serial.peek() == 's' || Serial.peek() == 'S')) {
            Serial.read();
            return;
        }
        delay(20);
    }
}

static void finish(const String &txt, int bad, int chk, const char *extra) {
    nv_clear();
    everything_off();
    res_t r = bad ? R_FAIL : chk ? R_CHECK : R_PASS;
    result(T_RESET_OFF, r, "%s%s", txt.c_str(), extra);
    Serial.println("Reset test done. Keys: r = run the tests, w = reset test again.");
}

void reset_test_start() {
    if (!exp_ready() || !rp_alive()) {
        Serial.println("The reset test needs the expanders and the RP2350 up: run the tests ('r') first.");
        return;
    }
    if (ask("Reset test: nothing on the probe header or the bench socket. It turns the target supply on at 3.3 V and "
            "the bench supply on at 5 V, then resets the S3 twice (RESET " REF_SW_S3_RST ", then a forced watchdog "
            "restart). Go?", 120000) != 1) {
        result(T_RESET_OFF, R_SKIP, "not started");
        return;
    }
    bool bench = false;
    String why;
    if (!arm(true, &bench, &why)) {
        result(T_RESET_OFF, R_SKIP, "%s", why.c_str());
        return;
    }
    String txt = bench ? "" : "bench not on (no stored bench_first line): target supply only; ";
    nv_save(1, bench, txt, 0, 0);
    say("Step 1: press RESET (%s) now. (s = skip)", REF_SW_S3_RST);
    wait_for_reset(60000);
    nv_clear();
    everything_off();
    result(T_RESET_OFF, R_SKIP, "RESET not pressed within 60 s");
}

bool reset_test_resume() {
    bool bench = false;
    String txt;
    int bad = 0, chk = 0;
    int step = nv_step(&bench, &txt, &bad, &chk);
    if (step < 1 || step > 2) {
        if (step) nv_clear();                   // a step 3 left by an older image: not run any more
        return false;
    }
    nv_clear();                                 // a crash from here on must not loop: re-armed below for the next step
    esp_reset_reason_t why = esp_reset_reason();
    uint32_t safe_ms = g_safe_us / 1000;
    Serial.printf("\n==== reset test: start-up after step %d (%s) ====\n", step, reason_name(why));
    bool bus = exp_ready();                     // setup() wrote the off state and set the expanders up (wd_start)
    rp_link_begin();
    String r;
    if (rp_alive()) rp_cmd("SAFE", &r);          // the RP2350 is not reset with the S3: its own outputs off too
    bool hw = false, left_on = false;
    String found = found_at_start(bench, &hw, &left_on);
    while (millis() < 10000) {                  // slow outputs: the bench output falls through R87 alone
        rp_keepalive();
        delay(50);
    }
    float vt = ina_bus_v(ADDR_U_VT_INA), vb = ina_bus_v(ADDR_U_BN_INA);
    bool vt_off = vt >= 0 && vt < 0.3f, vb_off = !bench || (vb >= 0 && vb < 0.5f);
    static const char *NAME[3] = {"", "RESET", "task watchdog (software restart)"};
    String line = String(step) + " " + NAME[step] + " (" + reason_name(why) + "): " + found + "; " +
                  (g_safe_ok ? String("off confirmed ") + safe_ms + " ms into the app" : String("off not confirmed")) +
                  "; at 10 s VIO " + String(vt, 2) + " V" + (bench ? String(", bench ") + String(vb, 2) + " V" : String()) +
                  "; ";
    int bit = 1 << step;
    if (!bus) {
        bad |= bit;
        line += "the expanders did not answer after the start; ";
    }
    if (!g_safe_ok) {
        bad |= bit;
        line += "the start-up off writes did not all read back (DAC A to 0, " REF_U_EXP2 " and " REF_U_EXP " all inputs, "
                "the DAC's safe codes); ";
    }
    if (!vt_off || !vb_off) {
        bad |= bit;
        line += "a supply was still on 10 s after the start; ";
    }
    if (step == 1) {
        if (!hw && g_exp_boot[0][0] >= 0 && g_exp_boot[1][0] >= 0) {   // EN low resets both expanders (D48)
            bad |= bit;
            line += "RESET did not reset the expanders in hardware (" REF_D_EXP_RST ", EXP_RST_N, the TCA6408As' RESET pins); ";
        } else if (!hw) {
            bad |= bit;
            line += "the start-up registers were not read, so the hardware reset is not shown; ";
        }
        if (why != ESP_RST_POWERON && why != ESP_RST_EXT) {
            chk |= bit;
            line += "the S3 reports another reset than RESET: was RESET pressed?; ";
        }
    } else {
        if (hw)
            line += REF_U_WD " reset the expanders before the boot code ran (the restart took over 1.12 s): fine; ";
        else if (!left_on) {
            chk |= bit;                         // a software restart keeps the expanders as they were: on
            line += "nothing was on at start-up: check this was the restart asked for; ";
        }
        if (left_on && g_safe_ok && safe_ms > 1500) {
            chk |= bit;
            line += "the boot code took over 1.5 s to write the off state; ";
        }
    }
    if (why == ESP_RST_BROWNOUT) {
        chk |= bit;
        line += "brown-out: the supply dipped; ";
    }
    Serial.printf("  %s\n", line.c_str());
    txt += line;
    if (step == 2) {
        finish(txt, bad, chk, "");
        return true;
    }
    if (bad & bit) {
        finish(txt, bad, chk, "stopped after a failed step");
        return true;
    }
    String err;
    bool bn2 = false;
    if (!arm(bench, &bn2, &err)) {
        finish(txt, bad, chk, (String("stopped: ") + err).c_str());
        return true;
    }
    nv_save(2, bn2, txt, bad, chk);
    force_task_wdt();
}
