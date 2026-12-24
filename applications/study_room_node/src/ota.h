#ifndef OTA_H
#define OTA_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* send: publishes to the ota/st topic */
void ota_setup(const char *fw, void (*send)(const uint8_t *msg, size_t len));
bool ota_enabled(void); /* an OTA key is configured */
void ota_handle(uint8_t *msg, size_t len); /* reboots when an image is complete */
void ota_poll(void);
bool ota_busy(void); /* a transfer runs or is about to start: stay online */
/* The node is online: keep this firmware (a new image is on trial until then). */
void ota_confirm(void);
/* Main loop alive: feeds the watchdog; reboots a trial image that never gets online (MCUboot restores the old one). */
void ota_alive(void);

#endif
