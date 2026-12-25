/* BME680 on a software I2C bus (P17 SDA, P16 SCL): the RIIC driver of Zephyr 4.4 reports success and zeros when no
 * chip answers, and waits without a timeout. The sensor sleeps between the calls. */
#ifndef BME680_SRC_H
#define BME680_SRC_H

#include <stdbool.h>

#include "bme680_calc.h"

/* One measurement, about 0.1 s. Finds the sensor again after it was unplugged. false: no valid values.
 * gas_ohm not NULL: also heats the gas sensor (0.2 s more, about 12 mA); 0 = no valid gas reading. The temperature is
 * measured before the heating. */
bool bme680_src_read(struct bme680_val *v, uint32_t *gas_ohm);
/* "ok", "no_ack", "id_XX", "bad_cal", "timeout", "range", "rh_stuck" */
const char *bme680_src_diag(void);

#endif
