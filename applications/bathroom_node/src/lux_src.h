/* TSL2591 light sensor access (Zephyr). All calls are non-blocking (I2C runs in a worker thread) and never fail hard:
 * a missing sensor just gives LUX_NA. */
#ifndef LUX_SRC_H
#define LUX_SRC_H

#include <stdbool.h>
#include <stdint.h>

/* Probe once at boot. Returns true if the TSL2591 answered and was configured. */
bool lux_src_init(void);

/* Probe now (ignores the 60 s timer). Returns true if the sensor is present afterwards. */
bool lux_src_probe_now(void);

/* Current illuminance in deci-lux, or LUX_NA (absent / settling / saturated / read error).
 * While absent it re-probes at most every APP_LUX_REPROBE_MS (hot-plug). */
int lux_src_read_dl(void);

/* Short sensor/I2C state for the state JSON: "ok", "no_ack", "id_0xNN", "init_fail",
 * "bus_hung" (an I2C call has not returned for 5 s), each followed by " sda<0|1> scl<0|1>"
 * (line levels; 0 = held low / no pull-up). The I2C work runs in its own low-priority thread,
 * so a stuck bus (the RX RIIC driver waits without timeout) cannot block Wi-Fi/MQTT. */
const char *lux_src_diag(void);

#endif
