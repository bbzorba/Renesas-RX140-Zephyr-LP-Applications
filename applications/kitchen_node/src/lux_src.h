/* TSL2591 light sensor access (Zephyr). All calls are non-blocking and never fail hard:
 * a missing sensor just gives LUX_NA. */
#ifndef LUX_SRC_H
#define LUX_SRC_H

#include <stdbool.h>
#include <stdint.h>

/* Probe once at boot. Returns true if the TSL2591 answered and was configured. */
bool lux_src_init(void);

/* Probe now (ignores the 60 s timer). Returns true if the sensor is present afterwards. */
bool lux_src_probe_now(void);

/* Current illuminance in deci-lux, or LUX_NA (absent / settling / saturated / read error).
 * While absent it re-probes at most every APP_LUX_REPROBE_MS (hot-plug). */
int lux_src_read_dl(void);

#endif
