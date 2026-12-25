#ifndef STANDBY_H
#define STANDBY_H

#include <stdint.h>

/*
 * Software standby: all clocks stop except the 32 kHz crystal, the low power timer (LPT) and the watchdog; the LPT interrupt
 * wakes the CPU. The kernel clock stands still meanwhile, so use up_ms() for times that span a sleep.
 */
#define STANDBY_MAX_MS 25000 /* the watchdog (35 s) keeps counting: feed it before each standby */

/* Checks the LPT and one short standby. If the CPU did not wake up, the watchdog restarts it, and firmware on trial is replaced
 * by the previous one. */
void standby_init(void);
void standby_ms(uint32_t ms); /* plain sleep if standby_init() found the timer not working */
int64_t up_ms(void);
static inline uint32_t up_s(void)
{
	return (uint32_t)(up_ms() / 1000);
}

#endif
