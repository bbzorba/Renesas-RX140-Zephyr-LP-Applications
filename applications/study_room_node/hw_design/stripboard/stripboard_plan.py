#!/usr/bin/env python3
"""Stripboard plan for the study room node: ESP-01S socket + BME680 socket, 9 wires to the female Arduino headers.

Checks the plan (every copper piece carries one net, every wire reaches its pin), then draws both sides. Same pins as
wiring/gen_wiring.py. Strips run vertically: A..N left to right, holes 1..8 top to bottom, seen from the component side.
"""
import os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

STRIPS, HOLES = 'ABCDEFGHIJKLMN', 8
# module pins: (part, pin) -> hole. ESP-01S seen from above, antenna towards the bottom edge.
PINS = {}
for s, top, bot in zip('BCDE', ('3V3', 'RST', 'EN', 'TXD'), ('RXD', 'IO0', 'IO2', 'GND')):
    PINS['ESP', top] = (s, 4)
    PINS['ESP', bot] = (s, 5)
for s, n in zip('INMLKJ', ('VCC', 'CS', 'SDO', 'SDA', 'SCL', 'GND')):
    PINS['BME', n] = (s, 5)
CUTS = [(s, 4) for s in 'BCDE']  # between hole 4 and 5
# wire: hole, Arduino header pin, module pin it must reach, colour
WIRES = [(('B', 2), 'J9-4 3.3V', ('ESP', '3V3'), '#c81414'), (('D', 2), 'J12-5 D4', ('ESP', 'EN'), '#f06400'),
         (('E', 2), 'J12-1 D0/RX', ('ESP', 'TXD'), '#1e9e4a'), (('B', 7), 'J12-2 D1/TX', ('ESP', 'RXD'), '#2a6fdb'),
         (('E', 7), 'J9-6 GND', ('ESP', 'GND'), '#303030'), (('I', 7), 'J9-2 IOREF', ('BME', 'VCC'), '#c81414'),
         (('J', 7), 'J10-7 GND', ('BME', 'GND'), '#303030'), (('K', 7), 'J10-10 SCL', ('BME', 'SCL'), '#c9a800'),
         (('L', 7), 'J10-9 SDA', ('BME', 'SDA'), '#00a0a0')]


def piece(hole):
    """Copper piece of a hole: (strip, number of cuts above it)."""
    return hole[0], sum(1 for s, h in CUTS if s == hole[0] and h < hole[1])


def check():
    used = [w[0] for w in WIRES] + list(PINS.values())
    assert len(set(used)) == len(used), 'hole used twice'
    assert all(s in STRIPS and 1 <= h <= HOLES for s, h in used), 'outside the board'
    pieces = {}
    for pin, hole in PINS.items():
        assert piece(hole) not in pieces, '%s and %s are connected' % (pin, pieces.get(piece(hole)))
        pieces[piece(hole)] = pin
    for hole, label, pin, _ in WIRES:
        assert pieces.get(piece(hole)) == pin, '%s does not reach %s' % (label, pin)
    wired = [piece(w[0]) for w in WIRES]
    assert len(set(wired)) == len(wired), 'two wires on one copper piece'
    assert {p for p in PINS} - {w[2] for w in WIRES} == {('ESP', 'RST'), ('ESP', 'IO0'), ('ESP', 'IO2'), ('BME', 'SDO'), ('BME', 'CS')}
    print('PASS: %d wires, %d cuts, every module pin on its own copper piece' % (len(WIRES), len(CUTS)))


def draw(ax, copper):
    n = len(STRIPS)
    x = {s: (n - 1 - i if copper else i) for i, s in enumerate(STRIPS)}
    ax.add_patch(Rectangle((-0.6, 0.4), n + 0.2, HOLES + 0.2, fc='#e9dcc0', ec='#7a6a3a', lw=1.5))
    colour = {piece(w[0]): w[3] for w in WIRES}
    for s in STRIPS:
        ends = [0.5] + [h + 0.5 for c, h in CUTS if c == s] + [HOLES + 0.5]
        for a, b in zip(ends, ends[1:]):
            c = colour.get(piece((s, int(a + 0.5))))
            ax.add_patch(Rectangle((x[s] - 0.36, a + 0.04), 0.72, b - a - 0.08, fc=c or '#d9a45c', alpha=0.45 if c else 0.6, lw=0))
        ax.text(x[s], 0.12, s, ha='center', va='center', weight='bold', fontsize=11)
        for h in range(1, HOLES + 1):
            ax.plot(x[s], h, 'o', ms=4, color='#4a3a20')
    for h in range(1, HOLES + 1):
        ax.text(-0.95, h, str(h), ha='center', va='center', fontsize=10)
    for s, h in CUTS:
        for d in (1, -1):
            ax.plot([x[s] - 0.36, x[s] + 0.36], [h + 0.5 - 0.17 * d, h + 0.5 + 0.17 * d], color='#e00000', lw=2.5, zorder=6)
    if not copper:
        ax.add_patch(Rectangle((-0.3 + 0, 3.2), 5.6, 9.7, fc='#1c4e8c', ec='#12335c', alpha=0.16, lw=1.5))
        ax.text(2.5, 10.4, 'ESP-01S, chips up\nantenna over the edge', ha='center', va='center', fontsize=9, color='#12335c')
        ax.add_patch(Rectangle((7.4, 0.55), 6.1, 5.0, fc='#5b2a86', ec='#3c1a5c', alpha=0.16, lw=1.5))
        ax.text(10.5, 1.9, 'BME680 (CJMCU-680)\nmatch the printed pin names', ha='center', va='center', fontsize=9, color='#3c1a5c')
    for (part, pin), (s, h) in PINS.items():
        ax.add_patch(Rectangle((x[s] - 0.3, h - 0.3), 0.6, 0.6, fc='#111111', zorder=5))
        ax.text(x[s], h, pin, ha='center', va='center', fontsize=6.5, color='white', zorder=7)
    for i, ((s, h), label, _, c) in enumerate(WIRES):
        ax.plot(x[s], h, 'o', ms=13, mfc=c, mec='black', zorder=5)
        ax.text(x[s], h, str(i + 1), ha='center', va='center', fontsize=8, color='white', weight='bold', zorder=7)
    ax.set_xlim(-1.4, n + 0.2)
    ax.set_ylim(13.2, -0.9)
    ax.set_aspect('equal')
    ax.axis('off')
    ax.set_title('COPPER side (mirrored): cut and solder here' if copper else 'COMPONENT side: sockets and wires go in here', fontsize=12)


def main():
    check()
    fig, axes = plt.subplots(1, 2, figsize=(17, 9.6))
    draw(axes[0], False)
    draw(axes[1], True)
    lines = ['%d  hole %s%d  ->  %s   (%s %s)' % (i + 1, w[0][0], w[0][1], w[1], 'ESP-01S' if w[2][0] == 'ESP' else 'BME680', w[2][1])
             for i, w in enumerate(WIRES)]
    fig.text(0.06, 0.02, '\n'.join(lines[:5]), fontsize=11, family='monospace', va='bottom')
    fig.text(0.36, 0.02, '\n'.join(lines[5:]), fontsize=11, family='monospace', va='bottom')
    fig.text(0.66, 0.02, 'Red X = cut the strip between holes 4 and 5 (B, C, D, E).\nBlack = socket pins: 2x4 (ESP-01S), 1x6 (BME680).\n'
             'No other links needed. Everything 3.3 V, J7 on 1-2.\nBefore plugging in the modules: no beep between 3.3 V and GND.',
             fontsize=11, va='bottom')
    fig.suptitle('Study room node on stripboard: %d strips x %d holes, 9 wires to the female Arduino headers' % (len(STRIPS), HOLES), fontsize=14)
    fig.subplots_adjust(left=0.02, right=0.99, top=0.92, bottom=0.14, wspace=0.02)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'study_room_stripboard.png')
    fig.savefig(out, dpi=110)
    print(out)


main()
