# Study room node hardware

**Current build: ESP-01S + BME680 on a stripboard shield (24 strips x 21 holes) that plugs into the female Arduino headers J9, J10, J12**
(same pins as the jumper-wire version in `wiring/`; ESP GND on J9-7). Copper side up, modules soldered underneath without sockets (about
11 mm to the FPB, the J1/J2 pins are 8.5 mm high, so the modules sit between them). 9 header pins, 6 wires, the cut across hole row 12
plus 5 cuts between holes 7 and 8. J10 is 1 mm off the 2.54 mm grid (standard Arduino offset): bend its 3 pins. Only the marked header
pins may be fitted: others would touch the ESP or BME680 strips. Plan, generated and checked by `stripboard/stripboard_plan.py`:

![stripboard](stripboard/study_room_stripboard.png)

**As built (2026-12-25, works):** same nets and wires as the plan, three differences. The modules sit lower: ESP-01S pins in hole rows 8 / 9
(cut between them), BME680 pins in row 10 (strips 5 and 6 cut at row 7). *All* header pins are fitted, so two more cuts between the header
row and the first wire joint (hole rows 2 / 3) are **required**:

| strip | header pin | without the cut |
|---|---|---|
| 16 | J12-6 = D5 = P20 (LED1, driven by the firmware) | holds the ESP TX line, the node never hears the ESP |
| 19 | J12-3 = D2 = P30 (user button S1 to GND) | pressing S1 shorts the ESP 3.3 V strip to GND |

Strip 18 joins ESP RST to J12-4 = D3 = PH2: harmless only while PH2 stays an input, do not use it as an output.
Checks before power: no beep across any cut nor between 3.3 V and GND, also with S1 pressed. About 10 kOhm was measured across the strip 19 cut
(probably the pull-up of S1; not confirmed), copper left in the cut would read near 0 Ohm.

The BME680 pin order can differ between modules: match the printed names. The shield below is the older design for the J1/J2 male
headers with MQ-2 and TSL2591; it has no BME680 and is not used.

# Older shield for the Renesas FPB-RX140: ESP-01S + MQ-2 gas sensor interface + TSL2591 light sensor (hand-built on a STRIPBOARD)

Two versions of the same circuit (same J1/J2 sockets): the routed **PCB** (PCB view of the Fritzing file, kept as designed, **without** the light sensor) and the
**stripboard** build (Fritzing breadboard + schematic views and the build guides below, **with** the Adafruit TSL2591 light sensor on I2C: firmware RIIC0 i2c0, SDA = P17, SCL = P16, address 0x29). Author Baris Berk Zorba, 2026-12-20. No external power supply: 5 V comes from FPB header **J7 pin 3**.

```
python3 tools/gen_fritzing.py        # parts/*.fzpz + FPB_RX140_study_room_shield.fzz (deterministic)
python3 tools/check_fritzing.py      # must print ALL CHECKS PASSED (includes the strip-level check)
python3 tools/render_previews.py     # images/ breadboard, schematic, pcb (needs Fritzing 0.9.3b + Edge via WSL)
python3 tools/render_build_guide.py  # images/*_stripboard_copper_side.png and *_component_side.png (matplotlib)
```

![breadboard](images/FPB_RX140_study_room_shield_breadboard.png)

## Stripboard: which side, what is mounted where

- Stock board assumed **44 strips x 36 holes** (not confirmed; `SB_STOCK` in `tools/gen_fritzing.py`). The shield only needs a piece of **22 strips x 17 holes (55.9 x 43.2 mm)**:
  score and snap it out of the stock board (`SB_STRIPS`, `SB_ROWS`); a bigger piece would hit the FPB's Arduino headers / Pmods.
- Strips run **vertically** (the view's top to bottom = FPB J1 side to J2 side). Strip letters **A..V** run left to right in the copper-side view (strip A = left edge, V = right edge);
  holes are numbered **1..17** top to bottom. A hole is written like `G11` (strip G, hole 11). **Strips B..U are the J1/J2 columns 1..20** (strip B = column 1).
- **Everything is on the UNDERSIDE** (the non-copper side that faces the FPB): the female socket pieces for J1/J2, the ESP-01S socket, R1, R2, C3, the pin headers J3 / J4 and the wire links.
  Their leads come up through the holes and are **soldered on the copper side, which faces UP** while the shield is plugged onto the FPB (board "upside-down" = copper up).
  **Exception: the TSL2591 breakout sits ON TOP of the copper side** (flat, face up, see below).
- **The Fritzing breadboard view and `images/*_stripboard_copper_side.png` look at the COPPER side from above, board in its mounted position** (same x/y frame as the FPB top view, no mirroring;
  J1 row at the top, J2 row at the bottom). `images/*_stripboard_component_side.png` is the underside view = the **left-right MIRROR** (strip V on the left).
  Part bodies in the Fritzing view are drawn "as seen through the board".
- The J7 -> J4 wire and the MQ-2 module (breadboard view only) are shown off the board.
- The TSL2591 breakout is drawn on top; the wire links (component side, underneath) are drawn above it so that they stay visible.

![copper side](images/FPB_RX140_study_room_shield_stripboard_copper_side.png)

## Why the cuts: a vertical strip shorts both rows of a 2xN header

A strip crosses both rows of the J2 header (inner row hole 15, outer row hole 16 of the same column) and the two rows of the ESP-01S 2x4 socket. So:

- Only the **needed J2 socket pins are fitted** (single-row pieces cut from a 1x40 female header, pitch 2.54): J2-8, J2-10 (1x2 inner row, strips E, F), J2-24, J2-26 (1x2 inner row, strips M, N),
  J2-25 (1x1 outer row, strip N), J2-33 (1x1 outer row, strip R). On J1: **2 mechanical-only pins** (one 1x2 piece in the outer row, strips B-C: J1-39, J1-37, they sit on strips that carry nothing else)
  and the **2 I2C pins J1-23 (P17 SDA, hole J1) and J1-24 (P16 SCL, hole J2)** (INFERRED, see the caveat below), a 1x2 piece in strip J.
  Unused MCU pins are therefore never shorted to each other or to power.
- J2 column 13 (strip N): PD0 (inner, N15) and PD1 (outer, N16) are separated by **cut N15|N16**.
- J1 column 12 = strip J: SDA (J1) and SCL (J2) sit on the same strip as the ESP GND (J11) and its GND link, so they are isolated by **cuts J1|J2 and J2|J3**; each pin is alone on its strip piece, the I2C wires are soldered to the **tail of the socket pin** (same hole).
- Strip M carries RST (M14, M15): **cut M13|M14** makes M1..M13 a separate strip piece = the TSL2591 VIN strip.
- The ESP-01S socket is turned so that the strips run **across** its two rows: 4 strips x 2 holes, one cut between the two rows of each strip (cuts G..J 11|12).

## Cut list (10 knife cuts, cut the copper fully through between the two holes; check with a meter)

| # | strip | between | why |
|---|---|---|---|
| c1 | G | G11 \| G12 | ESP RXD (G11) from ESP 3V3 (G12) |
| c2 | H | H11 \| H12 | ESP GPIO0 (n.c., H11) from ESP RST (H12) |
| c3 | I | I11 \| I12 | ESP GPIO2 (n.c., I11) from ESP EN (I12) |
| c4 | J | J11 \| J12 | ESP GND (J11) from ESP TXD (J12) |
| c5 | N | N15 \| N16 | J2-26 PD0 (N15) from J2-25 PD1 (N16) |
| c6 | S | S7 \| S8 | R1 stands along strip S and bridges this cut: AO side (S6) from GAS_AN side (S9) |
| c7 | T | T3 \| T4 | J3 DO (T3, n.c.) from the rest of strip T (C3 leg, GAS_AN link) |
| c8 | M | M13 \| M14 | TSL2591 VIN pad (M13, upper strip piece M1..M13) from ESP RST / J2-24 (M14, M15) |
| c9 | J | J1 \| J2 | J1-23 P17 SDA (J1) from J1-24 P16 SCL (J2) |
| c10 | J | J2 \| J3 | J1-24 P16 SCL (J2) from the ESP GND strip piece J3..J11 |

## Component list (hole of each lead)

| part | holes | note |
|---|---|---|
| J2 sockets, 1x2 inner row | E15 (J2-8, 3V3), F15 (J2-10, GND) | female, body below |
| J2 socket 1x2 inner row | M15 (J2-24, PD2), N15 (J2-26, PD0) | |
| J2 socket 1x1 outer row | N16 (J2-25, PD1) | |
| J2 socket 1x1 outer row | R16 (J2-33, P41/AN001) | |
| J1 mechanical socket, 1x2 outer row | B1, C1 (J1-39, J1-37) | nothing connected |
| J1 sockets 1x2 (outer + inner row of column 12) | J1 (J1-23, P17 SDA), J2 (J1-24, P16 SCL) | INFERRED pin numbers; wires J1-Q1 / J2-P2 soldered to the pin tails |
| TSL1 Adafruit TSL2591 breakout (PID 1980, 25.4 x 17.8 mm) | pads on hole row 13: M13 VIN, O13 GND, P13 SCL, Q13 SDA (N13 = 3Vo and R13 = INT stay EMPTY) | **on top of the copper side**, face up, see below |
| U1 ESP-01S 2x4 female socket (opens DOWN) | G11 RXD, G12 3V3, H11 GPIO0, H12 RST, I11 GPIO2, I12 EN, J11 GND, J12 TXD | module hangs under the board, antenna up, pinout mirrored (see below) |
| J3 MQ-2 header 1x4, male, long pins UP | V3 VCC5, U3 GND, T3 DO (n.c.), S3 AO | plug the MQ-2 with Dupont wires |
| J4 5V IN header 1x2 | V4 +5V, U4 GND | wire from FPB J7 pin 3 to V4 |
| R1 10 k (0.25 W) | S6 (A, AO), S9 (B, GAS_AN) | along the strip over cut c6 |
| R2 20 k | R12 (A, GAS_AN), U12 (B, GND) | across strips R..U |
| C3 100 nF (optional filter) | T14 (GAS_AN), U14 (GND) | |
| header 1x6 male (2.54 mm) for TSL1 | holes M13..R13, **pull out pins 2 (3Vo) and 6 (INT)** | short pins down through the board (solder on the underside), long pins up through the breakout; the plastic body is a 2.5 mm stand-off |
| C1 100-470 uF, C2 100 nF (optional, **DNP-ok**) | E4 (+) F4 (-); E8 F8 | ESP decoupling between the 3V3 strip E and the GND strip F; the node works without them (the user prefers none) |

Parts total: **2 resistors (10 k, 20 k)**, 1 x 100 nF optional, 2 caps optional/DNP-ok, **1 x TSL2591 breakout + 1x6 header** (no extra parts: the breakout has its own 10 k I2C pull-ups, the FPB has more via copper jumper E22).

## Link list (13 insulated wire links on the component side, 0.3-0.5 mm solid wire, lie flat on the board)

| link | what |
|---|---|
| G17 - E17 | ESP 3V3 strip G (G12) -> J2-8 strip E (3V3) |
| I13 - G13 | ESP EN (strip I) -> 3V3 strip G |
| H14 - M14 | ESP RST (strip H) -> J2-24 PD2 strip M |
| J17 - N17 | ESP TXD (strip J) -> J2-25 PD1, strip N below cut c5 |
| G10 - N10 | ESP RXD (strip G above c1) -> J2-26 PD0, strip N above cut c5 |
| F6 - J6 | J2-10 GND strip F -> ESP GND strip J above c4 |
| J5 - U5 | ESP GND strip J -> right GND strip U (J3 GND, J4 GND, R2.B, C3) |
| S15 - R15 | strip S below c6 (R1.B) -> J2-33 strip R (GAS_AN) |
| T11 - S11 | strip T below c7 (C3 leg) -> strip S below c6 (GAS_AN) |
| M9 - E9 | TSL VIN strip piece M1..M13 -> J2-8 strip E (3V3), red |
| O7 - U7 | TSL GND strip O -> right GND strip U, black |
| J2 - P2 | J1-24 P16 SCL (wire soldered to the pin tail at J2) -> strip P (TSL SCL pad P13), purple |
| J1 - Q1 | J1-23 P17 SDA (wire soldered to the pin tail at J1) -> strip Q (TSL SDA pad Q13), cyan |

`tools/check_fritzing.py` models every strip as a conductor, applies the 10 cuts, adds the 13 links and the 38 fitted pins, and requires exactly the 10 nets below (no short, no open, every unused pin alone on its conductor);
it also verifies that the .fzz buses, links and pins equal this model. It also checks the TSL2591 geometry (body inside the piece, clear of the tall J3/J4 pins, beside the ESP antenna area, 3Vo / INT unfitted). Mutation tests: removing cut c5 reports a short between PD0, PD1, ESP RXD and TXD; removing c8 shorts TSL VIN to RST / 3V3.
The routed PCB view has no light sensor: there the two J1 I2C pins and TSL1 are excluded from the netlist and the J1 pins must stay unconnected.

**Nets:** 3V3 = J2-8, ESP 3V3, ESP EN, C1+, C2+, TSL VIN. GND = J2-10, ESP GND, J4 GND, J3 GND, R2.B, C3, C1-, C2-, TSL GND. I2C_SDA = J1-23 (P17) - TSL SDA. I2C_SCL = J1-24 (P16) - TSL SCL. ESP_TX = ESP TXD - J2-25. ESP_RX = J2-26 - ESP RXD. ESP_RST = J2-24 - ESP RST.
5V = J4 +5V, J3 VCC5. GAS_AO = J3 AO, R1.A. GAS_AN = R1.B, R2.A, C3, J2-33. Open: ESP GPIO0, GPIO2, J3 DO, TSL 3Vo and INT, the 2 J1 mechanical pins.

## ESP-01S on the underside: mirrored pinout

The module plugs into the socket from below (socket opens down, **antenna up**, toward J1) and hangs about 8.5 mm under the board. Seen from the copper side (the Fritzing view), strips G..J left to right carry
(top row hole 11 / bottom row hole 12): RXD/3V3, GPIO0/RST, GPIO2/EN, GND/TXD. This follows from the datasheet pinout (top view, antenna left: inner column RXD GPIO0 GPIO2 GND, outer column 3V3 RST EN TXD,
pairs RXD-3V3, GPIO0-RST, GPIO2-EN, GND-TXD) viewed from the back. **Check the orientation with a dry fit before soldering.** Mechanical risks to verify: the hanging module (chip side down, about 2.5 mm above the FPB) must clear
the FPB parts below it, the socket must not touch the J2 male header body (the socket is 2 holes above J2), and the strips under the antenna (G..J upwards) are copper: for the best Wi-Fi range
scrape the strips away above hole 6 on strips G..K if the range is poor. Fallback: ESP-01S on its own small adapter / wires.

## TSL2591 light sensor: mounting

- Position: hole rows 7..14, strips K..T (body x 44.5..69.9 mm, y 23.7..41.5 mm in the FPB frame), **flat, face up, sensor window free** (nothing above it; keep the J7 wire and the MQ-2 wires clear), the sensor chip near the middle of the board.
  It is 2.5 mm beside the ESP-01S antenna area (which hangs under strips G..J, holes 1..6) and on the opposite side of the shield from J3 (MQ-2 heater, the MQ-2 module itself is off-board on wires).
- Solder the 1x6 male header into M13..R13 with the SHORT pins through the board (soldered on the underside, flush) and the long pins up; **before that pull out the plastic header pins 2 (3Vo) and 6 (INT)**
  (3Vo is the breakout's own 3.3 V regulator output, INT is not used; their holes N13 / R13 lie on the PD0 and GAS_AN strips). Put the breakout on the long pins (silkscreen VIN at the left, toward the ESP) and solder it on top.
- Under the breakout there are solder joints and wire links of R1, R2, C3 and the links (holes 7..14, strips K..T): **trim the leads flush and put a piece of Kapton / insulating tape on the board under the breakout**.
- I2C: 3.3 V logic. The breakout powers itself from VIN (3.3 V rail of the shield) and has 10 k pull-ups to its own 3.3 V; no extra parts.

## Build steps

1. Cut the 22 x 17 piece from the stock board (strips vertical). Number holes as above (strip letters from the left of the copper side, holes from the J1 end).
2. Make the 10 cuts c1..c10 with a 3 mm drill bit or a knife; remove the copper burrs; **check each cut with the meter (no beep across it)**.
3. Underside: insert and solder (from the copper side) the socket pieces: J2 pieces first (plug them on the FPB's J2 male header, put the stripboard on top to align, solder), then the J1 pieces
   (mechanical B1-C1, and the 1x2 piece J1-J2 for SDA/SCL; plug them on the FPB's J1 header too), then the ESP socket (opening down), R1 (over c6), R2, C3 (and C1/C2 if wanted), J3/J4 (male header, **long pins up through the board**, body below; or solder flying wires if you prefer).
4. Solder the 13 wire links (stripped 3 mm ends through the two holes, soldered on the copper side; the SDA / SCL links start at the pin tails of the J1 socket pieces in J1 and J2).
   Then mount the TSL2591 on top (see above).
5. Wire from FPB **J7 pin 3** to **V4 (J4 +5V)** (female Dupont on the FPB side, soldered end at the board).

## Continuity checks (unpowered, FPB not connected)

Meter on the socket pin tops (copper side): **J2-8 <-> ESP 3V3 <-> EN** beep; **J2-10 <-> ESP GND <-> J4 GND <-> J3 GND** beep; **3V3 <-> GND no beep**; **J2-25 <-> ESP TXD**, **J2-26 <-> ESP RXD**, **J2-24 <-> ESP RST** beep, and none of these to each other or to GND;
**J4 +5V <-> J3 VCC5** beep, **5V <-> 3V3 / GND no beep**; **J3 AO <-> R1 (10 k)**, **J2-33 <-> R1.B <-> R2.A <-> C3**; **J2-33 <-> GND = 20 k**; **J3 DO open**; the 2 J1 mechanical pins open to everything.
**TSL2591 / J1 (the J1 pin identity is INFERRED, test it with the meter before plugging in):** FPB unpowered, shield not plugged in, meter on the Arduino header: **J1 P17 pin (J1-23, hole J1) beeps to Arduino J10-9 (SDA), J1 P16 pin (J1-24, hole J2) beeps to J10-10 (SCL)**
(measure on the J1 male header of the FPB: P17 = outer row, P16 = inner row, 12th column from the square pin-1 pad at the right end); on the shield: **J1 pin tail <-> TSL SDA pad Q13**, **J2 <-> TSL SCL pad P13**, **TSL VIN M13 <-> J2-8 <-> ESP 3V3**,
**TSL GND O13 <-> J2-10**, SDA <-> SCL no beep, SDA / SCL <-> 3V3 / GND no beep, 3Vo hole N13 and INT hole R13 empty. If the J1 pins are different: set `J1_SDA`, `J1_SCL` at the top of `tools/gen_fritzing.py` (they must be the two pins of one column) and re-run generator, checker and renderers; the strip, cuts and links follow.
Before connecting the J7 wire: **measure about 5 V between J7 pin 3 and GND** (if not, stop). Verify the J2 pin identity by continuity (below).

## Caveat: J2 pin identity is INFERRED

Column c: outer pin 2c-1, inner 2c (from the left, FPB-RX140 manual Fig. 7). J2 pin 33 = P41/AN001 must beep to Arduino J11-2 (A1); J2 pins 8 (3V3), 10 (GND), 24 (PD2), 25 (PD1/RXD6), 26 (PD0/TXD6) likewise
(measure 3.3 V / GND on the powered FPB first). If a pin differs, change `J2_VCC ... J2_GAS` and the SB_* data in `tools/gen_fritzing.py` and re-run generator, checker and renderers.

## Caveat: J1 pin identity (P17 SDA = pin 23, P16 SCL = pin 24) is INFERRED

J1/J2 have no pin table in the manual; only the silkscreen photo (FPB-RX140 v1 manual R20UT5376EG0100, Figure 24 'Breakout Pin Headers J1 and J2', page 26). Read from that photo: **J1 pin 1 is the square pad at the RIGHT end of the outer row**
(outer row = nearer the top board edge). The labels under J1 are printed on two staggered levels: one label centred under a column, one offset by half a pitch. From the left: column 1 unlabelled; PC5 (col 2), PC6 (offset), PC7 (col 3), P54 (offset), P55 (col 4),
PH0 (offset), PH1 (col 5), PH3 (col 6), P12 (offset), P13 (col 7), P14 (offset), P15 (col 8), P16 (offset), **P17 (col 9)**; middle columns unlabelled (crystal area); from the right: P06 (col 20 = pin-1 column), P03 (offset), P04, NC, PJ1, PG7, PH7, PH6, RES#.
Rule (same as J2: outer pin = 2c-1, inner pin = 2c, c counted from the pin-1 end; the centred label is the outer pin, the offset label the inner pin of that column, as P06 / P03 at pin 1 / pin 2):
column 9 from the left = column **12** from the pin-1 end, so **P17 = outer pin 23, P16 = inner pin 24**. The labels of one column therefore carry consecutive package pins. **Not verified**: the offset label could also belong to the neighbouring column,
the labels may be shifted, and no connectivity was measured. P17 / P16 are RIIC0 SDA0 / SCL0 (Arduino J10-9 / J10-10, per the board's Arduino mapping): use the continuity test above to confirm. The part names, silkscreen notes (J1 socket PCB silk) and Fritzing part descriptions say INFERRED.

## Power: no external supply

**J7 pin 3** = main 5 V (reverse diode before it, so 4.5-5 V, 1 A limit). Leave the J7 shunt on **1-2** (3.3 V). The MQ-2 heater draws about 150 mA (preheat can reach ~200 mA); the ESP-01S 300-400 mA peaks come from the 3.3 V rail.
The wire is shown in the breadboard view from FPB J7-3 to J4 +5V.

## MQ-2 safety / placement note

The MQ-2 (LPG, propane, methane, smoke, hydrogen, alcohol) drifts, needs a 24-48 h burn-in and a 1-3 min warm-up, and reacts to humidity, cooking fumes and cleaners: a trend / hint sensor only, **not a certified gas or smoke alarm**.
Mount it on the wall near but not above the stove (no steam or grease), away from the extractor hood. The heater is hot: keep flammables and water away. The AO divider (R1 10 k / R2 20 k) brings the 0..5 V output to 0..3.33 V; never connect AO directly to J2-33.
The MQ-2 parts stay in the design (optional); the TSL2591 sits on the opposite side of the shield from the ESP-01S antenna and, via wires, away from the MQ-2 heater.

## Jumper-wire version (no stripboard, no capacitor, no resistor, no MQ-2)

FPB-RX140 + ESP-01S + BME680 (CJMCU-680) + optional USB-UART bridge, joined with Dupont wires only. Files in `wiring/`
(the stripboard design above is untouched): `FPB_RX140_study_room_wiring.fzz` (Fritzing 0.9.3b), `images/FPB_RX140_study_room_wiring_breadboard.png|svg`,
`images/FPB_RX140_study_room_wiring_schematic.png|svg`, `gen_wiring.py` (generator), `check_wiring.py` (netlist check, `--selftest` = mutation test),
`render_wiring.py` (batch export with the installed Fritzing, like `tools/render_previews.py`). PCB view: parts placed, no traces (not used).

Arduino headers J9 / J10 / J12 are female: male-to-female wires. J2 is male: female-female wires. Pins: user's manual Table 8.

| From | To | Colour |
|---|---|---|
| J9-4 (3.3 V) | ESP-01S 3V3 | red |
| J9-6 (GND) | ESP-01S GND | black |
| J12-5 (D4, P21) | ESP-01S EN | orange |
| J12-1 (D0/RX, PD1 RXD6) | ESP-01S TXD | green |
| J12-2 (D1/TX, PD0 TXD6) | ESP-01S RXD | blue |
| J9-2 (IOREF = Board_VCC, 3.3 V with J7 on 1-2) | BME680 VCC | red |
| J10-7 (GND) | BME680 GND | black |
| J10-9 (SDA, P17) | BME680 SDA | teal |
| J10-10 (SCL, P16) | BME680 SCL | yellow |
| J2-13 (PA4 TXD5), only for the log | USB-UART RXD | purple |
| J2-10 (GND), only for the log | USB-UART GND | black |

Not connected: ESP-01S RST, IO0, IO2; BME680 SDO, CS (sensor not found: CS to 3.3 V, then power cycle). J9-3 (RESET) and J9-5 (5V) stay empty.
The I2C pull-ups are on the board (copper jumper E22). Power the board off while wiring.

**BME680: works** (2026-12-24, study_room_node 2.0.2, address 0x77): 22.7 °C, 54.5 %RH, 959.8 hPa. The TSL2591 is not in this drawing;
it would share the same two I2C pins (address 0x29).

`wiring/parts/` holds the part copies made for this diagram (FPB with the Arduino pins, ESP-01S standalone, CJMCU-680, USB-UART bridge, notes box).
The CJMCU-680 drawing is approximate, not a PCB footprint.
Check: `python3 wiring/check_wiring.py` (geometry + XML netlist, breadboard and schematic) and `python3 wiring/check_wiring.py --selftest`.

## Routed PCB version (unchanged design, renamed)

Same 56 x 44 mm outline, J1/J2 2x20 sockets, ESP-01S in the left corner with antenna keep-out, J3/J4 headers on the right, 0 vias, 2 layers (min clearance 0.27 mm).
See `images/FPB_RX140_study_room_shield_pcb.png` and `_schematic.png`.

![PCB](images/FPB_RX140_study_room_shield_pcb.png)

## Fritzing parts (custom, parts/*.fzpz)

`Adafruit_TSL2591.fzpz` (derived from Adafruit's Fritzing part via `parts/src/Adafruit_TSL2591_header_only.fzpz`, CC BY-SA 3.0; breadboard + schematic only), `Stripboard.fzpz` (22 x 17 holes, one bus per strip segment after the cuts), `FPB_RX140.fzpz` (now with connector J7-3 = 5 V), `Shield_socket_2x20_J1/J2.fzpz` (breadboard drawing shows only the fitted pins), `ESP01S_socket_2x4_U1.fzpz`,
`Header_J3.fzpz` / `Header_J4.fzpz`, `Res_R1/R2.fzpz`, `Cap_C1/C2/C3.fzpz`, `MQ_module.fzpz` (generic MQ-2 module, breadboard only), `ESP01S_module.fzpz` (library only).

## Sources / assumptions

- FPB-RX140 v1 User's Manual R20UT5376EG0100: Fig. 7 (header coordinates), Table 8 (A1 = P41/AN001), 5.1 (J7 limit 1 A). J7 pin 3 = 5 V as stated by the project owner (verify by measuring).
- Stock stripboard 44 x 36 holes ASSUMED; strips vertical (user's photo). Strip pitch 2.54 mm; R1/R2 7.62 mm (3 holes).
- TSL2591: Adafruit PID 1980 (header pin order VIN 3Vo GND SCL SDA INT, 25.4 x 17.78 mm); I2C 0x29; firmware (RIIC0 i2c0, SDA P17, SCL P16, board pull-ups via copper jumper E22) from the application sources.
- Not verified: J1 pin identities (P17 = 23, P16 = 24), J2 pin identities, the ESP-01S under-board clearance and pinout orientation, the 3.3 V ADC reference of the board; Fritzing was only run in batch export mode; no electrical simulation.
