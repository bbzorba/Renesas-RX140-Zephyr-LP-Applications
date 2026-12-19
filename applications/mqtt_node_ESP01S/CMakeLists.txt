# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20.0)

# Wi-Fi credentials live in wifi.conf (git-ignored), see wifi.conf.example
if(EXISTS ${CMAKE_CURRENT_LIST_DIR}/wifi.conf)
  list(APPEND EXTRA_CONF_FILE ${CMAKE_CURRENT_LIST_DIR}/wifi.conf)
endif()

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(mqtt_node_ESP01S)

include(${CMAKE_CURRENT_LIST_DIR}/../../lib/esp01s_mqtt/esp01s_mqtt.cmake)
target_sources(app PRIVATE src/main.c)
