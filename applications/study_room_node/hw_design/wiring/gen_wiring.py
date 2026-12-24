#!/usr/bin/env python3
"""Generate FPB_RX140_study_room_wiring.fzz: JUMPER-WIRE diagram of the study room node (Fritzing 0.9.3b).

Boards and Dupont wires only: FPB-RX140 + ESP-01S + BME680 (CJMCU-680), wired directly. No breadboard, no stripboard, no capacitor, no resistor.
(The TSL2591 light sensor will be drawn later.) Pins are the Arduino Uno headers of the FPB-RX140 v1 User's Manual
R20UT5376EG0100, Table 8: ESP 3V3 = J9-4, GND = J9-6, EN = J12-5 (D4, P21), TX = J12-1 (D0/RX, PD1 RXD6),
RX = J12-2 (D1/TX, PD0 TXD6); RST/IO0/IO2 not connected.
BME680 on I2C0, Arduino headers too: VCC = J9-2 (IOREF = Board_VCC, 3.3 V with J7 on 1-2), GND = J10-7, SDA = J10-9 (P17),
SCL = J10-10 (P16); SDO/CS not connected; pull-ups are on the board (E22).
Console log (UART5 = SCI5, 115200 8N1; board dts sci5_default) to a 3.3 V USB-UART bridge on the MALE breakout header J2:
adapter RXD <- J2-13 (silkscreen PA4, TXD5), adapter GND - J2-10 (silkscreen GND). J2-14 (PA3, RXD5) is optional and not wired;
adapter VCC stays open. The manual has no J2 pin table: pin numbers come from the silkscreen (UM Figure 24, pin 1 = square pad).
Reuses the generator helpers (Part, SchRouter, write_fz, sch_box) of ../tools/gen_fritzing.py and the parts of ../parts/
(FPB_RX140, ESP01S_module); does NOT modify the stripboard design. New part copies go to ./parts/:
  * CJMCU_680.fzpz         : BME680 breakout (6-pin header)
  * FPB_RX140_wiring.fzpz  : FPB part + Arduino J9-2/4/6, J10-7/9/10, J12-1/2/5 as connectors, full schematic symbol
                             (all Arduino headers drawn at their real positions, UM Figure 17: J9 + J11 bottom, J10 + J12 top)
  * ESP01S_standalone.fzpz : ESP-01S module drawn standalone (2x4 male header) instead of the socket-footprint drawing
  * Wiring_notes.fzpz      : breadboard-only text part (legend + notes)
  * USB_UART_bridge.fzpz   : generic 3.3 V USB-UART bridge + J2 pin view
Deterministic: re-run any time.   python3 gen_wiring.py
"""
import os
import re
import sys
import zipfile
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HW, 'tools'))
import gen_fritzing as gf  # noqa: E402
from gen_fritzing import Part, SchRouter, tree_to_chains, sch_box, write_fz, inch, f, PXMM, PITCH  # noqa: E402

SRC_PARTS = os.path.join(HW, 'parts')
OUT_PARTS = os.path.join(HERE, 'parts')
SKETCH = 'FPB_RX140_study_room_wiring'
FZZ = os.path.join(HERE, SKETCH + '.fzz')

# ---- pin assignment: FPB-RX140 v1 User's Manual R20UT5376EG0100, Table 8 (Arduino Uno headers)
J9_3V3, J9_GND = 4, 6                                              # Arduino power header J9 pins
J12_RX, J12_TX, J12_EN = 1, 2, 5                                   # Arduino digital header J12: D0/RX, D1/TX, D4
CID_J9_3V3, CID_J9_GND = 'connector81', 'connector82'
CID_J12_RX, CID_J12_TX, CID_J12_EN = 'connector83', 'connector84', 'connector85'
CID_J9_IOREF = 'connector86'                                       # BME680 VCC
CID_J10_GND, CID_J10_SDA, CID_J10_SCL = 'connector87', 'connector88', 'connector89'
J9_CIDS = {2: CID_J9_IOREF, J9_3V3: CID_J9_3V3, J9_GND: CID_J9_GND}
J10_CIDS = {7: CID_J10_GND, 9: CID_J10_SDA, 10: CID_J10_SCL}
J12_CIDS = {J12_RX: CID_J12_RX, J12_TX: CID_J12_TX, J12_EN: CID_J12_EN}
NEW_CONNECTORS = ((CID_J9_3V3, 'J9-4', 'Arduino power header J9 pin 4 = 3.3 V (female)'),
                  (CID_J9_GND, 'J9-6', 'Arduino power header J9 pin 6 = GND (female)'),
                  (CID_J12_RX, 'J12-1', 'J12-1 D0/RX = PD1 RXD6 (female)'),
                  (CID_J12_TX, 'J12-2', 'J12-2 D1/TX = PD0 TXD6 (female)'),
                  (CID_J12_EN, 'J12-5', 'J12-5 D4 = P21 (female)'),
                  (CID_J9_IOREF, 'J9-2', 'J9-2 IOREF = Board_VCC, 3.3 V with J7 on 1-2 (female)'),
                  (CID_J10_GND, 'J10-7', 'J10-7 GND (female)'),
                  (CID_J10_SDA, 'J10-9', 'J10-9 SDA = P17 SDA0 (female)'),
                  (CID_J10_SCL, 'J10-10', 'J10-10 SCL = P16 SCL0 (female)'))

FPB_OLD = 'FPB_RX140_v1_Renesas_9c1e4b7a2d5f4e60a3b8c6d0e2f41a74_1'
FPB_NEW = 'FPB_RX140_wiring_v1_Renesas_5d2a7c13e8b94f06a1c3d7e90b4f2a68_1'
ESP_OLD = 'ESP01S_module_ESP8266_7d3f2a68b1c94e05a8b60012_1'
ESP_NEW = 'ESP01S_standalone_ESP8266_2b7e9d41c6a84f03b5d10021_1'
NOTE_MOD = 'Wiring_notes_study_room_8e4c1a77d2f946b0a3c50031_1'
BME_MOD = 'CJMCU_680_BME680_4c8d2e5f7a1b46c3b9e60051_1'
UART_MOD = 'USB_UART_bridge_3V3_6a1f0c3e9b274d85a4e20041_1'
CID_J2_GND, CID_J2_TXD = 'connector49', 'connector52'              # J2-10, J2-13

# Arduino headers at their REAL positions (FPB frame, mm): UM Figure 17 (portrait) rotated 90 deg counter-clockwise, on the
# 2.54 mm grid of the adjacent breakout row. Bottom edge: J9 then J11 below J2. Top edge: J10 then J12 above J1.
def j2_col(c):
    return gf.HX0 + PITCH * (c - 1)                # column c of J1 / J2, counted from the left


J9_Y, TOP_Y = 51.63, 3.37
# (x of the leftmost pin, pin names left to right, pin numbers left to right)
J9_HDR = (j2_col(4), ['NC', 'IOR', 'RST', '3V3', '5V', 'GND', 'GND', 'VIN'], list(range(1, 9)))
J11_HDR = (j2_col(13), ['A0', 'A1', 'A2', 'A3', 'A4', 'A5'], list(range(1, 7)))
J10_HDR = (j2_col(2), ['SCL', 'SDA', 'AREF', 'GND', 'D13', 'D12', 'D11', 'D10', 'D9', 'D8'], list(range(10, 0, -1)))
J12_HDR = (j2_col(13), ['D7', 'D6', 'D5', 'D4', 'D3', 'D2', 'D1/TX', 'D0/RX'], list(range(8, 0, -1)))


def header_svg(hdr, y, label_y, number_y, cids):
    """Female header (black, square holes); pins listed in cids get connector graphics."""
    x0, names, numbers = hdr
    j = ['<rect x="%s" y="%s" width="%s" height="2.54" fill="#101010"/>' % (f(x0 - 1.27), f(y - 1.27), f(PITCH * len(names)))]
    for k, (nm, n) in enumerate(zip(names, numbers)):
        x, used = x0 + PITCH * k, n in cids
        if used:
            j.append('<rect id="%spin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (cids[n], f(x - 0.5), f(y - 0.5)))
        else:
            j.append('<rect x="%s" y="%s" width="1.0" height="1.0" fill="#4a4a4a"/>' % (f(x - 0.5), f(y - 0.5)))
        col = 'ffe680' if used else 'cfd8e8'
        j.append('<text x="%s" y="%s" font-family="Droid Sans" font-size="0.7" fill="#%s" text-anchor="middle">%s</text>' % (f(x), label_y, col, nm))
        j.append('<text x="%s" y="%s" font-family="Droid Sans" font-size="0.8" fill="#%s" text-anchor="middle">%d</text>' % (f(x), number_y, col, n))
    return ''.join(j)


# =============================================================================================
# parts
# =============================================================================================
def read_fzpz(name):
    with zipfile.ZipFile(os.path.join(SRC_PARTS, name)) as z:
        return {n: z.read(n).decode('utf-8') for n in z.namelist()}


def write_fzpz(name, files):
    os.makedirs(OUT_PARTS, exist_ok=True)
    with zipfile.ZipFile(os.path.join(OUT_PARTS, name), 'w', zipfile.ZIP_DEFLATED) as z:
        for k in sorted(files):
            zi = zipfile.ZipInfo(k, (2026, 12, 20, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, files[k])
    return files


def rename(files, old, new):
    return {k.replace(old, new): v.replace(old, new) for k, v in files.items()}


def build_fpb():
    src = rename(read_fzpz('FPB_RX140.fzpz'), FPB_OLD, FPB_NEW)
    fzp_n = [k for k in src if k.startswith('part.')][0]
    bb_n = [k for k in src if k.startswith('svg.breadboard.')][0]
    sc_n = [k for k in src if k.startswith('svg.schematic.')][0]
    ic_n = [k for k in src if k.startswith('svg.icon.')][0]
    bb = src[bb_n]
    # J9 (power) and J12 (digital): 8-pin header blocks along the bottom edge (they replace the J9 / J11 black boxes)
    def sub(old, new):
        nonlocal bb
        assert old in bb, old
        bb = bb.replace(old, new)

    # J2: drop the breakout signal call-outs, nothing is wired there
    bb, n = re.subn(r'<text [^>]*>(VCC|GND|PD2|PD1|PD0|P41)</text>', '', bb)
    assert n == 6, n
    text = '<text x="%s" y="%s" font-family="Droid Sans" font-size="%s" fill="#ffffff" text-anchor="%s">%s</text>'
    black = '<rect x="%s" y="%s" width="%s" height="2.54" fill="#101010"/>'
    label = '<text x="%s" y="%s" font-family="Droid Sans" font-size="1.1" fill="#ffd0d0" text-anchor="middle">%s (Arduino, NOT used)</text>'
    end = lambda hdr: hdr[0] + PITCH * (len(hdr[1]) - 1)
    # bottom edge: J9 (power) and J11 (analog, not used)
    sub(black % ('28.5', '50.36', '19') + label % ('38', '55.53', 'J9'),
        header_svg(J9_HDR, J9_Y, 49.9, 48.9, J9_CIDS) + text % (f(J9_HDR[0] - 1.8), 52.2, 1.4, 'end', 'J9 (Arduino power)'))
    sub(black % ('54', '50.36', '13') + label % ('60.5', '55.53', 'J11'),
        header_svg(J11_HDR, J9_Y, 49.9, 48.9, {}) + text % (f(end(J11_HDR) + 1.8), 52.1, 1.1, 'start', 'J11 (Arduino analog A0-A5, not used)'))
    # top edge: J10 (I2C) and J12 (digital)
    sub(black % ('19.4', '2.1', '24.6') + label % ('31.7', '1.67', 'J10'),
        header_svg(J10_HDR, TOP_Y, 5.6, 6.6, J10_CIDS) + text % (f(J10_HDR[0] + PITCH * 3 + 1.8), 1.5, 1.2, 'start', 'J10 (Arduino, I2C)'))
    sub(black % ('46.5', '2.1', '20.5') + label % ('56.75', '1.67', 'J12'),
        header_svg(J12_HDR, TOP_Y, 5.6, 6.6, J12_CIDS) + text % (f(end(J12_HDR) + 1.8), 3.9, 1.4, 'start', 'J12 (Arduino digital)'))
    # J1 / J2 captions: clear of the Arduino pin names
    sub('y="6.25" font-family', 'y="14.4" font-family')
    sub('<text x="72.78" y="6.75" font-family="Droid Sans" font-size="1.1" fill="#ffffff" text-anchor="middle">J1 pin 1</text>',
        text % (73.2, 9.8, 1.1, 'start', 'J1 pin 1'))
    sub('J2 (2x20 male)', 'J2 (2x20 male)')
    sub('y="49.75" font-family', 'y="40.9" font-family')
    src[bb_n] = bb
    src[ic_n] = bb.replace('<g id="breadboard">', '<g id="icon">')
    # schematic: full symbol, J1 on the left; the used Arduino pins at the top right (same row order as the ESP symbol), then J2
    left = [(i, 'J1-%d' % (i + 1)) for i in range(40)]
    right = [(81, 'J9-4 3V3'), (85, 'J12-5 D4 (P21)'), (83, 'J12-1 D0/RX (PD1)'), (84, 'J12-2 D1/TX (PD0)'), (82, 'J9-6 GND')]
    j2n = {10: ' GND', 13: ' PA4 TXD5', 14: ' PA3 RXD5'}
    right += [(40 + i, 'J2-%d%s' % (i + 1, j2n.get(i + 1, ''))) for i in range(40)]
    right += [(86, 'J9-2 IOREF 3V3'), (88, 'J10-9 SDA (P17)'), (89, 'J10-10 SCL (P16)'), (87, 'J10-7 GND'), (80, 'J7-3 5V (unused)')]
    src[sc_n] = sch_box('FPB-RX140 (J1 left; J9-J12, J2 right)', left, right, w=1500, label_size=40)
    # fzp: title, description, new connectors
    fz = src[fzp_n]
    fz = fz.replace('<title>Renesas FPB-RX140 v1 (J1 / J2 breakout headers)</title>', '<title>Renesas FPB-RX140 v1 (J1 / J2 breakout headers + Arduino J9, J10, J12 pins)</title>')
    fz = fz.replace('<description>Renesas FPB-RX140 v1 (95 x 55 mm).',
                    '<description>Wiring-diagram copy of the FPB-RX140 part: adds Arduino J9-2/4/6, J10-7/9/10, J12-1/2/5 (connector81..89, user manual '
                    'R20UT5376EG0100 Table 8), headers at their real positions (Figure 17). Renesas FPB-RX140 v1 (95 x 55 mm).')
    add = ''
    for cid, nm, d in NEW_CONNECTORS:
        add += ('  <connector id="%s" name="%s" type="female">\n   <description>%s</description>\n   <views>\n'
                '    <breadboardView><p layer="breadboard" svgId="%spin"/></breadboardView>\n'
                '    <schematicView><p layer="schematic" svgId="%spin" terminalId="%sterminal"/></schematicView>\n   </views>\n  </connector>\n'
                % (cid, nm, d, cid, cid, cid))
    fz = fz.replace(' </connectors>', add + ' </connectors>')
    src[fzp_n] = fz
    return write_fzpz('FPB_RX140_wiring.fzpz', src)


# ESP-01S standalone drawing (top view, antenna DOWN, 2x4 male header on the top edge). Pin order from the existing part's description:
# top row (module edge) 3V3 RST EN TXD, second row RXD GPIO0 GPIO2 GND (left to right).
ESP_W, ESP_H = 17.0, 29.0
ESP_COL0 = 4.69                      # x of the first header column
ESP_ROW_O, ESP_ROW_I = 2.54, 5.08    # y of the module-edge row / second row
ESP_ORDER_OUT = [('3V3', 7), ('RST', 6), ('EN', 5), ('TXD', 4)]
ESP_ORDER_IN = [('RXD', 3), ('GPIO0', 2), ('GPIO2', 1), ('GND', 0)]


def esp_pin_xy(name):
    for row, y in ((ESP_ORDER_OUT, ESP_ROW_O), (ESP_ORDER_IN, ESP_ROW_I)):
        for k, (nm, _) in enumerate(row):
            if nm == name:
                return ESP_COL0 + PITCH * k, y
    raise KeyError(name)


def build_esp():
    src = rename(read_fzpz('ESP01S_module.fzpz'), ESP_OLD, ESP_NEW)
    fzp_n = [k for k in src if k.startswith('part.')][0]
    bb_n = [k for k in src if k.startswith('svg.breadboard.')][0]
    ic_n = [k for k in src if k.startswith('svg.icon.')][0]
    b = ['<rect x="1.25" y="1.0" width="14.5" height="26.0" rx="0.6" fill="#1b4a8c" stroke="#0c2a52" stroke-width="0.25"/>',
         '<rect x="3.6" y="11.0" width="9.8" height="7.0" rx="0.4" fill="#b9bcc2" stroke="#7a7d85" stroke-width="0.2"/>',
         '<text x="8.5" y="14.2" font-family="Droid Sans" font-size="1.2" fill="#333333" text-anchor="middle">ESP8266</text>',
         '<polyline points="3.0,19.8 6.0,19.8 6.0,21.0 3.0,21.0 3.0,22.2 6.0,22.2 6.0,23.4 3.0,23.4 3.0,24.6 14.0,24.6" fill="none" stroke="#e8c15a" stroke-width="0.5"/>',
         '<text x="14.5" y="21.6" font-family="Droid Sans" font-size="0.9" fill="#cfd8e8" text-anchor="end">antenna</text>',
         '<text x="8.5" y="16.6" font-family="Droid Sans" font-size="1.3" fill="#ffffff" text-anchor="middle">ESP-01S</text>',
         '<rect x="3.42" y="1.27" width="10.16" height="5.08" fill="#161616"/>']
    for nm, c in ESP_ORDER_OUT + ESP_ORDER_IN:
        x, y = esp_pin_xy(nm)
        b.append('<rect id="connector%dpin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (c, f(x - 0.5), f(y - 0.5)))
    # pin names under the header: 1st row (module edge) yellow, 2nd row light blue
    b.append('<text x="1.45" y="7.8" font-family="Droid Sans" font-size="0.62" fill="#ffe680" text-anchor="start">1st</text>')
    b.append('<text x="1.45" y="9.2" font-family="Droid Sans" font-size="0.62" fill="#a8e0ff" text-anchor="start">2nd</text>')
    for k, (nm, _) in enumerate(ESP_ORDER_OUT):
        b.append('<text x="%s" y="7.8" font-family="Droid Sans" font-size="0.8" fill="#ffe680" text-anchor="middle">%s</text>' % (f(ESP_COL0 + PITCH * k + 0.5), nm))
    for k, (nm, _) in enumerate(ESP_ORDER_IN):
        b.append('<text x="%s" y="9.2" font-family="Droid Sans" font-size="0.8" fill="#a8e0ff" text-anchor="middle">%s</text>' % (f(ESP_COL0 + PITCH * k + 0.5), nm))
    bb = gf.SVG_HEAD + ('<svg xmlns="http://www.w3.org/2000/svg" version="1.2" width="%smm" height="%smm" viewBox="0 0 %s %s"><g id="breadboard">%s</g></svg>'
                         % (f(ESP_W), f(ESP_H), f(ESP_W), f(ESP_H), ''.join(b)))
    src[bb_n] = bb
    src[ic_n] = bb.replace('<g id="breadboard">', '<g id="icon">')
    sc_n = [k for k in src if k.startswith('svg.schematic.')][0]
    src[sc_n] = sch_box('ESP-01S', [(7, '3V3'), (5, 'EN'), (4, 'TXD'), (3, 'RXD'), (0, 'GND')], [(6, 'RST'), (2, 'GPIO0'), (1, 'GPIO2')], w=1500)
    fz = src[fzp_n]
    fz = fz.replace('<title>', '<title>ESP-01S standalone (jumper wires) -- ', 1) if '<title>' in fz else fz
    src[fzp_n] = fz
    return write_fzpz('ESP01S_standalone.fzpz', src)


UART_W, UART_H = 48.0, 66.0
UART_PIN_X = 45.0
# (connector index, label, y in mm): GND and RXD spacing = the two horizontal wire runs from J2
UART_PINS = [(0, 'GND', 5.0), (2, 'TXD', 7.13), (3, 'VCC', 9.26), (1, 'RXD', 11.4)]


def build_uart():
    def t(x, y, s, size=1.6, fill='#000000', anchor='start', bold=False):
        return ('<text x="%s" y="%s" font-family="Droid Sans" font-size="%s"%s fill="%s" text-anchor="%s">%s</text>'
                % (f(x), f(y), f(size), ' font-weight="bold"' if bold else '', fill, anchor, escape(s)))
    b = ['<rect x="8" y="0.5" width="39" height="18.5" rx="1" fill="#7a1f1f" stroke="#3d0d0d" stroke-width="0.3"/>',
         '<rect x="1" y="5" width="9" height="9" rx="0.5" fill="#b9bcc2" stroke="#55585f" stroke-width="0.3"/>',
         t(5.5, 10.2, 'USB', 2.0, '#222222', 'middle'),
         t(12, 5.2, 'USB-UART', 2.4, '#ffffff', bold=True), t(12, 8.4, 'bridge', 2.4, '#ffffff', bold=True),
         t(12, 14.6, 'logic level: 3.3 V', 2.0, '#ffe680', bold=True),
         t(12, 17.4, 'match the labels', 1.5, '#ffffff')]
    names = {'TXD': 'TXD (optional)', 'VCC': 'VCC: leave OPEN'}
    for i, nm, y in UART_PINS:
        b.append('<rect id="connector%dpin" x="%s" y="%s" width="1.0" height="1.0" fill="%s"/>'
                 % (i, f(UART_PIN_X - 0.5), f(y - 0.5), '#c62828' if nm == 'VCC' else '#d4af37'))
        b.append(t(UART_PIN_X - 1.4, y + 0.55, names.get(nm, nm), 1.5, '#ff9a9a' if nm == 'VCC' else '#ffffff', 'end'))
    # zoom of J2 columns 1-10 as seen from above, J9 side down
    b.append('<rect x="0.3" y="23" width="47.4" height="42.5" rx="1" fill="#ffffff" stroke="#555555" stroke-width="0.25"/>')
    b.append(t(2, 27, 'J2 male header, left end (top view)', 2.2, bold=True))
    b.append(t(2, 30.2, 'count columns from the pin-1 (triangle) end', 1.7))
    b.append('<rect x="2" y="35.5" width="44" height="9.2" rx="0.5" fill="#141414"/>')
    fill = {8: '#c62828', 10: '#303030', 13: '#8e2ec9', 14: '#9a9a9a'}
    sil = ['', '', 'PB5', 'PB4', 'PB3', 'PB2', '', 'VCC', 'PB0', 'GND', 'PA6', 'PA5', 'PA4', 'PA3', 'PA2', '', 'PA0', 'PE5', 'PE4', 'PE3']
    for n in range(1, 21):
        c, inner = (n - 1) // 2, n % 2 == 0
        x, y = 4.2 + 4.4 * c, 37.8 if inner else 42.4
        b.append('<rect x="%s" y="%s" width="3.4" height="3.4" fill="%s" stroke="#d4af37" stroke-width="0.3"/>'
                 % (f(x - 1.7), f(y - 1.7), fill.get(n, '#4a4a4a')))
        b.append(t(x, y + 0.6, str(n), 1.7, '#ffffff', 'middle', True))
        if sil[n - 1]:
            b.append(t(x, 34.6 if inner else 46.9, sil[n - 1], 1.45, '#000000', 'middle', n in (10, 13)))
    y = 50.5
    for s, col in (('13 = PA4 (TXD5) -> adapter RXD', '#6a1b9a'), ('10 = GND -> adapter GND', '#000000'),
                   ('14 = PA3 (RXD5): optional, adapter TXD', '#555555'), ('8 = VCC: do NOT connect', '#b71c1c')):
        b.append(t(2, y, s, 2.0, col, bold=True))
        y += 3.2
    b.append(t(2, y + 0.4, 'Female-female jumpers. 115200 baud, 8N1.', 1.8))
    bb = gf.svg_mm(UART_W, UART_H, ''.join(b), 'breadboard')
    pcb = gf.svg_mm(UART_W, 20.0, ''.join('<circle id="connector%dpin" cx="%s" cy="%s" r="0.85" fill="none" stroke="#f7bd13" stroke-width="0.5"/>'
                                          % (i, f(UART_PIN_X), f(y)) for i, _, y in UART_PINS), 'copper0')
    sc = sch_box('USB-UART 3.3 V', [(0, 'GND'), (2, 'TXD (opt)'), (3, 'VCC (open)'), (1, 'RXD')], w=1200)
    conns = ''.join('  <connector id="connector%d" name="%s" type="male">\n   <description>%s</description>\n   <views>\n'
                    '    <breadboardView><p layer="breadboard" svgId="connector%dpin"/></breadboardView>\n'
                    '    <schematicView><p layer="schematic" svgId="connector%dpin" terminalId="connector%dterminal"/></schematicView>\n'
                    '    <pcbView><p layer="copper0" svgId="connector%dpin"/></pcbView>\n   </views>\n  </connector>\n'
                    % (i, nm, nm, i, i, i, i) for i, nm, _ in sorted(UART_PINS))
    fz = ['<?xml version="1.0" encoding="UTF-8"?>', '<module fritzingVersion="0.9.3b" moduleId="%s">' % UART_MOD,
          ' <version>1</version>', ' <author>%s</author>' % gf.AUTHOR, ' <title>USB-UART bridge, 3.3 V (generic)</title>',
          ' <label>UART</label>', ' <date>2026-12-22</date>', ' <tags><tag>uart</tag></tags>',
          ' <properties><property name="family">usb-uart</property></properties>',
          ' <description>Generic 3.3 V USB-UART bridge (pin order differs between modules: match the labels).</description>', ' <views>']
    for tag, d, lay, suf in (('iconView', 'icon', 'icon', 'icon'), ('breadboardView', 'breadboard', 'breadboard', 'breadboard'),
                             ('schematicView', 'schematic', 'schematic', 'schematic'), ('pcbView', 'pcb', 'copper0', 'pcb')):
        fz.append('  <%s><layers image="%s/%s_%s.svg"><layer layerId="%s"/></layers></%s>' % (tag, d, UART_MOD, suf, lay, tag))
    fz += [' </views>', ' <connectors>', conns.rstrip(), ' </connectors>', '</module>']
    files = {'part.%s.fzp' % UART_MOD: '\n'.join(fz), 'svg.breadboard.%s_breadboard.svg' % UART_MOD: bb,
             'svg.schematic.%s_schematic.svg' % UART_MOD: sc, 'svg.pcb.%s_pcb.svg' % UART_MOD: pcb,
             'svg.icon.%s_icon.svg' % UART_MOD: bb.replace('<g id="breadboard">', '<g id="icon">')}
    return write_fzpz('USB_UART_bridge.fzpz', files)


BME_W, BME_H = 22.0, 24.0
BME_PIN_X = 19.0
# header turned to the right edge; bottom to top = VCC GND SCL SDA SDO CS (connector 0..5)
BME_PINS = [(i, nm, 18.7 - PITCH * i) for i, nm in enumerate(('VCC', 'GND', 'SCL', 'SDA', 'SDO', 'CS'))]


def build_bme():
    def t(x, y, s, size, fill='#ffffff', anchor='start', bold=False):
        return ('<text x="%s" y="%s" font-family="Droid Sans" font-size="%s"%s fill="%s" text-anchor="%s">%s</text>'
                % (f(x), f(y), f(size), ' font-weight="bold"' if bold else '', fill, anchor, escape(s)))
    b = ['<rect x="1" y="2.5" width="20" height="19.5" rx="0.8" fill="#5b2a86" stroke="#2f1248" stroke-width="0.3"/>',
         '<rect x="17.73" y="%s" width="2.54" height="15.24" fill="#161616"/>' % f(18.7 - PITCH * 5 - 1.27),
         '<rect x="4.5" y="10.4" width="4" height="4" rx="0.3" fill="#c9ccd2" stroke="#7a7d85" stroke-width="0.2"/>',
         '<circle cx="5.6" cy="11.5" r="0.4" fill="#333333"/>',
         t(2.2, 6.4, 'BME680', 2.2, bold=True), t(2.2, 8.6, 'CJMCU-680', 1.5),
         t(2.2, 18.0, 'I2C', 1.8, '#ffe680', bold=True), t(2.2, 20.4, '3.3 V', 1.8, '#ffe680', bold=True)]
    for i, nm, y in BME_PINS:
        used = i < 4
        b.append('<rect id="connector%dpin" x="%s" y="%s" width="1.0" height="1.0" fill="%s"/>'
                 % (i, f(BME_PIN_X - 0.5), f(y - 0.5), '#d4af37' if used else '#8a8a8a'))
        b.append(t(BME_PIN_X - 1.7, y + 0.55, nm, 1.5, '#ffffff' if used else '#b9a6cc', 'end'))
    bb = gf.svg_mm(BME_W, BME_H, ''.join(b), 'breadboard')
    pcb = gf.svg_mm(BME_W, BME_H, ''.join('<circle id="connector%dpin" cx="%s" cy="%s" r="0.85" fill="none" stroke="#f7bd13" stroke-width="0.5"/>'
                                          % (i, f(BME_PIN_X), f(y)) for i, _, y in BME_PINS), 'copper0')
    sc = sch_box('BME680 (CJMCU-680)', [(0, 'VCC'), (3, 'SDA'), (2, 'SCL'), (1, 'GND')], [(4, 'SDO'), (5, 'CS')], w=1500)
    conns = ''.join('  <connector id="connector%d" name="%s" type="male">\n   <description>%s</description>\n   <views>\n'
                    '    <breadboardView><p layer="breadboard" svgId="connector%dpin"/></breadboardView>\n'
                    '    <schematicView><p layer="schematic" svgId="connector%dpin" terminalId="connector%dterminal"/></schematicView>\n'
                    '    <pcbView><p layer="copper0" svgId="connector%dpin"/></pcbView>\n   </views>\n  </connector>\n'
                    % (i, nm, nm, i, i, i, i) for i, nm, _ in BME_PINS)
    fz = ['<?xml version="1.0" encoding="UTF-8"?>', '<module fritzingVersion="0.9.3b" moduleId="%s">' % BME_MOD,
          ' <version>1</version>', ' <author>%s</author>' % gf.AUTHOR, ' <title>BME680 breakout (CJMCU-680)</title>',
          ' <label>BME</label>', ' <date>2026-12-24</date>', ' <tags><tag>bme680</tag><tag>i2c</tag></tags>',
          ' <properties><property name="family">bme680</property></properties>',
          ' <description>CJMCU-680 (BME680) breakout, I2C 0x76/0x77, 3.3 V. Approximate drawing, not a PCB footprint: match the pin labels.</description>', ' <views>']
    for tag, d, lay, suf in (('iconView', 'icon', 'icon', 'icon'), ('breadboardView', 'breadboard', 'breadboard', 'breadboard'),
                             ('schematicView', 'schematic', 'schematic', 'schematic'), ('pcbView', 'pcb', 'copper0', 'pcb')):
        fz.append('  <%s><layers image="%s/%s_%s.svg"><layer layerId="%s"/></layers></%s>' % (tag, d, BME_MOD, suf, lay, tag))
    fz += [' </views>', ' <connectors>', conns.rstrip(), ' </connectors>', '</module>']
    files = {'part.%s.fzp' % BME_MOD: '\n'.join(fz), 'svg.breadboard.%s_breadboard.svg' % BME_MOD: bb,
             'svg.schematic.%s_schematic.svg' % BME_MOD: sc, 'svg.pcb.%s_pcb.svg' % BME_MOD: pcb,
             'svg.icon.%s_icon.svg' % BME_MOD: bb.replace('<g id="breadboard">', '<g id="icon">')}
    return write_fzpz('CJMCU_680.fzpz', files)


NOTE_W, NOTE_H = 100.0, 96.0
WIRES_LEGEND = [
    ('#cc1414', 'ESP-01S 3V3  ->  J9-4 "3.3V"'),
    ('#303030', 'ESP-01S GND  ->  J9-6 "GND"'),
    ('#ef6100', 'ESP-01S EN  ->  J12-5 "D4" (P21, driven high; low = hard reset)'),
    ('#1f9d4d', 'ESP-01S TX  ->  J12-1 "D0/RX" (PD1 RXD6)'),
    ('#2a6fdb', 'ESP-01S RX  <-  J12-2 "D1/TX" (PD0 TXD6)'),
    ('#cc1414', 'BME680 VCC  ->  J9-2 "IOREF" (3.3 V)'),
    ('#303030', 'BME680 GND  ->  J10-7 "GND"'),
    ('#00a3a3', 'BME680 SDA  ->  J10-9 "SDA" (P17)'),
    ('#e6c200', 'BME680 SCL  ->  J10-10 "SCL" (P16)'),
    ('#8e2ec9', 'USB-UART RXD  <-  J2-13 "PA4" (TXD5): console log'),
    ('#303030', 'USB-UART GND  ->  J2-10 "GND"'),
]
NOTES = [
    'Pins: FPB-RX140 v1 User\'s Manual R20UT5376EG0100, Table 8; J2: Fig. 24.',
    'Jumper J7 on pins 1-2 (Board_VCC = 3.3 V).',
    'Never connect 5 V to the ESP-01S or the BME680; J9-3 (RESET), J9-5 (5V) stay empty.',
    'BME680 SDO, CS: not connected. Sensor not found: CS to 3.3 V, power cycle.',
    'USB-UART: 3.3 V logic; its VCC pin stays unconnected.',
    'ESP-01S RST, IO0, IO2: not connected.',
    'Firmware: ESP on SCI6, log on SCI5 (115200), BME680 on P17/P16 (software I2C).',
    'BME680 tested with study_room_node 2.0.2: address 0x77.',
    'Arduino headers at their real positions (UM Figure 17).',
    'Power the board off while wiring.',
]


def build_notes():
    b = ['<rect x="0.3" y="0.3" width="%s" height="%s" rx="1" fill="#ffffff" fill-opacity="0.9" stroke="#555555" stroke-width="0.25"/>' % (f(NOTE_W - 0.6), f(NOTE_H - 0.6)),
         '<text x="3" y="6" font-family="Droid Sans" font-size="3.0" font-weight="bold" fill="#000000" text-anchor="start">Study room node: FPB-RX140 + ESP-01S + BME680, Dupont wires</text>']
    y = 12.0
    for col, s in WIRES_LEGEND:
        b.append('<rect x="3" y="%s" width="7" height="1.6" rx="0.4" fill="%s" stroke="#000000" stroke-width="0.12"/>' % (f(y - 1.6), col))
        b.append('<text x="12" y="%s" font-family="Droid Sans" font-size="2.4" fill="#000000" text-anchor="start">%s</text>' % (f(y), escape(s)))
        y += 4.0
    y += 1.5
    for s in NOTES:
        b.append('<text x="3" y="%s" font-family="Droid Sans" font-size="2.3" fill="#7a1010" text-anchor="start">%s</text>' % (f(y), escape(s)))
        y += 3.6
    bb = gf.svg_mm(NOTE_W, NOTE_H, ''.join(b), 'breadboard')
    fz = ['<?xml version="1.0" encoding="UTF-8"?>', '<module fritzingVersion="0.9.3b" moduleId="%s">' % NOTE_MOD,
          ' <version>1</version>', ' <author>%s</author>' % gf.AUTHOR, ' <title>Wiring notes (legend, breadboard view only)</title>',
          ' <label>NOTES</label>', ' <date>2026-12-20</date>', ' <tags><tag>label</tag></tags>',
          ' <properties><property name="family">label</property></properties>',
          ' <description>Text box with the wire colour legend and notes of the jumper-wire diagram; no connectors.</description>', ' <views>',
          '  <iconView><layers image="icon/%s_icon.svg"><layer layerId="icon"/></layers></iconView>' % NOTE_MOD,
          '  <breadboardView><layers image="breadboard/%s_breadboard.svg"><layer layerId="breadboard"/></layers></breadboardView>' % NOTE_MOD,
          ' </views>', ' <connectors>', ' </connectors>', '</module>']
    files = {'part.%s.fzp' % NOTE_MOD: '\n'.join(fz), 'svg.breadboard.%s_breadboard.svg' % NOTE_MOD: bb,
             'svg.icon.%s_icon.svg' % NOTE_MOD: bb.replace('<g id="breadboard">', '<g id="icon">')}
    return write_fzpz('Wiring_notes.fzpz', files)


# =============================================================================================
# layout
# =============================================================================================
def main():
    FPB = Part(build_fpb(), 'FPB1')
    U1 = Part(build_esp(), 'U1')
    SB1 = Part(build_notes(), 'SB1')        # breadboard-only branch of write_fz; renamed to NOTES1 below
    UART = Part(build_uart(), 'UART1')
    BME = Part(build_bme(), 'BME1')
    parts = [SB1, FPB, U1, UART, BME]
    gf.PART_LINKS.clear()
    gf.BOARD_W, gf.BOARD_H, gf.BOARD_X0, gf.BOARD_Y0 = 100.0, 100.0, 5.0, 5.0
    E = {nm: U1.cid(nm) for nm in ('3V3', 'GND', 'RXD', 'TXD', 'RST', 'EN', 'GPIO0', 'GPIO2')}
    NETS = {
        '3V3': [(FPB, CID_J9_3V3), (U1, E['3V3'])],
        'GND': [(FPB, CID_J9_GND), (U1, E['GND'])],
        'ESP_EN': [(FPB, CID_J12_EN), (U1, E['EN'])],
        'ESP_TX': [(U1, E['TXD']), (FPB, CID_J12_RX)],
        'ESP_RX': [(FPB, CID_J12_TX), (U1, E['RXD'])],
        'BME_3V3': [(FPB, CID_J9_IOREF), (BME, 'connector0')],
        'BME_GND': [(FPB, CID_J10_GND), (BME, 'connector1')],
        'I2C_SCL': [(FPB, CID_J10_SCL), (BME, 'connector2')],
        'I2C_SDA': [(FPB, CID_J10_SDA), (BME, 'connector3')],
        'LOG_TX': [(FPB, CID_J2_TXD), (UART, 'connector1')],
        'LOG_GND': [(FPB, CID_J2_GND), (UART, 'connector0')],
    }

    # ---------------- breadboard (FPB frame mm -> scene px) ----------------
    OX, OY = 55.0 * PXMM, 18.0 * PXMM
    FPB.pos['breadboardView'] = (OX, OY)
    B = lambda x, y: (OX + x * PXMM, OY + y * PXMM)
    M = lambda part, cid: ((part.scene('breadboardView', cid)[0] - OX) / PXMM, (part.scene('breadboardView', cid)[1] - OY) / PXMM)  # connector in FPB mm
    U1.place_by('breadboardView', E['3V3'], B(46.0, 72.0))
    SB1.pos['breadboardView'] = B(109.0, -10.0)

    UART.place_by('breadboardView', 'connector1', B(-9.0, 47.9))
    BME.place_by('breadboardView', 'connector0', B(-15.0, 22.0))
    RED, BLK, ORG, GRN, BLU, PUR = '#cc1414', '#303030', '#ef6100', '#1f9d4d', '#2a6fdb', '#8e2ec9'
    TEA, YEL = '#00a3a3', '#e6c200'
    bb_wires = []

    def bbw(a, b, color, label, via):
        (pa, ca), (pb, cb) = a, b
        pts = [pa.scene('breadboardView', ca)] + [B(*v) for v in via] + [pb.scene('breadboardView', cb)]
        # manhattan check: every segment horizontal or vertical
        for p, q in zip(pts, pts[1:]):
            assert abs(p[0] - q[0]) < 0.01 or abs(p[1] - q[1]) < 0.01, (label, p, q)
        bb_wires.append({'pts': pts, 'start': a, 'end': b, 'color': color, 'label': label})

    j93, j96 = M(FPB, CID_J9_3V3), M(FPB, CID_J9_GND)
    jrx, jtx, jen = M(FPB, CID_J12_RX), M(FPB, CID_J12_TX), M(FPB, CID_J12_EN)
    e = {nm: M(U1, E[nm]) for nm in E}
    # J9 wires run below the board; J12 wires go up, around the right board edge (nested, no crossing above) and back below.
    # RXD is entered from the left side of the module, GND from the right side.
    bbw((FPB, CID_J9_3V3), (U1, E['3V3']), RED, 'J9-4 3V3 -> ESP 3V3',
        [(j93[0], 59.0), (e['3V3'][0], 59.0)])
    bbw((FPB, CID_J9_GND), (U1, E['GND']), BLK, 'J9-6 GND -> ESP GND',
        [(j96[0], 57.0), (62.0, 57.0), (62.0, e['GND'][1])])
    bbw((FPB, CID_J12_EN), (U1, E['EN']), ORG, 'J12-5 D4 -> ESP EN',
        [(jen[0], -8.0), (104.0, -8.0), (104.0, 63.0), (e['EN'][0], 63.0)])
    bbw((U1, E['TXD']), (FPB, CID_J12_RX), GRN, 'ESP TXD -> J12-1 D0/RX',
        [(e['TXD'][0], 65.0), (98.0, 65.0), (98.0, -2.0), (jrx[0], -2.0)])
    bbw((FPB, CID_J12_TX), (U1, E['RXD']), BLU, 'J12-2 D1/TX -> ESP RXD',
        [(jtx[0], -5.0), (101.0, -5.0), (101.0, 61.0), (40.0, 61.0), (40.0, e['RXD'][1])])

    jlt, jlg = M(FPB, CID_J2_TXD), M(FPB, CID_J2_GND)
    bbw((FPB, CID_J2_TXD), (UART, 'connector1'), PUR, 'J2-13 PA4 TXD5 -> USB-UART RXD', [(jlt[0], 47.9)])
    bbw((FPB, CID_J2_GND), (UART, 'connector0'), BLK, 'J2-10 GND -> USB-UART GND', [(jlg[0], 41.5)])

    # BME680 at the top left: J10 wires over the top edge, VCC from J9-2 below the board and up along its left edge
    jio, jg, jda, jcl = (M(FPB, c) for c in (CID_J9_IOREF, CID_J10_GND, CID_J10_SDA, CID_J10_SCL))
    b_ = {nm: M(BME, 'connector%d' % i) for i, nm, _ in BME_PINS}
    bbw((FPB, CID_J9_IOREF), (BME, 'connector0'), RED, 'J9-2 IOREF 3V3 -> BME680 VCC',
        [(jio[0], 58.0), (-4.0, 58.0), (-4.0, b_['VCC'][1])])
    bbw((FPB, CID_J10_GND), (BME, 'connector1'), BLK, 'J10-7 GND -> BME680 GND', [(jg[0], -8.0), (-4.0, -8.0), (-4.0, b_['GND'][1])])
    bbw((FPB, CID_J10_SCL), (BME, 'connector2'), YEL, 'J10-10 SCL -> BME680 SCL', [(jcl[0], -2.0), (-7.0, -2.0), (-7.0, b_['SCL'][1])])
    bbw((FPB, CID_J10_SDA), (BME, 'connector3'), TEA, 'J10-9 SDA -> BME680 SDA', [(jda[0], -5.0), (-10.0, -5.0), (-10.0, b_['SDA'][1])])

    # ---------------- PCB view: parts placed, no traces ----------------
    FPB.pos['pcbView'] = gf.mm(10.0, 10.0)
    U1.pos['pcbView'] = gf.mm(30.0, 75.0)
    UART.pos['pcbView'] = gf.mm(55.0, 75.0)
    BME.pos['pcbView'] = gf.mm(110.0, 75.0)

    # ---------------- schematic ----------------
    FPB.pos['schematicView'] = inch(1.0, 0.3)
    U1.pos['schematicView'] = inch(4.5, 0.3)          # same top row as the FPB symbol: straight, parallel nets
    UART.pos['schematicView'] = inch(4.5, 1.7)
    BME.pos['schematicView'] = inch(4.5, 4.8)
    G = lambda pt: (int(round(pt[0] / 9.0)), int(round(pt[1] / 9.0)))
    blocked, escape_of = set(), {}
    for p in [q for q in parts if q is not SB1]:
        s = p.svgs['schematicView']
        x0, y0 = G(p.pos['schematicView'])
        x1, y1 = G((p.pos['schematicView'][0] + s.w_in * 90, p.pos['schematicView'][1] + s.h_in * 90))
        for gx_ in range(x0, x1 + 1):
            for gy_ in range(y0, y1 + 1):
                blocked.add((gx_, gy_))
        for cid in p.conn:
            gx_, gy_ = G(p.scene('schematicView', cid))
            escape_of[(p.title, cid)] = 'W' if gx_ <= x0 else 'E' if gx_ >= x1 else 'N' if gy_ <= y0 else 'S'
    router = SchRouter((-10, -6, 230, 110), blocked)
    term_nodes = {}
    for net, members in NETS.items():
        for p, cid in members:
            term_nodes[(p.title, cid)] = G(p.scene('schematicView', cid))
    sch_segments, trees = {}, {}
    for net in ('3V3', 'ESP_EN', 'ESP_TX', 'ESP_RX', 'GND', 'LOG_TX', 'LOG_GND', 'BME_3V3', 'I2C_SDA', 'I2C_SCL', 'BME_GND'):
        members = NETS[net]
        tree = {term_nodes[(members[0][0].title, members[0][1])]}
        for p, cid in members[1:]:
            t0 = term_nodes[(p.title, cid)]
            path = router.route(net, [t0], tree, escape_of[(p.title, cid)])
            if path is None:
                raise SystemExit('schematic: cannot route %s to %s.%s' % (net, p.title, cid))
            router.commit(net, path)
            tree |= set(path)
        sch_segments[net] = tree_to_chains(router.edges[net])
    sch_wires, term_at = [], {}
    for (title, cid), node in term_nodes.items():
        term_at.setdefault(node, []).append((title, cid))
    by_title = {p.title: p for p in parts}
    for net, segs in sch_segments.items():
        for a, b in segs:
            sch_wires.append({'pts': [inch(a[0] / 10, a[1] / 10), inch(b[0] / 10, b[1] / 10)], 'net': net,
                              'start': [(by_title[t_], c) for t_, c in term_at.get(a, []) if (by_title[t_], c) in NETS[net]],
                              'end': [(by_title[t_], c) for t_, c in term_at.get(b, []) if (by_title[t_], c) in NETS[net]]})

    def check_end(view, pt, ref):
        pp = ref[0].scene(view, ref[1])
        if abs(pp[0] - pt[0]) > 0.01 or abs(pp[1] - pt[1]) > 0.01:
            raise SystemExit('%s: wire end %s does not match %s.%s at %s' % (view, pt, ref[0].title, ref[1], pp))
    for w in bb_wires:
        check_end('breadboardView', w['pts'][0], w['start'])
        check_end('breadboardView', w['pts'][-1], w['end'])
    for w in sch_wires:
        for rf in w['start']:
            check_end('schematicView', w['pts'][0], rf)
        for rf in w['end']:
            check_end('schematicView', w['pts'][-1], rf)

    fz = write_fz(parts, [], bb_wires, [], sch_wires)
    fz = fz.replace('<title>SB1</title>', '<title>NOTES1</title>')
    with zipfile.ZipFile(FZZ, 'w', zipfile.ZIP_DEFLATED) as z:
        def put(name, data):
            zi = zipfile.ZipInfo(name, (2026, 12, 20, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data)
        put(SKETCH + '.fz', fz)
        for p in parts:
            for k in sorted(p.files):
                put(k, p.files[k])
    print('wrote', FZZ)
    n = count_crossings([w['pts'] for w in bb_wires])
    print('breadboard wire crossings:', n)


def count_crossings(polys):
    segs = []
    for i, pts in enumerate(polys):
        for p, q in zip(pts, pts[1:]):
            segs.append((i, p, q))
    n = 0
    for a in range(len(segs)):
        for b in range(a + 1, len(segs)):
            ia, p1, p2 = segs[a]
            ib, p3, p4 = segs[b]
            if ia == ib:
                continue
            h1, h2 = abs(p1[1] - p2[1]) < 0.01, abs(p3[1] - p4[1]) < 0.01
            if h1 == h2:
                continue
            (hs, vs) = ((p1, p2), (p3, p4)) if h1 else ((p3, p4), (p1, p2))
            if min(hs[0][0], hs[1][0]) < vs[0][0] < max(hs[0][0], hs[1][0]) and min(vs[0][1], vs[1][1]) < hs[0][1] < max(vs[0][1], vs[1][1]):
                n += 1
    return n


if __name__ == '__main__':
    main()
