/*
 * TSL2591 on I2C0 (RIIC0), deferred init so that a missing sensor at boot is no error:
 * the Zephyr driver is only initialised after a raw ID-register probe succeeded.
 * A failed/old driver init is reset by clearing the device state, so hot-plug works.
 *
 * All I2C traffic runs in a low-priority worker thread: the Zephyr v4.4.0 RX RIIC driver
 * (DTC mode) spins while the bus is busy and waits for the end interrupt without timeout,
 * so a wrong pin, a missing pull-up or a held line would otherwise hang main() before
 * Wi-Fi (seen on the board 2026-12-20). The public calls only read the worker's results.
 */
#include <errno.h>
#include <stdio.h>
#include <zephyr/device.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/drivers/sensor/tsl2591.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/sys_io.h>

#include "app.h"
#include "lux_logic.h"
#include "lux_src.h"

LOG_MODULE_DECLARE(app);

#define TSL_NODE DT_NODELABEL(tsl2591)

#define TSL_CMD_ID 0xA0 /* command | normal | register 0x12 */
#define TSL_ID_REG 0x12
#define TSL_ID_VAL 0x50

#define LUX_READ_MS   1000
#define BUS_HUNG_MS   5000
#define P1_PIDR       0x0008C041u /* port 1 input data: P16 = SCL0 bit 6, P17 = SDA0 bit 7 */
#define LUX_STACK     1024
#define LUX_PRIO      K_LOWEST_APPLICATION_THREAD_PRIO

enum diag {
	DIAG_NONE, /* not probed yet */
	DIAG_OK,
	DIAG_NO_ACK,
	DIAG_BAD_ID,
	DIAG_INIT_FAIL,
};

static const struct device *const tsl = DEVICE_DT_GET(TSL_NODE);
static const struct i2c_dt_spec tsl_i2c = I2C_DT_SPEC_GET(TSL_NODE);

/* written by the worker, read by main */
static atomic_t present;
static atomic_t last_dl = ATOMIC_INIT(LUX_NA);
static atomic_t diag = ATOMIC_INIT(DIAG_NONE);
static atomic_t bad_id;
static atomic_t probe_req;
static int64_t volatile busy_since_ms; /* 0 = no I2C call in progress */

/* worker only */
static int64_t ready_at_ms;
static int64_t next_probe_ms;

K_THREAD_STACK_DEFINE(lux_stack, LUX_STACK);
static struct k_thread lux_thread;
static bool started;
static char diag_buf[32];

static void busy(bool on)
{
	busy_since_ms = on ? k_uptime_get() : 0;
	if (on && busy_since_ms == 0) {
		busy_since_ms = 1;
	}
}

static bool probe(void)
{
	uint8_t cmd = TSL_CMD_ID | TSL_ID_REG;
	uint8_t id = 0;
	struct sensor_value v;
	bool ok = false;

	if (!i2c_is_ready_dt(&tsl_i2c)) {
		atomic_set(&diag, DIAG_INIT_FAIL);
		return false;
	}
	busy(true);
	if (i2c_write_read_dt(&tsl_i2c, &cmd, 1, &id, 1) != 0) {
		atomic_set(&diag, DIAG_NO_ACK);
		goto out;
	}
	if (id != TSL_ID_VAL) {
		atomic_set(&bad_id, id);
		atomic_set(&diag, DIAG_BAD_ID);
		goto out;
	}
	/* allow a second init after unplug/replug or after a failed one */
	tsl->state->initialized = false;
	tsl->state->init_res = 0;
	v.val1 = TSL2591_SENSOR_GAIN_MED;
	v.val2 = 0;
	if (device_init(tsl) != 0 ||
	    sensor_attr_set(tsl, SENSOR_CHAN_ALL, (enum sensor_attribute)SENSOR_ATTR_GAIN_MODE,
			    &v) != 0) {
		atomic_set(&diag, DIAG_INIT_FAIL);
		goto out;
	}
	v.val1 = APP_LUX_INTEGRATION_MS;
	if (sensor_attr_set(tsl, SENSOR_CHAN_ALL,
			    (enum sensor_attribute)SENSOR_ATTR_INTEGRATION_TIME, &v) != 0) {
		atomic_set(&diag, DIAG_INIT_FAIL);
		goto out;
	}
	ready_at_ms = k_uptime_get() + 3 * APP_LUX_INTEGRATION_MS;
	atomic_set(&diag, DIAG_OK);
	ok = true;
out:
	busy(false);
	return ok;
}

static void read_once(void)
{
	struct sensor_value v = {0};
	int ret;

	if (k_uptime_get() < ready_at_ms) {
		return;
	}
	busy(true);
	ret = sensor_sample_fetch_chan(tsl, SENSOR_CHAN_ALL);
	if (ret == 0) {
		ret = sensor_channel_get(tsl, SENSOR_CHAN_ALL, &v);
	}
	busy(false);
	if (ret != 0 && ret != -EOVERFLOW) {
		/* bus error: sensor unplugged or reset, probe again later */
		atomic_set(&present, 0);
		atomic_set(&diag, DIAG_NO_ACK);
		next_probe_ms = k_uptime_get() + APP_LUX_REPROBE_MS;
		LOG_WRN("TSL2591 lost (%d)", ret);
	}
	atomic_set(&last_dl, lux_to_decilux(ret, v.val1, v.val2));
}

static void lux_worker(void *a, void *b, void *c)
{
	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);

	for (;;) {
		int64_t now = k_uptime_get();

		if (!atomic_get(&present)) {
			atomic_set(&last_dl, LUX_NA);
			if (atomic_cas(&probe_req, 1, 0) || now >= next_probe_ms) {
				next_probe_ms = now + APP_LUX_REPROBE_MS;
				if (probe()) {
					atomic_set(&present, 1);
					LOG_INF("TSL2591 found");
				}
			}
		} else {
			read_once();
		}
		k_msleep(atomic_get(&present) ? LUX_READ_MS : 200);
	}
}

bool lux_src_init(void)
{
	if (!started) {
		started = true;
		next_probe_ms = 0;
		k_thread_create(&lux_thread, lux_stack, K_THREAD_STACK_SIZEOF(lux_stack),
				lux_worker, NULL, NULL, NULL, LUX_PRIO, 0, K_NO_WAIT);
		k_thread_name_set(&lux_thread, "lux");
	}
	return atomic_get(&present) != 0;
}

bool lux_src_probe_now(void)
{
	if (!atomic_get(&present)) {
		atomic_set(&probe_req, 1);
	}
	return atomic_get(&present) != 0;
}

int lux_src_read_dl(void)
{
	return (int)atomic_get(&last_dl);
}

const char *lux_src_diag(void)
{
	uint8_t pidr = sys_read8(P1_PIDR);
	int64_t since = busy_since_ms;
	const char *what;
	char idbuf[8];

	if (since != 0 && k_uptime_get() - since > BUS_HUNG_MS) {
		what = "bus_hung";
	} else {
		switch (atomic_get(&diag)) {
		case DIAG_OK:
			what = "ok";
			break;
		case DIAG_NO_ACK:
			what = "no_ack";
			break;
		case DIAG_BAD_ID:
			snprintf(idbuf, sizeof(idbuf), "id_0x%02x", (unsigned int)atomic_get(&bad_id));
			what = idbuf;
			break;
		case DIAG_INIT_FAIL:
			what = "init_fail";
			break;
		default:
			what = "probing";
			break;
		}
	}
	snprintf(diag_buf, sizeof(diag_buf), "%s sda%d scl%d", what, (pidr >> 7) & 1,
		 (pidr >> 6) & 1);
	return diag_buf;
}
