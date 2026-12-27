# bathroom_node (2.x)

Zephyr app for the Renesas **FPB-RX140** (R5F51406: 256 KB flash, 48 KB RAM): measures temperature, humidity and pressure
in the bathroom with a **BME680** and publishes them to the MQTT broker over TLS through an **ESP-01S** (driver and MQTT
code shared with `mqtt_node_ESP01S` in `lib/esp01s_mqtt/`). Shown on the Live Lab page of the website. From 2026-12-24 to
2026-12-25 it was the `study_room_node` (2.0 to 2.3.7); the light and gas sensor code of 1.6.2 is in the git history.

Measures once a minute with the ESP off. Every 5 minutes, or when a value has moved by 0.3 °C, 2 %RH or 1 hPa since the last
report (and 1 minute after a start, because the first report has no time yet): switch the ESP on, connect, measure, publish, listen 2 s for an update, switch the ESP off, sleep. A report takes about
9 s, and the values are measured at the moment they are sent.

## Wiring (female Arduino headers, everything 3.3 V)

Drawings: Fritzing `hw_design/wiring/FPB_RX140_bathroom_wiring.fzz`, breadboard view
`hw_design/wiring/images/FPB_RX140_bathroom_wiring_breadboard.png` (Arduino headers at their real positions, UM Figure 17), and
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

| BME680 (CJMCU-680) | FPB-RX140 | MCU |
|---|---|---|
| VCC | J9-2 "IOREF" | 3.3 V |
| GND | J10-7 "GND" | GND |
| SDA | J10-9 | P17 |
| SCL | J10-10 | P16 |
| SDO, CS | not connected | address 0x77 |

Soldering plan for a stripboard: `hw_design/stripboard/bathroom_stripboard.png`.

Before connecting: jumper J7 on pins 1-2 (Board_VCC = 3.3 V, else the MCU I/O is 5 V); J9-5 "5V" stays unused. The I2C
pull-ups are on the board (E22).

## BME680

- Integer formulas of Bosch, checked against their floating point version on 160,000 random chips (`tests/`): error below
  0.01 K, 10 Pa and 0.2 %RH. Every reading is logged with the raw ADC values; gas heater off.
- **Software I2C** (`gpio-i2c`): Zephyr 4.4's RIIC driver reports success and zeros when no chip answers, and waits
  without a timeout.
- **Zephyr 4.4 bug:** the devicetree of the RX140 lists PODR, PIDR, PMR and ODR0 of port 1 in the wrong order, so P1x pins could
  not be driven. Corrected in `boards/fpb_rx140.overlay`.
- `env.diag`: `ok`, `no_ack` (nothing answers; the log then shows line levels, a scan of all addresses, and a scan with SDA
  and SCL swapped), `id_XX` (another chip), `bad_cal`, `timeout`, `range`, `rh_stuck`. Without a valid reading there are no
  values in the message, never old ones.

## Power saving

- ESP-01S (about 70 mA while on) switched off by its EN pin between the reports and during retry waits from 20 s on, or
  when it will be set up again anyway.
- **Software standby** between the reports (`src/standby.c`): all clocks stop except the 32 kHz crystal, the low power
  timer (LPT) and the watchdog; the LPT interrupt wakes the CPU, at the latest every 25 s to feed the watchdog. The kernel
  clock stands still meanwhile, so use `up_ms()` for times that span a sleep. Short waits use deep sleep mode.
- Wake-up path: LPT compare match 0 -> event link controller (ELSR8 = 0x32) -> its interrupt, vector 80, which is only
  raised when standby ends. The start therefore tries one 2 s standby; if the CPU did not wake up, the watchdog restarts it,
  firmware on trial is rolled back and confirmed firmware runs without standby until the next restart.
- The current was not measured. The board's debugger chip, its yellow LED4 and the green power LED3 are wired to the supply:
  firmware cannot switch them off.
- Period: `CONFIG_APP_PERIOD_S` (300 s; the website shows the node offline after 2 * period + 60 s without a message). In steady
  air the ESP is on 3 % of the time instead of 15 % with 60 s, calculated about 2 mA instead of 10.5 mA on average.
- The connection is closed with an MQTT DISCONNECT, so the broker keeps `online` while the node sleeps; a node that dies
  is noticed by the age of its last message.

## LEDs

LED1 and LED2 are never on (2.4.1: they are active high; the board dts says active low, so up to 2.4.0 "off" lit them,
corrected in the overlay). For debugging a node that does not get online, build with `CONFIG_APP_STATUS_LEDS=y`: both on for
1 s at power-up, then LED1 blinks the step it is at until the first connection: **1** ESP does not answer, **2**
Wi-Fi join, **3** TLS, **4** MQTT CONNECT, **5** UART/EN GPIO not ready, **6** no SSID in wifi.conf. After that both stay off.

## Topics and payload

| Topic | Content |
|---|---|
| `bbzorba/home-hub/v1/bathroom/state` | retained JSON, every 5 min or after a clear change |
| `bbzorba/home-hub/v1/bathroom/status` | retained `online`; Last Will `offline` if the connection breaks |
| `bbzorba/home-hub/v1/bathroom/history` | retained JSON, last 24 h as 5 min averages, about every 5 min: `{"step":300,"end":<unix time of the newest slot>,"temp_c":[..],"humidity":[..],"pressure_hpa":[..],"gas_kohm":[..]}`, null = no value; `gas_kohm` only if there is any |
| `bbzorba/home-hub/v1/bathroom/log` | console log as text, retained: the last cycle can be read at any time |
| `bbzorba/home-hub/v1/bathroom/ota/cmd`, `ota/st` | encrypted firmware updates, see [OTA.md](OTA.md) |

```
{"node":"bathroom","fw":"2.0.2","uptime_s":65,"ts":1798109129,"rssi":-62,"period_s":300,"env":{"ok":true,"temp_c":22.74,"humidity":54.50,"pressure_hpa":959.81,"diag":"ok"}}
```

`env.gas_kohm` = resistance of the gas sensor (VOCs lower it), only after a valid gas measurement. `ts` = unix time, set by SNTP every 6 hours, omitted until known. `rssi` = Wi-Fi dBm, 0 if unreadable.

`tools/bathroom_log.sh` shows the log. **The broker is public, anyone can read it:** never log credentials, the SSID or the MQTT
client id. Not visible there: a crash, or a node that never gets online (UART console, or a build with `CONFIG_APP_STATUS_LEDS=y`).

## Gas sensor (VOC): off

The code is complete (`CONFIG_APP_GAS=y`: every 5 min 320 °C for 150 ms, about 12 mA, resistance in kOhm; vapours lower it) but
switched off since 2.3.7: **the BME680 of this node restarts when its gas heater draws current.** Tested on 2026-12-25:

| test | result |
|---|---|
| gas conversion with the heater off, or with a target below room temperature | ok |
| 320 °C after a short / a long T+P measurement | restart after 10 / 80 ms: exactly when the heater starts |
| fixed target of about 60 °C / 100 °C and above | target not always reached / restart |
| other start currents (IDAC_HEAT) | restart |
| target raised slowly | about 120 °C reached (4 MOhm, too cold for VOCs), restart at about 160 °C |
| resistance header pin to module pin (multimeter) | 0.5 Ohm in VCC and in GND |

So the strip board and the firmware are ruled out. Left: the module's own solder joints on its underside, the plug contact, or
(most likely) the module or sensor itself. Temperature, humidity and pressure are not affected. With another BME680: set
`CONFIG_APP_GAS=y` in `prj.conf`; the website shows VOC with the first value. If the heater makes that one restart too, the other values
are measured again without it and the next try is after an hour.

## 24 h history

`src/hist.c`: every finished 5 min average is written to the MCU's 8 KB data flash (12 bytes with a CRC; 672 records, about
2.3 days; a block is erased every 1.75 h, so each block about every 2.3 days). After a power cut the node reads them back and
publishes them again; only the running 5 min are lost. While it is unplugged the broker still has the retained message.
The samples are taken every 60 s, also while the node is offline (clock already set), so a router or broker outage
leaves no hole; the history is published after reconnecting.

- Clock corrections: a sample 1-2 slots (up to 10 min) before the running one is ignored; further back, the old time was
  wrong: the running average is dropped and the new time is used.
- After a restart the write position comes from the ring layout (where the blank places begin), not from the newest time,
  and records later than the last one written are not loaded.

## Connection state machine (reference design, reuse for new nodes)

`main()` in `src/main.c`; every step has a stage number (blink code + log line).

```
ESP on + AT init (1) -> Wi-Fi join (2) -> TLS to broker (3) -> MQTT CONNECT (4) -> publish (0) -> ESP off, sleep
        ^                      ^                 ^                                      |
        | every 3rd failure    | Wi-Fi lost      | link lost, stream error              |
        +----------------------+-----------------+--------------------------------------+
```

- **Only the broken layer is redone:** a dropped TLS link does not rejoin Wi-Fi, a Wi-Fi loss does not reset the ESP. The ESP
  is reset by its EN pin only after 3 failures in a row.
- **Every wait ends:** each AT command and CONNACK has a time limit, and "ready" / "OK" / "CLOSED" end a wait at once, so no
  fixed delays are needed.
- **Backoff 5 s, doubled up to 300 s**, back to 5 s after a good connection.
- **State is published at once** after connecting.
- Pitfalls: clear the "Wi-Fi lost" flag after a successful join (the join itself reports a disconnect); never loop on
  `uart_irq_is_pending()` in the ISR; one line error must not switch the receiver off.
- `bathroom_node` 1.6.2 in the git history is the variant that stays connected (PINGREQ, 60 s reports, no sleep).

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

## Build, update, configure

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

Options: `Kconfig`. TLS: done by the ESP8266, server not verified by default (`mqtt_node_ESP01S/README.md`).

## Tests

`make -C applications/bathroom_node/tests` (BME680 formulas, JSON, log ring, update protocol) and
`make -C lib/esp01s_mqtt/tests`; gcc with `-Werror`, ASan and UBSan.
