/*
 * ESP-01S (ESP8266 NonOS AT 1.7) driver on UART1: interrupt RX ring buffer,
 * parser, AT commands, TLS TCP link. Single-threaded: all functions must be
 * called from one thread; incoming data is processed while a call waits or
 * in esp_at_pump().
 */
#ifndef ESP_AT_H
#define ESP_AT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

int esp_at_init(void);
/* Hardware reset via the RST pin, waits for "ready" (falls back to AT probes). */
int esp_at_hw_reset(void);
/* EN/RST pin held low until the next esp_at_hw_reset() */
void esp_at_power_off(void);
/* ATE0, AT+GMR (logged), CWMODE, CIPMUX; mac_tail receives 6 hex chars or "" */
int esp_at_basic_init(char *mac_tail, size_t cap);
int esp_at_join(const char *ssid, const char *psk);
int esp_at_ssl_prepare(const char *sntp_server, bool verify);
int esp_at_tcp_open_ssl(const char *host, uint16_t port);
void esp_at_tcp_close(void);
int esp_at_send(const uint8_t *data, size_t len);
int esp_at_rssi(int *rssi);
int esp_at_epoch(uint32_t *epoch);

/* Process incoming bytes for up to 'ms' (returns early after data was handled). */
void esp_at_pump(uint32_t ms);
void esp_at_set_rx_handler(void (*cb)(uint8_t byte));

/* false after CLOSED / failed send / tcp_close */
bool esp_at_link_up(void);
/* true after a lost byte, oversized/malformed +IPD (stream out of sync). Cleared by tcp_open. */
bool esp_at_stream_error(void);
/* true after "WIFI DISCONNECT" until the next join */
bool esp_at_wifi_lost(void);

#endif
