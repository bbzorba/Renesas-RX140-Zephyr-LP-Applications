# Bathroom node shield for the Renesas FPB-RX140 (Fritzing): ESP-01S + MQ gas sensor interface

Extension of the checked `applications/mqtt_node_ESP01S/hw_design` shield (same 56 x 44 mm outline, same J1/J2 sockets, ESP-01S in the
left corner with antenna keep-out, C1/C2, same generator/checker/renderer tool chain). Author Baris Berk Zorba, 2026-12-19.

![PCB](images/FPB_RX140_bathroom_shield_pcb.png)

```
python3 tools/gen_fritzing.py      # parts/*.fzpz + FPB_RX140_bathroom_shield.fzz (deterministic)
python3 tools/check_fritzing.py    # must print ALL CHECKS PASSED
python3 tools/render_previews.py   # images/ (needs Fritzing 0.9.3b + Edge via WSL)
```

![breadboard](images/FPB_RX140_bathroom_shield_breadboard.png)

## What changed vs the mqtt_node_ESP01S shield

| new | what |
|---|---|
| **J3 "MQ"** | 1x4 male header 2.54 mm, right side of the shield (x 72.5 mm, 40 mm from the ESP-01S: heat + RF): pin 1 VCC5, 2 GND, 3 DO (n.c.), 4 AO |
| **J4 "5V IN"** | 1x2 male header above J3: pin 1 +5V, pin 2 GND |
| **R1 10k, R2 20k** | 0.25 W THT axial, 7.62 mm pitch: AO -> R1 -> GAS_AN -> R2 -> GND (5 V -> 3.33 V) |
| **C3 100 nF** | THT ceramic, GAS_AN to GND (optional filter) |
| GAS_AN -> **J2 pin 33** | column 17 outer row (x 63.56 mm, y 8.45 mm in the manual frame = P41 / AN001, INFERRED) |

0 vias, 2 layers; the new traces: 5V 0.6 mm (top), GND extension 0.6 mm (bottom: riser x 28.8 mm north to y 27, east to a bus at x 68.3 mm with
taps to J4-2, J3-2, R2.B, C3), AO and GAS_AN 0.3 mm (top; GAS_AN runs down the lane between J2 columns 16/17 to pin 33). Min clearance 0.27 mm, antenna
keep-out and Arduino-header clearance unchanged (checked). Silkscreen: "Bathroom node", "J3 MQ gas: VCC5 GND DO AO", "DO n.c.", "J4 5V IN (MQ heater)",
"R1 10k / R2 20k", pin labels, plus the existing ESP-01S marks.

Nets (checked in breadboard, schematic and PCB view, nothing else connected; GPIO0/GPIO2, J3 DO and all other J1/J2 pins open):
**3V3** = J2-8, ESP 3V3/EN, C1+, C2+. **GND** = J2-10, ESP GND, C1-, C2-, J4-2, J3-GND, R2.B, C3.
**ESP_TX/ESP_RX/ESP_RST** as before. **5V** = J4-1, J3-VCC5 only. **GAS_AO** = J3-AO, R1.A. **GAS_AN** = R1.B, R2.A, C3, J2-33.

## Wiring tables

Shield (all through the PCB):

| from | to | note |
|---|---|---|
| J4-1 +5V | J3-1 VCC5 | heater supply, about 150 mA, 5 V only for the MQ module |
| J4-2 / J3-2 GND | J2-10 GND | common ground |
| J3-4 AO | R1 -> GAS_AN -> R2 -> GND | 5 V swing becomes 3.33 V max |
| GAS_AN | J2-33 (P41 / AN001) | 12-bit ADC input, 3.3 V reference |
| J3-3 DO | not connected | silkscreen "DO n.c." |

**No-PCB version (jumper wires + resistors on a breadboard):** MQ module VCC -> 5 V source +; GND -> common GND (FPB J2-10 / any FPB GND); AO -> R1 10k -> node GAS_AN;
GAS_AN -> R2 20k -> GND; (optional 100 nF GAS_AN-GND); GAS_AN -> J2 pin 33 with a female Dupont wire; DO open. Never connect AO to J2-33 directly (up to 5 V; the RX140
pins are 3.3 V).

## 5 V source (the shield gets no 5 V from J1/J2)

1. **Primary: J7 pin 3.** J7 is a 3-pin header and fitted: pin 1 = 3.3 V, pin 2 = Board_VCC, pin 3 = main system 5 V. Leave the shunt on 1-2 (3.3 V, needs no soldering) and run
   one female jumper wire from **J7 pin 3 to J4 pin 1 (+5V)**; GND is already common via J2-10. This 5 V is after the reverse diode, so about 4.5-5 V (diode Vf up to
   0.55 V at 1 A). **Measure about 5 V between J7 pin 3 and GND before connecting the wire**; if J7 pin 3 is not 5 V, stop. The wire is not drawn in the breadboard view (the FPB part has no J7 connector).
2. Alternative: close copper jumper **E23** and take 5 V from Arduino **J9-5** with a wire to J4-1 (the FPB's J8 has a reverse diode; Arduino 5 V only exists with E23 closed).
3. Alternative: a separate USB 5 V supply on J4 (+5V, GND) with **common GND** to the FPB (breadboard view shows this variant).

## Caveat: J2 pin 33 = P41/AN001 is INFERRED

Same inference rule as the existing pins (column c: outer pin 2c-1, inner 2c): column 17 outer = pin 33. Verify unpowered with a meter before the first run:
J2 pin **33** <-> Arduino **J11-2 (A1, documented as P41/AN001 in the FPB-RX140 user's manual Table 8)**. If it does not beep, change `J2_GAS` in `tools/gen_fritzing.py`
and re-run generator/checker/renderer (re-check the GAS_AN route). Also verify the existing J2 pins (see the mqtt_node_ESP01S README) and keep the FPB's J7 shunt on 1-2 (ESP-01S is 3.3 V).

## MQ safety note

MQ-series sensors (MQ-2/-4/-7/-9/-135 ...) are cheap, drift, need a 24-48 h burn-in and a warm-up of 1-3 minutes after power-on, cross-react with humidity/alcohol/hairspray/steam
(bathroom!) and are not calibrated. The heater runs hot (about 150 mA at 5 V): keep it away from water and flammables. This node is a trend / hint sensor only, **not a certified gas
or CO alarm**; use a certified detector for safety.

## Fritzing parts (custom)

New: `Header_J3.fzpz`, `Header_J4.fzpz`, `Res_R1.fzpz`, `Res_R2.fzpz`, `Cap_C3.fzpz`, `MQ_module.fzpz` (generic MQ module: round sensor can + 4-pin header, breadboard drawing only),
`Supply_5V.fzpz` (generic 5 V source, breadboard drawing only). Others as in mqtt_node_ESP01S. The breadboard view shows FPB + shield + ESP-01S + divider, the MQ module wired to J3 and a 5 V supply wired to J4.

## Sources / assumptions

- FPB-RX140 v1 User's Manual R20UT5376EG0100: Fig. 7 (header coordinates), Table 8 (Arduino pins, A1 = P41/AN001, J9-5 5 V via E23), 5.1 (J7, 1 A limit). J7 facts as given by the project owner.
- Shield geometry/ESP-01S as in mqtt_node_ESP01S. R1/R2: standard 0.25 W axial (body 6.3 x 2.4 mm), pitch 7.62 mm; C3 2.54 mm ceramic.
- Not verified: J2 pin 33 identity; 3.3 V ADC reference of the RX140 on the FPB (AN001 full-scale = Board_VCC); the 5 V current budget of J7 pin 3 (about 150 mA heater is small versus the 1 A limit);
  Fritzing was only run in batch export mode; no electrical simulation.
