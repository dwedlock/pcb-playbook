// cs_probe RP2350 bring-up image. The S3 runs the bring-up (../s3) and sends this chip one-line commands on the link
// (UART1: GPIO24 TX, GPIO25 RX, 115200). Commands:
//   HELLO                        -> HELLO cs_probe_rp <version> lost <n>   (n: times the lost-S3 rule turned outputs off)
//   PING                         -> PONG                 (the S3's keep-alive while it waits for the person)
//   SAFE                         -> OK                   (every output to its off state, as at start-up)
//   PINS IN | PINS READ | PINS OUT <m>  link wires SCK=bit0, MISO=bit1, IRQ=bit2 -> PINS <m> / OK
//   GET <net>                    -> GET <net> <0|1>      (any pin by its net name in gen_pins.h)
//   ADC <ch>                     -> ADC <ch> <mV>        (GPIO40+ch, 3.3 V full scale)
//   DIR <m> | IOW <m> | IOR      -> OK / IOR <io> <la>   (probe channels: IO0-7 = bits, LA8 = bit 0 of la)
//   BEEP <ms>                    -> OK                   (returns at once; the buzzer stops by itself)
//   PT <0|1>                     -> OK, or ERR refused   (pass-through switch; never on above 5.5 V on USB-C IN)
//   TAP <0|1>                    -> OK                   (power for the CC tap U12, so the FUSB302B sees the CC lines)
//   PENLED <0|1>                 -> OK                   (pen LED, ring 1 of the pen jack)
//   OHMS <m>                     -> OK                   (ohms relays: bit 0 the source relay, bit 1 the sense relay)
//   J3WAIT <ms>                  -> OK, then J3 <seen> <mV>   (LINK_IRQ high the moment USB-C IN passes 4 V;
//                                                             seen 2: already above 4 V at the start)
//   SDO                          -> SDO <0|1>            (scope ADC data line read with the pull-up on)
//   LEP <ms>                     -> LEP <good> <discard> <bad> <zero>   (Lepton VoSPI packets read for ms)
//   METER                        -> METER <socket uV> <shunt uV> <VBIAS uV>   (the meter's volts socket and mA shunt)
//   MOHM                         -> MOHM <ratio ppm> <shunt uV>   (ohms: closes both ohms relays if they are open, then
//                                   reads the socket four-wire against Rref; ratio = R / (Rref + RON). OHMS 0 ends it)
//   BAUD <115200|921600>         -> OK at the old speed, then the link runs at the new one; back to 115200 by itself
//                                   after 2 s without a command
//   LEPF <ms>                    -> LEPF <w> <h> <bytes>, then that many raw bytes (one Lepton picture, 16 bits per
//                                   pixel, high byte first: 80x60, or 160x120 from a Lepton 3), or ERR lepton ...
//   SPI <n>                      -> OK, then the link is an SPI slave for one transfer of n bytes, then the UART again
//   SPIR                         -> SPIR <received> <errors> <first bad byte or -1>
//   TEST <id>                    -> RESULT <id> PASS|FAIL|CHECK|SKIP <detail> ... END (and CAL <key> <value> lines)
// Every output starts in its off state: the pass-through switch, both ohms relays, the buzzer, the CC tap and the pen
// LED driven low, the probe translators B to A (inputs). The target supply is the S3's now (DAC channel C and the
// expander), so this chip has no set point to hold. RP2350-E9 (A2 and earlier, review finding 12): a pin that was
// driven high and is then released can stay near 2.2 V against a 100 kOhm pull-down, so every off here drives the pin
// low and leaves it driven. The S3's watchdog U60 resets its expanders but not this chip, so this chip keeps its own
// rule for a lost S3: with any of its outputs on and no command for 5 s, every output goes off as at start-up. A
// hardware watchdog (8 s) restarts the chip, outputs off, if its loop ever stops.
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hardware/adc.h"
#include "hardware/clocks.h"
#include "hardware/flash.h"
#include "hardware/gpio.h"
#include "hardware/pio.h"
#include "hardware/pwm.h"
#include "hardware/spi.h"
#include "hardware/structs/powman.h"
#include "hardware/sync.h"
#include "hardware/uart.h"
#include "hardware/watchdog.h"
#include "pico/stdlib.h"
#include "gen_pins.h"
#include "gen_refs.h"
#include "lepspi.pio.h"

#define VERSION "revA-7"

// ------------------------------------------------------------------------------------------------ results
static const char *g_test;
static char g_detail[400];

static void result(const char *status, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(g_detail, sizeof g_detail, fmt, ap);
    va_end(ap);
    printf("RESULT %s %s %s\n", g_test, status, g_detail);
}

static bool in_list(int pin, const int *list, int n) {
    for (int i = 0; i < n; i++)
        if (list[i] == pin) return true;
    return false;
}

#define ADD(buf, ...) snprintf((buf) + strlen(buf), sizeof(buf) - strlen(buf), __VA_ARGS__)

// ------------------------------------------------------------------------------------------------ start-up
static const int OUT_OFF[] = {PIN_PT_EN, PIN_PD_TAP_EN, PIN_OHM_EN, PIN_OHM_SNS_EN, PIN_BUZZER, PIN_PEN_LED, PIN_DIR0,
                              PIN_DIR1, PIN_DIR2, PIN_DIR3, PIN_DIR4, PIN_DIR5, PIN_DIR6, PIN_DIR7};
static const int ANALOG[] = {PIN_RFDET_OUT, PIN_VIO_MON, PIN_PT_VBUS_MON, PIN_PEN_AUX};   // ADC0, 2, 3, 4
static const int LINK_UART[] = {PIN_LINK_MOSI, PIN_LINK_CS_N};

static uint8_t g_dir, g_iow;

static void pins_init(void) {
    g_dir = g_iow = 0;
    for (int p = 0; p < 48; p++) {
        if (in_list(p, LINK_UART, 2)) continue;
        gpio_init(p);                           // SIO input, isolation cleared
        gpio_disable_pulls(p);
    }
    // the two ohms relays' LEDs take about 9.5 mA each through 220R: 12 mA drive before either pin first goes high
    // (at the default 4 mA a relay could get 4.6 mA, under Toshiba's 5 mA)
    gpio_set_drive_strength(PIN_OHM_EN, GPIO_DRIVE_STRENGTH_12MA);
    gpio_set_drive_strength(PIN_OHM_SNS_EN, GPIO_DRIVE_STRENGTH_12MA);
    gpio_set_drive_strength(PIN_PEN_LED, GPIO_DRIVE_STRENGTH_12MA);   // the pen's LED through its 100R
    for (size_t i = 0; i < count_of(OUT_OFF); i++) {
        gpio_put(OUT_OFF[i], 0);
        gpio_set_dir(OUT_OFF[i], GPIO_OUT);
    }
    for (size_t i = 0; i < count_of(ANALOG); i++) adc_gpio_init(ANALOG[i]);
    gpio_put(PIN_MADC_CS_N, 1);
    gpio_set_dir(PIN_MADC_CS_N, GPIO_OUT);
    gpio_put(PIN_MADC_SCK, 0);
    gpio_set_dir(PIN_MADC_SCK, GPIO_OUT);
    gpio_put(PIN_MADC_DIN, 0);
    gpio_set_dir(PIN_MADC_DIN, GPIO_OUT);
    gpio_put(PIN_SADC_CS_N, 1);
    gpio_set_dir(PIN_SADC_CS_N, GPIO_OUT);
    gpio_put(PIN_SADC_SCK, 1);
    gpio_set_dir(PIN_SADC_SCK, GPIO_OUT);
}

static void vreg_off(void) {
    // The core runs from the external 1.1 V regulator. Datasheet 6.3.7: the on-chip regulator starts anyway; shut it
    // down (high-Z).
    hw_set_bits(&powman_hw->vreg_ctrl, POWMAN_PASSWORD_BITS | POWMAN_VREG_CTRL_UNLOCK_BITS);
    while (powman_hw->vreg & POWMAN_VREG_UPDATE_IN_PROGRESS_BITS) tight_loop_contents();
    hw_write_masked(&powman_hw->vreg, POWMAN_PASSWORD_BITS | POWMAN_VREG_HIZ_BITS,
                    POWMAN_PASSWORD_BITS | POWMAN_VREG_HIZ_BITS);
    while (powman_hw->vreg & POWMAN_VREG_UPDATE_IN_PROGRESS_BITS) tight_loop_contents();
}

static int read_stable(int pin) {
    int h = 0;
    for (int i = 0; i < 5; i++) {
        h += gpio_get(pin);
        busy_wait_us_32(200);
    }
    return h >= 3;
}

static int pin_of(const char *net) {
    for (size_t i = 0; i < PIN_ROW_COUNT; i++)
        if (!strcmp(PIN_ROWS[i].net, net)) return PIN_ROWS[i].pin;
    return -1;
}

// ------------------------------------------------------------------------------------------------ ADC, PWM, buzzer
static int adc_mv(int ch) {
    adc_select_input(ch);
    uint32_t sum = 0;
    for (int i = 0; i < 32; i++) sum += adc_read();
    return (int)(sum * 3300 / 32 / 4095);
}

static float die_temp_c(void) {
    adc_set_temp_sensor_enabled(true);
    adc_select_input(ADC_TEMPERATURE_CHANNEL_NUM);
    uint32_t sum = 0;
    for (int i = 0; i < 32; i++) sum += adc_read();
    adc_set_temp_sensor_enabled(false);
    float v = sum / 32.0f * 3.3f / 4095;
    return 27.0f - (v - 0.706f) / 0.001721f;
}

static alarm_id_t g_beep_alarm;

static void beep_stop(void) {
    gpio_put(PIN_BUZZER, 0);
    gpio_set_dir(PIN_BUZZER, GPIO_OUT);
    gpio_set_function(PIN_BUZZER, GPIO_FUNC_SIO);   // driven low again, never released (E9)
    pwm_set_enabled(pwm_gpio_to_slice_num(PIN_BUZZER), false);
}

static int64_t beep_done(alarm_id_t id, void *user) {
    beep_stop();
    g_beep_alarm = 0;
    return 0;
}

static void beep(int ms) {
    if (g_beep_alarm) cancel_alarm(g_beep_alarm);
    g_beep_alarm = 0;
    uint slice = pwm_gpio_to_slice_num(PIN_BUZZER);
    uint32_t wrap = clock_get_hz(clk_sys) / 4000 - 1;   // 4 kHz, the buzzer's resonance
    pwm_set_clkdiv(slice, 1.0f);
    pwm_set_wrap(slice, wrap);
    pwm_set_gpio_level(PIN_BUZZER, wrap / 2);
    pwm_set_enabled(slice, true);
    gpio_set_function(PIN_BUZZER, GPIO_FUNC_PWM);
    g_beep_alarm = add_alarm_in_ms(ms, beep_done, NULL, true);
}

// ------------------------------------------------------------------------------------------------ probe channels
static int io_pin(int n) { return PIN_IO0_A + n; }
static int dir_pin(int n) { return PIN_DIR0 + n; }

static void probe_dir(uint8_t m) {
    // 74LVC1T45: DIR high = A to B (the RP2350 drives the probe pin), low = B to A (it reads). Never let both drive.
    for (int n = 0; n < 8; n++) {
        bool out = m >> n & 1;
        if (!out) {
            gpio_set_dir(io_pin(n), GPIO_IN);
            gpio_put(dir_pin(n), 0);
        } else {
            gpio_put(dir_pin(n), 1);
            gpio_put(io_pin(n), g_iow >> n & 1);
            gpio_set_dir(io_pin(n), GPIO_OUT);
        }
    }
    g_dir = m;
}

static void probe_write(uint8_t m) {
    g_iow = m;
    for (int n = 0; n < 8; n++)
        if (g_dir >> n & 1) gpio_put(io_pin(n), m >> n & 1);
}

static void probe_read(int *io, int *la) {
    uint64_t all = gpio_get_all64();
    *io = (int)(all & 0xFF);
    *la = (int)(all >> 8 & 0xFF);
}

// A counter on IO0-7 for a logic analyser clipped on the probe header (PAT <counts per second> <ms>): IO0 toggles at
// half the rate, IO1 at a quarter, ... IO7 at 1/256. A two-instruction PIO loop makes it, so the timing does not
// depend on this code. While it runs the edges on LA8-15 are counted (jumpers IOn to LA n+8 make that a check of the
// inputs at speed; a sampling loop, so it undercounts above about 1 MHz). All eight direction pins go to "drive" for
// the run and back to "read" after it, whatever they were.
static const uint16_t PAT_INSTR[] = {0xa001, 0x0040};   // mov pins, x ; jmp x-- 0
static const pio_program_t PAT_PROG = {.instructions = PAT_INSTR, .length = 2, .origin = -1};

static void pattern(int rate, int ms) {
    PIO pio;
    uint sm, off;
    if (!pio_claim_free_sm_and_add_program_for_gpio_range(&PAT_PROG, &pio, &sm, &off, PIN_IO0_A, 8, true)) {
        printf("ERR no PIO for the pattern\n");
        return;
    }
    probe_write(0);
    probe_dir(0xFF);
    pio_sm_config c = pio_get_default_sm_config();
    sm_config_set_wrap(&c, off, off + 1);
    sm_config_set_out_pins(&c, PIN_IO0_A, 8);
    sm_config_set_clkdiv(&c, (float)clock_get_hz(clk_sys) / (2.0f * (float)rate));   // two instructions a count
    for (int n = 0; n < 8; n++) pio_gpio_init(pio, io_pin(n));
    pio_sm_set_consecutive_pindirs(pio, sm, PIN_IO0_A, 8, true);
    pio_sm_init(pio, sm, off, &c);
    uint32_t edges[8] = {0};
    uint32_t last = (uint32_t)(gpio_get_all64() >> 8) & 0xFF, samples = 0;
    pio_sm_set_enabled(pio, sm, true);
    absolute_time_t end = make_timeout_time_ms(ms);
    while (!time_reached(end)) {
        for (int k = 0; k < 256; k++) {
            uint32_t now = (uint32_t)(gpio_get_all64() >> 8) & 0xFF, ch = now ^ last;
            last = now;
            samples++;
            while (ch) {
                int b = __builtin_ctz(ch);
                edges[b]++;
                ch &= ch - 1;
            }
        }
        watchdog_update();
    }
    pio_sm_set_enabled(pio, sm, false);
    for (int n = 0; n < 8; n++) {               // back to plain pins, low, then every channel to "read"
        gpio_put(io_pin(n), 0);
        gpio_set_function(io_pin(n), GPIO_FUNC_SIO);
    }
    probe_write(0);
    probe_dir(0);
    pio_remove_program_and_unclaim_sm(&PAT_PROG, pio, sm, off);
    printf("PAT %d %d %lu", rate, ms, (unsigned long)samples);
    for (int n = 0; n < 8; n++) printf(" %lu", (unsigned long)edges[n]);
    printf("\n");
}

static bool g_irq_held;                         // J3WAIT left LINK_IRQ high: released at g_irq_release
static absolute_time_t g_irq_release;

static void safe(void) {
    if (g_beep_alarm) cancel_alarm(g_beep_alarm);
    g_beep_alarm = 0;
    pwm_set_enabled(pwm_gpio_to_slice_num(PIN_BUZZER), false);
    pins_init();                                // also releases the link wires (LINK_IRQ to its pull-down)
    g_irq_held = false;
}

// ohms relays: bit 0 the source relay (GPIO39, U_OHM_SW), bit 1 the sense relay (GPIO46, U_OHM_SNS_SW). Low ohms
// read with both on, volts and scope mode with both off.
static void ohms_relays(int m) {
    gpio_put(PIN_OHM_EN, m & 1);
    gpio_put(PIN_OHM_SNS_EN, m >> 1 & 1);
}

// any output this chip owns that is on (the lost-S3 rule)
static bool outputs_on(void) {
    for (size_t i = 0; i < count_of(OUT_OFF); i++)
        if (gpio_is_dir_out(OUT_OFF[i]) && gpio_get_out_level(OUT_OFF[i])) return true;
    return g_beep_alarm != 0;
}

// ------------------------------------------------------------------------------------------------ link wires
static const int LINK_W[3] = {PIN_LINK_SCK, PIN_LINK_MISO, PIN_LINK_IRQ};

static void link_in(void) {
    for (int i = 0; i < 3; i++) {
        gpio_set_dir(LINK_W[i], GPIO_IN);
        gpio_pull_down(LINK_W[i]);
    }
}

static int link_read(void) {
    int m = 0;
    for (int i = 0; i < 3; i++) m |= gpio_get(LINK_W[i]) << i;
    return m;
}

static void link_out(int m) {
    for (int i = 0; i < 3; i++) {
        gpio_disable_pulls(LINK_W[i]);
        gpio_put(LINK_W[i], m >> i & 1);
        gpio_set_dir(LINK_W[i], GPIO_OUT);
    }
}

// The link as an SPI slave (review finding 18): SPI1 on GPIO24 RX, GPIO25 CSn, GPIO26 SCK, GPIO27 TX, mode 3. The
// PL022 needs chip-select high between bytes when CPHA is 0; with CPHA 1 one chip-select covers the whole transfer.
// The S3 sends n bytes (k * 37 + 11) under one chip-select and reads (k * 53 + 7) ^ 0xA5 back; then both sides go back
// to the UART and the S3 asks SPIR for what arrived here.
static int g_spi_rx = -1, g_spi_err = 0, g_spi_first = -1;

static uint8_t s3_pat(int k) { return (uint8_t)(k * 37 + 11); }
static uint8_t rp_pat(int k) { return (uint8_t)((k * 53 + 7) ^ 0xA5); }

static void link_spi(int n) {
    printf("OK\n");
    stdio_flush();
    uart_tx_wait_blocking(uart1);
    gpio_set_function(PIN_LINK_MOSI, GPIO_FUNC_SIO);   // let go of the UART TX line at once: the S3 drives it as MOSI
    gpio_set_dir(PIN_LINK_MOSI, GPIO_IN);
    sleep_ms(30);                                      // the S3 closes its UART and sets up its SPI pins meanwhile
    spi_init(spi1, 1000000);
    spi_set_format(spi1, 8, SPI_CPOL_1, SPI_CPHA_1, SPI_MSB_FIRST);
    spi_set_slave(spi1, true);
    gpio_pull_up(PIN_LINK_SCK);                        // mode 3 idles high
    gpio_set_function(PIN_LINK_MOSI, GPIO_FUNC_SPI);
    gpio_set_function(PIN_LINK_CS_N, GPIO_FUNC_SPI);
    gpio_set_function(PIN_LINK_SCK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_LINK_MISO, GPIO_FUNC_SPI);
    spi_hw_t *hw = spi_get_hw(spi1);
    int tx = 0, rx = 0;
    g_spi_err = 0;
    g_spi_first = -1;
    while (tx < n && spi_is_writable(spi1)) hw->dr = rp_pat(tx++);   // the FIFO holds 8
    absolute_time_t until = make_timeout_time_ms(3000);
    while (rx < n && !time_reached(until)) {
        if (tx < n && spi_is_writable(spi1)) hw->dr = rp_pat(tx++);
        if (spi_is_readable(spi1)) {
            uint8_t b = (uint8_t)hw->dr;
            if (b != s3_pat(rx)) {
                if (g_spi_first < 0) g_spi_first = rx;
                g_spi_err++;
            }
            rx++;
        }
    }
    g_spi_rx = rx;
    until = make_timeout_time_ms(500);
    while (!gpio_get(PIN_LINK_CS_N) && !time_reached(until)) tight_loop_contents();
    sleep_ms(20);                                      // the S3 lets go of its SPI pins first
    spi_deinit(spi1);
    gpio_disable_pulls(PIN_LINK_SCK);
    gpio_set_function(PIN_LINK_SCK, GPIO_FUNC_SIO);
    gpio_set_dir(PIN_LINK_SCK, GPIO_IN);
    gpio_set_function(PIN_LINK_MISO, GPIO_FUNC_SIO);
    gpio_set_dir(PIN_LINK_MISO, GPIO_IN);
    gpio_set_function(PIN_LINK_MOSI, GPIO_FUNC_UART);
    gpio_set_function(PIN_LINK_CS_N, GPIO_FUNC_UART);
    sleep_ms(2);
    while (uart_is_readable(uart1)) (void)uart_getc(uart1);   // whatever the UART caught while its pins were SPI
}

// ------------------------------------------------------------------------------------------------ ADS1220 (meter)
// Bit-banged SPI mode 1 (CPOL 0, CPHA 1): the ADC shifts DOUT on SCLK rising edges and samples DIN on falling edges.
// Internal oscillator (CLK tied to GND), 20 SPS single-shot: 204850 clocks of 4.096 MHz = 50 ms per conversion.
static void madc_delay(void) { busy_wait_us_32(2); }

static uint8_t madc_xfer(uint8_t out) {
    uint8_t in = 0;
    for (int i = 7; i >= 0; i--) {
        gpio_put(PIN_MADC_DIN, out >> i & 1);
        gpio_put(PIN_MADC_SCK, 1);
        madc_delay();
        gpio_put(PIN_MADC_SCK, 0);
        in = (uint8_t)(in << 1 | gpio_get(PIN_MADC_DOUT));
        madc_delay();
    }
    return in;
}

static void madc_cmd(const uint8_t *tx, uint8_t *rx, int n) {
    gpio_put(PIN_MADC_CS_N, 0);
    madc_delay();
    for (int i = 0; i < n; i++) {
        uint8_t r = madc_xfer(tx ? tx[i] : 0);
        if (rx) rx[i] = r;
    }
    madc_delay();
    gpio_put(PIN_MADC_CS_N, 1);
    madc_delay();
}

static void madc_reset(void) {
    uint8_t c = 0x06;                           // RESET
    madc_cmd(&c, NULL, 1);
    sleep_ms(1);                                // at least 50 us + 32 clocks
}

static void madc_wreg(const uint8_t r[4]) {
    uint8_t tx[5] = {0x43, r[0], r[1], r[2], r[3]};    // WREG from register 0, 4 bytes
    madc_cmd(tx, NULL, 5);
}

static void madc_rreg(uint8_t r[4]) {
    uint8_t tx[5] = {0x23, 0, 0, 0, 0}, rx[5];  // RREG from register 0, 4 bytes
    madc_cmd(tx, rx, 5);
    memcpy(r, rx + 1, 4);
}

static int32_t madc_convert(uint8_t r0, uint8_t r1, uint8_t r2) {
    uint8_t regs[4] = {r0, r1, r2, 0x00};
    madc_wreg(regs);
    uint8_t c = 0x08;                           // START/SYNC: one conversion
    madc_cmd(&c, NULL, 1);
    sleep_ms(65);
    uint8_t tx[4] = {0x10, 0, 0, 0}, rx[4];     // RDATA
    madc_cmd(tx, rx, 4);
    int32_t v = (int32_t)rx[1] << 16 | (int32_t)rx[2] << 8 | rx[3];
    if (v & 0x800000) v -= 0x1000000;
    return v;
}

#define FS 8388608.0f                           // 2^23
// Register 0: MUX in bits 7-4, gain in 3-1, PGA bypass in bit 0. 0x20 AIN0-AIN3 (the volts tap against VBIAS, PGA on),
// 0x91 AIN1-AVSS (the mA shunt), 0xA1 AIN2-AVSS (ohms sense), 0xB1 AIN3-AVSS (VBIAS), 0xD1 (AVDD-AVSS)/4, 0xE0 shorted.
static float madc_volts(uint8_t mux_gain, float vref) { return madc_convert(mux_gain, 0x00, 0x00) / FS * vref; }

static float madc_avdd(void) { return madc_convert(0xD1, 0x00, 0x00) / FS * 2.048f * 4; }   // (AVDD - AVSS) / 4

static float madc_temp(void) {
    int32_t v = madc_convert(0x00, 0x02, 0x00) >> 10;   // TS = 1: 14-bit left-justified, 0.03125 C
    return v * 0.03125f;
}

static void test_meter_adc(void) {
    uint8_t r[4];
    madc_reset();
    madc_rreg(r);
    bool reset_ok = !r[0] && !r[1] && !r[2] && !r[3];
    const uint8_t pat[4] = {0x81, 0x04, 0x10, 0x00};
    madc_wreg(pat);
    uint8_t back[4];
    madc_rreg(back);
    bool wr_ok = !memcmp(pat, back, 4);
    madc_reset();
    if (!reset_ok || !wr_ok) {
        result("FAIL", "registers after reset %02X %02X %02X %02X (expected 00), wrote 81 04 10 00 read %02X %02X %02X %02X: "
               "MADC_SCK/DIN/DOUT/CS_N, " REF_U_MADC "'s supplies", r[0], r[1], r[2], r[3], back[0], back[1], back[2],
               back[3]);
        return;
    }
    float avdd = madc_avdd();
    float vbias = madc_volts(0xB1, 2.048f);     // AIN3 (VBIAS through its 1k) to AVSS, PGA bypassed
    float off_uv = madc_volts(0xE0, 2.048f) * 1e6f;     // inputs shorted to mid-supply
    float t = madc_temp();
    char bad[200] = "";
    if (avdd < 2.94f || avdd > 3.06f) ADD(bad, "AVDD %.3f V (" REF_U_AVDD " 3.0 V); ", avdd);
    if (vbias < avdd / 2 * 0.98f || vbias > avdd / 2 * 1.02f)
        ADD(bad, "VBIAS %.3f V (AVDD/2: " REF_R_VB_T " / " REF_R_VB_B ", " REF_U_MTR_OA " A); ", vbias);
    if (off_uv < -100 || off_uv > 100) ADD(bad, "offset %.0f uV; ", off_uv);
    if (t < 10 || t > 50) ADD(bad, "temperature %.1f C; ", t);
    if (bad[0]) result("FAIL", "%s(registers ok)", bad);
    else result("PASS", "registers ok, AVDD %.3f V, VBIAS %.4f V, offset %.0f uV, %.1f C", avdd, vbias, off_uv, t);
}

static void test_meter_zero(void) {
    madc_reset();
    float v = madc_volts(0x20, 2.048f) * 1000;  // AIN0 (divider tap) - AIN3 (VBIAS): the volts range, leads open
    float i = madc_volts(0x91, 2.048f) * 1000;  // AIN1 (25 mohm shunt) to AVSS: the amps range
    if (v < -3 || v > 3 || i < -1 || i > 1)
        result("FAIL", "open leads read tap %.2f mV, shunt %.3f mV (want under 3 mV and 1 mV): leads plugged in? Divider "
               REF_R_DIV_T1 " / " REF_R_DIV_T2 " / " REF_R_DIV_B ", clamp " REF_D_TAP_CLAMP ", shunt " REF_R_SHUNT
               ", fuse " REF_F_MA ", " REF_D_SHUNT_P " / " REF_D_SHUNT_N, v, i);
    else
        result("PASS", "open leads: tap %.2f mV, shunt %.3f mV", v, i);
}

static float tap_mv(void) { return madc_volts(0x20, 2.048f) * 1000; }   // AIN0 (buffered tap) - AIN3 (VBIAS)

// Open leads. The source relay alone lifts the socket to about OHM_SRC through Rref; the sense relay alone lifts it
// too, through Rref and the 100k hold resistor (110k into the divider's 9.64M). Either way AIN2 reads the socket's
// level (through the hold resistor, or through the sense relay itself), and the 9.4M / 240k divider shows 240/9640 of
// its rise above VBIAS at the tap. Each relay off returns the tap; a relay that does not close leaves it where it was.
static void test_ohms(void) {
    madc_reset();
    float avdd = madc_avdd();
    float vbias = madc_volts(0xB1, 2.048f);
    float before = tap_mv();
    ohms_relays(1);                             // the source relay; the photo-MOS relays close in a few ms
    sleep_ms(30);
    float on_src = tap_mv();
    float sns_src = madc_convert(0xA1, 0x00, 0xC0) / FS * avdd;   // AIN2 (OHM_SNS) to AVSS, AVDD as the reference
    ohms_relays(0);
    sleep_ms(30);
    float mid = tap_mv();
    ohms_relays(2);                             // the sense relay alone
    sleep_ms(30);
    float on_sns = tap_mv();
    float sns_sns = madc_convert(0xA1, 0x00, 0xC0) / FS * avdd;
    ohms_relays(0);
    sleep_ms(30);
    float after = tap_mv();
    float want_src = (sns_src - vbias) * 1000 * 240.0f / 9640.0f;
    float want_sns = (sns_sns - vbias) * 1000 * 240.0f / 9640.0f;
    char bad[400] = "";
    if (before < -10 || before > 10)
        ADD(bad, "tap %.2f mV with both relays off (a relay stuck closed, or leads plugged in); ", before);
    if (sns_src < 2.5f || sns_src > avdd - 0.01f)
        ADD(bad, "OHM_SNS %.3f V with the source relay on (AVDD less a Schottky drop: " REF_D_OHM_SRC ", " REF_R_REF1
            " / " REF_R_REF2 ", " REF_R_OHM_SNS_HOLD "); ", sns_src);
    if (on_src - before < want_src * 0.75f || on_src - before > want_src * 1.25f)
        ADD(bad, "source relay on moved the tap %.2f mV, want %.1f (" REF_U_OHM_SW ", " REF_R_OHM_LED ", OHM_EN); ",
            on_src - before, want_src);
    if (mid - before < -1.5f || mid - before > 1.5f)
        ADD(bad, "source relay off left the tap %.2f mV away (" REF_U_OHM_SW " stuck closed); ", mid - before);
    if (on_sns - mid < want_sns * 0.75f || on_sns - mid > want_sns * 1.25f)
        ADD(bad, "sense relay on moved the tap %.2f mV, want %.1f (" REF_U_OHM_SNS_SW ", " REF_R_OHM_SNS_LED
            ", OHM_SNS_EN, " REF_R_OHM_SNS_HOLD "); ", on_sns - mid, want_sns);
    if (after - before < -1.5f || after - before > 1.5f)
        ADD(bad, "sense relay off left the tap %.2f mV away (" REF_U_OHM_SNS_SW " stuck closed); ", after - before);
    if (bad[0]) result("FAIL", "%s", bad);
    else result("PASS", "source %.3f V; source relay lifts the tap %.2f mV (expected %.1f), sense relay %.2f mV "
                "(expected %.1f), each off returns (%.2f mV)", sns_src, on_src - before, want_src, on_sns - mid,
                want_sns, after - before);
}

// ------------------------------------------------------------------------------------------------ ADS7042 (scope)
// SDO: a 0 on CS falling, a 0 and D11..D0 on the next SCLK falling edges (datasheet figure 34); read before each falling
// edge, so in a 16-clock frame D11 lands in bit 13: (raw >> 2) & 0xFFF. The first frame after power-up calibrates
// the offset (needs 16 clocks) and returns 0. SCLK 16 kHz to 16 MHz, 45-55 % duty: timed with interrupts off.
static uint16_t sadc_frame(void) {
    uint32_t irq = save_and_disable_interrupts();
    gpio_put(PIN_SADC_CS_N, 0);
    busy_wait_us_32(1);
    uint16_t raw = 0;
    for (int i = 0; i < 16; i++) {
        raw = (uint16_t)(raw << 1 | gpio_get(PIN_SADC_SDO));
        gpio_put(PIN_SADC_SCK, 0);
        busy_wait_us_32(1);
        gpio_put(PIN_SADC_SCK, 1);
        busy_wait_us_32(1);
    }
    gpio_put(PIN_SADC_CS_N, 1);
    restore_interrupts(irq);
    busy_wait_us_32(2);                         // tACQ 200 ns
    return raw;
}

typedef struct { float mean; int lo, hi, stray; } sadc_stats_t;

static sadc_stats_t sadc_stats(int n) {
    sadc_stats_t s = {0, 4095, 0, 0};
    uint32_t sum = 0;
    for (int i = 0; i < n; i++) {
        uint16_t raw = sadc_frame();
        if (raw & 0xC003) s.stray++;            // the two leading and two trailing bits are always 0
        int c = raw >> 2 & 0xFFF;
        sum += c;
        if (c < s.lo) s.lo = c;
        if (c > s.hi) s.hi = c;
    }
    s.mean = sum / (float)n;
    return s;
}

static void test_scope_adc(void) {
    int n = 256;
    sadc_stats_t s = sadc_stats(n);
    float mv = s.mean * 3000 / 4096;
    if (s.stray)
        result("FAIL", "%d of %d frames have bits outside the 12-bit field (SADC_SCK/SDO timing or wiring)", s.stray, n);
    else if (s.mean < 2048 - 150 || s.mean > 2048 + 150)
        result("FAIL", "mean code %.0f (%.0f mV): want about 2048, VBIAS through the buffer " REF_U_MTR_OA " B (SCOPE_BUF, "
               REF_R_SADC_IN ")", s.mean, mv);
    else if (s.hi - s.lo > 40)
        result("CHECK", "mean %.0f but %d codes peak to peak (noisy: " REF_C_SADC_IN ", " REF_U_MTR_OA " B)", s.mean,
               s.hi - s.lo);
    else
        result("PASS", "mean code %.1f (%.0f mV, VBIAS through " REF_U_MTR_OA " B), %d codes p-p", s.mean, mv,
               s.hi - s.lo);
}

// Review findings 11 and 13, with V/OHM shorted to COM (the S3 asks for that first): the volts zero, the scope ADC's
// noise with its input at a fixed level, the ohms zero read four-wire and the source relay's on-resistance. Each goes
// out as a CAL line, which the S3 keeps in this board's NVS as its zero.
static void test_meter_short(void) {
    madc_reset();
    float avdd = madc_avdd();
    float vbias = madc_volts(0xB1, 2.048f);              // AIN3 to AVSS
    float tap = madc_volts(0x20, 2.048f);                // AIN0 - AIN3
    float want = -vbias * 240.0f / 9640.0f;               // the tap with the socket at 0 V
    float off_sock = (tap - want) * 9640.0f / 240.0f;     // the offset referred to the socket
    float t = madc_temp();
    if (off_sock < -0.5f || off_sock > 0.5f) {
        result("FAIL", "the volts range reads %.2f V with V/OHM shorted to COM (tap %.2f mV, want %.2f): is the short "
               "in place? Divider " REF_R_DIV_T1 " / " REF_R_DIV_T2 " / " REF_R_DIV_B, off_sock, tap * 1000,
               want * 1000);
        return;
    }
    // the scope ADC sees the tap through the buffer: (VBIAS + want) of AVDD
    sadc_stats_t s = sadc_stats(512);
    float s_want = (vbias + want) / avdd * 4096;
    // ohms: the short read four-wire, both relays on: R / (Rref + RON) of full scale (REFP0 = OHM_SRC, REFN0 = AIN2 =
    // the socket through the sense relay). Then the source relay alone, the sense line back on OHM_REFN through its
    // 100k: (R + RON) / Rref. The two give the source relay's on-resistance, 17 ohm typical and 35 at most at 25 C
    // (about +0.5 %/K), a check of both relays; the four-wire reading is the leads' zero
    ohms_relays(3);
    sleep_ms(30);
    float x4 = madc_convert(0xA1, 0x00, 0x40) / FS;
    ohms_relays(1);
    sleep_ms(30);
    float x2 = madc_convert(0xA1, 0x00, 0x40) / FS;
    ohms_relays(0);
    float ron = 9980.0f * (x2 - x4) / (1 + x4);
    float r4 = x4 * (9980.0f + ron);
    char bad[260] = "";
    bool keep = true;
    if (off_sock < -0.1f || off_sock > 0.1f)
        ADD(bad, "volts zero %+.0f mV at the socket, above the 30-50 mV the ADC's input current explains; ", off_sock * 1000);
    if (s.stray || s.mean < s_want - 40 || s.mean > s_want + 40)
        ADD(bad, "scope mean %.1f, want %.1f (%d stray frames); ", s.mean, s_want, s.stray);
    if (s.hi - s.lo > 40) ADD(bad, "scope noise %d codes p-p; ", s.hi - s.lo);
    if (ron < 10 || ron > 45) {
        ADD(bad, "source relay %.2f ohm from the two readings (" REF_U_OHM_SW ": 17 typical, 35 maximum; near 0: the sense "
            "relay " REF_U_OHM_SNS_SW " did not close; very high: the source relay did not, or no short); ", ron);
        keep = false;
    } else if (r4 < -0.2f || r4 > 1.0f) {
        ADD(bad, "the short reads %.3f ohm four-wire (want under 1: the short itself, its leads and their sockets); ", r4);
    }
    if (keep) {
        printf("CAL mtr_v_off_uv %d\n", (int)(off_sock * 1e6f));
        printf("CAL ohm_zero_mohm %d\n", (int)(r4 * 1000));
        printf("CAL ohm_ron_mohm %d\n", (int)(ron * 1000));
        printf("CAL scope_zero_x10 %d\n", (int)(s.mean * 10));
        printf("CAL zero_temp_c10 %d\n", (int)(t * 10));
    }
    const char *st = !keep ? "FAIL" : bad[0] ? "CHECK" : "PASS";
    result(st, "%svolts zero %+.1f mV at the socket; scope %.1f codes (want %.1f), %d p-p; the short %.3f ohm four-wire, "
           "source relay %.2f ohm; %.1f C%s", bad, off_sock * 1000, s.mean, s_want, s.hi - s.lo, r4, ron, t,
           keep ? "; stored as this board's zero" : "");
}

// ------------------------------------------------------------------------------------------------ Lepton VoSPI
// The Lepton's SPI shares the scope ADC's lines: U30 buffers SADC_SCK to the Lepton's clock and the Lepton's MISO back
// onto SADC_SDO while LEP_CS_N (the S3's expander 0x21) is low; the ADS7042 keeps its SDO off with its CS high. Mode 3:
// the Lepton changes MISO after SCK falls, the host reads before the next fall. A packet is 164 bytes: ID, CRC, 160 of
// payload; an ID of xFxx is a discard packet. The CRC is CCITT-16 (0x1021, start 0) over the whole packet with the
// ID's top four bits and the CRC field taken as 0.
static uint16_t crc16_ccitt(const uint8_t *p, int n) {
    uint16_t c = 0;
    for (int i = 0; i < n; i++) {
        c ^= (uint16_t)(p[i] << 8);
        for (int b = 0; b < 8; b++) c = (c & 0x8000) ? (uint16_t)(c << 1 ^ 0x1021) : (uint16_t)(c << 1);
    }
    return c;
}

static uint8_t lep_byte(void) {
    uint8_t v = 0;
    for (int i = 0; i < 8; i++) {
        gpio_put(PIN_SADC_SCK, 0);
        busy_wait_at_least_cycles(12);
        gpio_put(PIN_SADC_SCK, 1);
        busy_wait_at_least_cycles(12);
        v = (uint8_t)(v << 1 | gpio_get(PIN_SADC_SDO));
    }
    return v;
}

static void lepton_read(int ms, int *good, int *discard, int *bad, int *zero) {
    uint8_t pkt[164];
    *good = *discard = *bad = *zero = 0;
    gpio_put(PIN_SADC_CS_N, 1);
    gpio_put(PIN_SADC_SCK, 1);
    sleep_ms(200);                              // clock idle over 185 ms: the Lepton starts a fresh frame
    absolute_time_t until = make_timeout_time_ms(ms);
    while (!time_reached(until)) {
        uint32_t irq = save_and_disable_interrupts();
        for (int i = 0; i < 164; i++) pkt[i] = lep_byte();
        restore_interrupts(irq);
        bool all0 = true;
        for (int i = 0; i < 164 && all0; i++) all0 = pkt[i] == 0;
        if (all0) {
            (*zero)++;
            continue;
        }
        uint16_t id = (uint16_t)(pkt[0] << 8 | pkt[1]);
        if ((id & 0x0F00) == 0x0F00) {
            (*discard)++;
            continue;
        }
        uint16_t crc = (uint16_t)(pkt[2] << 8 | pkt[3]);
        pkt[0] &= 0x0F;
        pkt[2] = pkt[3] = 0;
        if (crc16_ccitt(pkt, 164) == crc) (*good)++;
        else (*bad)++;
    }
    gpio_put(PIN_SADC_SCK, 1);
}

// ------------------------------------------------------------------------------------------------ chip and pins
static void test_rp_chip(void) {
    uint32_t xosc = frequency_count_khz(CLOCKS_FC0_SRC_VALUE_XOSC_CLKSRC);
    uint32_t sys = frequency_count_khz(CLOCKS_FC0_SRC_VALUE_CLK_SYS);
    float t = die_temp_c();
    uint8_t tx[4] = {0x9F, 0, 0, 0}, rx[4] = {0};    // JEDEC ID
    uint32_t irq = save_and_disable_interrupts();
    flash_do_cmd(tx, rx, 4);
    restore_interrupts(irq);
    int rev = rp2350_chip_version();            // SYSINFO CHIP_ID revision: 2 = A2
    char bad[200] = "";
    if (xosc < 11950 || xosc > 12050) ADD(bad, "crystal %lu kHz (" REF_Y_RP "); ", (unsigned long)xosc);
    if (sys < 149000 || sys > 151000) ADD(bad, "clk_sys %lu kHz; ", (unsigned long)sys);
    if (rx[1] != 0xEF || rx[2] != 0x40 || rx[3] != 0x18)
        ADD(bad, "flash JEDEC %02X %02X %02X (" REF_U_RP_FLASH " W25Q128JV: EF 40 18); ", rx[1], rx[2], rx[3]);
    if (t < 0 || t > 70) ADD(bad, "die %.0f C; ", t);
    const char *e9 = rev <= 2 ? "erratum E9 applies, so every off drives its pin low (finding 12)"
                              : "a later stepping: check the datasheet's errata list for E9";
    if (bad[0]) result("FAIL", "%schip revision %d (A%d)", bad, rev, rev);
    else result("PASS", "chip revision %d (A%d): %s; crystal %lu kHz, clk_sys %lu kHz, flash EF 40 18, die %.0f C, core "
                "1.1 V from " REF_U_1V1 " (VREG off)", rev, rev, e9, (unsigned long)xosc, (unsigned long)sys, t);
}

static bool observer(const pin_row_t *r) { return (r->drive || r->idle >= 0) && !r->soft; }

static void watch(const pin_row_t *r) {
    // pins with a pull-down on the board get no internal pull (RP2350-E9: an internal pull-down can hold a pad at
    // about 2 V once driven high); the rest get the internal pull-up
    gpio_set_dir(r->pin, GPIO_IN);
    if (r->idle == 0) gpio_disable_pulls(r->pin);
    else gpio_pull_up(r->pin);
}

static void test_pins_idle(void) {
    char bad[200] = "", soft[100] = "";
    int n = 0;
    for (size_t i = 0; i < PIN_ROW_COUNT; i++) {
        const pin_row_t *r = &PIN_ROWS[i];
        if (r->idle < 0) continue;
        if (in_list(r->pin, OUT_OFF, count_of(OUT_OFF))) gpio_set_dir(r->pin, GPIO_IN);   // released from low to its pull
        gpio_disable_pulls(r->pin);
        sleep_ms(2);
        int v = read_stable(r->pin);
        n++;
        if (v != r->idle) {
            char *d = r->soft ? soft : bad;
            size_t sz = r->soft ? sizeof soft : sizeof bad;
            snprintf(d + strlen(d), sz - strlen(d), "%s%s %s", d[0] ? ", " : "", r->net, v ? "high" : "low");
        }
        if (in_list(r->pin, OUT_OFF, count_of(OUT_OFF))) {
            gpio_put(r->pin, 0);
            gpio_set_dir(r->pin, GPIO_OUT);
        }
    }
    if (bad[0]) result("FAIL", "wrong idle level (pull resistor missing, short or wrong part): %s", bad);
    else if (soft[0]) result("CHECK", "%d nets ok; held low by a part (a fault flagged?): %s", n, soft);
    else result("PASS", "%d pulled nets at their netlist level", n);
}

static void test_pins_short(void) {
    char shorts[220] = "";
    int drivers = 0, watched = 0;
    int base[PIN_ROW_COUNT];
    for (size_t i = 0; i < PIN_ROW_COUNT; i++)
        if (observer(&PIN_ROWS[i])) {
            watch(&PIN_ROWS[i]);
            watched++;
        }
    sleep_ms(5);
    for (size_t i = 0; i < PIN_ROW_COUNT; i++) base[i] = observer(&PIN_ROWS[i]) ? read_stable(PIN_ROWS[i].pin) : -1;
    for (size_t d = 0; d < PIN_ROW_COUNT; d++) {
        const pin_row_t *dr = &PIN_ROWS[d];
        if (!dr->drive) continue;
        drivers++;
        for (int level = 0; level <= 1; level++) {
            gpio_put(dr->pin, level);
            gpio_set_dir(dr->pin, GPIO_OUT);
            busy_wait_us_32(500);
            for (size_t o = 0; o < PIN_ROW_COUNT; o++) {
                if (o == d || base[o] < 0 || base[o] == level) continue;
                if (read_stable(PIN_ROWS[o].pin) == level)
                    snprintf(shorts + strlen(shorts), sizeof shorts - strlen(shorts), "%s%s-%s", shorts[0] ? ", " : "",
                             dr->net, PIN_ROWS[o].net);
            }
        }
        gpio_put(dr->pin, 0);                   // end low before releasing (RP2350-E9)
        busy_wait_us_32(50);
        watch(dr);
        sleep_ms(1);
    }
    for (size_t i = 0; i < PIN_ROW_COUNT; i++)
        if (observer(&PIN_ROWS[i])) gpio_disable_pulls(PIN_ROWS[i].pin);
    pins_init();
    if (shorts[0]) result("FAIL", "shorted nets: %s", shorts);
    else result("PASS", "%d nets driven, %d watched: no shorts", drivers, watched);
}

static void test_out_fault(void) {
    int v = gpio_get(PIN_OUT_FAULT_N);
    if (v) result("PASS", "OUT_FAULT_N high, " REF_R_OUT_FAULT " pull-up present: no fault from the CC protector "
                  REF_U_PD_PROT " (wired straight); the switch cells " REF_U_PT_EF ", " REF_U_BN_EF " and " REF_U_BN_BAT
                  " report only while switched on (through " REF_Q_PT_FLT ", " REF_Q_BN_FLT ", " REF_Q_BN_BAT_FLT
                  "), which the pass-through and bench steps check");
    else result("FAIL", "OUT_FAULT_N low with every switch off: " REF_U_PD_PROT " flags a fault, one of " REF_Q_PT_FLT
                ", " REF_Q_BN_FLT ", " REF_Q_BN_BAT_FLT " conducts with its switch off, or " REF_R_OUT_FAULT " is missing");
}

// The pen jack, empty: its tip (the pen's button) has a 10k pull-up on the jack side and 1k to GPIO29; ring 2 (aux)
// has 10k to GPIO44 (ADC4) and 1M to GND.
static void test_pen_idle(void) {
    gpio_set_dir(PIN_PEN_BTN, GPIO_IN);
    gpio_disable_pulls(PIN_PEN_BTN);
    sleep_ms(2);
    int btn = read_stable(PIN_PEN_BTN);
    int aux = adc_mv(4);
    if (!btn)
        result("FAIL", "pen button line low with the jack empty (" REF_R_PEN_BTN_PU " / " REF_R_PEN_BTN ", clamp "
               REF_D_PEN_BTN_J ", or a pen plugged in)");
    else if (aux > 150)
        result("FAIL", "pen aux input reads %d mV with the jack empty (want near 0: " REF_R_PEN_AUX " / " REF_R_PEN_AUX_PD
               ", clamp " REF_D_PEN_AUX_J ")", aux);
    else
        result("PASS", "button line high (" REF_R_PEN_BTN_PU " through " REF_R_PEN_BTN "), aux %d mV (" REF_R_PEN_AUX_PD
               " pull-down)", aux);
}

// ------------------------------------------------------------------------------------------------ USB-C IN plug-in
// J3WAIT <ms> (C2, the cut-off check at a plug-in): LINK_IRQ driven low, OK, then the J3 monitor (x 16) polled until
// it passes 4 V. LINK_IRQ goes high at that moment, and the S3 times it against PT_VIN's VBUSOK on the FUSB302B: on a
// healthy board PT_VIN follows J3 by 8 to 46 ms. Then "J3 <seen> <mV>"; LINK_IRQ stays high 2 s, then is released to
// its pull-down (R28). Already above 4 V at the first reading: "J3 2 <mV>" at once and no edge (nothing to time).
static int j3_mv(void) {
    uint32_t sum = 0;
    for (int i = 0; i < 8; i++) sum += adc_read();
    return (int)(sum * 3300 / 8 / 4095) * 16;
}

static void j3_wait(int ms) {
    gpio_disable_pulls(PIN_LINK_IRQ);
    gpio_put(PIN_LINK_IRQ, 0);
    gpio_set_dir(PIN_LINK_IRQ, GPIO_OUT);
    adc_select_input(3);
    int mv = j3_mv(), seen = 0;
    printf("OK\n");
    if (mv > 4000) {
        printf("J3 2 %d\n", mv);
        gpio_set_dir(PIN_LINK_IRQ, GPIO_IN);   // released low: R28 holds it there
        return;
    }
    stdio_flush();
    absolute_time_t until = make_timeout_time_ms(ms);
    while (!time_reached(until)) {
        watchdog_update();
        mv = j3_mv();
        if (mv > 4000) {
            gpio_put(PIN_LINK_IRQ, 1);
            seen = 1;
            break;
        }
    }
    printf("J3 %d %d\n", seen, mv);
    if (seen) {
        g_irq_held = true;
        g_irq_release = make_timeout_time_ms(2000);
    } else {
        gpio_set_dir(PIN_LINK_IRQ, GPIO_IN);
    }
}

// ------------------------------------------------------------------------------------------------ commands
// ------------------------------------------------------------------------------------------------ app: meter, pictures
// METER: the volts socket (tap x 9640/240 above VBIAS, as test_meter_short) and the mA shunt. VBIAS is read again every
// 10 s. Two conversions: about 130 ms.
static void meter_read(void) {
    static float vbias = 0;
    static absolute_time_t vb_next;
    static bool started;
    if (!started) {
        madc_reset();
        started = true;
        vb_next = get_absolute_time();
    }
    if (time_reached(vb_next)) {
        vbias = madc_volts(0xB1, 2.048f);
        vb_next = make_timeout_time_ms(10000);
    }
    float tap = madc_volts(0x20, 2.048f);
    float sh = madc_volts(0x91, 2.048f);
    printf("METER %ld %ld %ld\n", (long)((tap * 9640.0f / 240.0f + vbias) * 1e6f), (long)(sh * 1e6f), (long)(vbias * 1e6f));
}

// SWATCH <ms>: the scope ADC (about 25,000 readings a second) watching the meter socket for <ms>, for a switch-on
// seen through the meter leads when there is no scope. The first 200 readings are the level before; then the highest
// and lowest levels that two readings in a row reached. Answer, in mV at the socket relative to the level before:
// SWATCH <rise> <dip> <ms of the highest> <readings>. One code is about 32 mV (AVDD / 4096 x 9640 / 240).
static void scope_watch(int ms) {
    madc_reset();
    float avdd = madc_avdd();
    if (avdd < 2.5f || avdd > 3.6f) avdd = 3.3f;
    sadc_frame();
    uint32_t sum = 0;
    for (int i = 0; i < 200; i++) sum += sadc_frame() >> 2 & 0xFFF;
    int base = (int)(sum / 200), hi = base, lo = base, prev = base, n = 0, hi_ms = 0;
    absolute_time_t t0 = get_absolute_time(), end = make_timeout_time_ms(ms);
    while (!time_reached(end)) {
        int c = sadc_frame() >> 2 & 0xFFF;
        int both_hi = c < prev ? c : prev, both_lo = c > prev ? c : prev;
        if (both_hi > hi) {
            hi = both_hi;
            hi_ms = (int)(absolute_time_diff_us(t0, get_absolute_time()) / 1000);
        }
        if (both_lo < lo) lo = both_lo;
        prev = c;
        n++;
    }
    float mv = avdd / 4096.0f * 9640.0f / 240.0f * 1000.0f;
    printf("SWATCH %d %d %d %d\n", (int)((hi - base) * mv), (int)((lo - base) * mv), hi_ms, n);
}

// MOHM: the ohms range as test_meter_short reads it (both relays on, REFP0 = OHM_SRC, REFN0 = the socket through the
// sense relay). The relays stay on between readings; OHMS 0, SAFE or the lost-S3 rule opens them.
static void meter_ohms(void) {
    if (!gpio_get_out_level(PIN_OHM_EN) || !gpio_get_out_level(PIN_OHM_SNS_EN)) {
        ohms_relays(3);
        sleep_ms(30);
    }
    float x = madc_convert(0xA1, 0x00, 0x40) / FS;
    float sh = madc_volts(0x91, 2.048f);
    printf("MOHM %ld %ld\n", (long)(x * 1e6f), (long)(sh * 1e6f));
}

// LEPF: one whole picture. The packets are read by a PIO state machine at about 12 MHz (a Lepton 3 sends a 60-packet
// segment every 9.4 ms; bit-banging is too slow to keep up). The S3 holds LEP_CS_N low while this runs and lifts it
// for 200 ms to resynchronise after an error. A Lepton 3 marks each segment 1-4 in packet 20 (bits 14-12 of the ID); a
// Lepton 2 leaves them 0, so 16 whole segments in a row marked 0 mean a Lepton 2 (one segment is its picture).
static uint16_t g_crc_tab[256];
static uint8_t g_lep_buf[160 * 120 * 2];
static PIO g_lep_pio;
static uint g_lep_sm, g_lep_off;
static int g_lep_ready;                         // 0 not set up, 1 ready, -1 no free state machine
static int g_lep_kind;                          // 0 unknown, 2 Lepton 2 (80x60), 3 Lepton 3 (160x120)

static uint16_t crc16_fast(const uint8_t *p, int n) {
    uint16_t c = 0;
    for (int i = 0; i < n; i++) c = (uint16_t)(c << 8) ^ g_crc_tab[(c >> 8) ^ p[i]];
    return c;
}

static bool lep_setup(void) {
    if (g_lep_ready) return g_lep_ready > 0;
    for (int i = 0; i < 256; i++) {
        uint8_t b = (uint8_t)i;
        g_crc_tab[i] = crc16_ccitt(&b, 1);
    }
    g_lep_ready = -1;
    if (!pio_claim_free_sm_and_add_program_for_gpio_range(&lepspi_program, &g_lep_pio, &g_lep_sm, &g_lep_off,
                                                          PIN_SADC_SCK, 2, true))
        return false;
    pio_sm_config c = lepspi_program_get_default_config(g_lep_off);
    sm_config_set_sideset_pins(&c, PIN_SADC_SCK);
    sm_config_set_in_pins(&c, PIN_SADC_SDO);
    sm_config_set_in_shift(&c, false, true, 8);             // shift left, autopush each byte
    sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_NONE);
    sm_config_set_clkdiv(&c, (float)clock_get_hz(clk_sys) / (5.0f * 12.0e6f));
    pio_sm_init(g_lep_pio, g_lep_sm, g_lep_off, &c);
    g_lep_ready = 1;
    return true;
}

static void lep_pins(bool on) {
    if (on) {
        pio_sm_restart(g_lep_pio, g_lep_sm);
        pio_sm_clear_fifos(g_lep_pio, g_lep_sm);
        pio_sm_exec(g_lep_pio, g_lep_sm, pio_encode_jmp(g_lep_off));
        pio_sm_exec(g_lep_pio, g_lep_sm, pio_encode_nop() | pio_encode_sideset(1, 1));   // the clock high first
        pio_sm_set_consecutive_pindirs(g_lep_pio, g_lep_sm, PIN_SADC_SCK, 1, true);
        gpio_set_function(PIN_SADC_SCK, pio_get_funcsel(g_lep_pio));
        pio_sm_exec(g_lep_pio, g_lep_sm, pio_encode_jmp(g_lep_off));
        pio_sm_set_enabled(g_lep_pio, g_lep_sm, true);
    } else {
        pio_sm_set_enabled(g_lep_pio, g_lep_sm, false);
        gpio_put(PIN_SADC_SCK, 1);
        gpio_set_dir(PIN_SADC_SCK, GPIO_OUT);
        gpio_set_function(PIN_SADC_SCK, GPIO_FUNC_SIO);
    }
}

static bool lep_packet(uint8_t *pkt) {          // false: the state machine did not deliver (never seen; a guard)
    pio_sm_put(g_lep_pio, g_lep_sm, 164 * 8 - 1);
    absolute_time_t until = make_timeout_time_ms(5);
    for (int i = 0; i < 164;) {
        if (!pio_sm_is_rx_fifo_empty(g_lep_pio, g_lep_sm)) pkt[i++] = (uint8_t)pio_sm_get(g_lep_pio, g_lep_sm);
        else if (time_reached(until)) return false;
    }
    return true;
}

static void lepton_frame(int ms) {
    if (!lep_setup()) {
        printf("ERR lepton no free PIO state machine\n");
        return;
    }
    static uint8_t seg[60 * 160];
    uint8_t pkt[164];
    static int zero_segs;                       // kept between calls: 16 segments take longer than one call
    int good = 0, discard = 0, bad = 0, next = 0, segno = 0, want = 1, w = 0, h = 0;
    gpio_put(PIN_SADC_CS_N, 1);
    lep_pins(true);
    absolute_time_t until = make_timeout_time_ms(ms);
    while (!w && !time_reached(until)) {
        if (!lep_packet(pkt)) break;
        if ((pkt[0] & 0x0F) == 0x0F) {
            discard++;
            next = 0;
            continue;
        }
        uint16_t crc = (uint16_t)(pkt[2] << 8 | pkt[3]);
        uint8_t id0 = pkt[0];
        int line = pkt[1];
        pkt[0] &= 0x0F;
        pkt[2] = pkt[3] = 0;
        if (pkt[0] || line >= 60 || crc16_fast(pkt, 164) != crc) {
            bad++;
            next = 0;
            want = 1;
            continue;
        }
        good++;
        if (line != next) {                     // lost our place: wait for the next segment's first packet
            next = 0;
            if (line != 0) continue;
        }
        if (line == 20) segno = id0 >> 4 & 7;
        memcpy(seg + line * 160, pkt + 4, 160);
        next = line + 1;
        if (next < 60) continue;
        next = 0;
        if (g_lep_kind == 2 || (g_lep_kind == 0 && segno == 0 && ++zero_segs >= 16)) {
            g_lep_kind = 2;
            memcpy(g_lep_buf, seg, sizeof seg);
            w = 80, h = 60;
        } else if (segno >= 1 && segno <= 4) {
            g_lep_kind = 3;
            if (segno != want) want = 1;
            if (segno == want) {
                memcpy(g_lep_buf + (segno - 1) * sizeof seg, seg, sizeof seg);
                if (++want > 4) w = 160, h = 120;
            }
        }
    }
    lep_pins(false);
    if (!w) {
        printf("ERR lepton no picture in %d ms: %d good packets, %d discard, %d bad\n", ms, good, discard, bad);
        return;
    }
    int n = w * h * 2;
    printf("LEPF %d %d %d\n", w, h, n);
    stdio_flush();
    for (int i = 0; i < n; i += 2048) {         // in pieces: the whole picture takes 0.4 s at 921600 (3.3 s at 115200)
        uart_write_blocking(uart1, g_lep_buf + i, (size_t)(n - i < 2048 ? n - i : 2048));
        watchdog_update();
    }
}

static uint32_t g_baud = 115200;

static void link_baud(uint32_t baud) {
    stdio_flush();
    uart_tx_wait_blocking(uart1);
    uart_set_baudrate(uart1, baud);
    g_baud = baud;
}

static int g_lost;                              // times the lost-S3 rule turned the outputs off

static void run_test(const char *id) {
    static const struct { const char *id; void (*fn)(void); } T[] = {
        {"rp_chip", test_rp_chip},       {"rp_pins_idle", test_pins_idle}, {"rp_pins_short", test_pins_short},
        {"meter_adc", test_meter_adc},   {"meter_zero", test_meter_zero},  {"scope_adc", test_scope_adc},
        {"ohms", test_ohms},             {"out_fault", test_out_fault},    {"pen_idle", test_pen_idle},
        {"meter_short", test_meter_short},
    };
    g_test = id;
    bool found = false;
    for (size_t i = 0; i < count_of(T); i++)
        if (!strcmp(id, T[i].id)) {
            T[i].fn();
            found = true;
        }
    if (!found) result("SKIP", "no such test on the RP2350");
    printf("END\n");
}

static void command(char *line) {
    int a, b;
    if (!strcmp(line, "HELLO")) printf("HELLO cs_probe_rp %s lost %d\n", VERSION, g_lost);
    else if (!strcmp(line, "PING")) printf("PONG\n");
    else if (!strcmp(line, "SAFE")) { safe(); printf("OK\n"); }
    else if (!strcmp(line, "PINS IN")) { link_in(); printf("OK\n"); }
    else if (!strcmp(line, "PINS READ")) printf("PINS %d\n", link_read());
    else if (sscanf(line, "PINS OUT %d", &a) == 1) { link_out(a); printf("OK\n"); }
    else if (!strncmp(line, "GET ", 4)) {
        int p = pin_of(line + 4);
        if (p < 0) printf("ERR no net %s\n", line + 4);
        else printf("GET %s %d\n", line + 4, gpio_get(p) ? 1 : 0);
    }
    else if (sscanf(line, "ADC %d", &a) == 1 && a >= 0 && a < 8) printf("ADC %d %d\n", a, adc_mv(a));
    else if (sscanf(line, "DIR %d", &a) == 1) { probe_dir((uint8_t)a); printf("OK\n"); }
    else if (sscanf(line, "IOW %d", &a) == 1) { probe_write((uint8_t)a); printf("OK\n"); }
    else if (!strcmp(line, "IOR")) { int io, la; probe_read(&io, &la); printf("IOR %d %d\n", io, la); }
    else if (sscanf(line, "BEEP %d", &a) == 1 && a > 0 && a <= 2000) { beep(a); printf("OK\n"); }
    else if (sscanf(line, "PT %d", &a) == 1) {
        int mv = adc_mv(3) * 16;                // PT_VBUS_MON: 150k over 10k, ahead of the cut-off
        if (!a) { gpio_put(PIN_PT_EN, 0); printf("OK\n"); }
        else if (mv > 5500)                     // findings 7 and 17: J3 has one owner, and 5 V devices sit on J4
            printf("ERR refused: USB-C IN at %d mV, above 5.5 V%s\n", mv,
                   mv > 23000 ? ": source too high (the cut-off at J3 opens above 23 V)" : "");
        else { gpio_put(PIN_PT_EN, 1); printf("OK\n"); }
    }
    else if (sscanf(line, "TAP %d", &a) == 1) { gpio_put(PIN_PD_TAP_EN, a ? 1 : 0); printf("OK\n"); }
    else if (sscanf(line, "PENLED %d", &a) == 1) { gpio_put(PIN_PEN_LED, a ? 1 : 0); printf("OK\n"); }
    else if (sscanf(line, "OHMS %d", &a) == 1 && a >= 0 && a <= 3) { ohms_relays(a); printf("OK\n"); }
    else if (sscanf(line, "J3WAIT %d", &a) == 1 && a > 0 && a <= 60000) j3_wait(a);
    else if (!strcmp(line, "SDO")) {
        gpio_pull_up(PIN_SADC_SDO);
        busy_wait_us_32(500);
        int v = read_stable(PIN_SADC_SDO);
        gpio_disable_pulls(PIN_SADC_SDO);
        printf("SDO %d\n", v);
    }
    else if (sscanf(line, "LEP %d", &a) == 1 && a > 0 && a <= 5000) {
        int g, d, b, z;
        lepton_read(a, &g, &d, &b, &z);
        printf("LEP %d %d %d %d\n", g, d, b, z);
    }
    else if (!strcmp(line, "METER")) meter_read();
    else if (sscanf(line, "SWATCH %d", &a) == 1 && a > 0 && a <= 3000) scope_watch(a);
    else if (!strcmp(line, "MOHM")) meter_ohms();
    else if (sscanf(line, "LEPF %d", &a) == 1 && a > 0 && a <= 3000) lepton_frame(a);
    else if (sscanf(line, "BAUD %d", &a) == 1 && (a == 115200 || a == 921600)) { printf("OK\n"); link_baud((uint32_t)a); }
    else if (sscanf(line, "SPI %d", &a) == 1 && a > 0 && a <= 4096) link_spi(a);
    else if (!strcmp(line, "SPIR")) printf("SPIR %d %d %d\n", g_spi_rx, g_spi_err, g_spi_first);
    else if (sscanf(line, "PAT %d %d", &a, &b) == 2 && a >= 2500 && a <= 20000000 && b > 0 && b <= 5000) pattern(a, b);
    else if (!strncmp(line, "TEST ", 5)) run_test(line + 5);
    else printf("ERR unknown: %s\n", line);
}

int main(void) {
    vreg_off();
    pins_init();
    stdio_init_all();
    adc_init();
    sadc_frame();                               // the ADS7042's first frame after power-up calibrates its offset
    sleep_ms(20);
    bool wd_boot = watchdog_caused_reboot();
    watchdog_enable(8000, true);                // paused while a debugger halts the cores
    printf("BOOT cs_probe_rp %s%s\n", VERSION, wd_boot ? " (restarted by its watchdog)" : "");
    char line[64];
    size_t n = 0;
    uint64_t last_cmd = time_us_64();
    while (true) {
        watchdog_update();
        if (g_irq_held && time_reached(g_irq_release)) {
            gpio_set_dir(PIN_LINK_IRQ, GPIO_IN);
            g_irq_held = false;
        }
        if (time_us_64() - last_cmd > 5000000 && outputs_on()) {   // the S3 went quiet with outputs on
            safe();
            g_lost++;
            printf("# LOST no command for 5 s: every output off (%d)\n", g_lost);   // '#': not a reply
        }
        if (g_baud != 115200 && time_us_64() - last_cmd > 2000000) link_baud(115200);   // the S3 restarted, or is testing
        int c = getchar_timeout_us(100000);
        if (c == PICO_ERROR_TIMEOUT) continue;
        if (c == '\r') continue;
        if (c == '\n') {
            line[n] = 0;
            if (n) {
                command(line);
                last_cmd = time_us_64();        // after it: a long command (LEP, a TEST) is not silence
            }
            n = 0;
            continue;
        }
        if (c < 0x20 || c > 0x7E) continue;     // stray bytes from a pin switch
        if (n < sizeof line - 1) line[n++] = (char)c;
    }
}
