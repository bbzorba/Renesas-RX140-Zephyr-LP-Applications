/*
 * RX140 bathroom node: MQ-2 gas sensor (internal ADC) + MQTT over TLS via an ESP-01S on SCI6
 * (J2 header PD0/PD1). No Zephyr network stack; see README.md.
 */
#include <stdio.h>
#include <string.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/printk-hooks.h>
#include <app_version.h>

#include "app.h"
#include "esp_at.h"
#include "esp_at_util.h"
#include "gas_logic.h"
#include "gas_src.h"
#include "log_ring.h"
#include "lux_logic.h"
#if defined(CONFIG_APP_LUX_ENABLED)
#include "lux_src.h"
#endif
#include "mqtt_min.h"
#include "ota.h"
#include "ota_proto.h"

LOG_MODULE_REGISTER(app, LOG_LEVEL_INF);

BUILD_ASSERT(sizeof(CONFIG_APP_NODE_ID) > 1 && sizeof(CONFIG_APP_NODE_ID) <= 32, "node id length");
BUILD_ASSERT(sizeof(APP_TOPIC_STATE) <= 120, "topic too long");
BUILD_ASSERT(CONFIG_APP_GAS_ALARM_MV > CONFIG_APP_GAS_HYST_MV, "hysteresis >= threshold");
BUILD_ASSERT(sizeof(CONFIG_APP_MQTT_USER) <= 64 && sizeof(CONFIG_APP_MQTT_PASSWORD) <= 64,
	     "credentials too long");

static const struct gpio_dt_spec led1 = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
static const struct gpio_dt_spec led2 = GPIO_DT_SPEC_GET(DT_ALIAS(led1), gpios);
static const struct gpio_dt_spec sw1 = GPIO_DT_SPEC_GET(DT_ALIAS(sw0), gpios);

static uint8_t tx_buf[APP_LOG_CHUNK + 100];
static char json[240];
static char client_id[48];

/* input from the broker (filled from esp_at_pump via the rx handler) */
static struct mqtt_rx mrx;
static int connack_rc = -1;
static bool pingresp;
static bool proto_err;
static uint8_t rx_msg[2 + sizeof(APP_TOPIC_OTA_CMD) + OTA_MSG_MAX];
static bool rx_ready;

static struct gas gas;
static bool gas_event; /* alarm changed: publish at once */
static bool gas_err_logged;
static int64_t next_gas_ms;
static int64_t led1_toggle_at;

static uint32_t sw1_count;
static bool sw1_prev;
static bool sw1_event;
static int64_t led1_off_at;

/* wall clock from SNTP */
static uint32_t epoch_base;
static uint32_t epoch_base_up;
static int64_t last_sync_ms = -1;

static void on_rx_byte(uint8_t b)
{
	int arg = 0;

	switch (mqtt_rx_feed(&mrx, b, &arg)) {
	case MQTT_RX_CONNACK:
		connack_rc = arg;
		break;
	case MQTT_RX_PINGRESP:
		pingresp = true;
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

static void gas_tick(int64_t now)
{
	int mv = -1;
	int ret;

	if (now < next_gas_ms) {
		return;
	}
	next_gas_ms = now + CONFIG_APP_GAS_SAMPLE_PERIOD_MS;
	ret = gas_src_read_mv(&mv);
	if (ret != 0) {
		mv = -1;
		if (!gas_err_logged) {
			gas_err_logged = true;
			LOG_ERR("gas read failed (%d)", ret);
		}
	} else {
		gas_err_logged = false;
	}
	if (gas_sample(&gas, (uint32_t)(now / 1000), mv)) {
		gas_event = true;
		LOG_WRN("gas alarm %s (%d mV)", gas.alarm ? "SET" : "cleared", gas.mv);
	}
}

/* LED2 = MQTT connected, except for the TSL2591 boot result pattern (first 2 min, every 10 s,
 * until found): 3 short blinks = found, one 2 s blink = not found. The probe is repeated per cycle
 * so wires can be moved without a reset. */
static bool mqtt_up;
#if defined(CONFIG_APP_LUX_ENABLED)
static bool pat_active, pat_on, lux_window;
static int pat_blinks, pat_on_ms;
static int64_t pat_next_ms, lux_cycle_at, lux_window_end;
#endif

/*
 * Stage blink codes on LED1 while not connected (own thread, so they run even while main() is stuck in an ESP call):
 * N short blinks, then a 1.5 s pause, repeated.  1 = ESP does not answer AT (power, EN, TX/RX swapped, baud),
 * 2 = ESP answers, Wi-Fi join (SSID/password/2.4 GHz), 3 = Wi-Fi up, TLS to the broker, 4 = TLS up, MQTT CONNECT,
 * 5 = ESP UART/EN GPIO not ready, 6 = no SSID in wifi.conf.  0 = connected: LED1 back to publish/alarm, LED2 on.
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
	for (;;) {
		uint8_t n = stage;

		if (n == ST_RUN) {
			k_msleep(200);
			continue;
		}
		for (uint8_t i = 0; i < n && stage != ST_RUN; i++) {
			gpio_pin_set_dt(&led1, 1);
			k_msleep(200);
			gpio_pin_set_dt(&led1, 0);
			k_msleep(300);
		}
		k_msleep(1500);
	}
}

/* cooperative (above main): starts after main() configured the LEDs */
K_THREAD_DEFINE(stage_led, 512, stage_led_fn, NULL, NULL, NULL, -1, 0, 1500);

static void set_mqtt_led(bool up)
{
	mqtt_up = up;
#if defined(CONFIG_APP_LUX_ENABLED)
	if (pat_active) {
		return;
	}
#endif
	gpio_pin_set_dt(&led2, up ? 1 : 0);
}

#if defined(CONFIG_APP_LUX_ENABLED)
static void lux_led_start(void)
{
	int64_t now = k_uptime_get();

	(void)lux_src_init();
	lux_window = true;
	lux_cycle_at = now + 2000; /* first result after the worker probed */
	lux_window_end = now + APP_LUX_LED_WINDOW_MS;
}

static void lux_led_tick(int64_t now)
{
	if (pat_active) {
		if (now < pat_next_ms) {
			return;
		}
		if (pat_on) {
			pat_on = false;
			gpio_pin_set_dt(&led2, 0);
			if (--pat_blinks == 0) {
				pat_active = false;
				gpio_pin_set_dt(&led2, mqtt_up ? 1 : 0);
			} else {
				pat_next_ms = now + 250;
			}
		} else {
			pat_on = true;
			gpio_pin_set_dt(&led2, 1);
			pat_next_ms = now + pat_on_ms;
		}
		return;
	}
	if (lux_window && now >= lux_cycle_at) {
		bool found = lux_src_probe_now();

		pat_blinks = found ? 3 : 1;
		pat_on_ms = found ? 150 : 2000;
		pat_active = pat_on = true;
		gpio_pin_set_dt(&led2, 1);
		pat_next_ms = now + pat_on_ms;
		lux_cycle_at = now + APP_LUX_LED_PERIOD_MS;
		if (found || now >= lux_window_end) {
			lux_window = false;
		}
	}
}
#endif

static void poll_inputs(void)
{
	int64_t now = k_uptime_get();
	bool pressed = gpio_pin_get_dt(&sw1) > 0;

	if (pressed && !sw1_prev) {
		sw1_count++;
		sw1_event = true;
		gas_ack(&gas);
	}
	sw1_prev = pressed;
	gas_tick(now);
#if defined(CONFIG_APP_LUX_ENABLED)
	lux_led_tick(now);
#endif
	if (stage != ST_RUN) {
		return; /* LED1 shows the stage code */
	}
	if (gas.alarm) {
		/* fast blink while alarm */
		if (now >= led1_toggle_at) {
			gpio_pin_toggle_dt(&led1);
			led1_toggle_at = now + APP_LED_ALARM_MS;
		}
		led1_off_at = 0;
		return;
	}
	if (led1_off_at != 0 && now >= led1_off_at) {
		gpio_pin_set_dt(&led1, 0);
		led1_off_at = 0;
	} else if (led1_off_at == 0 && led1_toggle_at != 0) {
		/* alarm just ended */
		gpio_pin_set_dt(&led1, 0);
		led1_toggle_at = 0;
	}
}

/* Idle for ms while serving the ESP link and the inputs. */
static void idle_ms(uint32_t ms)
{
	int64_t end = k_uptime_get() + ms;

	while (k_uptime_get() < end) {
		esp_at_pump(20);
		poll_inputs();
		ota_alive();
	}
}

static void blink(void)
{
	if (gas.alarm) {
		return;
	}
	gpio_pin_set_dt(&led1, 1);
	led1_off_at = k_uptime_get() + APP_LED_BLINK_MS;
}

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
	if (last_sync_ms < 0) {
		return 0;
	}
	return epoch_base + (k_uptime_seconds() - epoch_base_up);
}

static void sync_time(void)
{
	uint32_t e;

	if (last_sync_ms >= 0 && k_uptime_get() - last_sync_ms < APP_TIME_RESYNC_S * 1000LL) {
		return;
	}
	if (esp_at_epoch(&e) == 0 && e >= ESP_EPOCH_MIN) {
		epoch_base = e;
		epoch_base_up = (uint32_t)k_uptime_seconds();
		last_sync_ms = k_uptime_get();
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

static int publish_state(void)
{
	int rssi = 0;
	int n;
	struct gas_json_in in;

	sync_time();
	if (esp_at_rssi(&rssi) != 0) {
		rssi = 0;
	}
	in = (struct gas_json_in){
		.node = CONFIG_APP_NODE_ID,
		.fw = APP_VERSION_STRING,
		.uptime_s = (uint32_t)k_uptime_seconds(),
		.ts = wall_ts(),
		.rssi = rssi,
		.sw1 = sw1_count,
		.g = &gas,
	};
#if defined(CONFIG_APP_LUX_ENABLED)
	in.lux_enabled = 1;
	in.lux_dl = lux_src_read_dl();
	in.lux_diag = lux_src_diag();
#endif
	n = gas_build_json(json, sizeof(json), &in);
	if (n <= 0) {
		return -EMSGSIZE;
	}
	return publish(APP_TOPIC_STATE, json, (size_t)n);
}

static int publish_all(void)
{
	int ret = publish_state();

	if (ret == 0) {
		/* repeat "online": a stale last will may land after a quick reconnect */
		ret = publish(APP_TOPIC_STATUS, "online", 6);
	}
	if (ret == 0) {
		blink();
		LOG_INF("state published");
	}
	return ret;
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
	pingresp = false;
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
		poll_inputs();
	}
	if (connack_rc != 0) {
		LOG_WRN("CONNACK missing or refused (%d)", connack_rc);
		return -ECONNREFUSED;
	}
	return 0;
}

/* One MQTT session; returns when it is lost. */
static void session(void)
{
	int64_t now = k_uptime_get();
	int64_t next_state = now; /* publish at once */
	int64_t last_tx = now;
	int64_t ping_deadline = 0;
	int64_t next_log = now;
	bool subscribed = !ota_enabled();
	bool first_log = true; /* retained: how this connection came up, readable at any time */

	sw1_event = false;
	for (;;) {
		esp_at_pump(20);
		poll_inputs();
		ota_alive();
		now = k_uptime_get();

		if (!esp_at_link_up() || esp_at_stream_error() || esp_at_wifi_lost() || proto_err) {
			LOG_WRN("link lost");
			return;
		}
		if (pingresp) {
			pingresp = false;
			ping_deadline = 0;
		}
		if (ping_deadline != 0 && now > ping_deadline) {
			LOG_WRN("no PINGRESP");
			return;
		}
		if (now >= next_state || sw1_event || gas_event) {
			sw1_event = false;
			gas_event = false;
			if (publish_all() != 0) {
				return;
			}
			now = k_uptime_get();
			next_state = now + CONFIG_APP_MQTT_STATE_INTERVAL_S * 1000LL;
			last_tx = now;
			ota_confirm();
		} else if (ping_deadline == 0 && now - last_tx >= APP_KEEPALIVE_S * 500LL) {
			int n = mqtt_build_pingreq(tx_buf, sizeof(tx_buf));

			if (esp_at_send(tx_buf, (size_t)n) != 0) {
				return;
			}
			last_tx = k_uptime_get();
			ping_deadline = last_tx + APP_PINGRESP_WAIT_MS;
		} else if (!subscribed) {
			int n = mqtt_build_subscribe(tx_buf, sizeof(tx_buf), 1, APP_TOPIC_OTA_CMD);

			if (esp_at_send(tx_buf, (size_t)n) != 0) {
				return;
			}
			subscribed = true;
		} else if (rx_ready) {
			size_t len;
			uint8_t *msg;

			rx_ready = false;
			msg = mqtt_rx_payload(&mrx, APP_TOPIC_OTA_CMD, &len);
			if (msg != NULL) {
				ota_handle(msg, len);
			}
		} else if (now >= next_log && log_ring.lines != 0) {
			/* does not touch last_tx: keep-alive works as without the log */
			if (publish_log(first_log) != 0) {
				return;
			}
			first_log = false;
			next_log = k_uptime_get() + APP_LOG_PERIOD_MS;
		} else if (ota_enabled()) {
			ota_poll();
		}
	}
}

int main(void)
{
	bool configured = false;
	bool joined = false;
	unsigned int fails = 0;
	uint32_t backoff = APP_BACKOFF_MIN_S;
	char mac_tail[8] = "";

	if (!gpio_is_ready_dt(&led1) || !gpio_is_ready_dt(&led2) || !gpio_is_ready_dt(&sw1)) {
		return 0;
	}
	gpio_pin_configure_dt(&led1, GPIO_OUTPUT_ACTIVE);
	gpio_pin_configure_dt(&led2, GPIO_OUTPUT_ACTIVE);
	gpio_pin_configure_dt(&sw1, GPIO_INPUT);
	log_start();
	ota_setup(APP_VERSION_STRING, ota_send);
	k_msleep(1000); /* power-up sign: LED1 + LED2 on for 1 s = firmware runs */
	gpio_pin_set_dt(&led1, 0);
	gpio_pin_set_dt(&led2, 0);
	gas_init(&gas, CONFIG_APP_GAS_WARMUP_S, CONFIG_APP_GAS_ALARM_MV, CONFIG_APP_GAS_HYST_MV);
	if (gas_src_init() != 0) {
		LOG_ERR("gas source init failed, reporting gas_mv -1");
	}
#if defined(CONFIG_APP_LUX_ENABLED)
	lux_led_start();
#endif
	LOG_INF("bathroom_node %s, node %s", APP_VERSION_STRING, CONFIG_APP_NODE_ID);

	if (esp_at_init() != 0) {
		LOG_ERR("ESP UART/reset GPIO not ready");
		set_stage(ST_HW);
		for (;;) {
			k_msleep(1000);
		}
	}
	esp_at_set_rx_handler(on_rx_byte);
	if (CONFIG_APP_WIFI_SSID[0] == '\0') {
		LOG_ERR("No Wi-Fi SSID configured (wifi.conf)");
	}

	for (;;) {
		int ret = 0;

		if (CONFIG_APP_WIFI_SSID[0] == '\0') {
			set_stage(ST_NOSSID);
			idle_ms(5000);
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
			if (ret) {
				esp_at_tcp_close();
			}
		}
		if (ret == 0) {
			set_stage(ST_RUN);
			gpio_pin_set_dt(&led1, 0);
			set_mqtt_led(true);
			LOG_INF("MQTT connected");
			fails = 0;
			backoff = APP_BACKOFF_MIN_S;
			session();
			set_mqtt_led(false);
			set_stage(ST_TLS);
			esp_at_tcp_close();
			LOG_WRN("MQTT session ended");
		} else {
			fails++;
			if (fails % APP_RESET_AFTER_FAIL == 0) {
				LOG_WRN("%u failures: hardware reset of the ESP", fails);
				configured = false;
			}
		}
		LOG_INF("retry in %u s", (unsigned int)backoff);
		idle_ms(backoff * 1000U);
		backoff = MIN(backoff * 2U, APP_BACKOFF_MAX_S);
	}
	return 0;
}
