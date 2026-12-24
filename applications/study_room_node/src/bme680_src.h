/* BME680 on a software I2C bus (P17 SDA, P16 SCL): the RIIC driver of Zephyr 4.4 reports success and zeros when no
 * chip answers, and waits without a timeout. The sensor sleeps between the calls; the gas heater is never used. */
#ifndef BME680_SRC_H
#define BME680_SRC_H

#include <stdbool.h>

#include "bme680_calc.h"

/* One measurement, about 0.1 s. Finds the sensor again after it was unplugged. false: no valid values. */
bool bme680_src_read(struct bme680_val *v);
/* "ok", "no_ack", "id_XX", "bad_cal", "timeout", "range", "rh_stuck" */
const char *bme680_src_diag(void);

#endif
