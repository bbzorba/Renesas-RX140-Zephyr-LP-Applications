#include <stdio.h>

#include "lux_logic.h"

int lux_to_decilux(int ret, int32_t val1, int32_t val2)
{
	int64_t dl;

	if (ret != 0 || val1 < 0 || val2 < 0 || val2 > 999999) {
		return LUX_NA;
	}
	dl = (int64_t)val1 * 10 + val2 / 100000;
	if (dl > LUX_MAX_DL) {
		return LUX_NA;
	}
	return (int)dl;
}

int lux_json_member(char *out, size_t cap, int decilux)
{
	int n;

	if (decilux < 0) {
		n = snprintf(out, cap, "\"lux\":-1");
	} else {
		n = snprintf(out, cap, "\"lux\":%d.%d", decilux / 10, decilux % 10);
	}
	if (n < 0 || (size_t)n >= cap) {
		return -1;
	}
	return n;
}
