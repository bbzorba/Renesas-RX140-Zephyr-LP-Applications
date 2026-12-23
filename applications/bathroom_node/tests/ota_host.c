/* Runs ota_proto.c on the PC for test_ota.py. stdin: "M <ms> <hex>" message, "T <ms>" tick; stdout: "S <hex>", "." */
#include <stdio.h>
#include <string.h>

#include "ota_proto.h"

#define SLOT (108 * 1024)
static uint8_t flash[SLOT];
static int finished, begins;

static int begin(uint8_t type, uint32_t size)
{
	begins++;
	return (type == 'A' || type == 'B') && size <= SLOT - 4096 ? 0 : OTA_E_SIZE;
}
static int wr(uint32_t off, const uint8_t *d, size_t n)
{
	if (off % OTA_CHUNK != 0 || off + n > SLOT) {
		return -1;
	}
	memcpy(flash + off, d, n);
	return 0;
}
static int rd(uint32_t off, uint8_t *d, size_t n)
{
	memcpy(d, flash + off, n);
	return 0;
}
static int finish(uint8_t type, uint32_t size)
{
	(void)type;
	(void)size;
	finished++;
	return 0;
}
static int nonce(uint8_t o[OTA_NONCE])
{
	static uint8_t c;

	memset(o, ++c, OTA_NONCE);
	return 0;
}
static void snd(const uint8_t *m, size_t n)
{
	printf("S ");
	while (n-- > 0) {
		printf("%02x", *m++);
	}
	printf("\n");
}

int main(int argc, char **argv)
{
	static const struct ota_ops ops = { begin, wr, rd, finish, nonce, snd };
	static char line[4096];
	static uint8_t m[2048];
	struct ota o;
	uint8_t key[32];

	for (int i = 0; argc > 1 && i < 32; i++) {
		sscanf(argv[1] + 2 * i, "%2hhx", &key[i]);
	}
	ota_init(&o, &ops, key, "1.2.3");
	while (fgets(line, sizeof(line), stdin) != NULL) {
		long ms;
		int at = 0;
		size_t n = 0;

		if (sscanf(line, "M %ld %n", &ms, &at) == 1) {
			while (sscanf(line + at + 2 * n, "%2hhx", &m[n]) == 1) {
				n++;
			}
			ota_msg(&o, m, n, ms);
		} else if (sscanf(line, "T %ld", &ms) == 1) {
			ota_tick(&o, ms);
		} else if (line[0] == 'Q') { /* state + image */
			struct sha256 s;
			uint8_t h[32];

			sha256_init(&s);
			sha256_add(&s, flash, o.size);
			sha256_end(&s, h);
			printf("I %d %d %d ", finished, begins, o.active);
			for (int i = 0; i < 32; i++) {
				printf("%02x", h[i]);
			}
			printf("\n");
		}
		printf(".\n");
		fflush(stdout);
	}
	return 0;
}
