#ifndef APP_H
#define APP_H

#define APP_TOPIC_STATUS CONFIG_APP_MQTT_TOPIC_PREFIX "/" CONFIG_APP_NODE_ID "/status"
#define APP_TOPIC_STATE  CONFIG_APP_MQTT_TOPIC_PREFIX "/" CONFIG_APP_NODE_ID "/state"
#define APP_TOPIC_HIST   CONFIG_APP_MQTT_TOPIC_PREFIX "/" CONFIG_APP_NODE_ID "/history"
#define APP_TOPIC_LOG    CONFIG_APP_MQTT_TOPIC_PREFIX "/" CONFIG_APP_NODE_ID "/log"

#define APP_TOPIC_OTA_CMD CONFIG_APP_MQTT_TOPIC_PREFIX "/" CONFIG_APP_NODE_ID "/ota/cmd"
#define APP_TOPIC_OTA_ST  CONFIG_APP_MQTT_TOPIC_PREFIX "/" CONFIG_APP_NODE_ID "/ota/st"

#define APP_KEEPALIVE_S      120
#define APP_CONNACK_WAIT_MS  10000
#define APP_BACKOFF_MIN_S    5
#define APP_BACKOFF_MAX_S    300
#define APP_BACKOFF_OFF_S    20   /* from this wait on the ESP is switched off meanwhile */
#define APP_RESET_AFTER_FAIL 3
#define APP_TIME_RESYNC_S    21600 /* costs up to 15 s with the ESP on; the clock runs on the crystal while asleep */
#define APP_TIME_WAIT_MS     20000
#define APP_SLEEP_MIN_S      5
#define APP_SAMPLE_S         60   /* measure this often between the reports, ESP off */
#define APP_GAS_S            270  /* heat the gas sensor again after this time: once per 5 min slot */
#define APP_GAS_RETRY_S      3600 /* after a failed gas measurement */
#define APP_LOG_CHUNK        700  /* max log text per message */

#include <stdint.h>
uint32_t app_wall_ts(void); /* unix time, 0 = not known yet */

#endif
