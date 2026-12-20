#include "gas_logic.h"
#include "lux_logic.h"

#include <stdio.h>

int gas_raw_to_mv(uint32_t raw, uint32_t vref_mv)
{
	if (raw > 4095U) {
		raw = 4095U;
	}
	return (int)(((uint64_t)raw * vref_mv + 2047U) / 4095U);
}

int gas_scale_mv(int adc_mv, uint32_t top_ohm, uint32_t bottom_ohm)
{
	if (adc_mv < 0 || bottom_ohm == 0U || top_ohm > 10000000U || bottom_ohm > 10000000U) {
		return -1;
	}
	return (int)(((uint64_t)adc_mv * (top_ohm + bottom_ohm) + bottom_ohm / 2U) / bottom_ohm);
}

void gas_avg_init(struct gas_avg *a)
{
	*a = (struct gas_avg){0};
}

int gas_avg_push(struct gas_avg *a, int32_t v)
{
	if (a->n == GAS_AVG_N) {
		a->sum -= a->buf[a->idx];
	} else {
		a->n++;
	}
	a->buf[a->idx] = v;
	a->sum += v;
	a->idx = (uint8_t)((a->idx + 1U) % GAS_AVG_N);
	return (int)(a->sum / a->n);
}

void gas_init(struct gas *g, uint32_t warmup_s, int alarm_mv, int hyst_mv)
{
	*g = (struct gas){0};
	gas_avg_init(&g->avg);
	g->warmup_s = warmup_s;
	g->alarm_mv = alarm_mv;
	g->hyst_mv = hyst_mv;
	g->mv = -1;
	g->warmup = warmup_s > 0U ? 1U : 0U;
}

int gas_sample(struct gas *g, uint32_t uptime_s, int module_mv)
{
	uint8_t was = g->alarm;

	g->warmup = uptime_s < g->warmup_s ? 1U : 0U;
	if (module_mv < 0) {
		g->mv = -1;
		g->alarm = 0;
		g->ack = 0;
		return was != 0U;
	}
	g->mv = gas_avg_push(&g->avg, module_mv);
	if (g->warmup) {
		g->alarm = 0;
	} else if (!g->alarm && g->mv >= g->alarm_mv) {
		g->alarm = 1;
	} else if (g->alarm && g->mv < g->alarm_mv - g->hyst_mv) {
		g->alarm = 0;
	}
	if (!g->alarm) {
		g->ack = 0;
	}
	return was != g->alarm;
}

int gas_ack(struct gas *g)
{
	if (!g->alarm || g->ack) {
		return 0;
	}
	g->ack = 1;
	return 1;
}

int gas_build_json(char *out, size_t cap, const struct gas_json_in *in)
{
	int n = snprintf(out, cap, "{\"node\":\"%s\",\"fw\":\"%s\",\"uptime_s\":%u,", in->node,
			 in->fw, (unsigned int)in->uptime_s);

	if (n < 0 || (size_t)n >= cap) {
		return -1;
	}
	if (in->ts != 0U) {
		int m = snprintf(out + n, cap - (size_t)n, "\"ts\":%u,", (unsigned int)in->ts);

		if (m < 0 || (size_t)m >= cap - (size_t)n) {
			return -1;
		}
		n += m;
	}
	{
		int m = snprintf(out + n, cap - (size_t)n,
				 "\"rssi\":%d,\"gas_mv\":%d,\"gas_alarm\":%d,\"warmup\":%d,"
				 "\"ack\":%d,\"sw1\":%u",
				 in->rssi, in->g->mv, in->g->alarm ? 1 : 0, in->g->warmup ? 1 : 0,
				 in->g->ack ? 1 : 0, (unsigned int)in->sw1);

		if (m < 0 || (size_t)m >= cap - (size_t)n) {
			return -1;
		}
		n += m;
	}
	if (in->lux_enabled) {
		int m;

		if ((size_t)n + 1 >= cap) {
			return -1;
		}
		out[n++] = ',';
		m = lux_json_member(out + n, cap - (size_t)n, in->lux_dl);
		if (m < 0) {
			return -1;
		}
		n += m;
		if (in->lux_diag != NULL) {
			m = snprintf(out + n, cap - (size_t)n, ",\"lux_diag\":\"%s\"", in->lux_diag);
			if (m < 0 || (size_t)m >= cap - (size_t)n) {
				return -1;
			}
			n += m;
		}
	}
	if ((size_t)n + 2 > cap) {
		return -1;
	}
	out[n++] = '}';
	out[n] = '\0';
	return n;
}
