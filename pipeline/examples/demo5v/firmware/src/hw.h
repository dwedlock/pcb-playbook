/* demo5v firmware: the STM32F072CBT6's registers, and nothing else. Pins (scripts/design.py, U5):
 *   PA0 CC1_ADC  PA1 CC2_ADC  PA2 VBUS_ADC  PA3 VRAIL_ADC  PA4 VSET_DAC  PA5 ISET_DAC  PA6 VOUT_ADC  PA7 ISENSE
 *   PB0 NTC_V    PB1 DRIVE_MON  PA8 LED_RED_DRV  PB3 CLR_DRV  PB4 OUT_EN_SNS  PB5 OUT_ARM  PA11/PA12 USB  PA13/14 SWD
 *   PA9/PA10 UART (J3, not fitted: left alone)   PA15, PB6, PB7: ROM bootloader pins, pulled up, left as inputs */
#ifndef HW_H
#define HW_H

#include <stdbool.h>
#include <stdint.h>

#include "model.h"

#define CAL_PAGE_ADDR 0x0801F800u   /* the last 2 KB page of the 128 KB flash (kept out of the image by the .ld) */

void hw_init(void);                 /* clock (HSI48 + CRS), watchdog, pins, DACs, ADC + DMA, 1 ms tick */
void hw_wdg_kick(void);
uint32_t hw_ms(void);
void hw_delay_us(uint32_t us);

/* latest ADC scan, written by DMA (one entry per channel, model.h CH_*) */
extern volatile uint16_t hw_adc[N_CH];

void hw_dac(uint16_t vset_code, uint16_t iset_code);
void hw_latch_clear(void);          /* CLR_DRV low for 100 us through D14: the output goes off and stays off */
void hw_latch_arm(void);            /* a rising edge on OUT_ARM: sets the latch unless CLRn is held low */
bool hw_latch_on(void);             /* OUT_EN, read through R57 */
void hw_led_red(bool on);

uint16_t hw_vrefint_cal(void);
void hw_uid(uint32_t id[3]);
bool hw_flash_write(uint32_t addr, const void *data, uint32_t len);   /* erases the page first */
bool hw_flash_erase(uint32_t addr);
void hw_reset(void);

/* the firmware image check: CRC32 of the image against the word the build appended */
bool hw_fw_crc(uint32_t *stored, uint32_t *computed, uint32_t *length);

/* called from the 1 ms tick interrupt */
void app_tick(void);

#endif
