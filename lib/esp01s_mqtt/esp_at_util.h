/*
 * Pure (Zephyr-free) helpers for the ESP8266 AT link: byte-stream parser,
 * AT string escaping, response field parsing. Also built by tests/.
 */
#ifndef ESP_AT_UTIL_H
#define ESP_AT_UTIL_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define ESP_LINE_MAX 96
/* Largest +IPD payload that is delivered; anything bigger is skipped. */
#define ESP_IPD_MAX 1024

enum esp_ev {
	ESP_EV_NONE,
	ESP_EV_OK,
	ESP_EV_ERROR,
	ESP_EV_FAIL,
	ESP_EV_SEND_OK,
	ESP_EV_SEND_FAIL,
	ESP_EV_READY,
	ESP_EV_CLOSED,
	ESP_EV_WIFI_DISCONNECT,
	ESP_EV_PROMPT,
	ESP_EV_LINE,    /* any other complete line in p->line */
	ESP_EV_DATA,    /* one +IPD payload byte in p->data */
	ESP_EV_IPD_BAD, /* malformed or oversized +IPD: payload bytes were lost */
};

struct esp_parser {
	char line[ESP_LINE_MAX];
	uint8_t len;
	bool junk;          /* line truncated or had a NUL: never matches keywords */
	uint32_t ipd_left;  /* payload bytes still to consume */
	bool ipd_drop;      /* consume without delivering */
	uint8_t data;
};

void esp_parser_init(struct esp_parser *p);
enum esp_ev esp_parser_feed(struct esp_parser *p, uint8_t b);

/* Escape \ " , with a backslash. Output is NUL terminated. Returns length or -1 (does not fit / NULL). */
int at_escape(char *out, size_t cap, const char *in);

/* "+CWJAP_CUR:...,<rssi>" -> rssi (2nd number after the BSSID). 0 ok, -1 malformed. */
int at_parse_rssi(const char *line, int *rssi);

/* '+CIPSTAMAC_CUR:"aa:bb:cc:dd:ee:ff"' -> "ddeeff" (needs cap >= 7). 0 ok, -1 malformed. */
int at_parse_mac_tail(const char *line, char *out, size_t cap);

/* "+CIPSNTPTIME:Thu Aug 04 10:15:03 2016" -> unix time. 0 ok, -1 malformed. */
int at_parse_sntp(const char *line, uint32_t *epoch);

/* Smallest epoch accepted as "clock is synced" (2024-01-01). */
#define ESP_EPOCH_MIN 1704067200u

#endif
