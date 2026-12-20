// The RP2350: SWD from the S3, the link (a UART on LINK_MOSI / LINK_CS_N during bring-up, then one SPI mode 3 burst),
// RUN, and the link wires.
#include "bringup.h"
#include <Preferences.h>
#include <SPI.h>

#define LINK Serial1
static bool g_rp_up = false;
static uint32_t g_link_ms = 0;                 // the last command sent (rp_keepalive pings after a quiet second)

static String read_line(uint32_t timeout_ms) {
    String s;
    uint32_t t0 = millis();
    while (millis() - t0 < timeout_ms) {
        wd_alive();                            // waiting on the RP2350 is the main task at work
        while (LINK.available()) {
            char c = LINK.read();
            if (c == '\r') continue;
            if (c == '\n') {
                if (s.length()) return s;
                continue;
            }
            s += c;
        }
        delay(1);
    }
    return s.length() ? s : String();
}

static void flush_link() {
    delay(5);
    while (LINK.available()) LINK.read();
}

bool rp_cmd(const char *cmd, String *reply, uint32_t timeout_ms) {
    flush_link();
    LINK.printf("%s\n", cmd);
    g_link_ms = millis();
    uint32_t t0 = millis();
    while (millis() - t0 < timeout_ms) {
        String l = read_line(timeout_ms - (millis() - t0));
        if (!l.length()) break;
        if (l.startsWith("BOOT") || l.startsWith("#")) continue;    // a restart notice or a comment
        if (reply) *reply = l;
        return !l.startsWith("ERR");
    }
    return false;
}

void rp_send(const char *cmd) {                // a command whose answer comes later (rp_line)
    flush_link();
    LINK.printf("%s\n", cmd);
    g_link_ms = millis();
}

bool rp_alive() { return g_rp_up; }

bool rp_pending() { return LINK.available() > 0; }

bool rp_line(String *line, uint32_t timeout_ms) {   // the next line from the RP2350, without sending anything
    uint32_t t0 = millis();
    while (millis() - t0 < timeout_ms) {
        String l = read_line(timeout_ms - (millis() - t0));
        if (!l.length()) break;
        if (l.startsWith("BOOT") || l.startsWith("#")) continue;
        *line = l;
        g_link_ms = millis();
        return true;
    }
    return false;
}

// The RP2350 turns the outputs it owns off after 5 s without a command (a lost S3, DESIGN_NOTES): while the S3 waits
// for the person it says PING after each quiet second.
void rp_keepalive() {
    wd_alive();
    if (!g_rp_up || millis() - g_link_ms < 1000) return;
    String r;
    rp_cmd("PING", &r, 300);
}

int rp_adc_mv(int ch) {
    char cmd[16];
    snprintf(cmd, sizeof cmd, "ADC %d", ch);
    String r;
    if (!rp_cmd(cmd, &r)) return -1;
    int c, mv;
    if (sscanf(r.c_str(), "ADC %d %d", &c, &mv) != 2) return -1;
    return mv;
}

int rp_get(const char *net) {
    char cmd[40];
    snprintf(cmd, sizeof cmd, "GET %s", net);
    String r;
    if (!rp_cmd(cmd, &r) || !r.startsWith("GET ")) return -1;
    int sp = r.lastIndexOf(' ');
    if (sp < 0) return -1;
    String v = r.substring(sp + 1);
    return v == "1" ? 1 : v == "0" ? 0 : -1;
}

float pt_vin_v() {
    int mv = rp_adc_mv(3);                      // PT_VBUS_MON: J3's VBUS through R51 / R52 (150k / 10k: x 1/16)
    return mv < 0 ? -1.0f : mv * 16 / 1000.0f;
}

// "CAL <key> <integer>" from an RP2350 test: a per-board calibration value, kept in NVS for the app
static void store_cal(const String &l) {
    char key[24];
    long v;
    if (sscanf(l.c_str(), "CAL %23s %ld", key, &v) != 2 || strlen(key) > 15) {
        Serial.printf("  rp: %s (not stored: bad CAL line)\n", l.c_str());
        return;
    }
    Preferences p;
    if (p.begin("cs_probe", false)) {
        p.putInt(key, (int32_t)v);
        p.end();
        Serial.printf("  stored %s = %ld (NVS cs_probe)\n", key, v);
    }
}

static int test_index(const String &id) {
    for (int t = 0; t < T_COUNT; t++)
        if (id == TEST_ROWS[t].id) return t;
    return -1;
}

bool rp_test(int test, uint32_t timeout_ms) {
    if (!g_rp_up) {
        result(test, R_SKIP, "RP2350 not answering on the link");
        return false;
    }
    flush_link();
    LINK.printf("TEST %s\n", TEST_ROWS[test].id);
    uint32_t t0 = millis();
    bool got = false;
    while (millis() - t0 < timeout_ms) {
        String l = read_line(timeout_ms - (millis() - t0));
        if (!l.length()) break;
        if (l == "END") return got;
        if (l.startsWith("CAL ")) {
            store_cal(l);
            continue;
        }
        if (!l.startsWith("RESULT ")) {
            Serial.printf("  rp: %s\n", l.c_str());
            continue;
        }
        int a = l.indexOf(' ', 7), b = l.indexOf(' ', a + 1);
        String id = l.substring(7, a), st = l.substring(a + 1, b < 0 ? l.length() : b);
        String detail = b < 0 ? String() : l.substring(b + 1);
        int t = test_index(id);
        res_t r = st == "PASS" ? R_PASS : st == "FAIL" ? R_FAIL : st == "CHECK" ? R_CHECK : R_SKIP;
        if (t >= 0) result(t, r, "%s", detail.c_str());
        got = true;
    }
    if (!got) result(test, R_FAIL, "no answer from the RP2350 to TEST %s", TEST_ROWS[test].id);
    return got;
}

// ------------------------------------------------------------------------------------------------ SWD (bit-banged)
// The RP2350 datasheet's connect sequence (section 3.5.1): 8 clocks high, the selection alert, 4 low, activation code
// 0x1A, a line reset, then a DPIDR read. Unlike the RP2040 there is no TARGETSEL.

static inline void swclk(int v) { digitalWrite(PIN_RP_SWCLK, v); }
static inline void swd_delay() { delayMicroseconds(2); }

static void swd_write_bit(int b) {
    digitalWrite(PIN_RP_SWDIO, b);
    swclk(0);
    swd_delay();
    swclk(1);
    swd_delay();
}

static int swd_read_bit() {
    swclk(0);
    swd_delay();
    int b = digitalRead(PIN_RP_SWDIO);
    swclk(1);
    swd_delay();
    return b;
}

static void swd_bits(uint32_t v, int n) {
    for (int i = 0; i < n; i++) swd_write_bit(v >> i & 1);
}

static void swd_turn_to_read() {
    pinMode(PIN_RP_SWDIO, INPUT_PULLUP);
    swclk(0);
    swd_delay();
    swclk(1);
    swd_delay();
}

static void swd_turn_to_write() {
    swclk(0);
    swd_delay();
    swclk(1);
    swd_delay();
    pinMode(PIN_RP_SWDIO, OUTPUT);
}

static void swd_line_reset() {
    for (int i = 0; i < 56; i++) swd_write_bit(1);
    for (int i = 0; i < 4; i++) swd_write_bit(0);
}

static int swd_read(uint8_t header, uint32_t *data) {
    swd_bits(header, 8);
    swd_turn_to_read();
    int ack = 0;
    for (int i = 0; i < 3; i++) ack |= swd_read_bit() << i;
    if (ack != 1) {
        swd_turn_to_write();
        return ack;
    }
    uint32_t v = 0;
    int par = 0;
    for (int i = 0; i < 32; i++) {
        int b = swd_read_bit();
        v |= (uint32_t)b << i;
        par ^= b;
    }
    int p = swd_read_bit();
    swd_turn_to_write();
    swd_bits(0, 8);
    *data = v;
    return p == par ? 1 : 8;                   // 8: parity error
}

static void test_swd() {
    pinMode(PIN_RP_SWCLK, OUTPUT);
    pinMode(PIN_RP_SWDIO, OUTPUT);
    swclk(1);
    for (int i = 0; i < 8; i++) swd_write_bit(1);
    static const uint32_t alert[4] = {0x6209F392, 0x86852D95, 0xE3DDAFE9, 0x19BC0EA2};   // 128-bit alert, low word first
    for (int w = 0; w < 4; w++) swd_bits(alert[w], 32);
    swd_bits(0, 4);
    swd_bits(0x1A, 8);                          // SWD activation code
    swd_line_reset();
    uint32_t id = 0;
    int ack = swd_read(0xA5, &id);              // DP read, address 0 (DPIDR)
    pinMode(PIN_RP_SWDIO, INPUT);
    pinMode(PIN_RP_SWCLK, INPUT);               // r_swclk_pd holds SWCLK low again
    if (ack == 1 && (id & 0xFFF) == 0x477)
        result(T_RP_SWD, R_PASS, "DPIDR 0x%08X (Arm debug port, version %d)", id, (int)(id >> 12 & 0xF));
    else if (ack == 1)
        result(T_RP_SWD, R_CHECK, "DPIDR 0x%08X: answered, but not an Arm designer code", id);
    else
        result(T_RP_SWD, R_FAIL, "no SWD answer (ack %d): SWCLK / SWDIO between the S3 (IO%d, IO%d) and the RP2350 "
               REF_U_RP " (pull-down " REF_R_SWCLK_PD "), or its supply / crystal " REF_Y_RP "; a debug probe still on the "
               "pads also blocks it", ack, PIN_RP_SWCLK, PIN_RP_SWDIO);
}

// ------------------------------------------------------------------------------------------------ link and RUN
static bool wait_boot(uint32_t ms) {
    uint32_t t0 = millis();
    while (millis() - t0 < ms) {
        String l = read_line(ms - (millis() - t0));
        if (l.startsWith("BOOT")) return true;
    }
    return false;
}

// The app's fast link: BAUD is answered at the old speed, then both ends change. The RP2350 goes back to 115200 by
// itself after 2 s without a command, so a restarted S3 (or a test run) finds it there.
static uint32_t g_link_baud = 115200;

uint32_t rp_baud() { return g_link_baud; }

bool rp_set_baud(uint32_t baud) {
    if (!g_rp_up) return false;
    if (baud == g_link_baud) return true;
    char cmd[24];
    snprintf(cmd, sizeof cmd, "BAUD %u", (unsigned)baud);
    String r;
    if (!rp_cmd(cmd, &r, 500) || r != "OK") return false;   // an older image says ERR unknown: stay where we are
    LINK.flush();
    delay(5);
    LINK.updateBaudRate(baud);
    delay(20);
    if (rp_cmd("HELLO", &r, 500) && r.startsWith("HELLO")) {
        g_link_baud = baud;
        return true;
    }
    LINK.updateBaudRate(115200);               // no answer at the new speed: wait out the RP2350's 2 s and start again
    g_link_baud = 115200;
    uint32_t t0 = millis();
    while (millis() - t0 < 2300) {
        wd_alive();
        delay(20);
    }
    g_rp_up = rp_cmd("HELLO", &r, 800) && r.startsWith("HELLO");
    return false;
}

int rp_read_raw(uint8_t *buf, int n, uint32_t timeout_ms) {   // raw bytes after a reply line (a Lepton picture)
    int got = 0;
    uint32_t t0 = millis();
    while (got < n && millis() - t0 < timeout_ms) {
        wd_alive();
        int a = LINK.available();
        if (a > 0) got += LINK.read(buf + got, min(a, n - got));
        else delay(1);
    }
    g_link_ms = millis();
    return got;
}

bool rp_link_begin(int tries) {
    g_rp_up = false;
    g_link_baud = 115200;
    LINK.end();
    LINK.setRxBufferSize(16384);               // room for a picture arriving while the main task is briefly busy
    LINK.begin(115200, SERIAL_8N1, PIN_LINK_MOSI, PIN_LINK_CS_N);   // RX from the RP2350's GPIO24, TX to its GPIO25
    String r;
    for (int i = 0; i < tries && !g_rp_up; i++)
        if (rp_cmd("HELLO", &r, 800) && r.startsWith("HELLO")) g_rp_up = true;
    return g_rp_up;
}

static void test_link() {
    String r;
    if (rp_link_begin() && rp_cmd("HELLO", &r, 800))
        result(T_RP_LINK, R_PASS, "%s", r.c_str());
    else
        result(T_RP_LINK, R_FAIL, "no answer on the link: is the RP2350 bring-up image loaded (README)? Then LINK_MOSI "
               "(S3 IO%d / RP GPIO24) and LINK_CS_N (IO%d / GPIO25), the 1V1 regulator " REF_U_1V1 ", the crystal "
               REF_Y_RP " and the flash " REF_U_RP_FLASH, PIN_LINK_MOSI, PIN_LINK_CS_N);
}

static void test_run() {
    if (!g_rp_up) {
        result(T_RP_RUN, R_SKIP, "RP2350 not answering");
        return;
    }
    pinMode(PIN_RP_RUN, OUTPUT);
    digitalWrite(PIN_RP_RUN, LOW);
    delay(20);
    String r;
    bool quiet = !rp_cmd("HELLO", &r, 300);
    pinMode(PIN_RP_RUN, INPUT);                 // r_rp_run pulls RUN up: the RP2350 starts again
    flush_link();
    bool booted = wait_boot(3000);
    bool back = rp_cmd("HELLO", &r, 800);
    if (quiet && booted && back) result(T_RP_RUN, R_PASS, "held in reset, then restarted");
    else result(T_RP_RUN, R_FAIL, "in reset it %s; after release it %s (RUN: S3 IO%d, pull-up " REF_R_RP_RUN ")",
                quiet ? "was quiet" : "still answered (RUN not reaching the RP2350)",
                booted && back ? "restarted" : "did not restart", PIN_RP_RUN);
}

static void test_link_pins() {
    if (!g_rp_up) {
        result(T_RP_LINK_PINS, R_SKIP, "RP2350 not answering");
        return;
    }
    const int pins[3] = {PIN_LINK_SCK, PIN_LINK_MISO, PIN_LINK_IRQ};
    const char *names[3] = {"LINK_SCK", "LINK_MISO", "LINK_IRQ"};
    String bad, r;
    // S3 drives, RP2350 reads
    rp_cmd("PINS IN", &r);
    for (int i = 0; i < 3; i++) pinMode(pins[i], OUTPUT);
    for (int pat = 0; pat < 5; pat++) {
        int mask = pat < 3 ? 1 << pat : pat == 3 ? 0 : 7;
        for (int i = 0; i < 3; i++) digitalWrite(pins[i], mask >> i & 1);
        delay(2);
        int got = -1;
        if (rp_cmd("PINS READ", &r)) sscanf(r.c_str(), "PINS %d", &got);
        if (got != mask) bad += String("S3 sent ") + mask + ", RP2350 read " + got + "; ";
    }
    // RP2350 drives, S3 reads
    for (int i = 0; i < 3; i++) pinMode(pins[i], INPUT_PULLDOWN);
    for (int pat = 0; pat < 5; pat++) {
        int mask = pat < 3 ? 1 << pat : pat == 3 ? 0 : 7;
        char cmd[20];
        snprintf(cmd, sizeof cmd, "PINS OUT %d", mask);
        rp_cmd(cmd, &r);
        delay(2);
        int got = 0;
        for (int i = 0; i < 3; i++) got |= digitalRead(pins[i]) << i;
        if (got != mask) bad += String("RP2350 sent ") + mask + ", S3 read " + got + "; ";
    }
    rp_cmd("PINS IN", &r);
    for (int i = 0; i < 3; i++) pinMode(pins[i], INPUT);
    if (bad.length()) result(T_RP_LINK_PINS, R_FAIL, "bits SCK=1 MISO=2 IRQ=4: %s", bad.c_str());
    else result(T_RP_LINK_PINS, R_PASS, "%s, %s, %s: each way, one at a time and together", names[0], names[1], names[2]);
}

// ------------------------------------------------------------------------------------------------ link as SPI (mode 3)
// The app runs the link as SPI with the S3 as master. The RP2350's SPI block (a PL022) needs chip-select high between
// words in mode 0, so the link uses mode 3 (CPOL 1, CPHA 1), where CS may stay low for a whole burst (review finding 18).
// SPI <n> on the UART: the RP2350 answers OK, lets go of the UART and waits as an SPI slave. The S3 sends n bytes in
// one CS-low burst at 1 MHz, the RP2350 sends its own pattern back, both check, and the UART comes back for SPIR.
static uint8_t s3_pat(int k) { return (uint8_t)(k * 37 + 11); }
static uint8_t rp_pat(int k) { return (uint8_t)((k * 53 + 7) ^ 0xA5); }

static void test_link_spi() {
    if (!g_rp_up) {
        result(T_RP_LINK_SPI, R_SKIP, "RP2350 not answering");
        return;
    }
    const int n = 256;
    String r;
    if (!rp_cmd("SPI 256", &r) || r != "OK") {
        result(T_RP_LINK_SPI, R_FAIL, "the RP2350 did not take SPI 256 (%s): is its image current?", r.c_str());
        return;
    }
    delay(5);
    LINK.end();                                 // the UART lets go of the MOSI and CS pins
    pinMode(PIN_LINK_CS_N, OUTPUT);
    digitalWrite(PIN_LINK_CS_N, HIGH);
    static SPIClass link_spi(HSPI);
    link_spi.begin(PIN_LINK_SCK, PIN_LINK_MISO, PIN_LINK_MOSI, -1);
    link_spi.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE3));
    delay(60);                                  // the RP2350 sets up its slave meanwhile (30 ms)
    static uint8_t out[n], in[n];
    for (int k = 0; k < n; k++) out[k] = s3_pat(k);
    digitalWrite(PIN_LINK_CS_N, LOW);
    delayMicroseconds(20);
    link_spi.transferBytes(out, in, n);
    delayMicroseconds(20);
    digitalWrite(PIN_LINK_CS_N, HIGH);
    link_spi.endTransaction();
    link_spi.end();
    pinMode(PIN_LINK_SCK, INPUT);
    pinMode(PIN_LINK_MOSI, INPUT);
    pinMode(PIN_LINK_MISO, INPUT);
    delay(80);                                  // the RP2350 waits 20 ms after CS goes high, then takes its UART back
    int bad = 0, first = -1;
    for (int k = 0; k < n; k++)
        if (in[k] != rp_pat(k)) {
            if (first < 0) first = k;
            bad++;
        }
    if (!rp_link_begin()) {
        result(T_RP_LINK_SPI, R_FAIL, "the link UART did not come back after the SPI burst: restart the RP2350 (RUN)");
        return;
    }
    int rx = -1, err = -1, rfirst = -1;
    uint32_t t0 = millis();
    while (millis() - t0 < 4000) {
        LINK.print("\n");                       // ends any half line the UART caught while its pins were SPI
        delay(30);
        if (rp_cmd("SPIR", &r, 800) && sscanf(r.c_str(), "SPIR %d %d %d", &rx, &err, &rfirst) == 3) break;
        rx = -1;
    }
    if (rx < 0) {
        result(T_RP_LINK_SPI, R_FAIL, "no SPIR answer after the burst");
        return;
    }
    if (rx == n && err == 0 && bad == 0)
        result(T_RP_LINK_SPI, R_PASS, "mode 3 at 1 MHz, %d bytes each way in one CS-low burst, no errors", n);
    else
        result(T_RP_LINK_SPI, R_FAIL, "RP2350 got %d of %d bytes, %d wrong (first at %d); S3 got %d wrong (first at %d). "
               "Check LINK_SCK (IO%d / GPIO26), LINK_MOSI (IO%d / GPIO24), LINK_MISO (IO%d / GPIO27), LINK_CS_N (IO%d / "
               "GPIO25)", rx, n, err, rfirst, bad, first, PIN_LINK_SCK, PIN_LINK_MOSI, PIN_LINK_MISO, PIN_LINK_CS_N);
}

void tests_rp() {
    test_swd();
    test_link();
    test_run();
    test_link_pins();
    test_link_spi();
    rp_test(T_RP_CHIP);
    rp_test(T_RP_PINS_IDLE);
    rp_test(T_RP_PINS_SHORT);
    rp_test(T_METER_ADC);
    rp_test(T_METER_ZERO);
    rp_test(T_SCOPE_ADC);
    rp_test(T_OHMS);
    rp_test(T_OUT_FAULT);
    rp_test(T_PEN_IDLE);
}
