// LoRa1262 (SX1262) and CC1101 on the shared SPI, and the S3's own radio. Nothing here transmits.
#include <SPI.h>
#include <WiFi.h>
#include "bringup.h"

static SPISettings RADIO_SPI(2000000, MSBFIRST, SPI_MODE0);

// ------------------------------------------------------------------------------------------------ SX1262
static bool lora_wait_busy(uint32_t ms) {
    uint32_t t0 = millis();
    while (digitalRead(PIN_LORA_BUSY)) {
        if (millis() - t0 > ms) return false;
        delayMicroseconds(50);
    }
    return true;
}

static void test_lora() {
    pinMode(PIN_LORA_NSS, OUTPUT);
    digitalWrite(PIN_LORA_NSS, HIGH);
    pinMode(PIN_LORA_BUSY, INPUT);
    pinMode(PIN_LORA_DIO1, INPUT);
    pinMode(PIN_LORA_NRST, OUTPUT);
    digitalWrite(PIN_LORA_NRST, LOW);
    delay(2);
    bool busy_in_reset = digitalRead(PIN_LORA_BUSY);
    digitalWrite(PIN_LORA_NRST, HIGH);
    if (!lora_wait_busy(100)) {
        result(T_LORA, R_FAIL, "BUSY stays high after reset (" REF_U_LORA ": NRESET, BUSY or supply)");
        return;
    }
    SPI.beginTransaction(RADIO_SPI);
    digitalWrite(PIN_LORA_NSS, LOW);
    SPI.transfer(0xC0);                        // GetStatus
    uint8_t st = SPI.transfer(0x00);
    digitalWrite(PIN_LORA_NSS, HIGH);
    SPI.endTransaction();
    lora_wait_busy(20);
    SPI.beginTransaction(RADIO_SPI);
    digitalWrite(PIN_LORA_NSS, LOW);
    SPI.transfer(0x1D);                        // ReadRegister 0x0740: LoRa sync word, 0x1424 after reset
    SPI.transfer(0x07);
    SPI.transfer(0x40);
    SPI.transfer(0x00);
    uint8_t s0 = SPI.transfer(0x00), s1 = SPI.transfer(0x00);
    digitalWrite(PIN_LORA_NSS, HIGH);
    SPI.endTransaction();
    int mode = st >> 4 & 7;
    if (s0 == 0x14 && s1 == 0x24)
        result(T_LORA, R_PASS, "sync word 0x%02X%02X, status 0x%02X (mode %d = standby RC), BUSY %s in reset, DIO1 %d", s0,
               s1, st, mode, busy_in_reset ? "high" : "low", digitalRead(PIN_LORA_DIO1));
    else
        result(T_LORA, R_FAIL, "sync word read 0x%02X%02X (expected 0x1424), status 0x%02X: MOSI/MISO/SCK/NSS or the "
               "module " REF_U_LORA " (pin 1 orientation)", s0, s1, st);
}

// ------------------------------------------------------------------------------------------------ CC1101
static bool cc_select(uint32_t us) {
    digitalWrite(PIN_CC_CS_N, LOW);
    uint32_t t0 = micros();
    while (digitalRead(PIN_SPI_MISO)) {        // SO goes low when the crystal runs (chip ready)
        if (micros() - t0 > us) {
            digitalWrite(PIN_CC_CS_N, HIGH);
            return false;
        }
    }
    return true;
}

static int cc_status_reg(uint8_t addr) {
    SPI.beginTransaction(RADIO_SPI);
    if (!cc_select(5000)) {
        SPI.endTransaction();
        return -1;
    }
    SPI.transfer(addr | 0xC0);                 // status registers need the burst bit
    int v = SPI.transfer(0x00);
    digitalWrite(PIN_CC_CS_N, HIGH);
    SPI.endTransaction();
    return v;
}

static void test_cc1101() {
    pinMode(PIN_CC_CS_N, OUTPUT);
    digitalWrite(PIN_CC_CS_N, HIGH);
    pinMode(PIN_CC_GDO0, INPUT);
    pinMode(PIN_CC_GDO2, INPUT);
    SPI.beginTransaction(RADIO_SPI);
    bool ready = cc_select(5000);
    if (ready) {
        SPI.transfer(0x30);                    // SRES
        digitalWrite(PIN_CC_CS_N, HIGH);
    }
    SPI.endTransaction();
    if (!ready) {
        result(T_CC1101, R_FAIL, "chip never ready (SO stays high): " REF_U_CC ", crystal " REF_Y_CC ", CSn, supply CC_VDD or SO");
        return;
    }
    delay(2);
    int part = cc_status_reg(0x30), ver = cc_status_reg(0x31);
    // GDO2 defaults to CHIP_RDYn (low while running), GDO0 to the crystal / 192 (about 135 kHz)
    int gdo2 = digitalRead(PIN_CC_GDO2);
    int edges = 0, last = digitalRead(PIN_CC_GDO0);
    uint32_t t0 = micros();
    while (micros() - t0 < 10000) {
        int v = digitalRead(PIN_CC_GDO0);
        if (v != last) { edges++; last = v; }
    }
    float khz = edges / 2.0f / 10.0f;
    SPI.beginTransaction(RADIO_SPI);
    if (cc_select(5000)) {
        SPI.transfer(0x36);                    // SIDLE
        digitalWrite(PIN_CC_CS_N, HIGH);
    }
    SPI.endTransaction();
    String bad;
    if (part != 0x00) bad += String("PARTNUM 0x") + String(part, HEX) + " (expected 0x00); ";
    if (ver != 0x14 && ver != 0x04) bad += String("VERSION 0x") + String(ver, HEX) + " (expected 0x14); ";
    if (gdo2 != 0) bad += "GDO2 high (CHIP_RDYn should be low); ";
    if (khz < 120 || khz > 150) bad += String("GDO0 clock ") + String(khz, 1) + " kHz (26 MHz / 192 = 135.4); ";
    if (bad.length()) result(T_CC1101, R_FAIL, "%s", bad.c_str());
    else result(T_CC1101, R_PASS, "PARTNUM 0x00, VERSION 0x%02X, GDO2 ready low, GDO0 %.1f kHz (crystal ok)", ver, khz);
}

// ------------------------------------------------------------------------------------------------ S3 Wi-Fi
static void test_wifi() {
    WiFi.mode(WIFI_STA);
    WiFi.disconnect();
    delay(100);
    int n = WiFi.scanNetworks(false, false, true);   // passive: listens only, sends nothing
    int best = -200;
    for (int i = 0; i < n; i++) best = max(best, (int)WiFi.RSSI(i));
    WiFi.scanDelete();
    WiFi.mode(WIFI_OFF);
    if (n > 0) result(T_S3_WIFI, R_PASS, "%d networks, strongest %d dBm", n, best);
    else result(T_S3_WIFI, R_CHECK, "no networks seen: none here, or the module antenna is blocked (keep metal off it)");
}

// ------------------------------------------------------------------------------------------------ listening (bench mode)
// Receive only: signal level across 915 to 928 MHz on the LoRa module (J13) and 433.05 to 434.79 MHz on the CC1101
// (J12). No transmit command or strobe is ever sent (SetTx, STX), so this is safe with no antenna fitted.
static bool sx(const uint8_t *b, int n, uint8_t *rd = nullptr) {
    if (!lora_wait_busy(50)) return false;
    SPI.beginTransaction(RADIO_SPI);
    digitalWrite(PIN_LORA_NSS, LOW);
    for (int i = 0; i < n; i++) {
        uint8_t r = SPI.transfer(b[i]);
        if (rd) rd[i] = r;
    }
    digitalWrite(PIN_LORA_NSS, HIGH);
    SPI.endTransaction();
    return true;
}

static bool g_listen_up, g_sx_up, g_cc_up;
static char g_sx_why[48];

// SX1262: TCXO from DIO3 at 1.8 V (the lowest setting; a start error is reported, never answered with more volts),
// DIO2 drives the module's RF switch, GFSK receiver 234 kHz wide.
static bool sx_setup() {
    pinMode(PIN_LORA_NSS, OUTPUT);
    digitalWrite(PIN_LORA_NSS, HIGH);
    pinMode(PIN_LORA_BUSY, INPUT);
    pinMode(PIN_LORA_NRST, OUTPUT);
    digitalWrite(PIN_LORA_NRST, LOW);
    delay(2);
    digitalWrite(PIN_LORA_NRST, HIGH);
    delay(5);
    static const uint8_t STBY[] = {0x80, 0x00}, TCXO[] = {0x97, 0x02, 0x00, 0x01, 0x40}, CLR[] = {0x07, 0x00, 0x00},
                         CAL[] = {0x89, 0x7F}, DIO2[] = {0x9D, 0x01}, GFSK[] = {0x8A, 0x00},
                         MOD[] = {0x8B, 0x00, 0x50, 0x00, 0x00, 0x0A, 0x00, 0x66, 0x66}, IMG[] = {0x98, 0xE1, 0xE9};
    bool ok = sx(STBY, 2) && sx(TCXO, 5) && sx(CLR, 3) && sx(CAL, 2);
    delay(10);
    ok = ok && sx(DIO2, 2) && sx(GFSK, 2) && sx(MOD, 9) && sx(IMG, 3);
    delay(10);
    uint8_t e[4] = {0x17, 0, 0, 0}, r[4] = {0};
    ok = ok && sx(e, 4, r);
    int err = r[2] << 8 | r[3];
    if (!ok) strlcpy(g_sx_why, "no answer (BUSY stuck)", sizeof g_sx_why);
    else if (err & 0x20) strlcpy(g_sx_why, "its 32 MHz TCXO did not start at 1.8 V", sizeof g_sx_why);
    else if (err) snprintf(g_sx_why, sizeof g_sx_why, "calibration error 0x%03X", err);
    else g_sx_why[0] = 0;
    return ok && !err;
}

static bool sx_rssi(float mhz, float *dbm) {
    uint32_t f = (uint32_t)(mhz * 1e6 * 33554432.0 / 32e6);
    const uint8_t STBY[] = {0x80, 0x00}, FRQ[] = {0x86, (uint8_t)(f >> 24), (uint8_t)(f >> 16), (uint8_t)(f >> 8), (uint8_t)f},
                  RX[] = {0x82, 0xFF, 0xFF, 0xFF};
    if (!sx(STBY, 2) || !sx(FRQ, 5) || !sx(RX, 4)) return false;
    delay(2);
    uint8_t q[3] = {0x15, 0, 0}, r[3] = {0};
    if (!sx(q, 3, r) || (r[1] >> 4 & 7) != 5) return false;   // not in receive
    *dbm = -r[2] / 2.0f;
    return true;
}

static bool cc_put(uint8_t addr, int val = -1) {   // a register write, or a strobe
    SPI.beginTransaction(RADIO_SPI);
    bool ok = cc_select(5000);
    if (ok) {
        SPI.transfer(addr);
        if (val >= 0) SPI.transfer((uint8_t)val);
        digitalWrite(PIN_CC_CS_N, HIGH);
    }
    SPI.endTransaction();
    return ok;
}

// CC1101: OOK receiver 325 kHz wide, no packet handling, calibrate on going to receive. Strobes used: SRES, SIDLE, SRX.
static bool cc_setup() {
    pinMode(PIN_CC_CS_N, OUTPUT);
    digitalWrite(PIN_CC_CS_N, HIGH);
    if (!cc_put(0x30)) return false;           // SRES
    delay(2);
    static const uint8_t REG[][2] = {{0x0B, 0x06}, {0x10, 0x5B}, {0x12, 0x30}, {0x08, 0x32}, {0x18, 0x18}, {0x02, 0x2E}};
    for (auto &r : REG)
        if (!cc_put(r[0], r[1])) return false;
    return cc_status_reg(0x31) == 0x14 || cc_status_reg(0x31) == 0x04;
}

static bool cc_rssi(float mhz, float *dbm) {
    uint32_t f = (uint32_t)(mhz * 1e6 * 65536.0 / 26e6);
    if (!cc_put(0x36) || !cc_put(0x0D, f >> 16 & 0xFF) || !cc_put(0x0E, f >> 8 & 0xFF) || !cc_put(0x0F, f & 0xFF) ||
        !cc_put(0x34))                         // SIDLE, FREQ2..0, SRX
        return false;
    delay(3);
    if ((cc_status_reg(0x35) & 0x1F) != 0x0D) return false;   // MARCSTATE: not in receive
    int raw = cc_status_reg(0x34);
    if (raw < 0) return false;
    *dbm = (raw >= 128 ? raw - 256 : raw) / 2.0f - 74;
    return true;
}

void radio_listen_reset() { g_listen_up = false; }   // after a test run: the tests reset both chips

void radio_listen(radio_listen_t *o) {
    if (!g_listen_up) {
        SPI.begin(PIN_SPI_SCK_S, PIN_SPI_MISO, PIN_SPI_MOSI_S, -1);
        pinMode(PIN_LCD_CS_N, OUTPUT);
        digitalWrite(PIN_LCD_CS_N, HIGH);
        pinMode(PIN_CC_CS_N, OUTPUT);
        digitalWrite(PIN_CC_CS_N, HIGH);
        g_sx_up = sx_setup();
        g_cc_up = cc_setup();
        g_listen_up = true;
    }
    memset(o, 0, sizeof *o);
    strlcpy(o->lora_why, g_sx_why, sizeof o->lora_why);
    o->lora_ok = g_sx_up;
    o->lora_max = o->cc_max = -200;
    o->lora_min = o->cc_min = 0;
    for (float f = 915.25f; g_sx_up && f < 928; f += 0.5f) {
        float d;
        if (!sx_rssi(f, &d)) {
            o->lora_ok = false;
            strlcpy(o->lora_why, "stopped answering in receive", sizeof o->lora_why);
            break;
        }
        if (d > o->lora_max) o->lora_max = d, o->lora_at = f;
        o->lora_min = min(o->lora_min, d);
    }
    static const uint8_t SBY[] = {0x80, 0x00};
    if (g_sx_up) sx(SBY, 2);
    o->cc_ok = g_cc_up;
    for (float f = 433.15f; g_cc_up && f < 434.79f; f += 0.25f) {
        float d;
        if (!cc_rssi(f, &d)) {
            o->cc_ok = false;
            break;
        }
        if (d > o->cc_max) o->cc_max = d, o->cc_at = f;
        o->cc_min = min(o->cc_min, d);
    }
    if (g_cc_up) cc_put(0x36);                 // SIDLE
}

void tests_radios() {
    if (!g_lcd_up) {                           // test_lcd did not set the bus up this run
        SPI.end();
        SPI.begin(PIN_SPI_SCK_S, PIN_SPI_MISO, PIN_SPI_MOSI_S, -1);
    }
    pinMode(PIN_LCD_CS_N, OUTPUT);
    digitalWrite(PIN_LCD_CS_N, HIGH);
    test_lora();
    test_cc1101();
    test_wifi();
}
