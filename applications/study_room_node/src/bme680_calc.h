/* BME680 calibration data and compensation (Bosch datasheet BST-BME680-DS001, integer formulas), plus the state JSON.
 * Pure C, host-testable. */
#ifndef BME680_CALC_H
#define BME680_CALC_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define BME680_CAL_A_REG 0x8A
#define BME680_CAL_A_LEN 23
#define BME680_CAL_B_REG 0xE1
#define BME680_CAL_B_LEN 14
#define BME680_CAL_LEN   (BME680_CAL_A_LEN + BME680_CAL_B_LEN)

struct bme680_cal {
	uint16_t t1, h1, h2, p1;
	int16_t t2, p2, p4, p5, p8, p9;
	int8_t t3, p3, p6, p7, h3, h4, h5, h7;
	uint8_t p10, h6;
};

struct bme680_raw {
	uint32_t t, p; /* 20 bit */
	uint16_t h;
};

struct bme680_val {
	int32_t t_centi;  /* 0.01 degC */
	int32_t rh_milli; /* 0.001 %RH, limited to 0..100 % */
	int32_t rh_free;  /* the same without the limits: shows how far off a stuck sensor is */
	uint32_t p_pa;    /* Pa */
};

/* b = the registers from BME680_CAL_A_REG and BME680_CAL_B_REG, one after the other. false: implausible (bus or chip fault) */
bool bme680_parse_cal(struct bme680_cal *c, const uint8_t b[BME680_CAL_LEN]);
/* The data registers 0x1F..0x26. false: a channel was not measured (reset value) */
bool bme680_parse_raw(struct bme680_raw *r, const uint8_t b[8]);
/* false: outside of what the sensor can measure */
bool bme680_calc(const struct bme680_cal *c, const struct bme680_raw *r, struct bme680_val *v);

/* The change since the last report is worth a report of its own: 0.3 degC, 2 %RH or 1 hPa */
bool bme680_moved(const struct bme680_val *a, const struct bme680_val *b);

struct state_in {
	const char *node, *fw;
	uint32_t uptime_s;
	uint32_t ts;   /* 0 = unknown, field omitted */
	int rssi;      /* 0 = unknown */
	uint32_t period_s;
	bool ok;       /* false: no values in the JSON */
	const char *diag; /* sensor state, letters/digits/_ only */
	struct bme680_val v;
};

/* Length, or -1 if it does not fit. */
int state_json(char *out, size_t cap, const struct state_in *in);

#endif
