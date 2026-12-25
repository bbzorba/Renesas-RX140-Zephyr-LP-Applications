# Renesas-RX140-Zephyr-LP-Applications

Zephyr version must be 4.4.0 to include RX140 board.

## Build on Linux / WSL
1. Toolchain: Zephyr SDK 1.0.1 with the RX GNU toolchain: `<sdk>/setup.sh -t rx-zephyr-elf` (gives `rx-zephyr-elf-gcc` 14.3).
2. `make setup` (venv, west, Zephyr v4.4.0), then `make build COMPILE_DIR=applications/blink_LED`
   (set `ZEPHYR_SDK_INSTALL_DIR=<sdk>` if more than one SDK is installed).
3. The Makefile adds `-mcpu=rx64m` (RXv2 + FPU) because Zephyr v4.4.0 compiles RXv2 parts with `-mcpu=rx100`
   and the assembler then rejects v2 instructions. Set `RX_CPU=` (empty) to drop it after a Zephyr upgrade.
4. Flash with the on-board E2OB: `make flash FLASH_RUNNER=rfp` (Renesas Flash Programmer) or J-Link.

How the code is built inside: [ARCHITECTURE.md](ARCHITECTURE.md).
