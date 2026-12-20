// Tests that need both chips: the S3 switches the expanders' controls, sets the target supply from DAC channel C and
// reads the INA226s; the RP2350 drives the probe translators and reads its ADC. Also the watchdog (with VIO on), the
// buzzer, the target supply's floor and its steadiness against the board's load steps (review finding 4, corrections
// C3, C4) and the optional bench steps: probe loopback, pass-through, the USB-C IN cut-offs, charging and the meter zero.
#include <Preferences.h>
#include <WiFi.h>
#include <esp_timer.h>
#include "bringup.h"

static bool rp(const char *fmt, int v = 0, String *reply = nullptr) {
    char cmd[32];
    snprintf(cmd, sizeof cmd, fmt, v);
    String r;
    return rp_cmd(cmd, reply ? reply : &r);
}

// Target supply (U43): Vout = 5.201 V - 2.4375 x VT_SET, VT_SET = DAC C code x 0.5 mV: 1.21875 mV a code (5.2 V at 0,
// 3.3 V at 1560, 1.8 V at 2791, 1.2 V at 3283). Never past the trimmed floor (g_vt_floor, 1.20-1.22 V).
int vt_code(int mv) {
    int c = (int)lroundf((5201 - mv) / 1.21875f);
    return constrain(c, 0, g_vt_floor);
}

static bool vt_write(int code) {               // DAC C, read back with its power-down bits (00: a 1k power-down = 5.2 V)
    uint8_t d[24];
    return dac_set(2, code) && dac_read(d) && dac_reg_ok(d, 2, code);
}

bool vio_set(int mv) { return vt_write(vt_code(mv)); }

bool vio_on(int mv) {
    if (!g_dac_ok || !exp_ready()) return false;   // no supply without the DAC's power-up codes (DESIGN_NOTES)
    if (!vio_set(mv)) return false;                // the set point first, read back, then the converter on
    if (!exp_set(EXP_VT_EN_REQ, true)) return false;
    delay(150);
    return true;
}

void vio_off() {
    exp_set(EXP_VT_EN_REQ, false);
    dac_set(2, g_vt_floor);
}

static void test_rf_detector() {
    if (!rp_alive() || !exp_ready()) {
        result(T_RF_DETECTOR, R_SKIP, "needs the RP2350 and the expander");
        return;
    }
    exp_set(EXP_RFDET_EN, false);
    delay(50);
    int off = rp_adc_mv(0);
    exp_set(EXP_RFDET_EN, true);
    delay(80);
    int on = rp_adc_mv(0);
    exp_set(EXP_RFDET_EN, false);
    if (off < 0 || on < 0) result(T_RF_DETECTOR, R_FAIL, "RP2350 ADC read failed");
    else if (off > 150) result(T_RF_DETECTOR, R_FAIL, "off reads %d mV (switch " REF_U_RF_SW " stuck on, or RFDET_OUT "
                               "shorted)", off);
    else if (on < 900 || on > 1950) result(T_RF_DETECTOR, R_FAIL, "on reads %d mV (" REF_U_RFDET "'s no-signal level is "
                                          "about 1.5 V; a strong signal nearby reads lower)", on);
    else result(T_RF_DETECTOR, R_PASS, "off %d mV, on %d mV (no-signal about 1.5 V)", off, on);
}

static void test_vio() {
    if (!rp_alive() || !exp_ready()) {
        result(T_VIO_SUPPLY, R_SKIP, "needs the RP2350 and the expander");
        return;
    }
    if (!g_dac_ok) {
        result(T_VIO_SUPPLY, R_SKIP, "the DAC's power-up codes are not stored (dac_codes): the supply stays off");
        return;
    }
    String bad, got;
    const int set[3] = {1800, 3300, 5000};
    for (int k = 0; k < 3; k++) {
        bool ok = k == 0 ? vio_on(set[k]) : vio_set(set[k]);
        if (!ok) {
            vio_off();
            result(T_VIO_SUPPLY, R_FAIL, "DAC channel C did not read back code %d for %d mV (" REF_U_BN_DAC ")",
                   vt_code(set[k]), set[k]);
            return;
        }
        delay(150);
        float vin = ina_bus_v(ADDR_U_VT_INA);
        int adc = rp_adc_mv(2);
        float vadc = adc * 2 / 1000.0f;        // 100k / 100k divider
        got += String(set[k] / 1000.0f, 1) + " V: INA " + String(vin, 3) + ", ADC " + String(vadc, 3) + "; ";
        if (fabsf(vin * 1000 - set[k]) > set[k] * 0.08f)
            bad += String("set ") + set[k] + " mV, " REF_U_VT_INA " reads " + String(vin, 3) + " V; ";
        if (fabsf(vadc - vin) > 0.05f + vin * 0.04f)
            bad += String("ADC ") + String(vadc, 3) + " V vs " REF_U_VT_INA " " + String(vin, 3) + " V (" REF_R_VIO_MON_T
                   " / " REF_R_VIO_MON_B "); ";
    }
    vio_off();
    delay(1500);
    float after = ina_bus_v(ADDR_U_VT_INA);
    if (after > 2.5f) bad += String("1.5 s after off VIO is still ") + String(after, 2) + " V; ";
    if (bad.length()) result(T_VIO_SUPPLY, R_FAIL, "%s(%s; converter " REF_U_VT ", its feedback " REF_R_VT_FBT " / "
                             REF_R_VT_FBB ", set point " REF_R_VT_INJ " / " REF_R_VT_DAC " / " REF_C_VT_DAC ", pull-up "
                             REF_R_VT_SET_PU ")", bad.c_str(), got.c_str());
    else result(T_VIO_SUPPLY, R_PASS, "%soff falls to %.2f V", got.c_str(), after);
}

static bool ior(int *io, int *la) {
    String r;
    if (!rp("IOR", 0, &r)) return false;
    return sscanf(r.c_str(), "IOR %d %d", io, la) == 2;
}

static void test_probe_pullups() {
    if (!rp_alive() || !exp_ready()) {
        result(T_PROBE_PULLUPS, R_SKIP, "needs the RP2350 and the expander");
        return;
    }
    rp("DIR %d", 0);
    if (!vio_on(3300)) {
        vio_off();
        result(T_PROBE_PULLUPS, R_SKIP, "the target supply did not come on at 3.3 V (vio_supply, dac_codes)");
        return;
    }
    exp_set(EXP_PU_EN, false);
    delay(30);
    int io0 = -1, la0 = -1, io1 = -1, la1 = -1;
    bool ok = ior(&io0, &la0);
    exp_set(EXP_PU_EN, true);
    delay(30);
    ok &= ior(&io1, &la1);
    exp_set(EXP_PU_EN, false);
    vio_off();
    if (!ok) {
        result(T_PROBE_PULLUPS, R_FAIL, "RP2350 did not answer IOR");
        return;
    }
    String bad;
    if (io0 != 0) bad += String("pull-ups off: IO bits 0x") + String(io0, HEX) + " high (should all be low: 1M pull-downs); ";
    if (la0 != 0) bad += String("LA bits 0x") + String(la0, HEX) + " high (LA8 = bit 0); ";
    if (io1 != 0xFF) bad += String("pull-ups on: IO bits 0x") + String(io1, HEX) + " (should be 0xff; switch " REF_U_PU
                            "); ";
    if (la1 != 0) bad += String("LA bits 0x") + String(la1, HEX) + " high with pull-ups on (IO and LA joined?); ";
    if (bad.length()) result(T_PROBE_PULLUPS, R_FAIL, "%s", bad.c_str());
    else result(T_PROBE_PULLUPS, R_PASS, "VIO 3.3 V: IO0-7 low then high with the pull-ups, LA8-15 low");
}

static void test_buzzer() {
    if (!rp_alive()) {
        result(T_BUZZER, R_SKIP, "needs the RP2350");
        return;
    }
    rp("BEEP %d", 300);
    delay(600);
    rp("BEEP %d", 300);
    delay(400);
    int a = ask("Did you hear two beeps?");
    if (a == 1) result(T_BUZZER, R_PASS, "heard");
    else if (a == 0) result(T_BUZZER, R_FAIL, "not heard (" REF_BZ " polarity, switch " REF_Q_BZ " and its gate resistor "
                            REF_R_BZ_G ", the coil resistor " REF_R_BZ ", clamp " REF_D_BZ ")");
    else result(T_BUZZER, R_SKIP, "skipped (or no answer in time)");
}

// ------------------------------------------------------------------------------------------------ VIO and the 3V3 rail
// The floor (C15): the level shifters are specified from 1.2 V and the converter regulates down to 1.2 V, so the
// lowest setting is trimmed on U44 (0x40) to read 1.20-1.22 V: the code is raised from 1.23 V nominal until the
// reading reaches 1.22 V, and stored. Steadiness (review finding 4, corrections C3, C4): the set point now comes from
// the DAC's own reference and the 3V3 converter runs in forced PWM (0x21 P3 high), so VIO should hold within 1 % with
// no trim while Wi-Fi listens (a passive scan: nothing is sent) and the buzzer sounds. 3V3 itself comes from the
// RP2350's ADC, whose reference it is, against the INA226's reading of VIO through the 2:1 VIO_MON divider.
static float rail_3v3(float vio) {
    int mv = rp_adc_mv(2);
    return (mv > 0 && vio > 0) ? vio / 2 * 3.3f / (mv / 1000.0f) : -1;
}

static bool scan_start() {
    WiFi.mode(WIFI_STA);
    WiFi.disconnect();
    return WiFi.scanNetworks(true, false, true, 150) == WIFI_SCAN_RUNNING;   // async, passive, 150 ms a channel
}

static void scan_end() {
    uint32_t t0 = millis();
    while (WiFi.scanComplete() == WIFI_SCAN_RUNNING && millis() - t0 < 4000) {
        wd_alive();
        delay(20);
    }
    WiFi.scanDelete();
    WiFi.mode(WIFI_OFF);
}

struct dist_t { float peak, held, r3; };       // signed largest error of a sample and of a 100 ms mean; 3V3 listening

// One pass, about 2.6 s: the radio listens throughout and the buzzer sounds for 0.5 s from 1 s in. VIO is read every
// 20 ms or so; errors are against ref (the quiet reading).
static dist_t disturb(float ref) {
    dist_t d = {0, 0, -1};
    float hist[5];
    int n = 0;
    bool scanning = scan_start();
    bool beeped = false;
    uint32_t t0 = millis();
    while (millis() - t0 < 2600) {
        uint32_t t = millis() - t0;
        if (!beeped && t > 1000) {
            rp("BEEP %d", 500);
            beeped = true;
        }
        float v = ina_bus_v(ADDR_U_VT_INA);
        if (v < 0) continue;
        if (d.r3 < 0 && t > 600) d.r3 = rail_3v3(v);
        float e = v - ref;
        if (fabsf(e) > fabsf(d.peak)) d.peak = e;
        hist[n++ % 5] = v;
        if (n >= 5) {
            float m = (hist[0] + hist[1] + hist[2] + hist[3] + hist[4]) / 5 - ref;
            if (fabsf(m) > fabsf(d.held)) d.held = m;
        }
        delay(20);
    }
    if (scanning) scan_end();
    else WiFi.mode(WIFI_OFF);
    return d;
}

static float vio_mean(int n = 10) {
    float q = 0;
    int got = 0;
    for (int k = 0; k < n; k++) {
        float v = ina_bus_v(ADDR_U_VT_INA);
        if (v >= 0) {
            q += v;
            got++;
        }
        delay(5);
    }
    return got ? q / got : -1;
}

// the floor: from 1.23 V nominal the code goes up (VIO down) until U44 reads 1.22 V or less; -1 if it never lands in
// 1.20-1.22 V between codes 3150 and 3420
static int trim_floor(float *at) {
    int c = 3283 - 8;                          // about 1.23 V nominal
    if (!vt_write(c)) return -1;
    delay(60);
    float v = vio_mean(4);
    while (v < 1.22f && c > 3150) {            // a board that reads low: back down first
        c -= 2;
        vt_write(c);
        delay(30);
        v = vio_mean(4);
    }
    while (v > 1.22f && c < 3420) {
        c++;
        vt_write(c);
        delay(30);
        v = vio_mean(4);
    }
    *at = v;
    return (v >= 1.20f && v <= 1.22f) ? c : -1;
}

static void test_vio_step() {
    const int T = T_VIO_STEP;
    if (!rp_alive() || !exp_ready()) {
        result(T, R_SKIP, "needs the RP2350 and the expander");
        return;
    }
    if (result_of(T_VIO_SUPPLY) != R_PASS) {
        result(T, R_SKIP, "needs vio_supply");
        return;
    }
    String info, bad;
    // the floor, trimmed and stored
    if (!vio_on(1300)) {
        vio_off();
        result(T, R_FAIL, "the target supply did not come on at 1.3 V");
        return;
    }
    delay(300);
    float at = -1;
    int floor_code = trim_floor(&at);
    if (floor_code < 0) {
        vio_off();
        result(T, R_FAIL, "the lowest setting does not land in 1.20-1.22 V on " REF_U_VT_INA " (last %.3f V): set point "
               REF_R_VT_DAC " / " REF_R_VT_INJ ", feedback " REF_R_VT_FBT " / " REF_R_VT_FBB, at);
        return;
    }
    g_vt_floor = floor_code;
    Preferences nv;
    if (nv.begin("cs_probe", false)) {
        nv.putShort("vt_floor", (int16_t)floor_code);
        nv.end();
    }
    info += String("floor: code ") + floor_code + " (" + (floor_code - 3283 >= 0 ? "+" : "") + (floor_code - 3283) +
            " from nominal) reads " + String(at, 3) + " V, stored; ";
    // steadiness at the floor and at 1.8 V, untrimmed
    bool held = true;
    for (int sp_mv : {0, 1800}) {
        float sp = sp_mv ? sp_mv / 1000.0f : at;
        if (sp_mv) vio_set(sp_mv);
        else vt_write(g_vt_floor);
        delay(300);
        float q = vio_mean();
        float r3q = rail_3v3(q);
        if (fabsf(q - sp) > 0.03f * sp + 0.02f) {
            bad += String(sp, 2) + " V reads " + String(q, 3) + " V quiet; ";
            continue;
        }
        dist_t u = disturb(q);
        char line[220];
        snprintf(line, sizeof line, "%.2f V: quiet %.3f V, it moves %+.1f mV held (%.2f %%), %+.1f mV peak; 3V3 %.3f V "
                 "quiet, %.3f V listening; ", sp, q, u.held * 1000, fabsf(u.held) / q * 100, u.peak * 1000, r3q, u.r3);
        info += line;
        if (fabsf(u.held) > 0.01f * q) held = false;
        if (r3q > 0 && u.r3 > 0 && fabsf(u.r3 - r3q) > 0.01f * r3q) held = false;
    }
    vio_off();
    if (bad.length())
        result(T, R_FAIL, "%s(" REF_U_VT ", set point " REF_R_VT_DAC " / " REF_C_VT_DAC " / " REF_R_VT_INJ ")", bad.c_str());
    else if (!held)
        result(T, R_CHECK, "%sVIO or 3V3 moved more than 1 %% with the radio and the buzzer: is " REF_U_3V3 " in forced "
               "PWM (0x21 P3 high, " REF_R_BB_PS_PU ")?", info.c_str());
    else
        result(T, R_PASS, "%sVIO holds within 1 %% untrimmed and 3V3 is steady (finding 4; C3, C4)", info.c_str());
}

void tests_supplies() {
    test_rf_detector();
    test_vio();
    test_watchdog(result_of(T_VIO_SUPPLY) == R_PASS);
    test_probe_pullups();
    test_buzzer();
    test_vio_step();
}

// ------------------------------------------------------------------------------------------------ optional bench steps
static void test_probe_loop() {
    if (!rp_alive() || !exp_ready()) {
        result(T_PROBE_LOOP, R_SKIP, "needs the RP2350 and the expander");
        return;
    }
    int a = ask("Optional: fit 8 jumpers on the probe header (" REF_J_PROBE "), pin 3-11, 4-12 ... 10-18 (IOn to LA n+8). "
                "Fitted?", 120000);
    if (a != 1) {
        result(T_PROBE_LOOP, R_SKIP, "jumpers not fitted");
        return;
    }
    if (!vio_on(3300)) {
        vio_off();
        result(T_PROBE_LOOP, R_SKIP, "the target supply did not come on at 3.3 V");
        ask("Remove the jumpers, then OK.", 120000);
        return;
    }
    String bad;
    for (int n = 0; n < 8; n++) {
        rp("DIR %d", 1 << n);
        for (int level = 1; level >= 0; level--) {
            rp("IOW %d", level << n);
            delay(2);
            int io = -1, la = -1;
            ior(&io, &la);
            int want = level << n;
            if (la != want) bad += String("IO") + n + (level ? " high" : " low") + ": LA bits 0x" + String(la, HEX) + "; ";
        }
    }
    rp("DIR %d", 0);
    rp("IOW %d", 0);
    vio_off();
    if (bad.length()) result(T_PROBE_LOOP, R_FAIL, "LA8 = bit 0: %s", bad.c_str());
    else result(T_PROBE_LOOP, R_PASS, "all 8 IO channels drive, all 8 LA channels read, both levels, no crosstalk");
    ask("Remove the jumpers, then OK.", 120000);
}

// The FUSB302B (U13) as a plain sink for the pass-through step: Rd on both CC lines, so a USB-C charger on J3 turns
// VBUS on, then each CC line measured. The CC tap (U12) is powered only for this, after Rd is set. FUSB302B registers:
// SWITCHES0 0x02 (PDWN1 bit 0, PDWN2 1, MEAS_CC1 2, MEAS_CC2 3), POWER 0x0B (bandgap, receiver, measure block),
// STATUS0 0x40 (BC_LVL bits 1-0: 0 under 200 mV, 1 default USB, 2 1.5 A, 3 3.0 A; VBUSOK bit 7).
static bool pd_sink_on() {
    bool ok = i2c_write8(ADDR_U_PD, 0x0B, 0x07) && i2c_write8(ADDR_U_PD, 0x02, 0x03);
    return rp("TAP %d", 1) && ok;
}

static int pd_cc_level(int line) {
    i2c_write8(ADDR_U_PD, 0x02, 0x03 | (line == 1 ? 0x04 : 0x08));
    delay(5);
    uint8_t s = 0;
    return i2c_read8(ADDR_U_PD, 0x40, &s) ? (s & 3) : -1;
}

static void pd_sink_off() {
    i2c_write8(ADDR_U_PD, 0x02, 0x00);         // Rd and the measurement off before the tap loses its supply
    rp("TAP %d", 0);
    i2c_write8(ADDR_U_PD, 0x0B, 0x01);         // POWER back to its power-up value
}

static float pt_out_v() { return ina_bus_v(ADDR_U_PT_INA); }

static float pt_out_a() {
    int16_t raw = 0;
    return ina_shunt_raw(ADDR_U_PT_INA, &raw) ? raw * 2.5e-6f / 0.010f : NAN;
}

// Finding 7's guard, in the RP2350's own PT command: the switch is refused while USB-C IN reads above 5.5 V.
static bool pt_refused(String *why) {
    String r;
    bool accepted = rp_cmd("PT 1", &r);
    *why = r;
    bool off = rp_get("PT_EN") == 0;
    if (accepted) rp("PT %d", 0);
    return !accepted && r.startsWith("ERR refused") && off;
}

// The INA226 alert (U11 ALERT on PWR_INT) opening the pass-through, at a low limit with the 10 ohm load: the
// application's 5.5 A limit is the same register with a bigger number (gate B checked the path at 5.5 A).
static String pt_alert_trip() {
    float a = pt_out_a();
    if (isnan(a) || a < 0.2f) return String("load step: only ") + String(a * 1000, 0) + " mA on OUT, skipped; ";
    pinMode(PIN_PWR_INT, INPUT);
    uint16_t lim = (uint16_t)lroundf(a / 2 * 0.010f / 2.5e-6f);
    uint16_t mask = 0;
    i2c_read16be(ADDR_U_PT_INA, 0x06, &mask);   // clear anything latched
    i2c_write16be(ADDR_U_PT_INA, 0x07, lim);
    uint32_t t0 = micros();
    i2c_write16be(ADDR_U_PT_INA, 0x06, 0x8001); // SOL, latched; ALERT pulls PWR_INT low
    long t_alert = -1, t_off = -1;
    while (micros() - t0 < 200000) {
        if (digitalRead(PIN_PWR_INT) == 0) {
            t_alert = micros() - t0;
            rp("PT %d", 0);
            t_off = micros() - t0;
            break;
        }
    }
    if (t_alert < 0) rp("PT %d", 0);
    i2c_read16be(ADDR_U_PT_INA, 0x06, &mask);
    i2c_write16be(ADDR_U_PT_INA, 0x06, 0x0000);
    i2c_write16be(ADDR_U_PT_INA, 0x07, 0x0000);
    delay(50);
    float v_after = pt_out_v();
    char s[220];
    if (t_alert < 0)
        snprintf(s, sizeof s, "load step: %.2f A, alert limit %.2f A, but PWR_INT never went low (" REF_U_PT_INA
                 " ALERT); ", a, a / 2);
    else if (!(mask & 0x0010))
        snprintf(s, sizeof s, "load step: PWR_INT went low but " REF_U_PT_INA "'s alert flag is clear (another part on "
                 "PWR_INT?); ");
    else
        snprintf(s, sizeof s, "load step: %.2f A, alert at %.2f A pulled PWR_INT in %.1f ms, the S3 opened the "
                 "pass-through %.1f ms later, OUT %.2f V 50 ms on; ", a, a / 2, t_alert / 1000.0f,
                 (t_off - t_alert) / 1000.0f, v_after);
    return String(s);
}

// VBUSOK on the FUSB302B (PT_VIN through R237): 1 up, 0 empty, -1 not read
static int vbusok() {
    uint8_t s = 0;
    if (!i2c_read8(ADDR_U_PD, 0x40, &s)) return -1;
    return s >> 7 & 1;
}

// PT_VIN after J3 at a plug-in (C2): the cut-off U58 / Q20 turns on 8 to 46 ms after J3's VBUS comes up, and a Q20
// that has failed short shows no other sign. The RP2350 watches the J3 monitor and raises LINK_IRQ when J3 passes 4 V;
// the S3 times that edge against the FUSB302B's VBUSOK (PT_VIN, through R237 and the D47 clamp). Times are
// esp_timer microseconds (64-bit: micros() wraps). PLUG_OK sets *dly_us, negative when PT_VIN came first.
enum plug_t { PLUG_OK, PLUG_NONE, PLUG_LIVE, PLUG_BAD };

static plug_t plug_in_delay(int64_t *dly_us, float *vin, String *why) {
    String r;
    *vin = -1;
    *dly_us = 0;
    float v0 = pt_vin_v();                     // USB-C IN must be empty before the timing starts
    int ok0 = vbusok();
    if (v0 < 0 || ok0 < 0) {
        *why = v0 < 0 ? "the J3 monitor did not answer (the RP2350's ADC)" : "the FUSB302B " REF_U_PD " did not answer";
        return PLUG_BAD;
    }
    if (v0 > 1.0f || ok0 == 1) {
        *vin = v0;
        *why = String("USB-C IN read ") + String(v0, 2) + " V" + (ok0 == 1 ? " with PT_VIN up" : "") +
               " before the timing started (plugged in early?)";
        return PLUG_LIVE;
    }
    if (!rp_cmd("J3WAIT 20000", &r, 800) || r != "OK") {
        *why = "the RP2350 did not take J3WAIT (" + r + "): is its image current?";
        return PLUG_BAD;
    }
    pinMode(PIN_LINK_IRQ, INPUT_PULLDOWN);
    bool seen_j3 = false, seen_pt = false;
    int64_t t_j3 = 0, t_pt = 0, t0 = esp_timer_get_time();
    while (esp_timer_get_time() - t0 < 21000000) {
        if (!seen_j3 && digitalRead(PIN_LINK_IRQ)) {
            seen_j3 = true;
            t_j3 = esp_timer_get_time();
        }
        if (!seen_pt && vbusok() == 1) {
            seen_pt = true;
            t_pt = esp_timer_get_time();
        }
        if (!seen_j3 && rp_pending()) {        // the RP2350 is done: a rise it raised LINK_IRQ for, or none
            if (digitalRead(PIN_LINK_IRQ)) {   // it holds LINK_IRQ high 2 s after a rise
                seen_j3 = true;
                t_j3 = esp_timer_get_time();
            } else break;
        }
        int64_t now = esp_timer_get_time();
        if (seen_j3 && (seen_pt || now - t_j3 > 1000000)) break;
        if (seen_pt && !seen_j3 && now - t_pt > 200000) break;
    }
    String l;
    rp_line(&l, 22000);                        // "J3 <seen> <mV>" once the RP2350 is done (2: already up at the start)
    pinMode(PIN_LINK_IRQ, INPUT);
    int seen = 0, mv = 0;
    sscanf(l.c_str(), "J3 %d %d", &seen, &mv);
    *vin = mv / 1000.0f;
    if (seen == 2) {
        *why = String("USB-C IN was already at ") + String(*vin, 2) + " V when the RP2350 started timing (plugged in "
               "early?)";
        return PLUG_LIVE;
    }
    if (!seen_j3 && !seen_pt) {
        *why = "nothing plugged in within 20 s";
        return PLUG_NONE;
    }
    if (!seen_j3 && seen == 1)                 // the RP2350's edge came more than 200 ms after PT_VIN
        *why = String("cut-off failed: PT_VIN came up over 200 ms before the J3 monitor passed 4 V (") +
               String(*vin, 2) + " V then): the cut-off " REF_Q_PTI_OVP " shorted, or the monitor " REF_R_PT_MON_T " / "
               REF_R_PT_MON_B " reads low";
    else if (!seen_j3) *why = "PT_VIN came up but the RP2350 saw no rise on the J3 monitor (" REF_R_PT_MON_T " / "
                              REF_R_PT_MON_B ", LINK_IRQ)";
    else if (!seen_pt) *why = "PT_VIN did not follow J3 within 1 s: the cut-off " REF_U_PTI_OVP " / " REF_Q_PTI_OVP
                              " stayed open (its enable " REF_R_PTI_EN ", OV divider " REF_R_PTI_OV_T " / "
                              REF_R_PTI_OV_B ")";
    else {
        *dly_us = t_pt - t_j3;
        return PLUG_OK;
    }
    return PLUG_BAD;
}

// after an early plug-in: USB-C IN empty again (under 1 V, VBUSOK clear) within ms
static bool j3_empty(uint32_t ms) {
    uint32_t t0 = millis();
    do {
        float v = pt_vin_v();
        if (v >= 0 && v < 1.0f && vbusok() == 0) return true;
        rp_keepalive();
        delay(200);
    } while (millis() - t0 < ms);
    return false;
}

static void test_passthrough() {
    const int T = T_PASSTHROUGH;
    if (!rp_alive() || !exp_ready()) {
        result(T, R_SKIP, "needs the RP2350 and the expander");
        return;
    }
    if (ask("Optional: USB pass-through. Have a 5 V source ready for USB-C IN (" REF_J_PT_IN "): a USB-C charger, or the lab "
            "supply at 5.0 V, 1 A limit, through a USB-C breakout. Do not plug it in yet; nothing in USB-C OUT ("
            REF_J_PT_OUT "). OK, then plug it in within 20 s.", 180000) != 1) {
        result(T, R_SKIP, "no source");
        return;
    }
    String bad, info, chk, why;
    pd_sink_on();                              // Rd on: a charger now turns VBUS on
    float vin = -1;
    int64_t dly = 0;
    plug_t pl = plug_in_delay(&dly, &vin, &why);
    if (pl == PLUG_LIVE) {                     // plugged in before the timing started: once more, from empty
        say("%s", why.c_str());
        String early = why;
        if (ask("Unplug USB-C IN and leave it out, then OK. (BACK: carry on without the timing.)", 120000) == 1) {
            if (!j3_empty(10000)) {
                pd_sink_off();
                result(T, R_FAIL, "USB-C IN still reads up 10 s after the unplug (%s): " REF_R_PTIN_BLEED " empties it "
                       "in about 34 ms; the J3 monitor " REF_R_PT_MON_T " / " REF_R_PT_MON_B ", VBUSOK through "
                       REF_R_PD_VBUS, early.c_str());
                return;
            }
            if (ask("Now OK, then plug USB-C IN in within 20 s.", 120000) != 1) {
                pd_sink_off();
                result(T, R_SKIP, "no source");
                return;
            }
            pl = plug_in_delay(&dly, &vin, &why);
            if (pl == PLUG_LIVE) early = why;
        }
        if (pl == PLUG_LIVE) {                 // still up: the rest of the test runs without the timing
            chk += String("plug-in delay not measured: ") + early + "; ";
            pl = PLUG_NONE;
        }
    }
    if (pl == PLUG_NONE && !chk.length()) {
        pd_sink_off();
        result(T, R_SKIP, "%s", why.c_str());
        return;
    }
    if (pl == PLUG_BAD) bad += why + "; ";
    else if (pl == PLUG_OK) {
        float ms = dly / 1000.0f;
        info += String("PT_VIN followed J3 after ") + String(ms, 1) + " ms; ";
        if (dly < 2000)                        // together, or PT_VIN first: nothing held it off
            bad += String("cut-off failed: PT_VIN came up ") + (dly < 0 ? String(-ms, 1) + " ms before" :
                   String(ms, 1) + " ms after") + " J3 passed 4 V (8-46 ms): the cut-off " REF_Q_PTI_OVP " shorted, or "
                   REF_U_PTI_OVP " not in control; ";
        else if (dly < 8000)                   // a slowly rising source shortens the time from 4 V
            chk += String("PT_VIN followed J3 after only ") + String(ms, 1) + " ms (" REF_U_PTI_OVP " waits 8-46 ms): "
                   "repeat with the lab supply already on, through the breakout; ";
        else if (dly > 46000) bad += String("PT_VIN rose ") + String(ms, 1) + " ms after J3 (8-46 ms; " REF_U_PTI_OVP
                                     "'s charge pump, " REF_C_PTI_OVP_CAP "); ";
    }
    delay(800);
    vin = pt_vin_v();
    uint8_t s0 = 0;
    i2c_read8(ADDR_U_PD, 0x40, &s0);
    int cc1 = pd_cc_level(1), cc2 = pd_cc_level(2);
    if (vin > 23.0f || vin < 4.4f) {
        pd_sink_off();
        char w[200];
        snprintf(w, sizeof w, vin > 23.0f ? "USB-C IN reads %.1f V: source too high (findings 2, 17), nothing switched"
                                          : "USB-C IN reads %.2f V: no source, or a charger that saw no Rd (the CC tap "
                                            REF_U_PD_PROT ", " REF_U_PD ")", vin);
        result(T, R_FAIL, "%s%s%s", bad.c_str(), chk.c_str(), w);
        ask("Unplug USB-C IN, then OK.", 120000);
        return;
    }
    info += String("IN ") + String(vin, 2) + " V; ";
    if (!(s0 & 0x80)) bad += "the FUSB302B's VBUSOK is low with VBUS up (PT_VIN through " REF_R_PD_VBUS "); ";
    if (cc1 > 0 && cc2 > 0) bad += String("both CC lines read a pull-up (") + cc1 + ", " + cc2 + "); ";
    else if (cc1 > 0 || cc2 > 0) info += String("the source is on CC") + (cc1 > 0 ? 1 : 2) + " (level " + max(cc1, cc2) +
                                         "); ";
    else info += "no pull-up on either CC line (a lab supply through a breakout has none); ";
    bool refusal = false;
    if (vin > 5.5f) {                          // a source above 5 V: the guard first, then ask for 5 V
        refusal = true;
        if (pt_refused(&why)) info += String("refused at ") + String(vin, 1) + " V; ";
        else bad += String("not refused at ") + String(vin, 1) + " V (" + why + "); ";
        if (ask("USB-C IN is above 5.5 V. Set the source to 5 V now (or BACK to stop here), then OK.", 180000) != 1) {
            pd_sink_off();
            result(T, bad.length() ? R_FAIL : R_CHECK, "%s%s%sthe 5 V steps were not run", bad.c_str(), chk.c_str(),
                   info.c_str());
            ask("Unplug USB-C IN, then OK.", 120000);
            return;
        }
        delay(500);
        vin = pt_vin_v();
        if (vin > 5.5f || vin < 4.4f) {
            pd_sink_off();
            result(T, R_FAIL, "%s%s%sUSB-C IN reads %.2f V, not 5 V", bad.c_str(), chk.c_str(), info.c_str(), vin);
            ask("Unplug USB-C IN, then OK.", 120000);
            return;
        }
    }
    // on and off at 5 V
    if (!rp("PT %d", 1)) bad += "the RP2350 refused PT 1 at 5 V; ";
    delay(100);
    float vout = pt_out_v();
    int fault = rp_get("OUT_FAULT_N");
    rp("PT %d", 0);
    delay(1500);
    float voff = pt_out_v();
    info += String("switch on ") + String(vout, 2) + " V, off " + String(voff, 2) + " V after 1.5 s; ";
    if (fabsf(vout - vin) > 0.3f + vin * 0.05f) bad += String("switch on: OUT reads ") + String(vout, 2) + " V (" REF_U_PT_EF
                                                       ", " REF_Q_PT_DIO " / " REF_Q_PT_HS "); ";
    if (fault == 0) bad += "OUT_FAULT_N low with the switch on (" REF_U_PT_EF " through " REF_Q_PT_FLT "); ";
    // the alert step needs a load on OUT
    if (ask("Optional: the 10 ohm 5 W load on USB-C OUT (" REF_J_PT_OUT ") through a second USB-C breakout, then OK. "
            "BACK skips.", 180000) == 1) {
        rp("PT %d", 1);
        delay(200);
        info += pt_alert_trip();
        rp("PT %d", 0);
    }
    if (!refusal &&
        ask("Optional, lab supply only: take the load off OUT and raise USB-C IN to 9 V, then OK. BACK skips.", 180000) ==
            1) {
        delay(500);
        float v9 = pt_vin_v();
        if (v9 < 5.6f) info += String("IN read only ") + String(v9, 2) + " V, refusal not tried; ";
        else if (v9 > 23.0f) bad += String("IN reads ") + String(v9, 1) + " V: source too high; ";
        else if (pt_refused(&why)) info += String("refused at ") + String(v9, 1) + " V (finding 7); ";
        else bad += String("not refused at ") + String(v9, 1) + " V (" + why + "); ";
    }
    rp("PT %d", 0);
    pd_sink_off();
    if (voff > vin * 0.6f) chk += "OUT still high 1.5 s after off (nothing on OUT to discharge it); ";
    if (bad.length()) result(T, R_FAIL, "%s(%s%s)", bad.c_str(), chk.c_str(), info.c_str());
    else if (chk.length()) result(T, R_CHECK, "%s(%s)", chk.c_str(), info.c_str());
    else result(T, R_PASS, "%s", info.c_str());
    ask("Unplug USB-C IN and OUT, then OK.", 120000);
}

// Findings 2 and 17, correction C2: two cut-offs on USB-C IN. The bench input switch U17 (an LM74900) cuts off at
// 22.4 V (21.4 to 24.0 V); its fault line reaches OUT_FAULT_N through Q7 while it is on. The cut-off at J3 (U58 / Q20)
// opens at 23.06 V (22.59 to 23.53 V) and empties PT_VIN, which the FUSB302B sees (VBUSOK). With the input switch on
// and the converter off, a lab supply on J3 goes up by hand from 20 V. The J3 monitor (x 16) is calibrated against the
// supply's 20.0 V first. Product firmware rule (DESIGN_NOTES): above 23.6 V on the calibrated monitor PT_VIN must be
// empty 150 ms later, or the cut-off has failed ("cut-off failed").
static void test_j3_cutoff() {
    const int T = T_J3_CUTOFF;
    if (!rp_alive() || !exp_ready()) {
        result(T, R_SKIP, "needs the RP2350 and the expanders");
        return;
    }
    if (ask("Optional, lab supply only: USB-C IN cut-offs. Set the supply to exactly 20.0 V with a 0.1 A limit, on USB-C "
            "IN (" REF_J_PT_IN ") through the breakout; nothing on USB-C OUT or the bench socket. Ready?", 180000) != 1) {
        result(T, R_SKIP, "not set up");
        return;
    }
    float raw = 0;
    for (int k = 0; k < 8; k++) raw += pt_vin_v() / 8;
    if (raw < 19.0f || raw > 21.0f) {
        result(T, raw > 21.0f ? R_FAIL : R_SKIP, "USB-C IN reads %.2f V, not 20 V%s", raw,
               raw > 21.0f ? ": source too high, nothing switched" : "");
        return;
    }
    float k_mon = 20.0f / raw;                 // the monitor against the supply's 20.0 V
    if (k_mon < 0.96f || k_mon > 1.04f) {
        result(T, R_FAIL, "the J3 monitor reads %.2f V at 20.0 V: more than 4 %% off (" REF_R_PT_MON_T " / "
               REF_R_PT_MON_B ", the RP2350's ADC)", raw);
        return;
    }
    i2c_write8(ADDR_U_PD, 0x0B, 0x07);         // the FUSB302B's VBUS comparator on (POWER: bandgap, receiver, measure)
    delay(5);
    int st = vbusok();
    if (st != 1) {
        i2c_write8(ADDR_U_PD, 0x0B, 0x01);
        if (st < 0) result(T, R_FAIL, "the FUSB302B " REF_U_PD " did not answer: PT_VIN cannot be watched");
        else result(T, R_FAIL, "PT_VIN is empty at 20 V (VBUSOK low): the cut-off " REF_Q_PTI_OVP " / " REF_U_PTI_OVP
                    " did not turn on");
        return;
    }
    bench_off();
    exp_set(EXP_BN_EN_REQ, true);              // the input switch only: the converter stays off at code 0
    delay(100);
    if (rp_get("OUT_FAULT_N") == 0) {
        bench_off();
        i2c_write8(ADDR_U_PD, 0x0B, 0x01);
        result(T, R_FAIL, "OUT_FAULT_N low at 20 V with only " REF_U_BN_EF " on");
        return;
    }
    say("Raise the supply 0.1 V at a time, about one step a second, to 24.0 V and no higher. The test stops by itself "
        "once USB-C IN is cut off. s on the console stops it.");
    // Each pass reads the monitor and VBUSOK. PT_VIN counts as empty on two good reads in a row; a failed read counts
    // as neither. Past 23.6 V PT_VIN must be empty within 150 ms, so that rule ends every pass above it (no other stop
    // up there: 's' below 23.6 V only).
    float last = 20.0f, u17 = -1, j3 = -1, shown = 20.0f, v_empty = -1;
    bool too_high_said = false, failed = false, stopped = false, lost = false;
    int empty = 0, misses = 0;
    long over_since = -1;
    uint32_t t0 = millis();
    while (millis() - t0 < 240000) {
        if (Serial.available() && tolower(Serial.read()) == 's') stopped = true;
        if (stopped && over_since < 0) break;
        float v = pt_vin_v() * k_mon;
        st = vbusok();
        if (v < 0 || st < 0) {
            if (++misses >= 10) {              // the J3 monitor or the FUSB302B stopped answering
                lost = true;
                break;
            }
        } else misses = 0;
        if (st == 0) {
            if (empty++ == 0) v_empty = max(v, last);
            if (empty >= 2) {                  // PT_VIN empty: the cut-off at J3 opened
                j3 = v_empty;
                break;
            }
        } else if (st == 1) empty = 0;
        if (v < 0) {
            delay(20);
            continue;
        }
        if (u17 < 0 && rp_get("OUT_FAULT_N") == 0) u17 = max(v, last);
        last = v;
        if (v > 23.0f && !too_high_said) {
            say("USB-C IN %.1f V: source too high (above 23 V).", v);
            too_high_said = true;
        }
        if (v > 23.6f) {                       // past the cut-off's worst case: PT_VIN must go within 150 ms
            if (over_since < 0) over_since = millis();
            else if (millis() - over_since > 150 && st == 1) {
                failed = true;
                break;
            }
        } else over_since = -1;
        if (fabsf(v - shown) >= 0.25f) {
            say("USB-C IN about %.2f V", v);
            shown = v;
        }
        delay(20);
    }
    bench_off();
    i2c_write8(ADDR_U_PD, 0x0B, 0x01);         // POWER back to its power-up value
    if (failed) say("CUT-OFF FAILED: PT_VIN still up at %.2f V on USB-C IN. Turn the supply down now.", last);
    else if (lost) say("Lost the USB-C IN readings at about %.2f V. Turn the supply down now.", last);
    ask("Turn the supply down to 5 V or off, then OK.", 180000);
    Preferences nv;
    if (nv.begin("cs_probe", false)) {
        nv.putShort("j3_mon_k", (int16_t)lroundf(k_mon * 10000));
        if (j3 > 0) nv.putShort("j3_cutoff_mv", (int16_t)lroundf(j3 * 1000));
        if (u17 > 0) nv.putShort("bn_ef_ov_mv", (int16_t)lroundf(u17 * 1000));
        nv.end();
    }
    String info = String("monitor x") + String(k_mon, 4) + " at 20.0 V (stored); ";
    info += u17 > 0 ? String(REF_U_BN_EF " cut off at ") + String(u17, 2) + " V (21.4-24.0); "
                    : String(REF_U_BN_EF " still on when J3 cut off (its own cut-off is higher: fine); ");
    if (failed)
        result(T, R_FAIL, "cut-off failed: PT_VIN still up 150 ms after USB-C IN passed 23.6 V (%.2f V): " REF_Q_PTI_OVP
               " shorted or " REF_U_PTI_OVP " not in control; %s", last, info.c_str());
    else if (lost)
        result(T, R_FAIL, "%sreadings lost at about %.2f V: the J3 monitor (the RP2350's ADC) or the FUSB302B " REF_U_PD
               " stopped answering, so the cut-off was not watched", info.c_str(), last);
    else if (j3 < 0)
        result(T, R_CHECK, "%sno cut-off at J3 seen up to %.2f V (expected 22.59-23.53 V)%s%s", info.c_str(), last,
               too_high_said ? "; 'source too high' shown" : "", stopped ? "; stopped with s" : "");
    else if (j3 < 22.5f || j3 > 23.6f || (u17 > 0 && u17 < 21.4f))
        result(T, R_CHECK, "%sJ3 cut off at %.2f V (22.59-23.53 V; " REF_R_PTI_OV_T " / " REF_R_PTI_OV_B ", "
               REF_D_PTI_REF1 " / " REF_D_PTI_REF2 "); stored", info.c_str(), j3);
    else
        result(T, R_PASS, "%sJ3 cut off at %.2f V (22.59-23.53 V) and PT_VIN emptied; 'source too high' shown from 23 V; "
               "stored", info.c_str(), j3);
}

static void test_charging() {
    if (!exp_ready()) {
        result(T_CHARGING, R_SKIP, "I2C not up");
        return;
    }
    static const char *ST[] = {"not charging", "pre-charge", "fast charge", "charge done"};
    int st = charger_chrg_stat();
    if (st < 0) {
        result(T_CHARGING, R_FAIL, "the charger " REF_U_CHG " did not answer");
        return;
    }
    int a = ask("Optional: battery fitted, own USB-C plugged in: is the red charge LED (" REF_D_CHG ") on?", 60000);
    bool charging = st == 1 || st == 2;
    if (a < 0) result(T_CHARGING, R_SKIP, "skipped (or no answer in time; the charger says %s)", ST[st]);
    else if ((a == 1) == charging) result(T_CHARGING, R_PASS, "LED %s, and the charger says %s", a ? "on" : "off", ST[st]);
    else if (a == 1) result(T_CHARGING, R_FAIL, "LED on, but the charger says %s (" REF_D_CHG " / " REF_R_CHG_LED
                            " on its STAT pin)", ST[st]);
    else result(T_CHARGING, R_FAIL, "LED off while the charger says %s (" REF_D_CHG " polarity, " REF_R_CHG_LED ")",
                ST[st]);
}

static void test_meter_short() {
    if (!rp_alive()) {
        result(T_METER_SHORT, R_SKIP, "needs the RP2350");
        return;
    }
    if (ask("Optional: meter zero. Short the V/ohm socket (" REF_J_VOHM ") to COM (" REF_J_COM ") with a short lead or "
            "the probe tips held together, nothing else on the meter. Then OK. BACK skips.", 180000) != 1) {
        result(T_METER_SHORT, R_SKIP, "no short fitted");
        return;
    }
    rp_test(T_METER_SHORT, 20000);             // its CAL lines go into NVS (rp.cpp)
    ask("Take the short off the meter sockets, then OK.", 60000);
}

void tests_optional() {
    test_probe_loop();
    test_passthrough();
    test_j3_cutoff();
    test_charging();
    tests_ports_optional();
    test_meter_short();
}

// Console `la-pat`: the target supply on at 3.3 V, then the RP2350 drives a counter on IO0-7 at four speeds, 3 s each
// (PAT, image revA-7), for a logic analyser clipped on the probe header. IO0 toggles at half the count rate, each
// next line at half of the one before. With the eight jumpers fitted (IOn to LA n+8) the RP2350's own count of the
// edges on LA8-15 is printed against what the pattern made; without them those counts are 0.
void probe_pattern() {
    if (!rp_alive() || !exp_ready()) {
        Serial.println("PAT needs the RP2350 and the expander (run the tests once first)");
        return;
    }
    if (!vio_on(3300)) {
        vio_off();
        Serial.println("PAT the target supply did not come on at 3.3 V");
        return;
    }
    static const int RATE[] = {2500, 250000, 2500000, 12500000};
    for (int rate : RATE) {
        Serial.printf("PAT %d counts a second for 3 s: IO0 %.2f kHz ... IO7 %.3f kHz\n", rate, rate / 2000.0f, rate / 256000.0f);
        char cmd[32];
        snprintf(cmd, sizeof cmd, "PAT %d 3000", rate);
        String r;
        unsigned long smp, e[8];
        int a, b;
        if (!rp_cmd(cmd, &r, 5000) || sscanf(r.c_str(), "PAT %d %d %lu %lu %lu %lu %lu %lu %lu %lu %lu", &a, &b, &smp, &e[0], &e[1],
                                             &e[2], &e[3], &e[4], &e[5], &e[6], &e[7]) != 11) {
            Serial.printf("PAT no answer from the RP2350 (needs image revA-7): %s\n", r.c_str());
            break;
        }
        Serial.printf("PAT   the RP2350 looked %lu times (%.2f MHz)\n", smp, smp / 3.0e6f);
        for (int n = 0; n < 8; n++)
            Serial.printf("PAT   LA%d: %lu edges seen, %.0f made on IO%d\n", n + 8, e[n], rate * 3.0f / (1 << n), n);
        delay(1000);
    }
    vio_off();
    Serial.println("PAT done, target supply off");
}

// Console `pt-hold`: the USB pass-through (J3 to J4) held on for up to 120 s with a source on USB-C IN and a load on
// USB-C OUT, one line a second, so the voltage on the switch's limit resistor can be read with a handheld meter (known
// issue K20). Rd goes on first so a charger turns VBUS on. Refused unless USB-C IN reads 4.4 to 5.5 V (finding 7).
// Stops on a fault flag, on 2.5 A, on any key, and within 50 ms of USB-C IN rising above 5.5 V.
void pt_hold() {
    if (!rp_alive() || !exp_ready()) {
        Serial.println("PT needs the RP2350 and the expander (run the tests once first)");
        return;
    }
    pd_sink_on();
    delay(1500);
    float vin = pt_vin_v();
    if (vin < 4.4f || vin > 5.5f) {
        pd_sink_off();
        Serial.printf("PT refused: USB-C IN reads %.2f V (needs 4.4 to 5.5 V), nothing switched\n", vin);
        return;
    }
    String r;
    if (!rp_cmd("PT 1", &r)) {
        rp("PT %d", 0);
        pd_sink_off();
        Serial.printf("PT refused by the RP2350: %s\n", r.c_str());
        return;
    }
    Serial.printf("PT on: USB-C IN %.2f V. Any key stops it.\n", vin);
    while (Serial.available()) Serial.read();
    const char *why = "120 s up";
    for (int n = 0; n < 120; n++) {
        float vnow = vin;
        for (int k = 0; k < 20 && vnow <= 5.5f; k++) {        // USB-C IN watched every 50 ms: a source change opens it
            delay(50);
            vnow = pt_vin_v();
        }
        if (vnow > 5.5f) {
            rp("PT %d", 0);
            Serial.printf("PT USB-C IN rose to %.2f V: switched off\n", vnow);
            why = "USB-C IN above 5.5 V";
            break;
        }
        float v = pt_out_v(), a = pt_out_a();
        int flt = rp_get("OUT_FAULT_N"), en = rp_get("PT_EN");
        Serial.printf("PT %3d s: OUT %.3f V %+.0f mA, USB-C IN %.2f V, PT_EN %d, OUT_FAULT_N %d\n", n + 1, v, a * 1000,
                      pt_vin_v(), en, flt);
        if (flt == 0) { why = "fault flag low"; break; }
        if (a > 2.5f) { why = "over 2.5 A"; break; }
        if (Serial.available()) { why = "key"; break; }
    }
    rp("PT %d", 0);
    pd_sink_off();
    while (Serial.available()) Serial.read();
    Serial.printf("PT off (%s)\n", why);
}
