"""ESP-01S on the FPB-RX140 Arduino Uno header (J9 power, J12 digital); pins from the FPB-RX140 v1 User's Manual
(R20UT5376EG0100, Table 8). Output: images/FPB_RX140_ESP01S_arduino_header.png"""
import os, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'images', 'FPB_RX140_ESP01S_arduino_header.png')
fig, ax = plt.subplots(figsize=(13, 8.2)); ax.set_xlim(0, 130); ax.set_ylim(0, 82); ax.axis('off')
ax.add_patch(FancyBboxPatch((2, 6), 58, 68, boxstyle='round,pad=0.5,rounding_size=2', fc='#1f4e8c', ec='k'))
ax.text(31, 70.5, 'FPB-RX140 (top view)', color='w', ha='center', fontsize=13, weight='bold')
ax.text(31, 67.3, 'check first: jumper J7 on pins 1-2 (Board_VCC = 3.3 V)', color='#ffd54f', ha='center', fontsize=9)
def header(x, y, name, rows, side):
    ax.add_patch(Rectangle((x - 2.2, y - len(rows) * 4 + 1.4), 4.4, len(rows) * 4 + 1.2, fc='#222', ec='#aaa'))
    ax.text(x, y + 3.6, name, color='w', ha='center', fontsize=10, weight='bold')
    pos = {}
    for i, (pin, lab) in enumerate(rows):
        yy = y - i * 4; ax.add_patch(Rectangle((x - 1, yy - 1), 2, 2, fc='#d4af37', ec='k'))
        ax.text(x - 3.2 if side == 'L' else x + 3.2, yy, '%s  %s' % (pin, lab) if side == 'R' else '%s  %s' % (lab, pin),
                color='w', ha='right' if side == 'L' else 'left', va='center', fontsize=8.5)
        pos[pin] = (x, yy)
    return pos
J9 = header(40, 60, 'J9 (power)', [('J9-1', 'NC'), ('J9-2', 'IOREF'), ('J9-3', 'RESET'), ('J9-4', '3.3V'),
                                      ('J9-5', '5V (open)'), ('J9-6', 'GND'), ('J9-7', 'GND'), ('J9-8', 'VIN')], 'L')
J12 = header(40, 25, 'J12 (digital)', [('J12-1', 'D0/RX = PD1 RXD6'), ('J12-2', 'D1/TX = PD0 TXD6'), ('J12-3', 'D2'), ('J12-4', 'D3')], 'L')
# ESP-01S: labels as printed on the module
ax.add_patch(FancyBboxPatch((88, 22), 34, 40, boxstyle='round,pad=0.5,rounding_size=1.5', fc='#111', ec='k'))
ax.text(105, 58.5, 'ESP-01S', color='w', ha='center', fontsize=13, weight='bold')
ax.text(105, 55.3, 'connect by the LABELS printed on the module', color='#ffd54f', ha='center', fontsize=8.5)
ax.text(105, 52.6, '(3V3 and GND are at diagonally opposite corners)', color='#ffd54f', ha='center', fontsize=8)
E = {}
for i, (lab, note) in enumerate([('3V3', ''), ('EN', '(CH_PD)'), ('TX', ''), ('RX', ''), ('GND', ''), ('RST', 'n.c.'), ('IO0', 'n.c.'), ('IO2', 'n.c.')]):
    yy = 48 - i * 3.3; ax.add_patch(Rectangle((89.5, yy - 0.9), 1.8, 1.8, fc='#d4af37', ec='k'))
    ax.text(93, yy, lab + ('  ' + note if note else ''), color='w' if 'n.c.' not in note else '#888', va='center', fontsize=9.5)
    E[lab] = (90.4, yy)
def wire(a, b, col, label, xm):
    (x1, y1), (x2, y2) = a, b
    ax.plot([x1 + 1, xm, xm, x2 - 1], [y1, y1, y2, y2], color=col, lw=2.6, solid_capstyle='round')
    ax.text(x1 + 4, y1 + 1.1, label, color=col, fontsize=8.5, weight='bold', bbox=dict(fc='w', ec='none', pad=1))
wire(J9['J9-4'], E['3V3'], '#d32f2f', '3.3 V -> ESP 3V3 and EN', 84)
ax.plot([84, 84, 89.4], [E['3V3'][1], E['EN'][1], E['EN'][1]], color='#d32f2f', lw=2.6); ax.plot(84, E['3V3'][1], 'o', color='#d32f2f', ms=6)
wire(J9['J9-6'], E['GND'], 'k', 'GND -> ESP GND', 78)
wire(J12['J12-1'], E['TX'], '#2e7d32', 'D0/RX <- ESP TX', 72)
wire(J12['J12-2'], E['RX'], '#1565c0', 'D1/TX -> ESP RX', 66)
ax.text(2, 3.2, 'Firmware bathroom_node (SCI6 PD0/PD1, 115200 baud). ESP RST left open: the firmware falls back to AT+RST. '
        'Never connect 5V to the ESP-01S.', fontsize=8.5)
ax.text(2, 0.6, 'Pins: FPB-RX140 v1 User\'s Manual R20UT5376EG0100 Table 8 (J9-4 3.3V via E24 closed, J9-5 5V open at shipping).',
        fontsize=8, color='#555')
fig.savefig(out, dpi=130, bbox_inches='tight'); print(out)
