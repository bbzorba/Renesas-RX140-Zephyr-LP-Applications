# mqtt_node_ESP01S (1.0.0)

Zephyr app for the Renesas **FPB-RX140** (R5F51406: 256 KB flash, 48 KB RAM). The node publishes a small state JSON to an
MQTT broker over TLS through an **ESP-01S (ESP8266, NonOS AT firmware 1.7.x, 1 MB flash)** on SCI6 (J2 header: PD0/PD1, reset PD2).
Same topic/payload conventions as `basak-plant-world-WiFi` (nRF54L15), so the home hub / website read it unchanged.

**Status: builds, host unit tests pass, NOT tested on hardware.**

Because of the 48 KB RAM the Zephyr net stack, `esp_at` driver, MQTT library and mbedTLS are **not** used. A small custom
stack does the job: `lib/esp01s_mqtt/esp_at.c` (UART ring buffer, AT commands), `lib/esp01s_mqtt/esp_at_util.c` (byte-stream parser, escaping,
field parsing), `lib/esp01s_mqtt/mqtt_min.c` (MQTT 3.1.1 QoS 0 packets), `src/main.c` (session logic). Footprint (Zephyr 4.4.0,
SDK 1.0.1): ROM ~60-67 KB of 256 KB, RAM ~11 KB of 48 KB.

## Wiring (J2 breakout header, SCI6)

The ESP-01S connects to the **J2 breakout header** (2x20 male, along the bottom edge next to the PMOD1 corner). The final
product uses the extension shield in `hw_design/` on J1/J2; for now use **female-female Dupont wires** (J2 and the
ESP-01S both have male pins). Columns are counted **from the left (PMOD side)**: column 1 has the square pad and the
triangle (J2 pin 1). **Outer row** = nearer the board edge, **inner row** = nearer the MCU.

| J2 silkscreen | Column / row | MCU function | ESP-01S pin |
|---|---|---|---|
| VCC | col 4, inner | 3.3 V (J7 on 1-2) | 3V3 |
| GND | col 5, inner | GND | GND |
| PD0 | col 13, inner | TXD6 (same net as Arduino J12-2 / D1) | RXD |
| PD1 | col 13, outer | RXD6 (same net as Arduino J12-1 / D0) | TXD (3.3 V logic, no level shifter) |
| PD2 | col 12, inner | GPIO, open drain, active low | RST (optional: without it the firmware falls back to `AT+RST`) |
| - | - | 3.3 V (Arduino J9-4 or Pmod pin 6/12, male-female wire) | EN (CH_PD); may stay open, the ESP-01S has an on-board pull-up |

GPIO0 and GPIO2 stay unconnected (boot from flash). UART 115200 8N1, no flow control.

**The J2 pin map is inferred** from the board silkscreen and the RX140 package pin order (the FPB-RX140 schematic needs a
Renesas login). Verify before power: board unplugged, continuity J2 col 13 outer <-> Arduino J12-1 (D0) and col 13 inner
<-> J12-2 (D1) (documented in the user's manual, Table 8); board powered, ~3.3 V between col 4 inner and col 5 inner. A
swapped row lands on idle GPIO inputs (PB1/PB0/PE0), so a mistake means "no Wi-Fi", not damage.

Console/log: **uart5 (SCI5, Pmod 1: PA4 TX / PA3 RX)**, 115200. The board has no USB VCOM, so you need an external
USB-UART adapter on Pmod 1 to see logs. LED1 (P20) = short blink per publish, LED2 (P32) = MQTT connected, SW1 (P30) =
count + immediate state publish.

**Warnings**

- **Never plug the ESP-01S directly into a Pmod or Arduino socket**: the pinouts do not match.
- **J7 must stay on 1-2 (3.3 V)**. Never set J7 to 5 V with the ESP attached (the ESP8266 is 3.3 V only).
- The ESP8266 draws 300-400 mA peaks when transmitting, from the board's 3.3 V. The FPB's 3.3 V regulator current rating
  is not stated in the manual (board input max 1 A), so brownouts/resets are possible. Put **100-470 uF plus 100 nF**
  across 3V3/GND right at the ESP-01S, keep the wires short, and power the board from a solid supply.

## ESP-01S firmware

Needs **NonOS AT 1.7.x** (`AT+GMR` must start with `AT version:1.7`). Older ESP-01S firmware (0.2x/1.2/1.3) lacks
commands used here (`AT+CIPSNTPCFG`, `AT+CWJAP_CUR` semantics). Flash instructions: see
`basak-plant-world-WiFi/README.md` (esptool, offsets from the package's `download.config`).

## Build / flash / configure

```
cp applications/mqtt_node_ESP01S/wifi.conf.example applications/mqtt_node_ESP01S/wifi.conf   # edit SSID / PSK
make build COMPILE_DIR=applications/mqtt_node_ESP01S BUILD_DIR=/root/build/rx140/mqtt_node_ESP01S
make flash COMPILE_DIR=applications/mqtt_node_ESP01S BUILD_DIR=/root/build/rx140/mqtt_node_ESP01S
```

Flashing from WSL with the on-board E2 OB (E2 Lite) uses the Windows Renesas Flash Programmer CLI (`rfp-cli.exe`,
RFP V3.25), because the E2 Lite is attached to Windows. Tested 2026-12-19 (device code 39 79 30 33):

```
RFP='F:\Program_Files\Renesas Electronics\Programming Tools\Renesas Flash Programmer V3.25\rfp-cli.exe'
cp /root/build/rx140/mqtt_node_ESP01S/zephyr/zephyr.mot /mnt/f/dev/workspace_backups/rx140/flash-tmp.mot
powershell.exe -NoProfile -Command "& '$RFP' -d RX100 -t e2l -if fine -noquery -sig"            # connection test
powershell.exe -NoProfile -Command "& '$RFP' -d RX100 -t e2l -if fine -noquery -read 'F:\backup.mot'"  # backup
powershell.exe -NoProfile -Command "& '$RFP' -d RX100 -t e2l -if fine -noquery -a -run 'F:\dev\workspace_backups\rx140\flash-tmp.mot'"
rm /mnt/f/dev/workspace_backups/rx140/flash-tmp.mot   # the image contains the Wi-Fi password
```

`wifi.conf` is picked up automatically by `CMakeLists.txt` and is git-ignored (`applications/*/wifi.conf`), so the
Wi-Fi password never enters the repo. It exists only in your local build (it is inside the firmware image, so keep
images private). Kconfig options (`Kconfig`): `APP_WIFI_SSID`, `APP_WIFI_PSK`, `APP_MQTT_BROKER`
(broker.hivemq.com), `APP_MQTT_BROKER_PORT` (8883), `APP_MQTT_TOPIC_PREFIX` (bbzorba/home-hub/v1), `APP_NODE_ID`
(rx140_node), `APP_MQTT_STATE_INTERVAL_S` (60), `APP_SNTP_SERVER` (pool.ntp.org), `APP_MQTT_USER`/`APP_MQTT_PASSWORD`
(empty), `APP_TLS_VERIFY` (n). Without SSID the node logs an error and idles.

## Topics and payload

| Topic | Content |
|---|---|
| `<prefix>/<node_id>/status` | retained `online` after connecting (repeated after every state); Last Will retained `offline` |
| `<prefix>/<node_id>/state` | retained JSON every `APP_MQTT_STATE_INTERVAL_S` and right after an SW1 press |

```
{"node":"rx140_node","fw":"1.0.0","uptime_s":123,"ts":1797681600,"rssi":-57,"sw1":2,"led":1}
```

`ts` (unix time from the ESP's SNTP) is omitted until the clock is valid (year >= 2024). `rssi` is the Wi-Fi RSSI in dBm
(0 if unreadable). `sw1` = SW1 press count since boot. `led` = LED2 (MQTT connected) state, so 1 while publishing.
MQTT 3.1.1, QoS 0, clean session, keepalive 120 s, PINGREQ after 60 s idle, missing PINGRESP (10 s) or CLOSED = lost
connection. Client id `<node_id>-<last 3 MAC bytes of the ESP>`. Reconnect backoff 5 s doubling to 300 s; after 3
failures in a row the ESP is hardware-reset via PD2 and fully re-initialised.

## Security notes

- **TLS is done by the ESP8266 AT firmware, not by the RX140.** There is no plaintext option in this app.
- With `APP_TLS_VERIFY=n` (default) the link is encrypted but **the server is not authenticated**: a man in the middle
  can read and alter the traffic. Do not put secrets on it (the default public broker is world-readable anyway; only
  node status values are sent).
- `APP_TLS_VERIFY=y` sends `AT+CIPSSLCCONF=2` (server verification) and aborts if the firmware rejects it. Verification
  needs the broker's CA certificate in the ESP's flash with Espressif's tooling (a "certificate.bin"/`esp_init`-style
  area written via esptool, described in the AT package's documentation). **I could not verify the exact steps, the
  flash offset, or that NonOS AT 1.7 supports the command at all**; check Espressif's "ESP8266 Non-OS AT Instruction
  Set" and the "certificate and private key" notes of your package before relying on it.
- The ESP8266 SSL buffer is at most 4096 B (`AT+CIPSSLSIZE=4096`). A broker whose certificate chain is large may fail
  the handshake (CLOSED/ERROR at CIPSTART); fallback: another broker or one with a shorter chain.
- Everything from the UART is treated as untrusted: bounded line buffer, strict `+IPD,<len>:` parsing (oversized or
  malformed payloads are skipped and the connection is dropped), MQTT incoming parser with length checks, ring-buffer
  overrun handling, AT strings escaped (`\ " ,`). The PSK is never logged (the join command is not printed).
- Credentials: Wi-Fi/MQTT secrets only in git-ignored `wifi.conf`.
- Not verified against the Espressif documentation (could not fetch it): exact syntax/availability of
  `AT+CIPSNTPCFG=1,0,"srv"`, `AT+CIPSNTPTIME?`, `AT+CIPSSLSIZE`, `AT+CIPSSLCCONF`, `AT+CIPSTAMAC_CUR?`, the escaping rules
  for the SSID/PSK (assumed `\` before `\ " ,`), the `+CWJAP_CUR?` last-field RSSI, and the SSL CIPSEND size limit
  (2048 B assumed). All are written from memory of AT 1.7 behaviour.
- The 74880 baud boot garbage of the ESP is ignored; if "ready" is not seen within 6 s, `AT` probes are used.
- Hardware assumptions not testable here: SCI6 pin function codes for PD0/PD1, the inferred J2 pin map, open-drain on PD2, brownout behaviour.

## Tests

Host unit tests (plain gcc + ASan/UBSan, no Zephyr): `make -C lib/esp01s_mqtt/tests` (the shared lib moved to `lib/esp01s_mqtt/`, also used by `study_room_node`) (147 checks: MQTT
remaining length, CONNECT/PUBLISH/PINGREQ layouts, CONNACK stream parsing, AT escaping, `+IPD` incl. oversized/malformed
input, parser fuzz, SNTP/RSSI/MAC parsing). The on-target behaviour (UART IRQ path, ESP handshakes, brownout) is
**untested on hardware**.
