// cs_probe rev A, RP2350B (QFN-80): 12 MHz crystal, 16 MB W25Q128JV, external 1.1 V core supply (U6), console on the link.
// Preprocessor lines only (the assembler includes it too).

// pico_cmake_set PICO_PLATFORM=rp2350

#ifndef _BOARDS_CS_PROBE_H
#define _BOARDS_CS_PROBE_H

#define PICO_RP2350A 0                          // QFN-80: 48 GPIOs, ADC inputs on GPIO40-47

// stdio on the link: GPIO24 UART1 TX to the S3's IO40, GPIO25 UART1 RX from its IO42
#define PICO_DEFAULT_UART 1
#define PICO_DEFAULT_UART_TX_PIN 24
#define PICO_DEFAULT_UART_RX_PIN 25

#define PICO_BOOT_STAGE2_CHOOSE_W25Q080 1
#define PICO_FLASH_SPI_CLKDIV 2
// pico_cmake_set_default PICO_FLASH_SIZE_BYTES = (16 * 1024 * 1024)
#define PICO_FLASH_SIZE_BYTES (16 * 1024 * 1024)

#define PICO_XOSC_STARTUP_DELAY_MULTIPLIER 64   // ABM8-272, as on the Pico 2
#define PICO_RP2350_A2_SUPPORTED 1

#endif
