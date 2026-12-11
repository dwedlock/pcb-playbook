/* demo5v firmware: the USB serial console. Lines in, text out; never blocks for long. */
#ifndef CONSOLE_H
#define CONSOLE_H

#include <stdbool.h>
#include <stdint.h>

void con_poll(void);                    /* moves received bytes into the line buffer (echoing them) */
bool con_line(char **line);             /* a whole line is waiting: *line points at it until con_line_done() */
void con_line_done(void);
void con_printf(const char *fmt, ...);  /* %s %c %d %u %x (with 0-padded width) and %.Nf */
void con_puts(const char *s);

/* the main loop's background work: watchdog, USB, input. Safe to call from inside a long command. */
void background(void);

/* for long commands (self-test, calibration): typing "stop" or "off" during them ends them */
bool con_wait(uint32_t ms);                               /* false if the user typed stop */
const char *con_ask(const char *prompt, uint32_t timeout_ms);  /* the answer, "" on timeout, "stop" to end */
bool is_stop(const char *answer);

#endif
