# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20.0)

# Wi-Fi credentials live in wifi.conf (git-ignored), see wifi.conf.example
if(EXISTS ${CMAKE_CURRENT_LIST_DIR}/wifi.conf)
  list(APPEND EXTRA_CONF_FILE ${CMAKE_CURRENT_LIST_DIR}/wifi.conf)
endif()

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(bathroom_node)

include(${CMAKE_CURRENT_LIST_DIR}/../../lib/esp01s_mqtt/esp01s_mqtt.cmake)
target_sources(app PRIVATE src/main.c src/gas_logic.c src/lux_logic.c src/log_ring.c)
if(CONFIG_APP_GAS_SRC_INTERNAL_ADC)
  target_sources(app PRIVATE src/gas_src_adc.c)
elseif(CONFIG_APP_GAS_SRC_NONE)
  target_sources(app PRIVATE src/gas_src_none.c)
else()
  target_sources(app PRIVATE src/gas_src_ext.c)
endif()
if(CONFIG_APP_LUX_ENABLED)
  target_sources(app PRIVATE src/lux_src.c)
endif()
