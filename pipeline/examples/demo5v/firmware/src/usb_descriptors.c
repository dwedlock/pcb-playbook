/* demo5v firmware: USB descriptors for one serial port (CDC ACM). Windows 10 and later, macOS and Linux load their
 * own serial driver for it; nothing to install.
 *
 * VID 0xCAFE is TinyUSB's test number, fine on a bench but not for boards given to others: before the public release
 * this needs a product ID of its own (for an open-source design, https://pid.codes gives one free). */
#include <string.h>

#include "hw.h"
#include "tusb.h"

#define USB_VID 0xCAFE
#define USB_PID 0x4D35          /* "D5" */

static const tusb_desc_device_t desc_device = {
    .bLength = sizeof(tusb_desc_device_t),
    .bDescriptorType = TUSB_DESC_DEVICE,
    .bcdUSB = 0x0200,
    .bDeviceClass = TUSB_CLASS_MISC,          /* an interface association, as the CDC class asks */
    .bDeviceSubClass = MISC_SUBCLASS_COMMON,
    .bDeviceProtocol = MISC_PROTOCOL_IAD,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,
    .idVendor = USB_VID,
    .idProduct = USB_PID,
    .bcdDevice = 0x0001,
    .iManufacturer = 1,
    .iProduct = 2,
    .iSerialNumber = 3,
    .bNumConfigurations = 1,
};

const uint8_t *tud_descriptor_device_cb(void) { return (const uint8_t *)&desc_device; }

enum { ITF_CDC = 0, ITF_CDC_DATA, ITF_TOTAL };
#define EP_NOTIF 0x81
#define EP_OUT   0x02
#define EP_IN    0x82
#define CONFIG_LEN (TUD_CONFIG_DESC_LEN + TUD_CDC_DESC_LEN)

static const uint8_t desc_config[] = {
    /* bus-powered, 500 mA: the board itself decides what it may draw from the CC pins */
    TUD_CONFIG_DESCRIPTOR(1, ITF_TOTAL, 0, CONFIG_LEN, 0x00, 500),
    TUD_CDC_DESCRIPTOR(ITF_CDC, 4, EP_NOTIF, 8, EP_OUT, EP_IN, 64),
};

const uint8_t *tud_descriptor_configuration_cb(uint8_t index)
{
    (void)index;
    return desc_config;
}

static const char *const strings[] = {
    NULL,                                   /* 0: language, sent below */
    "PCB Playbook",                         /* 1: manufacturer */
    "demo5v USB bench supply (rev B)",      /* 2: product */
    NULL,                                   /* 3: serial number = the chip's unique ID */
    "demo5v console",                       /* 4: the serial port */
};

static uint16_t desc_str[33];

const uint16_t *tud_descriptor_string_cb(uint8_t index, uint16_t langid)
{
    (void)langid;
    size_t n = 0;
    if (index == 0) {
        desc_str[1] = 0x0409;
        n = 1;
    } else if (index == 3) {
        uint32_t id[3];
        hw_uid(id);
        static const char hex[] = "0123456789ABCDEF";
        for (int w = 0; w < 3; w++)
            for (int s = 28; s >= 0; s -= 4) desc_str[1 + n++] = (uint16_t)hex[(id[w] >> s) & 0xF];
    } else if (index < sizeof strings / sizeof strings[0]) {
        const char *s = strings[index];
        for (; s[n] && n < 32; n++) desc_str[1 + n] = (uint16_t)s[n];
    } else {
        return NULL;
    }
    desc_str[0] = (uint16_t)((TUSB_DESC_STRING << 8) | (2 * n + 2));
    return desc_str;
}

void USB_IRQHandler(void) { tud_int_handler(0); }

uint32_t tusb_time_millis_api(void) { return hw_ms(); }
