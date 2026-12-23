/* The RX port has no code partition support: link MCUboot into the top 40 KB (see ../dts/partitions.dtsi). */
#define CONFIG_FLASH_LOAD_OFFSET CONFIG_ROM_END_OFFSET
#include <zephyr/arch/rx/linker.ld>
