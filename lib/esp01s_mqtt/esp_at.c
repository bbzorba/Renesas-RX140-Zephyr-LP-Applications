#include "esp_at.h"

#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/ring_buffer.h>

#include "esp_at_util.h"

LOG_MODULE_REGISTER(esp_at, LOG_LEVEL_INF);

#define RX_RING_SIZE 1024
#define CMD_MAX      288
#define CAP_MAX      128

enum {
	F_OK = BIT(0),
	F_ERROR = BIT(1), /* ERROR or FAIL */
	F_SEND_OK = BIT(2),
	F_SEND_FAIL = BIT(3),
	F_READY = BIT(4),
	F_CLOSED = BIT(5),
	F_PROMPT = BIT(6),
};

static const struct device *const uart = DEVICE_DT_GET(DT_NODELABEL(esp_uart));
static const struct gpio_dt_spec rst = GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), esp_reset_gpios);

RING_BUF_DECLARE(rx_ring, RX_RING_SIZE);
static K_SEM_DEFINE(rx_sem, 0, 1);
static volatile bool rx_lost;

static struct esp_parser parser;
static uint32_t flags;
static bool link_up;
static bool stream_err;
static bool wifi_lost;
static bool powered_off;
static void (*rx_handler)(uint8_t);

/* capture of one response line */
static const char *cap_prefix;
static char *cap_out;
static size_t cap_size;
static bool cap_done;

/*
 * RX guard: a receive line that is held low or floats (ESP unpowered, in reset or broken) gives a framing error every
 * character time; the error interrupt could then starve every thread. RX_ERR_STREAK errors without a good byte stop the
 * RX interrupts for RX_OFF_MS; drain() turns them back on. Single errors only drop that byte: the ESP gives one when it
 * switches from 74880 to 115200 baud, right before it prints "ready".
 */
#define RX_ERR_STREAK 24U
#define RX_OFF_MS 10U
#define RX_PER_IRQ 16 /* bound of the receive loop in the ISR */
static volatile bool rx_off;
static volatile uint32_t rx_off_at;
static volatile uint32_t rx_err_count;
static uint32_t err_streak; /* ISR only */

static void uart_isr(const struct device *dev, void *user)
{
	ARG_UNUSED(user);

	/* Not uart_irq_is_pending(): the RX SCI driver also reports an idle transmitter there (see esp_at_init()),
	 * which made this loop endless and froze the MCU on the first received byte. */
	for (int i = 0; i < RX_PER_IRQ && uart_irq_update(dev); i++) {
		uint8_t buf[16];
		int n;

		if (uart_err_check(dev) != 0) {
			uint8_t junk;

			rx_lost = true;
			rx_err_count++;
			(void)uart_fifo_read(dev, &junk, 1);
			if (++err_streak < RX_ERR_STREAK) {
				break;
			}
			err_streak = 0;
			uart_irq_rx_disable(dev);
			rx_off_at = k_uptime_get_32();
			rx_off = true;
			k_sem_give(&rx_sem);
			break;
		}
		if (!uart_irq_rx_ready(dev)) {
			break;
		}
		n = uart_fifo_read(dev, buf, sizeof(buf));
		if (n > 0) {
			err_streak = 0;
			if (ring_buf_put(&rx_ring, buf, (uint32_t)n) < (uint32_t)n) {
				rx_lost = true;
			}
			k_sem_give(&rx_sem);
		}
	}
}

int esp_at_init(void)
{
	if (!device_is_ready(uart) || !gpio_is_ready_dt(&rst)) {
		return -ENODEV;
	}
	esp_parser_init(&parser);
	/* logical 1 = reset asserted; start with the ESP running */
	if (gpio_pin_configure_dt(&rst, GPIO_OUTPUT_INACTIVE) != 0) {
		return -EIO;
	}
	/* Zephyr v4.4.0's RX SCI driver leaves the TX interrupts enabled after init; TX is polled here */
	uart_irq_tx_disable(uart);
	uart_irq_callback_user_data_set(uart, uart_isr, NULL);
	uart_irq_rx_enable(uart);
	uart_irq_err_enable(uart); /* rx_enable() alone does not: an unseen error would block reception */
	return 0;
}

static void on_event(enum esp_ev ev)
{
	switch (ev) {
	case ESP_EV_OK:
		flags |= F_OK;
		break;
	case ESP_EV_ERROR:
	case ESP_EV_FAIL:
		flags |= F_ERROR;
		break;
	case ESP_EV_SEND_OK:
		flags |= F_SEND_OK;
		break;
	case ESP_EV_SEND_FAIL:
		flags |= F_SEND_FAIL;
		break;
	case ESP_EV_READY:
		flags |= F_READY;
		break;
	case ESP_EV_CLOSED:
		flags |= F_CLOSED;
		link_up = false;
		break;
	case ESP_EV_WIFI_DISCONNECT:
		wifi_lost = true;
		break;
	case ESP_EV_PROMPT:
		flags |= F_PROMPT;
		break;
	case ESP_EV_DATA:
		if (rx_handler != NULL) {
			rx_handler(parser.data);
		}
		break;
	case ESP_EV_IPD_BAD:
		stream_err = true;
		LOG_WRN("bad or oversized +IPD dropped");
		break;
	case ESP_EV_LINE:
		if (cap_prefix != NULL && !cap_done &&
		    strncmp(parser.line, cap_prefix, strlen(cap_prefix)) == 0) {
			strncpy(cap_out, parser.line, cap_size - 1);
			cap_out[cap_size - 1] = '\0';
			cap_done = true;
		}
		break;
	default:
		break;
	}
}

static void drain(void)
{
	uint8_t buf[32];
	uint32_t n;

	if (rx_off && (k_uptime_get_32() - rx_off_at) >= RX_OFF_MS) {
		uint8_t junk;

		(void)uart_err_check(uart);
		while (uart_fifo_read(uart, &junk, 1) > 0) {
		}
		rx_off = false;
		uart_irq_rx_enable(uart);
	}

	while ((n = ring_buf_get(&rx_ring, buf, sizeof(buf))) > 0) {
		for (uint32_t i = 0; i < n; i++) {
			on_event(esp_parser_feed(&parser, buf[i]));
		}
	}
	if (rx_lost) {
		rx_lost = false;
		stream_err = true;
		esp_parser_init(&parser);
	}
}

/* Returns the set of 'mask' flags that are set, or 0 on timeout. */
static uint32_t wait_flags(uint32_t mask, int timeout_ms)
{
	int64_t end = k_uptime_get() + timeout_ms;

	for (;;) {
		int64_t left;

		drain();
		if ((flags & mask) != 0) {
			return flags & mask;
		}
		left = end - k_uptime_get();
		if (left <= 0) {
			return 0;
		}
		(void)k_sem_take(&rx_sem, K_MSEC(MIN(left, 50)));
	}
}

void esp_at_pump(uint32_t ms)
{
	drain();
	if (ms > 0) {
		(void)k_sem_take(&rx_sem, K_MSEC(ms));
		drain();
	}
}

static void tx_bytes(const uint8_t *d, size_t n)
{
	for (size_t i = 0; i < n; i++) {
		uart_poll_out(uart, d[i]);
	}
}

static void tx_str(const char *s)
{
	tx_bytes((const uint8_t *)s, strlen(s));
}

/* Sends cmd + CRLF and waits for OK. prefix: copy the first response line starting with it. */
static int cmd(const char *c, const char *prefix, char *out, size_t outsz, int timeout_ms)
{
	uint32_t f;

	drain();
	flags = 0;
	cap_prefix = prefix;
	cap_out = out;
	cap_size = outsz;
	cap_done = false;
	if (out != NULL && outsz > 0) {
		out[0] = '\0';
	}
	tx_str(c);
	tx_str("\r\n");
	f = wait_flags(F_OK | F_ERROR, timeout_ms);
	cap_prefix = NULL;
	if (f & F_ERROR) {
		return -EIO;
	}
	return (f & F_OK) ? 0 : -ETIMEDOUT;
}

void esp_at_power_off(void)
{
	gpio_pin_set_dt(&rst, 1);
	uart_irq_rx_disable(uart); /* the line may float now */
	uart_irq_err_disable(uart);
	link_up = false;
	powered_off = true;
}

int esp_at_hw_reset(void)
{
	if (powered_off) {
		uint8_t junk;

		powered_off = false;
		(void)uart_err_check(uart);
		while (uart_fifo_read(uart, &junk, 1) > 0) {
		}
		ring_buf_reset(&rx_ring);
		esp_parser_init(&parser);
		rx_off = false;
		uart_irq_rx_enable(uart);
		uart_irq_err_enable(uart);
	}
	drain();
	flags = 0;
	link_up = false;
	wifi_lost = false;
	gpio_pin_set_dt(&rst, 1);
	k_msleep(100);
	gpio_pin_set_dt(&rst, 0);
	/* the boot ROM prints at 74880 baud (garbage here), then "ready" */
	if (wait_flags(F_READY, 6000) != 0) {
		return 0;
	}
	/* no "ready": RST not wired (or ESP held up)? try a soft reset */
	LOG_WRN("no ready after RST pin pulse, trying AT+RST");
	flags = 0;
	(void)cmd("AT+RST", NULL, NULL, 0, 2000);
	if (wait_flags(F_READY, 6000) != 0) {
		return 0;
	}
	for (int i = 0; i < 3; i++) {
		if (cmd("AT", NULL, NULL, 0, 1000) == 0) {
			return 0;
		}
	}
	return -ETIMEDOUT;
}

int esp_at_basic_init(char *mac_tail, size_t cap)
{
	char line[CAP_MAX];
	int ret;

	if (mac_tail != NULL && cap > 0) {
		mac_tail[0] = '\0';
	}
	ret = cmd("ATE0", NULL, NULL, 0, 2000);
	if (ret) {
		return ret;
	}
	if (cmd("AT+GMR", "AT version", line, sizeof(line), 2000) == 0 && line[0] != '\0') {
		LOG_INF("%s", line);
	}
	ret = cmd("AT+CWMODE_CUR=1", NULL, NULL, 0, 2000);
	if (ret) {
		return ret;
	}
	ret = cmd("AT+CIPMUX=0", NULL, NULL, 0, 2000);
	if (ret) {
		return ret;
	}
	if (mac_tail != NULL && cap >= 7 &&
	    cmd("AT+CIPSTAMAC_CUR?", "+CIPSTAMAC_CUR:", line, sizeof(line), 2000) == 0) {
		if (at_parse_mac_tail(line, mac_tail, cap) != 0) {
			mac_tail[0] = '\0';
		}
	}
	return 0;
}

int esp_at_join(const char *ssid, const char *psk)
{
	char c[CMD_MAX];
	char es[2 * 32 + 1];
	char ep[2 * 64 + 1];
	int n;

	if (strlen(ssid) == 0 || strlen(ssid) > 32 || strlen(psk) > 63) {
		return -EINVAL;
	}
	if (at_escape(es, sizeof(es), ssid) < 0 || at_escape(ep, sizeof(ep), psk) < 0) {
		return -EINVAL;
	}
	n = snprintf(c, sizeof(c), "AT+CWJAP_CUR=\"%s\",\"%s\"", es, ep);
	if (n < 0 || n >= (int)sizeof(c)) {
		return -EINVAL;
	}
	/* never log c: it contains the PSK */
	wifi_lost = false;
	n = cmd(c, NULL, NULL, 0, 25000);
	memset(c, 0, sizeof(c));
	memset(ep, 0, sizeof(ep));
	if (n == 0) {
		/* the join itself reports "WIFI DISCONNECT" when the ESP was already on an AP */
		wifi_lost = false;
	}
	return n;
}

int esp_at_ssl_prepare(const char *sntp_server, bool verify)
{
	char c[CMD_MAX];
	char e[2 * 64 + 1];
	int ret;

	if (at_escape(e, sizeof(e), sntp_server) < 0) {
		return -EINVAL;
	}
	snprintf(c, sizeof(c), "AT+CIPSNTPCFG=1,0,\"%s\"", e);
	ret = cmd(c, NULL, NULL, 0, 3000);
	if (ret) {
		LOG_WRN("SNTP config failed (%d), no ts", ret);
	}
	ret = cmd("AT+CIPSSLSIZE=4096", NULL, NULL, 0, 2000);
	if (ret) {
		return ret;
	}
	if (verify) {
		/* fail closed: if the firmware cannot verify, do not connect */
		ret = cmd("AT+CIPSSLCCONF=2", NULL, NULL, 0, 2000);
		if (ret) {
			LOG_ERR("AT+CIPSSLCCONF failed (%d): cannot verify the server", ret);
			return ret;
		}
	}
	return 0;
}

int esp_at_tcp_open_ssl(const char *host, uint16_t port)
{
	char c[CMD_MAX];
	char e[2 * 64 + 1];
	int n;
	uint32_t f;

	if (strlen(host) == 0 || strlen(host) > 64 || at_escape(e, sizeof(e), host) < 0) {
		return -EINVAL;
	}
	n = snprintf(c, sizeof(c), "AT+CIPSTART=\"SSL\",\"%s\",%u", e, (unsigned int)port);
	if (n < 0 || n >= (int)sizeof(c)) {
		return -EINVAL;
	}
	stream_err = false;
	drain();
	flags = 0;
	tx_str(c);
	tx_str("\r\n");
	f = wait_flags(F_OK | F_ERROR | F_CLOSED, 25000);
	if ((f & (F_ERROR | F_CLOSED)) != 0 || (f & F_OK) == 0) {
		return (f & F_OK) ? -ECONNRESET : -ECONNREFUSED;
	}
	link_up = true;
	stream_err = false;
	return 0;
}

void esp_at_tcp_close(void)
{
	if (link_up) {
		(void)cmd("AT+CIPCLOSE", NULL, NULL, 0, 2000);
	}
	link_up = false;
}

int esp_at_send(const uint8_t *data, size_t len)
{
	char c[24];
	uint32_t f;

	if (data == NULL || len == 0 || len > 2048 || !link_up) {
		return -EINVAL;
	}
	snprintf(c, sizeof(c), "AT+CIPSEND=%u", (unsigned int)len);
	drain();
	flags = 0;
	tx_str(c);
	tx_str("\r\n");
	f = wait_flags(F_PROMPT | F_ERROR | F_CLOSED, 3000);
	if ((f & F_PROMPT) == 0) {
		link_up = false;
		return -EIO;
	}
	tx_bytes(data, len);
	f = wait_flags(F_SEND_OK | F_SEND_FAIL | F_ERROR | F_CLOSED, 8000);
	if ((f & F_SEND_OK) == 0) {
		link_up = false;
		return -EIO;
	}
	return 0;
}

int esp_at_rssi(int *rssi)
{
	char line[CAP_MAX];
	int ret = cmd("AT+CWJAP_CUR?", "+CWJAP_CUR:", line, sizeof(line), 3000);

	if (ret) {
		return ret;
	}
	return at_parse_rssi(line, rssi) == 0 ? 0 : -EBADMSG;
}

int esp_at_epoch(uint32_t *epoch)
{
	char line[CAP_MAX];
	int ret = cmd("AT+CIPSNTPTIME?", "+CIPSNTPTIME:", line, sizeof(line), 3000);

	if (ret) {
		return ret;
	}
	return at_parse_sntp(line, epoch) == 0 ? 0 : -EBADMSG;
}

void esp_at_set_rx_handler(void (*cb)(uint8_t))
{
	rx_handler = cb;
}

bool esp_at_link_up(void)
{
	return link_up;
}

bool esp_at_stream_error(void)
{
	return stream_err;
}

bool esp_at_wifi_lost(void)
{
	return wifi_lost;
}
