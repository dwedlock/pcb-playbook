/* demo5v firmware: the output (see supply.h). Everything that touches the latch or the set points in normal use
 * runs in the 1 ms tick, so a slow USB write or a long command cannot delay a trip. */
#include "supply.h"

#include <math.h>

#include "hw.h"
#include "stm32f0xx.h"

enum { M_STARTING = 10 };            /* internal: limit set, waiting to arm */

volatile meas_t meas;
settings_t settings;

static volatile int mode = M_OFF;
static volatile int off_reason = OFF_NONE;
static volatile bool hold_trip;
static volatile uint32_t tick, on_at, trip_at, start_at;
static volatile uint16_t test_v, test_i;
static volatile bool test_red;
static trip_t trip;
static float fs[N_CH], ff[N_CH];     /* slow and fast filters of each ADC channel */
static bool filt_ready;
static float i_peak;
static int en_low_ticks, en_high_ticks;

void sup_init(void)
{
    settings.v_set = 0.0f;           /* scope: at reset both set points are 0 and the output is off */
    settings.i_set = 0.0f;
    settings.trip_ms = TRIP_MS_DEFAULT;
    cal_defaults(&settings.cal);
    trip_reset(&trip);
}

int sup_mode(void) { return mode == M_STARTING ? M_OFF : mode; }
int sup_off_reason(void) { return off_reason; }
uint32_t sup_on_ms(void) { return tick - on_at; }
uint32_t sup_trip_at_ms(void) { return trip_at; }
void sup_hold_limit_trip(bool hold) { hold_trip = hold; }

const char *sup_off_text(int r)
{
    switch (r) {
    case OFF_LIMIT: return "held at the current limit for longer than the trip time";
    case OFF_OVER_I: return "the current went over the limit (the limit loop did not hold it)";
    case OFF_OVER_V: return "the output stayed above its set voltage (something feeding J2?)";
    case OFF_HOT: return "too hot at the output transistor (TH1), or TH1 reads open or shorted";
    case OFF_EXT_OC: return "the hardware over-current trip (0.62 A)";
    case OFF_EXT_HOT: return "the hardware over-temperature trip";
    case OFF_EXT: return "switched off outside the firmware: the OFF button, a reverse voltage on J2, or a reset";
    default: return "";
    }
}

static void slow_update(float vdda, bool on)
{
    meas.vbus = raw_to_v(fs[CH_VBUS], vdda) * K_VBUS;
    meas.v6 = raw_to_v(fs[CH_V6], vdda) * K_V6;
    meas.vout = vout_read(fs[CH_VOUT], vdda, &settings.cal);
    meas.isense_v = raw_to_v(fs[CH_ISENSE], vdda);
    meas.iload = iload_read(fs[CH_ISENSE], meas.vout, on, vdda, &settings.cal);
    meas.temp = ntc_temp_c(fs[CH_NTC]);
    meas.cc1 = raw_to_v(fs[CH_CC1], vdda);
    meas.cc2 = raw_to_v(fs[CH_CC2], vdda);
    meas.drive = raw_to_v(fs[CH_DRIVE], vdda);
    meas.vset_pin = raw_to_v(fs[CH_VSET_DAC], vdda);
    meas.iset_pin = raw_to_v(fs[CH_ISET_DAC], vdda);
    meas.port_ma = cc_offer_ma(meas.cc1, meas.cc2);
    int why;
    meas.i_eff = limit_now(settings.i_set, settings.v_set, meas.v6, meas.temp, meas.port_ma, &why);
    meas.lim_reason = why;
}

static void go_off(int new_mode, int reason)
{
    hw_latch_clear();
    hw_dac(0, 0);
    mode = new_mode;
    off_reason = reason;
    trip_at = tick;
}

void app_tick(void)
{
    tick++;
    for (int ch = 0; ch < N_CH; ch++) {
        float x = hw_adc[ch];
        if (!filt_ready) {
            fs[ch] = ff[ch] = x;
        } else {
            ff[ch] += (x - ff[ch]) * 0.5f;
            fs[ch] += (x - fs[ch]) * (1.0f / 32.0f);
        }
    }
    filt_ready = true;
    float vdda = vdda_from_vref(fs[CH_VREF], hw_vrefint_cal());
    if (!(vdda > 2.5f && vdda < 3.8f)) vdda = 3.3f;    /* a broken reading: the self-test reports it */
    meas.vdda = vdda;
    bool on = mode == M_ON;
    meas.vout_fast = vout_read(ff[CH_VOUT], vdda, &settings.cal);
    meas.iload_fast = iload_read(ff[CH_ISENSE], meas.vout_fast, on, vdda, &settings.cal);
    i_peak = i_peak * 0.99f;
    if (meas.iload_fast > i_peak) i_peak = meas.iload_fast;
    if (tick % 10 == 0) slow_update(vdda, on);

    bool en = hw_latch_on();
    en_low_ticks = en ? 0 : en_low_ticks + 1;
    en_high_ticks = en ? en_high_ticks + 1 : 0;

    switch (mode) {
    case M_STARTING:
        /* the limit goes in first (its filter is 1 ms), then the latch, then the voltage ramps up (10 ms) */
        hw_dac(0, dac_iset_code(meas.i_eff, settings.v_set, vdda, &settings.cal));
        if (tick - start_at == 5) {
            trip_reset(&trip);
            hw_latch_arm();
        } else if (tick - start_at >= 7) {
            if (en) {
                mode = M_ON;
                on_at = tick;
                off_reason = OFF_NONE;
            } else {
                go_off(M_OFF, OFF_EXT);       /* CLRn is held low: a trip still active, or the button held */
            }
        }
        break;
    case M_ON: {
        if (en_low_ticks >= 2) {
            /* the latch went off without the firmware: a hardware trip or the button. CLRn cannot be read, so
             * guess from what was happening just before. */
            if (i_peak > 0.55f) go_off(M_TRIPPED, OFF_EXT_OC);
            else if (meas.temp > T_HOT_FULL) go_off(M_TRIPPED, OFF_EXT_HOT);
            else go_off(M_OFF, OFF_EXT);
            break;
        }
        bool lim;
        int t = trip_tick(&trip, settings.v_set, meas.vout_fast, meas.iload_fast, meas.i_eff, meas.temp,
                          settings.trip_ms, hold_trip, &lim);
        meas.limiting = lim;
        if (t != TRIP_NONE) {
            go_off(M_TRIPPED, t);
            break;
        }
        hw_dac(dac_vset_code(settings.v_set, vdda, &settings.cal),
               dac_iset_code(meas.i_eff, settings.v_set, vdda, &settings.cal));
        hw_led_red(trip.last_limit_ms < 250u && (tick & 128u));     /* blinks about 4 times a second */
        break;
    }
    case M_TEST:
        hw_dac(test_v, test_i);
        hw_led_red(test_red);
        if (en && (isnan(meas.temp) || meas.temp >= T_TRIP_FW)) hw_latch_clear();
        break;
    case M_TRIPPED:
    case M_OFF:
    default:
        hw_dac(0, 0);
        meas.limiting = false;
        hw_led_red(mode == M_TRIPPED);
        if (en_high_ticks >= 2) hw_latch_clear();      /* nothing should set the latch while off */
        break;
    }
}

const char *sup_on(void)
{
    if (mode == M_TEST) return "the self-test is running";
    if (mode == M_ON) return 0;
    if (!(settings.v_set > 0.0f)) return "set a voltage first (set v 3.30)";
    if (!(settings.i_set >= I_MIN)) return "set a current limit first (set i 0.100)";
    if (isnan(meas.temp)) return "TH1 (the output transistor's temperature) reads open or shorted";
    if (meas.temp >= T_HOT_FULL) return "the output transistor is too hot: let it cool";
    if (!(meas.v6 > 5.5f && meas.v6 < 6.5f)) return "+6V is out of range (5.5 to 6.5 V)";
    __disable_irq();
    start_at = tick;
    mode = M_STARTING;
    __enable_irq();
    uint32_t t0 = hw_ms();
    while (mode == M_STARTING && hw_ms() - t0 < 50u) hw_wdg_kick();
    if (mode == M_ON) return 0;
    return "the latch would not set: CLRn is held low (the OFF button, a trip still active, or a reverse voltage)";
}

void sup_off(void)
{
    __disable_irq();
    go_off(M_OFF, OFF_NONE);
    __enable_irq();
}

void sup_set_v(float v) { settings.v_set = v; }
void sup_set_i(float i) { settings.i_set = i; }

void sup_test_begin(void)
{
    sup_off();
    test_v = test_i = 0;
    test_red = false;
    mode = M_TEST;
}

void sup_test_dac(uint16_t vcode, uint16_t icode)
{
    test_v = vcode;
    test_i = icode;
}

void sup_test_red(bool on_) { test_red = on_; }

void sup_test_end(void)
{
    __disable_irq();
    test_v = test_i = 0;
    test_red = false;
    go_off(M_OFF, OFF_NONE);
    __enable_irq();
}

float sup_vout_now(void) { return vout_read(hw_adc[CH_VOUT], meas.vdda, &settings.cal); }

float sup_raw(int ch) { return fs[ch]; }
uint32_t sup_on_to_trip_ms(void) { return trip_at - on_at; }
