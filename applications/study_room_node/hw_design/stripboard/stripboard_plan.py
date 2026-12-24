#!/usr/bin/env python3
"""Stripboard shield for the study room node: plugs into the FPB-RX140's female Arduino headers J9, J10, J12.

COPPER side UP, modules and pin headers underneath (plastic side), their legs come up through the holes and are soldered on
the copper. All views: from above on the copper, mounted position (J10/J12 at the top), so nothing has to be mirrored.
Strips 1..24 left to right, holes 1..21 top to bottom; the builder's board is cut across all strips at hole row 12.
Checks the plan (net of every copper piece, clearance to J1/J2) and draws it.

  python3 stripboard_plan.py [photo.jpg out.png]    # with a photo of the board: also draws the plan on it
"""
import os
import sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

COLS, ROWS, MID = 24, 21, 12
# Arduino header pins: strip of each pin (standard Arduino positions; J10 really sits 0.4 hole = 1 mm further right)
HDR = {}
HDR.update({('J10', 10 - i): (3 + i, 1) for i in range(10)})
HDR.update({('J12', 8 - i): (14 + i, 1) for i in range(8)})
HDR.update({('J9', 1 + i): (7 + i, 20) for i in range(8)})
HDR.update({('J11', 1 + i): (16 + i, 20) for i in range(6)})
FIT = {('J10', 10): 'SCL', ('J10', 9): 'SDA', ('J10', 7): 'GND', ('J12', 5): 'D4', ('J12', 2): 'D1/TX', ('J12', 1): 'D0/RX',
       ('J9', 2): 'IOREF', ('J9', 4): '3.3V', ('J9', 7): 'GND'}
# modules underneath, seen through the board from above: sensor / chips face down
PINS = {('BME', n): (1 + i, 8) for i, n in enumerate(('VCC', 'GND', 'SCL', 'SDA', 'SDO', 'CS'))}
PINS.update({('ESP', n): (16 + i, 7) for i, n in enumerate(('TX', 'EN', 'RST', '3V3'))})
PINS.update({('ESP', n): (16 + i, 8) for i, n in enumerate(('GND', 'IO2', 'IO0', 'RX'))})
BODY = {'BME': (0.45, 7.35, 6.1, 5.4), 'ESP': (14.7, 6.4, 5.6, 9.75)}     # x, y, w, h in holes
CUTS = [6, 16, 17, 18, 19]                                                 # extra cuts between holes 7 and 8
R, K, G, B, = '#d01616', '#222222', '#138a3d', '#1f5fd0'
LINKS = [('A', (1, 10), (8, 14), R, 'BME VCC to J9-2 IOREF (3.3 V)', []), ('B', (2, 4), (6, 4), K, 'BME GND to J10-7 GND', []),
         ('C', (19, 5), (10, 14), R, 'ESP 3V3 to J9-4 3.3 V', [(14, 5)]), ('D', (16, 10), (13, 14), K, 'ESP GND to J9-7 GND', []),
         ('E', (16, 3), (21, 3), G, 'ESP TX to J12-1 D0/RX', []), ('F', (19, 10), (20, 10), B, 'ESP RX to J12-2 D1/TX', [])]
WANT = [{('J9', 2), ('BME', 'VCC')}, {('J10', 7), ('BME', 'GND')}, {('J10', 10), ('BME', 'SCL')}, {('J10', 9), ('BME', 'SDA')},
        {('J9', 4), ('ESP', '3V3')}, {('J9', 7), ('ESP', 'GND')}, {('J12', 1), ('ESP', 'TX')}, {('J12', 2), ('ESP', 'RX')},
        {('J12', 5), ('ESP', 'EN')}, {('BME', 'SDO')}, {('BME', 'CS')}, {('ESP', 'RST')}, {('ESP', 'IO0')}, {('ESP', 'IO2')}]


def piece(c, r):
    return c, (r > MID) + (r > 7 and c in CUTS)


def nets(links):
    par = {}

    def find(x):
        while par.setdefault(x, x) != x:
            x = par[x]
        return x
    for ln in links:
        par[find(piece(*ln[1]))] = find(piece(*ln[2]))
    out = {}
    for who, hole in list(PINS.items()) + [(p, HDR[p]) for p in FIT]:
        out.setdefault(find(piece(*hole)), set()).add(who)
    return sorted(map(sorted, out.values()))


def check():
    want = sorted(map(sorted, WANT))
    assert nets(LINKS) == want, 'wrong nets: %s' % [n for n in nets(LINKS) if n not in want]
    holes = [h for ln in LINKS for h in ln[1:3]] + list(PINS.values()) + [HDR[p] for p in FIT]
    assert len(set(holes)) == len(holes) and all(1 <= c <= COLS and 1 <= r <= ROWS and r != MID for c, r in holes)
    for i in range(len(LINKS)):
        assert nets(LINKS[:i] + LINKS[i + 1:]) != want, 'link not needed'
    for c in CUTS:
        CUTS.remove(c)
        assert nets(LINKS) != want, 'cut %d not needed' % c
        CUTS.append(c)
        CUTS.sort()
    for x, y, w, h in BODY.values():      # J1 = strips 5-24, holes 3-4; J2 = holes 17-18: tall pins under the board
        assert y + h < 16.5 and (y > 4.5 or x + w < 4.5)
    print('PASS: %d pins, %d links, %d extra cuts, nets as in wiring/' % (len(FIT), len(LINKS), len(CUTS)))


def draw(ax, xy, s, photo):
    """xy(c, r) -> position on the axes; s = hole pitch there."""
    def box(x, y, w, h, **k):
        p = [xy(x, y), xy(x + w, y), xy(x + w, y + h), xy(x, y + h)]
        ax.add_patch(plt.Polygon(p, **k))
    fs = 1.0
    if not photo:
        ax.add_patch(Rectangle((0.3, 0.3), COLS + 0.4, ROWS + 0.4, fc='#c9b48a', ec='#6b5a2e', lw=1.5))
        for c in range(1, COLS + 1):
            for a, b in ((0.4, MID - 0.3), (MID + 0.1, ROWS + 0.6)):
                ax.add_patch(Rectangle((c - 0.37, a), 0.74, b - a, fc='#e0a57e', lw=0))
            for r in range(1, ROWS + 1):
                ax.plot(c, r, 'o', ms=4.2, color='#6b4326', zorder=2)
        ax.add_patch(Rectangle((0.3, MID - 0.3), COLS + 0.4, 0.4, fc='white', lw=0, zorder=2))
        ax.text(COLS + 0.8, MID - 0.05, 'your cut', va='center', fontsize=10, color='#555555')
    for r in range(1, ROWS + 1):
        ax.text(*xy(-0.1, r), str(r), ha='center', va='center', fontsize=9 * fs, color='#222222')
    for c in range(1, COLS + 1):
        ax.text(*xy(c, ROWS + 1.0), str(c), ha='center', va='center', fontsize=9 * fs, weight='bold', color='#222222')
    for k, col, txt, ty in (('BME', '#5b2a86', 'BME680 underneath\nsensor facing DOWN', 9.4), ('ESP', '#123f7a', 'ESP-01S\nunderneath\nchips DOWN\n\nantenna\nthis end', 12.9)):
        x, y, w, h = BODY[k]
        box(x, y, w, h, fc=col, ec=col, alpha=0.22, lw=0, zorder=3)
        box(x, y, w, h, fill=False, ec=col, lw=2.2, ls='--', zorder=3)
        ax.text(*xy(x + w / 2, ty), txt, ha='center', va='center', fontsize=8.5, weight='bold', color=col, zorder=4,
                bbox=dict(fc='white', ec='none', alpha=0.8, pad=1.5))
    for c in CUTS:
        for d in (1, -1):
            a, b = xy(c - 0.42, 7.5 - 0.2 * d), xy(c + 0.42, 7.5 + 0.2 * d)
            ax.plot([a[0], b[0]], [a[1], b[1]], color='#ff0000', lw=3.2, zorder=9)
    for (part, n), (c, r) in PINS.items():
        nc = n in ('SDO', 'CS', 'RST', 'IO0', 'IO2')
        box(c - 0.36, r - 0.27, 0.72, 0.54, fc='#8a8a8a' if nc else '#111111', ec='white', lw=0.8, zorder=8)
        ax.text(*xy(c, r), n, ha='center', va='center', fontsize=7, color='white', weight='bold', zorder=10)
    for p, name in FIT.items():
        c, r = HDR[p]
        ax.plot(*xy(c, r), 's', ms=12, mfc='#ffd21f', mec='black', zorder=8)
        top = r == 1
        ax.text(*xy(c, r - 0.95 if top else r + 1.95), '%s-%d\n%s' % (p[0], p[1], name), ha='center', va='bottom' if top else 'top',
                fontsize=7.6, weight='bold', color='#222222')
    for name, a, b, col, _, via in LINKS:
        pts = [xy(*q) for q in [a] + via + [b]]
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color='white', lw=6.5, zorder=5, solid_joinstyle='round')
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=col, lw=4.2, zorder=6, solid_joinstyle='round')
        for q in (a, b):
            ax.plot(*xy(*q), 'o', ms=13, mfc=col, mec='white', mew=1.2, zorder=8)
            ax.text(*xy(*q), name, ha='center', va='center', fontsize=8.5, color='white', weight='bold', zorder=9)
    ax.set_aspect('equal')
    ax.axis('off')


def legend(fig, x, y):
    rows = ['%s  strip %d hole %d  to  strip %d hole %d:  %s' % (n, a[0], a[1], b[0], b[1], t) for n, a, b, _, t, _ in LINKS]
    fig.text(x, y, 'WIRES (insulated, on the copper side)\n' + '\n'.join(rows), fontsize=10.5, va='bottom', linespacing=1.45)
    fig.text(x + 0.5, y, 'Yellow = the only 9 header pins to fit (underneath, long ends down).\n'
             'Red X = cut strips 6, 16, 17, 18, 19 between holes 7 and 8.\n'
             'Black = module pins, soldered directly (no socket: too high).\n'
             'Grey = module pins that stay unconnected.\n'
             'Direct over the strip, no wire: SCL, SDA, ESP EN.\n'
             'J10 pins: bend about 1 mm to the right, that header is off the grid.', fontsize=10.5, va='bottom', linespacing=1.45)


def main():
    check()
    here = os.path.dirname(os.path.abspath(__file__))
    fig, ax = plt.subplots(figsize=(13.5, 14.2))
    draw(ax, lambda c, r: (c, r), 1, False)
    ax.set_xlim(-0.8, COLS + 3)
    ax.set_ylim(ROWS + 3.2, -1.6)
    fig.suptitle('Study room node shield, seen from ABOVE on the COPPER side (as mounted)', fontsize=15, y=0.985)
    fig.subplots_adjust(left=0.02, right=0.99, top=0.965, bottom=0.155)
    legend(fig, 0.05, 0.015)
    fig.savefig(os.path.join(here, 'study_room_stripboard.png'), dpi=105)
    if len(sys.argv) > 2:
        import numpy as np
        from PIL import Image, ImageOps
        im = ImageOps.exif_transpose(Image.open(sys.argv[1])).rotate(90, expand=True)
        k = im.size[0] / 1699
        # holes measured in the photo (1699 px wide): (strip, hole) -> pixel; least squares homography
        obs = {(1, 1): (212, 364), (7, 1): (568, 368), (13, 1): (916, 373), (21, 1): (1373, 380), (1, 11): (181, 939), (13, 11): (918, 941),
               (24, 11): (1572, 943), (1, 13): (173, 1062), (13, 13): (922, 1063), (24, 13): (1587, 1062), (1, 20): (153, 1508), (7, 20): (541, 1507),
               (21, 20): (1427, 1500), (1, 6): (197, 645), (13, 6): (918, 651), (24, 6): (1558, 660), (24, 17): (1606, 1311), (13, 17): (924, 1313), (1, 17): (161, 1312)}
        A, b = [], []
        for (c, r), (u, v) in obs.items():
            A += [[c, r, 1, 0, 0, 0, -u * c, -u * r], [0, 0, 0, c, r, 1, -v * c, -v * r]]
            b += [u, v]
        h = np.append(np.linalg.lstsq(np.array(A, float), np.array(b, float), rcond=None)[0], 1).reshape(3, 3)

        def xy(c, r):
            u, v, w = h @ (c, r, 1)
            return u / w, v / w
        print('photo fit error, px: %.1f' % max(np.hypot(*(np.array(xy(*p)) - q)) for p, q in obs.items()))
        fig, ax = plt.subplots(figsize=(13.5, 13.4))
        ax.imshow(im.resize((1699, int(im.size[1] / k))))
        draw(ax, xy, 60, True)
        ax.set_xlim(60, 1699)
        ax.set_ylim(1760, 240)
        fig.suptitle('The same plan on your board (copper side up, J10 / J12 at the top)', fontsize=15, y=0.985)
        fig.subplots_adjust(left=0.01, right=0.99, top=0.965, bottom=0.01)
        fig.savefig(sys.argv[2], dpi=105)


main()
