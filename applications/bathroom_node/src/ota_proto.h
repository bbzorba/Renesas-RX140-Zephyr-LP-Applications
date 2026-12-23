/*
 * OTA transfer over MQTT (see OTA.md). The broker is public and the image contains the Wi-Fi password, so every chunk
 * is encrypted and authenticated with keys derived from the device's OTA key and a nonce from each side.
 * Pure C: flash and the reply channel are callbacks, also built by tests/.
 *
 *  PC -> node  H pc_nonce[16]
 *  node -> PC  N pc_nonce[16] node_nonce[16] mac[16] fw...
 *  PC -> node  S type size[4] sha256[32] mac[16]
 *  node -> PC  R offset[4]                    (repeated until the chunk arrives)
 *  PC -> node  D offset[4] cipher[1..512] mac[16]
 *  node -> PC  F type  or  E code
 */
#ifndef OTA_PROTO_H
#define OTA_PROTO_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "sha256.h"

#define OTA_CHUNK     512
#define OTA_NONCE     16
#define OTA_MAC       16
#define OTA_MSG_MAX   (1 + 4 + OTA_CHUNK + OTA_MAC)
#define OTA_RETRY_MS  3000
#define OTA_RETRY_MAX 60 /* gives up after 3 min without a valid chunk */
#define OTA_HELLO_MS  1000

enum ota_type { OTA_APP = 'A', OTA_BOOT = 'B' };
enum ota_err { OTA_E_SIZE = 'z', OTA_E_FLASH = 'f', OTA_E_HASH = 'h', OTA_E_IMAGE = 'i', OTA_E_BUSY = 'b', OTA_E_TIME = 't',
	       OTA_E_GAVEUP = 'g' };

struct ota_ops {
	/* Checks type and size and prepares the staging area; 0 or an ota_err */
	int (*begin)(uint8_t type, uint32_t size);
	/* In order, off is a multiple of OTA_CHUNK; 0 = written and read back */
	int (*write)(uint32_t off, const uint8_t *data, size_t len);
	int (*read)(uint32_t off, uint8_t *data, size_t len);
	/* The hash is correct: check the contents and activate it; 0 or an ota_err */
	int (*finish)(uint8_t type, uint32_t size);
	/* 16 bytes that never repeat; not 0 = not possible yet */
	int (*nonce)(uint8_t out[OTA_NONCE]);
	void (*send)(const uint8_t *msg, size_t len);
};

struct ota {
	const struct ota_ops *ops;
	const char *fw;
	struct hmac dev;       /* device key */
	struct hmac mac, enc;  /* session keys */
	uint8_t hash[32];
	bool armed;            /* nonces exchanged, S accepted once */
	bool active;
	uint8_t type;
	uint8_t tries;
	uint32_t size, off;
	int64_t next_ms;
	int64_t hello_ms;
};

void ota_init(struct ota *o, const struct ota_ops *ops, const uint8_t key[32], const char *fw);
/* A received message; the buffer is modified (decrypted in place). Returns the type when an image is complete, else 0. */
int ota_msg(struct ota *o, uint8_t *m, size_t len, int64_t now);
/* Call regularly while connected. */
void ota_tick(struct ota *o, int64_t now);

#endif
