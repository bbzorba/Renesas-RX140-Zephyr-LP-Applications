#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bme680_calc.h"
#include "hist.h"
#include "log_ring.h"

static int fails, checks;

#define CHECK(c)                                                                                   \
	do {                                                                                       \
		checks++;                                                                          \
		if (!(c)) {                                                                        \
			fails++;                                                                   \
			printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c);                        \
		}                                                                                  \
	} while (0)

/* Bosch's floating point formulas as the reference */
static void ref(const struct bme680_cal *c, const struct bme680_raw *r, double *t, double *p, double *h)
{
	double a = (r->t / 16384.0 - c->t1 / 1024.0) * c->t2;
	double b = r->t / 131072.0 - c->t1 / 8192.0;
	double tf = a + b * b * c->t3 * 16.0, v1, v2, v3, v4;

	*t = tf / 5120.0;
	v1 = tf / 2.0 - 64000.0;
	v2 = v1 * v1 * c->p6 / 131072.0;
	v2 += v1 * c->p5 * 2.0;
	v2 = v2 / 4.0 + c->p4 * 65536.0;
	v1 = (c->p3 * v1 * v1 / 16384.0 + c->p2 * v1) / 524288.0;
	v1 = (1.0 + v1 / 32768.0) * c->p1;
	*p = (1048576.0 - r->p - v2 / 4096.0) * 6250.0 / v1;
	v1 = c->p9 * *p * *p / 2147483648.0;
	v2 = *p * (c->p8 / 32768.0);
	v3 = (*p / 256.0) * (*p / 256.0) * (*p / 256.0) * (c->p10 / 131072.0);
	*p += (v1 + v2 + v3 + c->p7 * 128.0) / 16.0;
	v1 = r->h - (c->h1 * 16.0 + c->h3 / 2.0 * *t);
	v2 = v1 * (c->h2 / 262144.0 * (1.0 + c->h4 / 16384.0 * *t + c->h5 / 1048576.0 * *t * *t));
	v3 = c->h6 / 16384.0;
	v4 = c->h7 / 2097152.0;
	*h = v2 + (v3 + v4 * *t) * v2 * v2;
}

static int in(int lo, int hi)
{
	return lo + rand() % (hi - lo + 1);
}

static void t_bme(void)
{
	/* registers of a typical chip: t1 26125 t2 26370 t3 3, h1 763 h2 1021 h3 0 h4 45 h5 20 h6 120 h7 -100 */
	uint8_t b[BME680_CAL_LEN] = { 0x02, 0x67, 3, 0, 0x5C, 0x8E, 0x5A, 0xD7, 88, 0, 0xC4, 0x1C, 0x9F, 0xFF, 45, 30, 0, 0,
				      0x20, 0xF5, 0x2A, 0xF3, 30, 0x3F, 0xDB, 0x2F, 0, 45, 20, 120, 0x9C, 0x0D, 0x66 };
	uint8_t d[8] = { 0x58, 0x11, 0x20, 0x77, 0xAB, 0xC0, 0x50, 0x12 };
	struct bme680_cal c;
	struct bme680_raw r;
	struct bme680_val v;
	double t, p, h, et = 0, ep = 0, eh = 0;
	int n = 0;

	CHECK(bme680_parse_cal(&c, b));
	CHECK(c.t1 == 26125 && c.t2 == 26370 && c.t3 == 3 && c.p1 == 36444 && c.p2 == -10406 && c.p5 == -97);
	CHECK(c.h1 == 763 && c.h2 == 1021 && c.h3 == 0 && c.h4 == 45 && c.h5 == 20 && c.h6 == 120 && c.h7 == -100);
	CHECK(bme680_parse_raw(&r, d) && r.p == 0x58112 && r.t == 0x77ABC && r.h == 0x5012);
	d[6] = 0x80;
	d[7] = 0;
	CHECK(!bme680_parse_raw(&r, d)); /* humidity was not measured */
	memset(b, 0, sizeof(b));
	CHECK(!bme680_parse_cal(&c, b)); /* what a silent I2C driver returns */
	memset(b, 0xff, sizeof(b));
	CHECK(!bme680_parse_cal(&c, b));

	srand(1);
	for (int i = 0; i < 200000; i++) {
		c = (struct bme680_cal){ .t1 = in(25500, 26800), .t2 = in(25800, 26900), .t3 = 3, .p1 = in(34000, 38500),
					 .p2 = in(-10800, -10000), .p3 = 88, .p4 = in(4000, 11000), .p5 = in(-250, 100), .p6 = 30,
					 .p7 = in(20, 60), .p8 = in(-6000, 1000), .p9 = in(-4500, -1000), .p10 = 30, .h1 = in(600, 900),
					 .h2 = in(950, 1100), .h3 = 0, .h4 = 45, .h5 = 20, .h6 = 120, .h7 = -100 };
		r = (struct bme680_raw){ .t = in(400000, 560000), .p = in(250000, 480000), .h = in(10000, 40000) };
		ref(&c, &r, &t, &p, &h);
		if (!bme680_calc(&c, &r, &v) || p < 31000 || p > 109000) {
			continue;
		}
		n++;
		et = fmax(et, fabs(t - v.t_centi / 100.0));
		ep = fmax(ep, fabs(p - v.p_pa));
		eh = fmax(eh, fabs(h - v.rh_free / 1000.0));
		CHECK(v.rh_milli >= 0 && v.rh_milli <= 100000);
	}
	printf("%d random chips: max error %.3f K, %.1f Pa, %.3f %%RH\n", n, et, ep, eh);
	CHECK(n > 10000 && et < 0.03 && ep < 40 && eh < 0.4);
}

/* against Bosch's floating point formulas (BME68x driver) */
static void t_gas(void)
{
	static const double k1[16] = { 0, 0, 0, 0, 0, -1, 0, -.8, 0, 0, -.2, -.5, 0, -1, 0, 0 };
	static const double k2[16] = { 0, 0, 0, 0, .1, .7, 0, -.8, -.1, 0, 0, 0, 0, 0, 0, 0 };
	double worst = 0, worst_h = 0;

	for (int sw = -8; sw < 8; sw++) {
		for (int range = 0; range < 16; range++) {
			for (int adc = 0; adc < 1024; adc++) {
				struct bme680_cal c = { .range_sw_err = (int8_t)sw };
				uint8_t b[2] = { (uint8_t)(adc >> 2), (uint8_t)((adc & 3) << 6 | 0x30 | range) };
				double v = (1340.0 + 5 * sw) * (1 + k1[range] / 100);
				double ref = 1 / ((1 + k2[range] / 100) * 0.000000125 * (1 << range) * ((adc - 512) / v + 1));
				double e = fabs(bme680_gas(&c, b) - ref);

				worst = fmax(worst, fmin(e, e / ref)); /* 1 ohm or relative */
				b[1] &= 0xEF;
				CHECK(bme680_gas(&c, b) == 0); /* plate not hot enough */
				b[1] = (uint8_t)((b[1] & 0xCF) | 0x10);
				CHECK(bme680_gas(&c, b) == 0); /* no gas reading */
			}
		}
	}
	for (int i = 0; i < 100000; i++) {
		struct bme680_cal c = { .gh1 = (int8_t)(rand() % 60 - 40), .gh2 = (int16_t)(rand() % 20000 - 20000), .gh3 = (int8_t)(rand() % 40),
					.res_heat_val = (int8_t)(rand() % 100 - 50), .res_heat_range = (uint8_t)(rand() % 4) };
		double v4 = (c.gh1 / 16.0 + 49) * (1 + (c.gh2 / 32768.0 * 0.0005 + 0.00235) * 320);
		double ref = 3.4 * ((v4 + c.gh3 / 1024.0 * 25) * (4.0 / (4 + c.res_heat_range)) / (1 + c.res_heat_val * 0.002) - 25);

		if (ref > 1 && ref < 254) {
			worst_h = fmax(worst_h, fabs(bme680_res_heat(&c, 320) - ref));
		}
	}
	printf("gas: max error %.4f %%, heater setting %.2f steps\n", worst * 100, worst_h);
	CHECK(worst < 0.01 && worst_h < 1.5);
	CHECK(bme680_gas_wait(150) == 0x65 && bme680_gas_wait(63) == 63 && bme680_gas_wait(64) == 0x50 && bme680_gas_wait(100000) == 0xFF);

	uint8_t b[BME680_CAL_LEN] = { 0 };
	struct bme680_cal c;

	b[BME680_CAL_A_LEN + 10] = 0x18; /* 0xEB.. */
	b[BME680_CAL_A_LEN + 11] = 0xD9;
	b[BME680_CAL_A_LEN + 12] = 0xE1;
	b[BME680_CAL_A_LEN + 13] = 0x12;
	b[BME680_CAL_LEN - 5] = 0x2E; /* 0x00, 0x02, 0x04 */
	b[BME680_CAL_LEN - 3] = 0x1F;
	b[BME680_CAL_LEN - 1] = 0xF3;
	(void)bme680_parse_cal(&c, b);
	CHECK(c.gh2 == -9960 && c.gh1 == -31 && c.gh3 == 18 && c.res_heat_val == 46 && c.res_heat_range == 1 && c.range_sw_err == -1);
}

static void t_moved(void)
{
	const struct bme680_val a = { .t_centi = 2350, .rh_milli = 53000, .p_pa = 96370 };
	struct bme680_val b = a;

	CHECK(!bme680_moved(&a, &b));
	b.t_centi = 2379;
	b.rh_milli = 51001;
	b.p_pa = 96469;
	CHECK(!bme680_moved(&a, &b) && !bme680_moved(&b, &a));
	b.t_centi = 2380;
	CHECK(bme680_moved(&a, &b) && bme680_moved(&b, &a));
	b = a;
	b.rh_milli = 55000;
	CHECK(bme680_moved(&a, &b) && bme680_moved(&b, &a));
	b = a;
	b.p_pa = 96270;
	CHECK(bme680_moved(&a, &b) && bme680_moved(&b, &a));
}

static void t_json(void)
{
	char b[280];
	struct state_in s = { .node = "study_room", .fw = "2.0.0", .uptime_s = 77, .rssi = -57, .period_s = 60, .ok = true, .diag = "ok",
			      .v = { .t_centi = 2205, .rh_milli = 45678, .p_pa = 95907 } };
	int n = state_json(b, sizeof(b), &s);

	CHECK(n == (int)strlen(b));
	CHECK(strcmp(b, "{\"node\":\"study_room\",\"fw\":\"2.0.0\",\"uptime_s\":77,\"rssi\":-57,\"period_s\":60,"
			"\"env\":{\"ok\":true,\"temp_c\":22.05,\"humidity\":45.68,\"pressure_hpa\":959.07,\"diag\":\"ok\"}}") == 0);
	s.v.t_centi = -5;
	s.ts = 1797681600U;
	CHECK(state_json(b, sizeof(b), &s) > 0 && strstr(b, "\"temp_c\":-0.05,") && strstr(b, "\"ts\":1797681600,\"rssi\""));
	s.ok = false;
	s.diag = "no_ack";
	CHECK(state_json(b, sizeof(b), &s) > 0 && strstr(b, "\"env\":{\"ok\":false,\"diag\":\"no_ack\"}}"));
	CHECK(state_json(b, 40, &s) == -1);
	s.gas_ohm = 123456;
	CHECK(state_json(b, sizeof(b), &s) > 0 && !strstr(b, "gas_kohm")); /* not without the others */
	s.ok = true;
	CHECK(state_json(b, sizeof(b), &s) > 0 && strstr(b, "\"gas_kohm\":123.45,\"diag\""));
	s = (struct state_in){ .node = "01234567890123456789012345678901", .fw = "255.255.255", .uptime_s = 4294967295U, .ts = 4294967295U,
			       .rssi = -100, .period_s = 3600, .ok = true, .diag = "rh_stuck", .v = { -4000, 100000, 0, 110000 }, .gas_ohm = 16777216 };
	n = state_json(b, sizeof(b), &s);
	CHECK(n > 0);
	printf("worst-case JSON %d bytes\n", n);
}

/* ---- history: 8 KB of flash that only clears bits, with power cuts ---- */
static uint8_t df[8192];
static int cut = -1; /* bytes until the power fails */

static int df_read(uint32_t off, void *d, size_t n) { memcpy(d, df + off, n); return 0; }
static int df_write(uint32_t off, const void *d, size_t n)
{
	for (size_t i = 0; i < n; i++) {
		if (cut == 0) {
			return -1;
		}
		cut -= cut > 0;
		CHECK(df[off + i] == 0xFF); /* written twice without an erase */
		df[off + i] = ((const uint8_t *)d)[i];
	}
	return 0;
}
static int df_erase(uint32_t off) { CHECK(off % 256 == 0); if (cut == 0) return -1; memset(df + off, 0xFF, 256); return 0; }

static char hj[8192];
static size_t hjn;
static int hj_put(const char *s, size_t n) { memcpy(hj + hjn, s, n); hjn += n; hj[hjn] = 0; return 0; }
static int hj_fail(const char *s, size_t n) { (void)s; (void)n; return -1; }

static int count(const char *key) /* values that are not null */
{
	const char *p = strstr(hj, key);
	int n = 0;

	for (p = strchr(p, '['); *p != ']'; p++) {
		n += (*p == '[' || *p == ',') && p[1] != 'n';
	}
	return n;
}

static void t_hist(void)
{
	static struct hist h;
	const struct hist_ops ops = { df_read, df_write, df_erase, sizeof(df) };
	uint32_t t0 = 5993698U * 300;
	int len;

	memset(df, 0xFF, sizeof(df));
	CHECK(hist_init(&h, &ops) == 0 && hist_json(&h, NULL) == 0);
	CHECK(hist_add(&h, t0, &(struct hist_val){ 229, 547, 9598 }));
	CHECK(!hist_add(&h, t0 + 60, &(struct hist_val){ 232, 549, 9598 }));
	hjn = 0;
	len = hist_json(&h, hj_put);
	CHECK(len == (int)hjn && len == hist_json(&h, NULL));
	CHECK(strcmp(hj, "{\"step\":300,\"end\":1798109400,\"temp_c\":[23.1],\"humidity\":[54.8],\"pressure_hpa\":[959.8],\"gas_kohm\":[null]}") == 0);
	CHECK(hist_json(&h, hj_fail) == -1);
	/* negative values are rounded to the nearest and printed right, gaps are null */
	CHECK(hist_add(&h, t0 + 600, &(struct hist_val){ -5, 1000, 9598 }));
	hjn = 0;
	hist_json(&h, hj_put);
	CHECK(strstr(hj, "\"temp_c\":[23.1,null,-0.5],\"humidity\":[54.8,null,100.0]"));

	/* three days, one value a minute, a restart now and then */
	memset(df, 0xFF, sizeof(df));
	hist_init(&h, &ops);
	for (uint32_t m = 0; m < 3 * 1440; m++) {
		if (m % 997 == 996) {
			CHECK(hist_init(&h, &ops) > 0);
		}
		hist_add(&h, t0 + m * 60, &(struct hist_val){ 200 + (int)(m % 50), 500, 9600 });
	}
	hjn = 0;
	CHECK(hist_json(&h, hj_put) == (int)hjn);
	/* one of the restarts was at the end of a slot: a power cut loses the running 5 min */
	CHECK(count("temp_c") == HIST_SLOTS - 1 && count("pressure_hpa") == HIST_SLOTS - 1);
	printf("history JSON %d bytes\n", (int)hjn);
	/* unplugged for 5 h: the older values are still there afterwards */
	CHECK(hist_init(&h, &ops) >= HIST_SLOTS);
	hist_add(&h, t0 + 3 * 86400 + 5 * 3600, &(struct hist_val){ 210, 500, 9600 });
	hjn = 0;
	hist_json(&h, hj_put);
	len = count("humidity");
	CHECK(len >= HIST_SLOTS - 61 && len <= HIST_SLOTS - 59);
	/* unplugged for a week: only the new value */
	hist_init(&h, &ops);
	hist_add(&h, t0 + 10 * 86400, &(struct hist_val){ 210, 500, 9600 });
	hjn = 0;
	hist_json(&h, hj_put);
	CHECK(count("humidity") == 1);

	/* power cuts at every byte: nothing but the last value may get lost, and nothing wrong may appear */
	for (int c = 0; c < 600; c++) {
		int n = 40 + c % 30, bad = 0;

		memset(df, 0xFF, sizeof(df));
		hist_init(&h, &ops);
		for (int i = 0; i < n; i++) {
			hist_add(&h, t0 + (uint32_t)i * 300, &(struct hist_val){ 220, 500, 9600 });
		}
		cut = c % 13;
		hist_add(&h, t0 + (uint32_t)n * 300, &(struct hist_val){ 220, 500, 9600 });
		cut = -1;
		CHECK(hist_init(&h, &ops) >= n - 1);
		for (int i = 1; i <= 30; i++) {
			hist_add(&h, t0 + (uint32_t)(n + i) * 300, &(struct hist_val){ 220, 500, 9600 });
		}
		CHECK(hist_init(&h, &ops) >= n - 1 + 29);
		for (int i = 0; i < HIST_SLOTS; i++) {
			bad += h.slot[i] != 0 && (h.val[i].t != 220 || h.val[i].h != 500 || h.val[i].p != 9600);
		}
		CHECK(bad == 0);
	}
	for (size_t i = 0; i < sizeof(df); i++) { /* rubbish in the flash */
		df[i] = (uint8_t)rand();
	}
	CHECK(hist_init(&h, &ops) < 3);
	hist_add(&h, t0, &(struct hist_val){ 1, 1, 1 });
	hist_add(&h, t0 + 300, &(struct hist_val){ 1, 1, 1 });
}

static uint32_t t_slot(uint32_t i) { return 5993698U + i; }

static bool add(struct hist *h, uint32_t slot, int t) { return hist_add(h, slot * 300, &(struct hist_val){ (int16_t)t, 500, 9600 }); }

/* stored value of a slot after a restart, -1 = none */
static int stored(const struct hist *h, uint32_t slot) { return h->slot[slot % HIST_SLOTS] == slot ? h->val[slot % HIST_SLOTS].t : -1; }

/* small backward clock corrections after a slot boundary */
/* gas values share the record with the slot and humidity; records from before 2.3.0 have none */
static void t_hist_gas(void)
{
	static struct hist h;
	const struct hist_ops ops = { df_read, df_write, df_erase, sizeof(df) };
	uint32_t s = t_slot(0);
	double worst = 0;

	for (uint32_t o = 1; o < 8300000; o += 1 + o / 300) {
		worst = fmax(worst, fabs(hist_ohm(hist_gas(o)) / (double)o - 1));
	}
	printf("gas in the history: max error %.2f %%\n", worst * 100);
	CHECK(worst < 0.02 && hist_gas(0) == 0 && hist_gas(1) != 0 && hist_gas(4000000000U) == 0xFFF);

	memset(df, 0xFF, sizeof(df));
	hist_init(&h, &ops);
	add(&h, s, 100); /* no gas: the same bytes as 2.2.1 wrote */
	hist_add(&h, (s + 1) * 300, &(struct hist_val){ -50, 1000, 9600, hist_gas(200000) });
	CHECK(df[3] == 0 && df[7] >> 4 == 0 && (df[0] | df[1] << 8 | df[2] << 16) == (int)s);
	hist_add(&h, (s + 1) * 300 + 60, &(struct hist_val){ -50, 1000, 9600, 0 });
	hist_add(&h, (s + 2) * 300, &(struct hist_val){ 220, 500, 9600, 0xFFF });
	add(&h, s + 3, 230);
	hjn = 0;
	hist_json(&h, hj_put);
	CHECK(strstr(hj, "\"gas_kohm\":[null,200.7,8355.8,null]}"));
	CHECK(hist_init(&h, &ops) == 3 && stored(&h, s) == 100 && stored(&h, s + 1) == -50);
	CHECK(h.val[(s + 1) % HIST_SLOTS].h == 1000 && h.val[(s + 1) % HIST_SLOTS].g == hist_gas(200000) && h.val[(s + 2) % HIST_SLOTS].g == 0xFFF);
	CHECK(h.val[s % HIST_SLOTS].g == 0 && h.val[(s + 2) % HIST_SLOTS].h == 500);
}

static void t_hist_back(void)
{
	static struct hist h;
	const struct hist_ops ops = { df_read, df_write, df_erase, sizeof(df) };
	uint32_t s = t_slot(0);

	memset(df, 0xFF, sizeof(df));
	hist_init(&h, &ops);
	add(&h, s, 100);
	add(&h, s, 200);
	CHECK(add(&h, s + 1, 300));
	CHECK(!add(&h, s, 900) && h.cur == s + 1 && h.n == 1); /* 1 older: ignored */
	CHECK(add(&h, s + 2, 300));
	CHECK(!add(&h, s, 900) && h.cur == s + 2 && h.n == 1); /* 2 older: ignored */
	CHECK(stored(&h, s) == 150 && stored(&h, s + 1) == 300);
	CHECK(hist_init(&h, &ops) == 2 && stored(&h, s) == 150);

	/* far back: the old time was wrong, its running average is not stored */
	add(&h, s + 1000, 700);
	CHECK(add(&h, s + 3, 400) && h.cur == s + 3 && h.n == 1);
	add(&h, s + 4, 400);
	CHECK(hist_init(&h, &ops) == 3 && stored(&h, s + 3) == 400 && stored(&h, s + 1000) == -1);
}

/* records with a wrong future time in the flash: after a restart at any moment the write position is the same */
static void t_hist_future(void)
{
	static struct hist h, r;
	const struct hist_ops ops = { df_read, df_write, df_erase, sizeof(df) };
	int moved = 0, lost = 0;

	/* k = number of good records before the wrong one (k = -1: none wrong) */
	for (int k = -1; k < 1500; k += k < 700 ? 1 : 7) {
		uint32_t i = 0, end = k < 0 ? 2100 : (uint32_t)k + 700;

		memset(df, 0xFF, sizeof(df));
		hist_init(&h, &ops);
		for (; i < end; i++) {
			add(&h, t_slot(i), 220);
			if ((int)i == k) { /* clock far ahead for one finished slot, then right again */
				add(&h, t_slot(i) + 100000, 999);
				add(&h, t_slot(i) + 100001, 999);
				add(&h, t_slot(++i), 220);
			}
			if (i % 41 == 0 || (int)i - k < 45 || h.next % 21 == 0) { /* every block edge: full ring */
				hist_init(&r, &ops);
				moved += r.next != h.next;
			}
		}
		add(&h, t_slot(i), 220); /* finishes slot i - 1 */
		hist_init(&r, &ops);
		moved += r.next != h.next;
		for (uint32_t j = i - HIST_SLOTS + 1; j < i; j++) { /* the wrong one takes one place in time */
			lost += stored(&r, t_slot(j)) != 220 && (int)j != k + 1;
		}
		if (k > 800) {
			k += 20;
		}
	}
	CHECK(moved == 0);
	CHECK(lost == 0);

	/* the wrong record is the last one at a restart: its place in RAM is free again as soon as there is a right value */
	memset(df, 0xFF, sizeof(df));
	hist_init(&h, &ops);
	add(&h, t_slot(0), 220);
	add(&h, t_slot(1), 220);
	uint32_t wrong = t_slot(5) + 100 * HIST_SLOTS;

	add(&h, wrong, 999);
	add(&h, wrong + 1, 999); /* stored: t_slot(1) and wrong */
	hist_init(&r, &ops);
	CHECK(stored(&r, wrong) == 999);
	for (uint32_t j = 2; j < 9; j++) {
		add(&r, t_slot(j), 230);
	}
	CHECK(stored(&r, t_slot(5)) == 230);
	hist_init(&h, &ops);
	CHECK(stored(&h, t_slot(5)) == 230 && stored(&h, t_slot(0)) == 220 && stored(&h, wrong) == -1);
}

static void put_str(struct log_ring *r, const char *s, uint32_t ds)
{
	while (*s != '\0') {
		log_ring_put(r, *s++, ds);
	}
}

static void t_log(void)
{
	static struct log_ring r;
	char o[701], line[80];
	size_t n, total = 0;
	int next = -1, bad = 0;

	CHECK(log_ring_take(&r, o, 700) == 0);
	put_str(&r, "I: hello\r\n", 14);
	n = log_ring_take(&r, o, 700);
	o[n] = '\0';
	CHECK(strcmp(o, "1.4 I: hello\n") == 0);
	CHECK(log_ring_take(&r, o, 700) == 0 && r.len == 0);
	put_str(&r, "half", 4294967295U); /* not sent before the line is complete */
	CHECK(log_ring_take(&r, o, 700) == 0);
	put_str(&r, " line\n\n", 0);
	n = log_ring_take(&r, o, 700);
	o[n] = '\0';
	CHECK(strcmp(o, "429496729.5 half line\n\n") == 0);
	CHECK(log_ring_take(&r, o, 10) == 0); /* too small a buffer */

	/* overflow: newest lines kept, whole and in order, loss reported */
	for (int i = 0; i < 200; i++) {
		snprintf(line, sizeof(line), "line %d\n", i);
		put_str(&r, line, 10);
	}
	CHECK(r.len <= LOG_RING_SIZE && r.lost > 0);
	n = log_ring_take(&r, o, 700);
	o[n] = '\0';
	CHECK(strstr(o, " bytes lost\n1.0 line ") != NULL && o[n - 1] == '\n');
	sscanf(strchr(o, '\n') + 1, "1.0 line %d", &next);
	CHECK(next > 0);
	for (char *p = strchr(o, '\n') + 1; n > 0; p = o) {
		for (; *p != '\0'; p = strchr(p, '\n') + 1) {
			int v = -1;

			bad += sscanf(p, "1.0 line %d", &v) != 1 || v != next;
			next++;
		}
		n = log_ring_take(&r, o, 700);
		o[n] = '\0';
	}
	CHECK(bad == 0 && next == 200);
	CHECK(r.len == 0 && r.lines == 0);

	/* one endless line: no hang, no overrun, comes out in pieces */
	for (int i = 0; i < 5000; i++) {
		log_ring_put(&r, 'x', 0);
	}
	CHECK(r.len <= LOG_RING_SIZE && log_ring_take(&r, o, 700) == 0);
	log_ring_put(&r, '\n', 0);
	while ((n = log_ring_take(&r, o, 700)) > 0) {
		CHECK(n <= 700);
		total += n;
	}
	CHECK(total >= 1000 && r.len == 0 && r.lines == 0);
}

int main(void)
{
	t_bme();
	t_json();
	t_moved();
	t_gas();
	t_hist();
	t_hist_back();
	t_hist_gas();
	t_hist_future();
	t_log();
	printf("%d checks, %d failed\n", checks, fails);
	return fails != 0;
}
