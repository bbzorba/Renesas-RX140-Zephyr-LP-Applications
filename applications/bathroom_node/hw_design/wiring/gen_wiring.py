#!/usr/bin/env python3
"""Generate FPB_RX140_bathroom_wiring.fzz: JUMPER-WIRE diagram of the bathroom node (Fritzing 0.9.3b).

Three boards and Dupont wires only: FPB-RX140 + ESP-01S + Adafruit TSL2591. No stripboard, no capacitor, no resistor, no MQ-2.
Reuses the generator helpers (Part, SchRouter, write_fz, sch_box) of ../tools/gen_fritzing.py and the parts of ../parts/
(FPB_RX140, Adafruit_TSL2591, ESP01S_module); does NOT modify the stripboard design. New part copies go to ./parts/:
  * FPB_RX140_wiring.fzpz  : FPB part + the Arduino power header J9 pins 4 (3.3 V) and 6 (GND) as connectors, J1/J2 labels, full schematic symbol
  * ESP01S_standalone.fzpz : ESP-01S module drawn standalone (2x4 male header) instead of the socket-footprint drawing
  * Wiring_notes.fzpz      : breadboard-only text part (legend + notes)
Deterministic: re-run any time.   python3 gen_wiring.py
"""
import os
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
SKETCH = 'FPB_RX140_bathroom_wiring'
FZZ = os.path.join(HERE, SKETCH + '.fzz')

# ---- pin assignment (INFERRED, same as the stripboard design; keep in sync with ../tools/gen_fritzing.py)
J2_VCC, J2_GND, J2_PD2, J2_PD1, J2_PD0 = gf.J2_VCC, gf.J2_GND, gf.J2_PD2, gf.J2_PD1, gf.J2_PD0   # 8, 10, 24, 25, 26
J1_SDA, J1_SCL = gf.J1_SDA, gf.J1_SCL                                                              # 23, 24
J9_3V3, J9_GND = 4, 6                                                                               # Arduino power header J9 pins (pin 1 = NC)
CID_J9_3V3, CID_J9_GND = 'connector81', 'connector82'

FPB_OLD = 'FPB_RX140_v1_Renesas_9c1e4b7a2d5f4e60a3b8c6d0e2f41a74_1'
FPB_NEW = 'FPB_RX140_wiring_v1_Renesas_5d2a7c13e8b94f06a1c3d7e90b4f2a68_1'
ESP_OLD = 'ESP01S_module_ESP8266_7d3f2a68b1c94e05a8b60012_1'
ESP_NEW = 'ESP01S_standalone_ESP8266_2b7e9d41c6a84f03b5d10021_1'
NOTE_MOD = 'Wiring_notes_bathroom_8e4c1a77d2f946b0a3c50031_1'

# J9 header drawing (FPB frame, mm): pins sit under J2 columns 3..10 so that wire lanes between J2 columns stay clear of them
J9_X0 = gf.HX0 + 2 * PITCH + 0.5 + PITCH          # centre of J9 pin 1 (= J2 column 4 centre)
J9_Y = 51.63
J9_NAMES = ['NC', 'IOR', 'RST', '3V3', '5V', 'GND', 'GND', 'VIN']


def j9_x(n):
    return J9_X0 + PITCH * (n - 1)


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
    # J9 (Arduino power header): redraw the black box as a female socket row with the 8 pin holes; pins 4 and 6 are connectors
    old_j9 = ('<rect x="28.5" y="50.36" width="19" height="2.54" fill="#101010"/><text x="38" y="55.53" font-family="Droid Sans" font-size="1.1" '
              'fill="#ffd0d0" text-anchor="middle">J9 (Arduino, NOT used)</text>')
    assert old_j9 in bb
    x0, x7 = j9_x(1), j9_x(8)
    j9 = ['<rect x="%s" y="50.36" width="%s" height="2.54" fill="#101010"/>' % (f(x0 - 1.27), f(x7 - x0 + 2.54))]
    for n in range(1, 9):
        x = j9_x(n)
        if n in (J9_3V3, J9_GND):
            cid = CID_J9_3V3 if n == J9_3V3 else CID_J9_GND
            j9.append('<rect id="%spin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (cid, f(x - 0.5), f(J9_Y - 0.5)))
        else:
            j9.append('<rect x="%s" y="%s" width="1.0" height="1.0" fill="#4a4a4a"/>' % (f(x - 0.5), f(J9_Y - 0.5)))
        j9.append('<text x="%s" y="49.9" font-family="Droid Sans" font-size="0.75" fill="#%s" text-anchor="middle">%s</text>'
                  % (f(x), 'ffe680' if n in (J9_3V3, J9_GND) else 'cfd8e8', J9_NAMES[n - 1]))
        j9.append('<text x="%s" y="49.0" font-family="Droid Sans" font-size="0.7" fill="#ffffff" text-anchor="middle">%d</text>' % (f(x), n))
    j9.append('<text x="%s" y="52.5" font-family="Droid Sans" font-size="1.3" fill="#ffd0d0" text-anchor="end">J9</text>' % f(x0 - 1.6))
    bb = bb.replace(old_j9, ''.join(j9))
    # J1 label: move out of the way of the two I2C wires, add the P17 / P16 call-outs
    old_j1 = ('<text x="47.05" y="6.25" font-family="Droid Sans" font-size="1.3" fill="#ffffff" text-anchor="middle">J1 (2x20 male, unused)</text>')
    assert old_j1 in bb
    x23 = gf.j1_xy(J1_SDA)[0] + 0.5
    bb = bb.replace(old_j1, '<text x="%s" y="14.6" font-family="Droid Sans" font-size="1.1" fill="#ffe680" text-anchor="middle">J1 pin %d = P17 SDA (outer row), pin %d = P16 SCL (inner row)</text>'
                    '<text x="%s" y="16.2" font-family="Droid Sans" font-size="1.3" fill="#ffffff" text-anchor="middle">J1 (2x20 male)</text>'
                    % (f(x23), J1_SDA, J1_SCL, f(x23)))
    old_p41 = '<text x="63.56" y="48.85" font-family="Droid Sans" font-size="0.9" fill="#ffe680" text-anchor="middle">P41</text>'
    assert old_p41 in bb
    bb = bb.replace(old_p41, '')
    old_j2 = '<text x="47.05" y="49.75" font-family="Droid Sans" font-size="1.3" fill="#ffffff" text-anchor="middle">J2 (2x20 male)</text>'
    assert old_j2 in bb
    bb = bb.replace(old_j2, old_j2.replace('y="49.75"', 'y="40.9"'))
    src[bb_n] = bb
    src[ic_n] = bb.replace('<g id="breadboard">', '<g id="icon">')
    # schematic: full symbol, J1 + J9 on the left, J2 on the right (terminals on the symbol edge so that wires can be routed)
    left = [(i, 'J1-%d%s' % (i + 1, {J1_SDA - 1: ' P17 SDA', J1_SCL - 1: ' P16 SCL'}.get(i, ''))) for i in range(40)]
    left += [(81, 'J9-4 3V3'), (82, 'J9-6 GND')]
    names2 = {J2_VCC: ' VCC 3V3', J2_GND: ' GND', J2_PD2: ' PD2 RST', J2_PD1: ' PD1 RXD6', J2_PD0: ' PD0 TXD6'}
    right = [(40 + i, 'J2-%d%s' % (i + 1, names2.get(i + 1, ''))) for i in range(40)] + [(80, 'J7-3 5V (unused)')]
    src[sc_n] = sch_box('FPB-RX140 (J1, J9 left / J2 right)', left, right, w=1500, label_size=40)
    # fzp: title, description, two new connectors
    fz = src[fzp_n]
    fz = fz.replace('<title>Renesas FPB-RX140 v1 (J1 / J2 breakout headers)</title>', '<title>Renesas FPB-RX140 v1 (J1 / J2 breakout headers + Arduino J9 pins 4, 6)</title>')
    fz = fz.replace('<description>Renesas FPB-RX140 v1 (95 x 55 mm).',
                    '<description>Wiring-diagram copy of the FPB-RX140 part: adds connector81 = Arduino J9-4 (3.3 V) and connector82 = J9-6 (GND), female power header, '
                    'pin 1 = NC at the left (INFERRED order NC IOREF RESET 3V3 5V GND GND VIN). Renesas FPB-RX140 v1 (95 x 55 mm).')
    add = ''
    for cid, nm, d in ((CID_J9_3V3, 'J9-4', 'Arduino power header J9 pin 4 = 3.3 V (female)'), (CID_J9_GND, 'J9-6', 'Arduino power header J9 pin 6 = GND (female)')):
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
    fz = src[fzp_n]
    fz = fz.replace('<title>', '<title>ESP-01S standalone (jumper wires) -- ', 1) if '<title>' in fz else fz
    src[fzp_n] = fz
    return write_fzpz('ESP01S_standalone.fzpz', src)


NOTE_W, NOTE_H = 150.0, 33.0
WIRES_LEGEND = [
    ('#cc1414', '3V3: FPB J2 pin 8 (VCC) -> ESP-01S 3V3 (female-female)'),
    ('#303030', 'GND: FPB J2 pin 10 (GND) -> ESP-01S GND (female-female)'),
    ('#ef6100', 'UART: FPB J2 pin 26 (PD0 TXD6) -> ESP-01S RXD'),
    ('#2a6fdb', 'UART: ESP-01S TXD -> FPB J2 pin 25 (PD1 RXD6)'),
    ('#9a9a9a', 'Reset (optional): FPB J2 pin 24 (PD2) -> ESP-01S RST'),
    ('#ffe24d', 'I2C SDA: FPB J1 pin %d (P17) -> TSL2591 SDA' % J1_SDA),
    ('#47cc79', 'I2C SCL: FPB J1 pin %d (P16) -> TSL2591 SCL' % J1_SCL),
    ('#cc1414', 'TSL2591 VIN -> Arduino J9-4 (3.3 V), male-to-female wire'),
    ('#303030', 'TSL2591 GND -> Arduino J9-6 (GND), male-to-female wire'),
]
J9_NOTE = 'J9 = Arduino power header (female): pin 1 NC at the left, pin 4 = 3V3, pin 6 = GND (order inferred, check the silkscreen).'


def build_notes():
    b = ['<rect x="0.3" y="0.3" width="%s" height="%s" rx="1" fill="#ffffff" fill-opacity="0.9" stroke="#555555" stroke-width="0.25"/>' % (f(NOTE_W - 0.6), f(NOTE_H - 0.6)),
         '<text x="2" y="3.6" font-family="Droid Sans" font-size="2.2" font-weight="bold" fill="#000000" text-anchor="start">Bathroom node: FPB-RX140 + ESP-01S + TSL2591, Dupont jumper wires only</text>']
    y = 7.0
    for col, s in WIRES_LEGEND:
        b.append('<rect x="2" y="%s" width="7" height="1.3" rx="0.4" fill="%s" stroke="#000000" stroke-width="0.12"/>' % (f(y - 1.1), col))
        b.append('<text x="11" y="%s" font-family="Droid Sans" font-size="1.55" fill="#000000" text-anchor="start">%s</text>' % (f(y), escape(s)))
        y += 2.5
    y = 7.0
    for s in ('J1 P16/P17 pins inferred: check P17 beeps to Arduino J10-9 (SDA), P16 to J10-10 (SCL)',
              'No capacitor needed for the test; if the ESP-01S keeps resetting, add 100-470 uF across its 3V3/GND',
              'ESP-01S EN, GPIO0, GPIO2: not connected (on-board pull-ups). TSL2591 3Vo, INT: not connected.',
              'J2 pins 8/10/24/25/26 and J9 pin order are inferred: verify by continuity before powering.',
              J9_NOTE,
              'Power the board off while wiring. 3.3 V only (never 5 V on the ESP-01S or the TSL2591 pins).'):
        b.append('<text x="86" y="%s" font-family="Droid Sans" font-size="1.45" fill="#7a1010" text-anchor="start">%s</text>' % (f(y), escape(s)))
        y += 3.4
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


def build_tsl():
    return read_fzpz('Adafruit_TSL2591.fzpz')


# =============================================================================================
# layout
# =============================================================================================
def main():
    FPB = Part(build_fpb(), 'FPB1')
    U1 = Part(build_esp(), 'U1')
    TSL1 = Part(build_tsl(), 'TSL1')
    SB1 = Part(build_notes(), 'SB1')        # breadboard-only branch of write_fz; renamed to NOTES1 below
    parts = [SB1, FPB, U1, TSL1]
    gf.PART_LINKS.clear()
    gf.BOARD_W, gf.BOARD_H, gf.BOARD_X0, gf.BOARD_Y0 = 100.0, 100.0, 5.0, 5.0
    JC = lambda n: 'connector%d' % (n - 1)                     # J1 pin n
    J2C = lambda n: 'connector%d' % (40 + n - 1)               # J2 pin n
    E = {nm: U1.cid(nm) for nm in ('3V3', 'GND', 'RXD', 'TXD', 'RST', 'EN', 'GPIO0', 'GPIO2')}
    T = {nm: TSL1.cid(nm) for nm in ('VIN', '3Vo', 'GND', 'SCL', 'SDA', 'INT')}
    NETS = {
        '3V3': [(FPB, J2C(J2_VCC)), (U1, E['3V3'])],
        'GND': [(FPB, J2C(J2_GND)), (U1, E['GND'])],
        'ESP_TX': [(U1, E['TXD']), (FPB, J2C(J2_PD1))],
        'ESP_RX': [(FPB, J2C(J2_PD0)), (U1, E['RXD'])],
        'ESP_RST': [(FPB, J2C(J2_PD2)), (U1, E['RST'])],
        'I2C_SDA': [(FPB, JC(J1_SDA)), (TSL1, T['SDA'])],
        'I2C_SCL': [(FPB, JC(J1_SCL)), (TSL1, T['SCL'])],
        'TSL_VIN': [(FPB, CID_J9_3V3), (TSL1, T['VIN'])],
        'TSL_GND': [(FPB, CID_J9_GND), (TSL1, T['GND'])],
    }

    # ---------------- breadboard (FPB frame mm -> scene px) ----------------
    OX, OY = 55.0 * PXMM, 18.0 * PXMM
    FPB.pos['breadboardView'] = (OX, OY)
    B = lambda x, y: (OX + x * PXMM, OY + y * PXMM)
    M = lambda part, cid: ((part.scene('breadboardView', cid)[0] - OX) / PXMM, (part.scene('breadboardView', cid)[1] - OY) / PXMM)  # connector in FPB mm
    TSL1.place_by('breadboardView', T['VIN'], B(-38.7, 35.2))
    U1.place_by('breadboardView', E['3V3'], B(30.0, 70.0))
    SB1.pos['breadboardView'] = B(52.0, 62.0)

    RED, BLK, YEL, GRN, ORG, BLU, GRY = '#cc1414', '#303030', '#ffe24d', '#47cc79', '#ef6100', '#2a6fdb', '#9a9a9a'
    bb_wires = []

    def bbw(a, b, color, label, via):
        (pa, ca), (pb, cb) = a, b
        pts = [pa.scene('breadboardView', ca)] + [B(*v) for v in via] + [pb.scene('breadboardView', cb)]
        # manhattan check: every segment horizontal or vertical
        for p, q in zip(pts, pts[1:]):
            assert abs(p[0] - q[0]) < 0.01 or abs(p[1] - q[1]) < 0.01, (label, p, q)
        bb_wires.append({'pts': pts, 'start': a, 'end': b, 'color': color, 'label': label})

    p8, p10 = M(FPB, J2C(J2_VCC)), M(FPB, J2C(J2_GND))
    p24, p25, p26 = M(FPB, J2C(J2_PD2)), M(FPB, J2C(J2_PD1)), M(FPB, J2C(J2_PD0))
    sda, scl = M(FPB, JC(J1_SDA)), M(FPB, JC(J1_SCL))
    j93, j96 = M(FPB, CID_J9_3V3), M(FPB, CID_J9_GND)
    e = {nm: M(U1, E[nm]) for nm in E}
    t = {nm: M(TSL1, T[nm]) for nm in T}
    lane = lambda x: x + PITCH / 2              # lane to the right of a J2 / J1 column centre
    # ESP-01S wires: lanes between the J2 columns, levels below the board
    bbw((FPB, J2C(J2_VCC)), (U1, E['3V3']), RED, 'J2-8 VCC -> ESP 3V3',
        [(p8[0] + 1.27, p8[1]), (p8[0] + 1.27, 66.0), (e['3V3'][0], 66.0)])
    bbw((FPB, J2C(J2_GND)), (U1, E['GND']), BLK, 'J2-10 GND -> ESP GND',
        [(p10[0] + 1.27, p10[1]), (p10[0] + 1.27, 63.0), (e['GND'][0] + 4.0, 63.0), (e['GND'][0] + 4.0, e['GND'][1])])
    bbw((FPB, J2C(J2_PD2)), (U1, E['RST']), GRY, 'J2-24 PD2 -> ESP RST',
        [(p24[0] - 1.27, p24[1]), (p24[0] - 1.27, 60.0), (e['RST'][0], 60.0)])
    bbw((U1, E['TXD']), (FPB, J2C(J2_PD1)), BLU, 'ESP TXD -> J2-25 PD1 RXD6',
        [(e['TXD'][0], 61.5), (p25[0] - 1.27, 61.5), (p25[0] - 1.27, p25[1])])
    bbw((FPB, J2C(J2_PD0)), (U1, E['RXD']), ORG, 'J2-26 PD0 TXD6 -> ESP RXD',
        [(p26[0] + 1.27, p26[1]), (p26[0] + 1.27, 58.0), (e['RXD'][0] - 4.0, 58.0), (e['RXD'][0] - 4.0, e['RXD'][1])])
    # TSL2591 I2C wires from J1 (top of the board), around the left side of the board, up into the pads from below
    sda_lane, scl_lane = sda[0] + 0.0, scl[0] - 1.27
    bbw((FPB, JC(J1_SDA)), (TSL1, T['SDA']), YEL, 'J1-%d P17 -> TSL SDA' % J1_SDA,
        [(sda[0], -5.0), (-12.0, -5.0), (-12.0, 47.0), (t['SDA'][0], 47.0)])
    bbw((FPB, JC(J1_SCL)), (TSL1, T['SCL']), GRN, 'J1-%d P16 -> TSL SCL' % J1_SCL,
        [(scl[0] - 1.27, scl[1]), (scl[0] - 1.27, -3.0), (-10.0, -3.0), (-10.0, 49.5), (t['SCL'][0], 49.5)])
    # TSL2591 power from the Arduino header J9
    bbw((FPB, CID_J9_GND), (TSL1, T['GND']), BLK, 'J9-6 GND -> TSL GND',
        [(j96[0], 54.2), (t['GND'][0], 54.2)])
    bbw((FPB, CID_J9_3V3), (TSL1, T['VIN']), RED, 'J9-4 3V3 -> TSL VIN',
        [(j93[0], 56.6), (t['VIN'][0], 56.6)])

    # ---------------- PCB view: parts placed, no traces ----------------
    FPB.pos['pcbView'] = gf.mm(10.0, 10.0)
    U1.pos['pcbView'] = gf.mm(30.0, 75.0)

    # ---------------- schematic ----------------
    TSL1.pos['schematicView'] = inch(0.6, 1.2)
    FPB.pos['schematicView'] = inch(5.0, 0.3)
    U1.pos['schematicView'] = inch(9.6, 1.6)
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
    for net in ('I2C_SDA', 'I2C_SCL', 'TSL_VIN', 'TSL_GND', '3V3', 'GND', 'ESP_TX', 'ESP_RX', 'ESP_RST'):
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
