/* demo5v firmware: calibration with a multimeter (gate P accuracy item): two voltages with nothing on J2, then two
 * currents and two limits through a resistor with the meter in series. Each gives a gain and an offset; they are kept
 * in the last flash page with a CRC, and only used when every one is in a sane range (model.c cal_sane). */
#include "cal.h"

#include <math.h>
#include <stddef.h>
#include <string.h>

#include "console.h"
#include "hw.h"
#include "supply.h"

#define CAL_MAGIC 0x43563544u      /* "D5VC" */
#define CAL_VERSION 1u
#define F_VOLTS 1u
#define F_AMPS 2u

typedef struct {
    uint32_t magic, version, flags;
    cal_t cal;
    uint32_t crc;
} rec_t;

static uint32_t flags;

bool cal_volts_done(void) { return flags & F_VOLTS; }
bool cal_amps_done(void) { return flags & F_AMPS; }

void cal_load(void)
{
    const rec_t *r = (const rec_t *)CAL_PAGE_ADDR;
    if (r->magic != CAL_MAGIC || r->version != CAL_VERSION) return;
    if (crc32_update(0, r, offsetof(rec_t, crc)) != r->crc || !cal_sane(&r->cal)) return;
    settings.cal = r->cal;
    settings.cal_from_flash = true;
    flags = r->flags;
}

static bool save(void)
{
    rec_t r;
    memset(&r, 0xFF, sizeof r);
    r.magic = CAL_MAGIC;
    r.version = CAL_VERSION;
    r.flags = flags;
    r.cal = settings.cal;
    r.crc = crc32_update(0, &r, offsetof(rec_t, crc));
    sup_off();
    return hw_flash_write(CAL_PAGE_ADDR, &r, sizeof r);
}

static void show(void)
{
    char a[16], b[16];
    const cal_t *c = &settings.cal;
    con_printf("calibration: %s\n", settings.cal_from_flash ? "from flash" : "none stored (the design's values)");
    con_printf("  voltage made:    true = %s x asked + %s V%s\n", fmt_f(a, c->vset_k, 5), fmt_f(b, c->vset_o, 4),
               cal_volts_done() ? "" : "  (not calibrated)");
    con_printf("  voltage read:    true = %s x read + %s V\n", fmt_f(a, c->vrb_k, 5), fmt_f(b, c->vrb_o, 4));
    con_printf("  current read:    true = %s x read + %s A%s\n", fmt_f(a, c->irb_k, 5), fmt_f(b, c->irb_o, 4),
               cal_amps_done() ? "" : "  (not calibrated)");
    con_printf("  current limit:   true = %s x asked + %s A\n", fmt_f(a, c->ilim_k, 5), fmt_f(b, c->ilim_o, 4));
}

/* asks for a meter reading; NAN if none (stop, timeout, nonsense) */
static float meter(const char *prompt, float lo, float hi)
{
    for (int tries = 0; tries < 3; tries++) {
        const char *a = con_ask(prompt, 300000u);
        if (is_stop(a) || !*a) return NAN;
        float v;
        if (parse_f(a, &v) && v >= lo && v <= hi) return v;
        con_puts("That is not a reading in range: type it again (or stop).\r\n");
    }
    return NAN;
}

static bool settle(uint32_t ms)
{
    if (!con_wait(ms)) return false;
    if (sup_mode() != M_ON) {
        con_printf("the output went off: %s\n", sup_off_text(sup_off_reason()));
        return false;
    }
    return true;
}

static bool keep_and_save(const cal_t *old, uint32_t flag)
{
    if (!cal_sane(&settings.cal)) {
        con_puts("These numbers are outside the sane range (gain 0.9 to 1.1, small offsets): not kept. Check the "
                 "meter's range and leads, and the readings typed.\r\n");
        settings.cal = *old;
        return false;
    }
    show();
    const char *a = con_ask("Keep these and save them in the chip? y/n: ", 300000u);
    if (strcmp(a, "y") && strcmp(a, "yes")) {
        settings.cal = *old;
        con_puts("not kept\r\n");
        return false;
    }
    flags |= flag;
    settings.cal_from_flash = true;
    bool ok = save();
    con_puts(ok ? "saved\r\n" : "the flash write failed: kept until the next reset only\r\n");
    return ok;
}

static void cal_volts(void)
{
    char a[16];
    sup_off();
    const char *ans = con_ask("Voltage calibration. Unplug everything from J2 and put your meter (DC volts) across "
                              "J2. Ready? y/n: ", 300000u);
    if (strcmp(ans, "y") && strcmp(ans, "yes")) return;
    cal_t old = settings.cal;
    float v0 = settings.v_set, i0 = settings.i_set;
    settings.cal.vset_k = settings.cal.vrb_k = 1.0f;
    settings.cal.vset_o = settings.cal.vrb_o = 0.0f;
    static const float asked[2] = {1.0f, 4.5f};
    float m[2], r[2];
    bool ok = true;
    sup_set_i(0.050f);
    for (int k = 0; k < 2 && ok; k++) {
        sup_set_v(asked[k]);
        if (k == 0) {
            const char *err = sup_on();
            if (err) { con_printf("on refused: %s\n", err); ok = false; break; }
        }
        ok = settle(800);
        if (!ok) break;
        r[k] = meas.vout;
        con_printf("output asked %s V. ", fmt_f(a, asked[k], 3));
        m[k] = meter("Type the meter's reading in volts: ", 0.3f, 5.6f);
        ok = !isnan(m[k]) && sup_mode() == M_ON;
    }
    sup_off();
    settings.v_set = v0;
    settings.i_set = i0;
    if (!ok || fabsf(r[1] - r[0]) < 1.0f) {
        settings.cal = old;
        con_puts("voltage calibration not finished: nothing changed\r\n");
        return;
    }
    settings.cal.vset_k = (m[1] - m[0]) / (asked[1] - asked[0]);
    settings.cal.vset_o = m[0] - settings.cal.vset_k * asked[0];
    settings.cal.vrb_k = (m[1] - m[0]) / (r[1] - r[0]);
    settings.cal.vrb_o = m[0] - settings.cal.vrb_k * r[0];
    keep_and_save(&old, F_VOLTS);
}

static void cal_amps(void)
{
    char a[16], b[16];
    sup_off();
    const char *ans = con_ask("Current calibration. Put a resistor (2 to 40 ohm, 0.5 W or more: it stays on while "
                              "you read the meter; 10 ohm is best) in series with your meter (DC amps, its 10 A "
                              "socket) across J2, and type the resistor's value in ohms: ", 300000u);
    float rl;
    if (!parse_f(ans, &rl) || rl < R_LOAD_MIN || rl > R_LOAD_MAX) {
        con_puts("not started\r\n");
        return;
    }
    /* above 30 ohm nothing here passes 5 V / 30 ohm = 0.17 A: a 200 mA range reads it ten times finer than 10 A */
    if (rl >= 30.0f)
        con_printf("With %s ohm the current stays under %s A: if your meter has a 200 mA range (its mA socket), use "
                   "that now; it reads ten times finer than the 10 A socket.\n", fmt_f(a, rl, 1),
                   fmt_f(b, 5.0f / rl, 2));
    cal_t old = settings.cal;
    float v0 = settings.v_set, i0 = settings.i_set;
    settings.cal.irb_k = settings.cal.ilim_k = 1.0f;
    settings.cal.irb_o = settings.cal.ilim_o = 0.0f;
    float m[4], r[4];
    bool ok = true;
    /* two currents held by the voltage loop: the read-back */
    static const float amps[2] = {0.050f, 0.200f};
    sup_set_i(0.300f);
    for (int k = 0; k < 2 && ok; k++) {
        sup_set_v(load_volts(amps[k], rl));
        if (k == 0) {
            const char *err = sup_on();
            if (err) { con_printf("on refused: %s\n", err); ok = false; break; }
        }
        ok = settle(800);
        if (!ok) break;
        r[k] = meas.iload;
        con_printf("about %s A flowing. ", fmt_f(a, load_volts(amps[k], rl) / rl, 3));
        m[k] = meter("Type the meter's reading in amps (0.0503, or 50.3m): ", 0.005f, 0.6f);
        ok = !isnan(m[k]) && sup_mode() == M_ON;
    }
    /* two limits, each with the voltage asked at twice what the limit allows, plus 0.25 V so that a low resistor
     * with the meter's own resistance in series still reaches the limit: the limit itself. The second is 0.150 A,
     * or less with a high resistor, so that 5 V can still push past it (33 ohm: 0.114 A). */
    float lims[2] = {0.050f, 0.75f * 5.0f / rl};
    if (lims[1] > 0.150f) lims[1] = 0.150f;
    sup_hold_limit_trip(true);
    for (int k = 0; k < 2 && ok; k++) {
        sup_set_i(lims[k]);
        float v = 2.0f * lims[k] * rl + 0.25f;
        sup_set_v(v > 5.0f ? 5.0f : v);
        ok = settle(800);
        if (!ok) break;
        if (!meas.limiting) {
            con_printf("the output is not at the limit (%s A flowing): a resistor this high cannot reach it\n",
                       fmt_f(a, meas.iload, 4));
            ok = false;
            break;
        }
        r[2 + k] = lims[k];
        con_printf("limit asked %s A. ", fmt_f(a, lims[k], 3));
        m[2 + k] = meter("Type the meter's reading in amps: ", 0.005f, 0.6f);
        ok = !isnan(m[2 + k]) && sup_mode() == M_ON;
    }
    sup_hold_limit_trip(false);
    sup_off();
    settings.v_set = v0;
    settings.i_set = i0;
    if (!ok || fabsf(r[1] - r[0]) < 0.05f) {
        settings.cal = old;
        con_puts("current calibration not finished: nothing changed\r\n");
        return;
    }
    settings.cal.irb_k = (m[1] - m[0]) / (r[1] - r[0]);
    settings.cal.irb_o = m[0] - settings.cal.irb_k * r[0];
    settings.cal.ilim_k = (m[3] - m[2]) / (r[3] - r[2]);
    settings.cal.ilim_o = m[2] - settings.cal.ilim_k * r[2];
    keep_and_save(&old, F_AMPS);
}

void cal_cmd(const char *what)
{
    if (!strcmp(what, "v")) cal_volts();
    else if (!strcmp(what, "i")) cal_amps();
    else if (!strcmp(what, "show") || !*what) show();
    else if (!strcmp(what, "clear")) {
        sup_off();
        bool ok = hw_flash_erase(CAL_PAGE_ADDR);
        cal_defaults(&settings.cal);
        settings.cal_from_flash = false;
        flags = 0;
        con_puts(ok ? "calibration cleared: the design's values again\r\n" : "the flash erase failed\r\n");
    } else {
        con_puts("cal v | cal i | cal show | cal clear\r\n");
    }
}
