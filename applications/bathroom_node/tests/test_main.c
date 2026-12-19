#include <stdio.h>
#include <string.h>

#include "gas_logic.h"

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

static void t_json(void)
{
	struct gas g;
	char b[240];
	char tiny[20];
	struct gas_json_in in;
	int n;

	gas_init(&g, 180, 2000, 200);
	gas_sample(&g, 5, 1234);
	in = (struct gas_json_in){ .node = "bathroom", .fw = "1.0.0", .uptime_s = 77, .ts = 0,
				   .rssi = -57, .sw1 = 3, .g = &g };
	n = gas_build_json(b, sizeof(b), &in);
	CHECK(n > 0 && (size_t)n == strlen(b));
	CHECK(strcmp(b, "{\"node\":\"bathroom\",\"fw\":\"1.0.0\",\"uptime_s\":77,\"rssi\":-57,"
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

int main(void)
{
	t_scale();
	t_avg();
	t_alarm();
	t_error();
	t_json();
	printf("%d checks, %d failed\n", checks, fails);
	return fails != 0;
}
