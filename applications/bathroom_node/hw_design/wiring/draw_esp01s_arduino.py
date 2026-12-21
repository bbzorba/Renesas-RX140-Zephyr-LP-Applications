"""ESP-01S on the FPB-RX140 Arduino Uno headers, drawn like the FPB-RX140 v1 User's Manual Figure 17 (top view, same
orientation): left side J9 (power, pin 1 = NC at the top) above J11 (A0..A5); right side J10 (SCL at the top, pin 1 = D8 at
its bottom) above J12 (D7 at the top, pin 1 = D0/RX at its bottom). Pins: Table 8. Output: images/FPB_RX140_ESP01S_arduino_header.png"""
import os, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'images', 'FPB_RX140_ESP01S_arduino_header.png')
fig, ax = plt.subplots(figsize=(13, 10)); ax.set_xlim(0, 130); ax.set_ylim(-4, 96); ax.axis('off')
ax.add_patch(FancyBboxPatch((14, 2), 50, 90, boxstyle='round,pad=0.5,rounding_size=2', fc='#1f4e8c', ec='k'))
ax.text(39, 88.5, 'FPB-RX140 (top view, as UM Figure 17)', color='w', ha='center', fontsize=11, weight='bold')
ax.text(39, 85.6, 'check first: jumper J7 on pins 1-2 (3.3 V)', color='#ffd54f', ha='center', fontsize=8.5)
ax.add_patch(Rectangle((32, 40), 14, 14, fc='#222', ec='#888')); ax.text(39, 47, 'RX140', color='w', ha='center', va='center', fontsize=9)
for xb, name in ((25, 'J2'), (53, 'J1')):   # breakout columns (2x20 male, not used)
    ax.add_patch(Rectangle((xb - 1.6, 8), 3.2, 74, fc='none', ec='#9fb3d1', ls='--')); ax.text(xb, 6, name + '\n(breakout)', color='#9fb3d1', ha='center', fontsize=7)
P = 3.4
def header(x, ytop, name, labels, lab_side, used=()):
    n = len(labels)
    ax.add_patch(Rectangle((x - 1.5, ytop - (n - 1) * P - 1.6), 3, (n - 1) * P + 3.2, fc='#111', ec='#bbb'))
    ax.text(x, ytop + 2.6, name, color='w', ha='center', fontsize=9, weight='bold')
    pos = {}
    for i, lab in enumerate(labels):
        y = ytop - i * P
        ax.add_patch(Rectangle((x - 0.8, y - 0.8), 1.6, 1.6, fc='#d4af37' if lab in used else '#555', ec='k'))
        ax.text(x - 2.4 if lab_side == 'L' else x + 2.4, y, lab, color='w' if lab in used else '#c8d3e6', va='center',
                ha='right' if lab_side == 'L' else 'left', fontsize=8, weight='bold' if lab in used else 'normal')
        pos[lab] = (x, y)
    return pos
J9 = header(19, 80, 'J9', ['NC (pin 1)', 'IOREF', 'RESET', '3.3 V', '5 V', 'GND', 'GND ', 'VIN'], 'R', used=('3.3 V', 'GND'))
J11 = header(19, 49, 'J11', ['A0 (pin 1)', 'A1', 'A2', 'A3', 'A4', 'A5'], 'R')
J10 = header(59, 80, 'J10', ['SCL', 'SDA', 'AREF', 'GND', 'D13', 'D12', 'D11', 'D10', 'D9', 'D8 (pin 1)'], 'L')
J12 = header(59, 44, 'J12', ['D7', 'D6', 'D5', 'D4', 'D3', 'D2', 'D1 / TX', 'D0 / RX (pin 1)'], 'L', used=('D4', 'D1 / TX', 'D0 / RX (pin 1)'))
# ESP-01S (labels as printed on the module)
ax.add_patch(FancyBboxPatch((96, 30), 30, 40, boxstyle='round,pad=0.5,rounding_size=1.5', fc='#111', ec='k'))
ax.text(111, 66.5, 'ESP-01S', color='w', ha='center', fontsize=13, weight='bold')
ax.text(111, 63.5, 'match the LABELS on the module', color='#ffd54f', ha='center', fontsize=8.5)
E = {}
for i, (lab, nc) in enumerate([('3V3', 0), ('EN', 0), ('TX', 0), ('RX', 0), ('GND', 0), ('RST', 1), ('IO0', 1), ('IO2', 1)]):
    y = 59 - i * 3.3; ax.add_patch(Rectangle((97.5, y - 0.9), 1.8, 1.8, fc='#d4af37', ec='k'))
    ax.text(101, y, lab + ('  n.c.' if nc else ''), color='#888' if nc else 'w', va='center', fontsize=9.5); E[lab] = (98.4, y)
def wire(a, b, col, label, xm, via_top=None):
    (x1, y1), (x2, y2) = a, b
    if via_top is None:
        xs, ys = [x1 + 0.9, xm, xm, x2 - 1], [y1, y1, y2, y2]
    else:   # left header: go up over the board top edge, then right
        xs, ys = [x1 - 0.9, x1 - 4 - via_top, x1 - 4 - via_top, xm, xm, x2 - 1], [y1, y1, 95 - via_top, 95 - via_top, y2, y2]
    ax.plot(xs, ys, color=col, lw=2.6, solid_capstyle='round')
    lx, ly = (x1 + 1.5, y1 + 1.2) if via_top is None else (x1 - 3, 95 - via_top + 0.9)
    ax.text(lx, ly, label, color=col, fontsize=8.5, weight='bold', bbox=dict(fc='w', ec='none', pad=0.8))
wire(J9['3.3 V'], E['3V3'], '#d32f2f', 'J9 3.3 V -> ESP 3V3', 92, via_top=0)
wire(J9['GND'], E['GND'], 'k', 'J9 GND -> ESP GND', 89, via_top=2.6)
wire(J12['D4'], E['EN'], '#ff8f00', 'J12-5 D4 (P21) -> EN', 76)
wire(J12['D0 / RX (pin 1)'], E['TX'], '#2e7d32', 'J12-1 D0/RX <- ESP TX', 82)
wire(J12['D1 / TX'], E['RX'], '#1565c0', 'J12-2 D1/TX -> ESP RX', 79)
ax.text(0, -1.5, 'Firmware bathroom_node 1.4.1: SCI6 PD0/PD1 115200 baud; EN driven high on P21 (low = hard reset). ESP RST/IO0/IO2 open. '
        'Never 5 V to the ESP-01S.', fontsize=8.5)
ax.text(0, -3.6, "Layout and pins: FPB-RX140 v1 User's Manual R20UT5376EG0100, Figure 17 and Table 8.", fontsize=8, color='#555')
fig.savefig(out, dpi=120, bbox_inches='tight'); print(out)
