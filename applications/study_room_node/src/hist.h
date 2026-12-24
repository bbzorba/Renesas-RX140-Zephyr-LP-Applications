#ifndef HIST_H
#define HIST_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/*
 * 24 h history: averages over 5 min, in RAM and as a ring in the data flash, so it survives a power cut. Pure C.
 * Flash record (12 bytes, little endian): slot u32 (unix time / 300), t s16 (0.1 K), h u16 (0.1 %), p u16 (0.1 hPa), crc16.
 */
#define HIST_STEP_S  300
#define HIST_SLOTS   288
#define HIST_BLOCK   256
#define HIST_REC_LEN 12

struct hist_ops { /* 0 = ok; offsets from the start of the area */
	int (*read)(uint32_t off, void *d, size_t len);
	int (*write)(uint32_t off, const void *d, size_t len);
	int (*erase)(uint32_t off); /* one block */
	uint32_t size;
};

struct hist_val {
	int16_t t;
	uint16_t h, p;
};

struct hist {
	const struct hist_ops *ops;
	uint32_t slot[HIST_SLOTS]; /* 0 = empty */
	struct hist_val val[HIST_SLOTS];
	uint32_t next;             /* record number to write next */
	uint32_t cur;              /* running slot */
	int32_t st, n;
	uint32_t sh, sp;
};

/* returns the number of stored values found */
int hist_init(struct hist *hi, const struct hist_ops *ops);
/* true: a new slot was started, the history should be published */
bool hist_add(struct hist *hi, uint32_t ts, const struct hist_val *v);
/* {"step":300,"end":<start of the running slot>,"temp_c":[..],"humidity":[..],"pressure_hpa":[..]}, oldest first, null =
 * no value. Calls put() with pieces; returns the length, 0 = nothing to send, -1 = put() failed. put may be NULL. */
int hist_json(const struct hist *hi, int (*put)(const char *s, size_t len));

#endif
