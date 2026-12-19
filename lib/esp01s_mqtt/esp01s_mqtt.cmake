# Shared ESP-01S (AT) + minimal MQTT 3.1.1 library. Usage in an app's CMakeLists.txt,
# after project():   include(${CMAKE_CURRENT_LIST_DIR}/../../lib/esp01s_mqtt/esp01s_mqtt.cmake)
set(ESP01S_MQTT_DIR ${CMAKE_CURRENT_LIST_DIR})
target_sources(app PRIVATE
  ${ESP01S_MQTT_DIR}/esp_at.c
  ${ESP01S_MQTT_DIR}/esp_at_util.c
  ${ESP01S_MQTT_DIR}/mqtt_min.c
)
target_include_directories(app PRIVATE ${ESP01S_MQTT_DIR})
