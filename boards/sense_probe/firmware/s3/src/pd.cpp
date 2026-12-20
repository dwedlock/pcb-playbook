// USB-C IN (J3) as a USB Power Delivery sink, for bench mode: the FUSB302B (U13) puts Rd on both CC lines so a USB-C
// charger turns VBUS on, finds which CC line the charger is on, reads its Source_Capabilities and requests the highest
// fixed voltage at or under the one asked for. Only for a charger on J3 with USB-C OUT (J4) empty: CC runs straight
// through to J4, and a device there would talk to the charger itself.
//
// PD revision 2.0 messages, fixed supplies only (no PPS, no EPR: nothing above 20 V is ever requested, and the J3
// cut-off opens at about 23 V whatever a charger does). The FUSB302B sends GoodCRC by itself (AUTO_CRC) and retries.
// Registers (FUSB302B datasheet): SWITCHES0 0x02, SWITCHES1 0x03, CONTROL0 0x06, CONTROL1 0x07, CONTROL3 0x09,
// POWER 0x0B, RESET 0x0C, STATUS0 0x40, STATUS1 0x41, FIFOS 0x43.
#include "bringup.h"

static pd_state_t g;
static int g_cc;                               // 1 or 2 once the charger's CC line is known
static int g_msgid;
static uint32_t g_t_attach, g_t_req;
static uint32_t g_pdo[7];
static int g_npdo, g_pos;

static bool rp_tap(int on) {
    String r;
    char c[12];
    snprintf(c, sizeof c, "TAP %d", on);
    return rp_alive() && rp_cmd(c, &r, 300);
}

static void note(const char *m) { strlcpy(g.msg, m, sizeof g.msg); }

static int cc_level(int line) {
    i2c_write8(ADDR_U_PD, 0x02, 0x03 | (line == 1 ? 0x04 : 0x08));
    delay(2);
    uint8_t s = 0;
    return i2c_read8(ADDR_U_PD, 0x40, &s) ? (s & 3) : -1;
}

static int vbus() {
    uint8_t s = 0;
    return i2c_read8(ADDR_U_PD, 0x40, &s) ? (s >> 7) : -1;
}

static void detach() {
    g.attached = g.contract = false;
    g.mv = g.ma = 0;
    g.caps[0] = 0;
    g_cc = 0;
    g_npdo = 0;
    i2c_write8(ADDR_U_PD, 0x03, 0x20);         // transmitter off, no auto GoodCRC
    i2c_write8(ADDR_U_PD, 0x02, 0x03);         // Rd on both lines, nothing measured
}

bool pd_begin(int want_mv) {
    g.want_mv = constrain(want_mv, 5000, 20000);
    if (g.on) {                                // a new voltage on a live link: ask again from the offer we hold
        if (g.attached && g_npdo) g.contract = false, g_t_req = 0;
        return true;
    }
    uint8_t id = 0;
    if (!i2c_read8(ADDR_U_PD, 0x01, &id) || (id & 0x80) == 0) {
        note("the USB-C controller did not answer");
        return false;
    }
    bool ok = i2c_write8(ADDR_U_PD, 0x0C, 0x01);   // software reset: registers at their defaults
    delay(2);
    ok = i2c_write8(ADDR_U_PD, 0x0B, 0x0F) && ok;  // bandgap, receiver, measure block, oscillator
    ok = i2c_write8(ADDR_U_PD, 0x02, 0x03) && ok;  // Rd on both CC lines
    ok = i2c_write8(ADDR_U_PD, 0x09, 0x07) && ok;  // automatic retry, three times
    ok = rp_tap(1) && ok;                          // the CC tap's supply, only after Rd is set (DESIGN_NOTES)
    g.on = ok;
    detach();
    note(ok ? "waiting for a charger on USB-C IN" : "could not set up the USB-C controller");
    if (!ok) pd_end();
    return ok;
}

void pd_end() {
    i2c_write8(ADDR_U_PD, 0x03, 0x20);
    i2c_write8(ADDR_U_PD, 0x02, 0x00);         // Rd and the measurement off before the tap loses its supply
    rp_tap(0);
    i2c_write8(ADDR_U_PD, 0x0B, 0x01);         // POWER back to its power-up value
    memset(&g, 0, sizeof g);
    g_cc = 0;
    note("off");
}

void pd_get(pd_state_t *o) { *o = g; }

// one message out: SOP, the 2-byte header, n 4-byte objects, CRC by the chip, EOP
static bool send(int type, const uint32_t *obj, int n) {
    uint16_t h = (uint16_t)(type | 1 << 6 | (g_msgid & 7) << 9 | n << 12);   // sink, UFP, revision 2.0
    uint8_t b[40];
    int k = 0;
    b[k++] = 0x43;
    b[k++] = 0x12, b[k++] = 0x12, b[k++] = 0x12, b[k++] = 0x13;
    b[k++] = 0x80 | (2 + 4 * n);
    b[k++] = h & 0xFF, b[k++] = h >> 8;
    for (int i = 0; i < n; i++)
        for (int j = 0; j < 4; j++) b[k++] = obj[i] >> (8 * j) & 0xFF;
    b[k++] = 0xFF, b[k++] = 0x14, b[k++] = 0xFE, b[k++] = 0xA1;   // CRC, EOP, transmitter off after it, start
    g_msgid++;
    return i2c_write_bytes(ADDR_U_PD, b, k);
}

// one message in, if any: the header, and up to 7 objects. GoodCRC messages (for what we sent) are dropped.
static bool receive(uint16_t *head, uint32_t obj[7]) {
    for (int tries = 0; tries < 4; tries++) {
        uint8_t s1 = 0;
        if (!i2c_read8(ADDR_U_PD, 0x41, &s1) || (s1 & 0x20)) return false;   // RX_EMPTY
        uint8_t b[3];
        if (!i2c_read_regs(ADDR_U_PD, 0x43, b, 3)) return false;
        if ((b[0] & 0xE0) != 0xE0) {           // not SOP (a cable's SOP' reply, or rubbish): empty the buffer
            i2c_write8(ADDR_U_PD, 0x07, 0x04);
            return false;
        }
        uint16_t h = b[1] | b[2] << 8;
        int n = h >> 12 & 7;
        uint8_t d[32];
        if (!i2c_read_regs(ADDR_U_PD, 0x43, d, 4 * n + 4)) return false;   // objects, then the CRC
        if (n == 0 && (h & 0x1F) == 1) continue;                           // GoodCRC
        for (int i = 0; i < n; i++) obj[i] = d[4 * i] | d[4 * i + 1] << 8 | d[4 * i + 2] << 16 | (uint32_t)d[4 * i + 3] << 24;
        *head = h;
        return true;
    }
    return false;
}

// the highest fixed supply at or under the voltage asked for; position 1 (5 V) always exists
static void request() {
    int best = 0;
    g.caps[0] = 0;
    for (int i = 0; i < g_npdo; i++) {
        if (g_pdo[i] >> 30) continue;          // not a fixed supply
        int mv = (g_pdo[i] >> 10 & 0x3FF) * 50, ma = (g_pdo[i] & 0x3FF) * 10;
        char one[16];
        snprintf(one, sizeof one, "%s%gV %gA", g.caps[0] ? ", " : "", mv / 1000.0, ma / 1000.0);
        if (strlen(g.caps) + strlen(one) < sizeof g.caps) strcat(g.caps, one);
        if (mv <= g.want_mv && mv <= 20000 && mv >= (g_pdo[best] >> 10 & 0x3FF) * 50) best = i;
    }
    uint32_t ma10 = g_pdo[best] & 0x3FF;
    uint32_t rdo = (uint32_t)(best + 1) << 28 | 1u << 24 | ma10 << 10 | ma10;   // no USB suspend; the offered current
    g_pos = best;
    send(2, &rdo, 1);
    g_t_req = millis();
}

void pd_service() {
    if (!g.on) return;
    int vb = vbus();
    if (vb < 0) return;
    if (!g.attached) {
        if (!vb) return;
        // the charger's CC line: the one that reads above the Rd threshold
        int l1 = cc_level(1), l2 = cc_level(2);
        g_cc = l1 > l2 ? 1 : l2 > l1 ? 2 : 0;
        if (!g_cc) {
            i2c_write8(ADDR_U_PD, 0x02, 0x03);
            note(l1 <= 0 ? "5 V on USB-C IN, no charger on its CC lines (not a C-to-C cable?)" : "both CC lines read the same");
            return;
        }
        i2c_write8(ADDR_U_PD, 0x02, 0x03 | (g_cc == 1 ? 0x04 : 0x08));
        i2c_write8(ADDR_U_PD, 0x0C, 0x02);     // PD logic reset
        i2c_write8(ADDR_U_PD, 0x07, 0x04);     // receive buffer empty
        i2c_write8(ADDR_U_PD, 0x03, 0x24 | (g_cc == 1 ? 0x01 : 0x02));   // transmit on that line, auto GoodCRC, rev 2.0
        g_msgid = 0;
        g.attached = true;
        g.mv = 5000;
        g_t_attach = millis();
        g_t_req = 0;
        note("charger found: 5 V, reading what it offers");
        // its Source_Capabilities come within about 200 ms and repeat: wait here so the answer is in time
        for (uint32_t t0 = millis(); millis() - t0 < 700 && !g.contract;) {
            pd_service();
            delay(1);
        }
        return;
    }
    if (!vb) {                                 // unplugged (or the charger reset its output)
        detach();
        note("waiting for a charger on USB-C IN");
        return;
    }
    if (g_npdo && !g.contract && !g_t_req) request();   // a new voltage asked for on a live link
    uint16_t h;
    uint32_t obj[7];
    while (receive(&h, obj)) {
        int type = h & 0x1F, n = h >> 12 & 7;
        if (n && type == 1) {                  // Source_Capabilities
            g_npdo = n;
            memcpy(g_pdo, obj, sizeof g_pdo);
            g.contract = false;
            request();
        } else if (n && type == 15) {          // vendor message (a cable or dock asking who we are): no answer needed
        } else if (n) {
            send(4, nullptr, 0);               // any other data message: Reject
        } else if (type == 3) {                // Accept
            note("the charger accepted, changing its output");
        } else if (type == 6) {                // PS_RDY: the new voltage is there
            if (g_npdo) {
                g.mv = (g_pdo[g_pos] >> 10 & 0x3FF) * 50;
                g.ma = (g_pdo[g_pos] & 0x3FF) * 10;
                g.contract = true;
                snprintf(g.msg, sizeof g.msg, "contract %g V, up to %g A", g.mv / 1000.0, g.ma / 1000.0);
            }
        } else if (type == 4 || type == 12) {  // Reject, Wait
            note("the charger refused the request");
            g_t_req = millis();
        } else if (type == 8) {                // Get_Sink_Cap: 5 V 100 mA is all we ever need
            uint32_t snk = 5000 / 50 << 10 | 10;
            send(4, &snk, 1);                  // Sink_Capabilities
        } else if (type == 13) {               // Soft_Reset: Accept, counters to 0, its capabilities follow
            g_msgid = 0;
            send(3, nullptr, 0);
            g.contract = false;
        } else if (type != 1) {
            send(4, nullptr, 0);               // Reject (swaps and the rest)
        }
    }
    if (!g.contract && !g_npdo && millis() - g_t_attach > 3000 && g.msg[0] != 'n')
        note("no PD messages: a plain 5 V source");
}
