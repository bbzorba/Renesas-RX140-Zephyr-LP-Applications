#include <stdio.h>
#include <string.h>

#include "esp_at_util.h"
#include "mqtt_min.h"

static int fails, checks;

#define CHECK(c)                                                                                   \
	do {                                                                                       \
		checks++;                                                                          \
		if (!(c)) {                                                                        \
			fails++;                                                                   \
			printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c);                        \
		}                                                                                  \
	} while (0)

static void t_remlen(void)
{
	uint8_t o[4];
	static const struct { uint32_t v; int n; uint8_t b[4]; } c[] = {
		{ 0, 1, { 0x00 } }, { 127, 1, { 0x7F } }, { 128, 2, { 0x80, 0x01 } },
		{ 16383, 2, { 0xFF, 0x7F } }, { 16384, 3, { 0x80, 0x80, 0x01 } },
		{ 2097151, 3, { 0xFF, 0xFF, 0x7F } }, { 2097152, 4, { 0x80, 0x80, 0x80, 0x01 } },
		{ 268435455, 4, { 0xFF, 0xFF, 0xFF, 0x7F } },
	};

	for (size_t i = 0; i < sizeof(c) / sizeof(c[0]); i++) {
		CHECK(mqtt_enc_remlen(o, c[i].v) == c[i].n);
		CHECK(memcmp(o, c[i].b, (size_t)c[i].n) == 0);
	}
	CHECK(mqtt_enc_remlen(o, 268435456u) == -1);
}

static void t_connect(void)
{
	uint8_t b[128];
	struct mqtt_connect_params p = { .client_id = "n-1", .will_topic = "a/s",
					 .will_msg = "off", .will_retain = true,
					 .keepalive_s = 120 };
	static const uint8_t exp[] = { 0x10, 0x19, 0, 4, 'M', 'Q', 'T', 'T', 4, 0x26, 0, 120,
				       0, 3, 'n', '-', '1', 0, 3, 'a', '/', 's', 0, 3,
				       'o', 'f', 'f' };
	int n = mqtt_build_connect(b, sizeof(b), &p);

	CHECK(n == (int)sizeof(exp));
	CHECK(n == (int)sizeof(exp) && memcmp(b, exp, sizeof(exp)) == 0);

	/* user + pass flags, password ignored without user */
	p.user = "u";
	p.pass = "pw";
	n = mqtt_build_connect(b, sizeof(b), &p);
	CHECK(n > 0 && b[9] == 0xE6);
	CHECK(n > 0 && b[n - 1] == 'w' && b[n - 2] == 'p' && b[n - 5] == 'u');
	p.user = "";
	n = mqtt_build_connect(b, sizeof(b), &p);
	CHECK(n > 0 && b[9] == 0x26);

	/* no will */
	p.will_topic = NULL;
	n = mqtt_build_connect(b, sizeof(b), &p);
	CHECK(n > 0 && b[9] == 0x02);

	/* errors: too small buffer at every size, empty id, wildcard will */
	p.will_topic = "a/s";
	for (size_t cap = 0; cap < sizeof(exp); cap++) {
		CHECK(mqtt_build_connect(b, cap, &p) == -1);
	}
	p.client_id = "";
	CHECK(mqtt_build_connect(b, sizeof(b), &p) == -1);
	p.client_id = "x";
	p.will_topic = "a/#";
	CHECK(mqtt_build_connect(b, sizeof(b), &p) == -1);
}

static void t_publish(void)
{
	uint8_t b[64];
	static const uint8_t exp[] = { 0x31, 0x09, 0, 3, 'a', '/', 'b', 'h', 'e', 'l', 'o' };
	int n = mqtt_build_publish(b, sizeof(b), "a/b", (const uint8_t *)"helo", 4, true);

	CHECK(n == (int)sizeof(exp) && memcmp(b, exp, sizeof(exp)) == 0);
	n = mqtt_build_publish(b, sizeof(b), "a/b", (const uint8_t *)"x", 1, false);
	CHECK(n == 8 && b[0] == 0x30);
	/* empty payload ok */
	CHECK(mqtt_build_publish(b, sizeof(b), "a/b", NULL, 0, true) == 7);
	/* overflow, bad topics */
	for (size_t cap = 0; cap < sizeof(exp); cap++) {
		CHECK(mqtt_build_publish(b, cap, "a/b", (const uint8_t *)"helo", 4, true) == -1);
	}
	CHECK(mqtt_build_publish(b, sizeof(b), "a/+", NULL, 0, true) == -1);
	CHECK(mqtt_build_publish(b, sizeof(b), "", NULL, 0, true) == -1);
	CHECK(mqtt_build_publish(b, sizeof(b), "a", NULL, 5, true) == -1);

	/* 2-byte remaining length */
	{
		static uint8_t big[600], pl[300];

		memset(pl, 'x', sizeof(pl));
		n = mqtt_build_publish(big, sizeof(big), "t", pl, sizeof(pl), false);
		CHECK(n == 1 + 2 + 2 + 1 + 300);
		CHECK(big[1] == (uint8_t)(0x80 | (303 % 128)) && big[2] == 303 / 128);
	}
}

static void t_ping(void)
{
	uint8_t b[4];

	CHECK(mqtt_build_pingreq(b, sizeof(b)) == 2 && b[0] == 0xC0 && b[1] == 0);
	CHECK(mqtt_build_pingreq(b, 1) == -1);
}

static enum mqtt_rx_ev feed_all(struct mqtt_rx *r, const uint8_t *d, size_t n, int *arg)
{
	enum mqtt_rx_ev last = MQTT_RX_NONE;

	for (size_t i = 0; i < n; i++) {
		enum mqtt_rx_ev e = mqtt_rx_feed(r, d[i], arg);

		if (e != MQTT_RX_NONE) {
			last = e;
		}
	}
	return last;
}

static void t_rx(void)
{
	struct mqtt_rx r;
	int arg = -1;
	static const uint8_t ok[] = { 0x20, 0x02, 0x00, 0x00 };
	static const uint8_t refused[] = { 0x20, 0x02, 0x00, 0x05 };
	static const uint8_t sp[] = { 0x20, 0x02, 0x01, 0x00 };
	static const uint8_t badack[] = { 0x20, 0x03, 0, 0, 0 };
	static const uint8_t badflag[] = { 0x20, 0x02, 0x02, 0x00 };
	static const uint8_t pong[] = { 0xD0, 0x00 };
	static const uint8_t badpong[] = { 0xD0, 0x01, 0x00 };
	static const uint8_t other[] = { 0x30, 0x05, 0, 1, 'a', 'x', 'y', 0xD0, 0x00 };
	static const uint8_t toolong[] = { 0x30, 0xFF, 0xFF, 0x7F };
	static const uint8_t endless[] = { 0x30, 0x80, 0x80, 0x80, 0x80, 0x01 };
	static const uint8_t zero[] = { 0x00, 0x00 };

	mqtt_rx_init(&r);
	CHECK(feed_all(&r, ok, sizeof(ok), &arg) == MQTT_RX_CONNACK && arg == 0);
	/* byte at a time + two packets back to back, parser keeps sync */
	CHECK(feed_all(&r, other, sizeof(other), &arg) == MQTT_RX_PINGRESP);
	CHECK(feed_all(&r, refused, sizeof(refused), &arg) == MQTT_RX_CONNACK && arg == 5);
	CHECK(feed_all(&r, sp, sizeof(sp), &arg) == MQTT_RX_CONNACK && arg == 0);
	CHECK(feed_all(&r, pong, sizeof(pong), &arg) == MQTT_RX_PINGRESP);

	mqtt_rx_init(&r);
	CHECK(feed_all(&r, badack, sizeof(badack), &arg) == MQTT_RX_ERROR);
	CHECK(mqtt_rx_feed(&r, 0x20, &arg) == MQTT_RX_ERROR); /* stays dead */
	mqtt_rx_init(&r);
	CHECK(feed_all(&r, badflag, sizeof(badflag), &arg) == MQTT_RX_ERROR);
	mqtt_rx_init(&r);
	CHECK(feed_all(&r, badpong, sizeof(badpong), &arg) == MQTT_RX_ERROR);
	mqtt_rx_init(&r);
	CHECK(feed_all(&r, toolong, sizeof(toolong), &arg) == MQTT_RX_ERROR);
	mqtt_rx_init(&r);
	CHECK(feed_all(&r, endless, sizeof(endless), &arg) == MQTT_RX_ERROR);
	mqtt_rx_init(&r);
	CHECK(feed_all(&r, zero, sizeof(zero), &arg) == MQTT_RX_ERROR);
}

static void t_escape(void)
{
	char o[32];

	CHECK(at_escape(o, sizeof(o), "plain") == 5 && strcmp(o, "plain") == 0);
	CHECK(at_escape(o, sizeof(o), "a\"b,c\\d") == 10 && strcmp(o, "a\\\"b\\,c\\\\d") == 0);
	CHECK(at_escape(o, sizeof(o), "") == 0 && o[0] == '\0');
	/* exact fit: 5 chars + NUL needs cap 6 */
	CHECK(at_escape(o, 6, "abcde") == 5);
	CHECK(at_escape(o, 5, "abcde") == -1);
	CHECK(at_escape(o, 4, "a,b") == -1); /* needs 4 + NUL */
	CHECK(at_escape(o, 5, "a,b") == 4);
	CHECK(at_escape(NULL, 5, "a") == -1 && at_escape(o, 0, "a") == -1);
}

struct cap {
	int ev[64];
	int n;
	uint8_t data[2048];
	int nd;
	char lines[8][ESP_LINE_MAX];
	int nl;
};

static void run(struct esp_parser *p, struct cap *c, const void *buf, size_t n)
{
	const uint8_t *b = buf;

	if (n == 0) {
		n = strlen(buf); /* n == 0: NUL terminated text */
	}

	for (size_t i = 0; i < n; i++) {
		enum esp_ev e = esp_parser_feed(p, b[i]);

		if (e == ESP_EV_NONE) {
			continue;
		}
		if (e == ESP_EV_DATA) {
			if (c->nd < (int)sizeof(c->data)) {
				c->data[c->nd++] = p->data;
			}
			continue;
		}
		if (e == ESP_EV_LINE && c->nl < 8) {
			strcpy(c->lines[c->nl++], p->line);
		}
		if (c->n < 64) {
			c->ev[c->n++] = e;
		}
	}
}

static void t_parser(void)
{
	struct esp_parser p;
	struct cap c;

	esp_parser_init(&p);
	memset(&c, 0, sizeof(c));
	run(&p, &c, "\r\nOK\r\nERROR\r\nFAIL\r\nSEND OK\r\nSEND FAIL\r\nready\r\nCLOSED\r\n"
		    "WIFI DISCONNECT\r\nfoo\r\n> ", 0);
	CHECK(c.n == 10);
	CHECK(c.ev[0] == ESP_EV_OK && c.ev[1] == ESP_EV_ERROR && c.ev[2] == ESP_EV_FAIL);
	CHECK(c.ev[3] == ESP_EV_SEND_OK && c.ev[4] == ESP_EV_SEND_FAIL && c.ev[5] == ESP_EV_READY);
	CHECK(c.ev[6] == ESP_EV_CLOSED && c.ev[7] == ESP_EV_WIFI_DISCONNECT);
	CHECK(c.ev[8] == ESP_EV_LINE && strcmp(c.lines[0], "foo") == 0);
	CHECK(c.ev[9] == ESP_EV_PROMPT);

	/* after the prompt a space then CRLF line: no spurious events */
	memset(&c, 0, sizeof(c));
	run(&p, &c, "\r\nRecv 5 bytes\r\n\r\nSEND OK\r\n", 0);
	CHECK(c.n == 2 && c.ev[0] == ESP_EV_LINE && c.ev[1] == ESP_EV_SEND_OK);

	/* +IPD with binary payload incl. CR LF : > and fake keywords */
	memset(&c, 0, sizeof(c));
	{
		uint8_t m[] = { '+', 'I', 'P', 'D', ',', '8', ':', 'O', 'K', '\r', '\n', 0, '>', ':', 0xFF,
				'\r', '\n', 'O', 'K', '\r', '\n' };

		run(&p, &c, m, sizeof(m));
		CHECK(c.nd == 8 && memcmp(c.data, m + 7, 8) == 0);
		/* 13 trailing bytes after the 8 data: "\r\nOK\r\n" -> exactly one OK */
		CHECK(c.n == 1 && c.ev[0] == ESP_EV_OK);
	}

	/* split across feeds + data delivered then keyword */
	memset(&c, 0, sizeof(c));
	run(&p, &c, "+IPD,4:ab", 0);
	run(&p, &c, "cd", 0);
	run(&p, &c, "\r\nCLOSED\r\n", 0);
	CHECK(c.nd == 4 && memcmp(c.data, "abcd", 4) == 0);
	CHECK(c.n == 1 && c.ev[0] == ESP_EV_CLOSED);

	/* oversized: skipped fully, one IPD_BAD, stays in sync afterwards */
	memset(&c, 0, sizeof(c));
	{
		static uint8_t big[ESP_IPD_MAX + 1 + 6];

		memset(big, 'A', sizeof(big));
		run(&p, &c, "+IPD,1025:", 0);
		run(&p, &c, big, ESP_IPD_MAX + 1);
		run(&p, &c, "\r\nOK\r\n", 0);
		CHECK(c.nd == 0);
		CHECK(c.n == 2 && c.ev[0] == ESP_EV_IPD_BAD && c.ev[1] == ESP_EV_OK);
	}
	/* exactly max is delivered */
	memset(&c, 0, sizeof(c));
	{
		static uint8_t full[ESP_IPD_MAX];

		memset(full, 'B', sizeof(full));
		run(&p, &c, "+IPD,1024:", 0);
		run(&p, &c, full, sizeof(full));
		CHECK(c.nd == ESP_IPD_MAX && c.n == 0);
	}
	/* malformed headers */
	{
		const char *bad[] = { "+IPD,:x\r\n", "+IPD,0:\r\n", "+IPD,12a:\r\n",
				      "+IPD,123456:\r\n", "+IPD,-5:\r\n", "+IPD,99999999999999:\r\n" };

		for (size_t i = 0; i < sizeof(bad) / sizeof(bad[0]); i++) {
			memset(&c, 0, sizeof(c));
			run(&p, &c, bad[i], strlen(bad[i]));
			CHECK(c.n >= 1 && c.ev[0] == ESP_EV_IPD_BAD);
			CHECK(c.nd == 0);
		}
	}
	/* 65535 "dropped" header: bytes consumed without delivery, counter bounded */
	memset(&c, 0, sizeof(c));
	run(&p, &c, "+IPD,65535:", 0);
	CHECK(c.n == 1 && c.ev[0] == ESP_EV_IPD_BAD && p.ipd_left == 65535 && p.ipd_drop);
	esp_parser_init(&p);

	/* overlong line and NUL junk never match keywords and never overflow */
	memset(&c, 0, sizeof(c));
	{
		static char longl[400];

		memset(longl, 'z', sizeof(longl));
		run(&p, &c, longl, sizeof(longl));
		run(&p, &c, "\r\n", 0);
		CHECK(c.n == 1 && c.ev[0] == ESP_EV_LINE);
		run(&p, &c, "OK\0junk\r\n", 9);
		CHECK(c.n == 2 && c.ev[1] == ESP_EV_LINE);
		run(&p, &c, "OK\r\n", 0);
		CHECK(c.n == 3 && c.ev[2] == ESP_EV_OK);
	}
	/* random garbage never crashes (ASAN) */
	{
		unsigned int s = 12345;

		for (int i = 0; i < 200000; i++) {
			s = s * 1103515245u + 12345u;
			(void)esp_parser_feed(&p, (uint8_t)(s >> 16));
		}
	}
}

static void t_fields(void)
{
	uint32_t e;
	int r;
	char m[8];

	/* 2016-08-04 10:15:03 UTC = 1470305703 */
	CHECK(at_parse_sntp("+CIPSNTPTIME:Thu Aug 04 10:15:03 2016", &e) == 0 && e == 1470305703u);
	/* 2026-12-19 12:00:00 = 1797681600 */
	CHECK(at_parse_sntp("+CIPSNTPTIME:Sat Dec 19 12:00:00 2026", &e) == 0 && e == 1797681600u);
	CHECK(at_parse_sntp("+CIPSNTPTIME:Thu Jan  1 00:00:00 1970", &e) == 0 && e == 0);
	CHECK(at_parse_sntp("+CIPSNTPTIME:Thu Jan 01 00:00:00 1970", &e) == 0 && e == 0);
	/* leap day 2024-02-29 00:00:00 = 1709164800 */
	CHECK(at_parse_sntp("+CIPSNTPTIME:Thu Feb 29 00:00:00 2024", &e) == 0 && e == 1709164800u);
	CHECK(e >= ESP_EPOCH_MIN);
	CHECK(at_parse_sntp("+CIPSNTPTIME:Thu Xyz 04 10:15:03 2016", &e) == -1);
	CHECK(at_parse_sntp("+CIPSNTPTIME:Thu Aug 32 10:15:03 2016", &e) == -1);
	CHECK(at_parse_sntp("+CIPSNTPTIME:Thu Aug 04 25:15:03 2016", &e) == -1);
	CHECK(at_parse_sntp("+CIPSNTPTIME:Thu Aug 04 10:15:03 20x6", &e) == -1);
	CHECK(at_parse_sntp("+CIPSNTPTIME:Thu Aug 04 10:15", &e) == -1);
	CHECK(at_parse_sntp("+CIPSNTPTIME:", &e) == -1);
	CHECK(at_parse_sntp("garbage", &e) == -1);
	CHECK(at_parse_sntp("+CIPSNTPTIME:Thu Aug 04 10:15:03 2200", &e) == -1);

	CHECK(at_parse_rssi("+CWJAP_CUR:\"my,ssid\",\"aa:bb:cc:dd:ee:ff\",6,-57", &r) == 0 && r == -57);
	CHECK(at_parse_rssi("+CWJAP_CUR:\"s\",\"b\",1,-5", &r) == 0 && r == -5);
	CHECK(at_parse_rssi("+CWJAP_CUR:\"s\",\"b\",1,", &r) == -1);
	CHECK(at_parse_rssi("+CWJAP_CUR:\"s\",\"b\",1,-12345", &r) == -1);
	CHECK(at_parse_rssi("+CWJAP_CUR:\"s\",\"b\",1,x", &r) == -1);
	CHECK(at_parse_rssi("nocomma", &r) == -1);
	/* AT 1.7.4 adds fields after the rssi */
	r = 1;
	CHECK(at_parse_rssi("+CWJAP_CUR:\"a\",\"aa:bb:cc:dd:ee:ff\",11,-61,0,0", &r) == 0 && r == -61);
	CHECK(at_parse_rssi("+CWJAP_CUR:\"a\",\"aa:bb:cc:dd:ee:ff\",11", &r) == -1);
	CHECK(at_parse_rssi("+CWJAP_CUR:\"a\",\"aa:bb:cc:dd:ee:ff\"", &r) == -1);

	CHECK(at_parse_mac_tail("+CIPSTAMAC_CUR:\"5c:cf:7f:12:AB:09\"", m, sizeof(m)) == 0 &&
	      strcmp(m, "12ab09") == 0);
	CHECK(at_parse_mac_tail("+CIPSTAMAC_CUR:\"5c:cf:7f:12:ab\"", m, sizeof(m)) == -1);
	CHECK(at_parse_mac_tail("+CIPSTAMAC_CUR:\"5c:cf:7f:12:ab:0g\"", m, sizeof(m)) == -1);
	CHECK(at_parse_mac_tail("+CIPSTAMAC_CUR:\"5c:cf:7f:12:ab:09\"", m, 6) == -1);
}

static void t_subscribe(void)
{
	uint8_t b[64], rx[32], *p;
	static const uint8_t want[] = { 0x82, 8, 0, 1, 0, 3, 'a', '/', 'b', 0 };
	struct mqtt_rx r;
	size_t len = 0;
	int n, ev = 0, seen = 0;

	CHECK(mqtt_build_subscribe(b, sizeof(b), 1, "a/b") == (int)sizeof(want) && memcmp(b, want, sizeof(want)) == 0);
	CHECK(mqtt_build_subscribe(b, 9, 1, "a/b") == -1);
	CHECK(mqtt_build_subscribe(b, sizeof(b), 0, "a/b") == -1);
	CHECK(mqtt_build_subscribe(b, sizeof(b), 1, "") == -1);

	/* a message arrives in the buffer, twice in a row */
	n = mqtt_build_publish(b, sizeof(b), "a/b", (const uint8_t *)"hello", 5, false);
	mqtt_rx_init(&r);
	mqtt_rx_set_buf(&r, rx, sizeof(rx));
	for (int k = 0; k < 2 * n; k++) {
		ev = mqtt_rx_feed(&r, b[k % n], NULL);
		if (ev == MQTT_RX_PUBLISH) {
			p = mqtt_rx_payload(&r, "a/b", &len);
			seen += p != NULL && len == 5 && memcmp(p, "hello", 5) == 0;
			CHECK(mqtt_rx_payload(&r, "a/c", &len) == NULL && mqtt_rx_payload(&r, "a", &len) == NULL);
		} else {
			CHECK(ev == MQTT_RX_NONE);
		}
	}
	CHECK(seen == 2);
	/* too large for the buffer, or none: ignored, the stream stays in step */
	for (int cap = 0; cap <= 8; cap += 8) {
		mqtt_rx_init(&r);
		mqtt_rx_set_buf(&r, cap ? rx : NULL, (uint16_t)cap);
		for (int k = 0; k < n; k++) {
			ev = mqtt_rx_feed(&r, b[k], NULL);
		}
		CHECK(ev == MQTT_RX_OTHER);
		CHECK(mqtt_rx_feed(&r, 0xD0, NULL) == MQTT_RX_NONE && mqtt_rx_feed(&r, 0, NULL) == MQTT_RX_PINGRESP);
	}
	/* a lying topic length must not read past the message */
	mqtt_rx_init(&r);
	mqtt_rx_set_buf(&r, rx, sizeof(rx));
	b[2] = 0xff;
	for (int k = 0; k < n; k++) {
		ev = mqtt_rx_feed(&r, b[k], NULL);
	}
	CHECK(ev == MQTT_RX_PUBLISH && mqtt_rx_payload(&r, "a/b", &len) == NULL);
}

int main(void)
{
	t_remlen();
	t_connect();
	t_publish();
	t_ping();
	t_rx();
	t_escape();
	t_parser();
	t_fields();
	t_subscribe();
	printf("%d checks, %d failed\n", checks, fails);
	return fails ? 1 : 0;
}
