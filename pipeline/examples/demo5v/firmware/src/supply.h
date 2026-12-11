/* demo5v firmware: the output. The 1 ms tick reads the ADC, works out the limit, writes the set points and runs the
 * timed trip; the main loop only asks for changes. */
#ifndef SUPPLY_H
#define SUPPLY_H

#include <stdbool.h>
#include <stdint.h>

#include "model.h"

enum { M_OFF = 0, M_ON, M_TRIPPED, M_TEST };

/* why the output last went off by itself */
enum { OFF_NONE = 0, OFF_LIMIT = TRIP_LIMIT, OFF_OVER_I = TRIP_OVER_I, OFF_OVER_V = TRIP_OVER_V, OFF_HOT = TRIP_HOT,
       OFF_EXT_OC, OFF_EXT_HOT, OFF_EXT };

typedef struct {
    /* readings, slow (about 30 ms) for display, fast (about 1 ms) for the trip */
    float vdda, vbus, v6, vout, iload, temp, cc1, cc2, drive, vset_pin, iset_pin, isense_v;
    float vout_fast, iload_fast;
    int port_ma;
    float i_eff;              /* the limit in force now */
    int lim_reason;           /* LIM_* */
    bool limiting;
} meas_t;

typedef struct {
    float v_set, i_set;       /* what the user asked for */
    uint32_t trip_ms;
    cal_t cal;
    bool cal_from_flash;
} settings_t;

extern volatile meas_t meas;
extern settings_t settings;

void sup_init(void);
int sup_mode(void);
int sup_off_reason(void);
const char *sup_off_text(int reason);

/* on: returns NULL, or why it refused */
const char *sup_on(void);
void sup_off(void);
void sup_set_v(float v);
void sup_set_i(float i);
void sup_hold_limit_trip(bool hold);     /* for calibration and the self-test's limit step only */
uint32_t sup_on_ms(void);                /* ms since the output went on */
uint32_t sup_trip_at_ms(void);           /* tick count when the last trip happened */

/* the self-test's own control: the latch and both set points by hand, with the output otherwise off */
void sup_test_begin(void);
void sup_test_dac(uint16_t vcode, uint16_t icode);
void sup_test_red(bool on);
void sup_test_end(void);

/* readings straight from the last ADC scan (no filter), and the slow filter's raw code of a channel */
float sup_vout_now(void);
float sup_raw(int ch);
uint32_t sup_on_to_trip_ms(void);        /* from the output going on to the last trip */

#endif
