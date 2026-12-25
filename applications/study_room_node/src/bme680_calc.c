#include "bme680_calc.h"

#include <stdio.h>

static uint16_t u16(const uint8_t *lsb)
{
	return (uint16_t)(lsb[0] | (uint16_t)lsb[1] << 8);
}

bool bme680_parse_cal(struct bme680_cal *c, const uint8_t b[BME680_CAL_LEN])
{
	const uint8_t *a = b;                    /* 0x8A.. */
	const uint8_t *e = b + BME680_CAL_A_LEN; /* 0xE1.. */

	c->t2 = (int16_t)u16(a);
	c->t3 = (int8_t)a[2];
	c->p1 = u16(a + 4);
	c->p2 = (int16_t)u16(a + 6);
	c->p3 = (int8_t)a[8];
	c->p4 = (int16_t)u16(a + 10);
	c->p5 = (int16_t)u16(a + 12);
	c->p7 = (int8_t)a[14];
	c->p6 = (int8_t)a[15];
	c->p8 = (int16_t)u16(a + 18);
	c->p9 = (int16_t)u16(a + 20);
	c->p10 = a[22];
	/* 0xE2 is shared: high nibble = low bits of h2, low nibble = low bits of h1 */
	c->h2 = (uint16_t)((uint16_t)e[0] << 4 | e[1] >> 4);
	c->h1 = (uint16_t)((uint16_t)e[2] << 4 | (e[1] & 0x0F));
	c->h3 = (int8_t)e[3];
	c->h4 = (int8_t)e[4];
	c->h5 = (int8_t)e[5];
	c->h6 = e[6];
	c->h7 = (int8_t)e[7];
	c->t1 = u16(e + 8);
	/* typical t1 ~26000, t2 ~26000, p1 ~36000, h1 ~800, h2 ~1000 */
	return c->t1 > 10000 && c->t1 < 50000 && c->t2 > 10000 && c->p1 > 10000 && c->p1 != 0xFFFF && c->h1 != 0 &&
	       c->h1 != 0xFFF && c->h2 != 0 && c->h2 != 0xFFF;
}

bool bme680_parse_raw(struct bme680_raw *r, const uint8_t b[8])
{
	r->p = (uint32_t)b[0] << 12 | (uint32_t)b[1] << 4 | b[2] >> 4;
	r->t = (uint32_t)b[3] << 12 | (uint32_t)b[4] << 4 | b[5] >> 4;
	r->h = (uint16_t)((uint16_t)b[6] << 8 | b[7]);
	return r->p != 0x80000 && r->t != 0x80000 && r->h != 0x8000;
}

bool bme680_calc(const struct bme680_cal *c, const struct bme680_raw *r, struct bme680_val *v)
{
	int64_t a, b, d;
	int32_t t_fine, t, v1, v2, v3, v4, v5, v6, p;

	a = ((int32_t)r->t >> 3) - ((int32_t)c->t1 << 1);
	b = (a * c->t2) >> 11;
	d = ((a >> 1) * (a >> 1)) >> 12;
	d = (d * ((int32_t)c->t3 * 16)) >> 14;
	t_fine = (int32_t)(b + d);
	t = (t_fine * 5 + 128) >> 8;
	v->t_centi = t;

	v1 = (t_fine >> 1) - 64000;
	v2 = ((((v1 >> 2) * (v1 >> 2)) >> 11) * c->p6) >> 2;
	v2 += (v1 * c->p5) * 2;
	v2 = (v2 >> 2) + (int32_t)c->p4 * 65536;
	v1 = (((((v1 >> 2) * (v1 >> 2)) >> 13) * ((int32_t)c->p3 * 32)) >> 3) + ((c->p2 * v1) >> 1);
	v1 >>= 18;
	v1 = ((32768 + v1) * (int32_t)c->p1) >> 15;
	if (v1 == 0) {
		return false;
	}
	p = 1048576 - (int32_t)r->p;
	p = (int32_t)((int64_t)(p - (v2 >> 12)) * 6250 / v1);
	v1 = (c->p9 * (((p >> 3) * (p >> 3)) >> 13)) >> 12;
	v2 = ((p >> 2) * c->p8) >> 13;
	v3 = (int32_t)(((int64_t)(p >> 8) * (p >> 8) * (p >> 8) * c->p10) >> 17);
	p += (v1 + v2 + v3 + (int32_t)c->p7 * 128) >> 4;
	v->p_pa = p > 0 ? (uint32_t)p : 0;

	v1 = (int32_t)r->h - (int32_t)c->h1 * 16 - (((t * c->h3) / 100) >> 1);
	v2 = (c->h2 * (((t * c->h4) / 100) + (((t * ((t * c->h5) / 100)) >> 6) / 100) + (1 << 14))) >> 10;
	v3 = v1 * v2;
	v4 = (((int32_t)c->h6 << 7) + ((t * c->h7) / 100)) >> 4;
	v5 = ((v3 >> 14) * (v3 >> 14)) >> 10;
	v6 = (v4 * v5) >> 1;
	v->rh_free = (int32_t)(((int64_t)((v3 + v6) >> 10) * 1000) >> 12);
	v->rh_milli = v->rh_free < 0 ? 0 : v->rh_free > 100000 ? 100000 : v->rh_free;

	return t >= -4000 && t <= 8500 && v->p_pa >= 30000 && v->p_pa <= 110000;
}

bool bme680_moved(const struct bme680_val *a, const struct bme680_val *b)
{
	int32_t t = a->t_centi - b->t_centi, h = a->rh_milli - b->rh_milli, p = (int32_t)a->p_pa - (int32_t)b->p_pa;

	return t >= 30 || t <= -30 || h >= 2000 || h <= -2000 || p >= 100 || p <= -100;
}

int state_json(char *out, size_t cap, const struct state_in *in)
{
	char ts[20] = "", env[80] = "";
	int32_t t = in->v.t_centi, rh = (in->v.rh_milli + 5) / 10;
	int n;

	if (in->ts != 0) {
		snprintf(ts, sizeof(ts), "\"ts\":%u,", (unsigned int)in->ts);
	}
	if (in->ok) {
		snprintf(env, sizeof(env), ",\"temp_c\":%s%d.%02d,\"humidity\":%d.%02d,\"pressure_hpa\":%u.%02u", t < 0 ? "-" : "",
			 (int)((t < 0 ? -t : t) / 100), (int)((t < 0 ? -t : t) % 100), (int)(rh / 100), (int)(rh % 100),
			 (unsigned int)(in->v.p_pa / 100), (unsigned int)(in->v.p_pa % 100));
	}
	n = snprintf(out, cap, "{\"node\":\"%s\",\"fw\":\"%s\",\"uptime_s\":%u,%s\"rssi\":%d,\"period_s\":%u,\"env\":{\"ok\":%s%s,\"diag\":\"%s\"}}",
		     in->node, in->fw, (unsigned int)in->uptime_s, ts, in->rssi, (unsigned int)in->period_s, in->ok ? "true" : "false", env,
		     in->diag);
	return n < 0 || (size_t)n >= cap ? -1 : n;
}
