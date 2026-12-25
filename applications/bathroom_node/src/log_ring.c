#include "log_ring.h"

#ifdef __ZEPHYR__
#include <zephyr/irq.h>
#define LOCK()    unsigned int key_ = irq_lock()
#define UNLOCK()  irq_unlock(key_)
#else
#define LOCK()
#define UNLOCK()
#endif

static char pop(struct log_ring *r)
{
	char c = r->buf[r->head];

	r->head = (uint16_t)((r->head + 1U) % LOG_RING_SIZE);
	r->len--;
	if (c == '\n') {
		r->lines--;
	}
	return c;
}

static void push(struct log_ring *r, char c)
{
	if (r->len == LOG_RING_SIZE) {
		do {
			if (r->lost < UINT16_MAX) {
				r->lost++;
			}
		} while (pop(r) != '\n' && r->len > 0 && r->lines > 0);
	}
	r->buf[(r->head + r->len) % LOG_RING_SIZE] = c;
	r->len++;
	if (c == '\n') {
		r->lines++;
	}
}

/* v as decimal, returns the digit count */
static int dec(char *d, uint32_t v)
{
	char t[10];
	int n = 0, i = 0;

	do {
		t[n++] = (char)('0' + v % 10U);
		v /= 10U;
	} while (v != 0);
	while (n > 0) {
		d[i++] = t[--n];
	}
	return i;
}

void log_ring_put(struct log_ring *r, char c, uint32_t uptime_ds)
{
	char t[16];
	int n = 0;

	if (c == '\r') {
		return;
	}

	LOCK();
	if (!r->in_line && c != '\n') {
		n = dec(t, uptime_ds / 10U);
		t[n++] = '.';
		t[n++] = (char)('0' + uptime_ds % 10U);
		t[n++] = ' ';
		for (int i = 0; i < n; i++) {
			push(r, t[i]);
		}
	}
	r->in_line = c != '\n';
	push(r, c);
	UNLOCK();
}

/* One byte per lock: the ESP UART has no FIFO, a long lock would lose received bytes. */
size_t log_ring_take(struct log_ring *r, char *out, size_t cap)
{
	static const char msg[] = " bytes lost\n";
	size_t n = 0;

	if (cap < LOG_RING_LINE_MAX || r->lines == 0) {
		return 0;
	}
	if (r->lost != 0) {
		uint16_t lost;

		{
			LOCK();
			lost = r->lost;
			r->lost = 0;
			UNLOCK();
		}
		n = (size_t)dec(out, lost);
		for (size_t i = 0; i < sizeof(msg) - 1; i++) {
			out[n++] = msg[i];
		}
	}
	while (n < cap) {
		char c;

		LOCK();
		if (r->lines == 0) {
			UNLOCK();
			break;
		}
		c = pop(r);
		UNLOCK();
		out[n++] = c;
		if (c == '\n' && cap - n < LOG_RING_LINE_MAX) {
			break;
		}
	}
	return n;
}
