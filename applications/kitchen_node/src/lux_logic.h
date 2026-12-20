/* Pure light-sensor helpers (no Zephyr dependency, host-testable):
 * sensor_value -> deci-lux and the "lux" JSON fragment. */
#ifndef LUX_LOGIC_H
#define LUX_LOGIC_H

#include <stddef.h>
#include <stdint.h>

#define LUX_NA (-1)
/* above this the value is treated as bogus (TSL2591 range is ~88000 lux) */
#define LUX_MAX_DL 1000000

/* Zephyr sensor_value (val1 lux, val2 micro-lux) -> deci-lux (0.1 lux, rounded down).
 * ret != 0 (fetch failed or -EOVERFLOW saturated) or a negative / out-of-range value gives LUX_NA. */
int lux_to_decilux(int ret, int32_t val1, int32_t val2);

/* Writes the "lux" member, no separators: `"lux":123.4` or `"lux":-1` (N/A).
 * Returns the length or -1 if it does not fit. */
int lux_json_member(char *out, size_t cap, int decilux);

#endif
