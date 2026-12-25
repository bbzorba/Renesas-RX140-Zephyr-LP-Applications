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

uint16_t hist_gas(uint32_t ohm)
{
	uint16_t e = 0;

	while (ohm > 255 && e < 15) {
		ohm = (ohm + 1) >> 1;
		e++;
	}
	return ohm > 255 ? 0xFFF : (uint16_t)(e << 8 | ohm);
}

uint32_t hist_ohm(uint16_t g)
{
	return (uint32_t)(g & 0xFF) << (g >> 8 & 0xF);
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

/* the newer value of an index wins, but a slot from the future (wrong clock) never blocks it */
static void keep(struct hist *hi, uint32_t slot, const struct hist_val *v, uint32_t now)
{
	uint32_t i = slot % HIST_SLOTS;

	if (slot >= hi->slot[i] || hi->slot[i] > now) {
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

static bool is_blank(const struct hist *hi, uint32_t r)
{
	uint8_t b[HIST_REC_LEN];

	return hi->ops->read(offset(r), b, sizeof(b)) == 0 && blank(b);
}

/* false: blank, torn or rubbish */
static bool record(const struct hist *hi, uint32_t r, uint32_t *slot, struct hist_val *v)
{
	uint8_t b[HIST_REC_LEN];

	if (hi->ops->read(offset(r), b, sizeof(b)) != 0 || blank(b) || crc16(b, 10) != get16(b + 10)) {
		return false;
	}
	*slot = get16(b) | (uint32_t)b[2] << 16;
	*v = (struct hist_val){ (int16_t)get16(b + 4), get16(b + 6) & 0xFFF, get16(b + 8), (uint16_t)(b[3] | (b[7] >> 4) << 8) };
	return true;
}

/* the last record written before position end */
static bool last_before(const struct hist *hi, uint32_t end, uint32_t *rec, uint32_t *slot)
{
	struct hist_val v;

	for (uint32_t i = 1; i <= records(hi); i++) {
		*rec = (end + records(hi) - i) % records(hi);
		if (record(hi, *rec, slot, &v)) {
			return true;
		}
	}
	return false;
}

static uint32_t median(uint32_t a, uint32_t b, uint32_t c)
{
	uint32_t lo = a < b ? a : b, hi = a < b ? b : a;

	return c < lo ? lo : c > hi ? hi : c;
}

/* median time of the 3 valid records from position r on, going forward (step 1) or back (step records - 1) */
static uint32_t near(const struct hist *hi, uint32_t r, uint32_t step)
{
	uint32_t s[3] = { 0 }, slot;
	struct hist_val v;

	for (uint32_t i = 0, n = 0; i < records(hi) && n < 3; i++, r += step) {
		if (record(hi, r % records(hi), &slot, &v)) {
			s[n++] = slot;
		}
	}
	return median(s[0], s[1], s[2]);
}

/*
 * The newest record by its place in the ring, not by its time: one wrong time in the flash must not move the write
 * position. Records are written in order, so they end where blank places begin (several such places after a failed
 * write: the latest time). A full ring has no blank place for the 5 min until the next block is erased: then it ends at
 * the block edge where the times fall back; medians of 3 records, so that a single wrong time cannot fake or hide it.
 */
static bool newest(const struct hist *hi, uint32_t *rec, uint32_t *slot)
{
	uint32_t n = records(hi), r, s, edge = 0;
	bool found = false, prev = is_blank(hi, n - 1);
	int32_t best = 0;

	for (uint32_t i = 0; i < n; i++) {
		bool b = is_blank(hi, i);

		if (b && !prev && last_before(hi, i, &r, &s) && (!found || s > *slot)) {
			*rec = r;
			*slot = s;
			found = true;
		}
		prev = b;
	}
	if (found) {
		return true;
	}
	for (uint32_t e = 0; e < n; e += PER_BLOCK) {
		int32_t fall = (int32_t)(near(hi, e + n - 1, n - 1) - near(hi, e, 1));

		if (e == 0 || fall > best) {
			best = fall;
			edge = e;
		}
	}
	return last_before(hi, edge, rec, slot);
}

int hist_init(struct hist *hi, const struct hist_ops *ops)
{
	uint32_t rec, last, slot;
	struct hist_val v;
	int found = 0;

	memset(hi, 0, sizeof(*hi));
	hi->ops = ops;
	if (!newest(hi, &rec, &last)) {
		return 0;
	}
	hi->next = (rec + 1) % records(hi);
	for (uint32_t r = 0; r < records(hi); r++) {
		/* later than the newest record = written with a wrong clock */
		if (record(hi, r, &slot, &v) && slot <= last) {
			keep(hi, slot, &v, last);
			found++;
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
	b[2] = (uint8_t)(slot >> 16);
	b[3] = (uint8_t)v->g;
	put16(b + 4, (uint16_t)v->t);
	put16(b + 6, (uint16_t)((v->h & 0xFFF) | (v->g >> 8) << 12));
	put16(b + 8, v->p);
	put16(b + 10, crc16(b, 10));
	(void)hi->ops->write(offset(hi->next), b, sizeof(b));
	hi->next = (hi->next + 1) % records(hi);
}

static struct hist_val mean(const struct hist *hi)
{
	int32_t half = hi->st < 0 ? -hi->n / 2 : hi->n / 2;

	return (struct hist_val){ (int16_t)((hi->st + half) / hi->n), (uint16_t)((hi->sh + (uint32_t)hi->n / 2) / (uint32_t)hi->n),
				  (uint16_t)((hi->sp + (uint32_t)hi->n / 2) / (uint32_t)hi->n), hi->ng ? hist_gas(hi->sg / hi->ng) : 0 };
}

bool hist_add(struct hist *hi, uint32_t ts, const struct hist_val *v)
{
	uint32_t slot = ts / HIST_STEP_S;
	bool started = slot != hi->cur;

	if (slot < hi->cur && hi->cur - slot <= 2) {
		return false; /* small clock correction: do not replace the finished slot's average by one sample */
	}
	if (started) {
		if (hi->n > 0 && slot > hi->cur) { /* clock went far back: the running average had a wrong time */
			struct hist_val m = mean(hi);

			keep(hi, hi->cur, &m, slot);
			store(hi, hi->cur, &m);
		}
		hi->cur = slot;
		hi->n = 0;
		hi->st = 0;
		hi->sh = 0;
		hi->sp = 0;
		hi->sg = 0;
		hi->ng = 0;
	}
	hi->n++;
	hi->st += v->t;
	hi->sh += v->h;
	hi->sp += v->p;
	if (v->g != 0) {
		hi->sg += hist_ohm(v->g);
		hi->ng++;
	}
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
	static const char *const key[4] = { "temp_c", "humidity", "pressure_hpa", "gas_kohm" };
	uint32_t first = hi->cur - (HIST_SLOTS - 1);
	struct hist_val v;
	char b[64];
	int total = 0, n, keys = 3;

	if (hi->n == 0 || hi->cur < HIST_SLOTS) {
		return 0;
	}
	while (!value(hi, first, &v)) { /* leave out the empty time before the first value; ends at cur */
		first++;
	}
	for (uint32_t s = first; s <= hi->cur; s++) { /* the gas column costs up to 1.4 KB: only with a value in it */
		if (value(hi, s, &v) && v.g != 0) {
			keys = 4;
			break;
		}
	}
	n = snprintf(b, sizeof(b), "{\"step\":%d,\"end\":%lu", HIST_STEP_S, (unsigned long)hi->cur * HIST_STEP_S);
	for (int k = 0; k < keys; k++) {
		n += snprintf(b + n, sizeof(b) - (size_t)n, ",\"%s\":[", key[k]);
		for (uint32_t s = first; s <= hi->cur; s++) {
			if (n > 0 && put != NULL && put(b, (size_t)n) != 0) {
				return -1;
			}
			total += n;
			if (value(hi, s, &v) && (k < 3 || v.g != 0)) {
				int x = k == 0 ? v.t : k == 1 ? v.h : k == 2 ? v.p : (int)((hist_ohm(v.g) + 50) / 100);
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
