// cs_probe bring-up (ESP32-S3 side): shared declarations.
#pragma once
#include <Arduino.h>
#include "gen_pins.h"
#include "gen_refs.h"
#include "gen_tests.h"

enum res_t { R_NONE = 0, R_PASS, R_FAIL, R_SKIP, R_CHECK };

// results: one per test; result() prints "RESULT <id> <PASS|FAIL|SKIP|CHECK> <detail>" and keeps it for the report
void result(int test, res_t r, const char *fmt, ...);
res_t result_of(int test);

// the person: show a question on the console and the screen; OK / y = yes (1), BACK / n = no (0), s or timeout = skip (-1)
int ask(const char *question, uint32_t timeout_ms = 60000);
void say(const char *fmt, ...);              // console line, and the screen's status line when it is up
bool button_down(int pin);

// I2C. The S3's own lines (S3_SDA / S3_SCL, 100 kHz) reach the board's parts through channel 0 of the switch U59
// (0x75) and the Qwiic and Lepton sockets through channel 1. Every helper selects its channel before its transfer
// (a watchdog reset pulse leaves no channel selected), under one lock that the watchdog kick task shares.
// Big-endian 16-bit registers for the INA226 / INA236 / MAX17048; the BQ25619 has 8-bit registers.
int i2c_use(int ch);                                                     // channel for the helpers below; the old one
bool i2c_present(uint8_t addr);
bool i2c_read8(uint8_t addr, uint8_t reg, uint8_t *v);
bool i2c_write8(uint8_t addr, uint8_t reg, uint8_t v);
bool i2c_read16be(uint8_t addr, uint8_t reg, uint16_t *v);
bool i2c_write16be(uint8_t addr, uint8_t reg, uint16_t v);
bool i2c_write_bytes(uint8_t addr, const uint8_t *buf, int n);
bool i2c_read_bytes(uint8_t addr, uint8_t *buf, int n);                  // a plain read (the MCP4728 has no register pointer)
bool i2c_read_regs(uint8_t addr, uint8_t reg, uint8_t *buf, int n);       // n bytes from one 8-bit register (a FIFO)
bool i2c_read_reg16(uint8_t addr, uint16_t reg, uint16_t *v);            // 16-bit register address (MLX90640, Lepton CCI)
String i2c_scan(bool seen[128]);                                         // every address that answers, as "0x20 0x21 ..."
void i2c_lock();                                                         // hold the bus across several helpers
void i2c_unlock();
bool i2c_switch_read(uint8_t *v);                                        // the switch's control register (no select)
bool i2c_switch_write(uint8_t v);                                        // 0 none, 1 channel 0, 2 channel 1
void i2c_bus_clear(int ch);                                              // nine clocks and a stop, S3 side and channel

// INA226 (and INA236 shunt): bus volts at 1.25 mV per bit (-1 on error), raw shunt register
float ina_bus_v(uint8_t addr);
bool ina_shunt_raw(uint8_t addr, int16_t *raw);

// expander 0x20 (u_exp, TCA6408A): slow controls; every one is off when low, and pull-downs hold them off while the
// pins are inputs (after a reset by EXP_RST_N)
enum { EXP_USB_SEL = 0, EXP_PU_EN, EXP_RFDET_EN, EXP_VT_EN_REQ, EXP_LCD_RST_N, EXP_BN_EN_REQ, EXP_BN_BAT_REQ, EXP_QW_EN };
// expander 0x21 (u_exp2, TCA6408A): P0 Lepton CS (high = off), P1 bench converter EN, P2 bench PGOOD (input), P3 the
// 3V3 converter's mode (high = forced PWM, low = power save), P4 the watchdog kick, P5 the bench discharge, P6-P7 spare
enum { EXP2_LEP_CS_N = 0, EXP2_BN_EN, EXP2_BN_PG, EXP2_BB_PS, EXP2_WD_KICK, EXP2_BN_DIS };
#define EXP2_SAFE_OUT 0x09                   // LEP_CS_N high, BN_EN low, BB_PS high (forced PWM), discharge off, spares low
#define EXP2_CONFIG 0x04                     // P2 input, the rest outputs
bool exp_set(int bit, bool on);
bool exp2_set(int bit, bool on);
int exp_in();                                // input register (pin levels), -1 on error
int exp2_in();
bool exp_ready();                            // both expanders answered and are set up this run
void safe_at_boot();                         // DAC A to 0, then every expander pin an input (U29 first), the DAC's
                                             // other safe codes, no channel; each write read back
extern int g_exp_boot[2][3];                 // [U55, U29][config, output, polarity] as found at start-up, -1 unread
extern int g_dac_boot[2];                    // bench DAC channel A (volts) and B (current) codes as found at start-up
extern uint32_t g_safe_us;                   // microseconds after the app started when the off state was confirmed
extern bool g_safe_ok;                       // safe_at_boot read every write back (expanders all inputs, DAC safe codes)
int charger_chrg_stat();                     // BQ25619 CHRG_STAT (0 not charging ... 3 done), -1 on error

// the watchdog U60 (STWD100): kicked on 0x21 P4 about every 250 ms by a task, while the main task shows it is alive
void wd_start();                             // set both expanders up (kick first), then start the kick task
void wd_alive();                             // the main task is alive (its waits and bus calls say so)
void wd_hold(bool hold);                     // the watchdog test: no kicks while held
uint32_t wd_last_kick_ms();
uint32_t wd_resets_seen();                   // expander resets the kick task found and undid (outputs back to off)
extern uint32_t g_wd_noted;                  // the resets already reported (result() notes new ones)
void test_watchdog(bool use_vio);            // run from tests_supplies, after vio_supply
bool exp_restore();                          // after a reset pulse: bus clear, outputs before configuration, all off

// the DAC U23 (MCP4728; bench.cpp): A bench volts, B bench current limit, C target supply set point, D the INA240's
// reference. Multi-Write only (the EEPROM is written once, by dac_codes).
bool dac_set(int ch, int code);              // one channel's input register: internal reference, gain 1, powered up
bool dac_read(uint8_t d[24]);                // per channel 3 bytes of register, then 3 of EEPROM
int dac_code(const uint8_t d[24], int ch, bool eeprom);
bool dac_reg_ok(const uint8_t d[24], int ch, int code);   // that code, internal reference, gain 1, power-down bits 00
bool dac_safe_codes();                       // A 0, B 0, C the target supply's floor, D 240; true if they read back
bool dac_a_down(int from);                   // start-up: channel A from `from` down to 0 at 1 V/ms
extern bool g_dac_ok;                        // the EEPROM holds the power-up codes: the supplies may be enabled
extern int g_vt_floor;                       // channel C code of the target supply's lowest setting (1.20-1.22 V)
bool bench_off();                            // set points 0, converter EN off, both input switches off, discharge off
bool bench_on_for_reset(float v);            // reset test: bench on at v with no load (battery feed), false if not ready
// everyday bench mode (app.cpp): the supply from the page, only after bench_first has passed on this board
bool bench_app_ready(int *floor_ma);         // the stored volts line is there; the lowest current limit in mA
float bench_app_limit(float v, float a, int src, float vin);
const char *bench_app_on(float v, float *a, int *src);   // nullptr = on; src 1 USB-C IN, 2 the battery feed
const char *bench_app_set(float v, float *a, int src);
int bench_app_pg();                          // PGOOD: 1, 0, -1 unread
void bench_diag(int hold_s, bool battery);   // console !bn-diag / !bn-diag-bat: the switch-on step by step, then a hold
void bench_map(bool battery);
void bench_fine(bool battery, float lo = 3.0f);   // lo to lo + 0.8 V              // console !bn-map / !bn-map-bat: ripple against the set point, 1 to 5 V
void test_bench_parts();
void test_dac_codes();

// the RP2350 over the link (UART on LINK_MOSI / LINK_CS_N during bring-up)
bool rp_cmd(const char *cmd, String *reply, uint32_t timeout_ms = 1500);   // one reply line
bool rp_test(int test, uint32_t timeout_ms = 15000);                       // TEST <id>: its RESULT lines
void rp_send(const char *cmd);                 // send only; read the answer later with rp_line
bool rp_alive();
bool rp_link_begin(int tries = 3);           // open the link UART and say HELLO (true when the RP2350 answers)
bool rp_line(String *line, uint32_t timeout_ms);   // the next line from the RP2350 (after a command that answers twice)
bool rp_pending();                           // bytes from the RP2350 waiting to be read
void rp_keepalive();                         // a PING when the link has been quiet for a second (the RP2350 turns its
                                             // outputs off after 5 s without a command)
uint32_t rp_baud();
bool rp_set_baud(uint32_t baud);             // 115200 or 921600 (the app's fast link; image revA-4 on)
int rp_read_raw(uint8_t *buf, int n, uint32_t timeout_ms);                  // raw bytes after a reply line
int rp_adc_mv(int ch);                                                      // mV at the RP2350 pin, -1 on error
int rp_get(const char *net);                                                // GET <net>: 0 / 1, -1 on error
float pt_vin_v();                                                           // USB-C IN (J3) volts, the x16 monitor, -1

// the test groups, in run order
void tests_s3_pins();
void tests_i2c();
void tests_ui();
void tests_radios();
void tests_rp();
void tests_supplies();
void tests_ports();
void tests_bench();
void tests_optional();
void tests_ports_optional();                 // pen, Qwiic accessory, Lepton (from tests_optional)

// the reset test (key w after a run): it resets the S3 on purpose and carries on at the next start (reset.cpp)
void reset_test_start();
bool reset_test_resume();                    // at start-up: true if a reset test step was pending (and is now reported)
bool vio_on(int mv);                         // target supply on at mv: DAC channel C read back, then VT_EN_REQ
bool vio_set(int mv);                        // set point only (DAC channel C, read back)
void vio_off();
void probe_pattern();                       // console la-pat: a counter on IO0-7 for a logic analyser
void pt_hold();                                                             // console pt-hold (supplies.cpp)
int vt_code(int mv);                         // channel C code for mv, never past the floor

extern float g_vsys_v;                       // from the battery INA226, for the gauge test (-1: not read)
extern bool g_lcd_up;

// listening only (radios.cpp): signal level on 915-928 MHz (LoRa module) and 433 MHz (CC1101); nothing transmits
struct radio_listen_t {
    bool lora_ok, cc_ok;
    float lora_max, lora_min, lora_at;       // dBm strongest and quietest step, MHz of the strongest
    float cc_max, cc_min, cc_at;
    char lora_why[48];
};
void radio_listen(radio_listen_t *o);
void radio_listen_reset();
// USB-C IN as a Power Delivery sink (pd.cpp, bench mode only): the FUSB302B asks J3's charger for a fixed voltage
struct pd_state_t {
    bool on, attached, contract;             // sink resistors on; VBUS present; the charger accepted our request
    int want_mv, mv, ma;                     // asked for; the contract's volts and the current it offers
    char caps[72];                           // what the charger offers, as "5V 3A, 9V 3A, ..."
    char msg[56];
};
bool pd_begin(int want_mv);                  // sink on and ask for at most want_mv (5000 to 20000)
void pd_end();                               // sink off: a C-to-C charger turns VBUS off
void pd_service();                           // call often: attach, negotiate, answer the charger
void pd_get(pd_state_t *o);
// the everyday bench mode (app.cpp): Wi-Fi from the settings kept in the S3 (never in the repository), a web page of
// live readings (read-only), the '!' console commands
void app_begin();
void app_loop();                             // one short step of the readings round
void app_pause();                            // before a test run: the tests own the board
void app_resume();
void app_console(const String &line);        // a console line that began with '!'
bool app_has_wifi();                         // a network is saved
