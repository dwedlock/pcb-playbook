// The bench supply: input switches (USB-C IN through the LM74900 cell U17, the battery feed from VSYS through U18),
// the LM5175 buck-boost U19 with its set points from the MCP4728 (U23: channel A volts, B current limit) through the
// TLV9062 loops (U25), the 10 mOhm shunt R86 read by the INA226 U20 (0x44) and the INA240 U24 (the current loop), and
// the uA range: the 10 ohm shunt R90 read by the INA236 U22 (0x43), bypassed by Q15 unless the INA236's ALERT holds
// its photovoltaic driver (U21, Q16) off.
// Set points (design.py, checked by the 11-13 review): V = code x 5.2685 mV - 0.617 V (code 117 = 0 V, 3913 = 20.0 V);
// current limit = (B - D) x 2.5 mA, with D at 240 lifting the INA240's reference to 120 mV (correction C8): B = the
// stored zero + I / 2.5 mA. DAC code 0 on A and B holds the output at 0 V. The bring-up never asks for more than 20 V
// (review finding 17). Bench discharge (C7): 0x21 P5 turns on Q21 through the PTCs TH2 / TH3, 200 ms at most.
#include <Preferences.h>
#include "bringup.h"

// The socket with no load and the converter off sits at about 0.33 V, not 0 (board 0003, 2026-12-13, V15 at TP19):
// the INA226 / INA236 input bias currents (about 10 uA each, DS) flow into the 47k bleed R_BN_BLEED in parallel with
// the 207k CV divider. A real rise from the converter or a leak is volts, so "at rest" means under 0.6 V.
static const float BN_REST_MAX = 0.6f;

static const float SHUNT_BN = 0.010f;          // R86
static bool g_first_ok = false;                // bench_first passed: the later bench steps build on it
static float g_r_load = 0;                     // the 10 ohm load as measured by bench_first
static float g_vg = 5.2685e-3f, g_vo = -0.617f; // volts per code and at code 0: design values until bench_first measures
static int g_code_v = 0;                       // channel A code as last written
static bool dac_a_ramp(int to);

// ------------------------------------------------------------------------------------------------ the DAC (U23)
// MCP4728: Multi-Write only for the outputs (Sequential and Single Write also program the EEPROM, DS22187E p.34), and
// never a General Call. The EEPROM is written once, by dac_codes, with Sequential Write. Read: per channel 3 bytes of
// output register, then 3 of EEPROM (datasheet figure 5-15): byte 0 RDY/BSY, POR, channel (bits 5-4), address bits;
// byte 1 VREF (bit 7), PD1 PD0 (bits 6-5), gain (bit 4), code bits 11-8; byte 2 code bits 7-0.
static const int DAC_POWER_UP[4] = {0, 0, 3283, 240};   // A volts, B current limit, C target supply 1.2 V, D 120 mV
bool g_dac_ok = false;
int g_vt_floor = 3283;                         // channel C code for the target supply's lowest setting (vio_step trims it)
static int g_bzero = 240;                      // channel B code of a 0 A limit (C8: bench_first measures it)

bool dac_set(int ch, int code) {
    code = constrain(code, 0, 4095);
    uint8_t b[3] = {(uint8_t)(0x40 | ch << 1), (uint8_t)(0x80 | code >> 8), (uint8_t)code};   // internal, PD 00, x1
    return i2c_write_bytes(ADDR_U_BN_DAC, b, 3);
}

bool dac_read(uint8_t d[24]) { return i2c_read_bytes(ADDR_U_BN_DAC, d, 24); }

int dac_code(const uint8_t d[24], int ch, bool eeprom) {
    const uint8_t *r = d + ch * 6 + (eeprom ? 3 : 0);
    return (r[1] & 0x0F) << 8 | r[2];
}

static bool dac_ok_at(const uint8_t *r, int ch, int code, bool eeprom, const uint8_t d[24]) {
    return (r[0] >> 4 & 3) == ch && (r[1] & 0xF0) == 0x80 && dac_code(d, ch, eeprom) == code;
}

bool dac_reg_ok(const uint8_t d[24], int ch, int code) { return dac_ok_at(d + ch * 6, ch, code, false, d); }

static bool dac_eeprom_ok(const uint8_t d[24]) {
    for (int ch = 0; ch < 4; ch++)
        if (!dac_ok_at(d + ch * 6 + 3, ch, DAC_POWER_UP[ch], true, d)) return false;
    return true;
}

static String dac_describe(const uint8_t d[24], bool eeprom) {
    static const char CH[] = "ABCD";
    String s;
    for (int ch = 0; ch < 4; ch++) {
        const uint8_t *r = d + ch * 6 + (eeprom ? 3 : 0);
        s += String(ch ? ", " : "") + CH[ch] + " " + dac_code(d, ch, eeprom) + ((r[1] & 0x80) ? "" : " VDD-ref") +
             ((r[1] & 0x60) ? String(" PD") + (r[1] >> 5 & 3) : String()) + ((r[1] & 0x10) ? " x2" : "");
    }
    return s;
}

// At start-up and after a reset: A 0, B 0, C the target supply's floor, D 240, one Multi-Write. Then whether the
// EEPROM holds the power-up codes: without them neither supply may be enabled (DESIGN_NOTES). True when the output
// registers read back as written.
bool dac_safe_codes() {
    static bool loaded = false;
    if (!loaded) {
        Preferences nv;
        if (nv.begin("cs_probe", true)) {
            int f = nv.getShort("vt_floor", 3283), z = nv.getShort("bn_b_zero", 240);
            nv.end();
            if (f >= 3150 && f <= 3420) g_vt_floor = f;
            if (z >= 160 && z <= 320) g_bzero = z;
        }
        loaded = true;
    }
    const int code[4] = {0, 0, g_vt_floor, DAC_POWER_UP[3]};
    uint8_t b[12];
    for (int ch = 0; ch < 4; ch++) {
        b[ch * 3] = 0x40 | ch << 1;
        b[ch * 3 + 1] = 0x80 | code[ch] >> 8;
        b[ch * 3 + 2] = code[ch] & 0xFF;
    }
    bool w = i2c_write_bytes(ADDR_U_BN_DAC, b, 12);
    uint8_t d[24];
    bool r = dac_read(d);
    g_dac_ok = r && dac_eeprom_ok(d);
    bool out = w && r;
    for (int ch = 0; ch < 4 && out; ch++) out = dac_reg_ok(d, ch, code[ch]);
    if (out) g_code_v = 0;
    return out;
}

// Start-up, before the expanders are written: channel A down to 0 from the code it holds (a software restart keeps
// it), at 1 V/ms or slower, ahead of the converter's EN (off in reverse: DESIGN_NOTES). A direct write if the ramp fails.
bool dac_a_down(int from) {
    g_code_v = constrain(from, 0, 4095);
    if (dac_a_ramp(0)) return true;
    if (!dac_set(0, 0)) return false;
    g_code_v = 0;
    return true;
}

// The one EEPROM write (Sequential Write from channel A: output registers and EEPROM, then about 50 ms busy)
static bool dac_store_power_up() {
    uint8_t b[9] = {0x50};
    for (int ch = 0; ch < 4; ch++) {
        b[1 + ch * 2] = 0x80 | DAC_POWER_UP[ch] >> 8;
        b[2 + ch * 2] = DAC_POWER_UP[ch] & 0xFF;
    }
    if (!i2c_write_bytes(ADDR_U_BN_DAC, b, 9)) return false;
    uint8_t d[24];
    uint32_t t0 = millis();
    do {
        delay(10);
        if (dac_read(d) && (d[0] & 0x80)) break;   // RDY/BSY high: the EEPROM write is done
    } while (millis() - t0 < 500);
    dac_safe_codes();                          // C back at the trimmed floor; re-reads the EEPROM
    return g_dac_ok;
}

void test_dac_codes() {
    const int T = T_DAC_CODES;
    uint8_t d[24];
    if (!dac_read(d)) {
        result(T, R_FAIL, "MCP4728 " REF_U_BN_DAC " no answer at 0x%02X", ADDR_U_BN_DAC);
        return;
    }
    String was = dac_describe(d, true);
    if (dac_eeprom_ok(d)) {
        bool out = dac_safe_codes();           // the outputs at the safe codes; g_dac_ok from the same read as at boot
        if (out && g_dac_ok) result(T, R_PASS, "EEPROM holds the power-up codes (%s), internal reference, gain 1; outputs "
                                    "at the safe codes", was.c_str());
        else result(T, R_FAIL, "EEPROM held the power-up codes (%s), but the safe codes did not read back (%s)",
                    was.c_str(), dac_read(d) ? dac_describe(d, false).c_str() : "no answer");
        return;
    }
    g_dac_ok = false;
    int a = ask("The bench DAC (" REF_U_BN_DAC ") does not hold its power-up codes yet. Store A 0, B 0, C 3283, D 240 in "
                "its EEPROM now (once per board)?", 120000);
    if (a != 1) {
        result(T, R_SKIP, "not stored (EEPROM: %s): the target supply and the bench stay off", was.c_str());
        return;
    }
    if (dac_store_power_up()) {
        dac_read(d);
        result(T, R_PASS, "stored: %s (was %s); outputs back at the safe codes", dac_describe(d, true).c_str(),
               was.c_str());
    } else {
        dac_read(d);
        result(T, R_FAIL, "EEPROM write did not take: reads %s (" REF_U_BN_DAC ", its supply and address bits)",
               dac_describe(d, true).c_str());
    }
}

// ------------------------------------------------------------------------------------------------ set points
static int code_for_v(float v) {
    v = constrain(v, 0.0f, 20.0f);             // never above 20 V
    return constrain((int)lroundf((v - g_vo) / g_vg), 0, 4095);
}

// C8: B = the stored zero + I / 2.5 mA (D at 240); before bench_first measures the zero it can be 0.2 A off
static int code_for_i(float a) { return a <= 0 ? 0 : constrain(g_bzero + (int)lroundf(a / 0.0025f), 0, 4095); }

// DAC A at 1 V/ms or slower (DESIGN_NOTES): steps of 50 codes (0.26 V) at least 0.3 ms apart
static bool dac_a_ramp(int to) {
    to = constrain(to, 0, 4095);
    while (g_code_v != to) {
        int step = constrain(to - g_code_v, -50, 50);
        uint32_t t = micros();
        if (!dac_set(0, g_code_v + step)) return false;
        g_code_v += step;
        while (micros() - t < 300) {
        }
    }
    return true;
}

// the new limit first (with the old voltage), then the voltage, so the output never runs ahead of its limit
static bool bn_set(float v, float a) {
    bool ok = dac_set(1, code_for_i(a));
    return dac_a_ramp(code_for_v(v)) && ok;
}

static bool bn_zero() {
    bool ok = dac_a_ramp(0);                   // at 1 V/ms from the code last written
    if (dac_set(0, 0)) g_code_v = 0;           // and A 0 again, whatever the shadow says
    else ok = false;
    return dac_set(1, 0) && ok;
}

static bool ua_disarm() { return i2c_write16be(ADDR_U_BN_UA, 0x06, 0x0000); }   // ALERT released: bypass closed

// The converter's EN only with the power-up codes stored, DAC A at 0 and D at 240 (read back); then the soft start
static bool bn_enable(String *why) {
    uint8_t d[24];
    if (!g_dac_ok) *why = "the DAC's power-up codes are not stored (dac_codes)";
    else if (!dac_read(d)) *why = "the DAC did not answer";
    else if (!dac_reg_ok(d, 0, 0) || !dac_reg_ok(d, 3, DAC_POWER_UP[3]))
        *why = String("DAC A ") + dac_code(d, 0, false) + " and D " + dac_code(d, 3, false) + " before enable (want 0, 240)";
    else if (!exp2_set(EXP2_BN_EN, true)) *why = "expander 0x21 did not take BN_EN";
    else {
        delay(200);                            // soft start 0.10-0.20 s
        return true;
    }
    return false;
}

// the discharge gate 0x21 P5 low, read back on U29's input register (its pull-down holds it low after a reset), for
// up to 100 ms
static bool dis_off() {
    uint32_t t0 = millis();
    for (;;) {
        exp2_set(EXP2_BN_DIS, false);
        int in = exp2_in();
        if (in >= 0 && !(in >> EXP2_BN_DIS & 1)) return true;
        if (millis() - t0 > 100) return false;
        delay(5);
    }
}

bool bench_off() {                             // DAC A to 0, EN low, then the input switches (DESIGN_NOTES)
    bool ok = bn_zero();
    ua_disarm();
    ok = dis_off() && ok;
    exp2_set(EXP2_BN_EN, false);
    exp_set(EXP_BN_EN_REQ, false);
    exp_set(EXP_BN_BAT_REQ, false);
    return ok;
}

static float bn_v() { return ina_bus_v(ADDR_U_BN_INA); }

static float bn_i() {
    int16_t raw = 0;
    if (!ina_shunt_raw(ADDR_U_BN_INA, &raw)) return NAN;
    return raw * 2.5e-6f / SHUNT_BN;
}

static void bn_avg(float *v, float *i, int n = 8) {
    float sv = 0, si = 0;
    for (int k = 0; k < n; k++) {
        delay(3);
        sv += bn_v();
        si += bn_i();
    }
    *v = sv / n;
    *i = si / n;
}

static int pg() {
    int in = exp2_in();
    return in < 0 ? -1 : (in >> EXP2_BN_PG & 1);
}

// wait until U20 reads within tol of target; ms taken, or -1
static int bn_settle(float target, float tol, uint32_t timeout_ms) {
    uint32_t t0 = millis();
    int good = 0;
    while (millis() - t0 < timeout_ms) {
        float v = bn_v();
        good = fabsf(v - target) <= tol ? good + 1 : 0;
        if (good >= 3) return (int)(millis() - t0);
        delay(5);
    }
    return -1;
}

static float tol_for(float v) { return 0.02f * v + 0.01f; }   // 2 % and 10 mV

// wait until U20's reading stops moving (10 readings within 10 mV + 0.2 %); the mean, or NAN
static float bn_stable(uint32_t timeout_ms) {
    float r[10];
    int n = 0;
    uint32_t t0 = millis();
    while (millis() - t0 < timeout_ms) {
        r[n % 10] = bn_v();
        n++;
        if (n >= 10) {
            float lo = r[0], hi = r[0], sum = 0;
            for (float x : r) {
                lo = min(lo, x);
                hi = max(hi, x);
                sum += x;
            }
            if (hi - lo <= 0.01f + 0.002f * hi) return sum / 10;
        }
        delay(10);
    }
    return NAN;
}

// ------------------------------------------------------------------------------------------------ at rest
void test_bench_parts() {
    String bad, info;
    uint16_t mid = 0, did = 0, cfg = 0, mask = 0;
    // INA226 U20 on the 10 mOhm shunt
    if (!i2c_read16be(ADDR_U_BN_INA, 0xFE, &mid) || !i2c_read16be(ADDR_U_BN_INA, 0xFF, &did))
        bad += "INA226 " REF_U_BN_INA " no answer; ";
    else if (mid != 0x5449 || (did != 0x2260 && did != 0x2261))
        bad += String("INA226 " REF_U_BN_INA " IDs 0x") + String(mid, HEX) + " 0x" + String(did, HEX) + "; ";
    else {
        float v = bn_v();
        info += String("U20 bus ") + String(v, 3) + " V; ";
        if (v > BN_REST_MAX) bad += String("bench output ") + String(v, 2) + " V at rest (converter off: " REF_R_BN_BLEED
                             " should hold it at 0); ";
    }
    // INA236 U22 on the 10 ohm uA shunt: IDs, power-up config, ALERT off (the bypass closed)
    if (!i2c_read16be(ADDR_U_BN_UA, 0x3E, &mid) || !i2c_read16be(ADDR_U_BN_UA, 0x3F, &did))
        bad += "INA236 " REF_U_BN_UA " no answer; ";
    else if (mid != 0x5449 || did >> 4 != 0xA08)
        bad += String("INA236 " REF_U_BN_UA " IDs 0x") + String(mid, HEX) + " 0x" + String(did, HEX) + " (0x5449, "
               "0xA08x); ";
    else {
        i2c_read16be(ADDR_U_BN_UA, 0x00, &cfg);
        i2c_read16be(ADDR_U_BN_UA, 0x06, &mask);
        if (mask & 0xFC03) bad += String("INA236 alert functions 0x") + String(mask, HEX) + " set at rest; ";
        info += String("U22 config 0x") + String(cfg, HEX) + "; ";
    }
    // MCP4728 U23: the outputs as the start-up code set them (A 0, B 0, C the target supply's floor, D 240), each on the
    // internal reference, gain 1, powered up; address bits 000. The EEPROM is dac_codes' check.
    uint8_t d[24];
    if (!dac_read(d))
        bad += "MCP4728 " REF_U_BN_DAC " no answer; ";
    else {
        static const char CH[] = "ABCD";
        const int want[4] = {0, 0, g_vt_floor, DAC_POWER_UP[3]};
        for (int ch = 0; ch < 4; ch++)
            if (!dac_reg_ok(d, ch, want[ch])) bad += String("DAC ") + CH[ch] + " reads " + dac_code(d, ch, false) +
                                                     " (0x" + String(d[ch * 6 + 1], HEX) + ": want " + want[ch] +
                                                     ", internal reference, x1, powered up); ";
        if (d[0] & 7) bad += String("DAC address bits ") + (d[0] & 7) + " (want 0); ";
        info += String("U23 outputs ") + dac_describe(d, false);
    }
    if (bad.length()) result(T_BENCH_PARTS, R_FAIL, "%s(%s)", bad.c_str(), info.c_str());
    else result(T_BENCH_PARTS, R_PASS, "INA226 0x44, INA236 0x43 and MCP4728 0x60 answer; the DAC at A 0, B 0, D 240 "
                "(and C at the floor) on the internal reference; uA bypass closed; %s", info.c_str());
}

// ------------------------------------------------------------------------------------------------ discharge (C7)
// One pulse: 0x21 P5 high until U20 reads `to` volts, 200 ms at most, with the set point already at 0 and the uA
// bypass closed; U20 at 140 us conversions meanwhile. Returns the ms taken, or DIS_SLOW (`to` not reached), DIS_HIGH
// (refused: the socket above 21 V, a source or battery left on it), DIS_NOREAD (U20 did not answer, no pulse) or
// DIS_STUCK (the gate did not read low again after the pulse: everything is turned off).
enum { DIS_SLOW = -1, DIS_HIGH = -2, DIS_NOREAD = -3, DIS_STUCK = -4 };

static const char *dis_why(int r) {
    return r == DIS_HIGH ? "refused (over 21 V on the socket)" : r == DIS_NOREAD ? "no pulse: " REF_U_BN_INA " did not "
           "answer" : r == DIS_STUCK ? "the discharge gate (0x21 P5, " REF_Q_BN_DIS ") did not read low after the pulse"
           : "not under 1 V within 200 ms";
}

static int bn_discharge(float to, float *end_v) {
    float v = bn_v();
    *end_v = v;
    if (v < 0) return DIS_NOREAD;
    if (v > 21.0f) return DIS_HIGH;
    ua_disarm();
    i2c_write16be(ADDR_U_BN_INA, 0x00, 0x4007);
    delay(2);
    uint32_t t0 = micros();
    int ms = -1;
    exp2_set(EXP2_BN_DIS, true);
    while (micros() - t0 < 200000) {
        v = bn_v();
        if (v >= 0 && v <= to) {
            ms = (int)((micros() - t0 + 999) / 1000);
            break;
        }
    }
    bool off = dis_off();
    i2c_write16be(ADDR_U_BN_INA, 0x00, 0x4127);   // the power-up config: 1.1 ms conversions
    *end_v = v;
    if (!off) {
        bench_off();
        return DIS_STUCK;
    }
    return ms;
}

static String g_dis;                           // bench_dis so far (no load, then the optional 470 uF pulses)
static int g_dis_res = R_NONE;

// ------------------------------------------------------------------------------------------------ first power-up
// The staged first power-up: a current-limited 5 V source on USB-C IN, DAC code 0, a scope on the socket at enable;
// then no-load steps to 20 V and back (finding 8), the discharge (C7), and the 10 ohm load: three set points, the
// current limit's zero (C8), the limit and its floor (finding 9), the U20 alert. Any fault stops it with everything off.
static bool stop(int test, const String &done, const char *why) {
    bench_off();
    result(test, R_FAIL, "%s; so far: %s", why, done.c_str());
    return false;
}

static bool pg_int_seen = false;
static int pg_last = -1;

static void pg_poll() {
    int lvl = digitalRead(PIN_PWR_INT);
    int p = pg();
    if (pg_last >= 0 && p >= 0 && p != pg_last && lvl == 0) pg_int_seen = true;   // U29's INT on a PGOOD change
    if (p >= 0) pg_last = p;
}

static bool j3_is_5v(float *vin) {
    *vin = pt_vin_v();
    return *vin >= 4.5f && *vin <= 5.5f;
}

static bool first_steps(String &done) {
    const int T = T_BENCH_FIRST;
    float vin;
    if (!j3_is_5v(&vin))
        return stop(T, done, vin > 23.0f ? "USB-C IN reads above 23 V: source too high (finding 17), nothing turned on"
                                          : "USB-C IN is not at 5 V: set the source to 5.0 V, 1 A limit");
    done += String("J3 ") + String(vin, 2) + " V; ";
    pinMode(PIN_PWR_INT, INPUT);
    pg_int_seen = false;
    pg_last = pg();
    bn_zero();
    // 1. input switch U17 on: BENCH_VIN comes up, the converter still off
    exp_set(EXP_BN_EN_REQ, true);
    delay(100);
    pg_poll();
    if (rp_get("OUT_FAULT_N") == 0) return stop(T, done, "OUT_FAULT_N low with the input switch " REF_U_BN_EF " on");
    float v = bn_v();
    if (v > BN_REST_MAX) return stop(T, done, "the socket rose with only the input switch on (converter " REF_U_BN " off)");
    // 2. converter on at code 0: the socket must stay near 0 V (scope)
    // No scope: with the probe's own meter leads on the bench socket (it then reads what U20 reads; open leads rest
    // at 1.5 V), the RP2350's scope ADC watches the socket through the switch-on instead (SWATCH, revA-6).
    String mr;
    long m_uv = 0, d1, d2;
    bool self = rp_alive() && rp_cmd("METER", &mr, 800) && sscanf(mr.c_str(), "METER %ld %ld %ld", &m_uv, &d1, &d2) == 3 &&
                fabsf(m_uv / 1e6f - bn_v()) < 0.1f && bn_v() > 0.15f;
    say(self ? "Bench: converter on at DAC code 0. The probe's own meter leads are on the socket: it watches the switch-on."
             : "Bench: converter on at DAC code 0. Watch the scope: the socket should stay near 0 V.");
    delay(1500);
    if (self) {
        rp_send("SWATCH 900");
        delay(60);                             // its 200 readings of the level before
    }
    String why;
    if (!bn_enable(&why)) return stop(T, done, why.c_str());
    delay(300);
    int rise = 0, dip = 0, at = 0, nrd = 0;
    if (self) {
        String wl;
        self = rp_line(&wl, 1500) && sscanf(wl.c_str(), "SWATCH %d %d %d %d", &rise, &dip, &at, &nrd) == 4 && nrd > 5000;
        if (!self) say("Bench: the RP2350 did not report the watch (needs image revA-6): the scope question follows.");
    }
    pg_poll();
    float i;
    bn_avg(&v, &i);
    int p0 = pg();
    if (v > BN_REST_MAX) return stop(T, done, "the socket rose at code 0 (CV loop " REF_U_BN_OA ", OR diode " REF_D_BN_OR
                                       ", injection " REF_R_BN_INJ ")");
    if (self) {
        if (rise > 500) {
            char w[120];
            snprintf(w, sizeof w, "the socket rose %d mV at %d ms after the watch began when the converter switched on "
                     "(own meter, %d readings)", rise, at, nrd);
            return stop(T, done, w);
        }
        done += String("switch-on watched by the probe's own meter: rise ") + rise + " mV, dip " + dip + " mV in " + nrd +
                " readings; ";
    } else if (ask("Scope: did the socket stay under 0.5 V when the converter switched on (no spike)?", 120000) != 1)
        return stop(T, done, "a spike at enable seen on the scope (or no answer)");
    done += String("code 0: ") + String(v, 3) + " V, PGOOD " + p0 + "; ";
    if (p0 != 0) done += "(PGOOD high at code 0: expected low, FB above its window) ";
    // 3. no load: 1 V and 12 V measure the set-point line (design: 5.2685 mV a code, -0.617 V at code 0), stored in
    //    this unit; on that line 5 V and 20 V must land within 2 % on U20, with PGOOD high
    const float CAL[2] = {1.0f, 12.0f};
    float meas[2];
    int cc[2];
    for (int k = 0; k < 2; k++) {
        bn_set(CAL[k], 0.5f);
        cc[k] = g_code_v;
        bn_settle(CAL[k], 0.1f * CAL[k] + 0.15f, 3000);   // first let it arrive: from rest the loop takes about 1 s
        meas[k] = bn_stable(3000);              // (0.4.5 judged the reading 0.1 s after the step, still at rest)
        pg_poll();
        if (isnan(meas[k]) || fabsf(meas[k] - CAL[k]) > 0.1f * CAL[k] + 0.15f) {
            char w[150];
            snprintf(w, sizeof w, "code %d (%.1f V by design), U20 reads %.3f V: the voltage loop is off by more "
                     "than 10 %%", cc[k], CAL[k], meas[k]);
            return stop(T, done, w);
        }
        done += String(CAL[k], 0) + " V " + String(meas[k], 3) + "; ";
    }
    float g = (meas[1] - meas[0]) / (cc[1] - cc[0]), o = meas[0] - g * cc[0];
    if (fabsf(g / 5.2685e-3f - 1) > 0.04f || fabsf(o + 0.617f) > 0.35f) {
        char w[170];
        snprintf(w, sizeof w, "set-point line %.4f mV a code, %.3f V at code 0: beyond 4 %% / 0.35 V of the design "
                 "(" REF_R_BN_CV_T " / " REF_R_BN_CV_B " / " REF_R_BN_CV_BIAS ", " REF_U_BN_OA ", the DAC)", g * 1000, o);
        return stop(T, done, w);
    }
    g_vg = g;
    g_vo = o;
    Preferences nv;
    if (nv.begin("cs_probe", false)) {
        nv.putFloat("bn_v_gain", g);
        nv.putFloat("bn_v_off", o);
        nv.end();
    }
    done += String("line ") + String(g * 1000, 4) + " mV/code, " + String(o, 3) + " V at 0 (stored); ";
    float v2, i2;
    for (float sv : {5.0f, 20.0f}) {
        bn_set(sv, 0.5f);
        int ms = bn_settle(sv, tol_for(sv), 3000);
        delay(100);
        pg_poll();
        bn_avg(&v2, &i2);
        if (ms < 0) {
            char w[120];
            snprintf(w, sizeof w, "set %.1f V, U20 reads %.3f V (beyond 2 %% on the measured line)", sv, v2);
            return stop(T, done, w);
        }
        if (pg() != 1) done += String("PGOOD low at ") + String(sv, 0) + " V; ";
        done += String(sv, 0) + " V " + String(v2, 3) + "; ";
    }
    // 4. down-step 20 -> 5 V with nothing connected: only the bleed resistors pull it down (finding 8)
    uint32_t t0 = millis();
    bn_set(5.0f, 0.5f);
    int pg_hi_ms = -1, ready_ms = -1;
    bool saw_low = false;
    while (millis() - t0 < 15000) {
        uint32_t t = millis() - t0;
        int p = pg();
        if (p == 0) saw_low = true;
        else if (p == 1 && saw_low && pg_hi_ms < 0) pg_hi_ms = t;
        if (ready_ms < 0 && fabsf(bn_v() - 5.0f) <= tol_for(5.0f)) ready_ms = t;
        if (ready_ms >= 0 && (pg_hi_ms >= 0 || !saw_low || t > (uint32_t)ready_ms + 1000)) break;
        delay(10);
    }
    pg_poll();
    done += String("20->5 V no load: ") + (ready_ms < 0 ? String("not within 2 % in 15 s") : String(ready_ms) + " ms") +
            ", PGOOD " + (!saw_low ? String("stayed high") : pg_hi_ms < 0 ? String("still low")
                                                                         : String("high again at ") + pg_hi_ms + " ms") +
            "; ";
    // 5. the discharge (C7) with no load: 12 V, the set point to 0, then one pulse to 1 V
    bn_set(12.0f, 0.5f);
    bn_settle(12.0f, tol_for(12.0f), 3000);
    float from = bn_v(), end_v;
    dac_a_ramp(0);
    int ms = bn_discharge(1.0f, &end_v);
    g_dis = String("no load ") + String(from, 2) + " V to " + String(end_v, 2) + " V: ";
    if (ms >= 0) {
        g_dis += String(ms) + " ms; ";
        g_dis_res = R_PASS;
    } else {
        g_dis += String(dis_why(ms)) + "; ";
        g_dis_res = R_FAIL;
        if (ms == DIS_STUCK) return stop(T, done, "the discharge gate did not turn off after its pulse (0x21 P5, "
                                         REF_Q_BN_DIS ", " REF_R_BN_DIS_PD "): everything off");
    }
    // 5b. optional: three pulses from 20 V with 470 uF on the socket, back to back (the PTCs warm up: C7)
    if (g_dis_res == R_PASS &&
        ask("Optional: put a 470 uF capacitor (25 V or more, + on the red pin) on the bench socket, then OK. BACK skips.",
            120000) == 1) {
        int t[3];
        bool all = true;
        for (int k = 0; k < 3; k++) {
            bn_set(20.0f, 0.5f);
            if (bn_settle(20.0f, tol_for(20.0f), 5000) < 0) {
                all = false;
                g_dis += "470 uF: did not reach 20 V; ";
                break;
            }
            dac_a_ramp(0);
            t[k] = bn_discharge(1.0f, &end_v);
            if (t[k] < 0) {
                all = false;
                g_dis += String("470 uF pulse ") + (k + 1) + ": " + dis_why(t[k]) + " (" + String(end_v, 2) + " V); ";
                if (t[k] == DIS_STUCK) g_dis_res = R_FAIL;
                break;
            }
        }
        if (all) g_dis += String("470 uF from 20 V: ") + t[0] + ", " + t[1] + ", " + t[2] + " ms (about 23 ms cold, the "
                          "third on warm PTCs takes longer); ";
        else if (g_dis_res != R_FAIL) g_dis_res = R_CHECK;
        bn_zero();
        delay(500);
        ask("Take the capacitor off the socket (it may still hold a volt), then OK.", 120000);
        if (g_dis_res == R_FAIL) return stop(T, done, "the discharge gate did not turn off after a 470 uF pulse (0x21 P5, "
                                             REF_Q_BN_DIS ", " REF_R_BN_DIS_PD "): everything off");
    } else if (g_dis_res == R_PASS) {
        g_dis += "470 uF pulses not run; ";
    }
    return true;
}

// The current limit's zero (C8): 1 V into the 10 ohm load (about 100 mA); B starts 0.4 A above the nominal zero (the
// zero can be 0.2 A off) and steps down one code at a time. Each reading the limit holds below the load's current gives
// zero = B - I / 2.5 mA; their mean is stored in this unit.
static bool find_zero(String &done) {
    const int T = T_BENCH_FIRST;
    float vz = constrain(0.1f * g_r_load, 1.0f, 5.0f);   // about 100 mA into the load as measured (1 V on 10 ohm)
    float want = vz / g_r_load;
    bn_set(vz, 0.4f);
    bn_settle(vz, tol_for(vz), 3000);
    delay(300);
    float v, i;
    bn_avg(&v, &i);
    if (i < 0.7f * want || i > 1.3f * want || v < 0.9f * vz) {
        char w[160];
        snprintf(w, sizeof w, "%.1f V into the load reads %.3f V %.0f mA before the zero search (want about %.0f mA, not "
                 "limited)", vz, v, i * 1000, want * 1000);
        return stop(T, done, w);
    }
    float i0 = i;
    int b = code_for_i(0.4f), n = 0;
    double sum = 0;
    while (b > 0) {
        b--;
        dac_set(1, b);
        delay(15);
        bn_avg(&v, &i, 3);
        if (i < 0.9f * i0) {
            if (i < 0.2f * i0) break;
            sum += b - i / 0.0025f;
            n++;
        }
    }
    dac_set(1, code_for_i(0.4f));
    if (n < 5) return stop(T, done, "the limit did not take over cleanly while B stepped down (current loop "
                                    REF_U_BN_ISNS ", the INA240's reference from DAC D)");
    int zero = (int)lround(sum / n);
    if (zero < 160 || zero > 320) {
        char w[150];
        snprintf(w, sizeof w, "current-limit zero at B code %d (nominal 240, D's code; more than 0.2 A off)", zero);
        return stop(T, done, w);
    }
    g_bzero = zero;
    Preferences nv;
    if (nv.begin("cs_probe", false)) {
        nv.putShort("bn_b_zero", (int16_t)zero);
        nv.end();
    }
    done += String("limit zero B ") + zero + " (" + n + " points, " + String((zero - 240) * 2.5f, 0) + " mA from "
            "nominal, stored); ";
    return true;
}

static bool load_steps(String &done) {
    const int T = T_BENCH_FIRST;
    bn_zero();
    delay(300);
    if (ask("Connect the load to the bench socket: 10 ohm 5 W (anything from 8 to 40 ohm, 5 W, will do), then OK.", 180000) != 1)
        return stop(T, done, "no load connected");
    float v, i, r[3];
    const float SV[3] = {1.0f, 3.3f, 5.0f};
    for (int k = 0; k < 3; k++) {
        bn_set(SV[k], 0.8f);
        int ms = bn_settle(SV[k], tol_for(SV[k]), 3000);
        delay(200);
        bn_avg(&v, &i);
        pg_poll();
        if (ms < 0 || i < 0.015f) {
            char w[140];
            snprintf(w, sizeof w, "set %.1f V into the load, U20 reads %.3f V %.0f mA%s", SV[k], v, i * 1000,
                     i < -0.05f ? " (negative: U20's sense lines " REF_R_BN_SNSP " / " REF_R_BN_SNSN " swapped?)" : "");
            return stop(T, done, w);
        }
        if (rp_get("OUT_FAULT_N") == 0) return stop(T, done, "OUT_FAULT_N low under load");
        r[k] = v / i;
        done += String(SV[k], 1) + " V " + String(i * 1000, 0) + " mA; ";
    }
    g_r_load = (r[0] + r[1] + r[2]) / 3;
    for (int k = 0; k < 3; k++)
        if (fabsf(r[k] - g_r_load) > 0.04f * g_r_load || g_r_load < 8.0f || g_r_load > 40.0f) {
            char w[120];
            snprintf(w, sizeof w, "load reads %.2f / %.2f / %.2f ohm (want 8-40 ohm and the same at each step)", r[0],
                     r[1], r[2]);
            return stop(T, done, w);
        }
    done += String("load ") + String(g_r_load, 2) + " ohm; ";
    // U20's alert reaches PWR_INT (firmware trips from it below the hardware limit's floor): a limit at 0.4 of the
    // current flowing now (0.2 A at 0.5 A out on the 10 ohm load)
    i2c_write16be(ADDR_U_BN_INA, 0x07, (uint16_t)(0.4f * i * SHUNT_BN / 2.5e-6f));
    i2c_write16be(ADDR_U_BN_INA, 0x06, 0x8000);          // SOL: shunt over the limit, active low
    delay(20);
    int alert = digitalRead(PIN_PWR_INT);
    i2c_write16be(ADDR_U_BN_INA, 0x06, 0x0000);
    uint16_t dummy;
    i2c_read16be(ADDR_U_BN_INA, 0x06, &dummy);
    delay(5);
    int after = digitalRead(PIN_PWR_INT);
    if (alert != 0 || after != 1) return stop(T, done, "U20's alert did not pull PWR_INT low and let it go again");
    done += "U20 alert on PWR_INT ok; ";
    // the zero, then the limit: 5 V set, limit 0.3 A, so the current loop takes over at about 3 V
    if (!find_zero(done)) return false;
    float lim = min(0.3f, 0.6f * 5.0f / g_r_load);       // 0.3 A on the 10 ohm load; 0.6 of what 5 V drives on a larger one
    bn_set(5.0f, lim);
    delay(400);
    bn_avg(&v, &i);
    if (v > 4.6f || fabsf(i - lim) > max(0.01f, 0.1f * lim)) {
        char w[160];
        snprintf(w, sizeof w, "limit %.0f mA at 5 V set: %.3f V %.0f mA (current loop " REF_U_BN_ISNS ", " REF_R_BN_CC_S
                 " / " REF_R_BN_CC_SET ")", lim * 1000, v, i * 1000);
        return stop(T, done, w);
    }
    done += String("limit ") + String(lim * 1000, 0) + " mA holds " + String(i * 1000, 0) + " mA; ";
    // the lowest limit this unit holds within 7 mA (C8: about 7 mA worst case, 4 mA typical); stored in this unit
    const int STEP[] = {100, 50, 20, 10};
    int floor_ma = -1;
    String steps;
    for (int ma : STEP) {
        bn_set(5.0f, ma / 1000.0f);
        delay(400);
        bn_avg(&v, &i);
        bool holds = fabsf(i * 1000 - ma) <= 7.0f && v < 4.5f;
        steps += String(ma) + ":" + String(i * 1000, 1) + (holds ? " " : "x ");
        if (holds) floor_ma = ma;
        else break;
    }
    Preferences nv;
    if (nv.begin("cs_probe", false)) {
        nv.putShort("bn_floor_ma", (int16_t)floor_ma);
        nv.end();
    }
    done += String("floor ") + floor_ma + " mA (" + steps + "), stored; ";
    // off: the load pulls it down at once
    bn_zero();
    exp2_set(EXP2_BN_EN, false);
    delay(300);
    bn_avg(&v, &i);
    pg_poll();
    exp_set(EXP_BN_EN_REQ, false);
    if (v > 0.2f) return stop(T, done, "the socket did not fall after the converter turned off");
    done += String("off ") + String(v, 3) + " V";
    if (floor_ma < 0 || floor_ma > 20) {
        bench_off();
        result(T, R_CHECK, "%s; the current limit does not hold within 7 mA at 20 mA or below (C8 floor)", done.c_str());
        g_first_ok = true;
        return false;
    }
    return true;
}

static void test_bench_first() {
    g_first_ok = false;
    g_dis_res = R_NONE;
    if (!exp_ready() || !rp_alive() || result_of(T_BENCH_PARTS) != R_PASS || !g_dac_ok) {
        result(T_BENCH_FIRST, R_SKIP, "needs the expanders, the RP2350, a passing bench_parts and the DAC's power-up "
               "codes (dac_codes)");
        result(T_BENCH_DIS, R_SKIP, "needs bench_first");
        return;
    }
    if (ask("Bench supply first power-up. Set a lab supply to 5.0 V with a 1 A limit, connect it to USB-C IN (" REF_J_PT_IN
            ") through a USB-C breakout, put a scope on the bench socket (" REF_J_BENCH "), nothing else on it. Ready?",
            300000) != 1) {
        result(T_BENCH_FIRST, R_SKIP, "not set up");
        result(T_BENCH_DIS, R_SKIP, "needs bench_first");
        return;
    }
    String done;
    bool ok = first_steps(done);
    if (g_dis_res == R_NONE) result(T_BENCH_DIS, R_SKIP, "bench_first stopped before the discharge step");
    else result(T_BENCH_DIS, (res_t)g_dis_res, "%s(discharge FET " REF_Q_BN_DIS ", PTCs " REF_TH_BN_DIS1 " / " REF_TH_BN_DIS2
                ", gate pull-down " REF_R_BN_DIS_PD ")", g_dis.c_str());
    if (!ok || !load_steps(done)) return;
    bench_off();
    g_first_ok = true;
    result(T_BENCH_FIRST, pg_int_seen ? R_PASS : R_CHECK, "%s%s", done.c_str(),
           pg_int_seen ? "; PGOOD changes raise PWR_INT (" REF_U_EXP2 " INT)" : "; no PWR_INT seen on a PGOOD change");
}

// ------------------------------------------------------------------------------------------------ battery feed
static void test_bench_bat() {
    if (!g_first_ok) {
        result(T_BENCH_BAT, R_SKIP, "needs bench_first");
        return;
    }
    float v, i;
    bench_off();                               // never both input switches on
    delay(200);
    exp_set(EXP_BN_BAT_REQ, true);
    delay(100);
    if (rp_get("OUT_FAULT_N") == 0) {
        bench_off();
        result(T_BENCH_BAT, R_FAIL, "OUT_FAULT_N low with the battery feed " REF_U_BN_BAT " on");
        return;
    }
    String why;
    if (!bn_enable(&why)) {
        bench_off();
        result(T_BENCH_BAT, R_FAIL, "converter not enabled: %s", why.c_str());
        return;
    }
    delay(300);
    bn_avg(&v, &i);
    if (v > BN_REST_MAX) {
        bench_off();
        result(T_BENCH_BAT, R_FAIL, "the socket rose to %.2f V at code 0 on the battery feed", v);
        return;
    }
    bn_set(3.3f, 0.6f);
    int ms = bn_settle(3.3f, tol_for(3.3f), 3000);
    delay(200);
    bn_avg(&v, &i);
    int16_t braw = 0;
    ina_shunt_raw(ADDR_U_BAT_INA, &braw);
    float vsys = ina_bus_v(ADDR_U_BAT_INA);
    bool fault = rp_get("OUT_FAULT_N") == 0;
    bench_off();
    if (ms < 0 || fault)
        result(T_BENCH_BAT, R_FAIL, "set 3.3 V from VSYS %.2f V: U20 reads %.3f V %.0f mA%s (" REF_U_BN_BAT ", "
               REF_Q_BN_BAT_DIO ", " REF_Q_BN_BAT_HS ")", vsys, v, i * 1000, fault ? ", OUT_FAULT_N low" : "");
    else if (i < (g_r_load > 0 ? 0.5f * 3.3f / g_r_load : 0.1f))
        result(T_BENCH_BAT, R_CHECK, "3.3 V within 2 %% (%.3f V) but only %.0f mA: the load must stay on for this "
               "step", v, i * 1000);
    else
        result(T_BENCH_BAT, R_PASS, "from VSYS %.2f V: %.3f V, %.0f mA into %.2f ohm; battery current %+.0f mA", vsys, v,
               i * 1000, g_r_load, braw * 0.5f);
}

// ------------------------------------------------------------------------------------------------ uA range
// INA236: CONFIG 0x5527 = ADCRANGE 1 (+-20.48 mV, 625 nV a count: 62.5 nA on the 10 ohm), 16 averages, 1.1 ms, shunt
// and bus continuous. MASK/ENABLE 0x8003 = SOL (shunt over the limit), APOL (ALERT active high), LEN (latch): with no
// alert the pin pulls BN_RNG_ON low, Q16 and U21 go off and Q15 opens (the range is armed); over the limit the pin lets
// go, R92 turns Q16 on, U21 closes Q15 and the latch holds it until MASK/ENABLE is read.
static void test_bench_ua() {
    if (!g_first_ok) {
        result(T_BENCH_UA, R_SKIP, "needs bench_first");
        return;
    }
    if (ask("uA range: swap the 10 ohm load for a 10 kohm 1 % resistor on the bench socket, then OK.", 180000) != 1) {
        result(T_BENCH_UA, R_SKIP, "no 10 kohm load");
        return;
    }
    float vin;
    bool from_j3 = j3_is_5v(&vin);
    exp_set(from_j3 ? EXP_BN_EN_REQ : EXP_BN_BAT_REQ, true);
    delay(100);
    String why;
    if (!bn_enable(&why)) {
        bench_off();
        result(T_BENCH_UA, R_FAIL, "converter not enabled: %s", why.c_str());
        return;
    }
    delay(300);
    bn_set(3.3f, 0.1f);
    bn_settle(3.3f, tol_for(3.3f), 3000);
    String bad, info;
    i2c_write16be(ADDR_U_BN_UA, 0x00, 0x5527);
    i2c_write16be(ADDR_U_BN_UA, 0x07, 0x7FFF);
    i2c_write16be(ADDR_U_BN_UA, 0x06, 0x8003);
    delay(200);
    uint16_t sh = 0, bus = 0, mask = 0;
    i2c_read16be(ADDR_U_BN_UA, 0x01, &sh);
    i2c_read16be(ADDR_U_BN_UA, 0x02, &bus);
    float ia = (int16_t)sh * 62.5e-9f, vs = bus * 1.6e-3f;
    float want = vs / 10000.0f;
    info += String("armed: ") + String(ia * 1e6f, 1) + " uA at " + String(vs, 3) + " V (want " + String(want * 1e6f, 1) +
            "); ";
    if (fabsf(ia - want) > 0.03f * want) bad += "reading beyond 3 % (" REF_R_BN_RNG ", " REF_D_BN_RNG " leakage, or the "
                                                "bypass " REF_Q_BN_BYP " not opening: " REF_U_BN_PV ", " REF_Q_BN_PV "); ";
    // the latch: a limit at half the reading trips it, the bypass closes and the shunt reads about 0
    i2c_write16be(ADDR_U_BN_UA, 0x07, (uint16_t)((int16_t)sh / 2));
    delay(200);
    uint16_t sh2 = 0;
    i2c_read16be(ADDR_U_BN_UA, 0x01, &sh2);
    if (abs((int16_t)sh2) > abs((int16_t)sh) / 20)
        bad += String("over the limit the shunt still reads ") + String((int16_t)sh2 * 62.5e-3f, 2) + " uA (bypass did "
               "not close: ALERT to " REF_R_BN_RNG_PU ", " REF_Q_BN_PV ", " REF_U_BN_PV "); ";
    i2c_write16be(ADDR_U_BN_UA, 0x07, 0x7FFF);
    delay(200);
    uint16_t sh3 = 0;
    i2c_read16be(ADDR_U_BN_UA, 0x01, &sh3);
    if (abs((int16_t)sh3) > abs((int16_t)sh) / 20) bad += "the bypass did not stay closed (no latch); ";
    i2c_read16be(ADDR_U_BN_UA, 0x06, &mask);             // reading it clears the latch: the range arms again
    if (!(mask & 0x0010)) bad += String("alert flag not set (MASK/ENABLE 0x") + String(mask, HEX) + "); ";
    delay(200);
    uint16_t sh4 = 0;
    i2c_read16be(ADDR_U_BN_UA, 0x01, &sh4);
    if (fabsf((int16_t)sh4 - (int16_t)sh) > 0.03f * abs((int16_t)sh)) bad += "did not re-arm after the latch cleared; ";
    info += String("tripped ") + String((int16_t)sh2 * 62.5e-3f, 2) + " uA, re-armed " + String((int16_t)sh4 * 62.5e-3f, 1) +
            " uA";
    i2c_write16be(ADDR_U_BN_UA, 0x00, 0x8000);           // reset: power-up config, alert off, bypass closed
    bench_off();
    if (bad.length()) result(T_BENCH_UA, R_FAIL, "%s(%s)", bad.c_str(), info.c_str());
    else result(T_BENCH_UA, R_PASS, "%s; the alert closes the bypass and latches (from %s)", info.c_str(),
                from_j3 ? "USB-C IN" : "the battery");
}

// ------------------------------------------------------------------------------------------------ for the reset test
// The bench on from the battery feed at v with nothing on the socket, set from the line bench_first stored in NVS (the
// design line is not trusted for this). False if there is no stored line or the output does not reach v.
bool bench_on_for_reset(float v) {
    if (!exp_ready() || !g_dac_ok) return false;
    if (!g_first_ok) {
        Preferences nv;
        if (!nv.begin("cs_probe", true)) return false;
        float g = nv.getFloat("bn_v_gain", NAN), o = nv.getFloat("bn_v_off", NAN);
        nv.end();
        if (isnan(g) || isnan(o)) return false;
        g_vg = g;
        g_vo = o;
    }
    bench_off();
    delay(200);
    exp_set(EXP_BN_BAT_REQ, true);
    delay(100);
    if (rp_alive() && rp_get("OUT_FAULT_N") == 0) {
        bench_off();
        return false;
    }
    String why;
    if (!bn_enable(&why)) {
        bench_off();
        return false;
    }
    bn_set(v, 0.1f);
    if (bn_settle(v, tol_for(v), 3000) < 0) {
        bench_off();
        return false;
    }
    return true;
}

// ------------------------------------------------------------------------------------------------ everyday bench mode
// The bench supply from the Wi-Fi page (app.cpp carries out signed, logged commands only). It builds on a passed
// bench_first: the volts line that test measured and stored is the one used, and without it the supply stays off (the
// first time this converter runs on a board is the step-by-step test with a current-limited source, not a button).
// Source: USB-C IN (J3) when it holds 4.5 to 21 V, otherwise the battery feed from VSYS; never both switches.
// Limits: 0.8 to 20 V. Current limit from the unit's stored floor (10 mA if none) up to 3 A and 2.4 W per volt of J3
// (a 3 A source with margin); on the battery feed up to 1 A and 2.5 W (U18 is a 1.25 A breaker: DESIGN_NOTES).
static bool app_line() {
    if (g_first_ok) return true;
    Preferences nv;
    if (!nv.begin("cs_probe", true)) return false;
    float g = nv.getFloat("bn_v_gain", NAN), o = nv.getFloat("bn_v_off", NAN);
    nv.end();
    if (isnan(g) || isnan(o) || g < 4.5e-3f || g > 6.0e-3f) return false;
    g_vg = g;
    g_vo = o;
    return true;
}

bool bench_app_ready(int *floor_ma) {
    int f = 10;
    Preferences nv;
    if (nv.begin("cs_probe", true)) {
        f = nv.getShort("bn_floor_ma", 10);
        nv.end();
    }
    if (floor_ma) *floor_ma = f >= 10 && f <= 100 ? f : 10;
    return exp_ready() && g_dac_ok && app_line();
}

// the limit this source allows at v (src 1 = USB-C IN at vin volts, 2 = the battery feed)
float bench_app_limit(float v, float a, int src, float vin) {
    int floor_ma;
    bench_app_ready(&floor_ma);
    v = constrain(v, 0.8f, 20.0f);
    float top = src == 2 ? min(1.0f, 2.5f / v) : min(3.0f, 2.4f * vin / v);
    return constrain(a, floor_ma / 1000.0f, max(top, floor_ma / 1000.0f));
}

// On at v with the limit a (lowered to what the source allows: *a is the limit set). nullptr when on, else why not.
const char *bench_app_on(float v, float *a, int *src) {
    if (!exp_ready()) return "the port expanders did not answer";
    if (!g_dac_ok) return "the DAC's power-up codes are not stored: run the tests first";
    if (!app_line()) return "run the bench supply test (bench_first) on this board first";
    if (v < 0.8f || v > 20.0f) return "volts must be 0.8 to 20";
    float vin = pt_vin_v();
    if (vin > 21.0f) return "USB-C IN reads above 21 V: nothing turned on";
    *src = vin >= 4.5f ? 1 : 2;
    if (*src == 2 && ina_bus_v(ADDR_U_BAT_INA) < 3.3f) return "no USB-C IN and the system rail is under 3.3 V";
    *a = bench_app_limit(v, *a, *src, vin);
    bench_off();                               // never both input switches on
    delay(200);
    float rest = bn_v();
    exp_set(*src == 1 ? EXP_BN_EN_REQ : EXP_BN_BAT_REQ, true);
    delay(100);
    if (rp_alive() && rp_get("OUT_FAULT_N") == 0) {
        bench_off();
        return "the input switch reports a fault (OUT_FAULT_N low)";
    }
    static String why;
    if (!bn_enable(&why)) {
        bench_off();
        return why.c_str();
    }
    delay(100);
    if (bn_v() > max(rest, BN_REST_MAX) + 0.3f) {
        bench_off();
        return "the socket rose with the set point at 0: turned off";
    }
    if (!bn_set(v, *a)) {
        bench_off();
        return "the DAC did not take the set points: turned off";
    }
    return nullptr;
}

// new set points while on
const char *bench_app_set(float v, float *a, int src) {
    if (v < 0.8f || v > 20.0f) return "volts must be 0.8 to 20";
    *a = bench_app_limit(v, *a, src, pt_vin_v());
    if (bn_set(v, *a)) return nullptr;
    bench_off();
    return "the DAC did not take the set points: turned off";
}

int bench_app_pg() { return pg(); }

// ------------------------------------------------------------------------------------------------ fault finding
// Console "!bn-diag" (USB only): the first power-up's switch-on sequence one step at a time, each step's readings
// printed, then the supply held at 3.3 V, 0.5 A limit for hold_s seconds while the board's own meter is moved from
// test point to test point (its reading is printed every second). Any key ends it. Never above 3.3 V set; off if
// the socket passes 4.5 V. Board 0003, 2026-12-13: the output stayed at 0.55 V with 1.0 V asked.
static float diag_meter() {
    String r;
    long uv = 0, a, b;
    if (rp_alive() && rp_cmd("METER", &r, 800) && sscanf(r.c_str(), "METER %ld %ld %ld", &uv, &a, &b) == 3) return uv / 1e6f;
    return NAN;
}

static void diag_line(const char *what) {
    float v, i;
    bn_avg(&v, &i);
    uint8_t d[24];
    bool dr = dac_read(d);
    Serial.printf("DIAG %-34s U20 %.3f V %+.1f mA, PGOOD %d, J3 %.2f V, VSYS %.2f V, OUT_FAULT_N %d, 0x21 in 0x%02X, DAC A %d "
                  "B %d D %d, meter %.3f V\n", what, v, i * 1000, pg(), pt_vin_v(), ina_bus_v(ADDR_U_BAT_INA),
                  rp_alive() ? rp_get("OUT_FAULT_N") : -1, exp2_in() & 0xFF, dr ? dac_code(d, 0, false) : -1,
                  dr ? dac_code(d, 1, false) : -1, dr ? dac_code(d, 3, false) : -1, diag_meter());
}

// The shape of any ripple, with no scope: the RP2350's scope ADC (25,000 readings a second, 32 mV a code) watches the
// socket through the meter leads for windows of 1 to 200 ms. The window at which rise - dip stops growing is about
// the ripple's period (board 0003, 2026-12-14: 1.1 V every 3 to 5 ms at 3.3 V with 10 mA drawn, flat at 100 mA).
static void diag_wave(bool full) {
    if (!rp_alive()) return;
    static const int WIN[] = {1, 2, 5, 10, 50, 200};
    for (int w : WIN) {
        if (!full && w != 10 && w != 50) continue;
        for (int k = 0; k < (full ? 3 : 2); k++) {
            char c[24];
            String r;
            int rise = 0, dip = 0, at = 0, n = 0;
            snprintf(c, sizeof c, "SWATCH %d", w);
            if (rp_cmd(c, &r, w + 1500) && sscanf(r.c_str(), "SWATCH %d %d %d %d", &rise, &dip, &at, &n) == 4)
                Serial.printf("DIAG wave %3d ms: rise %d mV, dip %d mV, span %d mV (%d readings)\n", w, rise, dip,
                              rise - dip, n);
            else Serial.printf("DIAG wave %3d ms: no answer\n", w);
        }
    }
}

void bench_diag(int hold_s, bool battery) {
    if (!exp_ready() || !g_dac_ok) {
        Serial.println("DIAG needs the expanders and the DAC's stored power-up codes (run the tests once first)");
        return;
    }
    bench_off();
    delay(300);
    diag_line("all off");
    exp_set(battery ? EXP_BN_BAT_REQ : EXP_BN_EN_REQ, true);
    delay(300);
    diag_line(battery ? "battery feed on (U18)" : "input switch on (U17)");
    String why;
    if (!bn_enable(&why)) {
        Serial.printf("DIAG converter not enabled: %s\n", why.c_str());
        bench_off();
        return;
    }
    delay(500);
    diag_line("converter EN on, A 0, B 0");
    dac_set(1, code_for_i(0.5f));
    delay(500);
    diag_line("limit 0.5 A (B up), A still 0");
    const struct { float v, a; const char *what; } STEP[] = {{1.0f, 0.5f, "set 1.0 V, limit 0.5 A"},
                                                             {1.0f, 3.0f, "set 1.0 V, limit 3 A"},
                                                             {1.5f, 3.0f, "set 1.5 V, limit 3 A"},
                                                             {2.0f, 3.0f, "set 2.0 V, limit 3 A"},
                                                             {2.5f, 3.0f, "set 2.5 V, limit 3 A"},
                                                             {3.0f, 3.0f, "set 3.0 V, limit 3 A"},
                                                             {3.3f, 3.0f, "set 3.3 V, limit 3 A"},
                                                             {3.3f, 0.5f, "set 3.3 V, limit 0.5 A"}};
    for (auto &st : STEP) {
        bn_set(st.v, st.a);
        delay(1500);
        diag_line(st.what);
        diag_wave(false);                      // ripple at each set point: where does it begin?
        if (bn_v() > 4.5f) {
            bench_off();
            Serial.println("DIAG the socket passed 4.5 V: off");
            return;
        }
    }
    Serial.printf("DIAG holding 3.3 V set for %d s: move the meter's red lead to TP18 (BENCH_VIN, want J3's volts), TP17 "
                  "(BN_INJ), TP16 (BN_PG), TP19 (BENCH_OUT). Any key ends it.\n", hold_s);
    diag_wave(true);
    while (Serial.available()) Serial.read();
    for (int s = 0; s < hold_s && !Serial.available(); s++) {
        delay(1000);
        float v = bn_v();
        Serial.printf("DIAG hold %3d s: meter %.3f V, U20 %.3f V, PGOOD %d\n", s + 1, diag_meter(), v, pg());
        if (v > 4.5f) break;
    }
    while (Serial.available()) Serial.read();
    bench_off();
    delay(300);
    diag_line("all off again");
}

void tests_bench() {
    test_bench_first();
    test_bench_bat();
    test_bench_ua();
    bench_off();
    if (result_of(T_BENCH_FIRST) == R_PASS || result_of(T_BENCH_FIRST) == R_CHECK)
        ask("Bench steps done: take the load and the scope off the bench socket and unplug USB-C IN, then OK.", 120000);
}

// Console "!bn-map" / "!bn-map-bat" (USB only): the ripple against the set point, 1.0 to 5.0 V, about a minute, with a
// light load on the socket (330 ohm: 76 mW at 5 V) and the probe's own meter leads on it. Limit 0.5 A. Off if the
// socket passes 6.5 V. Board 0003, 2026-12-14: fed from J3 at 5.4 V the output rippled 1.15 V at 3.3 V set and was
// flat at 3.0 V and below; fed from the battery it was flat at every set point to 3.3 V.
void bench_map(bool battery) {
    if (!exp_ready() || !g_dac_ok) {
        Serial.println("MAP needs the expanders and the DAC's stored power-up codes (run the tests once first)");
        return;
    }
    bench_off();
    delay(300);
    exp_set(battery ? EXP_BN_BAT_REQ : EXP_BN_EN_REQ, true);
    delay(300);
    String why;
    if (!bn_enable(&why)) {
        Serial.printf("MAP converter not enabled: %s\n", why.c_str());
        bench_off();
        return;
    }
    delay(500);
    static const float SET[] = {1.0f, 2.0f, 2.5f, 2.8f, 3.0f, 3.1f, 3.2f, 3.3f, 3.4f, 3.5f, 3.75f, 4.0f, 4.25f, 4.5f, 4.75f, 5.0f};
    for (float sv : SET) {
        bn_set(sv, 0.5f);
        delay(1500);
        float v, i, peak = 0, low = 99;
        bn_avg(&v, &i);
        int span[2] = {-1, -1};
        for (int k = 0; k < 2; k++) {
            String r;
            int rise, dip, at, n;
            if (rp_alive() && rp_cmd(k ? "SWATCH 50" : "SWATCH 10", &r, 1600) &&
                sscanf(r.c_str(), "SWATCH %d %d %d %d", &rise, &dip, &at, &n) == 4) span[k] = rise - dip;
        }
        for (int k = 0; k < 20; k++) {
            float x = bn_v();
            peak = max(peak, x);
            low = min(low, x);
            delay(5);
        }
        Serial.printf("MAP set %.2f V: U20 %.3f V (%.3f to %.3f) %+.1f mA, PGOOD %d, input %.2f V, meter %.3f V, ripple %d mV "
                      "in 10 ms, %d mV in 50 ms\n", sv, v, low, peak, i * 1000, pg(),
                      battery ? ina_bus_v(ADDR_U_BAT_INA) : pt_vin_v(), diag_meter(), span[0], span[1]);
        if (peak > 6.5f) {
            Serial.println("MAP the socket passed 6.5 V: off");
            break;
        }
    }
    bench_off();
    delay(300);
    Serial.println("MAP done, all off");
}

// Fine look at the band where the output swings (K19): the same switch-on as bench_map, then 3.0 to 3.8 V in 50 mV
// steps going up, the same going down, and the 3.3 V set point reached four ways (a jump up from 1.0 V, a jump down
// from 5.0 V, 10 mV steps from 3.2 V, and a long stay). It tells a fixed band from one that depends on how the set
// point was reached. From the battery nothing goes above 5.0 V set; from USB-C IN the start may be up to 11.2 V. Off
// 1.5 V above the highest set point (6.5 V at least) at the socket.
static float g_fine_off = 6.5f;                                // the socket level that ends a fine sweep (bench_fine sets it)
static bool fine_line(const char *tag, bool battery) {
    float v, i, peak = 0, low = 99;
    bn_avg(&v, &i);
    int span[2] = {-1, -1};
    for (int k = 0; k < 2; k++) {
        String r;
        int rise, dip, at, n;
        if (rp_alive() && rp_cmd(k ? "SWATCH 50" : "SWATCH 10", &r, 1600) &&
            sscanf(r.c_str(), "SWATCH %d %d %d %d", &rise, &dip, &at, &n) == 4) span[k] = rise - dip;
    }
    for (int k = 0; k < 20; k++) {
        float x = bn_v();
        peak = max(peak, x);
        low = min(low, x);
        delay(5);
    }
    float bat = 0;                                              // U57: battery current, mean of 16 (5 mohm, 2.5 uV a count)
    int nb = 0;
    for (int k = 0; k < 16; k++) {
        int16_t raw;
        if (ina_shunt_raw(ADDR_U_BAT_INA, &raw)) {
            bat += raw * 2.5e-6f / 0.005f;
            nb++;
        }
        delay(2);
    }
    Serial.printf("FINE %s: code %d, U20 %.3f V (%.3f to %.3f) %+.1f mA, PGOOD %d, input %.2f V, ripple %d mV in 10 ms, "
                  "%d mV in 50 ms, battery %+.0f mA, OUT_FAULT_N %d\n", tag, g_code_v, v, low, peak, i * 1000, pg(),
                  battery ? ina_bus_v(ADDR_U_BAT_INA) : pt_vin_v(), span[0], span[1], nb ? bat / nb * 1000 : NAN,
                  rp_alive() ? rp_get("OUT_FAULT_N") : -1);
    if (peak > g_fine_off) {
        Serial.printf("FINE the socket passed %.1f V: off\n", g_fine_off);
        return false;
    }
    return true;
}

void bench_fine(bool battery, float lo) {
    lo = constrain(lo, 1.0f, battery ? 4.2f : 11.2f);           // the sweep covers lo to lo + 0.8 V: 5.0 V at most from the
                                                                // battery, 12.0 V from USB-C IN (for a 9 or 12 V source)
    float top = max(5.0f, lo + 0.8f);                           // the jump down starts here
    g_fine_off = max(6.5f, top + 1.5f);                         // off 1.5 V above the highest set point
    float mid = lo + 0.3f;                                      // the set point reached four ways
    if (!exp_ready() || !g_dac_ok) {
        Serial.println("FINE needs the expanders and the DAC's stored power-up codes (run the tests once first)");
        return;
    }
    bench_off();
    delay(300);
    exp_set(battery ? EXP_BN_BAT_REQ : EXP_BN_EN_REQ, true);
    delay(300);
    String why;
    if (!bn_enable(&why)) {
        Serial.printf("FINE converter not enabled: %s\n", why.c_str());
        bench_off();
        return;
    }
    delay(500);
    char tag[40];
    bool ok = true;
    bn_set(lo, 0.5f);
    delay(1500);
    for (int k = 0; ok && k <= 16; k++) {                       // up
        float sv = lo + 0.05f * k;
        bn_set(sv, 0.5f);
        delay(1000);
        snprintf(tag, sizeof tag, "up   %.2f V", sv);
        ok = fine_line(tag, battery);
    }
    for (int k = 16; ok && k >= 0; k--) {                       // down
        float sv = lo + 0.05f * k;
        bn_set(sv, 0.5f);
        delay(1000);
        snprintf(tag, sizeof tag, "down %.2f V", sv);
        ok = fine_line(tag, battery);
    }
    if (ok) {                                                   // a jump up from 1.0 V
        bn_set(1.0f, 0.5f);
        delay(1500);
        bn_set(mid, 0.5f);
        delay(1500);
        snprintf(tag, sizeof tag, "%.2f V from 1.0 V", mid);
        ok = fine_line(tag, battery);
    }
    if (ok) {                                                   // a jump down from 5.0 V
        bn_set(top, 0.5f);
        delay(1500);
        bn_set(mid, 0.5f);
        delay(1500);
        snprintf(tag, sizeof tag, "%.2f V from %.1f V", mid, top);
        ok = fine_line(tag, battery);
    }
    if (ok) {                                                   // 10 mV steps from 3.2 V
        bn_set(mid - 0.1f, 0.5f);
        delay(1500);
        for (int k = 1; k <= 10; k++) {
            bn_set(mid - 0.1f + 0.01f * k, 0.5f);
            delay(300);
        }
        delay(1000);
        snprintf(tag, sizeof tag, "%.2f V in 10 mV steps", mid);
        ok = fine_line(tag, battery);
    }
    for (int k = 0; ok && k < 5; k++) {                         // and staying there
        delay(2000);
        snprintf(tag, sizeof tag, "%.2f V stay %d s", mid, 4 * (k + 1));
        ok = fine_line(tag, battery);
    }
    bench_off();
    delay(300);
    Serial.println("FINE done, all off");
}
