// I2C parts: the bus and its switch U59, the BQ25619 charger, the MAX17048 gauge, the battery INA226, both TCA6408A
// expanders and the watchdog U60 that resets them, the pass-through and target-supply INA226s and the FUSB302B. The
// bench supply's parts and the DAC are in bench.cpp.
// Register addresses and scalings are from each part's datasheet; README.md lists the ones to confirm on the first board.
// The bring-up writes no charger register: the BQ25619 runs on its power-up defaults (PSEL high: 500 mA input limit).
// The rules followed here are DESIGN_NOTES_revA.md's "Firmware notes from the schematic" (I2C switch, watchdog, boot).
#include <Wire.h>
#include <esp_timer.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <freertos/task.h>
#include "bringup.h"

// ------------------------------------------------------------------------------------------------ bus and switch
// One recursive lock covers the bus: the main task's helpers and the watchdog kick task share it, and a caller can hold
// it across several helpers (i2c_lock). Every helper writes the switch's control register before its transfer, so a
// reset pulse (which leaves no channel selected) or the kick task (always channel 0) never sends a transfer astray.
static SemaphoreHandle_t g_bus = nullptr;
static volatile int g_ch = 0;                  // the channel the helpers use: 0 the board, 1 the Qwiic and Lepton sockets
static TaskHandle_t g_wd_task = nullptr;

void i2c_lock() {
    if (!g_bus) g_bus = xSemaphoreCreateRecursiveMutex();     // first called from setup(), before the kick task exists
    xSemaphoreTakeRecursive(g_bus, portMAX_DELAY);
}

void i2c_unlock() { xSemaphoreGiveRecursive(g_bus); }

struct BusLock {
    BusLock() { i2c_lock(); }
    ~BusLock() { i2c_unlock(); }
};

static void bus_begin() {
    Wire.begin(PIN_S3_SDA, PIN_S3_SCL, 100000);   // 100 kHz until bring-up has measured the rise (DESIGN_NOTES)
    Wire.setTimeOut(50);                          // a stuck bus fails the transfer instead of hanging the run
}

static bool sw_write(uint8_t v) {
    Wire.beginTransmission(ADDR_U_I2C_MUX);
    Wire.write(v);
    return Wire.endTransmission() == 0;
}

static bool sel() {                            // 0x01 channel 0, 0x02 channel 1, never both
    wd_alive();
    return sw_write(g_ch ? 0x02 : 0x01);
}

static bool raw_present(uint8_t addr) {
    Wire.beginTransmission(addr);
    return Wire.endTransmission() == 0;
}

static bool raw_read8(uint8_t addr, uint8_t reg, uint8_t *v) {
    Wire.beginTransmission(addr);
    Wire.write(reg);
    if (Wire.endTransmission(false) != 0) return false;
    if (Wire.requestFrom((int)addr, 1) != 1) return false;
    *v = Wire.read();
    return true;
}

static bool raw_write8(uint8_t addr, uint8_t reg, uint8_t v) {
    Wire.beginTransmission(addr);
    Wire.write(reg);
    Wire.write(v);
    return Wire.endTransmission() == 0;
}

int i2c_use(int ch) {
    BusLock l;
    int old = g_ch;
    g_ch = ch ? 1 : 0;
    return old;
}

bool i2c_switch_write(uint8_t v) {
    BusLock l;
    return sw_write(v);
}

bool i2c_switch_read(uint8_t *v) {
    BusLock l;
    if (Wire.requestFrom((int)ADDR_U_I2C_MUX, 1) != 1) return false;
    *v = Wire.read();
    return true;
}

bool i2c_present(uint8_t addr) {
    BusLock l;
    return sel() && raw_present(addr);
}

bool i2c_read8(uint8_t addr, uint8_t reg, uint8_t *v) {
    BusLock l;
    return sel() && raw_read8(addr, reg, v);
}

bool i2c_write8(uint8_t addr, uint8_t reg, uint8_t v) {
    BusLock l;
    return sel() && raw_write8(addr, reg, v);
}

bool i2c_read16be(uint8_t addr, uint8_t reg, uint16_t *v) {
    BusLock l;
    if (!sel()) return false;
    Wire.beginTransmission(addr);
    Wire.write(reg);
    if (Wire.endTransmission(false) != 0) return false;
    if (Wire.requestFrom((int)addr, 2) != 2) return false;
    uint8_t hi = Wire.read();
    *v = (uint16_t)hi << 8 | Wire.read();
    return true;
}

bool i2c_write16be(uint8_t addr, uint8_t reg, uint16_t v) {
    BusLock l;
    if (!sel()) return false;
    Wire.beginTransmission(addr);
    Wire.write(reg);
    Wire.write(v >> 8);
    Wire.write(v & 0xFF);
    return Wire.endTransmission() == 0;
}

bool i2c_write_bytes(uint8_t addr, const uint8_t *buf, int n) {
    BusLock l;
    if (!sel()) return false;
    Wire.beginTransmission(addr);
    Wire.write(buf, n);
    return Wire.endTransmission() == 0;
}

bool i2c_read_regs(uint8_t addr, uint8_t reg, uint8_t *buf, int n) {
    BusLock l;
    if (!sel()) return false;
    Wire.beginTransmission(addr);
    Wire.write(reg);
    if (Wire.endTransmission(false) != 0) return false;
    if (Wire.requestFrom((int)addr, n) != n) return false;
    for (int i = 0; i < n; i++) buf[i] = Wire.read();
    return true;
}

bool i2c_read_bytes(uint8_t addr, uint8_t *buf, int n) {
    BusLock l;
    if (!sel()) return false;
    if (Wire.requestFrom((int)addr, n) != n) return false;
    for (int i = 0; i < n; i++) buf[i] = Wire.read();
    return true;
}

bool i2c_read_reg16(uint8_t addr, uint16_t reg, uint16_t *v) {
    BusLock l;
    if (!sel()) return false;
    Wire.beginTransmission(addr);
    Wire.write(reg >> 8);
    Wire.write(reg & 0xFF);
    if (Wire.endTransmission(false) != 0) return false;
    if (Wire.requestFrom((int)addr, 2) != 2) return false;
    uint8_t hi = Wire.read();
    *v = (uint16_t)hi << 8 | Wire.read();
    return true;
}

static String addr_list(const bool seen[128]) {
    String found;
    for (int a = 1; a < 127; a++)
        if (seen[a]) found += String(found.length() ? " " : "") + "0x" + String(a, HEX);
    return found.length() ? found : String("nothing");
}

String i2c_scan(bool seen[128]) {
    BusLock l;
    for (int a = 0; a < 128; a++) seen[a] = false;
    for (int a = 1; a < 127; a++) seen[a] = sel() && raw_present(a);
    return addr_list(seen);
}

// Nine clocks with SDA released, then a stop: frees a part left holding SDA low mid-byte (a reset pulse can cut the
// switch off in the middle of a transfer). Open-drain by hand: low = output low, high = input (the pull-up).
static void od_low(int pin) {
    digitalWrite(pin, LOW);                    // the pin is a GPIO input here, so this only sets the level for OUTPUT
    pinMode(pin, OUTPUT);
}

static void nine_clocks_and_stop() {
    pinMode(PIN_S3_SDA, INPUT);
    pinMode(PIN_S3_SCL, INPUT);
    delayMicroseconds(5);
    for (int i = 0; i < 9; i++) {
        od_low(PIN_S3_SCL);
        delayMicroseconds(5);
        pinMode(PIN_S3_SCL, INPUT);
        delayMicroseconds(5);
    }
    od_low(PIN_S3_SCL);                        // a stop: SDA low while SCL is low, SCL up, then SDA up
    delayMicroseconds(3);
    od_low(PIN_S3_SDA);
    delayMicroseconds(3);
    pinMode(PIN_S3_SCL, INPUT);
    delayMicroseconds(5);
    pinMode(PIN_S3_SDA, INPUT);
    delayMicroseconds(5);
}

void i2c_bus_clear(int ch) {
    BusLock l;
    Wire.end();
    nine_clocks_and_stop();                    // the S3's own lines (and any channel still selected)
    bus_begin();
    if (ch >= 0 && sw_write(ch ? 0x02 : 0x01)) {
        Wire.end();
        nine_clocks_and_stop();                // through the switch to the channel's parts
        bus_begin();
    }
}

// ------------------------------------------------------------------------------------------------ start-up
// The expanders and the DAC keep their state through a software restart of the S3, and a restart that is back inside
// 1.12 s gets no reset pulse from U60. So the first thing the S3 does is turn everything off in the off order
// (DESIGN_NOTES: DAC A to 0, the converter's EN, then the input switches): DAC channel A down to 0 at 1 V/ms, U29's
// configuration to all inputs (converter EN, discharge), then U55's (input switches, target supply), each read back
// and retried for 300 ms (a first access can fall inside a reset pulse); the pull resistors then hold every control
// off. Then the DAC's other safe codes and no switch channel (project rule: a defined off state at power-up and
// reset). What it found is kept for the expander and reset tests.
int g_exp_boot[2][3] = {{-1, -1, -1}, {-1, -1, -1}};   // [U55, U29][config, output, polarity] at start-up, -1 unread
int g_dac_boot[2] = {-1, -1};                            // DAC channel A (volts) and B (current) codes at start-up
uint32_t g_safe_us = 0;                                  // esp_timer time when every output was off again (confirmed)
bool g_safe_ok = false;                                  // every off write read back
uint32_t g_wd_noted = 0;                                 // watchdog resets already reported (result() notes new ones)
static bool g_exp_ok = false;
static uint8_t g_exp_out = 0, g_exp2_out = EXP2_SAFE_OUT;   // output registers as last written (P4 is the kick)

// one expander register written and read back on channel 0, retried for 300 ms
static bool exp_write_checked(uint8_t addr, uint8_t reg, uint8_t v) {
    uint32_t t0 = millis();
    for (;;) {
        uint8_t r = 0;
        if (sw_write(0x01) && raw_write8(addr, reg, v) && raw_read8(addr, reg, &r) && r == v) return true;
        if (millis() - t0 > 300) return false;
        delay(10);
    }
}

void safe_at_boot() {
    BusLock l;
    bus_begin();
    i2c_bus_clear(0);
    static const uint8_t REG[3] = {3, 1, 2};
    static const uint8_t ADDR[2] = {ADDR_U_EXP, ADDR_U_EXP2};
    uint32_t t0 = millis();
    for (;;) {                                 // what was there: a first access can fall inside a reset pulse
        bool all = sw_write(0x01);
        uint8_t v;
        for (int e = 0; e < 2 && all; e++)
            for (int i = 0; i < 3; i++) {
                if (g_exp_boot[e][i] >= 0) continue;
                if (raw_read8(ADDR[e], REG[i], &v)) g_exp_boot[e][i] = v;
                else all = false;
            }
        if (all || millis() - t0 > 300) break;
        delay(10);
    }
    uint8_t d[24];
    bool dac = dac_read(d);
    if (dac) {
        g_dac_boot[0] = dac_code(d, 0, false);
        g_dac_boot[1] = dac_code(d, 1, false);
    }
    bool a0 = dac_a_down(dac ? g_dac_boot[0] : 0);   // 1. the bench set point first
    bool e2 = exp_write_checked(ADDR_U_EXP2, 3, 0xFF);   // 2. U29: converter EN, discharge, the kick
    bool e1 = exp_write_checked(ADDR_U_EXP, 3, 0xFF);    // 3. U55: input switches, target supply, ports
    g_exp_ok = false;
    bool codes = false;                        // 4. B 0, C the floor, D 240 (A stays 0)
    for (uint32_t t1 = millis(); !(codes = dac_safe_codes()) && millis() - t1 < 300;) delay(10);
    sw_write(0x00);                            // no channel
    g_safe_ok = a0 && e1 && e2 && codes;
    if (g_safe_ok) g_safe_us = (uint32_t)esp_timer_get_time();
}

// ------------------------------------------------------------------------------------------------ TCA6408A x2
bool exp_ready() { return g_exp_ok; }

// After a reset pulse (or at start): bus clear, channel 0, then each expander's output register before its
// configuration register (a reset leaves the output register at 0xff: config first would switch everything on).
// U29 goes first with the kick line high, so making P4 an output is the first kick. Retries for 300 ms, the longest a
// pulse lasts. Every output ends off.
bool exp_restore() {
    BusLock l;
    uint32_t t0 = millis();
    for (;;) {
        i2c_bus_clear(0);
        g_exp_out = 0;
        g_exp2_out = EXP2_SAFE_OUT | 1 << EXP2_WD_KICK;
        bool ok = sw_write(0x01) && raw_write8(ADDR_U_EXP2, 1, g_exp2_out) && raw_write8(ADDR_U_EXP2, 3, EXP2_CONFIG) &&
                  raw_write8(ADDR_U_EXP, 1, g_exp_out) && raw_write8(ADDR_U_EXP, 3, 0x00);
        if (ok) return true;
        if (millis() - t0 > 300) return false;
        delay(20);
    }
}

bool exp_set(int bit, bool on) {
    BusLock l;
    if (!g_exp_ok) return false;
    wd_alive();
    g_exp_out = on ? (g_exp_out | 1 << bit) : (g_exp_out & ~(1 << bit));
    return sw_write(0x01) && raw_write8(ADDR_U_EXP, 1, g_exp_out);    // the expanders are on channel 0 whatever g_ch is
}

bool exp2_set(int bit, bool on) {
    BusLock l;
    if (!g_exp_ok || bit == EXP2_WD_KICK) return false;                // the kick belongs to the kick task
    wd_alive();
    g_exp2_out = on ? (g_exp2_out | 1 << bit) : (g_exp2_out & ~(1 << bit));
    return sw_write(0x01) && raw_write8(ADDR_U_EXP2, 1, g_exp2_out);
}

int exp_in() {
    BusLock l;
    uint8_t v;
    wd_alive();
    return sw_write(0x01) && raw_read8(ADDR_U_EXP, 0, &v) ? v : -1;
}

int exp2_in() {
    BusLock l;
    uint8_t v;
    wd_alive();
    return sw_write(0x01) && raw_read8(ADDR_U_EXP2, 0, &v) ? v : -1;
}

// ------------------------------------------------------------------------------------------------ the watchdog kick
// A task toggles 0x21 P4 about every 250 ms while the main task shows it is alive (its bus calls and waits call
// wd_alive). If the main task stops for 8 s the kicks stop, and U60 resets the expanders 1.12 to 2.24 s later: every
// output off. Before each kick the task reads U29's configuration: 0xff means a reset pulse came (an S3 that was too
// slow, or the watchdog test), so it restores the off state and counts it for result() to report.
static const uint32_t WD_ALIVE_MS = 8000;
static volatile uint32_t g_alive_ms = 0, g_kick_ms = 0, g_resets = 0;
static volatile bool g_hold = false;

void wd_alive() {
    if (xTaskGetCurrentTaskHandle() != g_wd_task) g_alive_ms = millis();
}

void wd_hold(bool hold) { g_hold = hold; }
uint32_t wd_last_kick_ms() { return g_kick_ms; }
uint32_t wd_resets_seen() { return g_resets; }

static void wd_task(void *) {
    TickType_t last = xTaskGetTickCount();
    int odd = 0;                               // passes in a row with U29's configuration unread or unexpected
    for (;;) {
        vTaskDelayUntil(&last, pdMS_TO_TICKS(250));
        if (millis() - g_alive_ms > WD_ALIVE_MS) continue;
        BusLock l;
        if (g_hold) continue;                  // checked under the lock: no kick slips in after the test holds them
        uint8_t cfg = 0;
        bool read = sw_write(0x01) && raw_read8(ADDR_U_EXP2, 3, &cfg);
        if (read && cfg == EXP2_CONFIG) {
            odd = 0;
            uint8_t o = g_exp2_out ^ 1 << EXP2_WD_KICK;
            if (raw_write8(ADDR_U_EXP2, 1, o)) {   // the shadow follows only a write that went through
                g_exp2_out = o;
                g_kick_ms = millis();
            }
            continue;
        }
        // 0xff: a reset pulse came (all inputs). A failed read or another value twice in a row: restore too (it clears
        // the bus first). Once is a glitch: no kick this pass (U60 allows 1.12 s).
        if (!(read && cfg == 0xFF) && ++odd < 2) continue;
        odd = 0;
        if (g_exp_ok && exp_restore()) {
            g_kick_ms = millis();
            g_resets = g_resets + 1;
        }
    }
}

void wd_start() {
    {
        BusLock l;
        g_exp_ok = exp_restore();
        if (g_exp_ok) g_kick_ms = millis();
    }
    g_alive_ms = millis();
    if (!g_wd_task) xTaskCreatePinnedToCore(wd_task, "wd_kick", 4096, nullptr, 2, &g_wd_task, 1);
}

// ------------------------------------------------------------------------------------------------ expander tests
// What the start-up registers say: the power-on values, the state this firmware leaves, or something else.
static String boot_note(int e, uint8_t fw_config) {
    const int *b = g_exp_boot[e];
    if (b[0] < 0) return "start-up values not read; ";
    if (b[2] != 0x00) return String("polarity register 0x") + String(b[2], HEX) + " at start-up (nothing writes it; "
                             "power-on value 0x00); ";
    if (b[0] == 0xFF && b[1] == 0xFF) return "";                       // power-on values: all inputs
    if (b[0] == fw_config) return "";                                  // left as this firmware sets it (S3 restart)
    return String("config 0x") + String(b[0], HEX) + " at start-up (power-on value 0xff, this firmware 0x" +
           String(fw_config, HEX) + "); ";
}

static const char *boot_kind(int e, uint8_t fw_config) {
    const int *b = g_exp_boot[e];
    if (b[0] == 0xFF && b[1] == 0xFF && b[2] == 0) return "power-on values (all inputs)";
    if (b[0] == fw_config) return "as an earlier run left it (S3 restart inside 1.12 s: no reset pulse)";
    return "other values";
}

static void test_expander() {
    BusLock l;
    uint8_t in = 0;
    if (!sw_write(0x01) || !raw_read8(ADDR_U_EXP, 0, &in)) {
        result(T_EXPANDER, R_FAIL, "no answer at 0x%02X (" REF_U_EXP ")", ADDR_U_EXP);
        return;
    }
    String note = boot_note(0, 0x00);
    g_exp_out = 0;
    if (!raw_write8(ADDR_U_EXP, 1, 0x00) || !raw_write8(ADDR_U_EXP, 3, 0x00)) {
        result(T_EXPANDER, R_FAIL, "write failed (" REF_U_EXP ")");
        return;
    }
    delay(2);
    String bad;
    if (!raw_read8(ADDR_U_EXP, 0, &in) || in != 0x00) bad += String("all low read 0x") + String(in, HEX) + "; ";
    // toggle the controls that switch nothing big; the bench input switch and battery feed (P5, P6) are only read low.
    // VT_EN_REQ only with the DAC's channel C at the target supply's floor (1.2 V for 2 ms)
    uint8_t d[24];
    bool vt = g_dac_ok && dac_read(d) && dac_reg_ok(d, 2, g_vt_floor);
    static const char *NAME[] = {"USB_SEL", "PU_EN", "RFDET_EN", "VT_EN_REQ", "LCD_RST_N", "BN_EN_REQ", "BN_BAT_REQ",
                                 "QW_EN"};
    for (int b : {EXP_USB_SEL, EXP_PU_EN, EXP_RFDET_EN, EXP_VT_EN_REQ, EXP_LCD_RST_N, EXP_QW_EN}) {
        if (b == EXP_VT_EN_REQ && !vt) continue;
        sw_write(0x01);
        raw_write8(ADDR_U_EXP, 1, 1 << b);
        delay(2);
        raw_read8(ADDR_U_EXP, 0, &in);
        if (in != (1 << b)) bad += String(NAME[b]) + " high read 0x" + String(in, HEX) + "; ";
        raw_write8(ADDR_U_EXP, 1, 0x00);
        delay(2);
    }
    g_exp_ok = true;
    String vt_note = vt ? "" : g_dac_ok ? " (VT_EN_REQ only read low: the DAC's channel C is not at the floor code)"
                                        : " (VT_EN_REQ only read low: the DAC's power-up codes are not stored yet)";
    if (bad.length())
        result(T_EXPANDER, R_FAIL, "%soutput readback wrong (stuck, shorted or swapped control on " REF_U_EXP "): %s",
               note.c_str(), bad.c_str());
    else if (note.length() || !vt)
        result(T_EXPANDER, R_CHECK, "%seach output toggled reads back%s", note.c_str(), vt_note.c_str());
    else
        result(T_EXPANDER, R_PASS, "start-up: %s; USB_SEL, PU_EN, RFDET_EN, VT_EN_REQ, LCD_RST_N, QW_EN read back high "
               "and low; BN_EN_REQ, BN_BAT_REQ low", boot_kind(0, 0x00));
}

static void test_expander2() {
    BusLock l;
    uint8_t in = 0;
    if (!sw_write(0x01) || !raw_read8(ADDR_U_EXP2, 0, &in)) {
        result(T_EXPANDER2, R_FAIL, "no answer at 0x%02X (" REF_U_EXP2 ")", ADDR_U_EXP2);
        return;
    }
    String note = boot_note(1, EXP2_CONFIG);
    g_exp2_out = (EXP2_SAFE_OUT & ~(1 << EXP2_WD_KICK)) | (g_exp2_out & 1 << EXP2_WD_KICK);
    if (!raw_write8(ADDR_U_EXP2, 1, g_exp2_out) || !raw_write8(ADDR_U_EXP2, 3, EXP2_CONFIG)) {
        result(T_EXPANDER2, R_FAIL, "write failed (" REF_U_EXP2 ")");
        return;
    }
    delay(2);
    const uint8_t MASK = 0xFF & ~(1 << EXP2_BN_PG);
    String bad;
    raw_read8(ADDR_U_EXP2, 0, &in);
    int pg = in >> EXP2_BN_PG & 1;
    if ((in & MASK) != g_exp2_out) bad += String("safe state read 0x") + String(in, HEX) + " (wrote 0x" +
                                          String(g_exp2_out, HEX) + "); ";
    // the discharge gate (P5) only with the bench socket near 0 V (a source left on it would heat the PTCs, C7)
    float bn = ina_bus_v(ADDR_U_BN_INA);
    bool dis = bn >= 0 && bn < 1.0f;
    // P0 (Lepton CS: its buffers have no supply while the Qwiic rail is off), P3 (the 3V3 converter's mode: 2 ms in
    // power save), P4 (the kick: a toggle is a kick), P5, P6, P7: each flipped and back. P1 (converter EN) only read low.
    static const int FLIP[] = {EXP2_LEP_CS_N, EXP2_BB_PS, EXP2_WD_KICK, EXP2_BN_DIS, 6, 7};
    for (int b : FLIP) {
        if (b == EXP2_BN_DIS && !dis) continue;
        uint8_t o = g_exp2_out ^ (1 << b);
        sw_write(0x01);
        raw_write8(ADDR_U_EXP2, 1, o);
        delay(2);
        raw_read8(ADDR_U_EXP2, 0, &in);
        if ((in & MASK) != o) bad += String("P") + b + " flipped read 0x" + String(in, HEX) + "; ";
        raw_write8(ADDR_U_EXP2, 1, g_exp2_out);
        delay(2);
    }
    String dis_note = dis ? "" : String(" (P5, the discharge gate, only read low: the bench socket reads ") +
                                 String(bn, 2) + " V)";
    if (bad.length())
        result(T_EXPANDER2, R_FAIL, "%sreadback wrong on " REF_U_EXP2 " (P0 LEP_CS_N, P1 BN_EN, P2 BN_PG, P3 BB_PS, P4 "
               "WD_KICK, P5 BN_DIS): %s", note.c_str(), bad.c_str());
    else if (note.length() || !dis)
        result(T_EXPANDER2, R_CHECK, "%sLEP_CS_N, BB_PS, the kick and P6-P7 read back; BN_EN low; BN_PG %d%s",
               note.c_str(), pg, dis_note.c_str());
    else
        result(T_EXPANDER2, R_PASS, "start-up: %s; LEP_CS_N, BB_PS (" REF_R_BB_PS_PU "), the kick (" REF_R_WD_KICK_PD "), "
               "BN_DIS (" REF_Q_BN_DIS ", " REF_R_BN_DIS_PD ") and spares P6-P7 read back both ways, BN_EN low, BN_PG "
               "reads %d (" REF_R_BN_PG " pull-up; the converter is unpowered)", boot_kind(1, EXP2_CONFIG), pg);
}

// ------------------------------------------------------------------------------------------------ watchdog (C6)
// With the target supply on at 3.3 V the kicks stop. U60 must pull EXP_RST_N low 1.12 to 2.24 s after the last kick,
// for 140 to 280 ms: the switch stops answering, then answers with no channel selected; both expanders come back with
// every pin an input (VT_EN_REQ low on its pull-down) and VIO falls. Without kicks the pulse comes again 1.26 to 2.52 s
// after the first one started. Then the kicks resume: the kick task restores the off state and no pulse follows.
static bool switch_kept(uint8_t want) {         // the switch answers and still holds what was written
    uint8_t v;
    return i2c_switch_read(&v) && v == want;
}

void test_watchdog(bool use_vio) {
    const int T = T_WATCHDOG;
    if (!exp_ready()) {
        result(T, R_SKIP, "the expanders are not set up");
        return;
    }
    String bad, info;
    bool vio = use_vio && g_dac_ok && vio_on(3300);
    delay(300);
    float v_on = vio ? ina_bus_v(ADDR_U_VT_INA) : -1;
    if (vio && (v_on < 3.0f || v_on > 3.6f)) {
        vio_off();
        vio = false;
        info += String("VIO read ") + String(v_on, 2) + " V at 3.3 V, so the test runs with the expanders alone; ";
    } else if (!vio) {
        info += "VIO not used (vio_supply did not pass, or no DAC codes): the expanders alone; ";
    }
    uint32_t resets0 = wd_resets_seen();
    wd_hold(true);
    i2c_lock();                                 // a kick in progress finishes; none starts after this
    i2c_switch_write(0x01);
    uint32_t last = wd_last_kick_ms();
    i2c_unlock();

    // the first pulse: the switch stops answering, or comes back empty
    uint32_t t1 = 0, t2 = 0, t3 = 0;
    while (millis() - last < 3000) {
        if (!switch_kept(0x01)) {
            t1 = millis();
            break;
        }
        delay(5);
    }
    if (!t1) {
        wd_hold(false);
        vio_off();
        result(T, R_FAIL, "no reset 3 s after the last kick: the watchdog " REF_U_WD " (WDI from 0x21 P4 with "
               REF_R_WD_KICK_PD "), its output EXP_RST_N (" REF_R_EXP_RST_PU ", " REF_C_EXP_RST ", test point "
               REF_TP_EXP_RST ")");
        return;
    }
    while (millis() - t1 < 1000) {             // the end of the pulse: the switch answers again, with no channel
        uint8_t v;
        if (i2c_switch_read(&v) && v == 0x00) {
            t2 = millis();
            break;
        }
        delay(2);
    }
    uint32_t timeout = t1 - last, pulse = t2 ? t2 - t1 : 0;
    info += String("reset ") + timeout + " ms after the last kick";
    if (timeout < 1110 || timeout > 2250) bad += String("reset came ") + timeout + " ms after the last kick (1120-2240); ";
    if (!t2) bad += "the switch did not come back with no channel within 1 s of the reset; ";
    else if (pulse < 5) info += ", the switch answered during the pulse (its length: scope on " REF_TP_EXP_RST ")";
    else {
        info += String(" for ") + pulse + " ms";
        if (pulse < 130 || pulse > 290) bad += String("pulse ") + pulse + " ms (140-280); ";
    }
    // the expanders after the pulse: every pin an input, VT_EN_REQ low on its pull-down
    i2c_bus_clear(0);
    uint8_t c55 = 0, c29 = 0, in55 = 0xFF;
    bool r = i2c_read8(ADDR_U_EXP, 3, &c55) && i2c_read8(ADDR_U_EXP2, 3, &c29) && i2c_read8(ADDR_U_EXP, 0, &in55);
    if (!r) bad += "the expanders did not answer after the pulse; ";
    else if (c55 != 0xFF || c29 != 0xFF) bad += String("after the pulse config 0x") + String(c55, HEX) + " / 0x" +
                                                String(c29, HEX) + " (0xff: reset) on " REF_U_EXP " / " REF_U_EXP2 "; ";
    else if (in55 >> EXP_VT_EN_REQ & 1) bad += "VT_EN_REQ still high after the reset (its pull-down); ";
    else info += ", both expanders all inputs";
    // VIO while the pulses go on, then the next pulse
    i2c_switch_write(0x01);
    float v_late = -1;
    uint32_t t_late = 0;
    while (millis() - t1 < 3000) {
        if (!switch_kept(0x01)) {
            t3 = millis();
            break;
        }
        if (vio && millis() - t1 >= 1000 && !t_late) {
            v_late = ina_bus_v(ADDR_U_VT_INA);
            t_late = millis() - t1;
            i2c_switch_write(0x01);
        }
        delay(5);
    }
    if (!t3) bad += "no second pulse within 3 s of the first; ";
    else {
        info += String(", again ") + (t3 - t1) + " ms later";
        if (t3 - t1 < 1250 || t3 - t1 > 2530) bad += String("second pulse ") + (t3 - t1) + " ms after the first (1260-2520); ";
    }
    if (vio) {
        info += String("; VIO ") + String(v_on, 2) + " V before, " + String(v_late, 2) + " V " + t_late + " ms after";
        if (v_late < 0 || v_late > 2.5f) bad += String("VIO ") + String(v_late, 2) + " V " + t_late + " ms after the reset "
                                                "(should be falling, under 2.5 V); ";
    }
    // kicks again: the kick task restores the off state (after the pulse) and no pulse follows for 3 s
    wd_hold(false);
    uint32_t t4 = millis();
    while (wd_resets_seen() == resets0 && millis() - t4 < 1500) delay(10);
    bool restored = wd_resets_seen() != resets0;
    uint32_t t5 = millis();
    bool quiet = true;
    while (restored && millis() - t5 < 3000) {
        uint8_t v;
        if (!i2c_switch_read(&v) || v == 0x00) {
            quiet = false;
            break;
        }
        delay(5);
    }
    if (!restored) bad += "the kick task did not restore the expanders after the pulses; ";
    else if (!quiet) bad += "another pulse came with the kicks running again; ";
    else info += "; kicks back: outputs restored off, no pulse in 3 s";
    vio_off();
    g_wd_noted = wd_resets_seen();
    if (bad.length())
        result(T, R_FAIL, "%s(%s; watchdog " REF_U_WD ", EXP_RST_N " REF_R_EXP_RST_PU " / " REF_C_EXP_RST ", switch "
               REF_U_I2C_MUX ")", bad.c_str(), info.c_str());
    else
        result(T, R_PASS, "%s", info.c_str());
}

// ------------------------------------------------------------------------------------------------ INA226
float ina_bus_v(uint8_t addr) {
    uint16_t bus = 0;
    if (!i2c_read16be(addr, 0x02, &bus)) return -1;
    return bus * 1.25e-3f;
}

bool ina_shunt_raw(uint8_t addr, int16_t *raw) {
    uint16_t v;
    if (!i2c_read16be(addr, 0x01, &v)) return false;
    *raw = (int16_t)v;
    return true;
}

// IDs, then bus volts and shunt current; idle_max: bus volts expected at rest (nothing plugged in, output off)
static bool ina_ids(int test, uint8_t addr, const char *ref) {
    uint16_t mid = 0, did = 0;
    if (!i2c_read16be(addr, 0xFE, &mid) || !i2c_read16be(addr, 0xFF, &did)) {
        result(test, R_FAIL, "no answer at 0x%02X (%s)", addr, ref);
        return false;
    }
    if (mid != 0x5449 || (did != 0x2260 && did != 0x2261)) {   // die ID 0x2260 or 0x2261 by fab site
        result(test, R_FAIL, "%s IDs 0x%04X 0x%04X (INA226: 0x5449 0x2260)", ref, mid, did);
        return false;
    }
    return true;
}

static void test_ina(int test, uint8_t addr, const char *ref, const char *what, float shunt_ohm, float idle_max) {
    if (!ina_ids(test, addr, ref)) return;
    int16_t sh = 0;
    ina_shunt_raw(addr, &sh);
    float v = ina_bus_v(addr), i = sh * 2.5e-6f / shunt_ohm;
    // Board 0003, 2026-12-13: the expander test just before this pulses VT_EN_REQ, the target supply's output charges
    // to its 1.2 V floor and, with nothing on VIO, takes seconds to drain (bench mode reads 0.02 V at rest). Give a
    // rail that is falling up to 15 s to get under the limit before calling it.
    float v0 = v;
    uint32_t t0 = millis();
    while (v > idle_max && millis() - t0 < 15000) {
        delay(250);
        wd_alive();
        float n = ina_bus_v(addr);
        if (n >= v - 0.002f && millis() - t0 > 2000) break;   // not falling: a real level
        v = n;
    }
    if (v <= idle_max && v0 > idle_max) {
        result(test, R_PASS, "%s: IDs ok, bus fell from %.3f V to %.3f V in %.1f s (%s; the output drains slowly with "
               "no load), current %.1f mA", ref, v0, v, (millis() - t0) / 1000.0f, what, i * 1000);
        return;
    }
    if (v > idle_max)
        result(test, R_CHECK, "%s: IDs ok, but bus %.3f V at rest (expected under %.1f V: %s)", ref, v, idle_max, what);
    else
        result(test, R_PASS, "%s: IDs ok, bus %.3f V, current %.1f mA (%s)", ref, v, i * 1000, what);
}

// ------------------------------------------------------------------------------------------------ BQ25619
static void test_charger_id() {
    uint8_t pi = 0;
    if (!i2c_read8(ADDR_U_CHG, 0x0B, &pi)) {
        result(T_CHARGER_ID, R_FAIL, "no answer at 0x%02X (" REF_U_CHG ")", ADDR_U_CHG);
        return;
    }
    int pn = pi >> 3 & 0x0F;
    if (pn == 5)
        result(T_CHARGER_ID, R_PASS, "REG0B 0x%02X: PN 5 = BQ25619, revision %d", pi, pi & 7);
    else
        result(T_CHARGER_ID, R_FAIL, "REG0B 0x%02X: PN %d (the BQ25619 reads 5): wrong part fitted as " REF_U_CHG "?", pi,
               pn);
}

static void test_charger_status() {
    uint8_t st = 0, f1 = 0, f2 = 0, s1 = 0, s2 = 0;
    // REG09 (faults) and REG0A (status 1) latch: the first read shows what happened since power-up, the second now
    if (!i2c_read8(ADDR_U_CHG, 0x08, &st) || !i2c_read8(ADDR_U_CHG, 0x09, &f1) || !i2c_read8(ADDR_U_CHG, 0x09, &f2) ||
        !i2c_read8(ADDR_U_CHG, 0x0A, &s1) || !i2c_read8(ADDR_U_CHG, 0x0A, &s2)) {
        result(T_CHARGER_STATUS, R_FAIL, "status registers not readable (" REF_U_CHG ")");
        return;
    }
    static const char *CHRG[] = {"not charging", "pre-charge", "fast charge", "charge done"};
    static const char *NTC[] = {"normal", "?1", "warm", "cool", "?4", "cold", "hot", "?7"};
    int vbus = st >> 5 & 7, chrg = st >> 3 & 3, pg = st >> 2 & 1, therm = st >> 1 & 1, vsysr = st & 1;
    int ntc = f2 & 7, cf = f2 >> 4 & 3;
    String bad;
    if (vbus != 1) bad += String("VBUS_STAT ") + vbus + " (1 = USB host, 500 mA with PSEL high: console on " REF_J_USB
                          ", " REF_R_PSEL "); ";
    if (!pg) bad += "PG_STAT 0 (no good input on " REF_J_USB ": its over-voltage switch " REF_U_OWN_OVP " / " REF_Q_OWN_OVP "?); ";
    if (!(s2 & 0x80)) bad += "VBUS_GD 0; ";
    if (f2 & 0x40) bad += "boost fault; ";
    if (cf) bad += String("charge fault ") + cf + " (1 input, 2 thermal shutdown, 3 safety timer); ";
    if (f2 & 0x08) bad += "battery over-voltage; ";
    if (ntc != 0 && ntc != 2 && ntc != 3)
        bad += String("NTC ") + NTC[ntc] + " (" REF_TH_BAT " with " REF_R_TS1 " / " REF_R_TS2 ", or the pack's; jumper "
               "JP1); ";
    if (s2 & 0x04) bad += "input over-voltage (ACOV); ";
    if (therm) bad += "in thermal regulation; ";
    String info = String("VBUS_STAT ") + vbus + ", " + CHRG[chrg] + ", NTC " + NTC[ntc] +
                  (vsysr ? ", VSYS at its minimum (battery low)" : "") + ", REG08 0x" + String(st, HEX) + " REG09 0x" +
                  String(f1, HEX) + "/0x" + String(f2, HEX) + " REG0A 0x" + String(s1, HEX) + "/0x" + String(s2, HEX) +
                  ((f1 | f2) & 0x80 ? " (watchdog expired: default mode, no host writes, as intended)" : "");
    if (bad.length()) result(T_CHARGER_STATUS, R_FAIL, "%s(%s)", bad.c_str(), info.c_str());
    else result(T_CHARGER_STATUS, R_PASS, "input good, %s", info.c_str());
}

int charger_chrg_stat() {
    uint8_t st;
    return i2c_read8(ADDR_U_CHG, 0x08, &st) ? (st >> 3 & 3) : -1;
}

// ------------------------------------------------------------------------------------------------ battery INA226
static void test_bat_ina() {
    if (!ina_ids(T_BAT_INA, ADDR_U_BAT_INA, REF_U_BAT_INA)) return;
    int16_t sh = 0;
    ina_shunt_raw(ADDR_U_BAT_INA, &sh);
    float v = ina_bus_v(ADDR_U_BAT_INA);
    float i = sh * 2.5e-6f / 0.005f;          // 5 mOhm shunt, positive = out of the battery
    g_vsys_v = v;
    String bad;
    if (v < 3.0f || v > 4.6f) bad += String("VSYS ") + String(v, 3) + " V (3.0-4.6 V); ";
    if (i < -1.6f || i > 1.2f) bad += String("battery current ") + String(i * 1000, 0) + " mA (-1600 to +1200 mA; "
                                      "the board idles near +100 mA on battery); ";
    if (bad.length())
        result(T_BAT_INA, R_FAIL, "%s(" REF_U_BAT_INA " on " REF_R_BAT_SHUNT "; battery path " REF_J_BAT ", " REF_F_BAT
               ", " REF_Q_BAT_REV ")", bad.c_str());
    else
        result(T_BAT_INA, R_PASS, "IDs ok, VSYS %.3f V, battery %+.0f mA (%s)", v, i * 1000,
               i < -0.02f ? "charging" : i > 0.02f ? "discharging" : "about 0");
}

// ------------------------------------------------------------------------------------------------ MAX17048
static void test_gauge() {
    uint16_t ver = 0, vcell = 0, soc = 0, cfg = 0;
    if (!i2c_read16be(ADDR_U_GAUGE, 0x08, &ver)) {
        result(T_GAUGE, R_FAIL, "no answer at 0x%02X (" REF_U_GAUGE ")", ADDR_U_GAUGE);
        return;
    }
    i2c_read16be(ADDR_U_GAUGE, 0x02, &vcell);
    i2c_read16be(ADDR_U_GAUGE, 0x04, &soc);
    i2c_read16be(ADDR_U_GAUGE, 0x0C, &cfg);
    float v = vcell * 78.125e-6f;
    if ((ver & 0xFFF0) != 0x0010) {
        result(T_GAUGE, R_FAIL, "version 0x%04X (MAX17048: 0x001x)", ver);
        return;
    }
    if (v < 2.5f) {
        result(T_GAUGE, R_CHECK, "version 0x%04X, cell %.3f V: no battery fitted?", ver, v);
        return;
    }
    // VSYS sits a little above the cell while the charger runs (up to its 3.5 V minimum with a low cell), a little
    // below it on battery
    uint8_t st = 0;
    i2c_read8(ADDR_U_CHG, 0x08, &st);
    float hi = (st & 1) ? 1.0f : 0.7f;
    // No pack on a USB-powered bench (2026-12-13, board 0003): after "charge done" (CHRG_STAT 11) or between charge
    // cycles (00) the charger's BAT pin floats up to its 4.2 V charge voltage above VSYS, then sags and charging starts
    // again, so the cell reading depends on when it is taken. Not a fault: say so instead of failing.
    int chrg = (st >> 3) & 3;
    if ((st & 0x04) && (chrg == 0 || chrg == 3) && v > 4.0f && g_vsys_v > 0 && g_vsys_v - v < -0.15f) {
        result(T_GAUGE, R_CHECK, "version 0x%04X, cell %.3f V above VSYS %.3f V with the charger %s: no pack fitted? "
               "(the charge output floats at 4.2 V with nothing on " REF_J_BAT "); recheck with a cell", ver, v, g_vsys_v,
               chrg == 3 ? "done" : "idle");
        return;
    }
    if (g_vsys_v > 0 && (g_vsys_v - v < -0.15f || g_vsys_v - v > hi)) {
        result(T_GAUGE, R_FAIL, "cell %.3f V but VSYS %.3f V (want VSYS - cell between -0.15 and +%.1f V): the gauge's "
               "CELL pin, the shunt " REF_R_BAT_SHUNT " path, or the battery INA226", v, g_vsys_v, hi);
        return;
    }
    if (v > 4.35f) {
        result(T_GAUGE, R_FAIL, "cell %.3f V: above 4.35 V (charger or gauge)", v);
        return;
    }
    result(T_GAUGE, R_PASS, "version 0x%04X, cell %.3f V (VSYS %.3f V), SOC %.1f %%, config 0x%04X", ver, v, g_vsys_v,
           soc / 256.0f, cfg);
}

// ------------------------------------------------------------------------------------------------ FUSB302B
static void test_pd() {
    uint8_t id = 0;
    if (!i2c_read8(ADDR_U_PD, 0x01, &id)) {
        result(T_PD_PHY, R_FAIL, "no answer at 0x%02X (" REF_U_PD ")", ADDR_U_PD);
        return;
    }
    if (!(id & 0x80)) {
        result(T_PD_PHY, R_FAIL, "device ID 0x%02X (the version bits read 1xxx on a FUSB302B)", id);
        return;
    }
    int product = id >> 2 & 3;
    char ver = 'A' + ((id >> 4) & 7);
    if (product != 0)
        result(T_PD_PHY, R_FAIL, "device ID 0x%02X: product %d (FUSB302BMPX reads 0; the other grades sit at 0x23-0x25)",
               id, product);
    else
        result(T_PD_PHY, R_PASS, "device ID 0x%02X: version %c, FUSB302B, revision %d", id, ver, id & 3);
}

// ------------------------------------------------------------------------------------------------ the bus
// Lines idle high and the right parts answer with no channel, on channel 0 (the board) and on channel 1 (the sockets,
// with the Qwiic port off). The scans hold the bus lock, so the kick task waits for them (well under its 1.12 s).
static void idle_levels(int *sda, int *scl) {
    Wire.end();
    pinMode(PIN_S3_SDA, INPUT);
    pinMode(PIN_S3_SCL, INPUT);
    delayMicroseconds(50);
    *sda = digitalRead(PIN_S3_SDA);
    *scl = digitalRead(PIN_S3_SCL);
    bus_begin();
}

static String raw_scan(bool seen[128]) {
    for (int a = 0; a < 128; a++) seen[a] = false;
    for (int a = 1; a < 127; a++) seen[a] = raw_present(a);
    return addr_list(seen);
}

static void test_i2c_bus() {
    BusLock l;
    String bad, info;
    int sda = 0, scl = 0;
    bool seen[128];
    // no channel: the S3's own lines with their pull-ups, and the switch alone
    bool sw = sw_write(0x00);
    idle_levels(&sda, &scl);
    String found = raw_scan(seen);
    if (!sda || !scl) bad += String("no channel: idle SDA ") + sda + " SCL " + scl + " (pull-ups " REF_R_S3_SDA_PU " / "
                             REF_R_S3_SCL_PU ", or " REF_U_I2C_MUX " holds them); ";
    if (!sw) bad += "the switch " REF_U_I2C_MUX " did not answer at 0x75 (its address pins, RESET line EXP_RST_N); ";
    if (found != "0x75") bad += "no channel: found " + found + " (only the switch, 0x75); ";
    // channel 0: exactly the board's parts (I2C_EXPECTED holds the switch too)
    sw_write(0x01);
    idle_levels(&sda, &scl);
    found = raw_scan(seen);
    info += "channel 0: " + found;
    if (!sda || !scl) bad += String("channel 0: idle SDA ") + sda + " SCL " + scl + " (pull-ups " REF_R_I2C_SDA " / "
                             REF_R_I2C_SCL ", or a part holds the bus); ";
    String missing, extra;
    for (size_t i = 0; i < sizeof I2C_EXPECTED; i++) {
        if (!seen[I2C_EXPECTED[i]]) missing += String(missing.length() ? " " : "") + "0x" + String(I2C_EXPECTED[i], HEX);
        seen[I2C_EXPECTED[i]] = false;
    }
    for (int a = 1; a < 127; a++)
        if (seen[a]) extra += String(extra.length() ? " " : "") + "0x" + String(a, HEX);
    if (missing.length() || extra.length())
        bad += String("channel 0 missing: ") + (missing.length() ? missing : String("none")) + ", unexpected: " +
               (extra.length() ? extra : String("none")) + " (address pins, or a part not fitted); ";
    // channel 1: the sockets' side of the repeater, port off: nothing but the switch
    sw_write(0x02);
    idle_levels(&sda, &scl);
    found = raw_scan(seen);
    if (!sda || !scl) bad += String("channel 1: idle SDA ") + sda + " SCL " + scl + " (pull-ups " REF_R_QWA_SDA_PU " / "
                             REF_R_QWA_SCL_PU ", the repeater " REF_U_QW_I2C "); ";
    if (found != "0x75") bad += "channel 1 (Qwiic port off): found " + found + " (only the switch, 0x75); ";
    sw_write(0x01);
    if (bad.length()) result(T_I2C_BUS, R_FAIL, "%s(%s)", bad.c_str(), info.c_str());
    else result(T_I2C_BUS, R_PASS, "lines idle high on the S3's side and both channels; no channel: the switch alone; %s; "
                "channel 1 (port off): the switch alone", info.c_str());
}

void tests_i2c() {
    test_i2c_bus();
    test_charger_id();
    test_charger_status();
    test_bat_ina();
    test_gauge();
    test_dac_codes();                          // first: the expander test toggles VT_EN_REQ only with the codes stored
    test_expander();
    test_expander2();
    test_ina(T_INA_PT, ADDR_U_PT_INA, REF_U_PT_INA, "pass-through output, USB-C IN empty", 0.010f, 0.5f);
    test_ina(T_INA_VT, ADDR_U_VT_INA, REF_U_VT_INA, "target supply VIO, off", 0.100f, 0.5f);
    test_pd();
    test_bench_parts();
}
