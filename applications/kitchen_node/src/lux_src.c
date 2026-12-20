/*
 * TSL2591 on I2C0 (RIIC0), deferred init so that a missing sensor at boot is no error:
 * the Zephyr driver is only initialised after a raw ID-register probe succeeded.
 * A failed/old driver init is reset by clearing the device state, so hot-plug works.
 */
#include <errno.h>
#include <zephyr/device.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/drivers/sensor/tsl2591.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include "app.h"
#include "lux_logic.h"
#include "lux_src.h"

LOG_MODULE_DECLARE(app);

#define TSL_NODE DT_NODELABEL(tsl2591)

#define TSL_CMD_ID 0xA0 /* command | normal | register 0x12 */
#define TSL_ID_REG 0x12
#define TSL_ID_VAL 0x50

static const struct device *const tsl = DEVICE_DT_GET(TSL_NODE);
static const struct i2c_dt_spec tsl_i2c = I2C_DT_SPEC_GET(TSL_NODE);

static bool present;
static int64_t ready_at_ms;   /* first valid integration after power-up */
static int64_t next_probe_ms; /* 0 = probe at once */

static bool probe(void)
{
	uint8_t cmd = TSL_CMD_ID | TSL_ID_REG;
	uint8_t id = 0;
	struct sensor_value v;

	if (!i2c_is_ready_dt(&tsl_i2c) ||
	    i2c_write_read_dt(&tsl_i2c, &cmd, 1, &id, 1) != 0 || id != TSL_ID_VAL) {
		return false;
	}
	/* allow a second init after unplug/replug or after a failed one */
	tsl->state->initialized = false;
	tsl->state->init_res = 0;
	if (device_init(tsl) != 0) {
		return false;
	}
	v.val1 = TSL2591_SENSOR_GAIN_MED;
	v.val2 = 0;
	if (sensor_attr_set(tsl, SENSOR_CHAN_ALL, (enum sensor_attribute)SENSOR_ATTR_GAIN_MODE,
			    &v) != 0) {
		return false;
	}
	v.val1 = APP_LUX_INTEGRATION_MS;
	if (sensor_attr_set(tsl, SENSOR_CHAN_ALL,
			    (enum sensor_attribute)SENSOR_ATTR_INTEGRATION_TIME, &v) != 0) {
		return false;
	}
	ready_at_ms = k_uptime_get() + 3 * APP_LUX_INTEGRATION_MS;
	return true;
}

static void try_probe(void)
{
	int64_t now = k_uptime_get();

	if (now < next_probe_ms) {
		return;
	}
	next_probe_ms = now + APP_LUX_REPROBE_MS;
	present = probe();
	if (present) {
		LOG_INF("TSL2591 found");
	}
}

bool lux_src_init(void)
{
	next_probe_ms = 0;
	try_probe();
	if (!present) {
		LOG_WRN("TSL2591 not found, lux -1");
	}
	return present;
}

bool lux_src_probe_now(void)
{
	if (!present) {
		next_probe_ms = 0;
		try_probe();
	}
	return present;
}

int lux_src_read_dl(void)
{
	struct sensor_value v = {0};
	int ret;

	if (!present) {
		try_probe();
		return LUX_NA; /* just detected: first integration not done yet */
	}
	if (k_uptime_get() < ready_at_ms) {
		return LUX_NA;
	}
	ret = sensor_sample_fetch_chan(tsl, SENSOR_CHAN_ALL);
	if (ret == 0) {
		ret = sensor_channel_get(tsl, SENSOR_CHAN_ALL, &v);
	} else if (ret != -EOVERFLOW) {
		/* bus error: sensor unplugged or reset, probe again later */
		present = false;
		next_probe_ms = k_uptime_get() + APP_LUX_REPROBE_MS;
		LOG_WRN("TSL2591 lost (%d)", ret);
	}
	return lux_to_decilux(ret, v.val1, v.val2);
}
