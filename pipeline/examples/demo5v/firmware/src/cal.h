/* demo5v firmware: calibration with a multimeter, kept in the last flash page. */
#ifndef CAL_H
#define CAL_H
#include <stdbool.h>
void cal_load(void);
bool cal_volts_done(void);
bool cal_amps_done(void);
void cal_cmd(const char *what);     /* "v", "i", "show", "clear" */
#endif
