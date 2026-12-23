# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20.0)

# Wi-Fi credentials live in wifi.conf (git-ignored), see wifi.conf.example
if(EXISTS ${CMAKE_CURRENT_LIST_DIR}/wifi.conf)
  list(APPEND EXTRA_CONF_FILE ${CMAKE_CURRENT_LIST_DIR}/wifi.conf)
endif()

# OTA key (git-ignored), see OTA.md
if(EXISTS ${CMAKE_CURRENT_LIST_DIR}/keys/ota.conf)
  list(APPEND EXTRA_CONF_FILE ${CMAKE_CURRENT_LIST_DIR}/keys/ota.conf)
endif()

# Linker script for slot 0: Zephyr's own, without the fixed vectors at the end of the flash (those are MCUboot's). The
# exception vectors move into the image, the startup code points EXTB to them.
file(READ $ENV{ZEPHYR_BASE}/include/zephyr/arch/rx/linker.ld LD)
string(REPLACE "\r\n" "\n" LD "${LD}")
string(FIND "${LD}" "#if CONFIG_HAS_EXCEPT_VECTOR_TABLE" VEC_A)
string(FIND "${LD}" "	SECTION_PROLOGUE(_TEXT_SECTION_NAME,ROM_START,)" VEC_B)
string(FIND "${LD}" "	SECTION_PROLOGUE(.rvectors,,)" VEC_C)
if(VEC_A LESS 0 OR VEC_B LESS VEC_A OR VEC_C LESS VEC_B)
  message(FATAL_ERROR "Zephyr's RX linker script has changed, update CMakeLists.txt")
endif()
string(SUBSTRING "${LD}" 0 ${VEC_A} LD_HEAD)
math(EXPR N "${VEC_C} - ${VEC_B}")
string(SUBSTRING "${LD}" ${VEC_B} ${N} LD_TEXT)
string(SUBSTRING "${LD}" ${VEC_C} -1 LD_TAIL)
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/slot0.ld
  "#define CONFIG_FLASH_LOAD_OFFSET CONFIG_ROM_START_OFFSET\n${LD_HEAD}"
  "	/DISCARD/ : { *(.fvectors) }\n\n${LD_TEXT}"
  "	.exvectors : ALIGN(4) { KEEP(*(.exvectors)) } GROUP_LINK_IN(ROMABLE_REGION)\n\n${LD_TAIL}")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/slot0.conf
  "CONFIG_HAVE_CUSTOM_LINKER_SCRIPT=y\nCONFIG_CUSTOM_LINKER_SCRIPT=\"${CMAKE_CURRENT_BINARY_DIR}/slot0.ld\"\n")
list(APPEND EXTRA_CONF_FILE ${CMAKE_CURRENT_BINARY_DIR}/slot0.conf)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(bathroom_node)

include(${CMAKE_CURRENT_LIST_DIR}/../../lib/esp01s_mqtt/esp01s_mqtt.cmake)
target_sources(app PRIVATE src/main.c src/gas_logic.c src/lux_logic.c src/log_ring.c src/sha256.c src/ota_proto.c src/ota.c)
# MCUboot jumps to the first byte of the image
zephyr_linker_sources(ROM_START SORT_KEY 0 src/start.ld)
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
