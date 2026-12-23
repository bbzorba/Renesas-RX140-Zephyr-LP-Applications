#ifndef APP_H
#define APP_H

#define APP_TOPIC_STATUS CONFIG_APP_MQTT_TOPIC_PREFIX "/" CONFIG_APP_NODE_ID "/status"
#define APP_TOPIC_STATE  CONFIG_APP_MQTT_TOPIC_PREFIX "/" CONFIG_APP_NODE_ID "/state"
#define APP_TOPIC_LOG    CONFIG_APP_MQTT_TOPIC_PREFIX "/" CONFIG_APP_NODE_ID "/log"

#define APP_TOPIC_OTA_CMD CONFIG_APP_MQTT_TOPIC_PREFIX "/" CONFIG_APP_NODE_ID "/ota/cmd"
#define APP_TOPIC_OTA_ST  CONFIG_APP_MQTT_TOPIC_PREFIX "/" CONFIG_APP_NODE_ID "/ota/st"

#define APP_KEEPALIVE_S      120
#define APP_CONNACK_WAIT_MS  10000
#define APP_PINGRESP_WAIT_MS 10000
#define APP_BACKOFF_MIN_S    5
#define APP_BACKOFF_MAX_S    300
#define APP_RESET_AFTER_FAIL 3
#define APP_TIME_RESYNC_S    3600
#define APP_LOG_CHUNK        700  /* max log text per message */
#define APP_LOG_PERIOD_MS    1000 /* min time between log messages */
#define APP_LED_BLINK_MS     80
#define APP_LED_ALARM_MS     150

/* TSL2591: medium gain (25x) + 100 ms: ~0.16 lux/count, saturates near 10 klux (read as N/A) */
#define APP_LUX_INTEGRATION_MS 100
#define APP_LUX_REPROBE_MS     60000
#define APP_LUX_LED_PERIOD_MS  10000 /* boot LED result repeats this often ... */
#define APP_LUX_LED_WINDOW_MS  120000 /* ... for this long, or until found */

#include <stdint.h>
uint32_t app_wall_ts(void); /* unix time, 0 = not known yet */

#endif
