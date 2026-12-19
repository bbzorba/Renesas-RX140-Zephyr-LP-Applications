# ESP-01S extension shield for the Renesas FPB-RX140 (Fritzing)

Hardware design for the Wi-Fi link of the RX140 MQTT node: an **ESP-01S** (ESP8266, AT firmware) on a small
**extension shield** that plugs onto the FPB-RX140's two **2x20 male breakout headers J1 and J2** (the shield has 2x20 female
sockets on its underside). Only UART6 (PD0/PD1), one reset GPIO (PD2) and 3.3 V / GND are used; the Pmod connectors
and the Arduino headers J9..J12 are not touched. Same tool chain and ESP-01S pinout as the nRF54L15 project
(`nordic/nRF54L15-Zephyr-BLE-Projects/applications/basak-plant-world-WiFi/hw_design`). Author Baris Berk Zorba, 2026-12-19.
(This replaces the earlier Pmod 2 adapter idea; those files are gone.)

![PCB](images/FPB_RX140_ESP01S_shield_pcb.png)

Files: `FPB_RX140_ESP01S_shield.fzz` (sketch: breadboard, schematic, PCB), `parts/*.fzpz` (custom parts),
`tools/gen_fritzing.py` (generator, deterministic), `tools/check_fritzing.py` (verifier), `tools/render_previews.py`
(Fritzing batch export + headless Edge, Windows tools through WSL), `images/` (SVG + PNG of the three views).

```
python3 tools/gen_fritzing.py      # parts/*.fzpz + the .fzz
python3 tools/check_fritzing.py    # must print ALL CHECKS PASSED
python3 tools/render_previews.py   # images/
```

![breadboard](images/FPB_RX140_ESP01S_shield_breadboard.png)

## Connections

All on J2 (the header along the bottom edge of the board in the top view, USB on the right). Columns c = 1..20 are
counted from the LEFT; outer row (nearest the board edge) = pin 2c-1, inner row = pin 2c; J2 pin 1 (square pad) is at the
left end of the outer row. Coordinates: FPB user's manual Fig. 7 (origin bottom-left; J2 x 22.92..71.18 mm, outer row
y = 8.45, inner row y = 10.99). J1 (top header, pin 1 at the RIGHT end of the outer row, y 46.55 / 44.01) has no connection.

| J2 pin | column / row | x (mm) | RX140 signal | goes to |
|---|---|---|---|---|
| 8 | 4 inner | 30.54 | VCC (3.3 V) | ESP-01S **3V3**, **EN**, C1+, C2+ |
| 10 | 5 inner | 33.08 | GND | ESP-01S GND, C1-, C2- |
| 26 | 13 inner | 53.40 | PD0 = TXD6 | ESP-01S **RXD** |
| 25 | 13 outer | 53.40 | PD1 = RXD6 | ESP-01S **TXD** |
| 24 | 12 inner | 50.86 | PD2 (GPIO) | ESP-01S **RST** |

Nets (checked by `check_fritzing.py` in all three views, nothing else connected): **3V3** = J2-8, ESP 3V3, ESP EN, C1+, C2+.
**GND** = J2-10, ESP GND, C1-, C2-. **ESP_TX** = ESP TXD -> J2-25. **ESP_RX** = J2-26 -> ESP RXD. **ESP_RST** = J2-24 -> ESP RST.
GPIO0/GPIO2 stay open (on-board pull-ups).

ESP-01S pinout (top view, PCB antenna on the left, header on the right):

| | row 1 (top) | row 2 | row 3 | row 4 (bottom) |
|---|---|---|---|---|
| inner column (towards antenna) | RXD | GPIO0 | GPIO2 | GND |
| outer column (module edge) | 3V3 | RST | EN (CH_PD) | TXD |

Firmware side: SCI6 (TXD6 = PD0, RXD6 = PD1), 3.3 V logic, 115200 8N1 typical for the AT firmware; RST = PD2 as a GPIO output.
PD2 is also the optional Arduino RESET (J9-3) but only if copper jumper E27 is closed; shipped open (manual Table 8), so PD2 is free.
**J7 must be on 1-2 (3.3 V)**: with 5 V on VCC the ESP-01S is destroyed. Also printed on the shield.

### Caveat: the J2 pin identity is INFERRED

The J2 pin functions above come from the silkscreen picture and the RX140 package pin order, not from a table in the manual
(the manual gives the J2 coordinates in Fig. 7 but no pin table for J1/J2). **Verify before powering the ESP:**

1. **Unpowered continuity** (multimeter, buzzer mode; the manual's Table 8 gives the Arduino side):
   J2 pin **25** (PD1) <-> Arduino **J12-1** (D0 / RX = PD1, RXD6); J2 pin **26** (PD0) <-> **J12-2** (D1 / TX = PD0, TXD6).
   J2 pin **8** (VCC) <-> **J9-4** (3.3 V, copper jumper E24 closed by default); J2 pin **10** (GND) <-> **J9-6** (GND).
   If any of these does not beep, the inference is wrong: do not use that pin.
2. **PD2 (pin 24)**: no Arduino pin carries it by default. Check it with a GPIO toggle (firmware blinks PD2, meter / LED on
   J2 pin 24), or temporarily close E27 and check J9-3 (then reopen it).
3. **Powered** by USB, ESP not attached: voltage between J2 pin 8 and pin 10 = about **3.3 V** (J7 on 1-2). About 5 V means J7 is on
   2-3: fix that first.
4. Only then attach the module (first minute: warm is fine, hot is not).

If your meter shows other pins, change `J2_VCC`, `J2_GND`, `J2_PD0..2` in the geometry section of `tools/gen_fritzing.py`; the
routes are written in terms of these pins, so re-run generator, checker and renderer (the traces may need a re-check).

## Shield PCB

![schematic](images/FPB_RX140_ESP01S_shield_schematic.png)

- Outline **56 x 44 mm** = x 19..75, y 5.5..49.5 mm in the FPB frame (manual Fig. 7 dimensions, origin converted to the
  top-left). The Arduino headers sit at y = 3.37 and y = 51.63 (body +-1.27 mm): the checker requires the shield to stay clear
  (it is 0.86 mm away). 2 layers, **0 vias**, signal traces 0.3 mm, 3V3/GND 0.6 mm, minimum clearance 0.27 mm (limit 0.254 mm).
  Traces pass between the 2.54 mm pads like in the nRF design.
- **J1, J2**: 2x20 female sockets on the underside. Their pads sit exactly on the header pins in the top view (pin 1 marks: J1
  right end of the outer row, J2 left end of the outer row, square marks on the silkscreen). The shield is only put down on the
  board, never flipped, so the top-view coordinates need no mirroring; the checker compares every pad with the manual's coordinates.
- **U1**: 2x4 female socket for the ESP-01S on the **top** side in the left (bottom-left) corner, module long axis along x. Its
  8.8 mm PCB antenna **overhangs the left shield edge**; a copper-free keep-out box (antenna end + 1.5 mm margin, dashed on the
  silkscreen) is enforced on both layers by `check_fritzing.py` (nearest copper 1.57 mm). Pins used from J2 are 3-12 columns away,
  so the traces are 20-30 mm long; UART at 115200 baud does not care.
- **C1** 100-470 uF electrolytic radial (drawn 100 uF, d 5 mm, at most 7 mm tall so it fits under the module on the 8.5 mm socket;
  a larger can must go elsewhere; optional), **C2** 100 nF ceramic (optional); 6.9 to 11.6 mm from U1 3V3/GND. Silkscreen: pin-1
  marks for J1/J2, "ESP-01S", "C1 100-470uF", "C2 100nF", "J7 must be 1-2 (3.3 V)".
- The FPB-RX140 appears in the PCB view only as a one-line reference text (no copper).

Order list: 2x 2x20 female 2.54 mm sockets, 1x 2x4 female 2.54 mm socket (8.5 mm), C1, C2 (optional), ESP-01S.

## No PCB needed: female-female Dupont wires on J2

The same connections straight from the J2 male header pins to the ESP-01S pins (female-female Dupont wires: one female end onto
the J2 pin, the other onto the ESP-01S pin):

| wire | J2 pin | ESP-01S pin |
|---|---|---|
| 3V3 | 8 (VCC, column 4 inner) | 3V3 |
| EN | 8 (second wire, or a jumper from the ESP 3V3 pin) | EN |
| GND | 10 (GND, column 5 inner) | GND |
| TX | 26 (PD0 / TXD6) | RXD |
| RX | 25 (PD1 / RXD6) | TXD |
| RST | 24 (PD2) | RST |

GPIO0/GPIO2 stay open. Do the pin check above first. If you can, add 100 uF + 100 nF directly across the ESP-01S 3V3/GND pins (the
ESP8266 pulls 300-400 mA peaks while transmitting; the manual states only the 1 A limit for the whole board and no rating of the
3.3 V regulator). Do not plug the ESP-01S itself into the Arduino/Pmod sockets: its pin order is not theirs.

## Fritzing parts (custom, none is in Fritzing core)

| file | part |
|---|---|
| `FPB_RX140.fzpz` | board 95 x 55 mm; connectors only for J1 pins 1..40 (connector0..39) and J2 pins 1..40 (connector40..79); Arduino headers J9..J12, Pmods J13/J14, USB, MCU, J7 (shunt on 1-2), buttons drawn for orientation (approximate) |
| `Shield_socket_2x20_J1.fzpz`, `..._J2.fzpz` | the shield's female sockets; J1's breadboard graphic also draws the translucent shield outline |
| `ESP01S_socket_2x4_U1.fzpz` | U1; breadboard view = the module seen from the top, pins at the socket pads |
| `ESP01S_module.fzpz` | library part with the same pinout (not used in the sketch) |
| `Cap_C1.fzpz`, `Cap_C2.fzpz` | 100-470 uF radial (drawn 100 uF), 100 nF ceramic |

Breadboard view = FPB-RX140 with the shield on it (sockets exactly on the J1/J2 header pins, linked pin n to pin n), the ESP-01S in
its corner and the five connections as coloured wires along the PCB trunks.

## Sources

- Renesas FPB-RX140 v1 User's Manual R20UT5376EG0100 Rev.1.00 (local copy `docs/rx140-user-manual.pdf`): Fig. 7 (board
  95 x 55 mm, header coordinates), 5.1 (Board_VCC, J7, 1 A limit), Table 8 (Arduino: J12-1 = PD1 RXD6, J12-2 = PD0 TXD6, J9-3
  RESET / PD2 via E27).
- J1/J2 pin-1 positions and the J2 pin assignment (inferred) as given by the project owner.
- ESP-01S pinout and 24.75 x 14.5 mm outline: nRF project README ("Pinout of the ESP-01S"), Ai-Thinker / AZ-Delivery datasheets.

## Not verified / assumptions

- **J2 pin functions (VCC/GND/PD0/PD1/PD2) inferred**; see the verification steps. The design is parametrised on them.
- FPB drawing is approximate: header and Arduino-row coordinates are from the manual, the rest (MCU, USB, buttons, J7, Arduino
  header lengths) is read off the board picture and only serves orientation.
- Not measured: clearance of the shield's 8.5 mm sockets over the components under it, and detuning of the antenna that
  overhangs the left shield edge 2 mm (in x) from the FPB's Pmod 1 socket (J13) and over the FPB's PCB ground plane. If the Wi-Fi
  range is poor, raise the module (taller socket) or move it on a short cable.
- ESP-01S dimensions (1.8 mm pin-to-edge, 8.8 mm antenna) are datasheet-picture values; modules differ by about 0.5 mm.
- Net labels are the pin names on the symbols, not Fritzing net-label parts; Fritzing itself was only run in batch export mode.
