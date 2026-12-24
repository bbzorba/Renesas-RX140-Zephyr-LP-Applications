/*
 * Update glue: staging in slot 1, MCUboot trial/confirm, bootloader update, watchdog, reboot. See OTA.md.
 */
#include <string.h>
#include <platform.h>
#include <zephyr/dfu/mcuboot.h>
#include <zephyr/drivers/watchdog.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/storage/flash_map.h>
#include <zephyr/sys/reboot.h>
#include <zephyr/sys/util.h>

#include "app.h"
#include "ota.h"
#include "ota_proto.h"
#include "standby.h"

LOG_MODULE_REGISTER(ota, LOG_LEVEL_INF);

#define SECTOR        2048
#define SLOT1         FIXED_PARTITION_ID(slot1_partition)
#define SLOT1_SIZE    FIXED_PARTITION_SIZE(slot1_partition)
#define BOOT          FIXED_PARTITION_ID(boot_partition)
#define BOOT_SIZE     FIXED_PARTITION_SIZE(boot_partition)
#define BOOT_ADDR     (CONFIG_FLASH_BASE_ADDRESS + FIXED_PARTITION_OFFSET(boot_partition))
#define FIXED_WORDS   0x80 /* option memory, ID code and reset vector at the end of the flash */
#define IMAGE_MAGIC   0x96f3b83dU

BUILD_ASSERT(sizeof(CONFIG_APP_OTA_KEY) == 1 || sizeof(CONFIG_APP_OTA_KEY) == 65, "OTA key: 64 hex digits");
BUILD_ASSERT(FIXED_PARTITION_OFFSET(boot_partition) + BOOT_SIZE == KB(256), "bootloader must end with the flash");

static struct ota ota;
static bool enabled;
static bool confirmed;
static void (*send_fn)(const uint8_t *msg, size_t len);
static const struct flash_area *slot1;
static uint8_t page[OTA_CHUNK] __aligned(8);

/* The RX port has no reset function. */
void sys_arch_reboot(int type)
{
	ARG_UNUSED(type);
	SYSTEM.PRCR.WORD = 0xA502; /* unlock the reset register */
	SYSTEM.SWRR = 0xA501;
	for (;;) {
	}
}

/* ---- staging ---- */

static int op_begin(uint8_t type, uint32_t size)
{
	if (!boot_is_img_confirmed()) {
		return OTA_E_BUSY; /* slot 1 still holds the way back */
	}
	/* the last two sectors belong to MCUboot (swap and trailer) */
	if (!(type == OTA_APP && size <= SLOT1_SIZE - 2 * SECTOR) && !(type == OTA_BOOT && size == BOOT_SIZE)) {
		return OTA_E_SIZE;
	}
	LOG_INF("update type %c, %u bytes", type, (unsigned int)size);
	return flash_area_erase(slot1, SLOT1_SIZE - SECTOR, SECTOR) == 0 ? 0 : OTA_E_FLASH;
}

static int op_write(uint32_t off, const uint8_t *data, size_t len)
{
	size_t n = ROUND_UP(len, 8);

	/* Interrupts are off during flash work; the ESP is silent now because the next chunk is not requested yet. */
	if (off % SECTOR == 0 && flash_area_erase(slot1, off, SECTOR) != 0) {
		return -1;
	}
	memset(page, 0xff, sizeof(page));
	memcpy(page, data, len);
	if (flash_area_write(slot1, off, page, n) != 0) {
		return -1;
	}
	if (off % (16 * 1024) == 0) {
		LOG_INF("%u KB", (unsigned int)(off / 1024));
	}
	return memcmp((const uint8_t *)CONFIG_FLASH_BASE_ADDRESS + slot1->fa_off + off, page, n);
}

static int op_read(uint32_t off, uint8_t *data, size_t len)
{
	return flash_area_read(slot1, off, data, len);
}

/*
 * Copy the staged bootloader to the top of the flash, only the sectors that differ. There is no second reset vector: a
 * power cut in this moment needs a USB flash. The option memory and the ID code must not change (they can lock the chip).
 */
static int install_boot(void)
{
	const uint8_t *new = (const uint8_t *)CONFIG_FLASH_BASE_ADDRESS + slot1->fa_off;
	const uint8_t *cur = (const uint8_t *)BOOT_ADDR;
	const struct flash_area *fa;
	uint32_t reset;
	int n = 0;

	memcpy(&reset, new + BOOT_SIZE - 4, 4);
	if (memcmp(new + BOOT_SIZE - FIXED_WORDS, cur + BOOT_SIZE - FIXED_WORDS, 0x50) != 0 || reset < BOOT_ADDR ||
	    reset >= BOOT_ADDR + BOOT_SIZE - FIXED_WORDS) {
		return OTA_E_IMAGE;
	}
	if (flash_area_open(BOOT, &fa) != 0) {
		return OTA_E_FLASH;
	}
	for (uint32_t off = 0; off < BOOT_SIZE; off += SECTOR) {
		for (int try = 0; try < 5 && memcmp(new + off, cur + off, SECTOR) != 0; try++) {
			n += try == 0;
			(void)flash_area_erase(fa, off, SECTOR);
			for (uint32_t i = 0; i < SECTOR; i += sizeof(page)) {
				memcpy(page, new + off + i, sizeof(page));
				(void)flash_area_write(fa, off + i, page, sizeof(page));
			}
		}
	}
	flash_area_close(fa);
	if (memcmp(new, cur, BOOT_SIZE) != 0) {
		return OTA_E_FLASH;
	}
	LOG_INF("bootloader updated, %d sectors written", n);
	(void)flash_area_erase(slot1, 0, SECTOR);
	return 0;
}

static int op_finish(uint8_t type, uint32_t size)
{
	uint32_t magic;

	ARG_UNUSED(size);
	if (type == OTA_BOOT) {
		return install_boot();
	}
	if (flash_area_read(slot1, 0, &magic, sizeof(magic)) != 0 || magic != IMAGE_MAGIC) {
		return OTA_E_IMAGE;
	}
	/* MCUboot checks the signature before it swaps */
	return boot_request_upgrade(BOOT_UPGRADE_TEST) == 0 ? 0 : OTA_E_FLASH;
}

/* Only has to be unique: unix time + uptime + cycle counter, hashed with the device key. */
static int op_nonce(uint8_t out[OTA_NONCE])
{
	static uint32_t count;
	uint32_t v[4] = { app_wall_ts(), k_uptime_get_32(), k_cycle_get_32(), ++count };
	uint8_t t[32];

	if (v[0] == 0) {
		return -1;
	}
	hmac_calc(&ota.dev, "nonce", 5, v, sizeof(v), t);
	memcpy(out, t, OTA_NONCE);
	return 0;
}

static void op_send(const uint8_t *msg, size_t len)
{
	if (msg[0] == 'E') {
		LOG_WRN("update refused or failed: %c", msg[1]);
	}
	send_fn(msg, len);
}

static const struct ota_ops ops = {
	.begin = op_begin, .write = op_write, .read = op_read, .finish = op_finish, .nonce = op_nonce, .send = op_send,
};

/* ---- watchdog: 35 s, fed by a timer while the main loop shows up at least every 2 min ---- */

static const struct device *const wdt = DEVICE_DT_GET(DT_NODELABEL(iwdt));
static atomic_t alive_s;

static void wdt_fn(struct k_timer *t)
{
	ARG_UNUSED(t);
	if (k_uptime_seconds() - (uint32_t)atomic_get(&alive_s) < 120U) {
		(void)wdt_feed(wdt, 0);
	}
}

static K_TIMER_DEFINE(wdt_timer, wdt_fn, NULL);

static void wdt_start(void)
{
	struct wdt_timeout_cfg cfg = { .window.max = 35000, .flags = WDT_FLAG_RESET_SOC };

	if (!device_is_ready(wdt) || wdt_install_timeout(wdt, &cfg) < 0 || wdt_setup(wdt, 0) != 0) {
		LOG_ERR("no watchdog");
		return;
	}
	k_timer_start(&wdt_timer, K_SECONDS(5), K_SECONDS(5));
}

void ota_alive(void)
{
	atomic_set(&alive_s, (atomic_val_t)k_uptime_seconds());
	(void)wdt_feed(wdt, 0); /* the timer stands still in standby */
	if (!confirmed && up_s() > CONFIG_APP_OTA_TRIAL_S) { /* counts the time in standby too */
		LOG_ERR("new firmware never got online: back to the old one");
		k_msleep(100);
		sys_reboot(SYS_REBOOT_COLD);
	}
}

/* ---- */

void ota_setup(const char *fw, void (*send)(const uint8_t *msg, size_t len))
{
	uint8_t key[32];

	wdt_start();
	confirmed = boot_is_img_confirmed();
	if (!confirmed) {
		LOG_INF("firmware on trial until it is online");
	}
	send_fn = send;
	if (hex2bin(CONFIG_APP_OTA_KEY, strlen(CONFIG_APP_OTA_KEY), key, sizeof(key)) != sizeof(key) ||
	    flash_area_open(SLOT1, &slot1) != 0) {
		LOG_WRN("updates over Wi-Fi are off (no key)");
		return;
	}
	ota_init(&ota, &ops, key, fw);
	enabled = true;
}

bool ota_enabled(void)
{
	return enabled;
}

void ota_handle(uint8_t *msg, size_t len)
{
	int type = ota_msg(&ota, msg, len, k_uptime_get());

	if (type != 0) {
		k_msleep(500);
		sys_reboot(SYS_REBOOT_COLD);
	}
}

void ota_poll(void)
{
	ota_tick(&ota, k_uptime_get());
}

bool ota_busy(void)
{
	return ota.active || (ota.armed && k_uptime_get() - ota.hello_ms < 10000);
}

void ota_confirm(void)
{
	if (!confirmed && boot_write_img_confirmed() == 0) {
		confirmed = true;
		LOG_INF("firmware confirmed");
	}
}
