# bathroom_node (1.3.0)

Zephyr app for the Renesas **FPB-RX140** (R5F51406: 256 KB flash, 48 KB RAM): a bathroom node (TSL2591 light sensor; MQ-2 gas input optional). An **MQ-2 gas
module** (LPG, propane, methane, smoke, hydrogen, alcohol; 5 V heater) is read with the internal 12-bit ADC; the node publishes the value
and an alarm flag to an MQTT broker over TLS through an **ESP-01S** (same wiring, driver and MQTT code as
`mqtt_node_ESP01S`, shared in `lib/esp01s_mqtt/`). Topic/payload conventions match the other home-hub nodes.

**Status: builds, host unit tests pass, NOT tested on hardware.** ROM 73.4 KB of 256 KB, RAM 11.9 KB of 48 KB
(Zephyr 4.4.0, SDK 1.0.1).

**Safety: the MQ-2 is NOT a certified gas or smoke alarm.** It drifts, reacts to humidity, cooking fumes, alcohol and
cleaners, and the output is only a relative voltage. Never rely on this node for life safety; install real certified
gas and smoke detectors.

**Placement (optional MQ-2):** MQ-2 is a general smoke / LPG indicator. Mount it on the wall near, but not directly above, the
stove or hob (no steam or grease splashes, away from the extractor hood and open windows). LPG/propane is heavier than
air (low), natural gas and smoke rise (high): mid-wall height is a compromise.

## Wiring

ESP-01S: exactly as in `applications/mqtt_node_ESP01S/README.md` (J2 header: 3V3 col 4 inner, GND col 5 inner, PD0 col 13
inner -> ESP RXD, PD1 col 13 outer <- ESP TXD, PD2 col 12 inner -> ESP RST; J7 on 1-2; 100-470 uF + 100 nF at the ESP).
Console: uart5 with a USB-UART adapter on the J2 male header, see "Serial console" below.

MQ-2 module (3 or 4 pin board with heater):

| MQ-2 module | Connect to |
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

**Where the 5 V comes from (no external supply)**

- **J7 pin 3** of the FPB-RX140 is the main system 5 V (after the reverse diode, about 4.5-5 V). One wire goes from
  J7 pin 3 to the shield's **J4 pin 1 (+5V)**; GND is common through J2-10. **Measure about 5 V between J7 pin 3 and GND
  before connecting the wire.** The heater draws about 150 mA (limit 1 A).
- The J7 shunt stays on 1-2 (3.3 V): the ESP-01S and the ADC reference stay at 3.3 V.
- (Alternatives: close copper jumper **E23** and use Arduino J9-5, or a separate USB 5 V supply with common GND.)

The shield is hand-built on a **stripboard** (vertical copper strips): see `hw_design/README.md` (cut list, wire links,
build steps, continuity checks).

### Optional light sensor TSL2591 (Adafruit breakout, I2C 0x29)

**Jumper-wire test (no stripboard, no capacitor):** Dupont wires only. The Fritzing diagram in `hw_design/wiring/` shows the ESP-01S, the BME680 (wiring only, no firmware support yet) and the USB-UART console, not the TSL2591
(Arduino-header table under "ESP-01S wiring" below); the TSL2591 is not drawn yet, use the table here.

The I2C pins are taken from the **male breakout header J1** (silkscreen labels P17 and P16, about the 9th column counted
from the LEFT end of J1; J1 pin 1 = square pad at the right end of the outer row; each silkscreen label sits between two
pins, so verify with a multimeter in continuity mode) with **female-female** Dupont wires. Power comes from the Arduino
header (female) with **male-to-female** wires, because J2 pin 8 (VCC) and pin 10 (GND) are taken by the ESP-01S.
I2C0 = RIIC0, 400 kHz. The board has pull-ups (copper jumper E22) and the breakout has its own 10k pull-ups, so no extra
resistors.

| TSL2591 pin | FPB-RX140 |
|---|---|
| VIN | Arduino J9-4 (3.3 V), male-to-female wire |
| GND | Arduino J9-6 or J9-7 (GND), male-to-female wire |
| SCL | J1 pin labelled **P16** (beeps to Arduino J10-10, SCL0) |
| SDA | J1 pin labelled **P17** (beeps to Arduino J10-9, SDA0) |
| 3Vo, INT | not connected |

For the ESP-01S wiring see the Arduino-header table below. Power the board off while wiring. A wrong I2C pin is harmless (3.3 V logic,
open-drain lines): the boot LED shows "not found", then swap the wires.

- Medium gain (25x), 100 ms integration: about 0.16 lux per count, saturates near 10 klux (read as N/A, e.g. direct sun).
- Read at every state publish (`lux` field, see below). The sensor is optional: it is probed at boot and, while absent,
  again every 60 s (hot-plug works, the first value follows one publish after it is detected); a read error marks it
  absent and re-probes. Nothing blocks or fails without the sensor, `lux` is then `-1`.
- **Boot LED indication (LED2):** 3 short blinks = TSL2591 found, one long 2 s blink = not found. The result repeats
  every 10 s for the first 2 minutes (or until found) and the sensor is re-probed each time, so you can move wires without
  resetting. Otherwise LED2 keeps its normal meaning (lit = MQTT connected). LED1 (gas alarm / publish blink) is unchanged.
- Disable with `CONFIG_APP_LUX_ENABLED=n` (and `CONFIG_TSL2591=n` to drop the driver).

## Status LEDs (1.4.2)

- Power-up: LED1 + LED2 on for 1 s = firmware runs. No flash at all = the RX140 does not start (check that the ESP is
  not pulling 3.3 V down: unplug the ESP 3V3 wire and press RESET).
- While not connected, LED1 repeats N short blinks + 1.5 s pause: **1** ESP does not answer AT (power, EN, TX/RX swapped,
  baud), **2** Wi-Fi join (SSID/password, 2.4 GHz), **3** TLS to the broker, **4** MQTT CONNECT, **5** ESP UART/EN GPIO
  not ready, **6** no SSID in wifi.conf. Connected: LED2 on, LED1 back to publish blink / gas alarm.
- Logs (every stage change): console UART5, 115200 baud, needs a 3.3 V USB-UART adapter (see below); or over Wi-Fi, see "Log over Wi-Fi".

## Serial console (3.3 V USB-UART bridge)

UART5 (SCI5), 115200 8N1 (`zephyr,console`, board dts). Wired to the **J2 male header** with female-female jumpers;
drawn in `hw_design/wiring/FPB_RX140_bathroom_wiring.fzz` (breadboard PNG in `hw_design/wiring/images/`).

| USB-UART bridge | FPB-RX140 | Where |
|---|---|---|
| GND | **J2-10**, label `GND` | 5th column, inner row |
| RXD | **J2-13**, label `PA4` (TXD5) | 7th column, outer row (board edge side) |
| TXD (optional, not needed for logs) | J2-14, label `PA3` (RXD5) | 7th column, inner row |
| VCC / 3V3 / 5V | **not connected** | J2-8 (`VCC`, 4th column inner) is next to GND: do not touch it |

Finding the pins: J2 is the lower 2x20 male header. Pin 1 is the square pad at its **left** end (triangle mark, near J9);
odd pins are the outer row (towards J9), even pins the inner row (towards the MCU); count columns from the left. Each
silkscreen name belongs to one pin: left name of a column = outer pin, right name = inner pin. The user's manual
(R20UT5376EG0100) has **no J1/J2 pin table**; this mapping is read from the silkscreen (Figures 17 and 24), so check once
with a meter (board unpowered): J2-10 beeps to J9-6 (GND), J2-13 beeps to Pmod 1 J13-2.
Alternative without J2: Pmod 1 socket J13 pin 2 (TXD5) and pin 5 (GND), UM Table 6.

Steps:

1. Set the bridge to **3.3 V** logic (jumper/switch). Power the board off, connect GND, then RXD. The board stays powered
   by its own USB.
2. **Windows:** find the COM port in Device Manager (Ports), then PuTTY (Serial, `COMx`, 115200) or
   `py -m serial.tools.miniterm COMx 115200` (needs `py -m pip install pyserial`).
3. **WSL instead:** `usbipd list`, then once in an **admin** PowerShell `usbipd bind --busid <id>`, then
   `usbipd attach --wsl --busid <id>`; in WSL `python3 -m serial.tools.miniterm /dev/ttyUSB0 115200`
   (some bridges appear as `/dev/ttyACM0`). Detach with `usbipd detach --busid <id>`.
4. Press RESET to see the boot messages (J4 closed; with J4 open a reset enters boot mode and nothing runs).

To listen to the ESP-01S instead (what it answers to the RX140), move the adapter RXD to the ESP TX line: **J2-25**,
label `PD1` (13th column, outer row; same net as J12-1, check with a meter). Leave the ESP wires as they are.

## Behaviour

- Sample every 2 s (`APP_GAS_SAMPLE_PERIOD_MS`), moving average of 8 samples.
- **Warm-up** `APP_GAS_WARMUP_S` (180 s): `warmup:1`, no alarm. MQ heaters need minutes (and a 24-48 h burn-in once).
- **Alarm**: `gas_mv >= APP_GAS_ALARM_MV` (2000) sets it; it clears below `APP_GAS_ALARM_MV - APP_GAS_HYST_MV` (200
  hysteresis). An alarm change publishes the state at once.
- LED1 blinks fast while alarm, one short blink per publish otherwise. LED2 = MQTT connected.
- SW1 = publish now, `sw1` + 1, and acknowledges the alarm (`ack:1` until the alarm clears).
- ADC read fails: `gas_mv:-1`, `gas_alarm:0`, logged once.

Gas source (Kconfig choice `APP_GAS_SRC`): `prj.conf` selects **none** (no sensor fitted: `gas_mv:-1`, never an alarm). For a sensor only **internal ADC** is implemented (`src/gas_src_adc.c`, channel
`APP_GAS_ADC_CHANNEL` = 1 = AN001, reference AVCC0 3.3 V). **TODO** hook for an external I2C ADC: `src/gas_src_ext.c`
(returns -ENOTSUP now; needs an I2C node in the overlay, the address and the read function that returns the AO voltage in
mV).

## Calibration (needed before the alarm means anything)

1. Power the heater and let the sensor burn in for 24-48 h in clean air (ventilated room, no cooking, no cleaners).
2. Watch `gas_mv` over several hours in clean air and note the stable value `V_clean`.
3. Set the alarm threshold relative to it, e.g. `CONFIG_APP_GAS_ALARM_MV = V_clean + 500..1000` (in `wifi.conf`), rebuild,
   flash. Check against a harmless test (a lighter's unlit gas) that it rises; check that cooking steam and fumes
   do not trigger it falsely, otherwise raise the threshold.


**1.4.0 (2026-12-20):** the TSL2591 I2C work runs in its own low-priority thread. The Zephyr v4.4.0 RX RIIC
driver (DTC mode) spins while the bus is busy and waits for the end interrupt without a timeout; on the board
the first probe hung main() before Wi-Fi (no LED2 pattern, no MQTT). State JSON adds `"lux_diag"`:
`ok | no_ack | id_0xNN | init_fail | bus_hung | probing` + ` sda<0|1> scl<0|1>` (P17/P16 line levels).
**Warning:** the ESP-01S got very hot when wired per the J2 table (pins inferred, never measured): measure
J2 3V3/GND with a meter before plugging the ESP-01S in again; it may be damaged.

**ESP-01S wiring (2026-12-21, replaces the J2 table): Arduino Uno header, pins from the FPB-RX140 v1 User's Manual
(R20UT5376EG0100, Table 8), not inferred.** Same MCU pins as before (SCI6), so the firmware is unchanged.
Drawings: Fritzing `hw_design/wiring/FPB_RX140_bathroom_wiring.fzz`, breadboard view
`hw_design/wiring/images/FPB_RX140_bathroom_wiring_breadboard.png` (ESP-01S wired directly; Arduino headers at their real positions, UM Figure 17), and
`hw_design/wiring/images/FPB_RX140_ESP01S_arduino_header.png` (`hw_design/wiring/draw_esp01s_arduino.py`).
Board photo with the 5 sockets marked: `hw_design/wiring/images/FPB_RX140_ESP01S_on_board_photo.jpg` (J12 = top-right 8-socket header, pin 1 D0/RX at the right end next to J7; J9 = bottom-left 8-socket header, pin 1 NC at the left end; the J9 silk triangle sits between sockets 1 and 2, as in UM Figure 17).

| ESP-01S (label on module) | FPB-RX140 | MCU |
|---|---|---|
| 3V3 | J9-4 "3.3V" | 3.3 V regulator (E24 closed) |
| EN (CH_PD) | J12-5 "D4" | P21, firmware output (high = run, low = ESP off; used as the hard reset) |
| GND | J9-6 or J9-7 "GND" | GND |
| TX | J12-1 "D0/RX" | PD1 RXD6 |
| RX | J12-2 "D1/TX" | PD0 TXD6 |
| RST, IO0, IO2 | not connected | (1.4.1: the hard reset pulses EN on P21 instead of RST on PD2) |

Before connecting: jumper J7 on pins 1-2 (Board_VCC = 3.3 V, else the MCU I/O and D1/TX are 5 V); J9-5 "5V" stays
unused (open at shipping, E23). The old ESP-01S overheated: first measure its 3V3-GND resistance (a few ohms = damaged),
then power it alone (3V3 and GND, EN to J9-4 3.3V for this test) for 10 s and check it stays cool before adding TX/RX. The J2 table above
uses inferred J2 pins and is superseded.

## Topics and payload

| Topic | Content |
|---|---|
| `bbzorba/home-hub/v1/bathroom/status` | retained `online` after connecting (repeated after every state); Last Will retained `offline` |
| `bbzorba/home-hub/v1/bathroom/state` | retained JSON every `APP_MQTT_STATE_INTERVAL_S` (60 s) and on alarm change / SW1 |
| `bbzorba/home-hub/v1/bathroom/ota/cmd`, `ota/st` | encrypted firmware updates, see [OTA.md](OTA.md) |
| `bbzorba/home-hub/v1/bathroom/log` | console log as text, max one message per second; the first message of each connection is retained |

## Log over Wi-Fi (1.5.0)

```
tools/bathroom_log.sh
```

Everything the console prints (`LOG_*`, `printk`) also goes to the `log` topic, each line with the uptime in seconds. To
debug a sensor, print its values with `LOG_INF()` and read them there. Output from before the connection (boot, failed
joins) waits in a 1 KB ring (`src/log_ring.c`, newest kept, "N bytes lost" when it overflowed). Off:
`CONFIG_APP_LOG_MQTT=n`.

- **The broker is public, anyone can read the log.** Never log credentials, the SSID or the MQTT client id.
- One way only: the log topic takes no commands.
- Not visible over Wi-Fi: a crash or a hang, or a node that never gets online. Use the LED codes first, then the UART
  console (USB-UART adapter).

## Connection state machine (reference design, reuse for new nodes)

`main()` in `src/main.c`; every step has a stage number (LED1 blink code + log line). Measured: MQTT up 6 s after power-on.

```
ESP reset + AT init (1) -> Wi-Fi join (2) -> TLS to broker (3) -> MQTT CONNECT (4) -> session (0)
        ^                      ^                 ^                                       |
        | every 3rd failure    | Wi-Fi lost      | link lost, no PINGRESP, stream error  |
        +----------------------+-----------------+---------------------------------------+
```

- **Only the broken layer is redone:** a dropped TLS link does not rejoin Wi-Fi, a Wi-Fi loss does not reset the ESP. The ESP
  is reset by its EN pin only after 3 failures in a row.
- **Every wait ends:** each AT command, CONNACK and PINGRESP has a time limit, and "ready" / "OK" / "CLOSED" end a wait at
  once, so no fixed delays are needed.
- **Backoff 5 s, doubled up to 300 s**, back to 5 s after a good connection.
- **State is published at once** after connecting, then every 60 s; `online` is repeated after each state because the last
  will of the old session can arrive late.
- Pitfalls solved in 1.4.4: clear the "Wi-Fi lost" flag after a successful join (the join itself reports a disconnect);
  never loop on `uart_irq_is_pending()` in the ISR; one line error must not switch the receiver off.

```
{"node":"bathroom","fw":"1.6.1","uptime_s":123,"ts":1797681600,"rssi":-57,"gas_mv":850,"gas_alarm":0,"warmup":0,"ack":0,"sw1":2,"lux":123.4}
```

| Field | Meaning |
|---|---|
| `ts` | unix time (ESP SNTP), omitted until valid |
| `rssi` | Wi-Fi dBm, 0 if unreadable |
| `gas_mv` | moving average, mV at the module AO (-1 = no sensor or ADC error) |
| `gas_alarm` | 1 = alarm |
| `warmup` | 1 = still warming up |
| `ack` | 1 = SW1 pressed during this alarm |
| `sw1` | SW1 press count since boot |
| `lux` | TSL2591 illuminance, 1 decimal (0.1 lux); `-1` = N/A (sensor absent, still settling, saturated above ~10 klux, or read error); field omitted if `APP_LUX_ENABLED=n` |

Worst-case JSON is 192 bytes (buffer 240 B, checked at runtime and by a host test).

## Build / update / configure

Since 1.6.0 the node has a bootloader (MCUboot) and is updated over Wi-Fi, see **[OTA.md](OTA.md)**:

```
# wifi.conf is git-ignored (cp wifi.conf.example wifi.conf and edit), so are the keys (OTA.md)
applications/bathroom_node/tools/build.sh
applications/bathroom_node/tools/ota.py
```

USB is only for the first flash or a rescue: `build/bathroom_node/full.mot` (bootloader + app) with rfp-cli. The plain
`zephyr.mot` has no bootloader and does not start.

```
RFP='F:\Program_Files\Renesas Electronics\Programming Tools\Renesas Flash Programmer V3.25\rfp-cli.exe'
cp build/bathroom_node/full.mot /mnt/f/dev/workspace_backups/rx140/flash-tmp.mot
powershell.exe -NoProfile -Command "& '$RFP' -d RX100 -t e2l -if fine -noquery -a -run 'F:\dev\workspace_backups\rx140\flash-tmp.mot'"
rm /mnt/f/dev/workspace_backups/rx140/flash-tmp.mot   # the image contains the Wi-Fi password
```

**Connecting rfp-cli without programming ERASES the chip** (tested 2026-12-23: after `-sig -run` the board is blank and
dark). With ID protection off the RX140 wipes itself when the boot mode is entered, so `-read` backups are always all
FF. Always use `-a -run <mot>`; the backup is the built image. **J4 open** = the programmer is on USB, but after a USB
replug or the RESET button nothing runs. **Close J4** for normal use.

Kconfig: see `Kconfig` (`APP_NODE_ID` bathroom, `APP_GAS_*`, plus the MQTT/Wi-Fi options of `mqtt_node_ESP01S`).
TLS/security notes: same as `mqtt_node_ESP01S/README.md` (ESP8266 does TLS, server not verified by default).

## Tests

`make -C applications/bathroom_node/tests` (divider scaling, moving average, warm-up/alarm/hysteresis/ack state machine,
error handling, JSON size; gcc `-Wall -Wextra -Werror` + ASan/UBSan). Shared lib tests: `make -C lib/esp01s_mqtt/tests`.
The ESP link (AT 1.7.4, Wi-Fi, TLS, MQTT) runs on hardware since 1.4.4. The ADC path, the MQ-2 and the TSL2591 are
untested on this board.
