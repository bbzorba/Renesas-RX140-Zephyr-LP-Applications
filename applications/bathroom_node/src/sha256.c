#include <string.h>

#include "sha256.h"

static const uint32_t K[64] = {
	0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
	0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
	0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
	0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
	0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
	0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
	0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
	0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
};

#define ROR(x, n) (((x) >> (n)) | ((x) << (32 - (n))))

static void block(uint32_t h[8], const uint8_t *p)
{
	uint32_t w[16], v[8];

	memcpy(v, h, sizeof(v));
	for (int i = 0; i < 64; i++) {
		uint32_t t1, t2;

		if (i < 16) {
			w[i] = (uint32_t)p[4 * i] << 24 | (uint32_t)p[4 * i + 1] << 16 |
			       (uint32_t)p[4 * i + 2] << 8 | p[4 * i + 3];
		} else {
			uint32_t a = w[(i + 1) & 15], b = w[(i + 14) & 15];

			w[i & 15] += (ROR(a, 7) ^ ROR(a, 18) ^ (a >> 3)) + w[(i + 9) & 15] +
				     (ROR(b, 17) ^ ROR(b, 19) ^ (b >> 10));
		}
		t1 = v[7] + (ROR(v[4], 6) ^ ROR(v[4], 11) ^ ROR(v[4], 25)) +
		     ((v[4] & v[5]) ^ (~v[4] & v[6])) + K[i] + w[i & 15];
		t2 = (ROR(v[0], 2) ^ ROR(v[0], 13) ^ ROR(v[0], 22)) +
		     ((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
		memmove(v + 1, v, 7 * sizeof(v[0]));
		v[4] += t1;
		v[0] = t1 + t2;
	}
	for (int i = 0; i < 8; i++) {
		h[i] += v[i];
	}
}

void sha256_init(struct sha256 *s)
{
	static const uint32_t iv[8] = { 0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
					0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19 };

	memcpy(s->h, iv, sizeof(iv));
	s->n = 0;
}

void sha256_add(struct sha256 *s, const void *data, size_t len)
{
	const uint8_t *p = data;

	while (len > 0) {
		size_t o = s->n % 64, k = 64 - o < len ? 64 - o : len;

		memcpy(s->b + o, p, k);
		s->n += (uint32_t)k;
		p += k;
		len -= k;
		if (o + k == 64) {
			block(s->h, s->b);
		}
	}
}

void sha256_end(struct sha256 *s, uint8_t out[32])
{
	uint32_t n = s->n;
	size_t o = n % 64;

	s->b[o++] = 0x80;
	if (o > 56) {
		memset(s->b + o, 0, 64 - o);
		block(s->h, s->b);
		o = 0;
	}
	memset(s->b + o, 0, 64 - o);
	s->b[59] = (uint8_t)(n >> 29);
	s->b[60] = (uint8_t)(n >> 21);
	s->b[61] = (uint8_t)(n >> 13);
	s->b[62] = (uint8_t)(n >> 5);
	s->b[63] = (uint8_t)(n << 3);
	block(s->h, s->b);
	for (int i = 0; i < 32; i++) {
		out[i] = (uint8_t)(s->h[i / 4] >> (24 - 8 * (i % 4)));
	}
}

void hmac_key(struct hmac *k, const uint8_t key[32])
{
	uint8_t pad[64];

	memset(pad, 0x36, sizeof(pad));
	for (int i = 0; i < 32; i++) {
		pad[i] ^= key[i];
	}
	sha256_init(&k->in);
	sha256_add(&k->in, pad, sizeof(pad));
	for (int i = 0; i < 64; i++) {
		pad[i] ^= 0x36 ^ 0x5c;
	}
	sha256_init(&k->out);
	sha256_add(&k->out, pad, sizeof(pad));
}

void hmac_calc(const struct hmac *k, const void *a, size_t alen, const void *b, size_t blen, uint8_t out[32])
{
	struct sha256 s = k->in;

	sha256_add(&s, a, alen);
	sha256_add(&s, b, blen);
	sha256_end(&s, out);
	s = k->out;
	sha256_add(&s, out, 32);
	sha256_end(&s, out);
}

int mem_diff(const uint8_t *a, const uint8_t *b, size_t len)
{
	uint8_t d = 0;

	while (len-- > 0) {
		d |= *a++ ^ *b++;
	}
	return d;
}
