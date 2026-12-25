# Architecture

How the code in this repository is built inside. How to use it is in [README.md](README.md) and in the README of each app.

Zephyr 4.4.0 applications for the Renesas FPB-RX140 board (R5F51406, RXv2 core with FPU, 256 KB code flash, 48 KB RAM,
8 KB data flash). The main one is `bathroom_node`, a sensor node that reports over Wi-Fi and sleeps in between.

| Part | What it is |
|---|---|
| `applications/bathroom_node` | BME680 node: MQTT over TLS, MCUboot, signed updates over Wi-Fi, 24 h history, standby |
| `applications/mqtt_node_ESP01S` | Node that stays connected and publishes a state JSON (builds, not tested on hardware) |
| `applications/tsl2591_serial` | TSL2591 light sensor test on the serial console |
| `applications/multithreaded_buttons_LEDs` | Three threads: two LEDs and a button |
| `applications/blink_LED` | Toggles one LED every second |
| `lib/esp01s_mqtt` | ESP-01S AT command driver and a small MQTT 3.1.1 client, used by both nodes |
| `patches/` | Two fixes for the Zephyr RX port |
| `tools/`, `west-manifest/` | west launcher, serial monitor, MQTT log viewer, west manifest (Zephyr v4.4.0) |

`external/` (Zephyr, MCUboot, modules) is third party code and is fetched by west.

## bathroom_node

### Block diagram

```mermaid
flowchart LR
    BME["BME680"]
    subgraph MCU["FPB-RX140 (R5F51406)"]
        APP["app: main.c"]
        OTA["ota.c, ota_proto.c"]
        HIST["hist.c"]
        LIB["lib esp01s_mqtt"]
        SB["standby.c (LPT)"]
        BOOT["MCUboot"]
        CF[("code flash<br/>256 KB")]
        DF[("data flash<br/>8 KB")]
    end
    ESP["ESP-01S<br/>AT firmware: Wi-Fi, TLS, SNTP"]
    BR(["MQTT broker"])
    PC["PC: tools/ota.py"]
    WEB["website (Live Lab)"]
    CON["USB-UART adapter"]
    BME <-- "software I2C P17/P16" --> APP
    APP --> HIST --> DF
    APP --> LIB
    APP --> SB
    APP --> OTA --> CF
    BOOT --> CF
    LIB <-- "UART SCI6 115200" --> ESP
    APP -- "GPIO P21 to EN" --> ESP
    APP -- "UART SCI5 console" --> CON
    ESP <-- "MQTT over TLS 8883" --> BR
    BR <-- "ota/cmd, ota/st" --> PC
    BR --> WEB
```

### Source files (`applications/bathroom_node`)

| File | Job |
|---|---|
| `src/main.c` | Connection loop, session, measuring, publishing, sleeping, log over MQTT |
| `src/bme680_src.c`, `bme680_calc.c` | Sensor registers and bus test; integer compensation formulas |
| `src/hist.c` | 5 minute averages in RAM and as a ring in data flash |
| `src/standby.c` | Software standby with the low power timer; `up_ms()` |
| `src/log_ring.c` | RAM ring for console output |
| `src/ota_proto.c`, `sha256.c` | Update protocol, hash and HMAC (plain C, also built on the PC) |
| `src/ota.c` | Flash writing, MCUboot trial/confirm, bootloader update, watchdog, reboot |
| `src/app.h` | Topic names and timing constants |
| `boards/fpb_rx140.overlay`, `dts/partitions.dtsi` | Pins, software I2C bus, flash partitions |
| `mcuboot/` | Configuration, overlay and linker script for MCUboot |

The overlay also corrects the Port 1 register addresses of Zephyr 4.4 (needed for P16/P17). I2C is done in software
(`gpio-i2c`); the README explains why.

### Build

`tools/build.sh [app|boot|all]` does the whole build. `make build` alone does not apply the patches, build MCUboot or sign.

```mermaid
flowchart LR
    P["patches/*.patch<br/>applied to external/zephyr"] --> WA["west build (app)"]
    P --> WB["west build (MCUboot)"]
    CFG["prj.conf + wifi.conf<br/>+ keys/ota.conf + overlay"] --> WA
    CM["CMakeLists.txt makes<br/>slot0.ld and slot0.conf"] --> WA
    MC["mcuboot.conf, mcuboot.ld,<br/>mcuboot.overlay, signing key"] --> WB
    WA --> APPBIN["app.bin"]
    APPBIN -- "imgtool sign (ECDSA P-256)" --> S["bathroom.signed.bin"]
    WB --> M["mcuboot.bin (40960 bytes)"]
    S --> F["full.bin, full.mot"]
    M --> F
```

- Both builds add `-mcpu=rx64m` (RXv2 with FPU), see the Makefile comment.
- The RX port has no code partitions. `CMakeLists.txt` therefore edits Zephyr's RX linker script: it drops the fixed vectors
  (they belong to MCUboot) and keeps the exception vectors inside the image. `src/start.ld` puts the startup code first.
- The app is linked behind a 512 byte MCUboot header (`CONFIG_ROM_START_OFFSET=0x200`).
- `wifi.conf` and `keys/` are git-ignored. `full.mot` and the signed image contain the Wi-Fi password.

| Output | Folder | Used by |
|---|---|---|
| `bathroom.signed.bin` | `build/bathroom_node` | `tools/ota.py` |
| `mcuboot.bin` | `build/bathroom_mcuboot` | `tools/ota.py --bootloader` |
| `full.mot` | `build/bathroom_node` | USB flash |

### Flash

| Way | When | How |
|---|---|---|
| USB (on-board E2 OB, FINE) | first time, or rescue | `rfp-cli -d RX100 -t e2l -if fine -noquery -a -run full.mot`, jumper J4 open |
| Over Wi-Fi | normal updates | `tools/build.sh`, raise `VERSION` first, then `tools/ota.py` |

- Do not connect `rfp-cli` without programming: the README reports that this erases the chip.
- J4 must be closed for normal operation.
- The plain `zephyr.mot` has no bootloader and does not start.

### Flash layout

Code flash, 0xFFFC0000 to 0xFFFFFFFF, 2 KB blocks (`dts/partitions.dtsi`):

| Address | Size | Partition | Content |
|---|---|---|---|
| 0xFFFC0000 | 108 KB | `image-0` (slot 0) | running app, 512 byte header first |
| 0xFFFDB000 | 108 KB | `image-1` (slot 1) | staged image, after a swap the previous firmware |
| 0xFFFF6000 | 40 KB | `mcuboot` | bootloader; option memory, ID code and reset vector at the very end |

An app update may use at most 104 KB of slot 1. The last two 2 KB blocks are for MCUboot's swap and trailer.

Data flash (8 KB, 256 byte blocks): history records of 12 bytes with CRC16, 672 records, written as a ring.

### Start

```mermaid
flowchart TD
    A["Reset or power on"] --> B["CPU takes the reset vector at the end of flash"]
    B --> C["MCUboot startup: stacks, vectors, data, bss"]
    C --> D{"Swap or revert pending?"}
    D -- yes --> E["Swap slot 0 and slot 1 (swap using move)"]
    D -- no --> F["Check the signature of slot 0"]
    E --> F
    F --> G["Jump to slot 0 + 0x200"]
    G --> H["Zephyr reset.S: stacks, EXTB, INTB, data, bss"]
    H --> I["Kernel and driver init, then main()"]
    I --> J["LEDs off, printk hook for the log ring"]
    J --> K["ota_setup: start watchdog, check trial state, load key"]
    K --> L["standby_init: one 2 s test standby"]
    L --> M["hist_init: read history from data flash"]
    M --> N["esp_at_init, then the connection loop"]
```

- MCUboot runs without console and log.
- A new image runs "on trial" until one report has been published. `ota_confirm()` then keeps it.
- A trial image that is not confirmed after `CONFIG_APP_OTA_TRIAL_S` (300 s) reboots. MCUboot then brings back the old one.
- If the test standby does not wake up, the watchdog restarts the node. Confirmed firmware then runs without standby
  until the next restart.

### Wi-Fi and MQTT connection state machine

`main()` in `src/main.c`. The number is the stage (log line and optional LED blink code). The reasons for this design are in
the README section "Connection state machine".

```mermaid
stateDiagram-v2
    state "1 ESP setup (reset by EN, AT init, SNTP and TLS)" as Setup
    state "2 Wi-Fi join" as Join
    state "3 TLS to broker" as Tls
    state "4 MQTT CONNECT" as Conn
    state "0 Session (publish, listen)" as Run
    state "ESP off, sleep" as Sleep
    state "Backoff wait" as Back
    [*] --> Setup
    Setup --> Join : OK
    Join --> Tls : joined
    Tls --> Conn : link open
    Conn --> Run : CONNACK 0
    Run --> Sleep : DISCONNECT sent
    Sleep --> Setup : period over or value moved
    Setup --> Back : error
    Join --> Back : error
    Tls --> Back : error
    Conn --> Back : error
    Run --> Back : link lost
    Back --> Setup : ESP not configured
    Back --> Join : not joined or Wi-Fi lost
    Back --> Tls : Wi-Fi still up
```

- Only the broken layer is redone.
- Backoff starts at 5 s and doubles up to 300 s. A good session sets it back to 5 s.
- The ESP is set up again after every 3rd failure in a row, and when the wait is 20 s or more. It is then off while waiting.
- Time limits: "ready" 6 s, join 25 s, TLS open 25 s, CONNACK 10 s, send 3 s for the prompt and 8 s for "SEND OK".
- With an empty SSID the node only waits (stage 6). If the UART or EN pin is not ready it stops (stage 5).

### Measure, report and sleep

```mermaid
flowchart TD
    A["Connect (state machine above)"] --> B{"Connected?"}
    B -- no --> C["Backoff wait, keep sampling every 60 s"]
    C --> A
    B -- yes --> D["Set clock if due, read RSSI and BME680"]
    D --> E["Publish state and online, history if a new slot started"]
    E --> F["Confirm firmware, subscribe ota/cmd, publish log"]
    F --> G["Listen 2 s, longer while an update or clock setting runs"]
    G --> H["MQTT DISCONNECT, ESP off"]
    H --> I["Standby in steps of at most 25 s"]
    I --> J{"60 s over and clock known?"}
    J -- yes --> K["Read sensor, add to history"]
    K --> L{"Moved by 0.3 degC, 2 %RH or 1 hPa?"}
    L -- yes --> A
    L -- no --> M{"Period over?"}
    J -- no --> M
    M -- yes --> A
    M -- no --> I
```

- The period is `CONFIG_APP_PERIOD_S` (300 s). The second report after a start comes after 60 s, because the first one has
  no time yet.
- The clock comes from the ESP (SNTP) and is set again every 6 hours. Without it nothing is added to the history.
- Interrupts and threads: the UART interrupt fills a 1024 byte ring buffer; all AT and MQTT work runs in `main`. A kernel
  timer feeds the watchdog. The LPT interrupt ends standby. An LED thread exists only with `CONFIG_APP_STATUS_LEDS=y`.
- **Standby:** `standby_ms()` starts the low power timer from the 32 kHz crystal and executes `wait`. The kernel clock stands
  still, so `up_ms()` adds the slept time. The wake-up path is described in the README.
- **Watchdog:** 35 s (IWDT). It is fed only while the main loop has called `ota_alive()` within the last 120 s.

### Topics

All under `bbzorba/home-hub/v1/bathroom/`: `state`, `status` (retained, Last Will `offline`), `history`, `log`, `ota/cmd`,
`ota/st`. Payloads are in the app [README](applications/bathroom_node/README.md#topics-and-payload).

### Update over Wi-Fi

Details, security and protocol: [applications/bathroom_node/OTA.md](applications/bathroom_node/OTA.md).

```mermaid
sequenceDiagram
    participant P as ota.py (PC)
    participant B as MQTT broker
    participant N as Node
    participant M as MCUboot
    loop until the node is awake
        P->>B: ota/cmd H (PC nonce)
    end
    B->>N: H
    N->>P: ota/st N (both nonces, MAC, version)
    Note over P,N: session keys from device key and nonces
    P->>N: S (type, size, SHA-256, MAC)
    N->>N: check MAC, erase last block of slot 1
    loop each 512 byte chunk
        N->>P: R (offset)
        P->>N: D (offset, encrypted data, MAC)
        N->>N: decrypt, write slot 1, read back
    end
    N->>N: check SHA-256 and image magic, request test boot
    N->>P: F
    N->>M: software reset
    M->>M: check signature, swap slots
    M->>N: start new firmware (on trial)
    N->>B: publish state
    N->>N: confirm image
    B->>P: state with new version and uptime
```

- All messages between PC and node go through the broker.
- A lost chunk is asked for again every 3 s. After 60 tries the node gives up.
- A bootloader update (`--bootloader`) uses the same transfer. The node then checks the reset vector and option memory and
  copies only the changed blocks to the top of flash. A power cut during this copy needs a USB flash.

### Host tests

| Command | Covers |
|---|---|
| `make -C applications/bathroom_node/tests` | BME680 formulas, history, log ring, and the real `ota.py` against the node's protocol code |
| `make -C lib/esp01s_mqtt/tests` | MQTT packets, AT parser and escaping |

## Shared library `lib/esp01s_mqtt`

| File | Job |
|---|---|
| `esp_at.c` | UART receive interrupt and ring buffer, AT commands, TLS link, guard against a noisy RX line |
| `esp_at_util.c` | Byte stream parser (`+IPD`, status lines), escaping, field parsing |
| `mqtt_min.c` | Builds and parses MQTT 3.1.1 QoS 0 packets |

An app includes it with `esp01s_mqtt.cmake`. The devicetree must provide the node label `esp_uart` and the property
`esp-reset-gpios` under `zephyr,user`. All functions must be called from one thread. The Zephyr network stack is not used.

## mqtt_node_ESP01S

Same library, ESP-01S on SCI6, reset on PD2. It stays connected: state every 60 s and on SW1, PINGREQ when idle.
LED1 blinks per publish, LED2 shows "connected". No bootloader, no sleep. See its [README](applications/mqtt_node_ESP01S/README.md).

```mermaid
flowchart TD
    A["main: LEDs, SW1, UART"] --> B["Reset and set up ESP if needed"]
    B --> C["Join Wi-Fi if needed"]
    C --> D["Open TLS, MQTT CONNECT"]
    D --> E{"Connected?"}
    E -- no --> F["Wait with backoff 5 to 300 s<br/>reset ESP after every 3rd failure"]
    F --> B
    E -- yes --> G["Poll ESP and SW1"]
    G --> H{"Link lost or no PINGRESP?"}
    H -- yes --> F
    H -- no --> I{"60 s over or SW1 pressed?"}
    I -- yes --> J["Publish state and online"]
    J --> G
    I -- no --> K["PINGREQ after 60 s without sending"]
    K --> G
```

## tsl2591_serial

TSL2591 on the hardware I2C bus (RIIC0, P17/P16). The driver uses deferred init: the app first reads the chip ID.

```mermaid
flowchart TD
    A["3 LED1 blinks, I2C scan"] --> B{"Every 8th tick (1 s)"}
    B -- yes --> C{"Sensor present?"}
    C -- no --> D["Check ID, start driver"]
    C -- yes --> E["Read lux, visible, IR and print"]
    D --> F["LED2 on"]
    E --> F
    B -- no --> G["LED2 off if sensor present"]
    F --> H["LED1 toggles if lux is 300 or more"]
    G --> H
    H --> I["Sleep 125 ms"]
    I --> B
```

## multithreaded_buttons_LEDs and blink_LED

- `multithreaded_buttons_LEDs`: `main` configures the pins and returns. `led1_thread` and `led2_thread` toggle LED1 (P20) and
  LED2 (P32) with 250 or 750 ms. `button_thread` polls SW1 (P30) every 20 ms and switches between the two speeds.
  All three threads have priority 5. The overlay disables MTU1, which would otherwise take P20.
- `blink_LED`: one loop that toggles an LED, prints a line and sleeps 1 s.

## Building the other apps

`make build COMPILE_DIR=applications/<app>` runs `west build -b fpb_rx140` into `build/<app>` (through
`tools/west_compat.py`). `make setup` creates the virtual environment and fetches Zephyr. `make flash` runs `west flash`
(on Linux J-Link unless `FLASH_RUNNER=rfp`). These apps start directly from the reset vector, without MCUboot.

## Debug

- **Serial console:** UART5 (SCI5, PA4 TX, PA3 RX), 115200 8N1. The board's USB has no virtual COM port, so a 3.3 V
  USB-UART adapter is needed. Wiring is in the bathroom_node README.
- **Log over MQTT** (bathroom_node): `tools/bathroom_log.sh`. The broker is public. A crash or a node that never gets online
  is not visible there.
- **Blink codes:** build with `CONFIG_APP_STATUS_LEDS=y`.
- **Debugger:** no working debug setup for this board is in the repo. `.vscode/launch.json` uses OpenOCD with settings for an
  ESP32-C6. `make debug` only does a clean build.

| Sign | Meaning (from the app READMEs) |
|---|---|
| Blink 1 / 2 / 3 / 4 | ESP does not answer / Wi-Fi join / TLS / MQTT CONNECT |
| Blink 5 / 6 | UART or EN pin not ready / no SSID in `wifi.conf` |
| `env.diag` = `no_ack`, `id_XX`, `bad_cal` | sensor not answering, wrong chip, unstable calibration data |
| `env.diag` = `timeout`, `range`, `rh_stuck` | no result, result out of range, humidity at a limit |
| Nothing runs after USB replug or RESET | jumper J4 is open |
| Sensor restarts when heating for gas | known fault of this node's sensor, `CONFIG_APP_GAS=n` |

## Zephyr patches

| Patch | Why |
|---|---|
| `zephyr-rx-flash-erase-block-size.patch` | The RX flash driver used the data flash block size when erasing code flash |
| `zephyr-rx-shared-interrupt-stub.patch` | One shared interrupt handler instead of 240 copies, saves about 20 KB |
