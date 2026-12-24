#include <string.h>

#include "ota_proto.h"

static void put32(uint8_t *p, uint32_t v)
{
	p[0] = (uint8_t)v;
	p[1] = (uint8_t)(v >> 8);
	p[2] = (uint8_t)(v >> 16);
	p[3] = (uint8_t)(v >> 24);
}

static uint32_t get32(const uint8_t *p)
{
	return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static bool mac_ok(const struct hmac *k, const uint8_t *m, size_t len)
{
	uint8_t t[32];

	hmac_calc(k, m, len - OTA_MAC, NULL, 0, t);
	return mem_diff(t, m + len - OTA_MAC, OTA_MAC) == 0;
}

static void err(struct ota *o, int code)
{
	uint8_t m[2] = { 'E', (uint8_t)code };

	o->active = false;
	o->armed = false;
	o->ops->send(m, sizeof(m));
}

static void request(struct ota *o, int64_t now)
{
	uint8_t m[5] = { 'R' };

	put32(m + 1, o->off);
	o->next_ms = now + OTA_RETRY_MS;
	o->ops->send(m, sizeof(m));
}

void ota_init(struct ota *o, const struct ota_ops *ops, const uint8_t key[32], const char *fw)
{
	memset(o, 0, sizeof(*o));
	o->ops = ops;
	o->fw = fw;
	hmac_key(&o->dev, key);
	o->hello_ms = -OTA_HELLO_MS;
}

static void hello(struct ota *o, const uint8_t *m, int64_t now)
{
	uint8_t r[1 + 2 * OTA_NONCE + 32 + 16], t[32];
	size_t fl = strlen(o->fw);

	/* not authenticated: must not disturb a running transfer and answers at most once per second */
	if (o->active || now - o->hello_ms < OTA_HELLO_MS) {
		return;
	}
	o->hello_ms = now;
	r[0] = 'N';
	memcpy(r + 1, m + 1, OTA_NONCE);
	if (o->ops->nonce(r + 1 + OTA_NONCE) != 0) {
		err(o, OTA_E_TIME);
		return;
	}
	hmac_calc(&o->dev, "mac", 3, r + 1, 2 * OTA_NONCE, t);
	hmac_key(&o->mac, t);
	hmac_calc(&o->dev, "enc", 3, r + 1, 2 * OTA_NONCE, t);
	hmac_key(&o->enc, t);
	o->armed = true;
	hmac_calc(&o->mac, r, 1 + 2 * OTA_NONCE, NULL, 0, r + 1 + 2 * OTA_NONCE);
	if (fl > 16) {
		fl = 16;
	}
	memcpy(r + 1 + 2 * OTA_NONCE + OTA_MAC, o->fw, fl);
	o->ops->send(r, 1 + 2 * OTA_NONCE + OTA_MAC + fl);
}

static void start(struct ota *o, const uint8_t *m, size_t len, int64_t now)
{
	int e;

	if (!o->armed || !mac_ok(&o->mac, m, len)) {
		return;
	}
	o->armed = false; /* each nonce starts one transfer only */
	o->type = m[1];
	o->size = get32(m + 2);
	memcpy(o->hash, m + 6, sizeof(o->hash));
	e = o->size == 0 ? OTA_E_SIZE : o->ops->begin(o->type, o->size);
	if (e != 0) {
		err(o, e);
		return;
	}
	o->off = 0;
	o->tries = 0;
	o->active = true;
	request(o, now);
}

static int complete(struct ota *o)
{
	struct sha256 s;
	uint8_t b[64];
	uint8_t m[2] = { 'F', o->type };
	int e = 0;

	sha256_init(&s);
	for (uint32_t i = 0; i < o->size && e == 0; i += sizeof(b)) {
		size_t n = o->size - i < sizeof(b) ? o->size - i : sizeof(b);

		if (o->ops->read(i, b, n) != 0) {
			e = OTA_E_FLASH;
		}
		sha256_add(&s, b, n);
	}
	sha256_end(&s, b);
	if (e == 0 && mem_diff(b, o->hash, 32) != 0) {
		e = OTA_E_HASH;
	}
	if (e == 0) {
		e = o->ops->finish(o->type, o->size);
	}
	if (e != 0) {
		err(o, e);
		return 0;
	}
	o->active = false;
	o->ops->send(m, sizeof(m));
	return o->type;
}

static int data(struct ota *o, uint8_t *m, size_t len, int64_t now)
{
	uint8_t *d = m + 5, ks[32], ctr[4];
	size_t n = len - 5 - OTA_MAC;
	uint32_t left = o->size - o->off;

	/* repeated chunks and anything forged are ignored */
	if (get32(m + 1) != o->off || n != (left < OTA_CHUNK ? left : OTA_CHUNK) || !mac_ok(&o->mac, m, len)) {
		return 0;
	}
	for (size_t i = 0; i < n; i++) {
		if (i % 32 == 0) {
			put32(ctr, o->off + (uint32_t)i);
			hmac_calc(&o->enc, ctr, sizeof(ctr), NULL, 0, ks);
		}
		d[i] ^= ks[i % 32];
	}
	if (o->ops->write(o->off, d, n) != 0) {
		err(o, OTA_E_FLASH);
		return 0;
	}
	o->off += (uint32_t)n;
	o->tries = 0;
	if (o->off == o->size) {
		return complete(o);
	}
	request(o, now);
	return 0;
}

int ota_msg(struct ota *o, uint8_t *m, size_t len, int64_t now)
{
	if (len == 1 + OTA_NONCE && m[0] == 'H') {
		hello(o, m, now);
	} else if (len == 1 + 1 + 4 + 32 + OTA_MAC && m[0] == 'S' && !o->active) {
		start(o, m, len, now);
	} else if (len > 5 + OTA_MAC && len <= OTA_MSG_MAX && m[0] == 'D' && o->active) {
		return data(o, m, len, now);
	}
	return 0;
}

void ota_tick(struct ota *o, int64_t now)
{
	if (!o->active || now < o->next_ms) {
		return;
	}
	if (++o->tries > OTA_RETRY_MAX) {
		err(o, OTA_E_GAVEUP);
		return;
	}
	request(o, now);
}
