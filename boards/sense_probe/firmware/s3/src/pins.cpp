// S3 pin tests from the netlist (gen_pins.h): idle levels set by the board's pull resistors, then a short test that
// drives each safe net and watches every other net it can read.
#include "bringup.h"

static bool observer(const pin_row_t &r) { return (r.drive || r.idle >= 0) && !r.soft; }

static void set_watch(const pin_row_t &r) {
    // read with the board's own pull, helped by the matching internal one; nets with no pull get the internal pull-up
    pinMode(r.pin, r.idle == 0 ? INPUT_PULLDOWN : INPUT_PULLUP);
}

static int read_stable(int pin) {
    int h = 0;
    for (int i = 0; i < 5; i++) {
        h += digitalRead(pin);
        delayMicroseconds(200);
    }
    return h >= 3;
}

void tests_s3_pins() {
    // idle: plain inputs, so only the board's resistors set the level
    String bad, soft;
    int n = 0;
    for (size_t i = 0; i < PIN_ROW_COUNT; i++) {
        const pin_row_t &r = PIN_ROWS[i];
        if (r.idle < 0) continue;
        pinMode(r.pin, INPUT);
        delay(2);
        int v = read_stable(r.pin);
        n++;
        if (v != r.idle) {
            String &dst = r.soft ? soft : bad;
            dst += String(dst.length() ? ", " : "") + r.net + (v ? " high" : " low");
        }
    }
    if (bad.length())
        result(T_S3_PINS_IDLE, R_FAIL, "wrong idle level (pull resistor missing, short or wrong part): %s", bad.c_str());
    else if (soft.length())
        result(T_S3_PINS_IDLE, R_CHECK, "%d nets ok; held low by a part (an interrupt pending?): %s", n, soft.c_str());
    else
        result(T_S3_PINS_IDLE, R_PASS, "%d pulled nets at their netlist level", n);

    // short test: each drivable net low then high; any watched net that follows it is shorted to it
    String shorts;
    int drivers = 0, watched = 0;
    for (size_t i = 0; i < PIN_ROW_COUNT; i++)
        if (observer(PIN_ROWS[i])) {
            set_watch(PIN_ROWS[i]);
            watched++;
        }
    delay(5);
    int base[PIN_ROW_COUNT];
    for (size_t i = 0; i < PIN_ROW_COUNT; i++) base[i] = observer(PIN_ROWS[i]) ? read_stable(PIN_ROWS[i].pin) : -1;
    for (size_t d = 0; d < PIN_ROW_COUNT; d++) {
        const pin_row_t &dr = PIN_ROWS[d];
        if (!dr.drive) continue;
        drivers++;
        for (int level = 0; level <= 1; level++) {
            pinMode(dr.pin, OUTPUT);
            digitalWrite(dr.pin, level);
            delayMicroseconds(500);
            for (size_t o = 0; o < PIN_ROW_COUNT; o++) {
                if (o == d || base[o] < 0 || base[o] == level) continue;
                if (read_stable(PIN_ROWS[o].pin) == level)
                    shorts += String(shorts.length() ? ", " : "") + dr.net + "-" + PIN_ROWS[o].net;
            }
        }
        set_watch(dr);
        delay(1);
    }
    for (size_t i = 0; i < PIN_ROW_COUNT; i++)
        if (observer(PIN_ROWS[i])) pinMode(PIN_ROWS[i].pin, INPUT);
    if (shorts.length())
        result(T_S3_PINS_SHORT, R_FAIL, "shorted nets: %s", shorts.c_str());
    else
        result(T_S3_PINS_SHORT, R_PASS, "%d nets driven, %d watched: no shorts", drivers, watched);
}
