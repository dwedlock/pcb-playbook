/* demo5v firmware: the board's arithmetic (see model.h). No register access here. */
#include "model.h"

#include <math.h>
#include <stddef.h>

float vdda_from_vref(float raw_vref, uint16_t vrefint_cal)
{
    if (raw_vref < 100.0f || vrefint_cal == 0 || vrefint_cal == 0xFFFF) return NAN;
    return 3.3f * (float)vrefint_cal / raw_vref;    /* the factory value was taken at VDDA = 3.3 V */
}

float ntc_temp_c(float raw)
{
    if (raw < 20.0f || raw > ADC_FULL - 20.0f) return NAN;     /* shorted or open thermistor */
    float r = 10000.0f * raw / (ADC_FULL - raw);                 /* 10k pull-up to the ADC's own supply */
    float inv_t = 1.0f / 298.15f + logf(r / 10000.0f) / 3950.0f;
    return 1.0f / inv_t - 273.15f;
}

float standing_a(float vout)
{
    if (vout <= 0.0f) return 0.0f;
    float sink = I_SINK_A * (vout >= 0.7f ? 1.0f : vout / 0.7f);  /* Q3 and its diode need about 0.7 V on OUT */
    return sink + G_STANDING * vout;
}

int cc_offer_ma(float v_cc1, float v_cc2)
{
    float v = v_cc1 > v_cc2 ? v_cc1 : v_cc2;     /* only the pin the cable uses carries the source's pull-up */
    if (!(v >= 0.2f)) return 0;                 /* USB-C: vRd-USB 0.2 to 0.66 V, vRd-1.5 to 1.23 V, then 3.0 A */
    if (v < 0.66f) return 500;
    if (v < 1.23f) return 1500;
    return 3000;
}

void cal_defaults(cal_t *c)
{
    c->vset_k = c->vrb_k = c->irb_k = c->ilim_k = 1.0f;
    c->vset_o = c->vrb_o = c->irb_o = c->ilim_o = 0.0f;
}

static bool in(float x, float lo, float hi) { return x >= lo && x <= hi; }   /* false for NaN */

bool cal_sane(const cal_t *c)
{
    return in(c->vset_k, 0.9f, 1.1f) && in(c->vrb_k, 0.9f, 1.1f) && in(c->irb_k, 0.9f, 1.1f) &&
           in(c->ilim_k, 0.9f, 1.1f) && in(c->vset_o, -0.1f, 0.1f) && in(c->vrb_o, -0.1f, 0.1f) &&
           in(c->irb_o, -0.02f, 0.02f) && in(c->ilim_o, -0.02f, 0.02f);
}

float vset_pin_for_out(float vout, float vdda)
{
    /* U7A holds FB = VSET. FB is OUT through R_FB1, GND through R_FB2 and +3V3A (= VDDA) through R_FB_BIAS. */
    const float g = 1.0f / R_FB1 + 1.0f / R_FB2 + 1.0f / R_FB_BIAS;
    return (vout / R_FB1 + vdda / R_FB_BIAS) / g;
}

static uint16_t code_for(float v, float vdda)
{
    if (!(vdda > 2.0f) || !(v > 0.0f)) return 0;
    float code = v / vdda * ADC_FULL + 0.5f;
    if (code > ADC_FULL) code = ADC_FULL;
    return (uint16_t)code;
}

uint16_t dac_vset_code(float vout, float vdda, const cal_t *c)
{
    if (!(vout > 0.0f)) return 0;                       /* 0 is off: below the 20 mV bias */
    float model = (vout - c->vset_o) / c->vset_k;
    if (model < 0.0f) return 0;
    return code_for(vset_pin_for_out(model, vdda), vdda);
}

uint16_t dac_iset_code(float i_limit, float vout_target, float vdda, const cal_t *c)
{
    if (!(i_limit > 0.0f)) return 0;
    float model = (i_limit - c->ilim_o) / c->ilim_k;
    if (model < 0.0f) model = 0.0f;
    /* U7B limits the current through the sense resistor, which carries the board's own standing load too */
    return code_for((model + standing_a(vout_target)) * ISENSE_V_PER_A, vdda);
}

float vout_read(float raw_vout, float vdda, const cal_t *c)
{
    float v = c->vrb_k * raw_to_v(raw_vout, vdda) * K_VOUT + c->vrb_o;
    return v < 0.0f ? 0.0f : v;
}

float iload_read(float raw_isense, float vout, bool output_on, float vdda, const cal_t *c)
{
    float i = raw_to_v(raw_isense, vdda) / ISENSE_V_PER_A;
    if (output_on) i -= standing_a(vout);    /* the sense resistor also carries Q3, the bleed and the dividers */
    return c->irb_k * i + c->irb_o;
}

float limit_now(float user_i, float vout_target, float v6, float temp_c, int port_ma, int *reason)
{
    float lim = user_i;
    int why = LIM_USER;
    if (port_ma < 1500 && lim > I_PORT_LOW) {
        lim = I_PORT_LOW;     /* the board's draw follows the output current, whatever the output voltage */
        why = LIM_PORT;
    }
    float pmax = P_Q1_MAX;
    if (isnan(temp_c)) {
        pmax = P_Q1_HOT;
    } else if (temp_c > T_DERATE) {
        pmax = P_Q1_MAX - (P_Q1_MAX - P_Q1_HOT) * (temp_c - T_DERATE) / (T_HOT_FULL - T_DERATE);
        if (pmax < P_Q1_HOT) pmax = P_Q1_HOT;
    }
    float vdrop = v6 - vout_target - V_D5;
    if (!(vdrop > 0.5f)) vdrop = 0.5f;
    float heat = pmax / vdrop;
    if (lim > heat) {
        lim = heat;
        why = LIM_HEAT;
    }
    if (reason) *reason = why;
    return lim;
}

void trip_reset(trip_t *t)
{
    t->v_exp = 0.0f;
    t->limiting_ms = t->over_i_ms = t->over_v_ms = 0;
    t->last_limit_ms = 1000000u;
    t->i_ref = NAN;
}

int trip_tick(trip_t *t, float target, float vout, float iload, float i_limit, float temp_c,
              uint32_t trip_ms, bool hold_limit_trip, bool *limiting)
{
    /* the set point reaches the loop through 10k and 1 uF: follow it, so a ramp is not taken for a limit */
    t->v_exp += (target - t->v_exp) * 0.09516f;          /* 1 - exp(-1 ms / 10 ms) */

    bool lim = iload >= 0.92f * i_limit - 0.004f && vout < t->v_exp - (0.03f * t->v_exp + 0.05f);
    if (limiting) *limiting = lim;
    if (lim) {
        t->limiting_ms++;
        t->last_limit_ms = 0;
    } else {
        t->limiting_ms = 0;
        if (t->last_limit_ms < 1000000u) t->last_limit_ms++;
    }
    /* The over-current check (a failed limit loop) follows a lowered limit down over about 10 ms: ISET's 1 ms filter
     * and U7B coming out of saturation take a few ms to pull the current down, and what flowed under the old limit
     * was allowed a moment ago. Board 1 (2026-12-12): 0.135 A flowing under a 0.3 A limit, the limit set to 0.100 A
     * while on: the check, then at once 1.05 x 0.100 + 0.030 = 0.135 A, tripped before the loop took over. A
     * raised limit counts at once. */
    if (!(t->i_ref >= i_limit)) t->i_ref = i_limit;
    else t->i_ref += (i_limit - t->i_ref) * 0.09516f;     /* 1 - exp(-1 ms / 10 ms) */
    t->over_i_ms = iload > t->i_ref * 1.05f + 0.030f ? t->over_i_ms + 1 : 0;
    float vref = target > t->v_exp ? target : t->v_exp;
    t->over_v_ms = vout > vref * 1.1f + 0.3f ? t->over_v_ms + 1 : 0;

    if (isnan(temp_c) || temp_c >= T_TRIP_FW) return TRIP_HOT;
    if (t->over_i_ms >= 5) return TRIP_OVER_I;
    if (!hold_limit_trip && t->limiting_ms >= trip_ms) return TRIP_LIMIT;
    if (t->over_v_ms >= 500) return TRIP_OVER_V;
    return TRIP_NONE;
}

char *fmt_f(char *buf, float v, int dec)
{
    char *p = buf;
    if (isnan(v)) {
        p[0] = 'n'; p[1] = 'a'; p[2] = 'n'; p[3] = 0;
        return buf;
    }
    uint32_t scale = 1;
    for (int i = 0; i < dec; i++) scale *= 10;
    float a = v < 0.0f ? -v : v;
    if (a > 1.0e6f) a = 1.0e6f;
    uint32_t x = (uint32_t)(a * (float)scale + 0.5f);
    if (v < 0.0f && x != 0) *p++ = '-';
    uint32_t ip = x / scale, fp = x % scale;
    char tmp[12];
    int n = 0;
    do { tmp[n++] = (char)('0' + ip % 10); ip /= 10; } while (ip);
    while (n) *p++ = tmp[--n];
    if (dec > 0) {
        *p++ = '.';
        for (int i = dec - 1; i >= 0; i--) {
            uint32_t d = fp;
            for (int k = 0; k < i; k++) d /= 10;
            *p++ = (char)('0' + d % 10);
        }
    }
    *p = 0;
    return buf;
}

bool parse_f(const char *s, float *out)
{
    if (!s) return false;
    while (*s == ' ') s++;
    float sign = 1.0f;
    if (*s == '-' || *s == '+') {
        if (*s == '-') sign = -1.0f;
        s++;
    }
    float v = 0.0f;
    int digits = 0;
    while (*s >= '0' && *s <= '9') { v = v * 10.0f + (float)(*s - '0'); s++; digits++; }
    if (*s == '.') {
        s++;
        float f = 0.1f;
        while (*s >= '0' && *s <= '9') { v += f * (float)(*s - '0'); f *= 0.1f; s++; digits++; }
    }
    if (!digits) return false;
    if (*s == 'm') { v *= 0.001f; s++; }
    if (*s == 'V' || *s == 'v' || *s == 'A' || *s == 'a') s++;
    while (*s == ' ') s++;
    if (*s) return false;
    *out = sign * v;
    return true;
}

uint32_t crc32_update(uint32_t crc, const void *data, uint32_t len)
{
    const uint8_t *p = (const uint8_t *)data;
    crc = ~crc;
    while (len--) {
        crc ^= *p++;
        for (int k = 0; k < 8; k++) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}

float load_volts(float i_want, float r_load)
{
    float v = i_want * r_load;
    float v_w = sqrtf(R_LOAD_W * r_load);
    if (v > v_w) v = v_w;
    if (v > 4.5f) v = 4.5f;
    return v;
}
