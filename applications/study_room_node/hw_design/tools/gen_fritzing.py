#!/usr/bin/env python3
"""Generate the FPB-RX140 study room node shield (ESP-01S + MQ gas sensor interface): Fritzing parts and the .fzz sketch.

Extends the mqtt_node_ESP01S shield with J3 (MQ-2 module), J4 (5 V in), R1/R2 divider, C3 filter, GAS_AN -> J2 pin 33 (P41/AN001).
The PCB and schematic views are the routed PCB design; the BREADBOARD view is the hand-built STRIPBOARD version (see the SB_* data).

Outputs (relative to hw_design/):
  parts/FPB_RX140.fzpz             FPB-RX140 v1 (J1 / J2 2x20 male breakout headers = connectors; Arduino headers,
                                   Pmods, USB, MCU drawn for orientation)
  parts/Shield_socket_2x20_J1.fzpz, Shield_socket_2x20_J2.fzpz   the shield's 2x20 female sockets (underside)
  parts/ESP01S_socket_2x4_U1.fzpz  2x4 female socket for the ESP-01S (breadboard view = the module, top view)
  parts/ESP01S_module.fzpz         ESP-01S module (library part, not used in the sketch)
  parts/Cap_C1.fzpz, Cap_C2.fzpz   100-470 uF radial electrolytic (bulk), 100 nF ceramic
  FPB_RX140_study_room_shield.fzz

Geometry: ALL coordinates are FPB-RX140 board coordinates in mm, top view, origin at the board's TOP-left corner
(USB on the right edge, Pmod sockets on the left edge). The user's manual (Fig. 7) measures from the bottom-left:
y_top = 55 - y_manual. The shield outline is x 19..75, y 5.5..49.5 mm; its sockets are on the underside, but because
the shield simply sits on the board, a socket pad in the top view is at the same (x, y) as the header pin below it
(no mirroring). Fritzing scene units: 90 px per inch. Deterministic: re-run any time.
"""
import heapq
import os
import re
import sys
import zipfile
from collections import defaultdict
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fzlib import Svg  # noqa: E402

ROOT = os.path.dirname(HERE)
PARTS = os.path.join(ROOT, 'parts')
SKETCH = 'FPB_RX140_study_room_shield'
FZZ = os.path.join(ROOT, SKETCH + '.fzz')
USERPARTS = 'C:/Users/Xigmatek/Documents/Fritzing/parts/user'
FRITZING_CORE = '/mnt/d/Softwares/fritzing.0.9.3b.64.pc/fritzing-parts'
AUTHOR = 'Baris Berk Zorba'
DATE = '2026-12-19'

PXMM = 90.0 / 25.4   # scene px per mm
SVG_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n'
HDR_PAD_R, HDR_PAD_SW = 0.675, 0.35   # THT pad: ring radius / stroke (copper radius 0.85 mm), as the nRF project
PITCH = 2.54


def f(v):
    return ('%.4f' % v).rstrip('0').rstrip('.')


def mm(x, y):
    return (x * PXMM, y * PXMM)


def inch(x, y):
    return (x * 90.0, y * 90.0)


def txt(x, y, s, size=0.8, anchor='middle', font='OCRA', fill='#000000'):
    return '<text x="%s" y="%s" font-family="%s" font-size="%s" fill="%s" text-anchor="%s">%s</text>' % (
        f(x), f(y), font, f(size), fill, anchor, escape(s))


def fzp_text(mod, title, label, props, tags, desc, pins, ctype='male', pcb=True):
    """pins: list of (name, description). pcb=False: connectors have no PCB footprint (reference part)."""
    o = ['<?xml version="1.0" encoding="UTF-8"?>',
         '<module fritzingVersion="0.9.3b" moduleId="%s">' % mod,
         ' <version>1</version>', ' <author>%s</author>' % AUTHOR, ' <title>%s</title>' % escape(title),
         ' <label>%s</label>' % label, ' <date>%s</date>' % DATE,
         ' <tags>%s</tags>' % ''.join('<tag>%s</tag>' % t for t in tags),
         ' <properties>%s</properties>' % ''.join('<property name="%s">%s</property>' % kv for kv in props),
         ' <description>%s</description>' % escape(desc), ' <views>',
         '  <iconView><layers image="icon/%s_icon.svg"><layer layerId="icon"/></layers></iconView>' % mod,
         '  <breadboardView><layers image="breadboard/%s_breadboard.svg"><layer layerId="breadboard"/></layers></breadboardView>' % mod,
         '  <schematicView><layers image="schematic/%s_schematic.svg"><layer layerId="schematic"/></layers></schematicView>' % mod]
    if pcb:
        o.append('  <pcbView><layers image="pcb/%s_pcb.svg"><layer layerId="copper0"/><layer layerId="silkscreen"/><layer layerId="copper1"/></layers></pcbView>' % mod)
    else:
        o.append('  <pcbView><layers image="pcb/%s_pcb.svg"><layer layerId="silkscreen"/></layers></pcbView>' % mod)
    o += [' </views>', ' <connectors>']
    for i, (name, d) in enumerate(pins):
        cid = 'connector%d' % i
        o += ['  <connector id="%s" name="%s" type="%s">' % (cid, escape(name), ctype),
              '   <description>%s</description>' % escape(d), '   <views>',
              '    <breadboardView><p layer="breadboard" svgId="%spin"/></breadboardView>' % cid,
              '    <schematicView><p layer="schematic" svgId="%spin" terminalId="%sterminal"/></schematicView>' % (cid, cid)]
        if pcb:
            o.append('    <pcbView><p layer="copper0" svgId="%spin"/><p layer="copper1" svgId="%spin"/></pcbView>' % (cid, cid))
        o += ['   </views>', '  </connector>']
    o += [' </connectors>', '</module>']
    return '\n'.join(o)


def write_fzpz(fname, files):
    with zipfile.ZipFile(os.path.join(PARTS, fname), 'w', zipfile.ZIP_DEFLATED) as z:
        for k in sorted(files):
            zi = zipfile.ZipInfo(k, (2026, 12, 19, 0, 0, 0))      # fixed timestamp: byte-identical re-runs
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, files[k])
    return files



# =============================================================================================
# 1. Geometry (FPB-RX140 board frame, mm, top view, origin top-left)
# =============================================================================================
FPB_W, FPB_H = 95.0, 55.0
HX0, HX1 = 22.92, 71.18          # 2x20 breakout headers J1 / J2: first / last column (2.54 mm pitch)
J1_OUT, J1_IN = 55.0 - 46.55, 55.0 - 44.01        # y of the J1 rows (manual: 46.55 / 44.01 from the bottom)
J2_OUT, J2_IN = 55.0 - 8.45, 55.0 - 10.99         # y of the J2 rows (manual: 8.45 / 10.99 from the bottom)
ARD_TOP_Y, ARD_BOT_Y = 55.0 - 51.63, 55.0 - 3.37  # Arduino rows J10/J12 (top edge) and J9/J11 (bottom edge): to avoid
J7_XY = (85.0, 8.0)              # J7 (1x3), approximate position from the board picture


def j1_xy(n):
    """J1 pin n (1..40): pin 1 = square pad at the RIGHT end of the outer row; outer row = odd pins, inner row = even."""
    c = (n + 1) // 2
    return HX1 - PITCH * (c - 1), (J1_OUT if n % 2 else J1_IN)


def j2_xy(n):
    """J2 pin n (1..40): pin 1 = square pad at the LEFT end of the outer row. Pin identity per column c (from the left):
    outer = 2c-1, inner = 2c -- INFERRED from the silkscreen / RX140 package order, to be verified with a meter."""
    c = (n + 1) // 2
    return HX0 + PITCH * (c - 1), (J2_OUT if n % 2 else J2_IN)


# J2 signals used by the shield (inferred): column 4 inner VCC, column 5 inner GND, column 12 inner PD2,
# column 13 outer PD1 (RXD6), column 13 inner PD0 (TXD6)
J2_VCC, J2_GND, J2_PD2, J2_PD1, J2_PD0 = 8, 10, 24, 25, 26
J2_GAS = 33      # column 17 outer row = P41/AN001 (Arduino A1 = J11-2), INFERRED
# ---- J1 signals used by the shield (TSL2591 light sensor on RIIC0): INFERRED, change ONLY these two numbers after the continuity test.
# Basis (FPB-RX140 manual Fig. 24 silkscreen photo): J1 pin 1 = square pad at the RIGHT end of the outer row; labels printed below J1 in two staggered levels,
# one label centred on a column (= the OUTER pin of that column, like P06 above pin 1) and one offset by half a pitch (= the INNER pin). P17 is centred on column 9
# from the left (= column 12 from the pin-1 end), P16 is the offset label of the same column. Rule as for J2 (outer = 2c-1, inner = 2c, c counted from the pin-1 end):
# column 12 -> outer pin 23 = P17 (SDA), inner pin 24 = P16 (SCL). The two pins must stay in ONE column (consecutive pins 2c-1 / 2c, either order).
J1_SDA, J1_SCL = 23, 24
J1_NAMES = {J1_SDA: 'P17 SDA', J1_SCL: 'P16 SCL'}   # inferred (see above)
J2_NAMES = {J2_VCC: 'VCC 3V3', J2_GND: 'GND', J2_PD2: 'PD2 -> RST', J2_PD1: 'PD1 RXD6 <- ESP TXD', J2_PD0: 'PD0 TXD6 -> ESP RXD',
            J2_GAS: 'P41 AN001 <- GAS_AN'}

# ---- shield outline (FPB frame): keeps clear of the Arduino headers (y 3.37 / 51.63) and of the Pmods
SX0, SY0, SW, SH = 19.0, 5.5, 56.0, 44.0
BOARD_W, BOARD_H = SW, SH
PCB_OX, PCB_OY = 14.0, 4.0       # position of the shield's top-left corner in the PCB view (scene mm)
BOARD_X0, BOARD_Y0 = PCB_OX, PCB_OY

# ---- ESP-01S in the bottom-left corner, 2x4 socket; the antenna end (8.8 mm) overhangs the left shield edge
ESP_MOD_W, ESP_MOD_H = 24.75, 14.5
ESP_EDGE = 1.8                 # outer pin column to the module edge on the header side
ESP_ANT_L = 8.8                # PCB antenna length from the far end
ESP_MARGIN = 1.5
ESP_XO = SX0 + ESP_MOD_W - ESP_ANT_L - ESP_EDGE      # 33.15 (outer column, towards the J2 pins)
ESP_XI = ESP_XO - PITCH                              # 30.61 (inner column, towards the antenna)
ESP_Y1 = 32.0
ESP_ROWS = [ESP_Y1 + PITCH * i for i in range(4)]
# part pin order: inner column top to bottom RXD GPIO0 GPIO2 GND; outer column 3V3 RST EN TXD (same as the nRF project)
ESP_PINS = [('GND', 'inner', 3), ('GPIO2', 'inner', 2), ('GPIO0', 'inner', 1), ('RXD', 'inner', 0),
            ('TXD', 'outer', 3), ('EN', 'outer', 2), ('RST', 'outer', 1), ('3V3', 'outer', 0)]
ESP_MOD = (ESP_XO + ESP_EDGE - ESP_MOD_W, ESP_ROWS[0] + 1.5 * PITCH - ESP_MOD_H / 2,
           ESP_XO + ESP_EDGE, ESP_ROWS[0] + 1.5 * PITCH + ESP_MOD_H / 2)
ANT_KEEPOUT = (ESP_MOD[0] - ESP_MARGIN, ESP_MOD[1] - ESP_MARGIN, ESP_MOD[0] + ESP_ANT_L + ESP_MARGIN, ESP_MOD[3] + ESP_MARGIN)


def esp_xy(name):
    for nm, col, row in ESP_PINS:
        if nm == name:
            return (ESP_XI if col == 'inner' else ESP_XO), ESP_ROWS[row]
    raise KeyError(name)


# ---- capacitors (pad '+' above pad '-', 2.54 mm apart), under the module (socket height 8.5 mm)
C1_P = (23.5, 38.5)            # 100-470 uF radial, d 5 mm, <= 7 mm tall
C2_P = (25.0, 33.0)            # 100 nF ceramic
C1_D = 5.0


# ---- node additions (FPB frame, mm). Column x = 72.5 on the right side, away from the ESP-01S (heat + RF)
JX = 72.5
J4_Y = [14.0, 14.0 + PITCH]                       # J4 pin 2 (GND) on top, pin 1 (+5V) below: pin 1 next to J3 pin 1
J3_Y = [19.08 + PITCH * i for i in range(4)]      # J3 pin 1 VCC5, 2 GND, 3 DO, 4 AO (top to bottom)
R1_A, R1_B = (69.91, 31.0), (62.29, 31.0)         # R1: A = AO side, B = GAS_AN
R2_A, R2_B = (62.29, 35.0), (69.91, 35.0)         # R2: A = GAS_AN, B = GND
C3_0, C3_1 = (62.29, 39.0), (62.29 + PITCH, 39.0)  # C3: 0 = GAS_AN, 1 = GND
XB = 68.3                                         # GND bus (bottom layer)
YGM = 27.0                                        # GND main (bottom layer) from the west
RPITCH = 7.62


# =============================================================================================
# Stripboard design (breadboard view).  Copper strips run VERTICALLY (top to bottom of the view).
#
# VIEW: the breadboard view looks DOWN onto the shield from above = the COPPER side, board in its mounted position
# (same x/y frame as the FPB-RX140 top view, no mirroring).  ALL parts (female sockets, ESP-01S socket, R, C, the
# pin headers J3/J4 and the wire links) sit on the UNDERSIDE (the non-copper side facing the FPB); their leads come
# through the holes and are soldered on the copper side, which therefore faces up while the shield is plugged on J1/J2.
# The component-side (underside) view is the left-right MIRROR of this view (see images/*_component_side.png).
# =============================================================================================
SB_STOCK = (44, 36)            # strips x holes of the user's stock board (ASSUMED, not confirmed)
SB_STRIPS, SB_ROWS = 22, 17    # piece used for the shield: 22 strips x 17 holes = 55.9 x 43.2 mm (fits the 56 x 44 mm outline)
assert SB_STRIPS <= SB_STOCK[0] and SB_ROWS <= SB_STOCK[1]


def sb_x(s):
    """x (FPB frame, mm) of strip s (0..SB_STRIPS-1); strips 1..20 are the columns 1..20 of J1/J2 (column c from the left)."""
    return HX0 + (s - 1) * PITCH


def sb_y(r):
    """y (FPB frame, mm) of hole row r (0..SB_ROWS-1): J1 outer row r0, J1 inner r1, J2 inner r14, J2 outer r15."""
    return J1_OUT + r * PITCH


def hole_name(s, r):
    """Human name: strip letter A..V (left to right in the copper-side view) + hole number 1..17 (top to bottom)."""
    return '%s%d' % (chr(65 + s), r + 1)


def sb_j2(n):
    c = (n + 1) // 2
    return (c, 15 if n % 2 else 14)


def sb_j1(n):
    c = (n + 1) // 2
    return (SB_STRIPS - 1 - c, 0 if n % 2 else 1)


SB_J2_POP = [8, 10, 24, 25, 26, 33]      # J2 socket pins that are fitted (all electrically used)
SB_J1_MECH = [37, 39]                    # J1 socket pins fitted for MECHANICAL support only (isolated strips B, C, nothing connected)
SB_J1_POP = SB_J1_MECH + [J1_SDA, J1_SCL]   # + the two electrically used J1 pins (I2C SDA / SCL of the TSL2591)
# TSL2591 breakout, flat, face up, ON TOP of the copper side (1x6 male header, short pins down through the board, long pins up through the breakout;
# pull out header pins 2 (3Vo) and 6 (INT): they stay empty). Pad row = hole row SB_TSL_R, VIN on strip SB_TSL_S0, then 3Vo GND SCL SDA INT.
SB_TSL_S0, SB_TSL_R = 12, 12
SB_TSL_PADS = ['VIN', '3Vo', 'GND', 'SCL', 'SDA', 'INT']
SB_TSL_FITTED = ['VIN', 'GND', 'SCL', 'SDA']
SB_TSL_SCL_STRIP, SB_TSL_SDA_STRIP = 15, 16     # free strips (P, Q) from the top rows of which the I2C links come down to the pads
# ESP-01S 2x4 socket (hangs UNDER the board, antenna up; seen from the copper side the pinout is mirrored):
# top row r10 / bottom row r11 on strips 6..9 (pairs across the strip: RXD-3V3, GPIO0-RST, GPIO2-EN, GND-TXD)
ESP_HOLES = {'RXD': (6, 10), '3V3': (6, 11), 'GPIO0': (7, 10), 'RST': (7, 11), 'GPIO2': (8, 10), 'EN': (8, 11),
             'GND': (9, 10), 'TXD': (9, 11)}
SB_PINS = {}
for _n in SB_J2_POP:
    SB_PINS[('J2', str(_n))] = sb_j2(_n)
for _n in SB_J1_POP:
    SB_PINS[('J1', str(_n))] = sb_j1(_n)
for _i, _k in enumerate(SB_TSL_PADS):
    if _k in SB_TSL_FITTED:
        SB_PINS[('TSL1', _k)] = (SB_TSL_S0 + _i, SB_TSL_R)
for _k, _v in ESP_HOLES.items():
    SB_PINS[('U1', _k)] = _v
SB_PINS.update({
    ('J3', 'VCC5'): (21, 2), ('J3', 'GND'): (20, 2), ('J3', 'DO'): (19, 2), ('J3', 'AO'): (18, 2),
    ('J4', '+5V'): (21, 3), ('J4', 'GND'): (20, 3),
    ('R1', 'A'): (18, 5), ('R1', 'B'): (18, 8),          # R1 stands ALONG strip 18 and bridges its cut
    ('R2', 'A'): (17, 11), ('R2', 'B'): (20, 11),
    ('C3', 'GAS_AN'): (19, 13), ('C3', 'GND'): (20, 13),
    ('C1', '+'): (4, 3), ('C1', '-'): (5, 3),            # optional (DNP-ok): ESP bulk cap between the 3V3 and GND strips
    ('C2', '+'): (4, 7), ('C2', '-'): (5, 7),            # optional (DNP-ok): 100 nF
})
# knife cuts: (strip, r) = the copper between hole r and hole r + 1 of that strip is cut
SB_CUTS = [(6, 10), (7, 10), (8, 10), (9, 10), (13, 14), (18, 6), (19, 2)]
# new for the TSL2591: (a) strip M above its RST link (M14): the upper part M1..M13 becomes the isolated VIN strip of the TSL
SB_CUTS.append((SB_TSL_S0, SB_TSL_R))
# (b) the two J1 I2C pins sit on ONE strip (column) together with whatever else is on it: cut above and below each hole so that each pin is alone
_SDA_H, _SCL_H = sb_j1(J1_SDA), sb_j1(J1_SCL)
assert _SDA_H[0] == _SCL_H[0], 'J1_SDA / J1_SCL must be the two pins of ONE column'
for _s, _r in (_SDA_H, _SCL_H):
    for _c in ((_s, _r - 1), (_s, _r)):
        if 0 <= _c[1] < SB_ROWS - 1 and _c not in SB_CUTS:
            SB_CUTS.append(_c)
SB_TAIL_HOLES = {_SDA_H, _SCL_H}     # the I2C wires are soldered to the TAIL of the socket pin (same hole), no free hole on that 1-hole strip piece
# wire links on the component side: (label, colour, hole A, hole B)
SB_LINKS = [
    ('3V3: ESP 3V3 strip -> J2-8 strip', '#cc1414', (6, 16), (4, 16)),
    ('3V3: ESP EN -> ESP 3V3 strip', '#cc1414', (8, 12), (6, 12)),
    ('RST: ESP RST -> J2-24 PD2 strip', '#ef6100', (7, 13), (12, 13)),
    ('TXD: ESP TXD -> J2-25 PD1 strip', '#47cc79', (9, 16), (13, 16)),
    ('RXD: ESP RXD -> J2-26 PD0 strip', '#e6c800', (6, 9), (13, 9)),
    ('GND: J2-10 GND strip -> ESP GND strip', '#404040', (5, 5), (9, 5)),
    ('GND: ESP GND strip -> right GND strip (J3/J4/R2/C3)', '#404040', (9, 4), (20, 4)),
    ('GAS_AN: R1.B strip -> J2-33 strip', '#2a6fdb', (18, 14), (17, 14)),
    ('GAS_AN: strip 19 (C3) -> R1.B strip', '#2a6fdb', (19, 10), (18, 10)),
    # TSL2591 (light sensor): 3V3 and GND from the shield rails, SDA / SCL from the J1 socket pins (wire soldered to the pin tail)
    ('3V3: TSL VIN strip -> J2-8 strip', '#cc1414', (SB_TSL_S0, 8), (4, 8)),
    ('GND: TSL GND strip -> right GND strip U', '#404040', (SB_TSL_S0 + 2, 6), (20, 6)),
    ('SCL: J1 SCL pin tail -> TSL SCL strip', '#8a2be2', _SCL_H, (SB_TSL_SCL_STRIP, _SCL_H[1])),
    ('SDA: J1 SDA pin tail -> TSL SDA strip', '#00a8c8', _SDA_H, (SB_TSL_SDA_STRIP, _SDA_H[1])),
]


def sb_cid(s, r):
    return 'connector%d' % (s * SB_ROWS + r)


def sb_segments(cuts=None):
    """Strip segments after the cuts: list of lists of (s, r), top to bottom."""
    cuts = set(SB_CUTS if cuts is None else cuts)
    segs = []
    for s in range(SB_STRIPS):
        cur = []
        for r in range(SB_ROWS):
            cur.append((s, r))
            if (s, r) in cuts:
                segs.append(cur)
                cur = []
        if cur:
            segs.append(cur)
    return segs


def P(x, y):
    """FPB-frame point -> PCB view scene px."""
    return mm(PCB_OX + x - SX0, PCB_OY + y - SY0)


class Frame:
    """Part svg frame: FPB-frame rectangle (x0, y0, w, h) mapped to svg (0, 0)."""
    def __init__(self, x0, y0, w, h):
        self.x0, self.y0, self.w, self.h = x0, y0, w, h

    def p(self, x, y):
        return x - self.x0, y - self.y0


FRAME_U1 = Frame(ANT_KEEPOUT[0] - 0.3, ANT_KEEPOUT[1] - 0.3, ESP_XO + 3.0 - ANT_KEEPOUT[0] + 0.3, ANT_KEEPOUT[3] - ANT_KEEPOUT[1] + 0.6)
FRAME_J1 = Frame(HX0 - 3.5, SY0, HX1 - HX0 + 7.0, J1_IN + 2.6 - SY0)
FRAME_J2 = Frame(HX0 - 3.5, J2_IN - 2.6, HX1 - HX0 + 7.0, SY0 + SH - (J2_IN - 2.6))


def svg_mm(w, h, body, gid):
    return (SVG_HEAD + '<svg xmlns="http://www.w3.org/2000/svg" version="1.2" width="%smm" height="%smm" viewBox="0 0 %s %s">'
            % (f(w), f(h), f(w), f(h)) + '<g id="%s">' % gid + body + '</g></svg>')


def pcb_svg(w, h, silk, pads):
    """pads: list of (connector index, x, y) in mm (frame of the svg)."""
    o = [SVG_HEAD + '<svg xmlns="http://www.w3.org/2000/svg" version="1.2" width="%smm" height="%smm" viewBox="0 0 %s %s">'
         % (f(w), f(h), f(w), f(h)), '<g id="silkscreen">', silk, '</g>', '<g id="copper1"><g id="copper0">']
    for i, x, y in pads:
        o.append('<circle id="connector%dpin" cx="%s" cy="%s" r="%s" fill="none" stroke="#F7BD13" stroke-width="%s"/>'
                 % (i, f(x), f(y), f(HDR_PAD_R), f(HDR_PAD_SW)))
    o += ['</g></g>', '</svg>']
    return '\n'.join(o)


def sch_box(title, left, right=(), w=800, label_size=45, extra=''):
    """Schematic symbol on the 0.1 in grid. left/right: list of (connector index, pin label), listed top to bottom.
    Left pins are at x=0, right pins at x=w; first pin at y=100."""
    n = max(len(left), len(right))
    sh = 100 * (n + 1) + 50
    sc = [SVG_HEAD + '<svg xmlns="http://www.w3.org/2000/svg" version="1.2" width="%sin" height="%sin" viewBox="0 0 %d %d">'
          % (f(w / 1000), f(sh / 1000), w, sh), '<g id="schematic">',
          '<rect x="300" y="20" width="%d" height="%d" fill="#ffffff" stroke="#000000" stroke-width="10"/>' % (w - (600 if right else 320), sh - 40),
          '<text x="%d" y="%d" font-family="Droid Sans" font-size="55" fill="#000000" text-anchor="end">%s</text>'
          % (w - (330 if right else 35), sh - 35, escape(title))]
    for k, (i, nm) in enumerate(left):
        y = 100 * (k + 1)
        sc.append('<line id="connector%dpin" x1="0" y1="%d" x2="300" y2="%d" stroke="#555555" stroke-width="10"/>' % (i, y, y))
        sc.append('<rect id="connector%dterminal" x="0" y="%d" width="0" height="10" fill="none" stroke="none"/>' % (i, y - 5))
        sc.append('<text x="320" y="%d" font-family="Droid Sans" font-size="%d" fill="#000000">%s</text>' % (y + 15, label_size, escape(nm)))
    for k, (i, nm) in enumerate(right):
        y = 100 * (k + 1)
        sc.append('<line id="connector%dpin" x1="%d" y1="%d" x2="%d" y2="%d" stroke="#555555" stroke-width="10"/>' % (i, w - 300, y, w, y))
        sc.append('<rect id="connector%dterminal" x="%d" y="%d" width="0" height="10" fill="none" stroke="none"/>' % (i, w, y - 5))
        sc.append('<text x="%d" y="%d" font-family="Droid Sans" font-size="%d" fill="#000000" text-anchor="end">%s</text>'
                  % (w - 320, y + 15, label_size, escape(nm)))
    sc += [extra, '</g>', '</svg>']
    return '\n'.join(sc)


def write_custom(fname, mod, fzp, bb, sc, pc):
    return write_fzpz(fname, {'part.%s.fzp' % mod: fzp, 'svg.breadboard.%s_breadboard.svg' % mod: bb,
                              'svg.schematic.%s_schematic.svg' % mod: sc, 'svg.pcb.%s_pcb.svg' % mod: pc,
                              'svg.icon.%s_icon.svg' % mod: bb.replace('<g id="breadboard">', '<g id="icon">')})


def bb_pin(i, x, y, top=None):
    """breadboard leg + connector square; (x, y) = connector centre"""
    return ('<rect x="%s" y="%s" width="0.64" height="%s" fill="#c8c8c8"/>' % (f(x - 0.32), f(top if top is not None else y - 3.0), f(y + 0.5 - (top if top is not None else y - 3.0)))
            + '<rect id="connector%dpin" x="%s" y="%s" width="0.64" height="0.64" fill="#8c6c20"/>' % (i, f(x - 0.32), f(y - 0.32)))



class Part:
    def __init__(self, files, inst_title):
        import xml.etree.ElementTree as ET
        self.files = files
        fzp_name = [k for k in files if k.startswith('part.')][0]
        r = ET.fromstring(files[fzp_name].encode('utf-8'))
        self.module_id = r.get('moduleId')
        self.title = inst_title
        self.svgs = {}
        for v in r.find('views'):
            lay = v.find('layers')
            if lay is None:
                continue
            view, fname = lay.get('image').split('/', 1)
            self.svgs[v.tag] = Svg(files['svg.%s.%s' % (view, fname)])
        self.conn = {}
        for c in r.iter('connector'):
            d = {'name': c.get('name')}
            for v in c.find('views'):
                ps = v.findall('p')
                d[v.tag] = {'svgId': ps[0].get('svgId'), 'terminalId': ps[0].get('terminalId'),
                            'hybrid': ps[0].get('hybrid') == 'yes'}
            self.conn[c.get('id')] = d
        self.pos = {}

    def cid(self, name):
        c = [k for k, d in self.conn.items() if d['name'] == name]
        assert len(c) == 1, (self.title, name, c)
        return c[0]

    def local_in(self, view, cid):
        info = self.conn[cid][view]
        s = self.svgs[view]
        el = info['terminalId'] if (view == 'schematicView' and info['terminalId'] and s.has(info['terminalId'])) else info['svgId']
        return s.center_in(el)

    def scene(self, view, cid):
        lx, ly = self.local_in(view, cid)
        x, y = self.pos[view]
        return (x + lx * 90.0, y + ly * 90.0)

    def place_by(self, view, cid, target):
        """Set the position so that connector cid lands on scene point target."""
        lx, ly = self.local_in(view, cid)
        self.pos[view] = (target[0] - lx * 90.0, target[1] - ly * 90.0)



# ---------------------------------------------------------------------------------------------

class SchRouter:
    def __init__(self, bounds, blocked):
        self.x0, self.y0, self.x1, self.y1 = bounds    # grid units (0.1 in)
        self.blocked = set(blocked)                    # nodes no wire may enter
        self.owner = {}                                # node -> net
        self.dirs = defaultdict(set)                   # node -> {'h','v'} used by its owner
        self.edges = defaultdict(set)                  # net -> set of frozenset({a, b})

    def route(self, net, start_nodes, goal_nodes, escape):
        """Dijkstra from the terminal (start) to any node in goal_nodes (the net's tree)."""
        INF = 1e18
        best = {}
        pq = []
        for s in start_nodes:
            for dname, (dx, dy) in (('E', (1, 0)), ('W', (-1, 0)), ('S', (0, 1)), ('N', (0, -1))):
                if escape and dname != escape:
                    continue
                heapq.heappush(pq, (0.0, s, dname, None))
        came = {}
        goal = set(goal_nodes)
        while pq:
            cost, node, d, prev = heapq.heappop(pq)
            key = (node, d)
            if key in best:
                continue
            best[key] = cost
            came[key] = prev
            if node in goal and prev is not None:
                path = [node]
                k = key
                while came[k] is not None:
                    k = came[k]
                    path.append(k[0])
                return path[::-1]
            dx, dy = {'E': (1, 0), 'W': (-1, 0), 'S': (0, 1), 'N': (0, -1)}[d]
            for nd, (ex, ey) in (('E', (1, 0)), ('W', (-1, 0)), ('S', (0, 1)), ('N', (0, -1))):
                if (ex, ey) == (-dx, -dy):
                    continue
                if prev is None and nd != d:
                    continue
                nxt = (node[0] + ex, node[1] + ey)
                if not (self.x0 <= nxt[0] <= self.x1 and self.y0 <= nxt[1] <= self.y1):
                    continue
                axis = 'h' if ex else 'v'
                if nxt in self.blocked and nxt not in goal:
                    continue
                own = self.owner.get(nxt)
                if own is not None and own != net:
                    # crossing only straight through a node where the other net runs straight along the other axis
                    if nxt in goal or self.dirs[nxt] != ({'h', 'v'} - {axis}):
                        continue
                own_cur = self.owner.get(node)
                if own_cur is not None and own_cur != net and nd != d:
                    continue    # no bending on a crossing node
                step = 1.0 + (2.5 if nd != d else 0.0)
                if own is not None and own != net:
                    step += 1.5
                heapq.heappush(pq, (cost + step, nxt, nd, key))
        return None

    def commit(self, net, path):
        for i, n in enumerate(path):
            axes = set()
            for j in (i - 1, i + 1):
                if 0 <= j < len(path):
                    axes.add('h' if path[j][1] == n[1] else 'v')
            if self.owner.get(n, net) == net:
                self.owner[n] = net
                self.dirs[n] |= axes
            else:
                self.dirs[n] = {'h', 'v'}     # crossing node: closed for everybody else
        for a, b in zip(path, path[1:]):
            self.edges[net].add(frozenset((a, b)))


def tree_to_chains(edges):
    """Convert a set of unit grid edges into maximal straight segments split at nodes of degree != 2
    or at bends. Returns list of (p0, p1) in grid units."""
    adj = defaultdict(set)
    for e in edges:
        a, b = tuple(e)
        adj[a].add(b)
        adj[b].add(a)

    def is_break(n):
        nb = list(adj[n])
        if len(nb) != 2:
            return True
        (ax, ay), (bx, by) = nb
        return not (ax == bx == n[0] or ay == by == n[1])
    segs = []
    seen = set()
    for n in adj:
        if not is_break(n):
            continue
        for m in adj[n]:
            e = frozenset((n, m))
            if e in seen:
                continue
            path = [n, m]
            seen.add(e)
            while not is_break(path[-1]):
                nxt = [q for q in adj[path[-1]] if q != path[-2]][0]
                seen.add(frozenset((path[-1], nxt)))
                path.append(nxt)
            segs.append((path[0], path[-1]))
    return segs



# =============================================================================================
# 2. Parts
# =============================================================================================
def sch_boxes(boxes, extra=''):
    """Several header boxes in one schematic symbol. boxes: (x0, title, left, right, w); pin k at y = 100 (k + 1).
    Pin lines stick out 300 units on each side; connector ids as in sch_box."""
    n = max(max(len(b[2]), len(b[3])) for b in boxes)
    sh = 100 * (n + 1) + 50
    W = max(b[0] + b[4] for b in boxes)
    o = [SVG_HEAD + '<svg xmlns="http://www.w3.org/2000/svg" version="1.2" width="%sin" height="%sin" viewBox="0 0 %d %d">'
         % (f(W / 1000), f(sh / 1000), W, sh), '<g id="schematic">']
    for (x0, title, left, right, w) in boxes:
        o.append('<rect x="%d" y="20" width="%d" height="%d" fill="#ffffff" stroke="#000000" stroke-width="10"/>' % (x0 + 300, w - 600, sh - 40))
        o.append('<text x="%d" y="%d" font-family="Droid Sans" font-size="55" fill="#000000" text-anchor="middle">%s</text>' % (x0 + w / 2, sh - 35, escape(title)))
        for k, (i, nm) in enumerate(left):
            y = 100 * (k + 1)
            o.append('<line id="connector%dpin" x1="%d" y1="%d" x2="%d" y2="%d" stroke="#555555" stroke-width="10"/>' % (i, x0, y, x0 + 300, y))
            o.append('<rect id="connector%dterminal" x="%d" y="%d" width="0" height="10" fill="none" stroke="none"/>' % (i, x0, y - 5))
            o.append('<text x="%d" y="%d" font-family="Droid Sans" font-size="40" fill="#000000">%s</text>' % (x0 + 320, y + 14, escape(nm)))
        for k, (i, nm) in enumerate(right):
            y = 100 * (k + 1)
            o.append('<line id="connector%dpin" x1="%d" y1="%d" x2="%d" y2="%d" stroke="#555555" stroke-width="10"/>' % (i, x0 + w - 300, y, x0 + w, y))
            o.append('<rect id="connector%dterminal" x="%d" y="%d" width="0" height="10" fill="none" stroke="none"/>' % (i, x0 + w, y - 5))
            o.append('<text x="%d" y="%d" font-family="Droid Sans" font-size="40" fill="#000000" text-anchor="end">%s</text>' % (x0 + w - 320, y + 14, escape(nm)))
    o += [extra, '</g>', '</svg>']
    return '\n'.join(o)


def sock_names(which):
    return J2_NAMES if which == 2 else J1_NAMES


def sock_pins(which):
    return [(str(n), 'pin %d of the shield socket (mates with FPB-RX140 J%d pin %d)%s' % (
        n, which, n, (' = ' + sock_names(which)[n]) if n in sock_names(which) else '')) for n in range(1, 41)]


def sock_labels(which):
    lab = lambda n: ('%d %s' % (n, sock_names(which)[n]) if n in sock_names(which) else str(n))
    return [(n - 1, lab(n)) for n in range(1, 40, 2)], [(n - 1, lab(n)) for n in range(2, 41, 2)]


def build_fpb():
    """FPB-RX140 v1: connectors = J1 pins 1..40 (connector0..39) and J2 pins 1..40 (connector40..79), the 2x20 male
    breakout headers. Everything else is drawn for orientation only."""
    mod = 'FPB_RX140_v1_Renesas_9c1e4b7a2d5f4e60a3b8c6d0e2f41a74_1'
    pins = ([('J1-%d' % n, 'J1 pin %d (male breakout header)%s' % (n, (' = ' + J1_NAMES[n] + ' (inferred)') if n in J1_NAMES else '')) for n in range(1, 41)]
            + [('J2-%d' % n, 'J2 pin %d (male breakout header)%s' % (n, (' = ' + J2_NAMES[n]) if n in J2_NAMES else '')) for n in range(1, 41)]
            + [('J7-3', 'J7 pin 3 = main system 5 V (after the reverse diode, 1 A limit); wire to the shield J4 +5V')])
    W, H = FPB_W, FPB_H
    b = ['<rect x="0" y="0" width="%s" height="%s" rx="1.5" fill="#1b4a8c" stroke="#0c2a52" stroke-width="0.3"/>' % (f(W), f(H))]
    for (x0, w, y, nm) in ((19.4, 24.6, 3.37, 'J10'), (46.5, 20.5, 3.37, 'J12'), (28.5, 19.0, 51.63, 'J9'), (54.0, 13.0, 51.63, 'J11')):
        b.append('<rect x="%s" y="%s" width="%s" height="2.54" fill="#101010"/>' % (f(x0), f(y - 1.27), f(w)))
        b.append(txt(x0 + w / 2, y + (-1.7 if y < 10 else 3.9), nm + ' (Arduino, NOT used)', 1.1, 'middle', 'Droid Sans', '#ffd0d0'))
    b.append('<rect x="38" y="19" width="17" height="17" rx="1" fill="#1a1a1a" stroke="#444" stroke-width="0.2"/>')
    b.append(txt(46.5, 28.2, 'RX140', 2.2, 'middle', 'Droid Sans', '#dddddd'))
    b.append(txt(14.0, 27.0, 'FPB-RX140 v1', 2.4, 'start', 'Droid Sans', '#ffffff'))
    b.append(txt(14.0, 29.4, '(approximate drawing)', 1.2, 'start', 'Droid Sans', '#cfd8e8'))
    b.append('<rect x="86.5" y="23.5" width="8.5" height="7" fill="#b0b0b0" stroke="#707070" stroke-width="0.2"/>')
    b.append(txt(88.0, 22.8, 'DEBUG1 USB', 1.2, 'start', 'Droid Sans', '#ffffff'))
    for (cx, cy, nm) in ((88.5, 37.0, 'S1'), (88.5, 46.0, 'RESET S2')):
        b.append('<circle cx="%s" cy="%s" r="2.2" fill="#3f78c4" stroke="#0c2a52" stroke-width="0.3"/>' % (f(cx), f(cy)))
        b.append(txt(cx - 3.0, cy + 0.5, nm, 1.1, 'end', 'Droid Sans', '#ffffff'))
    for i in range(3):
        b.append('<rect x="%s" y="%s" width="1.2" height="1.2" fill="#d4af37"/>' % (f(J7_XY[0] + 2.54 * i - 0.6), f(J7_XY[1] - 0.6)))
    b.append('<rect x="%s" y="%s" width="5.6" height="2.4" rx="0.3" fill="#202020" stroke="#f2c600" stroke-width="0.25"/>' % (f(J7_XY[0] - 1.4), f(J7_XY[1] - 1.2)))
    b.append('<rect id="connector80pin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (f(J7_XY[0] + 2 * PITCH - 0.5), f(J7_XY[1] - 0.5)))
    b.append(txt(J7_XY[0] + 2 * PITCH, J7_XY[1] + 2.0, '5 V', 0.9, 'middle', 'Droid Sans', '#ff9090'))
    b.append(txt(J7_XY[0] - 1.4, J7_XY[1] - 2.0, 'J7', 1.4, 'start', 'Droid Sans', '#ffffff'))
    b.append(txt(J7_XY[0] - 1.4, J7_XY[1] + 3.0, 'shunt on 1-2 = 3.3 V', 1.0, 'start', 'Droid Sans', '#ffe680'))
    # Pmod sockets (left edge): J14 PMOD2 (pin 6 at y 3.37, pin 1 at 16.07), J13 PMOD1 (pin 1 at y 51.63, pin 6 at 38.93)
    for (nm, ya, yb) in (('J14 PMOD2', 3.37, 16.07), ('J13 PMOD1', 38.93, 51.63)):
        b.append('<rect x="0" y="%s" width="8.2" height="%s" fill="#141414" stroke="#000" stroke-width="0.2"/>' % (f(ya - 1.9), f(yb - ya + 3.8)))
        b.append(txt(10.0, ya + 0.5, nm + ' (not used)', 1.2, 'start', 'Droid Sans', '#ffffff'))
    # J1 / J2 male headers
    for (row_a, row_b, nm, fn) in ((J1_OUT, J1_IN, 'J1', j1_xy), (J2_IN, J2_OUT, 'J2', j2_xy)):
        b.append('<rect x="%s" y="%s" width="%s" height="%s" fill="#101010" stroke="#000" stroke-width="0.2"/>'
                 % (f(HX0 - 1.4), f(row_a - 1.4), f(HX1 - HX0 + 2.8), f(row_b - row_a + 2.8)))
    for n in range(1, 41):
        x, y = j1_xy(n)
        b.append('<rect id="connector%dpin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (n - 1, f(x - 0.5), f(y - 0.5)))
    for n in range(1, 41):
        x, y = j2_xy(n)
        b.append('<rect id="connector%dpin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (n + 39, f(x - 0.5), f(y - 0.5)))
    x, y = j1_xy(1)
    b.append('<rect x="%s" y="%s" width="1.7" height="1.7" fill="none" stroke="#ffffff" stroke-width="0.25"/>' % (f(x - 0.85), f(y - 0.85)))
    b.append(txt(x + 1.6, y - 1.7, 'J1 pin 1', 1.1, 'middle', 'Droid Sans', '#ffffff'))
    b.append(txt(HX0 + (HX1 - HX0) / 2, J1_OUT - 2.2, 'J1 (2x20 male, unused)', 1.3, 'middle', 'Droid Sans', '#ffffff'))
    x, y = j2_xy(1)
    b.append('<rect x="%s" y="%s" width="1.7" height="1.7" fill="none" stroke="#ffffff" stroke-width="0.25"/>' % (f(x - 0.85), f(y - 0.85)))
    b.append(txt(x - 1.0, y + 3.0, 'J2 pin 1', 1.1, 'start', 'Droid Sans', '#ffffff'))
    b.append(txt(HX0 + (HX1 - HX0) / 2, J2_OUT + 3.2, 'J2 (2x20 male)', 1.3, 'middle', 'Droid Sans', '#ffffff'))
    for n, nm in ((J2_VCC, 'VCC'), (J2_GND, 'GND'), (J2_PD2, 'PD2'), (J2_PD1, 'PD1'), (J2_PD0, 'PD0'), (J2_GAS, 'P41')):
        x, y = j2_xy(n)
        b.append(txt(x, (y - 1.4) if n % 2 == 0 else (y + 2.3), nm, 0.9, 'middle', 'Droid Sans', '#ffe680'))
    bb = svg_mm(W, H, ''.join(b), 'breadboard')
    j1l, j1r = sock_labels(1)
    j2l, j2r = sock_labels(2)
    sc = sch_boxes([(0, 'FPB1 J1 (male)', [(i, 'J1-%s' % s.split()[0]) for i, s in j1l], [(i, 'J1-%s' % s.split()[0]) for i, s in j1r], 1000),
                    (1200, 'FPB1 J2 (male)', [(i + 40, 'J2-%s' % s) for i, s in j2l], [(i + 40, 'J2-%s' % s) for i, s in j2r], 1700),
                    (3100, 'FPB1 J7', [(80, 'J7-3 5V')], [], 700)])
    PW, PH = 34.0, 2.0
    pc = pcb_svg(PW, PH, txt(0.0, 1.2, 'FPB-RX140 v1 (reference only, not part of the shield PCB)', 0.8, 'start'), [])
    fz = fzp_text(mod, 'Renesas FPB-RX140 v1 (J1 / J2 breakout headers)', 'FPB',
                  [('family', 'development board'), ('mcu', 'RX140 (R5F51406)'), ('connector', 'J1, J2 = 2x20 male, 2.54 mm')],
                  ['Renesas', 'RX140', 'FPB-RX140'],
                  'Renesas FPB-RX140 v1 (95 x 55 mm). Connectors: J1 (connector0..39 = pins 1..40) and J2 (connector40..79 = pins 1..40), the 2x20 '
                  'male breakout headers; positions from the user manual Fig. 7 (J1 pin 1 right end of the outer row, J2 pin 1 left end of the outer row; '
                  'outer = odd, inner = even pins). Arduino headers, Pmods, USB, MCU, J7 are drawn for orientation only (approximate). '
                  'J7 pin 3 (connector80) = 5 V, used by a wire to the shield J4 (breadboard view). J2 pin identity (VCC 8, GND 10, PD2 24, PD1 25, PD0 26, P41/AN001 33) is inferred and must be verified with a meter.',
                  pins, ctype='male', pcb=False)
    return write_custom('FPB_RX140.fzpz', mod, fz, bb, sc, pc)


def build_socket(which):
    """Shield female 2x20 socket (underside): connector n-1 = pin n; pads at the header positions of the FPB."""
    mod = 'Shield_socket_2x20_J%d_5e8a1c3b7d2f4a90b6c40%03d_1' % (which, which)
    xy = j1_xy if which == 1 else j2_xy
    pins = sock_pins(which)
    ya, yb = (J1_OUT, J1_IN) if which == 1 else (J2_IN, J2_OUT)
    fb = Frame(HX0 - 1.8, ya - 1.8, HX1 - HX0 + 3.6, yb - ya + 3.6)
    pop = SB_J1_POP if which == 1 else SB_J2_POP
    b = []
    # breadboard view (copper side up): only the FITTED pins are drawn (female socket pieces cut from a 1x40 header, body on the underside)
    for n in range(1, 41):
        px, py = fb.p(*xy(n))
        if n in pop:
            b.append('<rect x="%s" y="%s" width="2.54" height="2.54" fill="#111111" fill-opacity="0.80" stroke="#000" stroke-width="0.15"/>' % (f(px - 1.27), f(py - 1.27)))
            b.append('<rect id="connector%dpin" x="%s" y="%s" width="1.0" height="1.0" fill="#e8e8e8" stroke="#777" stroke-width="0.1"/>' % (n - 1, f(px - 0.5), f(py - 0.5)))
            b.append(txt(px, py + (-1.45 if xy(n)[1] == min(ya, yb) else 2.05), str(n), 0.7, 'middle', 'Droid Sans', '#000000'))
        else:
            b.append('<rect id="connector%dpin" x="%s" y="%s" width="1.0" height="1.0" fill="none" stroke="none"/>' % (n - 1, f(px - 0.5), f(py - 0.5)))
    bb = svg_mm(fb.w, fb.h, ''.join(b), 'breadboard')
    left, right = sock_labels(which)
    sc = sch_box('J%d shield socket 2x20' % which, left, right, w=1700 if which == 2 else 1400, label_size=40)
    fp = FRAME_J1 if which == 1 else FRAME_J2
    s = []
    bx0, by0 = fp.p(HX0 - 1.7, ya - 1.7)
    s.append('<rect x="%s" y="%s" width="%s" height="%s" fill="none" stroke="#000000" stroke-width="0.2"/>' % (f(bx0), f(by0), f(HX1 - HX0 + 3.4), f(yb - ya + 3.4)))
    px, py = fp.p(*xy(1))
    s.append('<rect x="%s" y="%s" width="2.1" height="2.1" fill="none" stroke="#000000" stroke-width="0.25"/>' % (f(px - 1.05), f(py - 1.05)))
    if which == 1:
        s.append(txt(px, py - 2.1, 'J1 pin 1', 0.8, 'middle'))
        s.append(txt(*fp.p(HX0 + 3.0, J1_IN + 2.2), s='J1 (FPB header; no connections on the PCB, stripboard: P17 SDA / P16 SCL inferred)', size=0.8, anchor='start'))
        s.append(txt(*fp.p(SX0 + SW / 2, SY0 + 1.0), s='FPB-RX140 study room node shield v1  2026-12-19', size=0.9, anchor='middle'))
        s.append(txt(*fp.p(SX0 + SW / 2 + 4.0, 15.0), s='Study room node', size=1.8, anchor='middle'))
        s.append(txt(*fp.p(SX0 + SW / 2 + 4.0, 17.6), s='R1 10k / R2 20k: MQ AO (5 V) -> GAS_AN (3.3 V max) -> J2-33 P41/AN001', size=0.8, anchor='middle'))
    else:
        s.append(txt(px, py + 2.6, 'J2 pin 1', 0.8, 'middle'))
        s.append(txt(*fp.p(HX0 + 4.5, J2_OUT + 2.0), s='J2: VCC 8, GND 10, PD2 24, PD1 25, PD0 26, P41/AN001 33', size=0.6, anchor='start'))
        s.append(txt(*fp.p(SX0 + SW - 2.0, SY0 + SH - 0.8), s='J7 must be 1-2 (3.3 V)', size=1.0, anchor='end'))
    pads = [(n - 1, *fp.p(*xy(n))) for n in range(1, 41)]
    pc = pcb_svg(fp.w, fp.h, ''.join(s), pads)
    fz = fzp_text(mod, 'Shield socket 2x20 female 2.54 mm (J%d, underside)' % which, 'J',
                  [('family', 'socket'), ('pins', '40'), ('pitch', '2.54 mm'), ('form', 'female 2x20, underside')],
                  ['socket', 'shield', 'FPB-RX140'],
                  '2x20 female socket under the shield; mates with the FPB-RX140 male breakout header J%d. Pin %d at the %s end of the outer row; outer row = odd '
                  'pins, inner row = even pins. Pads are at the same (x, y) as the header pins in the top view (no mirroring).%s' % (
                      which, 1, 'RIGHT' if which == 1 else 'LEFT',
                      ' J2 pin identity is inferred (VCC 8, GND 10, PD2 24, PD1 25, PD0 26, P41/AN001 33).' if which == 2 else ' No connections on the PCB; stripboard version: pins %d (P17 SDA) and %d (P16 SCL) carry the TSL2591 I2C (INFERRED, verify by continuity to Arduino J10-9 / J10-10).' % (J1_SDA, J1_SCL)),
                  pins, ctype='female')
    return write_custom('Shield_socket_2x20_J%d.fzpz' % which, mod, fz, bb, sc, pc)


def esp_parts(kind):
    """kind 'socket' (U1, used in the sketch) or 'module' (library part). Breadboard view = the module seen from the top."""
    if kind == 'socket':
        mod, fname, ttl, lab = 'ESP01S_socket_2x4_U1_7d3f2a68b1c94e05a8b60011_1', 'ESP01S_socket_2x4_U1.fzpz', 'ESP-01S socket 2x4 (U1)', 'U'
    else:
        mod, fname, ttl, lab = 'ESP01S_module_ESP8266_7d3f2a68b1c94e05a8b60012_1', 'ESP01S_module.fzpz', 'ESP-01S module (ESP8266)', 'M'
    pins = [('GND', 'ground'), ('GPIO2', 'GPIO2, not connected (on-board pull-up, must be high at boot)'),
            ('GPIO0', 'GPIO0, not connected (on-board pull-up, high = normal boot)'),
            ('RXD', 'UART RX of the ESP8266, driven by the RX140 TXD6 (PD0, J2 pin 26)'),
            ('TXD', 'UART TX of the ESP8266, to the RX140 RXD6 (PD1, J2 pin 25)'),
            ('EN', 'CH_PD/EN, tied to 3V3'),
            ('RST', 'reset, active low, driven by PD2 (J2 pin 24)'),
            ('3V3', '3.3 V supply (never 5 V)')]
    # breadboard view = COPPER side looking down: the module hangs UNDER the board (dashed), antenna up, header at the bottom end.
    # Seen from this side the pinout is mirrored (strips 6..9 left to right: RXD/3V3, GPIO0/RST, GPIO2/EN, GND/TXD; top row r10, bottom row r11)
    xc = (sb_x(6) + sb_x(9)) / 2
    y_edge = sb_y(11) + ESP_EDGE
    ytop = y_edge - ESP_MOD_W
    fm = Frame(xc - ESP_MOD_H / 2 - 0.5, ytop - 0.5, ESP_MOD_H + 1.0, ESP_MOD_W + 1.0)
    bx0, by0 = fm.p(xc - ESP_MOD_H / 2, ytop)
    zig = ' '.join('%s,%s' % (f(bx0 + 2.2 + (0 if i % 2 == 0 else 3.4)), f(by0 + 0.6 + 0.9 * i)) for i in range(9))
    bb = ['<rect x="%s" y="%s" width="%s" height="%s" fill="#0d3b66" fill-opacity="0.25" stroke="#0d3b66" stroke-width="0.25" stroke-dasharray="1.0,0.6"/>'
          % (f(bx0), f(by0), f(ESP_MOD_H), f(ESP_MOD_W)),
          '<polyline points="%s" fill="none" stroke="#b08a10" stroke-width="0.5" stroke-opacity="0.7"/>' % zig,
          txt(bx0 + ESP_MOD_H / 2, by0 + 10.5, '%s1 ESP-01S' % lab, 1.1, 'middle', 'Droid Sans', '#0d3b66'),
          txt(bx0 + ESP_MOD_H / 2, by0 + 12.0, '(hangs UNDER the board,', 0.8, 'middle', 'Droid Sans', '#0d3b66'),
          txt(bx0 + ESP_MOD_H / 2, by0 + 13.0, 'antenna up; copper-side view)', 0.8, 'middle', 'Droid Sans', '#0d3b66'),
          '<rect x="%s" y="%s" width="%s" height="%s" fill="#111111" fill-opacity="0.80" stroke="#000" stroke-width="0.15"/>'
          % (f(fm.p(sb_x(6) - 1.27, 0)[0]), f(fm.p(0, sb_y(10) - 1.27)[1]), f(sb_x(9) - sb_x(6) + 2.54), f(2 * PITCH))]
    for i, (nm, _) in enumerate(pins):
        sx_, sr_ = ESP_HOLES[nm]
        x, y = fm.p(sb_x(sx_), sb_y(sr_))
        bb.append('<rect id="connector%dpin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (i, f(x - 0.5), f(y - 0.5)))
        bb.append(txt(x, y + (-1.45 if sr_ == 10 else 2.0), nm, 0.6, 'middle', 'Droid Sans', '#ffffff' if False else '#0d3b66'))
    fm_ = fm
    bbs = svg_mm(fm.w, fm.h, ''.join(bb), 'breadboard')
    sc = sch_box('%s1 ESP-01S' % lab, [(7, '3V3'), (5, 'EN'), (0, 'GND')],
                 [(3, 'RXD'), (4, 'TXD'), (6, 'RST'), (2, 'GPIO0'), (1, 'GPIO2')], w=1400)
    fr = FRAME_U1
    mx0, my0 = fr.p(ESP_MOD[0], ESP_MOD[1])
    ax0, ay0 = fr.p(ANT_KEEPOUT[0], ANT_KEEPOUT[1])
    ax1, ay1 = fr.p(ANT_KEEPOUT[2], ANT_KEEPOUT[3])
    sx_edge = fr.p(SX0, 0)[0]
    silk = ('<rect x="%s" y="%s" width="%s" height="%s" fill="none" stroke="#000000" stroke-width="0.2"/>' % (f(mx0), f(my0), f(ESP_MOD_W), f(ESP_MOD_H))
            + '<rect x="%s" y="%s" width="%s" height="%s" fill="none" stroke="#000000" stroke-width="0.15" stroke-dasharray="0.8,0.6"/>' % (f(ax0), f(ay0), f(ax1 - ax0), f(ay1 - ay0))
            + '<path d="M%s,%s L%s,%s M%s,%s L%s,%s" stroke="#000000" stroke-width="0.15"/>' % (f(ax0), f(ay0), f(ax1), f(ay1), f(ax0), f(ay1), f(ax1), f(ay0))
            + txt((ax0 + ax1) / 2, (ay0 + ay1) / 2 - 1.5, 'NO COPPER', 0.9) + txt((ax0 + ax1) / 2, (ay0 + ay1) / 2 - 0.3, 'ANTENNA', 0.9)
            + '<path d="M%s,%s L%s,%s" stroke="#000000" stroke-width="0.3"/>' % (f(sx_edge), f(ay0), f(sx_edge), f(ay1))
            + txt(sx_edge + 0.4, ay0 + 1.0, 'board edge', 0.6, 'start')
            + txt(*fr.p(ESP_XO + 0.5, ESP_MOD[1] + 1.0), s='%s1 ESP-01S (2x4 socket, TOP side, antenna left)' % lab, size=0.7, anchor='end')
            + '<rect x="%s" y="%s" width="1.9" height="1.9" fill="none" stroke="#000000" stroke-width="0.2"/>' % (f(fr.p(ESP_XI, ESP_ROWS[0])[0] - 0.95), f(fr.p(ESP_XI, ESP_ROWS[0])[1] - 0.95)))
    pads = [(i, *fr.p(*esp_xy(nm))) for i, (nm, _) in enumerate(pins)]
    pc = pcb_svg(fr.w, fr.h, silk, pads)
    fz = fzp_text(mod, ttl, lab, [('family', 'wifi module socket' if kind == 'socket' else 'wifi module'), ('pins', '8'), ('pitch', '2.54 mm')],
                  ['ESP-01S', 'ESP8266', 'socket' if kind == 'socket' else 'module'],
                  '%s for an ESP-01S (ESP8266, AT firmware). Top view with the PCB antenna on the left: inner column (towards the antenna) '
                  'RXD GPIO0 GPIO2 GND, outer column (module edge) 3V3 RST EN TXD, top to bottom. Rows across the 2.54 mm gap pair up '
                  'RXD-3V3, GPIO0-RST, GPIO2-EN, GND-TXD. Breadboard view: the module seen from the top, pins at the socket pads.'
                  % ('2x4 female 2.54 mm socket' if kind == 'socket' else 'ESP-01S module, 2x4 pin header 2.54 mm'),
                  pins, ctype='female' if kind == 'socket' else 'male')
    return write_custom(fname, mod, fz, bbs, sc, pc)


def cap_part(k, value, volt, d_mm, ceramic, label):
    mod = 'Cap_%s_C%d_4c7e1b92a5d64e38b0f3%04d_1' % (value.replace(' ', '').replace('.', 'p'), k, k)
    pins = [('+', 'capacitor plus (long lead)' if not ceramic else 'pin 1 (no polarity), on 3V3'),
            ('-', 'capacitor minus (stripe)' if not ceramic else 'pin 2 (no polarity), on GND')]
    bw = 7.0
    cx, cy = bw / 2, bw / 2 + 0.6
    if ceramic:
        body = ('<rect x="%s" y="%s" width="4.4" height="4.0" rx="1.2" fill="#d98a1e" stroke="#8a5a10" stroke-width="0.15"/>' % (f(cx - 2.2), f(cy - 2.0))
                + txt(cx + 1.5, cy + 0.4, value, 0.8, 'middle', 'Droid Sans'))
        ttl = '%s ceramic capacitor, THT 2.54 mm (C%d)' % (value, k)
        props = [('family', 'capacitor'), ('capacitance', value), ('package', 'THT ceramic, 2.54 mm pitch')]
        desc = '%s ceramic decoupling capacitor, THT, 2.54 mm lead pitch (no polarity). Close to the ESP-01S 3V3 pin.' % value
        tags = ['capacitor', 'ceramic']
    else:
        body = ('<circle cx="%s" cy="%s" r="%s" fill="#1c3f7a" stroke="#0d2a50" stroke-width="0.15"/>' % (f(cx), f(cy), f(d_mm / 2))
                + '<rect x="%s" y="%s" width="0.9" height="%s" fill="#c8c8c8" opacity="0.85"/>' % (f(cx + d_mm / 2 - 1.4), f(cy - 1.8), f(3.6))
                + txt(cx - 0.4, cy + 0.4, '100-470u', 0.8, 'middle', 'Droid Sans', '#ffffff'))
        ttl = '%s %s radial electrolytic (C%d)' % (value, volt, k)
        props = [('family', 'capacitor'), ('capacitance', value), ('voltage', volt), ('package', 'THT radial, 2.5/2.54 mm pitch')]
        desc = ('%s, %s radial electrolytic (THT, lead pitch 2.5/2.54 mm, diameter %.1f mm, at most 7 mm tall so it fits under the ESP-01S '
                'module on the 8.5 mm socket). Bulk capacitor for the ESP-01S 300-400 mA peaks.' % (value, volt, d_mm))
        tags = ['capacitor', 'electrolytic']
    bb = (body + txt(cx, cy - (d_mm / 2 if not ceramic else 2.0) - 0.5, 'C%d%s' % (k, '' if k == 3 else ' (optional)'), 0.8, 'middle', 'Droid Sans')
          + '<rect id="connector0pin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (f(cx - 1.27 - 0.5), f(cy - 0.5))
          + '<rect id="connector1pin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (f(cx + 1.27 - 0.5), f(cy - 0.5)))
    bbs = svg_mm(bw, bw, bb, 'breadboard')
    sc = sch_box('C%d %s' % (k, value), [(0, '+'), (1, '-')])
    pw = 8.4
    body_h = d_mm if not ceramic else 4.0
    oy = max(1.2, body_h / 2 - 1.27 + 0.6)
    ph = 2 * oy + PITCH + 1.6
    ox = pw / 2
    if ceramic:
        silk = ('<rect x="%s" y="%s" width="4.4" height="4.0" fill="none" stroke="#000000" stroke-width="0.2"/>' % (f(ox - 2.2), f(oy + 1.27 - 2.0)))
    else:
        silk = ('<circle cx="%s" cy="%s" r="%s" fill="none" stroke="#000000" stroke-width="0.2"/>' % (f(ox), f(oy + 1.27), f(d_mm / 2)))
    silk += txt(ox + 1.5, oy + 0.3, '+', 0.9) + txt(ox, oy + 1.27 + body_h / 2 + 1.0, label, 0.8)
    pc = pcb_svg(pw, ph, silk, [(0, ox, oy), (1, ox, oy + PITCH)])
    fz = fzp_text(mod, ttl, 'C', props, tags, desc, pins)
    return write_custom('Cap_C%d.fzpz' % k, mod, fz, bbs, sc, pc)


def pin_header(title, mod, fname, names, descs, ys, labels, silk_extra, frame, bb_pos):
    """Vertical male 1xN header at x = JX, pin 1 first in `ys`. Breadboard: black header body + gold pins."""
    n = len(names)
    fr = frame
    ymin, ymax = min(ys), max(ys)
    # breadboard view (copper side up): horizontal row of pins across the strips (body on the underside, long pins up)
    xs_ = [q[0] for q in bb_pos]
    fb_ = Frame(min(xs_) - 3.0, bb_pos[0][1] - 4.5, max(xs_) - min(xs_) + 6.0, 8.6)
    b = []
    bx0, by0 = fb_.p(min(xs_) - 1.27, bb_pos[0][1] - 1.27)
    b.append('<rect x="%s" y="%s" width="%s" height="2.54" fill="#101010" fill-opacity="0.85"/>' % (f(bx0), f(by0), f(max(xs_) - min(xs_) + 2.54)))
    for i, (px_, py_) in enumerate(bb_pos):
        x, yy = fb_.p(px_, py_)
        b.append('<rect id="connector%dpin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (i, f(x - 0.5), f(yy - 0.5)))
        b.append(txt(x, yy - 1.7, labels[i].replace(' n.c.', ''), 0.75, 'middle', 'Droid Sans', '#000000'))
    b.append(txt(fb_.p(min(xs_) - 1.27, 0)[0], fb_.p(0, bb_pos[0][1] + 3.6)[1], '%s %s (pin 1 at the right)' % (title, fname), 0.8, 'start', 'Droid Sans', '#000000'))
    bb = svg_mm(fb_.w, fb_.h, ''.join(b), 'breadboard')
    sc = sch_box('%s %s' % (title, fname), [(i, nm) for i, nm in enumerate(names)], w=900)
    s = []
    for i, y in enumerate(ys):
        x, yy = fr.p(JX, y)
        s.append(txt(x - 1.4, yy + 0.3, labels[i], 0.8, 'end'))
    s.append('<rect x="%s" y="%s" width="2.1" height="2.1" fill="none" stroke="#000000" stroke-width="0.25"/>' % (f(fr.p(JX, ys[0])[0] - 1.05), f(fr.p(JX, ys[0])[1] - 1.05)))
    s.append('<rect x="%s" y="%s" width="3.4" height="%s" fill="none" stroke="#000000" stroke-width="0.2"/>' % (f(fr.p(JX - 1.7, 0)[0]), f(fr.p(0, ymin - 1.7)[1]), f(ymax - ymin + 3.4)))
    s.append(silk_extra(fr))
    pads = [(i, *fr.p(JX, y)) for i, y in enumerate(ys)]
    pc = pcb_svg(fr.w, fr.h, ''.join(s), pads)
    fz = fzp_text(mod, '%s %s male header 2.54 mm (%s)' % (title, fname, 'x%d' % n), 'J',
                  [('family', 'header'), ('pins', str(n)), ('pitch', '2.54 mm'), ('form', 'male 1x%d, THT' % n)],
                  ['header', 'study room node'], '1x%d male pin header 2.54 mm, vertical column on the right of the shield. Pins (top to bottom on the PCB): %s.' % (n, ', '.join(names)),
                  [(nm, d) for nm, d in zip(names, descs)])
    return write_custom('Header_%s.fzpz' % title, mod, fz, bb, sc, pc)


def build_j3():
    fr = Frame(JX - 12.5, J3_Y[0] - 3.5, 15.5, J3_Y[-1] - J3_Y[0] + 8.0)

    def extra(fr):
        return (txt(*fr.p(JX + 2.4, J3_Y[-1] + 2.4), s='J3 MQ gas: VCC5 GND DO AO', size=0.8, anchor='end')
                + txt(*fr.p(JX + 2.4, J3_Y[-1] + 3.6), s='DO n.c.', size=0.8, anchor='end')
                + txt(*fr.p(JX + 2.4, J3_Y[0] - 1.9), s='MQ module (VCC5 = 5 V heater)', size=0.7, anchor='end'))
    return pin_header('J3', 'MQ_header_1x4_J3_6a2f9c1d3b784e05a9d10003_1', 'MQ',
                      ['VCC5', 'GND', 'DO', 'AO'],
                      ['MQ module VCC, 5 V heater supply (from J4)', 'ground', 'digital output, NOT connected (n.c.)',
                       'analog output 0..5 V, to R1 (divider to GAS_AN)'],
                      J3_Y, ['VCC5', 'GND', 'DO n.c.', 'AO'], extra, fr, [(sb_x(21 - i), sb_y(2)) for i in range(4)])


def build_j4():
    fr = Frame(JX - 12.5, J4_Y[0] - 3.5, 15.5, J4_Y[-1] - J4_Y[0] + 5.5)

    def extra(fr):
        return (txt(*fr.p(JX + 2.4, J4_Y[0] - 1.9), s='J4 5V IN (MQ heater)', size=0.8, anchor='end'))
    return pin_header('J4', '5V_IN_header_1x2_J4_6a2f9c1d3b784e05a9d10004_1', '5V_IN',
                      ['+5V', 'GND'],
                      ['5 V input for the MQ heater (about 150 mA): J7 pin 3, or Arduino J9-5 with E23 closed, or a USB 5 V supply',
                       'ground, common with the FPB'],
                      [J4_Y[1], J4_Y[0]], ['+5V', 'GND'], extra, fr, [(sb_x(21), sb_y(3)), (sb_x(20), sb_y(3))])


def res_part(k, value, nameA, nameB, descA, descB, colors, flip=False, vert=False):
    mod = 'Res_%s_R%d_4c7e1b92a5d64e38b0f3%04d_1' % (value, k, 100 + k)
    bw, bh = 12.0, 5.0
    cx, cy = bw / 2, bh / 2
    h = RPITCH / 2
    # breadboard view: horizontal (leads on two strips) or `vert` = standing ALONG a strip, leads 3 holes apart over a knife cut
    if vert:
        bbw_, bbh_ = 5.0, 12.0
        bcx, bcy = bbw_ / 2, bbh_ / 2
        body = ('<rect x="%s" y="%s" width="2.4" height="6.3" rx="0.8" fill="#d9c29a" stroke="#8a7440" stroke-width="0.15"/>' % (f(bcx - 1.2), f(bcy - 3.15))
                + ''.join('<rect x="%s" y="%s" width="2.4" height="0.5" fill="%s"/>' % (f(bcx - 1.2), f(bcy - 2.0 + 1.0 * i), c) for i, c in enumerate(colors))
                + '<rect x="%s" y="%s" width="0.3" height="%s" fill="#c8c8c8"/>' % (f(bcx - 0.15), f(bcy - h), f(RPITCH))
                + txt(bcx + 2.4, bcy + 0.3, 'R%d %s' % (k, value), 0.9, 'start', 'Droid Sans')
                + '<rect id="connector0pin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (f(bcx - 0.5), f(bcy - h - 0.5))
                + '<rect id="connector1pin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (f(bcx - 0.5), f(bcy + h - 0.5)))
        bb = svg_mm(bbw_ + 6.0, bbh_, body, 'breadboard')
    else:
        body = ('<rect x="%s" y="%s" width="6.3" height="2.4" rx="0.8" fill="#d9c29a" stroke="#8a7440" stroke-width="0.15"/>' % (f(cx - 3.15), f(cy - 1.2))
                + ''.join('<rect x="%s" y="%s" width="0.5" height="2.4" fill="%s"/>' % (f(cx - 2.0 + 1.0 * i), f(cy - 1.2), c) for i, c in enumerate(colors))
                + '<rect x="%s" y="%s" width="%s" height="0.3" fill="#c8c8c8"/>' % (f(cx - h), f(cy - 0.15), f(RPITCH))
                + txt(cx, cy - 1.8, 'R%d %s' % (k, value), 0.9, 'middle', 'Droid Sans')
                + '<rect id="connector0pin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (f(cx + (h if flip else -h) - 0.5), f(cy - 0.5))
                + '<rect id="connector1pin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (f(cx + (-h if flip else h) - 0.5), f(cy - 0.5)))
        bb = svg_mm(bw, bh, body, 'breadboard')
    sc = sch_box('R%d %s' % (k, value), [(0, nameA)], [(1, nameB)], w=1400)
    silk = ('<rect x="%s" y="%s" width="6.3" height="2.4" fill="none" stroke="#000000" stroke-width="0.2"/>' % (f(cx - 3.15), f(cy - 1.2))
            + txt(cx, cy + 2.3, 'R%d %s' % (k, value), 0.8))
    pc = pcb_svg(bw, bh, silk, [(0, cx + h, cy), (1, cx - h, cy)] if flip else [(0, cx - h, cy), (1, cx + h, cy)])
    fz = fzp_text(mod, '%s resistor 0.25 W THT axial, %s pitch (R%d)' % (value, '7.62 mm', k), 'R',
                  [('family', 'resistor'), ('resistance', value), ('package', 'THT axial 0.25 W, 7.62 mm pitch')],
                  ['resistor', 'divider'], 'MQ analog output divider resistor %s (R1 10k + R2 20k: 5 V -> 3.33 V).' % value,
                  [(nameA, descA), (nameB, descB)])
    return write_custom('Res_R%d.fzpz' % k, mod, fz, bb, sc, pc)


def cap_h_part(k, value):
    mod = 'Cap_%s_C%d_4c7e1b92a5d64e38b0f3%04d_1' % (value.replace(' ', ''), k, 100 + k)
    bw, bh = 7.0, 6.0
    cx, cy = bw / 2, bh / 2
    h = PITCH / 2
    bb = ('<rect x="%s" y="%s" width="4.4" height="4.0" rx="1.2" fill="#d98a1e" stroke="#8a5a10" stroke-width="0.15"/>' % (f(cx - 2.2), f(cy - 2.0))
          + txt(cx, cy + 0.3, value, 0.8, 'middle', 'Droid Sans') + txt(cx, 0.9, 'C%d' % k, 0.9, 'middle', 'Droid Sans')
          + '<rect id="connector0pin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (f(cx - h - 0.5), f(cy + 2.3 - 0.5))
          + '<rect id="connector1pin" x="%s" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (f(cx + h - 0.5), f(cy + 2.3 - 0.5)))
    bb = svg_mm(bw, bh, bb, 'breadboard')
    sc = sch_box('C%d %s' % (k, value), [(0, 'GAS_AN'), (1, 'GND')])
    silk = ('<rect x="%s" y="%s" width="4.4" height="3.0" fill="none" stroke="#000000" stroke-width="0.2"/>' % (f(cx - 2.2), f(cy - 3.0))
            + txt(cx, cy - 3.3, 'C%d %s' % (k, value), 0.8))
    pc = pcb_svg(bw, bh, silk, [(0, cx - h, cy), (1, cx + h, cy)])
    fz = fzp_text(mod, '%s ceramic capacitor, THT 2.54 mm (C%d)' % (value, k), 'C',
                  [('family', 'capacitor'), ('capacitance', value), ('package', 'THT ceramic, 2.54 mm pitch')],
                  ['capacitor', 'ceramic'], '%s ceramic filter capacitor GAS_AN to GND (optional), THT, 2.54 mm pitch.' % value,
                  [('GAS_AN', 'pin 1 (no polarity), on GAS_AN'), ('GND', 'pin 2 (no polarity), on GND')])
    return write_custom('Cap_C%d.fzpz' % k, mod, fz, bb, sc, pc)


def build_mq():
    """Generic MQ-series gas sensor module (breadboard drawing only): round sensor can + 4-pin header, left edge."""
    mod = 'MQ_gas_sensor_module_generic_6a2f9c1d3b784e05a9d10005_1'
    names = ['VCC', 'GND', 'DO', 'AO']
    descs = ['5 V supply (heater about 150 mA)', 'ground', 'digital output (comparator, n.c. on the shield)', 'analog output 0..5 V']
    w, h = 36.0, 20.0
    b = ['<rect x="2.0" y="0" width="34" height="20" rx="1" fill="#1b4a8c" stroke="#0c2a52" stroke-width="0.3"/>',
         '<circle cx="21" cy="10" r="7.5" fill="#b8b8b8" stroke="#707070" stroke-width="0.4"/>',
         '<circle cx="21" cy="10" r="5.6" fill="#8d8d8d" stroke="#606060" stroke-width="0.3"/>',
         '<circle cx="21" cy="10" r="1.2" fill="#d8d8d8"/>',
         '<circle cx="30.5" cy="3.5" r="1.2" fill="#d4af37"/>',
         '<rect x="26.0" y="14.5" width="6" height="4" fill="#3f78c4" stroke="#0c2a52" stroke-width="0.2"/>',
         txt(21, 19.2, 'MQ-2 gas sensor module (generic)', 0.9, 'middle', 'Droid Sans', '#ffffff'),
         '<rect x="0" y="3.2" width="2.2" height="%s" fill="#101010"/>' % f(2.54 * 3 + 3.0)]
    for i, nm in enumerate(names):
        y = 4.7 + 2.54 * (3 - i)     # drawn AO (top) .. VCC (bottom) so that the wires to J3 do not cross
        b.append('<rect id="connector%dpin" x="0.5" y="%s" width="1.0" height="1.0" fill="#d4af37"/>' % (i, f(y - 0.5)))
        b.append(txt(4.2, y + 0.3, nm, 0.9, 'start', 'Droid Sans', '#ffffff'))
    bb = svg_mm(w, h, ''.join(b), 'breadboard')
    sc = sch_box('MQ gas module', [(i, nm) for i, nm in enumerate(names)], w=1100)
    pc = pcb_svg(34.0, 2.0, txt(0.0, 1.2, 'MQ module (off-board, wired to J3, not part of the shield PCB)', 0.8, 'start'), [])
    fz = fzp_text(mod, 'MQ-2 gas sensor module (generic MQ-x, 4 pin)', 'MQ',
                  [('family', 'gas sensor'), ('pins', '4')], ['MQ', 'gas', 'sensor'],
                  'Generic MQ-x gas sensor breakout: pins VCC (5 V, heater about 150 mA), GND, DO (comparator), AO (analog 0..5 V). '
                  'Breadboard drawing only; wired to the shield header J3. Not a certified alarm.', list(zip(names, descs)), pcb=False)
    return write_custom('MQ_module.fzpz', mod, fz, bb, sc, pc)


TSL_ID = 'Adafruit_TSL2591_flat_study_room_a7c3e1d94b2f4a60b8d50013_1'
TSL_SRC = 'Adafruit_TSL2591_header_only_3b9d0e6a7f2c4c18b5a1e94d2c7f6a05_1'


def build_tsl():
    """Adafruit TSL2591 breakout (PID 1980), derived from the header-only part of the nRF project (parts/src, Adafruit Fritzing library, CC BY-SA 3.0).
    Here: breadboard + schematic only (no PCB copper: the routed PCB version carries no light sensor); connector 3.3V renamed 3Vo.
    Top view, flat: header on the south edge, left to right VIN 3Vo GND SCL SDA INT; body 25.4 x 17.78 mm north of the pad row."""
    import xml.etree.ElementTree as ET
    with zipfile.ZipFile(os.path.join(PARTS, 'src', 'Adafruit_TSL2591_header_only.fzpz')) as z:
        src = {n.replace(TSL_SRC, TSL_ID): z.read(n).decode('utf-8').replace(TSL_SRC, TSL_ID) for n in z.namelist()}
    fzn = [k for k in src if k.startswith('part.')][0]
    r = ET.fromstring(src[fzn].encode('utf-8'))
    r.find('title').text = 'Adafruit TSL2591 light sensor (1x6 header, flat, face up)'
    r.find('description').text = ('Adafruit TSL2591 high dynamic range light sensor (PID 1980), derived from the Adafruit Fritzing part (github.com/adafruit/Fritzing-Library, '
                                  'CC BY-SA 3.0). Only the 1x6 0.1in header is a connector (VIN, 3Vo, GND, SCL, SDA, INT). Mounted FLAT, face up, sensor window unobstructed; '
                                  'top view left to right VIN 3Vo GND SCL SDA INT. I2C address 0x29, own 10k pull-ups, own 3.3 V regulator (3Vo output, do not connect). '
                                  'Breadboard and schematic views only (no PCB footprint in this sketch).')
    r.find('views').remove(r.find('views').find('pcbView'))     # no PCB view: the routed PCB version carries no light sensor
    for c in r.find('connectors'):
        if c.get('name') == '3.3V':
            c.set('name', '3Vo')
            c.find('description').text = '3Vo (regulator output of the breakout, leave open)'
        v = c.find('views')
        if v.find('pcbView') is not None:
            v.remove(v.find('pcbView'))
    fzp = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(r, encoding='unicode')
    del src[[k for k in src if k.startswith('svg.pcb.')][0]]
    src[fzn] = fzp
    write_fzpz('Adafruit_TSL2591.fzpz', src)
    return src


def build_stripboard():
    """Stripboard piece SB_STRIPS x SB_ROWS (breadboard view only): copper strips run vertically; every hole is a connector;
    a bus per strip segment (the segments are what is left after the knife cuts SB_CUTS)."""
    mod = 'Stripboard_%dx%d_vertical_strips_6a2f9c1d3b784e05a9d10007_1' % (SB_STRIPS, SB_ROWS)
    fr = Frame(sb_x(0) - PITCH / 2 - 4.0, sb_y(0) - PITCH / 2 - 3.2, SB_STRIPS * PITCH + 8.0, SB_ROWS * PITCH + 6.4)
    b = ['<rect x="%s" y="%s" width="%s" height="%s" rx="0.8" fill="#c9b27a" fill-opacity="0.58" stroke="#7a6a3a" stroke-width="0.3"/>'
         % (f(fr.p(sb_x(0) - PITCH / 2, 0)[0]), f(fr.p(0, sb_y(0) - PITCH / 2)[1]), f(SB_STRIPS * PITCH), f(SB_ROWS * PITCH))]
    segs = sb_segments()
    for sg in segs:        # copper segments (bright), cuts leave a gap
        (s0, r0), (s1, r1) = sg[0], sg[-1]
        x, y0 = fr.p(sb_x(s0), sb_y(r0) - (PITCH / 2 if r0 == 0 else PITCH / 2 - 0.45))
        _, y1 = fr.p(sb_x(s0), sb_y(r1) + (PITCH / 2 if r1 == SB_ROWS - 1 else PITCH / 2 - 0.45))
        b.append('<rect x="%s" y="%s" width="1.9" height="%s" fill="#d8a24a" fill-opacity="0.85"/>' % (f(x - 0.95), f(y0), f(y1 - y0)))
    for (s_, r_) in SB_CUTS:   # knife cut marks between hole r and r+1
        x, y = fr.p(sb_x(s_), sb_y(r_) + PITCH / 2)
        b.append('<path d="M%s,%s L%s,%s M%s,%s L%s,%s" stroke="#e00000" stroke-width="0.35"/>' % (f(x - 1.1), f(y - 0.7), f(x + 1.1), f(y + 0.7), f(x - 1.1), f(y + 0.7), f(x + 1.1), f(y - 0.7)))
    pins, cons = [], []
    for s_ in range(SB_STRIPS):
        for r_ in range(SB_ROWS):
            x, y = fr.p(sb_x(s_), sb_y(r_))
            b.append('<circle cx="%s" cy="%s" r="0.55" fill="#3a2a10"/>' % (f(x), f(y)))
            b.append('<rect id="%spin" x="%s" y="%s" width="0.9" height="0.9" fill="#3a2a10" fill-opacity="0.25"/>' % (sb_cid(s_, r_), f(x - 0.45), f(y - 0.45)))
            pins.append((hole_name(s_, r_), 'hole %s (strip %s, hole %d)' % (hole_name(s_, r_), chr(65 + s_), r_ + 1)))
    for s_ in range(SB_STRIPS):
        x, y = fr.p(sb_x(s_), sb_y(0) - PITCH / 2 - 0.7)
        b.append(txt(x, y, chr(65 + s_), 0.9, 'middle', 'Droid Sans', '#222222'))
        if 1 <= s_ <= 20:
            b.append(txt(x, fr.p(0, sb_y(0) - PITCH / 2 - 1.9)[1], 'J2c%d' % s_, 0.5, 'middle', 'Droid Sans', '#555555'))
    for r_ in range(SB_ROWS):
        x, y = fr.p(sb_x(0) - PITCH / 2 - 1.2, sb_y(r_) + 0.3)
        b.append(txt(x, y, str(r_ + 1), 0.8, 'end', 'Droid Sans', '#222222'))
    b.append(txt(*fr.p(sb_x(0) - PITCH / 2, sb_y(SB_ROWS - 1) + PITCH / 2 + 1.6), s='Stripboard %d strips x %d holes (cut from the %d x %d stock board). COPPER side up, strips vertical, red X = knife cut.'
                 % (SB_STRIPS, SB_ROWS, SB_STOCK[0], SB_STOCK[1]), size=0.9, anchor='start', font='Droid Sans'))
    bb = svg_mm(fr.w, fr.h, ''.join(b), 'breadboard')
    # fzp: breadboard view only, one bus per strip segment
    o = ['<?xml version="1.0" encoding="UTF-8"?>',
         '<module fritzingVersion="0.9.3b" moduleId="%s">' % mod, ' <version>1</version>', ' <author>%s</author>' % AUTHOR,
         ' <title>Stripboard %dx%d (vertical strips, cut)</title>' % (SB_STRIPS, SB_ROWS), ' <label>SB</label>', ' <date>%s</date>' % DATE,
         ' <tags><tag>stripboard</tag><tag>veroboard</tag></tags>',
         ' <properties><property name="family">stripboard</property><property name="strips">%d</property><property name="rows">%d</property></properties>' % (SB_STRIPS, SB_ROWS),
         ' <description>Stripboard piece, %d vertical copper strips x %d holes, 2.54 mm. Holes are connectors; the buses are the strip segments left after the knife cuts %s.</description>'
         % (SB_STRIPS, SB_ROWS, escape(', '.join('%s|%s' % (hole_name(s_, r_), hole_name(s_, r_ + 1)) for s_, r_ in SB_CUTS))),
         ' <views>', '  <iconView><layers image="icon/%s_icon.svg"><layer layerId="icon"/></layers></iconView>' % mod,
         '  <breadboardView><layers image="breadboard/%s_breadboard.svg"><layer layerId="breadboard"/></layers></breadboardView>' % mod,
         ' </views>', ' <connectors>']
    for s_ in range(SB_STRIPS):
        for r_ in range(SB_ROWS):
            o += ['  <connector id="%s" name="%s" type="female">' % (sb_cid(s_, r_), hole_name(s_, r_)),
                  '   <description>strip %s hole %d</description>' % (chr(65 + s_), r_ + 1), '   <views>',
                  '    <breadboardView><p layer="breadboard" svgId="%spin"/></breadboardView>' % sb_cid(s_, r_), '   </views>', '  </connector>']
    o += [' </connectors>', ' <buses>']
    for k, sg in enumerate(segs):
        if len(sg) > 1:
            o.append('  <bus id="seg%d">%s</bus>' % (k, ''.join('<nodeMember connectorId="%s"/>' % sb_cid(*h) for h in sg)))
    o += [' </buses>', '</module>']
    files = {'part.%s.fzp' % mod: '\n'.join(o), 'svg.breadboard.%s_breadboard.svg' % mod: bb,
             'svg.icon.%s_icon.svg' % mod: bb.replace('<g id="breadboard">', '<g id="icon">')}
    return write_fzpz('Stripboard.fzpz', files)


# =============================================================================================
# 3. Layout + connectivity
# =============================================================================================
MOUNT_HOLES = ()
HOLE_D = 3.2
VIA_HOLE, VIA_RING = 0.4, 0.3
VIAS = {}
PART_LINKS = []          # (partA, cidA, partB, cidB): breadboard-layer plug links between two parts
BB_POS_IN = (0.0, 0.0)
SIG_MILS, PWR_MILS = 0.3 / 0.0254, 0.6 / 0.0254


def main():
    os.makedirs(PARTS, exist_ok=True)
    FPB = Part(build_fpb(), 'FPB1')
    J1 = Part(build_socket(1), 'J1')
    J2 = Part(build_socket(2), 'J2')
    U1 = Part(esp_parts('socket'), 'U1')
    esp_parts('module')                       # library part, not used in the sketch
    C1 = Part(cap_part(1, '100 uF', '10 V', C1_D, False, 'C1 100-470uF'), 'C1')
    C2 = Part(cap_part(2, '100 nF', '', 0, True, 'C2 100nF'), 'C2')
    J3 = Part(build_j3(), 'J3')
    J4 = Part(build_j4(), 'J4')
    R1 = Part(res_part(1, '10k', 'A', 'B', 'AO side (from J3 AO), drawn on the right', 'GAS_AN node (left)', ['#8b4513', '#101010', '#d98a1e'], flip=True, vert=True), 'R1')
    R2 = Part(res_part(2, '20k', 'A', 'B', 'GAS_AN node', 'GND', ['#c01818', '#101010', '#d98a1e']), 'R2')
    C3 = Part(cap_h_part(3, '100 nF'), 'C3')
    MQ1 = Part(build_mq(), 'MQ1')
    SB1 = Part(build_stripboard(), 'SB1')
    TSL1 = Part(build_tsl(), 'TSL1')
    parts = [FPB, SB1, J1, J2, U1, C1, C2, J3, J4, R1, R2, C3, MQ1, TSL1]
    E = {n: U1.cid(n) for n, _, _ in ESP_PINS}
    JC = lambda n: 'connector%d' % (n - 1)

    NETS = {
        '3V3': [(J2, JC(J2_VCC)), (U1, E['3V3']), (U1, E['EN']), (C1, 'connector0'), (C2, 'connector0'), (TSL1, TSL1.cid('VIN'))],
        'GND': [(J2, JC(J2_GND)), (U1, E['GND']), (C1, 'connector1'), (C2, 'connector1')],
        'ESP_TX': [(U1, E['TXD']), (J2, JC(J2_PD1))],
        'ESP_RX': [(J2, JC(J2_PD0)), (U1, E['RXD'])],
        'ESP_RST': [(J2, JC(J2_PD2)), (U1, E['RST'])],
        '5V': [(J4, 'connector0'), (J3, 'connector0')],
        'GAS_AO': [(J3, 'connector3'), (R1, 'connector0')],
        'GAS_AN': [(R1, 'connector1'), (R2, 'connector0'), (C3, 'connector0'), (J2, JC(J2_GAS))],
        'I2C_SDA': [(J1, JC(J1_SDA)), (TSL1, TSL1.cid('SDA'))],
        'I2C_SCL': [(J1, JC(J1_SCL)), (TSL1, TSL1.cid('SCL'))],
    }
    NETS['GND'] += [(J4, 'connector1'), (J3, 'connector1'), (R2, 'connector1'), (C3, 'connector1'), (TSL1, TSL1.cid('GND'))]

    # ---------------- PCB placement ----------------
    J1.place_by('pcbView', JC(1), P(*j1_xy(1)))
    J2.place_by('pcbView', JC(1), P(*j2_xy(1)))
    U1.place_by('pcbView', E['RXD'], P(ESP_XI, ESP_ROWS[0]))
    C1.place_by('pcbView', 'connector0', P(*C1_P))
    C2.place_by('pcbView', 'connector0', P(*C2_P))
    FPB.pos['pcbView'] = P(SX0, SY0 + SH + 1.0)
    J3.place_by('pcbView', 'connector0', P(JX, J3_Y[0]))
    J4.place_by('pcbView', 'connector0', P(JX, J4_Y[1]))
    R1.place_by('pcbView', 'connector0', P(*R1_A))
    R2.place_by('pcbView', 'connector0', P(*R2_A))
    C3.place_by('pcbView', 'connector0', P(*C3_0))
    MQ1.pos['pcbView'] = P(SX0, SY0 + SH + 3.2)
    SB1.pos['pcbView'] = (0.0, 0.0)   # breadboard-only part (no PCB/schematic view)

    # ---------------- PCB traces (FPB frame, mm); 0 vias ----------------
    TOP, BOT = 'copper1trace', 'copper0trace'
    cp = lambda c: (c, 'connector0')
    cm = lambda c: (c, 'connector1')
    r = ESP_ROWS
    XR, XG, XW = 27.5, 28.8, 35.8          # 3V3 riser (top), GND riser (bottom), 3V3 wall east of the outer pad column
    Y3, YG, YL = 42.4, 42.3, 30.2          # 3V3 lane above J2, GND lane above J2, 3V3 lane above the ESP
    c1p, c1m = C1_P[1], C1_P[1] + PITCH
    c2p, c2m = C2_P[1], C2_P[1] + PITCH
    vx, gx = j2_xy(J2_VCC)[0], j2_xy(J2_GND)[0]
    px25, px26, px24 = j2_xy(J2_PD1), j2_xy(J2_PD0), j2_xy(J2_PD2)
    pg = j2_xy(J2_GAS)
    XC = px25[0] + PITCH / 2               # lane between columns 13 and 14 (top): ESP TXD -> J2 pin 25
    routes = [
        # 3V3 (top, 0.6): J2 pin 8 -> west -> riser x = 27.5 (C1+, C2+) -> y = 30.2 -> ESP 3V3 and the wall x = 35.8 (EN)
        ('3V3', TOP, PWR_MILS, [j2_xy(J2_VCC), (vx, Y3), (XR, Y3)], (J2, JC(J2_VCC)), None),
        ('3V3', TOP, PWR_MILS, [(XR, Y3), (XR, c1p)], None, None),
        ('3V3', TOP, PWR_MILS, [(XR, c1p), C1_P], None, cp(C1)),
        ('3V3', TOP, PWR_MILS, [(XR, c1p), (XR, c2p)], None, None),
        ('3V3', TOP, PWR_MILS, [(XR, c2p), C2_P], None, cp(C2)),
        ('3V3', TOP, PWR_MILS, [(XR, c2p), (XR, YL)], None, None),
        ('3V3', TOP, PWR_MILS, [(XR, YL), (ESP_XO, YL)], None, None),
        ('3V3', TOP, PWR_MILS, [(ESP_XO, YL), (ESP_XO, r[0])], None, (U1, E['3V3'])),
        ('3V3', TOP, PWR_MILS, [(ESP_XO, YL), (XW, YL)], None, None),
        ('3V3', TOP, PWR_MILS, [(XW, YL), (XW, r[2]), (ESP_XO, r[2])], None, (U1, E['EN'])),
        # GND (bottom, 0.6): J2 pin 10 -> west along y = 42.3 -> riser x = 28.8 (C1-, ESP GND, C2-)
        ('GND', BOT, PWR_MILS, [j2_xy(J2_GND), (gx, YG), (XG, YG)], (J2, JC(J2_GND)), None),
        ('GND', BOT, PWR_MILS, [(XG, YG), (XG, c1m)], None, None),
        ('GND', BOT, PWR_MILS, [(XG, c1m), (C1_P[0], c1m)], None, cm(C1)),
        ('GND', BOT, PWR_MILS, [(XG, c1m), (XG, r[3])], None, None),
        ('GND', BOT, PWR_MILS, [(XG, r[3]), (ESP_XI, r[3])], None, (U1, E['GND'])),
        ('GND', BOT, PWR_MILS, [(XG, r[3]), (XG, c2m)], None, None),
        ('GND', BOT, PWR_MILS, [(XG, c2m), (C2_P[0], c2m)], None, cm(C2)),
        # GND to the right side (bottom): riser north to y = 27, east to the bus x = 68.3 (taps J4-2, J3-2, R2.B, C3.1)
        ('GND', BOT, PWR_MILS, [(XG, c2m), (XG, YGM)], None, None),
        ('GND', BOT, PWR_MILS, [(XG, YGM), (XB, YGM)], None, None),
        ('GND', BOT, PWR_MILS, [(XB, J4_Y[0]), (XB, J3_Y[1])], None, None),
        ('GND', BOT, PWR_MILS, [(XB, J3_Y[1]), (XB, YGM)], None, None),
        ('GND', BOT, PWR_MILS, [(XB, YGM), (XB, R2_B[1])], None, None),
        ('GND', BOT, PWR_MILS, [(XB, R2_B[1]), (XB, C3_1[1])], None, None),
        ('GND', BOT, PWR_MILS, [(XB, J4_Y[0]), (JX, J4_Y[0])], None, (J4, 'connector1')),
        ('GND', BOT, PWR_MILS, [(XB, J3_Y[1]), (JX, J3_Y[1])], None, (J3, 'connector1')),
        ('GND', BOT, PWR_MILS, [(XB, R2_B[1]), R2_B], None, (R2, 'connector1')),
        ('GND', BOT, PWR_MILS, [(XB, C3_1[1]), C3_1], None, (C3, 'connector1')),
        # 5V (top): J4 pin 1 -> J3 pin 1 along the column
        ('5V', TOP, PWR_MILS, [(JX, J4_Y[1]), (JX, J3_Y[0])], (J4, 'connector0'), (J3, 'connector0')),
        # MQ AO (top): J3 pin 4 -> west -> R1.A
        ('GAS_AO', TOP, SIG_MILS, [(JX, J3_Y[3]), (R1_A[0], J3_Y[3]), R1_A], (J3, 'connector3'), (R1, 'connector0')),
        # GAS_AN (top): R1.B -> R2.A -> C3.0 -> lane x = 62.29 (between J2 columns 16/17) -> J2 pin 33 (column 17 outer)
        ('GAS_AN', TOP, SIG_MILS, [R1_B, R2_A], (R1, 'connector1'), (R2, 'connector0')),
        ('GAS_AN', TOP, SIG_MILS, [R2_A, C3_0], None, (C3, 'connector0')),
        ('GAS_AN', TOP, SIG_MILS, [C3_0, (C3_0[0], pg[1] - PITCH / 2)], None, None),
        ('GAS_AN', TOP, SIG_MILS, [(C3_0[0], pg[1] - PITCH / 2), (pg[0], pg[1] - PITCH / 2), pg], None, (J2, JC(J2_GAS))),
        # ESP TXD (top) -> east along y = 39.62 -> down the lane between columns 13 and 14 -> J2 pin 25 (outer row)
        ('ESP_TX', TOP, SIG_MILS, [(ESP_XO, r[3]), (XC, r[3]), (XC, px25[1] + 1.27), (px25[0], px25[1] + 1.27), px25], (U1, E['TXD']), (J2, JC(J2_PD1))),
        # J2 pin 26 (PD0) -> ESP RXD (bottom): north to y = 29, west, down into the inner column pad
        ('ESP_RX', BOT, SIG_MILS, [px26, (px26[0], 29.0), (ESP_XI, 29.0), (ESP_XI, r[0])], (J2, JC(J2_PD0)), (U1, E['RXD'])),
        # J2 pin 24 (PD2) -> ESP RST (bottom): north to y = 34.54, west
        ('ESP_RST', BOT, SIG_MILS, [px24, (px24[0], r[1]), (ESP_XO, r[1])], (J2, JC(J2_PD2)), (U1, E['RST'])),
    ]
    pcb_wires = [{'pts': [P(*p) for p in pts], 'start': s, 'end': e, 'layer': layer, 'mils': w, 'net': net}
                 for net, layer, w, pts, s, e in routes]

    # ---------------- Breadboard: stripboard shield on the FPB-RX140 (copper side up, same coordinates as the FPB top view) ----------------
    FPB.pos['breadboardView'] = inch(0.5, 0.5)
    B = lambda x, y: (FPB.pos['breadboardView'][0] + x * PXMM, FPB.pos['breadboardView'][1] + y * PXMM)
    SB1.place_by('breadboardView', sb_cid(0, 0), B(sb_x(0), sb_y(0)))
    J1.place_by('breadboardView', JC(1), FPB.scene('breadboardView', 'connector0'))
    J2.place_by('breadboardView', JC(1), FPB.scene('breadboardView', 'connector40'))
    parts_by = {'J1': J1, 'J2': J2, 'U1': U1, 'C1': C1, 'C2': C2, 'J3': J3, 'J4': J4, 'R1': R1, 'R2': R2, 'C3': C3, 'TSL1': TSL1}
    for (t, nm), (s_, r_) in SB_PINS.items():
        if t in ('J1', 'J2'):
            continue
        parts_by[t].place_by('breadboardView', parts_by[t].cid(nm), B(sb_x(s_), sb_y(r_)))
    # plug links: FPB header pin <-> fitted socket pin <-> stripboard hole
    for (t, nm), (s_, r_) in SB_PINS.items():
        part = parts_by[t]
        cid = part.cid(nm)
        if t in ('J1', 'J2'):
            n = int(nm)
            PART_LINKS.append((FPB, 'connector%d' % ((0 if t == 'J1' else 40) + n - 1), part, cid))
        a, b_ = part.scene('breadboardView', cid), SB1.scene('breadboardView', sb_cid(s_, r_))
        if abs(a[0] - b_[0]) > 0.01 or abs(a[1] - b_[1]) > 0.01:
            raise SystemExit('breadboard: %s.%s is not on stripboard hole %s' % (t, nm, hole_name(s_, r_)))
        PART_LINKS.append((part, cid, SB1, sb_cid(s_, r_)))
    plugs = []
    RED, BLK, YEL, GRN, ORG = '#cc1414', '#404040', '#ffe24d', '#47cc79', '#ef6100'
    bb_wires = []

    def bbw(a, b, color, label, via=()):
        (pa, ca), (pb, cb) = a, b
        pts = [pa.scene('breadboardView', ca)] + [B(*v) for v in via] + [pb.scene('breadboardView', cb)]
        bb_wires.append({'pts': pts, 'start': a, 'end': b, 'color': color, 'label': label})
    for lab, col, ha, hb in SB_LINKS:                    # the wire links on the component side
        bbw((SB1, sb_cid(*ha)), (SB1, sb_cid(*hb)), col, 'Link %s: %s-%s' % (lab, hole_name(*ha), hole_name(*hb)))
    # 5 V from FPB J7 pin 3 to the shield J4 +5V (no external supply)
    j7 = J7_XY[0] + 2 * PITCH
    bbw((FPB, 'connector80'), (J4, J4.cid('+5V')), RED, 'FPB J7 pin 3 (5 V) -> J4 +5V', via=[(j7, 19.0), (sb_x(21) + 3.5, 19.0), (sb_x(21) + 3.5, sb_y(3))])
    # off-shield (breadboard only): MQ-2 module header (top to bottom VCC GND DO AO) to the right of the FPB
    MQX, MQY0 = 100.0, 2.0
    MQ1.place_by('breadboardView', 'connector3', B(MQX, MQY0))
    for i, (col, lab) in enumerate(((RED, 'VCC'), (BLK, 'GND'), ('#2a6fdb', 'DO'), (GRN, 'AO'))):
        nm = 'VCC5' if lab == 'VCC' else lab
        sx_ = SB_PINS[('J3', nm)][0]
        yl = MQY0 + 2.54 * (3 - i)
        bbw((J3, J3.cid(nm)), (MQ1, 'connector%d' % i), col, 'J3 %s -> MQ-2 module %s' % (lab, lab),
            via=[(sb_x(sx_), yl)])

    # ---------------- Schematic ----------------
    FPB.pos['schematicView'] = inch(0.3, 0.3)
    J1.pos['schematicView'] = inch(4.3, 0.3)
    J2.pos['schematicView'] = inch(6.0, 0.3)
    TSL1.pos['schematicView'] = inch(13.5, 6.6)
    U1.pos['schematicView'] = inch(10.2, 0.9)
    C1.pos['schematicView'] = inch(9.0, 3.2)
    C2.pos['schematicView'] = inch(9.0, 4.2)
    J4.pos['schematicView'] = inch(13.5, 0.9)
    J3.pos['schematicView'] = inch(13.5, 1.9)
    R1.pos['schematicView'] = inch(13.5, 3.2)
    R2.pos['schematicView'] = inch(13.5, 4.2)
    C3.pos['schematicView'] = inch(13.5, 5.2)
    MQ1.pos['schematicView'] = inch(17.5, 1.9)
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
    jobs = [('3V3', 0, None), ('GND', 0, 4), ('ESP_TX', 0, None), ('ESP_RX', 0, None), ('ESP_RST', 0, None),
            ('GND', 4, None), ('5V', 0, None), ('GAS_AO', 0, None), ('GAS_AN', 0, None), ('I2C_SDA', 0, None), ('I2C_SCL', 0, None)]
    sch_segments = {}
    trees = {}
    for net, i0, i1 in jobs:
        members = NETS[net]
        if net not in trees:
            trees[net] = {term_nodes[(members[0][0].title, members[0][1])]}
        tree = trees[net]
        for p, cid in members[max(i0, 1):i1]:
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
                              'start': [(by_title[t], c) for t, c in term_at.get(a, []) if (by_title[t], c) in NETS[net]],
                              'end': [(by_title[t], c) for t, c in term_at.get(b, []) if (by_title[t], c) in NETS[net]]})

    def check_end(view, pt, ref):
        if ref is None or ref[0] == 'BB':
            return
        pp = ref[0].scene(view, ref[1])
        if abs(pp[0] - pt[0]) > 0.01 or abs(pp[1] - pt[1]) > 0.01:
            raise SystemExit('%s: wire end %s does not match %s.%s at %s' % (view, pt, ref[0].title, ref[1], pp))
    for w in pcb_wires:
        check_end('pcbView', w['pts'][0], w['start'])
        check_end('pcbView', w['pts'][-1], w['end'])
    for w in bb_wires:
        check_end('breadboardView', w['pts'][0], w['start'])
        check_end('breadboardView', w['pts'][-1], w['end'])
    for w in sch_wires:
        for rf in w['start']:
            check_end('schematicView', w['pts'][0], rf)
        for rf in w['end']:
            check_end('schematicView', w['pts'][-1], rf)
    # the shield sockets sit exactly on the FPB header pins (breadboard view)
    for i in range(40):
        for (fi, sp) in ((i, J1), (40 + i, J2)):
            a = FPB.scene('breadboardView', 'connector%d' % fi)
            b_ = sp.scene('breadboardView', 'connector%d' % i)
            if abs(a[0] - b_[0]) > 0.01 or abs(a[1] - b_[1]) > 0.01:
                raise SystemExit('breadboard: %s pin %d is not on the FPB header pin' % (sp.title, i + 1))

    fz = write_fz(parts, plugs, bb_wires, pcb_wires, sch_wires)
    with zipfile.ZipFile(FZZ, 'w', zipfile.ZIP_DEFLATED) as z:
        def put(name, data):
            zi = zipfile.ZipInfo(name, (2026, 12, 19, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data)
        put(SKETCH + '.fz', fz)
        for p in parts:
            for k in sorted(p.files):
                put(k, p.files[k])
    print('wrote', FZZ)
    print('parts:', ', '.join(sorted(os.listdir(PARTS))))


# =============================================================================================
# 4. .fz writer
# =============================================================================================
def write_fz(parts, plugs, bb_wires, pcb_wires, sch_wires):
    idx = [1000]

    def new_index():
        idx[0] += 1
        return idx[0]
    for p in parts:
        p.index = new_index()
    for v in VIAS.values():
        v.index = new_index()
    BB_INDEX = new_index()
    BOARD_INDEX = new_index()
    links = defaultdict(list)

    def link(a, alayer, b, blayer):
        if (b[0], b[1], blayer) in links[(a[0], a[1], alayer)]:
            return
        links[(a[0], a[1], alayer)].append((b[0], b[1], blayer))
        links[(b[0], b[1], blayer)].append((a[0], a[1], alayer))
    for part, cid, hole in plugs:
        link((part.index, cid), 'breadboard', (BB_INDEX, hole), 'breadboardbreadboard')
    for pa, ca, pb, cb in PART_LINKS:
        link((pa.index, ca), 'breadboard', (pb.index, cb), 'breadboard')
    wires = []

    def ref_index(r):
        return BB_INDEX if r[0] == 'BB' else r[0].index

    def add_chain(view, layer, flags, pts, color, mils, starts, ends, part_layer, title):
        chain = []
        for i in range(len(pts) - 1):
            chain.append({'index': new_index(), 'view': view, 'layer': layer, 'flags': flags, 'p0': pts[i],
                          'p1': pts[i + 1], 'color': color, 'mils': mils, 'title': title})
        for a, b in zip(chain, chain[1:]):
            link((a['index'], 'connector1'), layer, (b['index'], 'connector0'), layer)
        for r in starts:
            pl = 'breadboardbreadboard' if r[0] == 'BB' else part_layer
            link((chain[0]['index'], 'connector0'), layer, (ref_index(r), r[1]), pl)
        for r in ends:
            pl = 'breadboardbreadboard' if r[0] == 'BB' else part_layer
            link((chain[-1]['index'], 'connector1'), layer, (ref_index(r), r[1]), pl)
        wires.extend(chain)
        return chain

    for w in bb_wires:
        add_chain('breadboardView', 'breadboardWire', 64, w['pts'], w['color'], 14.0, [w['start']], [w['end']],
                  'breadboard', 'Wire ' + w['label'])
    for w in pcb_wires:
        part_layer = 'copper1' if w['layer'] == 'copper1trace' else 'copper0'
        color = '#f2c600' if w['layer'] == 'copper1trace' else '#f28a00'
        add_chain('pcbView', w['layer'], 4, w['pts'], color, w['mils'], [w['start']] if w['start'] else [],
                  [w['end']] if w['end'] else [], part_layer, 'Trace ' + w['net'])
    for w in sch_wires:
        add_chain('schematicView', 'schematicTrace', 128, w['pts'], '#404040', 9.7222, w['start'], w['end'],
                  'schematic', 'Wire ' + w['net'])
    # wire-to-wire joints: chain ends that coincide with another wire's end in the same view/layer
    ends = defaultdict(list)
    for w in wires:
        for key, pt in (('connector0', w['p0']), ('connector1', w['p1'])):
            ends[(w['view'], w['layer'], round(pt[0], 3), round(pt[1], 3))].append((w['index'], key))
    for k, lst in ends.items():
        for i in range(len(lst)):
            for j in range(i + 1, len(lst)):
                link(lst[i], k[1], lst[j], k[1])

    def connectors_xml(index, view_layers, ind):
        rows = []
        for (_, cid, layer) in sorted(k for k in links if k[0] == index and k[2] in view_layers):
            rows.append(ind + '<connector connectorId="%s" layer="%s">' % (cid, layer))
            rows.append(ind + ' <geometry x="0" y="0"/>')
            rows.append(ind + ' <connects>')
            for (oi, oc, ol) in links[(index, cid, layer)]:
                rows.append(ind + '  <connect connectorId="%s" modelIndex="%d" layer="%s"/>' % (oc, oi, ol))
            rows.append(ind + ' </connects>')
            rows.append(ind + '</connector>')
        if not rows:
            return ''
        return '\n'.join([ind[:-1] + '<connectors>'] + rows + [ind[:-1] + '</connectors>'])

    o = ['<?xml version="1.0" encoding="UTF-8"?>',
         '<module fritzingVersion="0.9.3b.04.19.5c895d327c44a3114e5fcc9d8260daf0cbb52806" icon=".png">',
         ' <boards>',
         '  <board moduleId="TwoLayerRectanglePCBModuleID" title="Rectangular PCB - Resizable" instance="PCB1" width="%scm" height="%scm"/>'
         % (f(BOARD_W / 10), f(BOARD_H / 10)),
         ' </boards>', ' <views>',
         '  <view name="breadboardView" backgroundColor="#ffffff" gridSize="0.1in" showGrid="1" alignToGrid="1" viewFromBelow="0"/>',
         '  <view name="schematicView" backgroundColor="#ffffff" gridSize="0.1in" showGrid="1" alignToGrid="1" viewFromBelow="0"/>',
         '  <view name="pcbView" backgroundColor="#333333" gridSize="0.05in" showGrid="1" alignToGrid="0" viewFromBelow="0" '
         'autorouteTraceWidth="24" autorouteViaHoleSize="0.4mm" autorouteViaRingThickness="0.3mm" DRC_Keepout="0.01in" GPG_Keepout=""/>',
         ' </views>', ' <instances>']
    bx, by = mm(BOARD_X0, BOARD_Y0)
    o += ['  <instance moduleIdRef="TwoLayerRectanglePCBModuleID" modelIndex="%d" path=":/resources/parts/core/rectangle_pcb_two_layers.fzp">' % BOARD_INDEX,
          '   <property name="layers" value="2"/>', '   <property name="width" value="%s"/>' % f(BOARD_W),
          '   <property name="height" value="%s"/>' % f(BOARD_H), '   <title>PCB1</title>', '   <views>',
          '    <pcbView layer="board"><geometry z="1.5" x="%s" y="%s"/></pcbView>' % (f(bx), f(by)),
          '   </views>', '  </instance>']
    # mounting holes (core Hole part; its SVG is the hole plus 2 px (at 90 dpi) of margin on each side)
    off = HOLE_D / 2 + 25.4 * 2 / 90.0
    for i, (hx, hy) in enumerate(MOUNT_HOLES, 1):
        hx0, hy0 = mm(hx - off, hy - off)
        o += ['  <instance moduleIdRef="HoleModuleID" modelIndex="%d" path=":/resources/parts/core/hole.fzp">' % new_index(),
              '   <property name="hole size" value="%smm,0.0mm"/>' % f(HOLE_D), '   <title>H%d</title>' % i, '   <views>',
              '    <pcbView layer="copper0"><geometry z="5.6" x="%s" y="%s"/></pcbView>' % (f(hx0), f(hy0)),
              '   </views>', '  </instance>']
    # vias (core Via part; like the Hole, its SVG has 2 px (at 90 dpi) of margin around the ring)
    off = VIA_HOLE / 2 + VIA_RING + 25.4 * 2 / 90.0
    for v in sorted(VIAS.values(), key=lambda v: v.title):
        vx0, vy0 = mm(v.xy[0] - off, v.xy[1] - off)
        o += ['  <instance moduleIdRef="ViaModuleID" modelIndex="%d" path=":/resources/parts/core/via.fzp">' % v.index,
              '   <property name="hole size" value="%smm,%smm"/>' % (f(VIA_HOLE), f(VIA_RING)), '   <title>%s</title>' % v.title,
              '   <views>', '    <pcbView layer="copper0">', '     <geometry z="5.7" x="%s" y="%s"/>' % (f(vx0), f(vy0)),
              connectors_xml(v.index, ['copper0', 'copper1'], '      '), '    </pcbView>', '   </views>', '  </instance>']
    for p in parts:
        o.append('  <instance moduleIdRef="%s" modelIndex="%d" path="%s/%s.fzp">' % (p.module_id, p.index, USERPARTS, p.module_id))
        o.append('   <title>%s</title>' % escape(p.title))
        o.append('   <views>')
        x, y = p.pos['breadboardView']
        o += ['    <breadboardView layer="breadboard">', '     <geometry z="%.2f" x="%s" y="%s"/>' % (2.5 + 0.02 * parts.index(p), f(x), f(y)),
              connectors_xml(p.index, ['breadboard'], '      '), '    </breadboardView>']
        if p.title == 'TSL1':         # light sensor: breadboard + schematic only (not on the routed PCB)
            x, y = p.pos['schematicView']
            o += ['    <schematicView layer="schematic">', '     <geometry z="2.5" x="%s" y="%s"/>' % (f(x), f(y)),
                  connectors_xml(p.index, ['schematic'], '      '), '    </schematicView>', '   </views>', '  </instance>']
            continue
        if p.title == 'SB1':          # stripboard: breadboard view only
            o += ['   </views>', '  </instance>']
            continue
        x, y = p.pos['pcbView']
        o += ['    <pcbView layer="copper0">', '     <geometry z="5.5" x="%s" y="%s"/>' % (f(x), f(y)),
              connectors_xml(p.index, ['copper0', 'copper1'], '      '), '    </pcbView>']
        x, y = p.pos['schematicView']
        o += ['    <schematicView layer="schematic">', '     <geometry z="2.5" x="%s" y="%s"/>' % (f(x), f(y)),
              connectors_xml(p.index, ['schematic'], '      '), '    </schematicView>']
        o += ['   </views>', '  </instance>']
    zc = {'breadboardWire': 3.5, 'copper0trace': 6.5, 'copper1trace': 9.5, 'schematicTrace': 5.5}
    for w in wires:
        x0, y0 = w['p0']
        x1, y1 = w['p1']
        zc[w['layer']] += 0.00001
        extra = ' bottom="true"' if w['layer'] == 'copper0trace' else ''
        o += ['  <instance moduleIdRef="WireModuleID" modelIndex="%d" path=":/resources/parts/core/wire.fzp">' % w['index'],
              '   <title>%s</title>' % escape(w['title']), '   <views>',
              '    <%s layer="%s"%s>' % (w['view'], w['layer'], extra),
              '     <geometry z="%.5f" x="%s" y="%s" x1="0" y1="0" x2="%s" y2="%s" wireFlags="%d"/>'
              % (zc[w['layer']], f(x0), f(y0), f(x1 - x0), f(y1 - y0), w['flags']),
              '     <wireExtras mils="%s" color="%s" opacity="1" banded="0"/>' % (f(w['mils']), w['color']),
              connectors_xml(w['index'], [w['layer']], '      '),
              '    </%s>' % w['view'], '   </views>', '  </instance>']
    o += [' </instances>', '</module>', '']
    return '\n'.join(line for line in o if line != '')




if __name__ == '__main__':
    main()
