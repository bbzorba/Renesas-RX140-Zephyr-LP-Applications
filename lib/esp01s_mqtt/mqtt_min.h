/*
 * Minimal MQTT 3.1.1 (QoS 0 only) packet builders and an incoming stream
 * parser. Pure C, no Zephyr dependency (also built by tests/).
 */
#ifndef MQTT_MIN_H
#define MQTT_MIN_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define MQTT_MAX_REMLEN 268435455u

struct mqtt_connect_params {
	const char *client_id;     /* required, non-empty */
	const char *will_topic;    /* NULL: no will */
	const char *will_msg;
	bool will_retain;
	const char *user;          /* NULL or "" : none */
	const char *pass;          /* used only with a user */
	uint16_t keepalive_s;
};

/* Remaining-length encoding, 1..4 bytes. Returns byte count, -1 if too large. */
int mqtt_enc_remlen(uint8_t out[4], uint32_t len);

/* Builders return the packet length, or -1 (invalid input / does not fit). */
int mqtt_build_connect(uint8_t *buf, size_t cap, const struct mqtt_connect_params *p);
/* Start of a PUBLISH whose payload (plen bytes) is sent separately, for messages larger than the buffer */
int mqtt_build_publish_head(uint8_t *buf, size_t cap, const char *topic, size_t plen, bool retain);
int mqtt_build_publish(uint8_t *buf, size_t cap, const char *topic, const uint8_t *payload,
		       size_t plen, bool retain);
int mqtt_build_pingreq(uint8_t *buf, size_t cap);
/* One topic filter, QoS 0. id != 0. */
int mqtt_build_subscribe(uint8_t *buf, size_t cap, uint16_t id, const char *filter);

enum mqtt_rx_ev {
	MQTT_RX_NONE,
	MQTT_RX_CONNACK,  /* *arg = return code (0 = accepted) */
	MQTT_RX_PINGRESP,
	MQTT_RX_PUBLISH,  /* QoS 0 message in the buffer of mqtt_rx_set_buf(); see mqtt_rx_payload() */
	MQTT_RX_OTHER,    /* well formed packet that is ignored */
	MQTT_RX_ERROR,    /* protocol violation: drop the connection */
};

struct mqtt_rx {
	uint8_t state;
	uint8_t type;
	uint8_t flags;
	uint8_t shift;
	uint32_t remlen;
	uint32_t left;
	uint8_t body[2];
	uint8_t got;
	uint8_t *buf; /* optional: incoming PUBLISH bodies that fit */
	uint16_t cap;
	uint16_t len;
};

void mqtt_rx_init(struct mqtt_rx *r);
/* After init; larger messages and QoS > 0 are ignored. */
void mqtt_rx_set_buf(struct mqtt_rx *r, uint8_t *buf, uint16_t cap);
/* After MQTT_RX_PUBLISH: payload start and length if the topic matches, else NULL. */
uint8_t *mqtt_rx_payload(struct mqtt_rx *r, const char *topic, size_t *len);
/* Feed one byte of the server stream. After MQTT_RX_ERROR the parser stays dead until init. */
enum mqtt_rx_ev mqtt_rx_feed(struct mqtt_rx *r, uint8_t b, int *arg);

#endif
