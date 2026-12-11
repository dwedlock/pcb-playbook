/* demo5v firmware: tests of the board arithmetic (src/model.c), run on a PC: make test */
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "model.h"

static int fails, checks;

#define CHECK(cond, ...)                                  \
    do {                                                  \
        checks++;                                         \
        if (!(cond)) {                                    \
            fails++;                                      \
            printf("not ok %s:%d: ", __FILE__, __LINE__); \
            printf(__VA_ARGS__);                          \
            printf("\n");                                 \
        }                                                 \
    } while (0)
#define NEAR(a, b, tol) (fabsf((float)(a) - (float)(b)) <= (tol))

/* the inverse of dac_vset_code, from the loop equation: what output a code gives */
static float out_for_code(uint16_t code, float vdda)
{
    float vset = code / ADC_FULL * vdda;
    float g = 1.0f / R_FB1 + 1.0f / R_FB2 + 1.0f / R_FB_BIAS;
    return (vset * g - vdda / R_FB_BIAS) * R_FB1;
}

static void test_conversions(void)
{
    CHECK(NEAR(vdda_from_vref(1489.0f, 1489), 3.3f, 1e-4f), "vdda at the factory point");
    CHECK(NEAR(vdda_from_vref(1489.0f * 3.3f / 3.29f, 1489), 3.29f, 1e-3f), "vdda at 3.29 V");
    CHECK(isnan(vdda_from_vref(0.0f, 1489)), "vdda with no reading");

    CHECK(NEAR(ntc_temp_c(ADC_FULL / 2.0f), 25.0f, 0.05f), "TH1 at 10k is 25 C");
    float r88 = 10000.0f * expf(3950.0f * (1.0f / 361.15f - 1.0f / 298.15f));
    CHECK(NEAR(r88, 992.0f, 5.0f), "TH1 near 1k at 88 C (design: the hardware trip point), got %f", r88);
    CHECK(NEAR(ntc_temp_c(ADC_FULL * r88 / (10000.0f + r88)), 88.0f, 0.1f), "TH1 reads 88 C");
    CHECK(isnan(ntc_temp_c(2.0f)) && isnan(ntc_temp_c(4094.0f)), "TH1 shorted or open is NaN");

    CHECK(cc_offer_ma(0.0f, 0.0f) == 0, "no CC");
    CHECK(cc_offer_ma(0.42f, 0.0f) == 500, "default USB (56k in an A-to-C cable)");
    CHECK(cc_offer_ma(0.0f, 0.94f) == 1500, "1.5 A source (22k)");
    CHECK(cc_offer_ma(1.69f, 0.0f) == 3000, "3 A source (10k)");

    cal_t c;
    cal_defaults(&c);
    float raw5 = 5.0f / K_VOUT / 3.3f * ADC_FULL;
    CHECK(NEAR(vout_read(raw5, 3.3f, &c), 5.0f, 1e-3f), "output read-back at 5 V");
    float raw_i = (0.25f + standing_a(5.0f)) * ISENSE_V_PER_A / 3.3f * ADC_FULL;
    CHECK(NEAR(iload_read(raw_i, 5.0f, true, 3.3f, &c), 0.25f, 1e-4f), "load current takes the standing load off");
    CHECK(NEAR(iload_read(0.0f, 0.0f, false, 3.3f, &c), 0.0f, 1e-6f), "zero with the output off");
    CHECK(NEAR(standing_a(5.0f), 0.010f + 5.0f * G_STANDING, 1e-6f), "standing load at 5 V");
    CHECK(standing_a(0.0f) == 0.0f, "no standing load at 0 V");
}

static void test_set_points(void)
{
    cal_t c;
    cal_defaults(&c);
    CHECK(dac_vset_code(0.0f, 3.3f, &c) == 0, "0 V is code 0 (off, below the bias)");
    for (float v = 0.1f; v <= 5.0f; v += 0.1f) {
        uint16_t code = dac_vset_code(v, 3.29f, &c);
        CHECK(NEAR(out_for_code(code, 3.29f), v, 0.0025f), "code %u for %.2f V gives %.4f V", code, v,
              out_for_code(code, 3.29f));
    }
    CHECK(dac_vset_code(5.0f, 3.3f, &c) == 2491, "5 V code %u", dac_vset_code(5.0f, 3.3f, &c));

    uint16_t ic = dac_iset_code(0.5f, 5.0f, 3.3f, &c);
    float iset_v = ic / ADC_FULL * 3.3f;
    CHECK(NEAR(iset_v, 2.0f * (0.5f + standing_a(5.0f)), 0.002f), "ISET for 0.5 A: %.4f V", iset_v);
    CHECK(dac_iset_code(0.0f, 5.0f, 3.3f, &c) == 0, "limit 0 is code 0");

    /* a calibration that says the output makes 1 % more and 5 mV more than asked */
    cal_t k = c;
    k.vset_k = 1.01f;
    k.vset_o = 0.005f;
    uint16_t code = dac_vset_code(3.0f, 3.3f, &k);
    float made = 1.01f * out_for_code(code, 3.3f) + 0.005f;
    CHECK(NEAR(made, 3.0f, 0.0025f), "calibrated set point makes %.4f V", made);
    CHECK(cal_sane(&c), "defaults are sane");
    k.vset_k = 1.2f;
    CHECK(!cal_sane(&k), "a 20 %% gain is not");
    k.vset_k = NAN;
    CHECK(!cal_sane(&k), "NaN is not");
}

static void test_limits(void)
{
    int why;
    CHECK(NEAR(limit_now(0.5f, 5.0f, 6.0f, 25.0f, 500, &why), I_PORT_LOW, 1e-6f) && why == LIM_PORT,
          "default USB port: 0.3 A");
    CHECK(NEAR(limit_now(0.5f, 5.0f, 6.0f, 25.0f, 1500, &why), 0.5f, 1e-6f) && why == LIM_USER, "1.5 A port: 0.5 A");
    CHECK(NEAR(limit_now(0.5f, 0.5f, 6.0f, 25.0f, 3000, &why), 1.5f / 5.2f, 1e-4f) && why == LIM_HEAT,
          "0.5 V out: Q1 heat limits it to 1.5 W");
    CHECK(NEAR(limit_now(0.5f, 3.0f, 6.0f, 25.0f, 3000, &why), 0.5f, 1e-6f) && why == LIM_USER,
          "3 V out: the full 0.5 A (scope: from about 3 V up)");
    CHECK(NEAR(limit_now(0.5f, 0.5f, 6.0f, 70.0f, 3000, &why), 1.0f / 5.2f, 1e-4f), "70 C: 1.0 W");
    CHECK(NEAR(limit_now(0.5f, 0.5f, 6.0f, NAN, 3000, &why), P_Q1_HOT / 5.2f, 1e-4f), "no temperature: 0.5 W");
    CHECK(NEAR(limit_now(0.05f, 0.5f, 6.0f, 25.0f, 500, &why), 0.05f, 1e-6f) && why == LIM_USER, "user lowest");
}

/* the board, roughly: the set point's 10 ms filter, the current limit into a resistor, the firmware's fast
 * filters (half a step a millisecond). Returns the ms at which the firmware trips, or 0. */
static uint32_t sim(float target, float r_load, float i_limit, uint32_t trip_ms, int *kind, uint32_t ms_max)
{
    trip_t t;
    trip_reset(&t);
    float vset = 0, vf = 0, ifl = 0;
    for (uint32_t ms = 1; ms <= ms_max; ms++) {
        vset += (target - vset) * 0.09516f;
        float v = vset, i = r_load > 0 ? v / r_load : 0;
        if (i > i_limit) {
            i = i_limit;
            v = i * r_load;
        }
        vf += (v - vf) * 0.5f;
        ifl += (i - ifl) * 0.5f;
        bool lim;
        int k = trip_tick(&t, target, vf, ifl, i_limit, 25.0f, trip_ms, false, &lim);
        if (k) {
            *kind = k;
            return ms;
        }
    }
    *kind = 0;
    return 0;
}

static void test_trip(void)
{
    int kind;
    uint32_t ms = sim(5.0f, 0.001f, 0.1f, TRIP_MS_DEFAULT, &kind, 1000);
    CHECK(kind == TRIP_LIMIT && ms <= 50, "a short at 5 V trips in %u ms (scope: under 50)", ms);
    ms = sim(2.5f, 10.0f, 0.1f, TRIP_MS_DEFAULT, &kind, 1000);
    CHECK(kind == TRIP_LIMIT && ms <= 50, "10 ohm at 2.5 V with a 0.1 A limit trips in %u ms", ms);
    sim(5.0f, 0.0f, 0.1f, TRIP_MS_DEFAULT, &kind, 2000);
    CHECK(kind == 0, "no load: no trip (the ramp is not taken for a limit)");
    sim(2.0f, 10.0f, 0.3f, TRIP_MS_DEFAULT, &kind, 2000);
    CHECK(kind == 0, "10 ohm at 2.0 V under a 0.3 A limit: no trip");

    trip_t t;
    bool lim;
    trip_reset(&t);
    int k = 0;
    uint32_t n;
    for (n = 1; n <= 100 && !k; n++) k = trip_tick(&t, 3.0f, 0.0f, 0.2f, 0.1f, 25.0f, 1000, false, &lim);
    CHECK(k == TRIP_OVER_I && n - 1 == 5, "current well over the limit: off after 5 ms (got %d at %u)", k, n - 1);

    /* the limit lowered while a load draws more (board 1, 2026-12-12): 0.200 A flowing under 0.300 A, then 0.100 A.
     * The loop: ISET's 1 ms filter, then U7B 3 ms late out of saturation, then the ADC's half-a-step filter. */
    for (int broken = 0; broken < 2; broken++) {
        trip_reset(&t);
        float iset = 0.300f, ia = 0.200f, ifl = 0.200f, hist[4] = {0.3f, 0.3f, 0.3f, 0.3f};
        k = 0;
        for (n = 1; n <= 20; n++) k = trip_tick(&t, 2.0f, 2.0f, 0.200f, 0.300f, 25.0f, 30, true, &lim);
        for (n = 1; n <= 200 && !k; n++) {
            iset += (0.100f - iset) * 0.632f;
            for (int j = 3; j > 0; j--) hist[j] = hist[j - 1];
            hist[0] = iset;
            ia = broken ? 0.200f : (0.200f < hist[3] ? 0.200f : hist[3]);
            ifl += (ia - ifl) * 0.5f;
            k = trip_tick(&t, 2.0f, ia * 10.0f, ifl, 0.100f, 25.0f, 30, true, &lim);
        }
        if (!broken)
            CHECK(k == 0, "limit lowered from 0.3 to 0.1 A under a 0.2 A load, loop 4 ms late: no trip (got %d)", k);
        else
            CHECK(k == TRIP_OVER_I && n - 1 <= 25, "the same with a dead loop: over-current trip in %u ms", n - 1);
    }
    trip_reset(&t);
    k = 0;
    for (n = 1; n <= 20; n++) k = trip_tick(&t, 2.0f, 2.0f, 0.050f, 0.100f, 25.0f, 30, false, &lim);
    for (n = 1; n <= 100 && !k; n++) k = trip_tick(&t, 2.0f, 2.0f, 0.300f, 0.300f, 25.0f, 30, false, &lim);
    CHECK(k == 0, "the limit raised to 0.3 A and 0.3 A flows: no trip");
    for (n = 1; n <= 100 && !k; n++) k = trip_tick(&t, 2.0f, 0.0f, 0.400f, 0.300f, 25.0f, 30, false, &lim);
    CHECK(k == TRIP_OVER_I && n - 1 == 5, "a raised limit counts at once: 0.4 A over 0.3 A trips in 5 ms (%u)", n - 1);

    trip_reset(&t);
    k = 0;
    for (n = 1; n <= 2000 && !k; n++) k = trip_tick(&t, 3.0f, 0.0f, 0.1f, 0.1f, 25.0f, 30, true, &lim);
    CHECK(k == 0 && lim, "the limit held with the trip paused (calibration): no trip");

    trip_reset(&t);
    CHECK(trip_tick(&t, 3.0f, 3.0f, 0.0f, 0.1f, 85.0f, 30, false, &lim) == TRIP_HOT, "85 C: off at once");
    trip_reset(&t);
    CHECK(trip_tick(&t, 3.0f, 3.0f, 0.0f, 0.1f, NAN, 30, false, &lim) == TRIP_HOT, "no temperature: off");

    trip_reset(&t);
    t.v_exp = 3.0f;
    k = 0;
    for (n = 1; n <= 1000 && !k; n++) k = trip_tick(&t, 3.0f, 5.7f, 0.0f, 0.1f, 25.0f, 30, false, &lim);
    CHECK(k == TRIP_OVER_V && n - 1 == 500, "5.7 V on J2 set to 3 V: off after 500 ms (%u)", n - 1);

    trip_reset(&t);
    t.v_exp = 5.0f;
    k = 0;
    float v = 5.0f;
    for (n = 1; n <= 1000 && !k; n++) {
        v -= 0.010f / 1000e-6f * 0.001f;      /* 1000 uF on J2 pulled down by the 10 mA standing load */
        if (v < 0.5f) v = 0.5f;
        k = trip_tick(&t, 0.5f, v, 0.0f, 0.1f, 25.0f, 30, false, &lim);
    }
    CHECK(k == 0, "stepping 5 V down to 0.5 V with 1000 uF on J2: no trip (got %d)", k);
}

static void test_text(void)
{
    char b[24];
    CHECK(!strcmp(fmt_f(b, 3.14159f, 3), "3.142"), "%s", b);
    CHECK(!strcmp(fmt_f(b, -0.0004f, 3), "0.000"), "%s", b);
    CHECK(!strcmp(fmt_f(b, -1.5f, 1), "-1.5"), "%s", b);
    CHECK(!strcmp(fmt_f(b, 0.05f, 2), "0.05"), "%s", b);
    CHECK(!strcmp(fmt_f(b, 12.0f, 0), "12"), "%s", b);
    CHECK(!strcmp(fmt_f(b, 0.0123f, 4), "0.0123"), "%s", b);
    CHECK(!strcmp(fmt_f(b, NAN, 2), "nan"), "%s", b);

    float x;
    CHECK(parse_f("3.30", &x) && NEAR(x, 3.3f, 1e-6f), "3.30");
    CHECK(parse_f("100m", &x) && NEAR(x, 0.1f, 1e-6f), "100m");
    CHECK(parse_f("100ma", &x) && NEAR(x, 0.1f, 1e-6f), "100ma");
    CHECK(parse_f("0.1a", &x) && NEAR(x, 0.1f, 1e-6f), "0.1a");
    CHECK(parse_f("5v", &x) && NEAR(x, 5.0f, 1e-6f), "5v");
    CHECK(parse_f("-0.5", &x) && NEAR(x, -0.5f, 1e-6f), "-0.5");
    CHECK(parse_f(".5", &x) && NEAR(x, 0.5f, 1e-6f), ".5");
    CHECK(!parse_f("abc", &x) && !parse_f("", &x) && !parse_f("3.3.3", &x) && !parse_f("y", &x), "not numbers");

    CHECK(crc32_update(0, "123456789", 9) == 0xCBF43926u, "CRC32 check value");
    CHECK(crc32_update(crc32_update(0, "1234", 4), "56789", 5) == 0xCBF43926u, "CRC32 in pieces");
}

/* the test resistor: 0.2 A into 10 ohm as before; capped at 0.5 W and 4.5 V; 33 and 40 ohm still pass a 0.1 A limit */
static void test_load(void)
{
    CHECK(NEAR(load_volts(0.200f, 10.0f), 2.0f, 1e-4f), "10 ohm: 2.0 V");
    CHECK(NEAR(load_volts(0.200f, 2.0f), 0.4f, 1e-4f), "2 ohm: 0.4 V");
    CHECK(NEAR(load_volts(0.050f, 33.0f), 1.65f, 1e-4f), "33 ohm, 50 mA: 1.65 V");
    for (float r = R_LOAD_MIN; r <= R_LOAD_MAX + 1e-3f; r += 0.5f) {
        float v = load_volts(0.200f, r);
        CHECK(v <= 4.5f + 1e-4f && v * v / r <= R_LOAD_W + 1e-4f, "%.1f ohm: %.3f V, %.3f W", r, v, v * v / r);
        CHECK(5.0f / r > 0.100f * 1.2f, "%.1f ohm: 5 V must push past the 0.100 A limit", r);
        float lim2 = 0.75f * 5.0f / r > 0.150f ? 0.150f : 0.75f * 5.0f / r;
        CHECK(5.0f / r > lim2 * 1.3f && lim2 - 0.050f >= 0.04f, "%.1f ohm: cal i's second limit %.3f A", r, lim2);
    }
}

int main(void)
{
    test_load();
    test_conversions();
    test_set_points();
    test_limits();
    test_trip();
    test_text();
    printf("%d checks, %d failed\n", checks, fails);
    return fails ? 1 : 0;
}
