#include "esp_at_util.h"

#include <string.h>

void esp_parser_init(struct esp_parser *p)
{
	memset(p, 0, sizeof(*p));
}

static enum esp_ev classify(const char *s)
{
	if (strcmp(s, "OK") == 0) {
		return ESP_EV_OK;
	}
	if (strcmp(s, "ERROR") == 0) {
		return ESP_EV_ERROR;
	}
	if (strcmp(s, "FAIL") == 0) {
		return ESP_EV_FAIL;
	}
	if (strcmp(s, "SEND OK") == 0) {
		return ESP_EV_SEND_OK;
	}
	if (strcmp(s, "SEND FAIL") == 0) {
		return ESP_EV_SEND_FAIL;
	}
	if (strcmp(s, "ready") == 0) {
		return ESP_EV_READY;
	}
	if (strcmp(s, "CLOSED") == 0) {
		return ESP_EV_CLOSED;
	}
	if (strcmp(s, "WIFI DISCONNECT") == 0) {
		return ESP_EV_WIFI_DISCONNECT;
	}
	return ESP_EV_LINE;
}

/* Called at ':' of a line that starts with "+IPD,". */
static enum esp_ev ipd_header(struct esp_parser *p)
{
	uint32_t n = 0;
	unsigned int digits = 0;

	for (size_t i = 5; i < p->len; i++) {
		char c = p->line[i];

		if (c < '0' || c > '9' || ++digits > 5) {
			return ESP_EV_IPD_BAD;
		}
		n = n * 10u + (uint32_t)(c - '0');
	}
	if (digits == 0 || n == 0) {
		return ESP_EV_IPD_BAD;
	}
	p->ipd_left = n;
	p->ipd_drop = n > ESP_IPD_MAX;
	return p->ipd_drop ? ESP_EV_IPD_BAD : ESP_EV_NONE;
}

enum esp_ev esp_parser_feed(struct esp_parser *p, uint8_t b)
{
	if (p->ipd_left > 0) {
		p->ipd_left--;
		if (p->ipd_drop) {
			return ESP_EV_NONE;
		}
		p->data = b;
		return ESP_EV_DATA;
	}

	if (b == '\r') {
		return ESP_EV_NONE;
	}
	if (b == '\n') {
		enum esp_ev ev = ESP_EV_NONE;

		if (p->len > 0) {
			p->line[p->len] = '\0';
			ev = p->junk ? ESP_EV_LINE : classify(p->line);
		}
		p->len = 0;
		p->junk = false;
		return ev;
	}
	if (b == '>' && p->len == 0) {
		return ESP_EV_PROMPT;
	}
	if (b == ' ' && p->len == 0) {
		return ESP_EV_NONE; /* blank after the '>' prompt */
	}
	if (b == ':' && !p->junk && p->len >= 5 && memcmp(p->line, "+IPD,", 5) == 0) {
		enum esp_ev ev = ipd_header(p);

		p->len = 0;
		return ev;
	}
	if (b == 0) {
		p->junk = true;
		return ESP_EV_NONE;
	}
	if (p->len < ESP_LINE_MAX - 1) {
		p->line[p->len++] = (char)b;
	} else {
		p->junk = true;
	}
	return ESP_EV_NONE;
}

int at_escape(char *out, size_t cap, const char *in)
{
	size_t o = 0;

	if (out == NULL || in == NULL || cap == 0) {
		return -1;
	}
	for (; *in != '\0'; in++) {
		bool esc = *in == '\\' || *in == '"' || *in == ',';

		if (o + (esc ? 2u : 1u) >= cap) {
			out[0] = '\0';
			return -1;
		}
		if (esc) {
			out[o++] = '\\';
		}
		out[o++] = *in;
	}
	out[o] = '\0';
	return (int)o;
}

int at_parse_rssi(const char *line, int *rssi)
{
	/* rssi is the 2nd number after the quoted BSSID; AT 1.7.4 appends more fields */
	const char *last = strrchr(line, '"');
	int sign = 1;
	int v = 0;
	unsigned int digits = 0;

	if (last == NULL || last[1] != ',') {
		return -1;
	}
	last = strchr(last + 2, ',');
	if (last == NULL) {
		return -1;
	}
	last++;
	if (*last == '-') {
		sign = -1;
		last++;
	}
	for (; *last >= '0' && *last <= '9'; last++) {
		if (++digits > 3) {
			return -1;
		}
		v = v * 10 + (*last - '0');
	}
	if (digits == 0 || (*last != '\0' && *last != ' ' && *last != ',')) {
		return -1;
	}
	*rssi = sign * v;
	return 0;
}

static int hexval(char c)
{
	if (c >= '0' && c <= '9') {
		return c - '0';
	}
	if (c >= 'a' && c <= 'f') {
		return c - 'a' + 10;
	}
	if (c >= 'A' && c <= 'F') {
		return c - 'A' + 10;
	}
	return -1;
}

int at_parse_mac_tail(const char *line, char *out, size_t cap)
{
	const char *q = strchr(line, '"');
	char mac[6];
	static const char hex[] = "0123456789abcdef";

	if (q == NULL || cap < 7) {
		return -1;
	}
	q++;
	/* aa:bb:cc:dd:ee:ff" */
	for (int i = 0; i < 6; i++) {
		int h = hexval(q[i * 3]);
		int l = hexval(q[i * 3 + 1]);

		if (h < 0 || l < 0 || (i < 5 && q[i * 3 + 2] != ':') ||
		    (i == 5 && q[i * 3 + 2] != '"')) {
			return -1;
		}
		mac[i] = (char)(h * 16 + l);
	}
	for (int i = 0; i < 3; i++) {
		out[i * 2] = hex[((unsigned char)mac[3 + i]) >> 4];
		out[i * 2 + 1] = hex[((unsigned char)mac[3 + i]) & 15];
	}
	out[6] = '\0';
	return 0;
}

static int month_of(const char *s)
{
	static const char names[] = "JanFebMarAprMayJunJulAugSepOctNovDec";

	for (int m = 0; m < 12; m++) {
		if (memcmp(s, names + m * 3, 3) == 0) {
			return m + 1;
		}
	}
	return 0;
}

static bool num2(const char *s, int lo, int hi, int *v)
{
	if (s[0] < '0' || s[0] > '9' || s[1] < '0' || s[1] > '9') {
		return false;
	}
	*v = (s[0] - '0') * 10 + (s[1] - '0');
	return *v >= lo && *v <= hi;
}

int at_parse_sntp(const char *line, uint32_t *epoch)
{
	static const char pfx[] = "+CIPSNTPTIME:";
	const char *s;
	int mon, day, hh, mm, ss, year = 0;

	if (strncmp(line, pfx, sizeof(pfx) - 1) != 0) {
		return -1;
	}
	s = line + sizeof(pfx) - 1;
	/* "Thu Aug 04 10:15:03 2016" (day 'DD' may be space padded) */
	if (strlen(s) < 24 || s[3] != ' ' || s[7] != ' ' || s[10] != ' ' || s[13] != ':' ||
	    s[16] != ':' || s[19] != ' ') {
		return -1;
	}
	mon = month_of(s + 4);
	if (mon == 0) {
		return -1;
	}
	if (s[8] == ' ') {
		if (s[9] < '0' || s[9] > '9') {
			return -1;
		}
		day = s[9] - '0';
	} else if (!num2(s + 8, 1, 31, &day)) {
		return -1;
	}
	if (!num2(s + 11, 0, 23, &hh) || !num2(s + 14, 0, 59, &mm) || !num2(s + 17, 0, 60, &ss)) {
		return -1;
	}
	for (int i = 0; i < 4; i++) {
		if (s[20 + i] < '0' || s[20 + i] > '9') {
			return -1;
		}
		year = year * 10 + (s[20 + i] - '0');
	}
	if (year < 1970 || year > 2105 || day < 1) {
		return -1;
	}

	/* days from civil (Howard Hinnant) */
	{
		int y = year - (mon <= 2);
		int era = y / 400;
		unsigned yoe = (unsigned)(y - era * 400);
		unsigned doy = (unsigned)((153 * (mon + (mon > 2 ? -3 : 9)) + 2) / 5 + day - 1);
		unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
		int64_t days = (int64_t)era * 146097 + (int64_t)doe - 719468;
		int64_t t = days * 86400 + hh * 3600 + mm * 60 + ss;

		if (t < 0 || t > 0xFFFFFFFFLL) {
			return -1;
		}
		*epoch = (uint32_t)t;
	}
	return 0;
}
