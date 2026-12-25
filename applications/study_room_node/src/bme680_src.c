#include "bme680_src.h"

#include <stdio.h>
#include <string.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/util.h>

LOG_MODULE_REGISTER(bme680_src, LOG_LEVEL_INF);

#define REG_FIELD0    0x1D /* status, 0x1F: pressure, temperature, humidity */
#define REG_RES_HEAT0 0x5A
#define REG_GAS_WAIT0 0x64
#define REG_CTRL_GAS0 0x70
#define REG_CTRL_GAS1 0x71
#define REG_CTRL_HUM  0x72
#define REG_CTRL_MEAS 0x74
#define REG_CONFIG    0x75
#define REG_ID        0xD0
#define REG_RESET     0xE0
#define REG_VARIANT   0xF0 /* 0 = BME680, 1 = BME688 */
#define CHIP_ID       0x61
#define HEAT_TEMP     320 /* degC, Bosch's usual setting for VOCs */
#define HEAT_MS       150

#define OSRS_H 0x03 /* x4 */
#define OSRS_T 0x04 /* x8 */
#define OSRS_P 0x03 /* x4 */

static const struct device *const bus = DEVICE_DT_GET(DT_NODELABEL(bme_i2c));
static struct bme680_cal cal;
static uint8_t addr; /* 0 = not found */
static char diag[12] = "no_ack";

static int rd(uint8_t reg, uint8_t *b, size_t n)
{
	return i2c_write_read(bus, addr, &reg, 1, b, n);
}

static int wr(uint8_t reg, uint8_t v)
{
	uint8_t m[2] = { reg, v };

	return i2c_write(bus, m, 2, addr);
}

static void fail(const char *s)
{
	if (strcmp(s, diag) != 0) {
		LOG_WRN("BME680: %s", s);
	}
	snprintf(diag, sizeof(diag), "%s", s);
	addr = 0;
}

/* Nothing answered: tell a dead line, swapped wires and a chip on another address apart (in the log). */
static const struct gpio_dt_spec sda = GPIO_DT_SPEC_GET(DT_NODELABEL(bme_i2c), sda_gpios);
static const struct gpio_dt_spec scl = GPIO_DT_SPEC_GET(DT_NODELABEL(bme_i2c), scl_gpios);

static void put(const struct gpio_dt_spec *p, int v)
{
	gpio_pin_set_dt(p, v);
	k_busy_wait(10);
}

static bool probe(const struct gpio_dt_spec *d, const struct gpio_dt_spec *c, uint8_t a)
{
	uint8_t v = (uint8_t)(a << 1);
	bool ack;

	put(d, 1);
	put(c, 1);
	put(d, 0);
	put(c, 0);
	for (int i = 7; i >= 0; i--) {
		put(d, v >> i & 1);
		put(c, 1);
		put(c, 0);
	}
	put(d, 1);
	put(c, 1);
	ack = gpio_pin_get_dt(d) == 0;
	put(c, 0);
	put(d, 0);
	put(c, 1);
	put(d, 1);
	return ack;
}

static void bus_test(void)
{
	int d1, c1, d0, c0, x;

	put(&sda, 1);
	put(&scl, 1);
	d1 = gpio_pin_get_dt(&sda);
	c1 = gpio_pin_get_dt(&scl);
	put(&sda, 0);
	d0 = gpio_pin_get_dt(&sda);
	x = gpio_pin_get_dt(&scl); /* 0 = the lines touch each other */
	put(&sda, 1);
	put(&scl, 0);
	c0 = gpio_pin_get_dt(&scl);
	put(&scl, 1);
	LOG_INF("bus idle sda%d scl%d, driven low sda%d scl%d, scl while sda low %d", d1, c1, d0, c0, x);
	for (int swap = 0; swap < 2; swap++) {
		for (uint8_t a = 0x08; a < 0x78; a++) {
			if (swap ? probe(&scl, &sda, a) : probe(&sda, &scl, a)) {
				LOG_INF("0x%02x answers%s", a, swap ? " with SDA and SCL swapped" : "");
			}
		}
	}
	LOG_INF("scan done");
}

static bool find(void)
{
	uint8_t b[BME680_CAL_LEN], b2[BME680_CAL_LEN], id = 0, var = 0xff;
	char t[8];

	for (addr = 0x76; addr <= 0x77; addr++) {
		if (rd(REG_ID, &id, 1) == 0) {
			break;
		}
	}
	if (addr > 0x77) {
		bus_test();
		(void)i2c_recover_bus(bus);
		fail("no_ack");
		return false;
	}
	if (id != CHIP_ID) {
		snprintf(t, sizeof(t), "id_%02X", id);
		fail(t);
		return false;
	}
	(void)wr(REG_RESET, 0xB6);
	k_msleep(10);
	(void)rd(REG_VARIANT, &var, 1);
	/* read twice: one flipped bit in here would falsify every value */
	if (rd(BME680_CAL_A_REG, b, BME680_CAL_A_LEN) != 0 || rd(BME680_CAL_B_REG, b + BME680_CAL_A_LEN, BME680_CAL_B_LEN) != 0 ||
	    rd(BME680_CAL_C_REG, b + BME680_CAL_LEN - BME680_CAL_C_LEN, BME680_CAL_C_LEN) != 0 ||
	    rd(BME680_CAL_A_REG, b2, BME680_CAL_A_LEN) != 0 || rd(BME680_CAL_B_REG, b2 + BME680_CAL_A_LEN, BME680_CAL_B_LEN) != 0 ||
	    rd(BME680_CAL_C_REG, b2 + BME680_CAL_LEN - BME680_CAL_C_LEN, BME680_CAL_C_LEN) != 0 ||
	    memcmp(b, b2, sizeof(b)) != 0 || !bme680_parse_cal(&cal, b)) {
		fail("bad_cal");
		return false;
	}
	LOG_INF("BME680 at 0x%02x, variant %u", addr, var);
	LOG_INF("cal h %u %u %d %d %d %u %d, t %u %d %d", cal.h1, cal.h2, cal.h3, cal.h4, cal.h5, cal.h6, cal.h7, cal.t1, cal.t2, cal.t3);
	return true;
}

static bool measure(struct bme680_raw *r, uint32_t *gas_ohm)
{
	uint8_t b[15], hum = OSRS_H;
	bool gas = gas_ohm != NULL;

	/* 0x08 = gas heater off, 0x10 = gas conversion after the others; humidity oversampling takes effect with the write to CTRL_MEAS */
	if (wr(REG_CTRL_GAS0, gas ? 0 : 0x08) != 0 || wr(REG_CTRL_GAS1, gas ? 0x10 : 0) != 0 ||
	    (gas && (wr(REG_RES_HEAT0, bme680_res_heat(&cal, HEAT_TEMP)) != 0 || wr(REG_GAS_WAIT0, bme680_gas_wait(HEAT_MS)) != 0)) ||
	    wr(REG_CONFIG, 0) != 0 || wr(REG_CTRL_HUM, OSRS_H) != 0 ||
	    wr(REG_CTRL_MEAS, OSRS_T << 5 | OSRS_P << 2 | 1) != 0) {
		fail("no_ack");
		return false;
	}
	for (int i = 0; i < (gas ? 50 : 20) && hum != 0; i++) {
		k_msleep(10);
		if (rd(REG_FIELD0, b, sizeof(b)) != 0) {
			fail("no_ack");
			return false;
		}
		if (b[0] & 0x80) {
			if (!bme680_parse_raw(r, b + 2)) {
				break;
			}
			if (gas) {
				*gas_ohm = bme680_gas(&cal, b + 13);
			}
			return true;
		}
		if (gas) {
			(void)rd(REG_CTRL_HUM, &hum, 1); /* 0 = the chip has restarted: supply too weak for the heater */
		}
	}
	if (gas) {
		LOG_WRN("gas: %s", hum == 0 ? "the heater makes the sensor restart, check its supply" : "timeout");
	}
	fail("timeout");
	return false;
}

bool bme680_src_read(struct bme680_val *v, uint32_t *gas_ohm)
{
	struct bme680_raw r;

	if (gas_ohm != NULL) {
		*gas_ohm = 0;
	}
	if (!device_is_ready(bus) || (addr == 0 && !find()) ||
	    /* the other values must not depend on the gas sensor */
	    (!measure(&r, gas_ohm) && (gas_ohm == NULL || !find() || !measure(&r, NULL)))) {
		return false;
	}
	if (!bme680_calc(&cal, &r, v)) {
		fail("range");
		return false;
	}
	LOG_INF("raw t %u p %u h %u -> %d cC, %u Pa, rh %d m%%", (unsigned int)r.t, (unsigned int)r.p, r.h, v->t_centi, (unsigned int)v->p_pa,
		v->rh_free);
	if (gas_ohm != NULL) {
		LOG_INF("gas %u ohm", (unsigned int)*gas_ohm);
	}
	snprintf(diag, sizeof(diag), v->rh_free >= 100000 || v->rh_free <= 0 ? "rh_stuck" : "ok");
	return true;
}

const char *bme680_src_diag(void)
{
	return diag;
}
