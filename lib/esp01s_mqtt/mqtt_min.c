#include "mqtt_min.h"

#include <string.h>

int mqtt_enc_remlen(uint8_t out[4], uint32_t len)
{
	int n = 0;

	if (len > MQTT_MAX_REMLEN) {
		return -1;
	}
	do {
		uint8_t d = len % 128u;

		len /= 128u;
		if (len > 0) {
			d |= 0x80;
		}
		out[n++] = d;
	} while (len > 0);
	return n;
}

/* Writer with overflow tracking */
struct w {
	uint8_t *b;
	size_t cap;
	size_t n;
	bool bad;
};

static void w_u8(struct w *w, uint8_t v)
{
	if (w->n < w->cap) {
		w->b[w->n++] = v;
	} else {
		w->bad = true;
	}
}

static void w_bytes(struct w *w, const uint8_t *d, size_t len)
{
	if (len > w->cap - w->n) {
		w->bad = true;
		return;
	}
	memcpy(w->b + w->n, d, len);
	w->n += len;
}

static void w_str(struct w *w, const char *s)
{
	size_t len = strlen(s);

	if (len > 0xFFFF) {
		w->bad = true;
		return;
	}
	w_u8(w, (uint8_t)(len >> 8));
	w_u8(w, (uint8_t)len);
	w_bytes(w, (const uint8_t *)s, len);
}

static bool has_wildcard(const char *t)
{
	return strpbrk(t, "+#") != NULL;
}

/* Writes header byte + remaining length for a body of 'body' bytes. */
static bool w_head(struct w *w, uint8_t first, size_t body)
{
	uint8_t rl[4];
	int n;

	if (body > MQTT_MAX_REMLEN) {
		w->bad = true;
		return false;
	}
	n = mqtt_enc_remlen(rl, (uint32_t)body);
	w_u8(w, first);
	w_bytes(w, rl, (size_t)n);
	return !w->bad;
}

int mqtt_build_connect(uint8_t *buf, size_t cap, const struct mqtt_connect_params *p)
{
	struct w w = { .b = buf, .cap = cap };
	bool user = p->user != NULL && p->user[0] != '\0';
	bool pass = user && p->pass != NULL && p->pass[0] != '\0';
	bool will = p->will_topic != NULL && p->will_topic[0] != '\0';
	uint8_t flags = 0x02; /* clean session */
	size_t body = 10;

	if (buf == NULL || p->client_id == NULL || p->client_id[0] == '\0') {
		return -1;
	}
	if (will && (has_wildcard(p->will_topic) || p->will_msg == NULL)) {
		return -1;
	}
	body += 2 + strlen(p->client_id);
	if (will) {
		flags |= 0x04 | (p->will_retain ? 0x20 : 0);
		body += 2 + strlen(p->will_topic) + 2 + strlen(p->will_msg);
	}
	if (user) {
		flags |= 0x80;
		body += 2 + strlen(p->user);
	}
	if (pass) {
		flags |= 0x40;
		body += 2 + strlen(p->pass);
	}
	if (!w_head(&w, 0x10, body)) {
		return -1;
	}
	w_str(&w, "MQTT");
	w_u8(&w, 4);
	w_u8(&w, flags);
	w_u8(&w, (uint8_t)(p->keepalive_s >> 8));
	w_u8(&w, (uint8_t)p->keepalive_s);
	w_str(&w, p->client_id);
	if (will) {
		w_str(&w, p->will_topic);
		w_str(&w, p->will_msg);
	}
	if (user) {
		w_str(&w, p->user);
	}
	if (pass) {
		w_str(&w, p->pass);
	}
	return w.bad ? -1 : (int)w.n;
}

int mqtt_build_publish_head(uint8_t *buf, size_t cap, const char *topic, size_t plen, bool retain)
{
	struct w w = { .b = buf, .cap = cap };
	size_t tlen;

	if (buf == NULL || topic == NULL || topic[0] == '\0' || has_wildcard(topic)) {
		return -1;
	}
	tlen = strlen(topic);
	if (tlen > 0xFFFF || plen > MQTT_MAX_REMLEN) {
		return -1;
	}
	if (!w_head(&w, (uint8_t)(0x30 | (retain ? 1 : 0)), 2 + tlen + plen)) {
		return -1;
	}
	w_str(&w, topic);
	return w.bad ? -1 : (int)w.n;
}

int mqtt_build_publish(uint8_t *buf, size_t cap, const char *topic, const uint8_t *payload,
		       size_t plen, bool retain)
{
	int n;

	if (payload == NULL && plen > 0) {
		return -1;
	}
	n = mqtt_build_publish_head(buf, cap, topic, plen, retain);
	if (n < 0 || plen > cap - (size_t)n) {
		return -1;
	}
	if (plen > 0) {
		memcpy(buf + n, payload, plen);
	}
	return n + (int)plen;
}

int mqtt_build_pingreq(uint8_t *buf, size_t cap)
{
	if (buf == NULL || cap < 2) {
		return -1;
	}
	buf[0] = 0xC0;
	buf[1] = 0x00;
	return 2;
}

int mqtt_build_subscribe(uint8_t *buf, size_t cap, uint16_t id, const char *filter)
{
	struct w w = { .b = buf, .cap = cap };
	uint8_t b[2] = { (uint8_t)(id >> 8), (uint8_t)id };
	uint8_t qos = 0;
	size_t flen;

	if (buf == NULL || id == 0 || filter == NULL || filter[0] == '\0') {
		return -1;
	}
	flen = strlen(filter);
	if (flen > 0xFFFF || !w_head(&w, 0x82, 2 + 2 + flen + 1)) {
		return -1;
	}
	w_bytes(&w, b, sizeof(b));
	w_str(&w, filter);
	w_bytes(&w, &qos, 1);
	return w.bad ? -1 : (int)w.n;
}

enum { S_HEAD, S_LEN, S_BODY, S_DEAD };

void mqtt_rx_init(struct mqtt_rx *r)
{
	memset(r, 0, sizeof(*r));
	r->state = S_HEAD;
}

void mqtt_rx_set_buf(struct mqtt_rx *r, uint8_t *buf, uint16_t cap)
{
	r->buf = buf;
	r->cap = cap;
}

uint8_t *mqtt_rx_payload(struct mqtt_rx *r, const char *topic, size_t *len)
{
	size_t tlen = strlen(topic);

	if (r->buf == NULL || r->len < 2 + tlen || (((size_t)r->buf[0] << 8) | r->buf[1]) != tlen ||
	    memcmp(r->buf + 2, topic, tlen) != 0) {
		return NULL;
	}
	*len = r->len - 2 - tlen;
	return r->buf + 2 + tlen;
}

/* Called when the remaining length is known. */
static enum mqtt_rx_ev rx_start_body(struct mqtt_rx *r)
{
	/* Only small messages are expected: any large packet is abnormal. */
	if (r->remlen > 65535u) {
		r->state = S_DEAD;
		return MQTT_RX_ERROR;
	}
	if (r->type == 2 && (r->flags != 0 || r->remlen != 2)) {
		r->state = S_DEAD;
		return MQTT_RX_ERROR;
	}
	if (r->type == 13 && (r->flags != 0 || r->remlen != 0)) {
		r->state = S_DEAD;
		return MQTT_RX_ERROR;
	}
	r->left = r->remlen;
	r->got = 0;
	if (r->left == 0) {
		r->state = S_HEAD;
		return r->type == 13 ? MQTT_RX_PINGRESP : MQTT_RX_OTHER;
	}
	r->state = S_BODY;
	return MQTT_RX_NONE;
}

enum mqtt_rx_ev mqtt_rx_feed(struct mqtt_rx *r, uint8_t b, int *arg)
{
	switch (r->state) {
	case S_HEAD:
		r->type = b >> 4;
		r->flags = b & 0x0F;
		if (r->type == 0 || r->type == 15) {
			r->state = S_DEAD;
			return MQTT_RX_ERROR;
		}
		r->remlen = 0;
		r->shift = 0;
		r->state = S_LEN;
		return MQTT_RX_NONE;

	case S_LEN:
		r->remlen |= (uint32_t)(b & 0x7F) << r->shift;
		if (b & 0x80) {
			r->shift += 7;
			if (r->shift > 21) {
				r->state = S_DEAD;
				return MQTT_RX_ERROR;
			}
			return MQTT_RX_NONE;
		}
		return rx_start_body(r);

	case S_BODY:
		if (r->got < sizeof(r->body)) {
			r->body[r->got++] = b;
		}
		if (r->type == 3 && (r->flags & 0x06) == 0 && r->buf != NULL && r->remlen <= r->cap) {
			r->buf[r->remlen - r->left] = b;
		}
		if (--r->left == 0) {
			r->state = S_HEAD;
			if (r->type == 3 && (r->flags & 0x06) == 0 && r->buf != NULL && r->remlen <= r->cap) {
				r->len = (uint16_t)r->remlen;
				return MQTT_RX_PUBLISH;
			}
			if (r->type == 2) {
				if ((r->body[0] & 0xFE) != 0) {
					r->state = S_DEAD;
					return MQTT_RX_ERROR;
				}
				if (arg != NULL) {
					*arg = r->body[1];
				}
				return MQTT_RX_CONNACK;
			}
			return MQTT_RX_OTHER;
		}
		return MQTT_RX_NONE;

	default:
		return MQTT_RX_ERROR;
	}
}
