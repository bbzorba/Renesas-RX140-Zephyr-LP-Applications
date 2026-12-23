/* SHA-256 and HMAC-SHA256 (FIPS 180-4, RFC 2104). Pure C, also built by tests/. */
#ifndef SHA256_H
#define SHA256_H

#include <stddef.h>
#include <stdint.h>

struct sha256 {
	uint32_t h[8];
	uint32_t n; /* bytes so far */
	uint8_t b[64];
};

void sha256_init(struct sha256 *s);
void sha256_add(struct sha256 *s, const void *data, size_t len);
void sha256_end(struct sha256 *s, uint8_t out[32]);

/* Key prepared once, then any number of messages. */
struct hmac {
	struct sha256 in, out;
};

void hmac_key(struct hmac *k, const uint8_t key[32]);
/* MAC over a || b */
void hmac_calc(const struct hmac *k, const void *a, size_t alen, const void *b, size_t blen,
	       uint8_t out[32]);
/* Constant time; 0 = equal */
int mem_diff(const uint8_t *a, const uint8_t *b, size_t len);

#endif
