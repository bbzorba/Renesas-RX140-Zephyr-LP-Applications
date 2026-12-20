/* Pure gas-sensor logic (no Zephyr dependency, host-testable): divider scaling,
 * moving average, warm-up / alarm / hysteresis / acknowledge state machine, state JSON. */
#ifndef GAS_LOGIC_H
#define GAS_LOGIC_H

#include <stddef.h>
#include <stdint.h>

#define GAS_AVG_N 8

/* raw S12AD count (0..4095) -> mV at the pin, vref in mV (3300 for AVCC0). */
int gas_raw_to_mv(uint32_t raw, uint32_t vref_mv);

/* mV at the ADC pin -> mV at the module AO (undo the divider). Returns -1 on bad args. */
int gas_scale_mv(int adc_mv, uint32_t top_ohm, uint32_t bottom_ohm);

struct gas_avg {
	int32_t buf[GAS_AVG_N];
	int32_t sum;
	uint8_t n;
	uint8_t idx;
};

void gas_avg_init(struct gas_avg *a);
int gas_avg_push(struct gas_avg *a, int32_t v); /* returns the new average */

struct gas {
	struct gas_avg avg;
	uint32_t warmup_s;
	int alarm_mv;
	int hyst_mv;
	int mv;      /* reported value, -1 = read error */
	uint8_t alarm;
	uint8_t warmup;
	uint8_t ack;
};

void gas_init(struct gas *g, uint32_t warmup_s, int alarm_mv, int hyst_mv);

/* module_mv < 0: ADC read failed. Returns 1 if the alarm state changed (publish at once). */
int gas_sample(struct gas *g, uint32_t uptime_s, int module_mv);

/* SW1 press. Only has an effect while the alarm is set. Returns 1 if "ack" changed. */
int gas_ack(struct gas *g);

struct gas_json_in {
	const char *node;
	const char *fw;
	uint32_t uptime_s;
	uint32_t ts; /* 0 = unknown, field omitted */
	int rssi;
	uint32_t sw1;
	const struct gas *g;
	int lux_enabled; /* 1: append "lux" */
	int lux_dl;      /* deci-lux, LUX_NA (-1) = N/A */
	const char *lux_diag; /* NULL = omitted, else "lux_diag":"..." (I2C/sensor state) */
};

/* Returns the length, or -1 if it does not fit (buffer is then not usable). */
int gas_build_json(char *out, size_t cap, const struct gas_json_in *in);

#endif
