/* demo5v firmware: the USB bench supply's console (SCOPE_demo5v.md, "Host interface").
 *
 *   set v 3.30    set i 0.100    on    off    read    selftest
 *
 * At reset both set points are 0 and the output is off; it goes on only by the 'on' command, and every off path
 * (the 'off' command, the OFF button, a trip, a reset) goes through the hardware latch. */
#include <stdbool.h>
#include <string.h>

#include "cal.h"
#include "console.h"
#include "hw.h"
#include "selftest.h"
#include "supply.h"
#include "tusb.h"
#include "version.h"

static volatile bool say_hello;

void tud_cdc_line_state_cb(uint8_t itf, bool dtr, bool rts)
{
    (void)itf;
    (void)rts;
    if (dtr) say_hello = true;
}

static const char *mode_text(int m)
{
    switch (m) {
    case M_ON: return "on";
    case M_TRIPPED: return "tripped";
    case M_TEST: return "test";
    default: return "off";
    }
}

static const char *lim_text(int r) { return r == LIM_PORT ? "port" : r == LIM_HEAT ? "heat" : "user"; }

static void cmd_help(void)
{
    con_puts("demo5v USB bench supply, firmware " FW_VERSION "\r\n"
             "  set v <volts>    output voltage, 0 to 5.00 (e.g. set v 3.30)\r\n"
             "  set i <amps>     current limit, 0.005 to 0.500 (e.g. set i 0.100, or set i 100m)\r\n"
             "  set t <ms>       trip time at the limit, 5 to 5000 ms (default 30)\r\n"
             "  on | off         switch the output (off also clears a trip)\r\n"
             "  read             volts, amps, set points, limit, temperature, rails\r\n"
             "  selftest         pass/fail per part (asks a few questions); 'selftest quick' asks none\r\n"
             "  cal v | cal i | cal show | cal clear   calibration with a multimeter\r\n"
             "  raw              ADC and DAC codes (bring-up)\r\n"
             "  reset            restart the chip (the output goes off)\r\n"
             "This board is a worked example, not a certified instrument: see DISCLAIMER.md.\r\n");
}

static void cmd_read(void)
{
    con_printf("state=%s v=%.3f i=%.4f vset=%.3f iset=%.3f ilim=%.3f lim=%s limiting=%d temp=%.1f vbus=%.2f "
               "v6=%.2f v3v3a=%.3f port=%u\n",
               mode_text(sup_mode()), meas.vout, meas.iload, settings.v_set, settings.i_set, meas.i_eff,
               lim_text(meas.lim_reason), meas.limiting ? 1 : 0, meas.temp, meas.vbus, meas.v6, meas.vdda,
               (unsigned)meas.port_ma);
    int r = sup_off_reason();
    if (sup_mode() != M_ON && r != OFF_NONE) con_printf("last off: %s\n", sup_off_text(r));
}

static void cmd_raw(void)
{
    static const char *const names[N_CH] = {"cc1", "cc2", "vbus", "v6", "vset_dac", "iset_dac", "vout", "isense",
                                            "ntc", "drive", "vref"};
    for (int ch = 0; ch < N_CH; ch++) con_printf("%s=%u ", names[ch], (unsigned)(sup_raw(ch) + 0.5f));
    con_printf("\nvrefint_cal=%u latch=%d mode=%s\n", hw_vrefint_cal(), hw_latch_on() ? 1 : 0,
               mode_text(sup_mode()));
}

static void cmd_set(char *what, char *val)
{
    float x;
    if (!what || !val || !parse_f(val, &x)) {
        con_puts("set v <volts> | set i <amps> | set t <ms>\r\n");
        return;
    }
    if (!strcmp(what, "v")) {
        if (x < 0.0f || x > V_MAX) { con_puts("out of range: 0 to 5.00 V\r\n"); return; }
        sup_set_v(x);
        con_printf("vset=%.3f\n", x);
    } else if (!strcmp(what, "i")) {
        if (x < I_MIN || x > I_MAX) { con_puts("out of range: 0.005 to 0.500 A\r\n"); return; }
        sup_set_i(x);
        con_printf("iset=%.3f\n", x);
    } else if (!strcmp(what, "t")) {
        if (x < 5.0f || x > 5000.0f) { con_puts("out of range: 5 to 5000 ms\r\n"); return; }
        settings.trip_ms = (uint32_t)(x + 0.5f);
        con_printf("trip=%u ms\n", (unsigned)settings.trip_ms);
    } else {
        con_puts("set v <volts> | set i <amps> | set t <ms>\r\n");
    }
}

static void run(char *line)
{
    for (char *p = line; *p; p++)
        if (*p >= 'A' && *p <= 'Z') *p = (char)(*p - 'A' + 'a');
    char *argv[4] = {0};
    int argc = 0;
    for (char *p = line; *p && argc < 4;) {
        while (*p == ' ' || *p == '\t') *p++ = 0;
        if (!*p) break;
        argv[argc++] = p;
        while (*p && *p != ' ' && *p != '\t') p++;
    }
    if (!argc) return;
    const char *c = argv[0];
    if (!strcmp(c, "help") || !strcmp(c, "?")) cmd_help();
    else if (!strcmp(c, "read") || !strcmp(c, "r")) cmd_read();
    else if (!strcmp(c, "set")) cmd_set(argv[1], argv[2]);
    else if (!strcmp(c, "on")) {
        const char *err = sup_on();
        if (err) con_printf("on refused: %s\n", err);
        else {
            con_puts("on\r\n");
            if (meas.lim_reason != LIM_USER)
                con_printf("note: limit %.3f A (%s)\n", meas.i_eff,
                           meas.lim_reason == LIM_PORT ? "the USB port offers default power only"
                                                       : "the output transistor's heat at this voltage");
        }
    } else if (!strcmp(c, "off")) {
        sup_off();
        con_puts("off\r\n");
    } else if (!strcmp(c, "selftest")) selftest(argc > 1 && !strcmp(argv[1], "quick"));
    else if (!strcmp(c, "cal")) cal_cmd(argc > 1 ? argv[1] : "");
    else if (!strcmp(c, "raw")) cmd_raw();
    else if (!strcmp(c, "ver") || !strcmp(c, "version")) con_puts("demo5v firmware " FW_VERSION "\r\n");
    else if (!strcmp(c, "reset")) {
        con_puts("resetting\r\n");
        uint32_t t0 = hw_ms();
        while (hw_ms() - t0 < 50u) background();
        hw_reset();
    } else con_printf("unknown command '%s' (help lists them)\n", c);
}

int main(void)
{
    hw_init();
    sup_init();
    cal_load();
    tusb_rhport_init_t dev = {.role = TUSB_ROLE_DEVICE, .speed = TUSB_SPEED_AUTO};
    tusb_init(0, &dev);
    for (;;) {
        background();
        if (say_hello) {
            say_hello = false;
            con_puts("\r\ndemo5v USB bench supply, firmware " FW_VERSION ". Type help.\r\n");
        }
        char *line;
        if (con_line(&line)) {
            static char cmd[96];
            strncpy(cmd, line, sizeof cmd - 1);
            con_line_done();          /* free the input first: long commands read their own answers */
            run(cmd);
            con_puts("> ");
        }
    }
}
