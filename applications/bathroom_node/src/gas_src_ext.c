/* Placeholder for an external I2C ADC (type not decided yet). */
#include <errno.h>

#include "gas_src.h"

int gas_src_init(void)
{
	/*
	 * TODO: external I2C ADC (e.g. ADS1115 / PCF8591 / MCP3421). Needs: I2C bus node in the
	 * overlay (RIIC pins on J2, check the board pinctrl), device address Kconfig, a driver read
	 * that returns the voltage at the module AO in mV (apply the divider, if any, with
	 * gas_scale_mv()). Until then this source is not usable.
	 */
	return -ENOTSUP;
}

int gas_src_read_mv(int *module_mv)
{
	(void)module_mv;
	return -ENOTSUP;
}
