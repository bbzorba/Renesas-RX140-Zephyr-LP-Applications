/*
 * RX140 study room node: BME680 (temperature, humidity, pressure) + MQTT over TLS via an ESP-01S on SCI6.
 * Once per period: switch the ESP on, connect, measure, publish, listen for an update, switch the ESP off, sleep.
 * No Zephyr network stack; see README.md.
 */
#include <stdio.h>
#include <string.h>
#include <platform.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/printk-hooks.h>
#include <app_version.h>

#include "app.h"
#include "bme680_src.h"
#include "esp_at.h"
#include "esp_at_util.h"
#include "log_ring.h"
#include "mqtt_min.h"
#include "ota.h"
#include "ota_proto.h"

LOG_MODULE_REGISTER(app, LOG_LEVEL_INF);

BUILD_ASSERT(sizeof(CONFIG_APP_NODE_ID) > 1 && sizeof(CONFIG_APP_NODE_ID) <= 32, "node id length");
BUILD_ASSERT(sizeof(APP_TOPIC_STATE) <= 120, "topic too long");
BUILD_ASSERT(sizeof(CONFIG_APP_MQTT_USER) <= 64 && sizeof(CONFIG_APP_MQTT_PASSWORD) <= 64,
	     "credentials too long");

static const struct gpio_dt_spec led1 = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
static const struct gpio_dt_spec led2 = GPIO_DT_SPEC_GET(DT_ALIAS(led1), gpios);

static uint8_t tx_buf[APP_LOG_CHUNK + 100];
static char json[280];
static char client_id[48];

/* input from the broker (filled from esp_at_pump via the rx handler) */
static struct mqtt_rx mrx;
static int connack_rc = -1;
static bool proto_err;
static uint8_t rx_msg[2 + sizeof(APP_TOPIC_OTA_CMD) + OTA_MSG_MAX];
static bool rx_ready;

/* wall clock from SNTP */
static uint32_t epoch_base;
static uint32_t epoch_base_up;
static bool time_known;
static int64_t time_due; /* uptime of the next clock setting */

static void on_rx_byte(uint8_t b)
{
	int arg = 0;

	switch (mqtt_rx_feed(&mrx, b, &arg)) {
	case MQTT_RX_CONNACK:
		connack_rc = arg;
		break;
	case MQTT_RX_PUBLISH:
		rx_ready = true;
		break;
	case MQTT_RX_ERROR:
		proto_err = true;
		break;
	default:
		break;
	}
}

/*
 * The LEDs stay off to save power. Only from power-up until the first connection LED1 repeats N short blinks + a pause:
 * 1 = ESP does not answer AT (power, EN, TX/RX swapped, baud), 2 = Wi-Fi join (SSID/password/2.4 GHz), 3 = TLS to the
 * broker, 4 = MQTT CONNECT, 5 = ESP UART/EN GPIO not ready, 6 = no SSID in wifi.conf.
 */
enum { ST_RUN = 0, ST_ESP = 1, ST_WIFI = 2, ST_TLS = 3, ST_MQTT = 4, ST_HW = 5, ST_NOSSID = 6 };
static volatile uint8_t stage = ST_ESP;

static void set_stage(uint8_t st)
{
	if (st != stage) {
		LOG_INF("stage %u", st);
	}
	stage = st;
	ota_alive();
}

static void stage_led_fn(void *a, void *b, void *c)
{
	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	while (stage != ST_RUN) {
		uint8_t n = stage;

		for (uint8_t i = 0; i < n && stage != ST_RUN; i++) {
			gpio_pin_set_dt(&led1, 1);
			k_msleep(200);
			gpio_pin_set_dt(&led1, 0);
			k_msleep(300);
		}
		k_msleep(1500);
	}
}

/* cooperative (above main): starts after main() configured the LEDs, ends with the first connection */
K_THREAD_DEFINE(stage_led, 512, stage_led_fn, NULL, NULL, NULL, -1, 0, 1500);

static void make_client_id(const char *mac_tail)
{
	if (mac_tail[0] != '\0') {
		snprintf(client_id, sizeof(client_id), "%s-%s", CONFIG_APP_NODE_ID, mac_tail);
	} else {
		/* not cryptographic: only has to differ between nodes/boots */
		snprintf(client_id, sizeof(client_id), "%s-%08x", CONFIG_APP_NODE_ID,
			 (unsigned int)(k_cycle_get_32() ^ (uint32_t)k_uptime_get()));
	}
}

static uint32_t wall_ts(void)
{
	return time_known ? epoch_base + ((uint32_t)k_uptime_seconds() - epoch_base_up) : 0;
}

/* The ESP has the time only 5-15 s after the join, so most sessions are over before. The chip's oscillator may be off by a
 * percent: once per APP_TIME_RESYNC_S a session stays open until the clock is set. */
static void sync_time(void)
{
	uint32_t e;

	if (k_uptime_get() < time_due) {
		return;
	}
	if (esp_at_epoch(&e) == 0 && e >= ESP_EPOCH_MIN) {
		epoch_base = e;
		epoch_base_up = (uint32_t)k_uptime_seconds();
		time_known = true;
		time_due = k_uptime_get() + APP_TIME_RESYNC_S * 1000LL;
	}
}

static int publish(const char *topic, const char *msg, size_t len)
{
	int n = mqtt_build_publish(tx_buf, sizeof(tx_buf), topic, (const uint8_t *)msg, len, true);

	if (n < 0) {
		return -EMSGSIZE;
	}
	return esp_at_send(tx_buf, (size_t)n);
}

/*
 * Log over MQTT: everything the console prints (LOG_*, printk) is also kept in a RAM ring and sent to
 * <prefix>/<node>/log while a session is up. Output from before the session (boot, failed joins) waits in the ring.
 * The broker is public: never log credentials, the SSID or the client id (it can be used to take over the session).
 */
static struct log_ring log_ring;
static printk_hook_fn_t console_out;

static int log_hook(int c)
{
	log_ring_put(&log_ring, (char)c, (uint32_t)(k_uptime_get() / 100));
	return console_out(c);
}

static void log_start(void)
{
	if (IS_ENABLED(CONFIG_APP_LOG_MQTT)) {
		console_out = __printk_get_hook();
		__printk_hook_install(log_hook);
	}
}

/* 0 = sent or nothing to send */
static int publish_log(bool retain)
{
	static char chunk[APP_LOG_CHUNK];
	size_t len = log_ring_take(&log_ring, chunk, sizeof(chunk));
	int n;

	if (len == 0) {
		return 0;
	}
	n = mqtt_build_publish(tx_buf, sizeof(tx_buf), APP_TOPIC_LOG, (const uint8_t *)chunk, len, retain);
	return n < 0 ? 0 : esp_at_send(tx_buf, (size_t)n);
}

uint32_t app_wall_ts(void)
{
	sync_time();
	return wall_ts();
}

static void ota_send(const uint8_t *msg, size_t len)
{
	int n = mqtt_build_publish(tx_buf, sizeof(tx_buf), APP_TOPIC_OTA_ST, msg, len, false);

	if (n > 0) {
		(void)esp_at_send(tx_buf, (size_t)n); /* a failure takes the link down, session() sees it */
	}
}

static int publish_all(void)
{
	struct state_in in = {
		.node = CONFIG_APP_NODE_ID,
		.fw = APP_VERSION_STRING,
		.period_s = CONFIG_APP_PERIOD_S,
	};
	int n;

	sync_time();
	if (esp_at_rssi(&in.rssi) != 0) {
		in.rssi = 0;
	}
	in.ok = bme680_src_read(&in.v); /* now, so the published values are fresh */
	in.diag = bme680_src_diag();
	in.ts = wall_ts();
	in.uptime_s = (uint32_t)k_uptime_seconds();
	n = state_json(json, sizeof(json), &in);
	if (n <= 0) {
		return -EMSGSIZE;
	}
	n = publish(APP_TOPIC_STATE, json, (size_t)n);
	if (n == 0) {
		/* repeat "online": a stale last will may land after a quick reconnect */
		n = publish(APP_TOPIC_STATUS, "online", 6);
	}
	return n;
}

static int mqtt_connect(void)
{
	struct mqtt_connect_params p = {
		.client_id = client_id,
		.will_topic = APP_TOPIC_STATUS,
		.will_msg = "offline",
		.will_retain = true,
		.user = CONFIG_APP_MQTT_USER,
		.pass = CONFIG_APP_MQTT_PASSWORD,
		.keepalive_s = APP_KEEPALIVE_S,
	};
	int64_t end;
	int n;

	mqtt_rx_init(&mrx);
	mqtt_rx_set_buf(&mrx, rx_msg, sizeof(rx_msg));
	rx_ready = false;
	connack_rc = -1;
	proto_err = false;
	n = mqtt_build_connect(tx_buf, sizeof(tx_buf), &p);
	if (n < 0) {
		return -EMSGSIZE;
	}
	if (esp_at_send(tx_buf, (size_t)n) != 0) {
		return -EIO;
	}
	end = k_uptime_get() + APP_CONNACK_WAIT_MS;
	while (connack_rc < 0 && !proto_err && esp_at_link_up() && k_uptime_get() < end) {
		esp_at_pump(20);
	}
	if (connack_rc != 0) {
		LOG_WRN("CONNACK missing or refused (%d)", connack_rc);
		return -ECONNREFUSED;
	}
	return 0;
}

/* One connection: publish, then listen for an update for a moment. false: the link was lost. */
static bool session(void)
{
	static const uint8_t bye[2] = { 0xE0, 0x00 }; /* MQTT DISCONNECT: no last will */
	int64_t listen_end, next_sync;
	int n;

	if (publish_all() != 0) {
		return false;
	}
	ota_confirm();
	if (ota_enabled()) {
		n = mqtt_build_subscribe(tx_buf, sizeof(tx_buf), 1, APP_TOPIC_OTA_CMD);
		if (esp_at_send(tx_buf, (size_t)n) != 0) {
			return false;
		}
	}
	next_sync = k_uptime_get();
	listen_end = next_sync + CONFIG_APP_LISTEN_MS;
	if (publish_log(true) != 0) { /* retained: the last cycle can be read at any time */
		return false;
	}
	while (k_uptime_get() < listen_end || ota_busy() ||
	       (k_uptime_get() >= time_due && k_uptime_get() < listen_end + APP_TIME_WAIT_MS)) {
		esp_at_pump(20);
		if (k_uptime_get() >= time_due && !ota_busy() && k_uptime_get() >= next_sync) {
			next_sync = k_uptime_get() + 500;
			sync_time();
		}
		ota_alive();
		if (!esp_at_link_up() || esp_at_stream_error() || esp_at_wifi_lost() || proto_err) {
			LOG_WRN("link lost");
			return false;
		}
		if (rx_ready) {
			size_t len;
			uint8_t *msg = mqtt_rx_payload(&mrx, APP_TOPIC_OTA_CMD, &len);

			rx_ready = false;
			if (msg != NULL) {
				ota_handle(msg, len);
			}
		} else {
			ota_poll();
		}
	}
	if (time_known && k_uptime_get() >= time_due) {
		time_due = k_uptime_get() + 600 * 1000; /* no answer: do not wait in every session */
	}
	(void)esp_at_send(bye, sizeof(bye));
	return true;
}

/* From now on the idle thread's WAIT instruction enters deep sleep mode; needs the (unused) DTC to be stopped. */
static void deep_sleep_enable(void)
{
	unsigned int key = irq_lock();

	SYSTEM.PRCR.WORD = 0xA502;
	SYSTEM.MSTPCRA.BIT.MSTPA28 = 1;
	SYSTEM.MSTPCRC.BIT.DSLPE = 1;
	SYSTEM.PRCR.WORD = 0xA500;
	irq_unlock(key);
}

/* The CPU waits in deep sleep mode (clocks of the bus, RAM and flash stop too), the timer wakes it up. */
static void sleep_s(uint32_t s)
{
	int64_t end = k_uptime_get() + s * 1000LL;
	int64_t left;

	while ((left = end - k_uptime_get()) > 0) {
		k_msleep((int32_t)MIN(left, 10000));
		ota_alive();
	}
}

static void leds(int on)
{
	gpio_pin_set_dt(&led1, on);
	gpio_pin_set_dt(&led2, on);
}

int main(void)
{
	bool configured = false;
	bool joined = false;
	unsigned int fails = 0;
	uint32_t backoff = APP_BACKOFF_MIN_S;
	char mac_tail[8] = "";
	int64_t start;

	if (!gpio_is_ready_dt(&led1) || !gpio_is_ready_dt(&led2)) {
		return 0;
	}
	gpio_pin_configure_dt(&led1, GPIO_OUTPUT_ACTIVE);
	gpio_pin_configure_dt(&led2, GPIO_OUTPUT_ACTIVE);
	log_start();
	ota_setup(APP_VERSION_STRING, ota_send);
	k_msleep(1000); /* power-up sign: LED1 + LED2 on for 1 s = firmware runs */
	leds(0);
	LOG_INF("study_room_node %s, node %s", APP_VERSION_STRING, CONFIG_APP_NODE_ID);

	if (esp_at_init() != 0) {
		LOG_ERR("ESP UART/reset GPIO not ready");
		set_stage(ST_HW);
		for (;;) {
			k_msleep(1000);
		}
	}
	esp_at_set_rx_handler(on_rx_byte);
	deep_sleep_enable();

	start = k_uptime_get();
	for (;;) {
		int ret = 0;

		if (CONFIG_APP_WIFI_SSID[0] == '\0') {
			LOG_ERR("No Wi-Fi SSID configured (wifi.conf)");
			set_stage(ST_NOSSID);
			sleep_s(60);
			continue;
		}
		if (!configured) {
			set_stage(ST_ESP);
			ret = esp_at_hw_reset();
			if (ret == 0) {
				ret = esp_at_basic_init(mac_tail, sizeof(mac_tail));
			}
			if (ret == 0) {
				ret = esp_at_ssl_prepare(CONFIG_APP_SNTP_SERVER,
							 IS_ENABLED(CONFIG_APP_TLS_VERIFY));
			}
			configured = ret == 0;
			joined = false;
			if (configured) {
				make_client_id(mac_tail);
			}
		}
		if (ret == 0 && (!joined || esp_at_wifi_lost())) {
			set_stage(ST_WIFI);
			ret = esp_at_join(CONFIG_APP_WIFI_SSID, CONFIG_APP_WIFI_PSK);
			joined = ret == 0;
			if (ret) {
				LOG_WRN("Wi-Fi join failed (%d)", ret);
			}
		}
		if (ret == 0) {
			set_stage(ST_TLS);
			ret = esp_at_tcp_open_ssl(CONFIG_APP_MQTT_BROKER,
						  CONFIG_APP_MQTT_BROKER_PORT);
			if (ret) {
				LOG_WRN("TLS connect failed (%d)", ret);
			}
		}
		if (ret == 0) {
			set_stage(ST_MQTT);
			ret = mqtt_connect();
			if (ret == 0) {
				set_stage(ST_RUN);
				leds(0);
				ret = session() ? 0 : -EIO;
			}
			esp_at_tcp_close();
		}
		if (ret == 0) {
			int64_t left = start + CONFIG_APP_PERIOD_S * 1000LL - k_uptime_get();

			fails = 0;
			backoff = APP_BACKOFF_MIN_S;
			esp_at_power_off();
			configured = false;
			LOG_INF("on for %d ms", (int)(k_uptime_get() - start));
			sleep_s(MAX(left, APP_SLEEP_MIN_S * 1000LL) / 1000);
		} else {
			fails++;
			LOG_WRN("retry in %u s", (unsigned int)backoff);
			if (fails % APP_RESET_AFTER_FAIL == 0) {
				LOG_WRN("%u failures: hardware reset of the ESP", fails);
				configured = false;
			}
			if (backoff >= APP_BACKOFF_OFF_S) {
				esp_at_power_off();
				configured = false;
			}
			sleep_s(backoff);
			backoff = MIN(backoff * 2U, APP_BACKOFF_MAX_S);
		}
		start = k_uptime_get();
	}
	return 0;
}
