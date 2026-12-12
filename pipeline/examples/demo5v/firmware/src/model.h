/* demo5v firmware: the board's arithmetic, with no register access, so it builds and is tested on a PC too
 * (pc_tests/test_model.c). Every constant names the part it comes from in scripts/design.py. */
#ifndef MODEL_H
#define MODEL_H

#include <stdbool.h>
#include <stdint.h>

/* ---- ADC channels, in the order the ADC scans them (ascending channel number) ---- */
enum {
    CH_CC1 = 0,    /* PA0  CC1 through R 10k (no divider) */
    CH_CC2,        /* PA1  CC2 through R 10k */
    CH_VBUS,       /* PA2  VBUS_F x 0.5 (10k / 10k) */
    CH_V6,         /* PA3  +6V x 0.3125 (22k / 10k) */
    CH_VSET_DAC,   /* PA4  the voltage set point's own pin (DAC 1 out), read back */
    CH_ISET_DAC,   /* PA5  the current set point's own pin (DAC 2 out), read back */
    CH_VOUT,       /* PA6  OUT x 47/147 (100k / 47k) */
    CH_ISENSE,     /* PA7  INA180A1: 2.0 V per amp through the 0.1 ohm sense resistor */
    CH_NTC,        /* PB0  TH1 10k B3950 with a 10k pull-up to +3V3A (ratiometric) */
    CH_DRIVE,      /* PB1  DRIVE through 100k (no divider) */
    CH_VREF,       /* internal reference (channel 17): gives VDDA */
    N_CH
};

#define ADC_FULL 4095.0f

/* ---- board constants (scripts/design.py) ---- */
#define K_VBUS      2.0f                    /* r_vbus1 10k, r_vbus2 10k */
#define K_V6        3.2f                    /* r_vr1 22k, r_vr2 10k */
#define K_VOUT      (147.0f / 47.0f)        /* r_vo1 100k, r_vo2 47k */
#define ISENSE_V_PER_A 2.0f                 /* r_sense 0.1 ohm x INA180A1 gain 20 */
#define R_FB1       15000.0f                /* OUT to FB */
#define R_FB2       10000.0f                /* FB to GND */
#define R_FB_BIAS   1.0e6f                  /* +3V3A to FB: about 20 mV, so 0 really is off */
#define I_SINK_A    0.010f                  /* Q3 standing load (2.2k/1k bias, 33 ohm): about 9 to 11 mA */
#define G_STANDING  (1.0f / 10000.0f + 1.0f / 25000.0f + 1.0f / 147000.0f)  /* bleed, FB divider, read-back (A/V) */
#define V_D5        0.30f                   /* D5 (SS14) drop at a few hundred mA, inside the loop */

/* ---- limits (SCOPE_demo5v.md, board.py) ---- */
#define V_MAX       5.0f
#define I_MIN       0.005f
#define I_MAX       0.500f
#define I_PORT_LOW  0.300f    /* a port that offers only default USB power: the board then draws about 0.45 A */
#define P_Q1_MAX    1.5f      /* Q1 steady power ceiling (gate P item: by measured temperature, 1.5 W at most) */
#define P_Q1_HOT    0.5f      /* ... falling to this at T_HOT_FULL */
#define T_DERATE    60.0f     /* deg C: start lowering the Q1 power */
#define T_HOT_FULL  80.0f
#define T_TRIP_FW   82.0f     /* firmware trip; the hardware trip (U9B) is about 88 C */

/* the test resistor on J2 for the self-test's load steps and 'cal i' (10 ohm is best) */
#define R_LOAD_MIN  2.0f
#define R_LOAD_MAX  40.0f     /* 5 V must still push past a 0.100 A limit (5 V / 40 ohm = 0.125 A) */
#define R_LOAD_W    0.5f      /* the most the steps put into it */
#define TRIP_MS_DEFAULT 30u   /* over the limit this long: off (scope bench test: trip into a short under 50 ms) */

/* ---- conversions ---- */
float vdda_from_vref(float raw_vref, uint16_t vrefint_cal);
static inline float raw_to_v(float raw, float vdda) { return raw / ADC_FULL * vdda; }
float ntc_temp_c(float raw);                     /* NaN when the reading is open or shorted */
float standing_a(float vout);                    /* current the board itself draws from OUT */

/* USB-C: what the source offers, from the CC pins (Rd 5.1k). 0 = no source seen, else 500, 1500 or 3000 (mA). */
int cc_offer_ma(float v_cc1, float v_cc2);

/* ---- calibration: true = k * model + o, for each of four paths ---- */
typedef struct {
    float vset_k, vset_o;   /* output voltage made, against the voltage asked of the model */
    float vrb_k, vrb_o;     /* output voltage, against the model's read-back */
    float irb_k, irb_o;     /* load current, against the model's read-back */
    float ilim_k, ilim_o;   /* current limit made, against the limit asked of the model */
} cal_t;

void cal_defaults(cal_t *c);
bool cal_sane(const cal_t *c);       /* each gain 0.9 to 1.1, each offset small */

/* Set points: DAC codes (0 to 4095) for a wanted output voltage and a wanted load current limit. */
uint16_t dac_vset_code(float vout, float vdda, const cal_t *c);
uint16_t dac_iset_code(float i_limit, float vout_target, float vdda, const cal_t *c);
float vset_pin_for_out(float vout, float vdda);   /* the model only: FB = VSET */

/* Read-back, calibrated */
float vout_read(float raw_vout, float vdda, const cal_t *c);
float iload_read(float raw_isense, float vout, bool output_on, float vdda, const cal_t *c);

/* ---- the current the output may give now, and why ---- */
enum { LIM_USER = 0, LIM_PORT, LIM_HEAT };
float limit_now(float user_i, float vout_target, float v6, float temp_c, int port_ma, int *reason);

/* ---- the firmware's timed trip: called once per millisecond while the output is on ---- */
typedef struct {
    float v_exp;            /* where the output should be, following the set point's 10 ms filter */
    uint32_t limiting_ms;   /* how long the output has been held at the limit */
    uint32_t over_i_ms;     /* how long the current has been well over the limit (a failed loop) */
    uint32_t over_v_ms;     /* how long the output has been well over its set point */
    uint32_t last_limit_ms; /* ms since the output was last at the limit (for the blinking light) */
    float i_ref;            /* the limit the over-current check uses: follows a lowered limit down over ~10 ms */
} trip_t;

enum { TRIP_NONE = 0, TRIP_LIMIT, TRIP_OVER_I, TRIP_OVER_V, TRIP_HOT };
void trip_reset(trip_t *t);
/* Returns TRIP_* when the output must go off now. *limiting says whether the limit is in control. */
int trip_tick(trip_t *t, float target, float vout, float iload, float i_limit, float temp_c,
              uint32_t trip_ms, bool hold_limit_trip, bool *limiting);

/* ---- text ---- */
/* Writes v with 'dec' decimals into buf (no printf float support needed). Returns buf. */
char *fmt_f(char *buf, float v, int dec);
/* Parses a decimal number ("3.30", "0.1", "-0.5", "100m" = 0.100). Returns false if it is not one. */
bool parse_f(const char *s, float *out);

/* the output voltage that drives about i_want through r_load, kept to 4.5 V and to R_LOAD_W in the resistor */
float load_volts(float i_want, float r_load);

uint32_t crc32_update(uint32_t crc, const void *data, uint32_t len);

#endif
