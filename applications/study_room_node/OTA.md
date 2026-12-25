# Bootloader and updates over Wi-Fi

Same idea as the home hub (`ESP32C6-Zephyr-IoT-Projects/applications/web_app/BOOTLOADER.md`): MCUboot, images signed with
ECDSA P-256, trial boot, automatic rollback, and the bootloader itself can be updated too. The hub's transport (mcumgr
over UDP) needs an IP stack on the chip. Here the ESP-01S has it, so images travel over the MQTT connection the node
already has.

## Commands

```
export IMGTOOL_PY=<python with cbor2, click, cryptography, intelhex>
applications/study_room_node/tools/build.sh              # MCUboot + signed app
applications/study_room_node/tools/ota.py                # send the app (about 20 s + 20 s restart)
applications/study_room_node/tools/ota.py --bootloader   # send MCUboot (needed rarely)
```

The node is online for a few seconds every 5 minutes only; `ota.py` keeps calling until it answers (up to about 5 min), then the
node stays awake for the transfer. It refuses while its clock is not set yet (first minute after a restart).

Raise `VERSION` first: the tool compares it with what the node reports afterwards. `ota.py` ends with `OK`, or `FAILED` and the
reason. It works from any network, jumper J4 stays closed.

**USB flash** (first time or rescue): open J4, plug in USB, `rfp-cli -d RX100 -t e2l -if fine -noquery -a -run
build/study_room_node/full.mot`, close J4, plug in again.

## Flash (256 KB, 2 KB blocks)

| Address | Size | Content |
|---|---|---|
| 0xFFFC0000 | 108 KB | slot 0: running app (512 byte header, max 104 KB image) |
| 0xFFFDB000 | 108 KB | slot 1: new image, afterwards the previous firmware |
| 0xFFFF6000 | 40 KB | MCUboot, with the reset vector and option memory at the very end |

The RX starts through a vector at the end of the flash, so MCUboot is at the top. The app's exception vectors are inside its
image; its startup code points the EXTB register to them.

## What happens

```mermaid
flowchart TD
    A[ota.py: hello + nonce] --> B[Node: nonce, keys for this transfer]
    B --> C{Start message<br/>authentic?}
    C -- no --> X([Ignored, flash untouched])
    C -- yes --> D[Node asks for chunk by chunk, writes slot 1]
    D --> E{SHA-256 correct?}
    E -- no --> X2([Refused, old firmware keeps running])
    E -- yes, app --> F[Marked for trial, restart] --> G{MCUboot:<br/>signature valid?}
    G -- no --> OLD[Old firmware]
    G -- yes --> H[Swap, new firmware on trial]
    H --> I{Online within 5 min?}
    I -- yes --> J([Confirmed])
    I -- no, or it hangs --> K[Restart, swap back] --> OLD
    E -- yes, bootloader --> L[Option memory and reset vector checked,<br/>changed sectors copied, compared] --> M([Restart])
```

- **Watchdog:** 35 s hardware watchdog (IWDT), fed only while the main loop shows up at least every 2 min.
- **Lost connection during a transfer:** the node asks for the same chunk again after the reconnect; gives up after 3 min.
- **Power cut during an app update:** MCUboot continues the swap at the next start.
- **Power cut while the bootloader is being copied (about 1 s):** the only case that needs a USB flash. Same as on the hub.

## Security

The broker is public and **the image contains the Wi-Fi password**, so a signature alone is not enough.

| Threat | Protection |
|---|---|
| Reading the image from the broker | Encrypted (HMAC-SHA256 in counter mode), keys derived per transfer from the device key |
| Foreign or changed images | HMAC on the start message and every chunk, SHA-256 of the whole, ECDSA signature in MCUboot |
| Replaying an old update | New nonce from both sides for every transfer (the node's contains the time) |
| Wearing out the flash | Nothing is erased before the start message is authenticated |

An attacker can still disturb a transfer by flooding the topic, but not change its result.

Keys are in `keys/` (git-ignored; copy in `/root/.secrets/study-room-node/`). **Back them up**; without them only a USB flash can update the node:
- `study-room-signing-key.pem`: `imgtool keygen -k ... -t ecdsa-p256`
- `ota.conf`: `CONFIG_APP_OTA_KEY="<64 hex digits>"`, e.g. from `openssl rand -hex 32`

## Protocol

`ota/cmd` (to the node) and `ota/st` (from the node), binary, described in `src/ota_proto.h`.
`make -C applications/study_room_node/tests` runs the real upload tool against the real node code: losses, corruption, replay,
wrong key, garbage.

## Zephyr 4.4 fixes this needs (`patches/`, applied by `build.sh`)

- **Flash erase:** the RX driver counted code flash blocks (2 KB) in data flash blocks (256 B) and erased 8 times too much.
- **Interrupt stubs:** the RX port copied the whole handler 240 times; one shared handler saves 20 KB in each image.
- `bgo-enable` is removed from the data flash in `dts/partitions.dtsi`, otherwise Renesas' library refuses code flash work.
- The RX port has no code partitions, so `CMakeLists.txt` and `mcuboot/mcuboot.ld` set the link addresses.
