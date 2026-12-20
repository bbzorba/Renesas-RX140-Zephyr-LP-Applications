/*
 * tsl2591_serial: read the TSL2591 light sensor once a second and print it on the console
 * UART (uart5 = Pmod 1, PA4 TXD5 / PA3 RXD5, 115200 8N1). No Wi-Fi/MQTT.
 *
 * The FPB-RX140 USB port is the on-board E2 Lite debugger only (no virtual COM port), so the
 * console needs a 3.3 V USB-UART adapter on Pmod 1. Without one, the LEDs show the state:
 *   LED1 blinks (4 Hz)        light above LUX_BLINK_THRESHOLD
 *   LED1 off                  light below the threshold
 *   LED2 short flash each 1 s firmware alive, sensor read OK
 *   LED2 steady on            TSL2591 not found / read error
 *   LED1 3 quick blinks       at boot: main() reached
 */
#include <errno.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/drivers/sensor/tsl2591.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#define TSL_NODE            DT_NODELABEL(tsl2591)
#define TSL_ADDR            0x29
#define TSL_CMD             0xA0 /* command bit + normal operation */
#define TSL_ID_REG          0x12
#define TSL_ID_VAL          0x50
#define INTEGRATION_MS      100
#define TICK_MS             125  /* LED1 blink half-period (4 Hz) */
#define TICKS_PER_READ      8    /* one reading per second */
#define LUX_BLINK_THRESHOLD 300  /* lux; a phone torch on the sensor is well above this */

static const struct device *const tsl = DEVICE_DT_GET(TSL_NODE);
static const struct device *const i2c = DEVICE_DT_GET(DT_BUS(TSL_NODE));
static const struct gpio_dt_spec led_lux = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
static const struct gpio_dt_spec led_stat = GPIO_DT_SPEC_GET(DT_ALIAS(led1), gpios);

static void bus_scan(void)
{
	uint8_t dummy;
	int n = 0;

	printk("I2C0 scan:");
	for (uint8_t a = 0x08; a < 0x78; a++) {
		struct i2c_msg msg = {.buf = &dummy, .len = 1, .flags = I2C_MSG_READ | I2C_MSG_STOP};

		if (i2c_transfer(i2c, &msg, 1, a) == 0) {
			printk(" 0x%02x", a);
			n++;
		}
	}
	printk(n ? "\n" : " no device answered (check SDA P17 / SCL P16, VIN, GND)\n");
}

static bool sensor_start(void)
{
	uint8_t cmd = TSL_CMD | TSL_ID_REG;
	uint8_t id = 0;
	struct sensor_value v = {0};

	if (i2c_write_read(i2c, TSL_ADDR, &cmd, 1, &id, 1) != 0) {
		return false;
	}
	if (id != TSL_ID_VAL) {
		printk("0x29 answered with ID 0x%02x (TSL2591 = 0x50)\n", id);
		return false;
	}
	/* allow a new init after a failed one or a replug */
	tsl->state->initialized = false;
	tsl->state->init_res = 0;
	if (device_init(tsl) != 0) {
		return false;
	}
	v.val1 = TSL2591_SENSOR_GAIN_MED;
	sensor_attr_set(tsl, SENSOR_CHAN_ALL, (enum sensor_attribute)SENSOR_ATTR_GAIN_MODE, &v);
	v.val1 = INTEGRATION_MS;
	sensor_attr_set(tsl, SENSOR_CHAN_ALL, (enum sensor_attribute)SENSOR_ATTR_INTEGRATION_TIME,
			&v);
	return true;
}

/* returns true when a lux value was read; *above = lux > threshold */
static bool read_once(bool *present, bool *above)
{
	struct sensor_value lux = {0}, vis = {0}, ir = {0};
	int ret;

	if (!*present) {
		*present = sensor_start();
		printk(*present ? "TSL2591 found (ID 0x50), threshold %d lux\n"
				: "TSL2591 not found at 0x29, retry in 1 s\n",
		       LUX_BLINK_THRESHOLD);
		return false; /* first integration not done yet */
	}
	ret = sensor_sample_fetch_chan(tsl, SENSOR_CHAN_ALL);
	if (ret == -EOVERFLOW) {
		printk("lux=saturated (very bright)\n");
		*above = true;
		return true;
	}
	if (ret != 0) {
		printk("read error %d, sensor lost\n", ret);
		*present = false;
		return false;
	}
	sensor_channel_get(tsl, SENSOR_CHAN_ALL, &lux);
	sensor_channel_get(tsl, SENSOR_CHAN_LIGHT, &vis);
	sensor_channel_get(tsl, SENSOR_CHAN_IR, &ir);
	*above = lux.val1 >= LUX_BLINK_THRESHOLD;
	printk("lux=%d.%03d  visible=%d  ir=%d%s\n", lux.val1, lux.val2 / 1000, vis.val1, ir.val1,
	       *above ? "  > threshold, LED1 blinking" : "");
	return true;
}

int main(void)
{
	bool present = false, above = false, ok = false;
	uint32_t tick = 0;

	gpio_pin_configure_dt(&led_lux, GPIO_OUTPUT);
	gpio_pin_configure_dt(&led_stat, GPIO_OUTPUT);
	gpio_pin_set_dt(&led_lux, 0);
	gpio_pin_set_dt(&led_stat, 0);
	/* boot sign: LED1 3 quick blinks = main() reached */
	for (int i = 0; i < 6; i++) {
		gpio_pin_toggle_dt(&led_lux);
		k_msleep(100);
	}
	printk("\n*** tsl2591_serial 1.1.0: TSL2591 lux on uart5, LED1 blinks above %d lux ***\n",
	       LUX_BLINK_THRESHOLD);

	if (device_is_ready(i2c)) {
		bus_scan();
	} else {
		printk("i2c0 not ready\n");
	}

	while (1) {
		if ((tick % TICKS_PER_READ) == 0) {
			ok = read_once(&present, &above);
			if (!ok && !present) {
				above = false;
			}
			/* LED2: short flash = alive + sensor OK, steady = sensor missing */
			gpio_pin_set_dt(&led_stat, 1);
		} else if (present) {
			gpio_pin_set_dt(&led_stat, 0);
		}
		gpio_pin_set_dt(&led_lux, above ? (tick & 1) : 0);
		tick++;
		k_msleep(TICK_MS);
	}
	return 0;
}
