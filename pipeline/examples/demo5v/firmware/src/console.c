/* demo5v firmware: the USB serial console (see console.h). */
#include "console.h"

#include <stdarg.h>
#include <stdint.h>
#include <string.h>

#include "hw.h"
#include "model.h"
#include "tusb.h"

#define LINE_MAX 80
static char line_buf[LINE_MAX + 1];
static int line_len;
static bool line_ready;

void background(void)
{
    hw_wdg_kick();
    tud_task();
    con_poll();
}

static void out(const char *s, uint32_t n)
{
    if (!tud_cdc_connected()) return;             /* no terminal open: the text goes nowhere */
    uint32_t t0 = hw_ms();
    while (n) {
        uint32_t room = tud_cdc_write_available();
        if (room) {
            uint32_t k = n < room ? n : room;
            tud_cdc_write(s, k);
            s += k;
            n -= k;
        } else {
            tud_cdc_write_flush();
            hw_wdg_kick();
            tud_task();
            if (hw_ms() - t0 > 100u) return;      /* the PC stopped reading: drop the rest */
        }
    }
    tud_cdc_write_flush();
}

void con_puts(const char *s) { out(s, (uint32_t)strlen(s)); }

void con_poll(void)
{
    while (!line_ready && tud_cdc_available()) {
        char c = (char)tud_cdc_read_char();
        if (c == '\r' || c == '\n') {
            if (line_len == 0) continue;          /* the \n of a \r\n, or an empty line */
            line_buf[line_len] = 0;
            line_ready = true;
            out("\r\n", 2);
        } else if (c == 8 || c == 127) {         /* backspace */
            if (line_len) {
                line_len--;
                out("\b \b", 3);
            }
        } else if (c >= ' ' && c < 127 && line_len < LINE_MAX) {
            line_buf[line_len++] = c;
            out(&c, 1);
        }
    }
}

bool con_line(char **line)
{
    if (!line_ready) return false;
    *line = line_buf;
    return true;
}

void con_line_done(void)
{
    line_len = 0;
    line_ready = false;
}

static void put_u(char **p, uint32_t v, int width, char pad, unsigned base)
{
    char tmp[12];
    int n = 0;
    do { tmp[n++] = "0123456789abcdef"[v % base]; v /= base; } while (v);
    while (n < width--) *(*p)++ = pad;
    while (n) *(*p)++ = tmp[--n];
}

void con_printf(const char *fmt, ...)
{
    char buf[256], *p = buf, *end = buf + sizeof buf - 24;
    va_list ap;
    va_start(ap, fmt);
    for (; *fmt && p < end; fmt++) {
        if (*fmt != '%') {
            if (*fmt == '\n') *p++ = '\r';
            *p++ = *fmt;
            continue;
        }
        fmt++;
        char pad = ' ';
        int width = 0, prec = -1;
        if (*fmt == '0') { pad = '0'; fmt++; }
        while (*fmt >= '0' && *fmt <= '9') width = width * 10 + (*fmt++ - '0');
        if (*fmt == '.') {
            prec = 0;
            fmt++;
            while (*fmt >= '0' && *fmt <= '9') prec = prec * 10 + (*fmt++ - '0');
        }
        if (*fmt == 'l') fmt++;
        switch (*fmt) {
        case 's': {
            const char *s = va_arg(ap, const char *);
            while (*s && p < end) *p++ = *s++;
            break;
        }
        case 'c': *p++ = (char)va_arg(ap, int); break;
        case 'd': {
            int v = va_arg(ap, int);
            if (v < 0) { *p++ = '-'; v = -v; }
            put_u(&p, (uint32_t)v, width, pad, 10);
            break;
        }
        case 'u': put_u(&p, va_arg(ap, unsigned), width, pad, 10); break;
        case 'x': put_u(&p, va_arg(ap, unsigned), width, pad, 16); break;
        case 'f': {
            char f[24];
            fmt_f(f, (float)va_arg(ap, double), prec < 0 ? 3 : prec);
            for (char *s = f; *s && p < end; s++) *p++ = *s;
            break;
        }
        case '%': *p++ = '%'; break;
        default: break;
        }
    }
    va_end(ap);
    out(buf, (uint32_t)(p - buf));
}

bool is_stop(const char *a) { return !strcmp(a, "stop") || !strcmp(a, "off") || !strcmp(a, "q"); }

bool con_wait(uint32_t ms)
{
    uint32_t t0 = hw_ms();
    while (hw_ms() - t0 < ms) {
        background();
        char *l;
        if (con_line(&l)) {
            bool stop = is_stop(l);
            con_line_done();
            if (stop) return false;
            con_puts("(busy: type stop to end it)\r\n");
        }
    }
    return true;
}

static char answer[LINE_MAX + 1];

const char *con_ask(const char *prompt, uint32_t timeout_ms)
{
    con_puts(prompt);
    uint32_t t0 = hw_ms();
    while (hw_ms() - t0 < timeout_ms) {
        background();
        char *l;
        if (con_line(&l)) {
            strcpy(answer, l);
            con_line_done();
            for (char *p = answer; *p; p++)
                if (*p >= 'A' && *p <= 'Z') *p = (char)(*p - 'A' + 'a');
            return answer;
        }
    }
    con_puts("\r\n(no answer)\r\n");
    return "";
}
