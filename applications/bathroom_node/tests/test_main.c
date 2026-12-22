#include <stdio.h>
#include <string.h>

#include "gas_logic.h"
#include "log_ring.h"
#include "lux_logic.h"

static int fails, checks;

#define CHECK(c)                                                                                   \
	do {                                                                                       \
		checks++;                                                                          \
		if (!(c)) {                                                                        \
			fails++;                                                                   \
			printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c);                        \
		}                                                                                  \
	} while (0)

static void t_scale(void)
{
	CHECK(gas_raw_to_mv(0, 3300) == 0);
	CHECK(gas_raw_to_mv(4095, 3300) == 3300);
	CHECK(gas_raw_to_mv(9999, 3300) == 3300); /* clamped */
	CHECK(gas_raw_to_mv(2048, 3300) == 1650);
	CHECK(gas_scale_mv(0, 10000, 20000) == 0);
	CHECK(gas_scale_mv(3300, 10000, 20000) == 4950);
	CHECK(gas_scale_mv(1000, 10000, 20000) == 1500);
	CHECK(gas_scale_mv(1000, 0, 20000) == 1000); /* no divider */
	CHECK(gas_scale_mv(1000, 10000, 0) == -1);
	CHECK(gas_scale_mv(-5, 10000, 20000) == -1);
	CHECK(gas_scale_mv(1000, 20000000, 20000) == -1);
}

static void t_avg(void)
{
	struct gas_avg a;

	gas_avg_init(&a);
	CHECK(gas_avg_push(&a, 100) == 100);
	CHECK(gas_avg_push(&a, 200) == 150);
	for (int i = 0; i < 6; i++) {
		gas_avg_push(&a, 100);
	}
	CHECK(a.n == 8);
	/* ring is full: 100,200,100x6 -> pushing 100 evicts the first 100 */
	CHECK(gas_avg_push(&a, 100) == (200 + 700) / 8);
	/* evicts the 200 now */
	CHECK(gas_avg_push(&a, 100) == 100);
	for (int i = 0; i < 20; i++) {
		gas_avg_push(&a, 1000);
	}
	CHECK(gas_avg_push(&a, 1000) == 1000);
	CHECK(a.n == 8);
}

static void t_alarm(void)
{
	struct gas g;

	gas_init(&g, 180, 2000, 200);
	CHECK(g.warmup == 1 && g.mv == -1);
	/* warm-up: high value, no alarm */
	CHECK(gas_sample(&g, 10, 4000) == 0);
	CHECK(g.warmup == 1 && g.alarm == 0 && g.mv == 4000);
	CHECK(gas_ack(&g) == 0); /* no alarm: ack has no effect */
	CHECK(g.ack == 0);
	/* flush the average with low values after warm-up */
	for (int i = 0; i < 8; i++) {
		gas_sample(&g, 200 + (uint32_t)i, 500);
	}
	CHECK(g.warmup == 0 && g.alarm == 0 && g.mv == 500);
	/* rise: average crosses 2000 */
	int changes = 0;

	for (int i = 0; i < 8; i++) {
		changes += gas_sample(&g, 300 + (uint32_t)i, 3000);
	}
	CHECK(changes == 1 && g.alarm == 1);
	CHECK(gas_ack(&g) == 1 && g.ack == 1);
	CHECK(gas_ack(&g) == 0); /* already acked */
	/* inside the hysteresis band: stays set, ack kept */
	for (int i = 0; i < 8; i++) {
		CHECK(gas_sample(&g, 400 + (uint32_t)i, 1900) == 0);
	}
	CHECK(g.alarm == 1 && g.ack == 1 && g.mv == 1900);
	/* below 1800: clears, ack cleared, exactly one change */
	changes = 0;
	for (int i = 0; i < 8; i++) {
		changes += gas_sample(&g, 500 + (uint32_t)i, 1000);
	}
	CHECK(changes == 1 && g.alarm == 0 && g.ack == 0);
	/* exactly at the threshold sets it (>=) */
	gas_init(&g, 0, 2000, 200);
	CHECK(g.warmup == 0);
	CHECK(gas_sample(&g, 1, 2000) == 1 && g.alarm == 1);
	/* exactly at threshold - hyst does not clear (< only) */
	CHECK(gas_sample(&g, 2, 1600) == 0 && g.mv == 1800 && g.alarm == 1);
	CHECK(gas_sample(&g, 3, 1600) == 1 && g.alarm == 0);
}

static void t_error(void)
{
	struct gas g;

	gas_init(&g, 0, 2000, 200);
	gas_sample(&g, 1, 3000);
	CHECK(g.alarm == 1);
	gas_ack(&g);
	CHECK(g.ack == 1);
	CHECK(gas_sample(&g, 2, -1) == 1); /* alarm dropped -> publish */
	CHECK(g.mv == -1 && g.alarm == 0 && g.ack == 0);
	CHECK(gas_sample(&g, 3, -1) == 0);
	CHECK(g.mv == -1 && g.alarm == 0);
}

static void t_lux(void)
{
	char b[32];
	char tiny[6];
	int dl;

	CHECK(lux_to_decilux(0, 0, 0) == 0);
	CHECK(lux_to_decilux(0, 123, 456789) == 1234);
	CHECK(lux_to_decilux(0, 0, 99999) == 0);
	CHECK(lux_to_decilux(0, 0, 100000) == 1);
	CHECK(lux_to_decilux(0, 87999, 999999) == 879999);
	CHECK(lux_to_decilux(-75, 100, 0) == LUX_NA); /* -EOVERFLOW (saturated) / bus error */
	CHECK(lux_to_decilux(-5, 0, 0) == LUX_NA);
	CHECK(lux_to_decilux(0, -1, 0) == LUX_NA);
	CHECK(lux_to_decilux(0, 1, -1) == LUX_NA);
	CHECK(lux_to_decilux(0, 1, 1000000) == LUX_NA);
	CHECK(lux_to_decilux(0, 100001, 0) == LUX_NA); /* out of range */
	CHECK(lux_to_decilux(0, 100000, 0) == 1000000);
	CHECK(lux_json_member(b, sizeof(b), 1234) > 0 && strcmp(b, "\"lux\":123.4") == 0);
	CHECK(lux_json_member(b, sizeof(b), 5) > 0 && strcmp(b, "\"lux\":0.5") == 0);
	CHECK(lux_json_member(b, sizeof(b), 0) > 0 && strcmp(b, "\"lux\":0.0") == 0);
	CHECK(lux_json_member(b, sizeof(b), 879999) > 0 && strcmp(b, "\"lux\":88000.0") != 0 &&
	      strcmp(b, "\"lux\":87999.9") == 0);
	CHECK(lux_json_member(b, sizeof(b), LUX_NA) == 8 && strcmp(b, "\"lux\":-1") == 0);
	CHECK(lux_json_member(tiny, sizeof(tiny), 1234) == -1);
	CHECK(lux_json_member(b, 0, 1234) == -1);
	dl = lux_to_decilux(0, 3, 150000);
	CHECK(dl == 31);
}

static void t_json_lux(void)
{
	struct gas g;
	char b[240];
	char tiny[20];
	struct gas_json_in in;
	int n;

	gas_init(&g, 180, 2000, 200);
	gas_sample(&g, 5, 1234);
	in = (struct gas_json_in){ .node = "bathroom", .fw = "1.3.0", .uptime_s = 77, .ts = 0,
				   .rssi = -57, .sw1 = 3, .g = &g, .lux_enabled = 1, .lux_dl = 1234 };
	n = gas_build_json(b, sizeof(b), &in);
	CHECK(n > 0 && (size_t)n == strlen(b));
	CHECK(strcmp(b, "{\"node\":\"bathroom\",\"fw\":\"1.3.0\",\"uptime_s\":77,\"rssi\":-57,"
			"\"gas_mv\":1234,\"gas_alarm\":0,\"warmup\":1,\"ack\":0,\"sw1\":3,"
			"\"lux\":123.4}") == 0);
	in.lux_dl = LUX_NA;
	n = gas_build_json(b, sizeof(b), &in);
	CHECK(n > 0 && strstr(b, "\"sw1\":3,\"lux\":-1}") != NULL);
	CHECK(gas_build_json(tiny, sizeof(tiny), &in) == -1);
	/* exact-fit boundaries: every shorter buffer must be rejected, never overflow */
	for (size_t cap = 0; cap < (size_t)n + 1; cap++) {
		CHECK(gas_build_json(b, cap, &in) == -1);
	}
	CHECK(gas_build_json(b, (size_t)n + 1, &in) == n);
	/* worst case with lux: still fits the 240 B app buffer */
	g.mv = 10000;
	g.alarm = g.ack = 1;
	in.node = "01234567890123456789012345678901";
	in.fw = "255.255.255";
	in.uptime_s = 4294967295U;
	in.ts = 4294967295U;
	in.rssi = -100;
	in.sw1 = 4294967295U;
	in.lux_dl = LUX_MAX_DL;
	n = gas_build_json(b, sizeof(b), &in);
	CHECK(n > 0 && n < 240);
	printf("worst-case JSON with lux %d bytes\n", n);
}

static void t_json(void)
{
	struct gas g;
	char b[240];
	char tiny[20];
	struct gas_json_in in;
	int n;

	gas_init(&g, 180, 2000, 200);
	gas_sample(&g, 5, 1234);
	in = (struct gas_json_in){ .node = "bathroom", .fw = "1.1.0", .uptime_s = 77, .ts = 0,
				   .rssi = -57, .sw1 = 3, .g = &g };
	n = gas_build_json(b, sizeof(b), &in);
	CHECK(n > 0 && (size_t)n == strlen(b));
	CHECK(strcmp(b, "{\"node\":\"bathroom\",\"fw\":\"1.1.0\",\"uptime_s\":77,\"rssi\":-57,"
			"\"gas_mv\":1234,\"gas_alarm\":0,\"warmup\":1,\"ack\":0,\"sw1\":3}") == 0);
	in.ts = 1797681600U;
	n = gas_build_json(b, sizeof(b), &in);
	CHECK(n > 0 && strstr(b, "\"ts\":1797681600,\"rssi\"") != NULL);
	CHECK(gas_build_json(tiny, sizeof(tiny), &in) == -1);
	CHECK(gas_build_json(b, 1, &in) == -1);
	/* worst case: 32-char node id, max numbers, must fit the 240 B app buffer */
	g.mv = 10000;
	g.alarm = g.ack = 1;
	in.node = "01234567890123456789012345678901";
	in.fw = "255.255.255";
	in.uptime_s = 4294967295U;
	in.ts = 4294967295U;
	in.rssi = -100;
	in.sw1 = 4294967295U;
	n = gas_build_json(b, sizeof(b), &in);
	CHECK(n > 0 && n < 240);
	printf("worst-case JSON %d bytes\n", n);
	g.mv = -1;
	CHECK(gas_build_json(b, sizeof(b), &in) > 0 && strstr(b, "\"gas_mv\":-1") != NULL);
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
	t_scale();
	t_avg();
	t_alarm();
	t_error();
	t_json();
	t_lux();
	t_json_lux();
	t_log();
	printf("%d checks, %d failed\n", checks, fails);
	return fails != 0;
}
