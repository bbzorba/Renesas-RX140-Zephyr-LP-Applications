#ifndef HIST_H
#define HIST_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/*
 * 24 h history: averages over 5 min, in RAM and as a ring in the data flash, so it survives a power cut. Pure C.
 * Flash record (12 bytes, little endian): slot u24 (unix time / 300), gas low byte, t s16 (0.1 K), h u12 (0.1 %) + gas high
 * bits, p u16 (0.1 hPa), crc16. The gas bits were 0 before 2.3.0, which means no gas value.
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
	uint16_t g; /* gas resistance from hist_gas(), 0 = none */
};

struct hist {
	const struct hist_ops *ops;
	uint32_t slot[HIST_SLOTS]; /* 0 = empty */
	struct hist_val val[HIST_SLOTS];
	uint32_t next;             /* record number to write next */
	uint32_t cur;              /* running slot */
	int32_t st, n;
	uint32_t sh, sp, sg, ng;
};

/* gas resistance in 12 bits (8 bit mantissa, 4 bit exponent: 0.4 % steps, up to 8.3 Mohm) and back */
uint16_t hist_gas(uint32_t ohm);
uint32_t hist_ohm(uint16_t g);
/* returns the number of stored values found */
int hist_init(struct hist *hi, const struct hist_ops *ops);
/* true: a new slot was started, the history should be published */
bool hist_add(struct hist *hi, uint32_t ts, const struct hist_val *v);
/* {"step":300,"end":<start of the running slot>,"temp_c":[..],"humidity":[..],"pressure_hpa":[..],"gas_kohm":[..]}, oldest first, gas only if there is any, null =
 * no value. Calls put() with pieces; returns the length, 0 = nothing to send, -1 = put() failed. put may be NULL. */
int hist_json(const struct hist *hi, int (*put)(const char *s, size_t len));

#endif
