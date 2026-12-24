#!/usr/bin/env python3
"""Build guide images of the stripboard (matplotlib, no Fritzing needed): COPPER side (board in its mounted position, the
view used for soldering and by the Fritzing breadboard view) and the mirrored COMPONENT side (underside, left-right flipped).
Shows strips, knife cuts (red X), fitted pins, the 3-hole resistors, wire links and the strip / hole names used in README.md."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle
import gen_fritzing as G

OUT = os.path.join(G.ROOT, 'images')
BASE = G.SKETCH
CLASS_NAME = {('J2', '8'): '3V3', ('J2', '10'): 'GND', ('J2', '24'): 'RST', ('J2', '25'): 'ESP TXD / PD1', ('J2', '26'): 'ESP RXD / PD0',
              ('J2', '33'): 'GAS_AN', ('J4', '+5V'): '5V', ('R1', 'A'): 'AO',
              ('J1', str(G.J1_SDA)): 'SDA (P17)', ('J1', str(G.J1_SCL)): 'SCL (P16)'}
PALETTE = {'3V3': '#d62728', 'GND': '#333333', 'RST': '#ff7f0e', 'ESP TXD / PD1': '#2ca02c', 'ESP RXD / PD0': '#bcbd22',
           'GAS_AN': '#1f77b4', '5V': '#e377c2', 'AO': '#17becf', 'SDA (P17)': '#00a8c8', 'SCL (P16)': '#8a2be2'}


def conductors():
    p = {}

    def f(a):
        p.setdefault(a, a)
        while p[a] != a:
            p[a] = p[p[a]]
            a = p[a]
        return a
    for sg in G.sb_segments():
        for h in sg[1:]:
            p[f(h)] = f(sg[0])
    for lab, col, ha, hb in G.SB_LINKS:
        p[f(ha)] = f(hb)
    name = {}
    for k, h in G.SB_PINS.items():
        if k in CLASS_NAME:
            name[f(h)] = CLASS_NAME[k]
    return f, name


def draw(mirror):
    f, cname = conductors()
    S, R = G.SB_STRIPS, G.SB_ROWS
    X = (lambda s: S - 1 - s) if mirror else (lambda s: s)
    fig, ax = plt.subplots(figsize=(13.5, 11.2))
    ax.set_xlim(-2.2, S + 1.2)
    ax.set_ylim(R + 4.2, -3.2)
    ax.set_aspect('equal')
    ax.axis('off')
    ax.add_patch(Rectangle((-0.6, -0.6), S + 0.2, R + 0.2, fc='#efe3c2' if not mirror else '#d9d2bd', ec='#7a6a3a', lw=1.5))
    for sg in G.sb_segments():
        (s0, r0), (s1, r1) = sg[0], sg[-1]
        c = cname.get(f(sg[0]))
        col = PALETTE.get(c, '#d8a24a')
        ax.add_patch(Rectangle((X(s0) - 0.32, r0 - (0.5 if r0 == 0 else 0.3)), 0.64, (r1 - r0) + (0.5 if r0 == 0 else 0.3) + (0.5 if r1 == R - 1 else 0.3),
                               fc=col if c else '#e0b45c', alpha=0.55 if c else 0.8, ec='none'))
    for s in range(S):
        for r in range(R):
            ax.add_patch(Circle((X(s), r), 0.17, fc='#2a1e0a', ec='none'))
    for s in range(S):
        ax.text(X(s), -1.25, chr(65 + s), ha='center', va='center', fontsize=10, weight='bold')
        if 1 <= s <= 20:
            ax.text(X(s), -0.85, 'J2c%d' % s, ha='center', va='center', fontsize=5.5, color='#555555')
    for r in range(R):
        ax.text(-1.25, r, str(r + 1), ha='center', va='center', fontsize=9)
        ax.text(S + 0.1, r, str(r + 1), ha='center', va='center', fontsize=9, color='#777777')
    ax.text(-1.25, -1.25, 'hole', ha='center', fontsize=6)
    for k, (s, r) in enumerate(G.SB_CUTS, 1):
        x, y = X(s), r + 0.5
        ax.plot([x - 0.4, x + 0.4], [y - 0.25, y + 0.25], color='#e00000', lw=2.6)
        ax.plot([x - 0.4, x + 0.4], [y + 0.25, y - 0.25], color='#e00000', lw=2.6)
        ax.text(x, y - 0.5, 'c%d' % k, fontsize=7, color='#e00000', va='center', ha='center', weight='bold', zorder=7)
    for lab, col, ha, hb in G.SB_LINKS:
        ax.plot([X(ha[0]), X(hb[0])], [ha[1], hb[1]], color=col, lw=3.2, alpha=0.9, solid_capstyle='round')
        for h in (ha, hb):
            ax.add_patch(Circle((X(h[0]), h[1]), 0.24, fc=col, ec='k', lw=0.8))
        ax.text((X(ha[0]) + X(hb[0])) / 2, ha[1] - 0.32, '%s-%s' % (G.hole_name(*ha), G.hole_name(*hb)), fontsize=6.5, ha='center', color=col if col != '#e6c800' else '#8a7600')
    # resistor / capacitor bodies
    for r_ in ('R1', 'R2'):
        (a0, b0), (a1, b1) = G.SB_PINS[(r_, 'A')], G.SB_PINS[(r_, 'B')]
        ax.plot([X(a0), X(a1)], [b0, b1], color='#d9c29a', lw=9, solid_capstyle='butt', alpha=0.9, zorder=3)
    for c_ in ('C1', 'C2', 'C3'):
        pa, pb = [G.SB_PINS[(c_, n)] for n in (('GAS_AN', 'GND') if c_ == 'C3' else ('+', '-'))]
        ax.plot([X(pa[0]), X(pb[0])], [pa[1], pb[1]], color='#d98a1e', lw=10, solid_capstyle='round', alpha=0.9, zorder=3)
    # TSL2591 breakout outline (flat, on top of the copper side; header on the south edge, body 25.4 x 17.78 mm north of the pad row)
    t0 = G.SB_TSL_S0
    xa, xb = t0 - 2.5 - 0.5 * 0, t0 + 7.5
    ya, yb = G.SB_TSL_R - 6.0, G.SB_TSL_R + 1.0
    xs = sorted((X(xa - 0.5), X(xb - 0.5)))
    ax.add_patch(Rectangle((xs[0], ya - 0.5), xs[1] - xs[0], yb - ya + 1.0 - 0.0, fc='#8fd18f', ec='#2e7d32', lw=1.6, ls='--', alpha=0.28, zorder=2))
    ax.text((xs[0] + xs[1]) / 2, ya + 0.35, 'Adafruit TSL2591 (face up, window clear)', fontsize=7, ha='center', color='#1b5e20', zorder=8, weight='bold')
    for i, nm in enumerate(G.SB_TSL_PADS):
        if nm not in G.SB_TSL_FITTED:
            ax.text(X(t0 + i), G.SB_TSL_R - 0.5, nm + ' (no pin)', fontsize=5.2, ha='center', va='center', color='#2e7d32', zorder=8)
    for (t, nm), (s, r) in G.SB_PINS.items():
        mech = t == 'J1' and int(nm) in G.SB_J1_MECH
        ax.add_patch(Rectangle((X(s) - 0.36, r - 0.36), 0.72, 0.72, fc='#bbbbbb' if mech else '#111111', ec='k', lw=0.8, zorder=5))
        lab = {'J1': 'J1-%s', 'J2': 'J2-%s', 'TSL1': '%s'}.get(t, t + ' %s') % nm
        ax.text(X(s), r + 0.62, lab, fontsize=5.6, ha='center', va='center', zorder=6, color='#111111')
    side = ('COMPONENT side (underside, looking up at the board: left-right MIRROR of the copper side)' if mirror else
            'COPPER side (board plugged on J1/J2, strips vertical; solder here; J2 header at the bottom)')
    ax.set_title('Study room node stripboard %d x %d: %s' % (S, R, side), fontsize=11)
    leg = ['strip letters A..V left to right (copper-side view), hole numbers 1..17 top to bottom',
           'red X = knife cut between the two holes named (cut the copper strip fully through)',
           'black squares = socket / header / component leads soldered here; grey = mechanical-only J1 socket pins (nothing connected)',
           'coloured lines = insulated wire links on the component side; coloured strips = nets: ' + ', '.join(sorted(PALETTE)),
           'J1 pins at the top (hole 1 = outer row, 2 = inner), J2 at the bottom (hole 15 = inner, 16 = outer); J2c# = J2 column number',
           'TSL2591: 1x6 male header on strips M..R, hole 13: pins 2 (3Vo) and 6 (INT) pulled out; I2C wires J1/J2 -> strips P/Q soldered to the J1 socket pin tails',
           'ESP-01S socket (strips G..J, holes 11/12) points DOWN, the module hangs under the board, antenna up (pinout mirrored: see README)']
    leg.append('cuts: ' + '   '.join('c%d = %s|%s' % (k, G.hole_name(s, r), G.hole_name(s, r + 1)) for k, (s, r) in enumerate(G.SB_CUTS, 1)))
    for i, t in enumerate(leg):
        ax.text(-2.0, R + 0.9 + 0.55 * i, t, fontsize=7.5, va='center')
    fn = os.path.join(OUT, '%s_stripboard_%s.png' % (BASE, 'component_side' if mirror else 'copper_side'))
    fig.savefig(fn, dpi=130, bbox_inches='tight')
    plt.close(fig)
    return fn


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    for m in (False, True):
        print('wrote', draw(m))
