#include "hist.h"

#include <stdio.h>
#include <string.h>

#define PER_BLOCK (HIST_BLOCK / HIST_REC_LEN)

static uint16_t crc16(const uint8_t *d, size_t n)
{
	uint16_t c = 0xFFFF;

	while (n--) {
		c ^= (uint16_t)(*d++ << 8);
		for (int i = 0; i < 8; i++) {
			c = (uint16_t)(c & 0x8000 ? (c << 1) ^ 0x1021 : c << 1);
		}
	}
	return c;
}

static uint32_t records(const struct hist *hi)
{
	return hi->ops->size / HIST_BLOCK * PER_BLOCK;
}

static uint32_t offset(uint32_t rec)
{
	return rec / PER_BLOCK * HIST_BLOCK + rec % PER_BLOCK * HIST_REC_LEN;
}

static bool blank(const uint8_t *b)
{
	for (int i = 0; i < HIST_REC_LEN; i++) {
		if (b[i] != 0xFF) {
			return false;
		}
	}
	return true;
}

static void keep(struct hist *hi, uint32_t slot, const struct hist_val *v)
{
	uint32_t i = slot % HIST_SLOTS;

	if (slot >= hi->slot[i]) {
		hi->slot[i] = slot;
		hi->val[i] = *v;
	}
}

static void put16(uint8_t *b, uint16_t v)
{
	b[0] = (uint8_t)v;
	b[1] = (uint8_t)(v >> 8);
}

static uint16_t get16(const uint8_t *b)
{
	return (uint16_t)(b[0] | b[1] << 8);
}

int hist_init(struct hist *hi, const struct hist_ops *ops)
{
	uint8_t b[HIST_REC_LEN];
	uint32_t newest = 0;
	int found = 0;

	memset(hi, 0, sizeof(*hi));
	hi->ops = ops;
	for (uint32_t r = 0; r < records(hi); r++) {
		uint32_t slot;
		struct hist_val v;

		if (ops->read(offset(r), b, sizeof(b)) != 0 || blank(b) || crc16(b, 10) != get16(b + 10)) {
			continue;
		}
		slot = get16(b) | (uint32_t)get16(b + 2) << 16;
		v = (struct hist_val){ (int16_t)get16(b + 4), get16(b + 6), get16(b + 8) };
		keep(hi, slot, &v);
		found++;
		if (slot >= newest) {
			newest = slot;
			hi->next = (r + 1) % records(hi);
		}
	}
	return found;
}

static void store(struct hist *hi, uint32_t slot, const struct hist_val *v)
{
	uint8_t b[HIST_REC_LEN];

	/* the first record of a block erases it; elsewhere skip a place left half written by a power cut */
	while (hi->next % PER_BLOCK != 0 && (hi->ops->read(offset(hi->next), b, sizeof(b)) != 0 || !blank(b))) {
		hi->next = (hi->next + 1) % records(hi);
	}
	if (hi->next % PER_BLOCK == 0 && hi->ops->erase(offset(hi->next)) != 0) {
		return;
	}
	put16(b, (uint16_t)slot);
	put16(b + 2, (uint16_t)(slot >> 16));
	put16(b + 4, (uint16_t)v->t);
	put16(b + 6, v->h);
	put16(b + 8, v->p);
	put16(b + 10, crc16(b, 10));
	(void)hi->ops->write(offset(hi->next), b, sizeof(b));
	hi->next = (hi->next + 1) % records(hi);
}

static struct hist_val mean(const struct hist *hi)
{
	int32_t half = hi->st < 0 ? -hi->n / 2 : hi->n / 2;

	return (struct hist_val){ (int16_t)((hi->st + half) / hi->n), (uint16_t)((hi->sh + (uint32_t)hi->n / 2) / (uint32_t)hi->n),
				  (uint16_t)((hi->sp + (uint32_t)hi->n / 2) / (uint32_t)hi->n) };
}

bool hist_add(struct hist *hi, uint32_t ts, const struct hist_val *v)
{
	uint32_t slot = ts / HIST_STEP_S;
	bool started = slot != hi->cur;

	if (started) {
		if (hi->n > 0) {
			struct hist_val m = mean(hi);

			keep(hi, hi->cur, &m);
			store(hi, hi->cur, &m);
		}
		hi->cur = slot;
		hi->n = 0;
		hi->st = 0;
		hi->sh = 0;
		hi->sp = 0;
	}
	hi->n++;
	hi->st += v->t;
	hi->sh += v->h;
	hi->sp += v->p;
	return started;
}

static bool value(const struct hist *hi, uint32_t slot, struct hist_val *v)
{
	if (slot == hi->cur && hi->n > 0) {
		*v = mean(hi);
		return true;
	}
	if (slot == 0 || hi->slot[slot % HIST_SLOTS] != slot) {
		return false;
	}
	*v = hi->val[slot % HIST_SLOTS];
	return true;
}

int hist_json(const struct hist *hi, int (*put)(const char *s, size_t len))
{
	static const char *const key[3] = { "temp_c", "humidity", "pressure_hpa" };
	uint32_t first = hi->cur - (HIST_SLOTS - 1);
	struct hist_val v;
	char b[64];
	int total = 0, n;

	if (hi->n == 0 || hi->cur < HIST_SLOTS) {
		return 0;
	}
	while (!value(hi, first, &v)) { /* leave out the empty time before the first value; ends at cur */
		first++;
	}
	n = snprintf(b, sizeof(b), "{\"step\":%d,\"end\":%lu", HIST_STEP_S, (unsigned long)hi->cur * HIST_STEP_S);
	for (int k = 0; k < 3; k++) {
		n += snprintf(b + n, sizeof(b) - (size_t)n, ",\"%s\":[", key[k]);
		for (uint32_t s = first; s <= hi->cur; s++) {
			if (n > 0 && put != NULL && put(b, (size_t)n) != 0) {
				return -1;
			}
			total += n;
			if (value(hi, s, &v)) {
				int x = k == 0 ? v.t : k == 1 ? v.h : v.p;
				unsigned int u = (unsigned int)(x < 0 ? -x : x);

				n = snprintf(b, sizeof(b), "%s%u.%u", x < 0 ? "-" : "", u / 10, u % 10);
			} else {
				n = snprintf(b, sizeof(b), "null");
			}
			b[n++] = s == hi->cur ? ']' : ',';
		}
	}
	b[n++] = '}';
	if (put != NULL && put(b, (size_t)n) != 0) {
		return -1;
	}
	return total + n;
}
