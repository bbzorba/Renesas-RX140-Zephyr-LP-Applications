# tsl2591_serial

TSL2591 light sensor test for the FPB-RX140, no Wi-Fi/MQTT. Prints once a second on the console
UART: `lux=... visible=... ir=...`, plus an I2C0 bus scan at boot.

- Sensor: Adafruit TSL2591 (0x29) on i2c0, SDA P17 / SCL P16 (Arduino J10-9 / J10-10), VIN 3.3 V, GND.
- Console: uart5 = Pmod 1 (PA4 TXD5, PA3 RXD5), 115200 8N1. **The board USB is the on-board E2 Lite
  debugger only (no virtual COM port)**, so reading the text needs a 3.3 V USB-UART adapter on Pmod 1.
- LEDs (no adapter needed): LED1 3 quick blinks at boot = main() reached; LED1 blinks 4 Hz above
  300 lux (`LUX_BLINK_THRESHOLD`); LED2 short flash every second = sensor OK, LED2 steady = not found.

Build + flash (WSL, repo root):

    make build COMPILE_DIR=applications/tsl2591_serial BUILD_DIR=/root/build/rx140/tsl2591_serial
    rfp-cli.exe -d RX100 -t e2l -if fine -noquery -a -run <zephyr.mot>

Status 2026-12-20: builds and boots; on the board the torch test did not make LED1 blink
(sensor reading not confirmed). Notes: `CONFIG_RENESAS_RX_I2C_DTC=n` does not compile in
Zephyr v4.4.0; data flash writes through the Zephyr RX flash driver did not show up in an
rfp-cli read-back (cause not found), so that self-check was removed.
