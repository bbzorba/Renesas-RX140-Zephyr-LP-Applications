/*
 * Text ring for the log over MQTT: keeps the newest output, drops the oldest whole line when full and puts the uptime
 * in front of every line. Any number of writers (also ISRs), one reader. Also built by tests/.
 */
#ifndef LOG_RING_H
#define LOG_RING_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define LOG_RING_SIZE     1024
#define LOG_RING_LINE_MAX 128 /* take() stops at a line end when less than this is free */

struct log_ring {
	char buf[LOG_RING_SIZE];
	uint16_t head; /* oldest byte */
	uint16_t len;
	uint16_t lines; /* complete lines in the ring */
	uint16_t lost;  /* bytes dropped since the last take() */
	bool in_line;
};

void log_ring_put(struct log_ring *r, char c, uint32_t uptime_ds);
/* Moves text out, whole lines where possible; 0 = no complete line waiting. No terminating NUL. */
size_t log_ring_take(struct log_ring *r, char *out, size_t cap);

#endif
