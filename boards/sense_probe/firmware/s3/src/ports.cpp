// The plug-in ports: Qwiic (the 3.3 V switch U26 and the I2C repeater U27, shared with the Lepton socket, on channel 1
// of the I2C switch U59: the board's parts are on channel 0), the Lepton data path (the SN74LVC2G125 buffers U30 / U31
// onto the scope ADC's clock and data lines, enabled by the second expander's LEP_CS_N), and the optional steps with
// something plugged in: a Qwiic module, the Lepton, the probe pen.
#include "bringup.h"

// ------------------------------------------------------------------------------------------------ Qwiic port
static void test_qwiic() {
    if (!exp_ready()) {
        result(T_QWIIC, R_SKIP, "needs the expander");
        return;
    }
    bool off0[128], on0[128], off1[128], on1[128];
    int old = i2c_use(0);
    i2c_scan(off0);
    i2c_use(1);
    String b1 = i2c_scan(off1);
    exp_set(EXP_QW_EN, true);
    delay(50);
    i2c_use(0);
    String on = i2c_scan(on0);
    i2c_use(1);
    String s1 = i2c_scan(on1);
    i2c_use(old);
    String missing, extra, sock;
    for (int a = 1; a < 127; a++) {
        if (off0[a] && !on0[a]) missing += String(missing.length() ? " " : "") + "0x" + String(a, HEX);
        if (!off0[a] && on0[a]) extra += String(extra.length() ? " " : "") + "0x" + String(a, HEX);
        if (on1[a] && a != ADDR_U_I2C_MUX) sock += String(sock.length() ? " " : "") + "0x" + String(a, HEX);
    }
    // the port stays on for the Lepton path test
    if (!on1[ADDR_U_I2C_MUX])
        result(T_QWIIC, R_FAIL, "with the port on, channel 1 does not answer (a stuck B side holds the bus through "
               REF_U_QW_I2C "; its pull-ups " REF_R_QW_SDA_PU " / " REF_R_QW_SCL_PU "); channel 1 off: %s", b1.c_str());
    else if (missing.length() || extra.length() || sock.length())
        result(T_QWIIC, R_FAIL, "with the port on: channel 0 missing %s, extra %s; channel 1 (the sockets) answers at %s "
               "(nothing should be plugged in)", missing.length() ? missing.c_str() : "none",
               extra.length() ? extra.c_str() : "none", sock.length() ? sock.c_str() : "nothing");
    else
        result(T_QWIIC, R_PASS, "QW_3V3 on (" REF_U_QW_SW "), repeater " REF_U_QW_I2C " up: channel 0 answers exactly "
               "as before (%s), channel 1 only the switch (%s)", on.c_str(), s1.c_str());
}

static int rp_sdo() {
    String r;
    int v = -1;
    if (rp_cmd("SDO", &r)) sscanf(r.c_str(), "SDO %d", &v);
    return v;
}

static void test_lepton_path() {
    if (!rp_alive() || !exp_ready()) {
        result(T_LEPTON_PATH, R_SKIP, "needs the RP2350 and the expanders");
        return;
    }
    exp_set(EXP_QW_EN, true);                  // the buffers run from the Qwiic rail
    delay(20);
    exp2_set(EXP2_LEP_CS_N, true);
    delay(5);
    int off = rp_sdo();                        // buffer off: the RP2350's pull-up holds the scope ADC's data line high
    exp2_set(EXP2_LEP_CS_N, false);
    delay(5);
    int on = rp_sdo();                         // buffer on: it drives the Lepton's MISO, held low by its pull-down
    exp2_set(EXP2_LEP_CS_N, true);
    exp_set(EXP_QW_EN, false);
    if (off == 1 && on == 0)
        result(T_LEPTON_PATH, R_PASS, "LEP_CS_N high: SADC_SDO free (reads 1 with the pull-up); low: " REF_U_LEP_BUF
               " drives it from LEP_MISO (" REF_R_LEP_MISO_PD " pull-down) to 0; QW_3V3 up");
    else
        result(T_LEPTON_PATH, R_FAIL, "SADC_SDO reads %d with LEP_CS_N high (want 1), %d with it low (want 0): "
               REF_U_LEP_BUF " (its supply QW_3V3 from " REF_U_QW_SW "), " REF_R_LEP_MISO " / " REF_R_LEP_MISO_PD
               ", " REF_R_LEP_CS_PU, off, on);
}

void tests_ports() {
    test_qwiic();
    test_lepton_path();
    if (exp_ready()) {
        exp_set(EXP_QW_EN, false);
        exp2_set(EXP2_LEP_CS_N, true);
    }
}

// ------------------------------------------------------------------------------------------------ optional: a module
// What each board part reads back; a module answering at one of these addresses changes it (review finding 5).
struct id_snap_t { uint16_t v[16]; };

static void snap_ids(id_snap_t *s) {
    int k = 0;
    uint8_t b;
    uint16_t w;
    auto r8 = [&](uint8_t a, uint8_t reg) { s->v[k++] = i2c_read8(a, reg, &b) ? b : 0xFFFF; };
    auto r16 = [&](uint8_t a, uint8_t reg) { s->v[k++] = i2c_read16be(a, reg, &w) ? w : 0xFFFF; };
    r8(ADDR_U_EXP, 3);
    r8(ADDR_U_EXP2, 3);
    r8(ADDR_U_PD, 0x01);
    r16(ADDR_U_GAUGE, 0x08);
    r16(ADDR_U_VT_INA, 0xFF);
    r16(ADDR_U_PT_INA, 0xFF);
    r16(ADDR_U_BN_UA, 0x3F);
    r16(ADDR_U_BN_INA, 0xFF);
    r16(ADDR_U_BAT_INA, 0xFF);
    r8(ADDR_U_CHG, 0x0B);
    uint8_t d[24];
    bool ok = i2c_read_bytes(ADDR_U_BN_DAC, d, 24);
    s->v[k++] = ok ? (uint16_t)((d[1] & 0x0F) << 8 | d[2]) : 0xFFFF;   // DAC A code
    s->v[k++] = ok ? (uint16_t)((d[7] & 0x0F) << 8 | d[8]) : 0xFFFF;   // DAC B code
}

static const char *SNAP_NAME[] = {REF_U_EXP, REF_U_EXP2, REF_U_PD, REF_U_GAUGE, REF_U_VT_INA, REF_U_PT_INA,
                                  REF_U_BN_UA, REF_U_BN_INA, REF_U_BAT_INA, REF_U_CHG, REF_U_BN_DAC " A",
                                  REF_U_BN_DAC " B"};

static void test_qwiic_dev() {
    if (!exp_ready()) {
        result(T_QWIIC_DEV, R_SKIP, "needs the expander");
        return;
    }
    if (ask("Optional: plug a Qwiic module (an MLX90640 or any other) into " REF_J_QW ", then OK. BACK skips.", 120000) !=
        1) {
        result(T_QWIIC_DEV, R_SKIP, "no module");
        return;
    }
    bool off_seen[128], on_seen[128];
    id_snap_t before, after;
    int old = i2c_use(1);                      // the sockets' channel
    i2c_scan(off_seen);
    i2c_use(0);
    snap_ids(&before);
    exp_set(EXP_QW_EN, true);
    delay(300);
    i2c_use(1);
    i2c_scan(on_seen);
    i2c_use(0);
    snap_ids(&after);
    i2c_use(1);
    String fresh, clash, mlx;
    for (int a = 1; a < 127; a++)
        if (on_seen[a] && !off_seen[a]) fresh += String(fresh.length() ? " " : "") + "0x" + String(a, HEX);
    for (int k = 0; k < 12; k++)
        if (before.v[k] != after.v[k])
            clash += String(clash.length() ? ", " : "") + SNAP_NAME[k] + " 0x" + String(before.v[k], HEX) + "->0x" +
                     String(after.v[k], HEX);
    if (on_seen[0x33] && !off_seen[0x33]) {
        uint16_t c1 = 0;
        bool ok = i2c_read_reg16(0x33, 0x800D, &c1);
        mlx = ok ? String("; MLX90640 at 0x33, control register 0x") + String(c1, HEX) + (c1 == 0x1901 ? " (its default)"
                                                                                                       : "")
                 : String("; 0x33 answers but its control register does not read");
    }
    i2c_use(old);
    exp_set(EXP_QW_EN, false);
    if (clash.length())
        result(T_QWIIC_DEV, R_FAIL, "a board part reads differently with the module powered: %s. The sockets are on "
               "their own channel of " REF_U_I2C_MUX " (finding 5), so the switch is joining both channels or the "
               "module disturbs the supply; new on channel 1: %s", clash.c_str(), fresh.length() ? fresh.c_str() : "none");
    else if (!fresh.length())
        result(T_QWIIC_DEV, R_FAIL, "no new address with the port on: module seated? QW_3V3 (" REF_U_QW_SW "), "
               REF_U_QW_I2C ", " REF_J_QW);
    else
        result(T_QWIIC_DEV, R_PASS, "on channel 1 behind the repeater: %s; every board part and the bench DAC's codes "
               "unchanged on channel 0%s", fresh.c_str(), mlx.c_str());
    ask("Unplug the module, then OK.", 60000);
}

// ------------------------------------------------------------------------------------------------ optional: Lepton
static void test_lepton() {
    if (!exp_ready() || !rp_alive()) {
        result(T_LEPTON, R_SKIP, "needs the expanders and the RP2350");
        return;
    }
    if (ask("Optional: plug the FLIR Lepton (on its breakout) into " REF_J_LEP ", then OK. BACK skips.", 120000) != 1) {
        result(T_LEPTON, R_SKIP, "no Lepton");
        return;
    }
    exp2_set(EXP2_LEP_CS_N, true);
    exp_set(EXP_QW_EN, true);
    int old = i2c_use(1);                      // the Lepton's CCI is on the sockets' channel
    // CCI status register 0x0002: bit 0 busy, bit 1 boot mode (1 = normal), bit 2 boot status (1 = booted)
    uint16_t st = 0;
    bool answered = false, booted = false;
    uint32_t t0 = millis();
    while (millis() - t0 < 8000 && !booted) {
        if (i2c_read_reg16(0x2A, 0x0002, &st)) {
            answered = true;
            booted = (st & 0x07) == 0x06;
        }
        delay(100);
    }
    i2c_use(old);
    if (!booted) {
        exp_set(EXP_QW_EN, false);
        result(T_LEPTON, R_FAIL, answered ? "CCI at 0x2A answers but status 0x%04X after 8 s (not booted)"
                                          : "no answer at 0x2A in 8 s (seated? QW_3V3, " REF_U_QW_I2C ")", st);
        ask("Unplug the Lepton, then OK.", 60000);
        return;
    }
    uint32_t boot_ms = millis() - t0;
    delay(300);
    exp2_set(EXP2_LEP_CS_N, false);            // the Lepton's CS low (through U31) and the data buffer on
    delay(5);
    String r;
    int good = -1, discard = -1, bad = -1, zero = -1;
    if (rp_cmd("LEP 1500", &r, 4000)) sscanf(r.c_str(), "LEP %d %d %d %d", &good, &discard, &bad, &zero);
    exp2_set(EXP2_LEP_CS_N, true);
    exp_set(EXP_QW_EN, false);
    if (good > 0)
        result(T_LEPTON, R_PASS, "CCI booted (status 0x%04X, %u ms); VoSPI: %d packets with good CRCs, %d discard, %d "
               "bad, %d empty", st, (unsigned)boot_ms, good, discard, bad, zero);
    else if (discard > 0)
        result(T_LEPTON, R_CHECK, "CCI booted; VoSPI gave %d discard packets and no image packet (%d bad, %d empty): the "
               "data path works, the read may be too slow to keep sync", discard, bad, zero);
    else
        result(T_LEPTON, R_FAIL, "CCI booted, but no VoSPI packets (%d bad, %d empty; reply '%s'): LEP_CS through "
               REF_U_LEP_CS " / " REF_R_LEP_CS ", the clock through " REF_U_LEP_BUF " / " REF_R_LEP_SCK ", MISO through "
               REF_R_LEP_MISO, bad, zero, r.c_str());
    ask("Unplug the Lepton, then OK.", 60000);
}

// ------------------------------------------------------------------------------------------------ optional: pen
static void test_pen() {
    if (!rp_alive()) {
        result(T_PEN, R_SKIP, "needs the RP2350");
        return;
    }
    if (ask("Optional: plug the probe pen into " REF_J_PEN ", then OK. BACK skips.", 120000) != 1) {
        result(T_PEN, R_SKIP, "no pen");
        return;
    }
    String bad;
    if (rp_get("PEN_BTN") != 1) bad += "button line low before a press; ";
    say("Press the pen's button now (s on the console skips).");
    uint32_t t0 = millis();
    int pressed = -1;
    while (millis() - t0 < 20000 && pressed < 0) {
        if (Serial.available() && tolower(Serial.read()) == 's') break;
        if (rp_get("PEN_BTN") == 0) pressed = millis() - t0;
        delay(30);
    }
    bool released = false;
    t0 = millis();
    while (pressed >= 0 && millis() - t0 < 5000 && !released) {
        released = rp_get("PEN_BTN") == 1;
        delay(30);
    }
    if (pressed < 0) bad += "no press seen; ";
    else if (!released) bad += "the button line stayed low; ";
    String r;
    for (int k = 0; k < 3; k++) {
        rp_cmd("PENLED 1", &r);
        delay(300);
        rp_cmd("PENLED 0", &r);
        delay(300);
    }
    int led = ask("Did the pen's LED blink three times?");
    int aux = rp_adc_mv(4);
    if (led == 0) bad += "LED not seen (" REF_R_PEN_LED ", ring 1 of " REF_J_PEN ", the pen's LED polarity); ";
    if (bad.length())
        result(T_PEN, R_FAIL, "%s(tip = button through " REF_R_PEN_BTN " with " REF_R_PEN_BTN_PU "; aux reads %d mV)",
               bad.c_str(), aux);
    else if (led < 0)
        result(T_PEN, R_SKIP, "button ok; LED not answered; aux %d mV", aux);
    else
        result(T_PEN, R_PASS, "button pressed and released, LED blinks, aux input reads %d mV (ring 2, 0-3.3 V)", aux);
    ask("Unplug the pen, then OK.", 60000);
}

void tests_ports_optional() {
    test_pen();
    test_qwiic_dev();
    test_lepton();
}
