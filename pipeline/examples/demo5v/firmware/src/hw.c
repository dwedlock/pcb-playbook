/* demo5v firmware: register access for the STM32F072CBT6 (RM0091). See hw.h for the pins. */
#include "hw.h"

#include <string.h>

#include "stm32f0xx.h"

uint32_t SystemCoreClock = 8000000u;
volatile uint16_t hw_adc[N_CH];
static volatile uint32_t ms_count;

#define VREFINT_CAL_ADDR 0x1FFFF7BAu   /* datasheet: raw reading of the reference at VDDA = 3.3 V, 30 C */
#define FLASH_BASE_ADDR  0x08000000u

/* the build writes the image's CRC32 here (tools/add_crc.py); 0xFFFFFFFF means none was written */
__attribute__((section(".fw_crc"), used)) const uint32_t fw_crc = 0xFFFFFFFFu;

static void pin_mode(GPIO_TypeDef *g, unsigned pin, uint32_t mode)   /* 0 in, 1 out, 2 alternate, 3 analogue */
{
    g->MODER = (g->MODER & ~(3u << (2 * pin))) | (mode << (2 * pin));
}

void hw_delay_us(uint32_t us)
{
    for (uint32_t n = us * (SystemCoreClock / 6000000u); n; n--) __asm volatile("nop");
}

static void watchdog_init(void)
{
    /* The independent watchdog: about 0.5 s (LSI 40 kHz / 32 / 625). A firmware hang then resets the chip, and the
     * reset clears the output latch through D11 (gate P item 60). Started first, so nothing below can skip it. */
    IWDG->KR = 0xCCCC;
    IWDG->KR = 0x5555;
    IWDG->PR = 3;
    IWDG->RLR = 625;
    for (uint32_t n = 0; IWDG->SR && n < 100000u; n++) {}
    IWDG->KR = 0xAAAA;
    RCC->APB2ENR |= RCC_APB2ENR_DBGMCUEN;
    DBGMCU->APB1FZ |= DBGMCU_APB1_FZ_DBG_IWDG_STOP;        /* a debugger's halt does not reset the chip */
}

void hw_wdg_kick(void) { IWDG->KR = 0xAAAA; }

static void clock_init(void)
{
    /* 48 MHz from the internal HSI48, trimmed to the PC's USB frames by the CRS: no crystal on this board */
    RCC->CR2 |= RCC_CR2_HSI48ON;
    for (uint32_t n = 0; !(RCC->CR2 & RCC_CR2_HSI48RDY); n++)
        if (n > 500000u) return;                           /* stays on HSI 8 MHz: no USB, but the output is safe */
    FLASH->ACR = FLASH_ACR_PRFTBE | FLASH_ACR_LATENCY;     /* one wait state above 24 MHz */
    RCC->CFGR = (RCC->CFGR & ~(RCC_CFGR_SW | RCC_CFGR_HPRE | RCC_CFGR_PPRE)) | RCC_CFGR_SW_HSI48;
    for (uint32_t n = 0; (RCC->CFGR & RCC_CFGR_SWS) != RCC_CFGR_SWS_HSI48; n++)
        if (n > 500000u) return;
    SystemCoreClock = 48000000u;
    RCC->CFGR3 &= ~RCC_CFGR3_USBSW;                        /* USB clock: HSI48 */
    RCC->APB1ENR |= RCC_APB1ENR_USBEN;                     /* TinyUSB's driver expects the USB block clocked */
    RCC->APB1ENR |= RCC_APB1ENR_CRSEN;
    CRS->CFGR = (CRS->CFGR & ~CRS_CFGR_SYNCSRC) | CRS_CFGR_SYNCSRC_1;   /* sync to the USB start-of-frame */
    CRS->CR |= CRS_CR_AUTOTRIMEN | CRS_CR_CEN;
}

static void gpio_init(void)
{
    RCC->AHBENR |= RCC_AHBENR_GPIOAEN | RCC_AHBENR_GPIOBEN | RCC_AHBENR_GPIOCEN | RCC_AHBENR_GPIOFEN |
                   RCC_AHBENR_DMAEN;
    /* outputs: the level first, then the mode, so no pin glitches */
    GPIOB->BSRR = 1u << 3;            /* CLR_DRV high: D14 off, the latch is free */
    GPIOB->BRR = 1u << 5;             /* OUT_ARM low (R 100k holds it low before this too) */
    GPIOA->BRR = 1u << 8;             /* red LED off */
    pin_mode(GPIOB, 3, 1);
    pin_mode(GPIOB, 5, 1);
    pin_mode(GPIOA, 8, 1);
    pin_mode(GPIOB, 4, 0);            /* OUT_EN_SNS: input, no pull (R57 10k from the latch) */
    for (unsigned p = 0; p <= 7; p++) pin_mode(GPIOA, p, 3);     /* PA0..PA7: ADC and DAC pins */
    pin_mode(GPIOB, 0, 3);
    pin_mode(GPIOB, 1, 3);
    /* pins with nothing on them, and the unfitted UART, go analogue (no floating inputs) */
    pin_mode(GPIOA, 9, 3);
    pin_mode(GPIOA, 10, 3);
    pin_mode(GPIOB, 2, 3);
    for (unsigned p = 8; p <= 15; p++) pin_mode(GPIOB, p, 3);
    for (unsigned p = 13; p <= 15; p++) pin_mode(GPIOC, p, 3);
    pin_mode(GPIOF, 0, 3);
    pin_mode(GPIOF, 1, 3);
    /* PA11/PA12 (USB) need no set-up on this chip; PA13/PA14 stay SWD; PA15, PB6, PB7 stay inputs */
}

static void dac_init(void)
{
    RCC->APB1ENR |= RCC_APB1ENR_DACEN;
    DAC->DHR12R1 = 0;
    DAC->DHR12R2 = 0;
    /* both channels with the output buffer off, so a code of 0 really is 0 V (gate P accuracy item) */
    DAC->CR = DAC_CR_EN1 | DAC_CR_BOFF1 | DAC_CR_EN2 | DAC_CR_BOFF2;
}

void hw_dac(uint16_t vset_code, uint16_t iset_code)
{
    DAC->DHR12R1 = vset_code & 0xFFFu;
    DAC->DHR12R2 = iset_code & 0xFFFu;
}

static void adc_init(void)
{
    RCC->APB2ENR |= RCC_APB2ENR_ADCEN;
    ADC1->CFGR2 = ADC_CFGR2_CKMODE_1;                     /* PCLK / 4 = 12 MHz (14 MHz at most) */
    if (ADC1->CR & ADC_CR_ADEN) {
        ADC1->CR |= ADC_CR_ADDIS;
        for (uint32_t n = 0; (ADC1->CR & ADC_CR_ADEN) && n < 100000u; n++) {}
    }
    ADC1->CFGR1 = 0;
    ADC1->CR |= ADC_CR_ADCAL;
    for (uint32_t n = 0; (ADC1->CR & ADC_CR_ADCAL) && n < 100000u; n++) {}
    hw_delay_us(10);                                      /* errata: ADEN not straight after calibration */
    for (int tries = 0; tries < 20 && !(ADC1->ISR & ADC_ISR_ADRDY); tries++) {
        ADC1->CR |= ADC_CR_ADEN;
        hw_delay_us(50);
    }
    ADC1->SMPR = 7;                                       /* 239.5 cycles: 20 us, for the 10k to 32k sources */
    ADC1->CHSELR = 0x3FFu | ADC_CHSELR_CHSEL17;           /* channels 0..9 and the internal reference */
    ADC->CCR |= ADC_CCR_VREFEN;
    ADC1->CFGR1 = ADC_CFGR1_CONT | ADC_CFGR1_OVRMOD | ADC_CFGR1_DMACFG | ADC_CFGR1_DMAEN;

    DMA1_Channel1->CCR = 0;
    DMA1_Channel1->CPAR = (uint32_t)&ADC1->DR;
    DMA1_Channel1->CMAR = (uint32_t)hw_adc;
    DMA1_Channel1->CNDTR = N_CH;
    DMA1_Channel1->CCR = DMA_CCR_MINC | DMA_CCR_MSIZE_0 | DMA_CCR_PSIZE_0 | DMA_CCR_CIRC | DMA_CCR_EN;
    ADC1->CR |= ADC_CR_ADSTART;                           /* runs for ever: a full scan about every 0.25 ms */
}

void hw_init(void)
{
    watchdog_init();
    /* main flash at address 0, so the vectors are ours even when the ROM bootloader jumped here after a flash */
    RCC->APB2ENR |= RCC_APB2ENR_SYSCFGEN;
    SYSCFG->CFGR1 &= ~SYSCFG_CFGR1_MEM_MODE;
    clock_init();
    gpio_init();
    hw_latch_clear();             /* whatever state the latch woke in, it is off now */
    dac_init();
    adc_init();
    SysTick_Config(SystemCoreClock / 1000u);
    NVIC_SetPriority(SysTick_IRQn, 3);
}

uint32_t hw_ms(void) { return ms_count; }

void SysTick_Handler(void)
{
    ms_count++;
    app_tick();
}

void hw_latch_clear(void)
{
    GPIOB->BRR = 1u << 3;
    hw_delay_us(100);
    GPIOB->BSRR = 1u << 3;
}

void hw_latch_arm(void)
{
    GPIOB->BSRR = 1u << 5;
    hw_delay_us(10);
    GPIOB->BRR = 1u << 5;
}

bool hw_latch_on(void) { return (GPIOB->IDR >> 4) & 1u; }

void hw_led_red(bool on)
{
    if (on) GPIOA->BSRR = 1u << 8;
    else GPIOA->BRR = 1u << 8;
}

uint16_t hw_vrefint_cal(void) { return *(const volatile uint16_t *)VREFINT_CAL_ADDR; }

void hw_uid(uint32_t id[3])
{
    const volatile uint32_t *u = (const volatile uint32_t *)UID_BASE;
    id[0] = u[0];
    id[1] = u[1];
    id[2] = u[2];
}

void hw_reset(void) { NVIC_SystemReset(); }

/* ---- flash: the calibration page ---- */
static bool flash_wait(void)
{
    for (uint32_t n = 0; FLASH->SR & FLASH_SR_BSY; n++) {
        if (n > 2000000u) return false;
    }
    bool ok = !(FLASH->SR & (FLASH_SR_PGERR | FLASH_SR_WRPERR));
    FLASH->SR = FLASH_SR_EOP | FLASH_SR_PGERR | FLASH_SR_WRPERR;
    return ok;
}

static void flash_unlock(void)
{
    if (FLASH->CR & FLASH_CR_LOCK) {
        FLASH->KEYR = 0x45670123u;
        FLASH->KEYR = 0xCDEF89ABu;
    }
}

bool hw_flash_erase(uint32_t addr)
{
    hw_wdg_kick();
    flash_unlock();
    bool ok = flash_wait();
    FLASH->CR |= FLASH_CR_PER;
    FLASH->AR = addr;
    FLASH->CR |= FLASH_CR_STRT;
    ok = flash_wait() && ok;
    FLASH->CR &= ~FLASH_CR_PER;
    FLASH->CR |= FLASH_CR_LOCK;
    hw_wdg_kick();
    return ok;
}

bool hw_flash_write(uint32_t addr, const void *data, uint32_t len)
{
    if (!hw_flash_erase(addr)) return false;
    const uint8_t *p = (const uint8_t *)data;
    flash_unlock();
    bool ok = true;
    FLASH->CR |= FLASH_CR_PG;
    for (uint32_t i = 0; i < len && ok; i += 2) {
        uint16_t hw = p[i] | (uint16_t)((i + 1 < len ? p[i + 1] : 0xFF) << 8);
        *(volatile uint16_t *)(addr + i) = hw;
        ok = flash_wait();
    }
    FLASH->CR &= ~FLASH_CR_PG;
    FLASH->CR |= FLASH_CR_LOCK;
    return ok && memcmp((const void *)addr, data, len) == 0;
}

bool hw_fw_crc(uint32_t *stored, uint32_t *computed, uint32_t *length)
{
    uint32_t len = (uint32_t)&fw_crc - FLASH_BASE_ADDR;
    *length = len;
    *stored = *(const volatile uint32_t *)&fw_crc;
    uint32_t crc = 0;
    for (uint32_t off = 0; off < len; off += 4096u) {      /* in pieces, kicking the watchdog */
        uint32_t n = len - off < 4096u ? len - off : 4096u;
        crc = crc32_update(crc, (const void *)(FLASH_BASE_ADDR + off), n);
        hw_wdg_kick();
    }
    *computed = crc;
    return *stored != 0xFFFFFFFFu && crc == *stored;
}
