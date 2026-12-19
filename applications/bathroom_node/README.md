# bathroom_node (1.0.0)

Zephyr app for the Renesas **FPB-RX140** (R5F51406: 256 KB flash, 48 KB RAM): a bathroom gas node. An **MQ-series gas
module** (type to be confirmed, probably MQ-9 or MQ-2) is read with the internal 12-bit ADC; the node publishes the value
and an alarm flag to an MQTT broker over TLS through an **ESP-01S** (same wiring, driver and MQTT code as
`mqtt_node_ESP01S`, shared in `lib/esp01s_mqtt/`). Topic/payload conventions match the other home-hub nodes.

**Status: builds, host unit tests pass, NOT tested on hardware.** ROM 73.4 KB of 256 KB, RAM 11.9 KB of 48 KB
(Zephyr 4.4.0, SDK 1.0.1).

**Safety: MQ sensors are NOT certified CO or gas alarms.** They drift, react to humidity, hair spray, cleaners and
steam, and the output is only a relative voltage. Never rely on this node for life safety; install a real certified
CO/gas detector.

## Wiring

ESP-01S: exactly as in `applications/mqtt_node_ESP01S/README.md` (J2 header: 3V3 col 4 inner, GND col 5 inner, PD0 col 13
inner -> ESP RXD, PD1 col 13 outer <- ESP TXD, PD2 col 12 inner -> ESP RST; J7 on 1-2; 100-470 uF + 100 nF at the ESP).
Console: uart5 (Pmod 1) with a USB-UART adapter.

MQ module (3 or 4 pin board with heater):

| MQ module | Connect to |
|---|---|
| VCC | **5 V** (heater, about 150 mA) |
| GND | board GND (common with the 5 V source) |
| AO | divider **10 k (top)** from AO, **20 k (bottom)** to GND; the middle point goes to **P41 / AN001** |
| DO | unused |

```
AO --[10k]--+--[20k]-- GND
            |
            +--> P41 / AN001 (J2 col 17 outer, inferred; Arduino J11-2 = A1)
```

The divider turns the module's 0..5 V into 0..3.33 V (ratio 2/3) so the 3.3 V ADC input is never exceeded. The firmware
undoes it and reports the module-side voltage `gas_mv = adc_mv * (top+bottom)/bottom`. Do not connect AO without the
divider. P41 = AN001 is the J2 pin inferred from the silkscreen/package order; verify by continuity to Arduino J11-2
(A1, documented as P41/AN001 in the user's manual) before powering.

**Where the 5 V comes from**

- J8 (power input) has a reverse diode: it is input only, it does not give out 5 V.
- Arduino J9-5 (5 V) is only connected when the copper jumper **E23** is closed (open at shipping). Either bridge E23
  (solder bridge) and take 5 V from J9-5, or
- feed the MQ heater from a **separate 5 V USB supply** and tie its GND to the board GND (recommended while testing,
  keeps the heater current off the board).

The ESP-01S and the J7 jumper stay at 3.3 V.

## Behaviour

- Sample every 2 s (`APP_GAS_SAMPLE_PERIOD_MS`), moving average of 8 samples.
- **Warm-up** `APP_GAS_WARMUP_S` (180 s): `warmup:1`, no alarm. MQ heaters need minutes (and a 24-48 h burn-in once).
- **Alarm**: `gas_mv >= APP_GAS_ALARM_MV` (2000) sets it; it clears below `APP_GAS_ALARM_MV - APP_GAS_HYST_MV` (200
  hysteresis). An alarm change publishes the state at once.
- LED1 blinks fast while alarm, one short blink per publish otherwise. LED2 = MQTT connected.
- SW1 = publish now, `sw1` + 1, and acknowledges the alarm (`ack:1` until the alarm clears).
- ADC read fails: `gas_mv:-1`, `gas_alarm:0`, logged once.

Gas source (Kconfig choice `APP_GAS_SRC`): only **internal ADC** is implemented (`src/gas_src_adc.c`, channel
`APP_GAS_ADC_CHANNEL` = 1 = AN001, reference AVCC0 3.3 V). **TODO** hook for an external I2C ADC: `src/gas_src_ext.c`
(returns -ENOTSUP now; needs an I2C node in the overlay, the address and the read function that returns the AO voltage in
mV).

## Calibration (needed before the alarm means anything)

1. Power the heater and let the sensor burn in for 24-48 h in clean air (ventilated room, not the bathroom after a shower).
2. Watch `gas_mv` over several hours in clean air and note the stable value `V_clean`.
3. Set the alarm threshold relative to it, e.g. `CONFIG_APP_GAS_ALARM_MV = V_clean + 500..1000` (in `wifi.conf`), rebuild,
   flash. Check against a harmless test (a lighter's unlit gas for MQ-2/MQ-9 type sensors) that it rises; check humidity
   (shower steam) does not trigger it falsely, otherwise raise the threshold.

## Topics and payload

| Topic | Content |
|---|---|
| `bbzorba/home-hub/v1/bathroom/status` | retained `online` after connecting (repeated after every state); Last Will retained `offline` |
| `bbzorba/home-hub/v1/bathroom/state` | retained JSON every `APP_MQTT_STATE_INTERVAL_S` (60 s) and on alarm change / SW1 |

```
{"node":"bathroom","fw":"1.0.0","uptime_s":123,"ts":1797681600,"rssi":-57,"gas_mv":850,"gas_alarm":0,"warmup":0,"ack":0,"sw1":2}
```

| Field | Meaning |
|---|---|
| `ts` | unix time (ESP SNTP), omitted until valid |
| `rssi` | Wi-Fi dBm, 0 if unreadable |
| `gas_mv` | moving average, mV at the module AO (-1 = ADC error) |
| `gas_alarm` | 1 = alarm |
| `warmup` | 1 = still warming up |
| `ack` | 1 = SW1 pressed during this alarm |
| `sw1` | SW1 press count since boot |

Worst-case JSON is 177 bytes (buffer 240 B, checked at runtime and by a host test).

## Build / flash / configure

```
# wifi.conf is git-ignored (copied from mqtt_node_ESP01S; or cp wifi.conf.example wifi.conf and edit)
make build COMPILE_DIR=applications/bathroom_node BUILD_DIR=/root/build/rx140/bathroom_node
```

Flash (Windows Renesas Flash Programmer CLI, E2 Lite on Windows):

```
RFP='F:\Program_Files\Renesas Electronics\Programming Tools\Renesas Flash Programmer V3.25\rfp-cli.exe'
cp /root/build/rx140/bathroom_node/zephyr/zephyr.mot /mnt/f/dev/workspace_backups/rx140/flash-tmp.mot
powershell.exe -NoProfile -Command "& '$RFP' -d RX100 -t e2l -if fine -noquery -a -run 'F:\dev\workspace_backups\rx140\flash-tmp.mot'"
rm /mnt/f/dev/workspace_backups/rx140/flash-tmp.mot   # the image contains the Wi-Fi password
```

Kconfig: see `Kconfig` (`APP_NODE_ID` bathroom, `APP_GAS_*`, plus the MQTT/Wi-Fi options of `mqtt_node_ESP01S`).
TLS/security notes: same as `mqtt_node_ESP01S/README.md` (ESP8266 does TLS, server not verified by default).

## Tests

`make -C applications/bathroom_node/tests` (divider scaling, moving average, warm-up/alarm/hysteresis/ack state machine,
error handling, JSON size; gcc `-Wall -Wextra -Werror` + ASan/UBSan). Shared lib tests: `make -C lib/esp01s_mqtt/tests`.
The ADC path, the sensor and the ESP link are untested on hardware.
