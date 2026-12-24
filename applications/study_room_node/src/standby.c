#include "standby.h"

#include <platform.h>
#include <zephyr/dfu/mcuboot.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

LOG_MODULE_REGISTER(standby, LOG_LEVEL_INF);

#define LPT_HZ 1024 /* 32768 Hz crystal / 32 */

static int64_t slept_ms;
static volatile bool fired;
static bool usable;

int64_t up_ms(void)
{
	return k_uptime_get() + slept_ms;
}

static void unprotect(uint8_t bits)
{
	SYSTEM.PRCR.WORD = (uint16_t)(0xA500 | bits);
}

static void lpt_isr(const void *arg)
{
	ARG_UNUSED(arg);
	unprotect(0x02);
	SYSTEM.SBYCR.BIT.SSBY = 0;
	unprotect(0);
	fired = true;
}

static void lpt_start(uint32_t ms)
{
	unprotect(0x04);
	LPT.LPTCR3.BIT.LPCNTEN = 0;
	LPT.LPTCR2.BIT.LPCNTSTP = 1;
	LPT.LPWUCR.BIT.LPWKUPEN = 1; /* may end standby */
	LPT.LPTCR1.BYTE = 0x05; /* crystal / 32 */
	LPT.LPTPRD.WORD = 0xFFFF;
	LPT.LPCMR0.WORD = (uint16_t)(ms * LPT_HZ / 1000);
	LPT.LPTCR1.BIT.LPCMRE0 = 1;
	LPT.LPTCR2.BIT.LPCNTSTP = 0;
	LPT.LPTCR3.BIT.LPCNTRST = 1;
	for (int i = 0; i < 1000 && LPT.LPTCR3.BIT.LPCNTRST; i++) {
		k_busy_wait(10);
	}
	fired = false;
	LPT.LPTCR3.BIT.LPCNTEN = 1;
	unprotect(0);
}

static void lpt_stop(void)
{
	unprotect(0x04);
	LPT.LPTCR3.BIT.LPCNTEN = 0;
	LPT.LPTCR1.BIT.LPCMRE0 = 0;
	LPT.LPTCR2.BIT.LPCNTSTP = 1;
	unprotect(0);
}

void standby_ms(uint32_t ms)
{
	if (!usable || ms < 100) {
		k_msleep((int32_t)ms);
		return;
	}
	ms = MIN(ms, STANDBY_MAX_MS);
	k_msleep(20); /* the console finishes its last characters */
	lpt_start(ms);
	while (!fired) {
		unsigned int key = irq_lock();

		if (!fired) {
			unprotect(0x02);
			SYSTEM.SBYCR.BIT.SSBY = 1;
			unprotect(0);
			(void)SYSTEM.SBYCR.WORD; /* the write has to arrive before WAIT */
			__asm__ volatile("wait"); /* also enables interrupts */
		}
		irq_unlock(key);
	}
	lpt_stop();
	slept_ms += ms;
}

/* The watchdog counts down at about 59 Hz, in standby too: a clock that does not depend on the timer under test. */
static uint32_t wdt_count(void)
{
	return IWDT.IWDTSR.BIT.CNTVAL;
}

void standby_init(void)
{
	bool trial = !boot_is_img_confirmed();
	bool wdt_reset = SYSTEM.RSTSR2.BIT.IWDTRF;
	int64_t t0;
	uint32_t c0, c1;

	/* deep sleep mode for the short waits; both modes need the (unused) DTC to be stopped */
	unprotect(0x02);
	SYSTEM.MSTPCRA.BIT.MSTPA28 = 1;
	SYSTEM.MSTPCRC.BIT.DSLPE = 1;
	MSTP_ELC = 0;
	SYSTEM.RSTSR2.BIT.IWDTRF = 0;
	unprotect(0);

	if (wdt_reset && !trial) {
		LOG_ERR("restarted by the watchdog: no standby this time");
		return;
	}
	if (IWDT.IWDTCSTPR.BIT.SLCSTP || SYSTEM.OSTDCR.BIT.OSTDE || (FLASH.FENTRYR.WORD & 0x81)) {
		LOG_ERR("standby not possible: %u %u %04x", IWDT.IWDTCSTPR.BIT.SLCSTP, SYSTEM.OSTDCR.BIT.OSTDE, FLASH.FENTRYR.WORD);
		return;
	}

	/* The wake-up goes LPT compare match 0 -> event link controller -> its "LPT dedicated" interrupt (R01AN2571). That one
	 * is only raised when standby ends, so there is no way to try the timer while awake. */
	ELC.ELOPC.BIT.LPTMD = 0;
	ELC.ELSR8.BYTE = 0x32;
	ELC.ELCR.BIT.ELCON = 1;
	IRQ_CONNECT(VECT_ELC_ELSR8I, 3, lpt_isr, NULL, 0);
	irq_enable(VECT_ELC_ELSR8I);

	usable = true;
	k_msleep(100); /* the last feeding takes 4 counts to show */
	t0 = k_uptime_get();
	c0 = wdt_count();
	standby_ms(2000);
	c1 = wdt_count();
	t0 = k_uptime_get() - t0;
	k_msleep(200);
	LOG_INF("standby ok: 2000 ms = %u watchdog counts (about 118), %u 200 ms later, kernel clock moved %d ms", (unsigned int)(c0 - c1),
		(unsigned int)(c0 - wdt_count()), (int)t0);
}
