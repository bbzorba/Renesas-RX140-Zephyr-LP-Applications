#!/usr/bin/env python3
"""Validate FPB_RX140_bathroom_shield.fzz (ESP-01S + MQ-2 gas interface) without Fritzing.

* unzip + parse every XML file (fz, fzp, svg); reject scripts / external references in SVGs
* rebuild connectivity per view (wires, part buses) and check that the netlist matches the specification
  EXACTLY (3V3, GND, ESP_TX, ESP_RX, ESP_RST; no other J1/J2 pin and no GPIO0/GPIO2 connected), in breadboard,
  schematic and PCB view; no two nets may be shorted; no dangling wire ends
* geometric DRC of the PCB: copper clearance between different nets per layer (>= 0.254 mm), trace widths
  (signals >= 0.3 mm, 3V3/GND >= 0.6 mm), trace ends on their pads, all copper inside the board,
  0 vias, the ESP-01S antenna keep-out (no copper on either layer), C1/C2 close to U1 3V3/GND
* STRIPBOARD (breadboard view): strip-level connectivity model (strips, knife cuts, wire links, component leads) must give exactly the
  intended netlist (no shorts, no opens); cut list and link list are printed; the fz buses must equal the model
* shield sockets J1/J2 sit exactly on the FPB-RX140 header pins (pin n on pin n), shield outline clear of the Arduino headers
"""
import math
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fzlib import Svg, parse_transform, _mat_mul, _apply, IDENT  # noqa: E402
import gen_fritzing as G  # noqa: E402  (geometry constants only)

FZZ = sys.argv[1] if len(sys.argv) > 1 else G.FZZ
KEEPOUT_MM = 0.254
PXMM = 90.0 / 25.4
BB_FZP = os.path.join(G.FRITZING_CORE, 'core/breadboard2.fzp')
errors, notes = [], []
err = errors.append

# expected nets: (instance title, connector NAME). J1 pin names are the Pmod pin numbers.
NETS = {
    '3V3': [('J2', str(G.J2_VCC)), ('U1', '3V3'), ('U1', 'EN'), ('C1', '+'), ('C2', '+'), ('TSL1', 'VIN')],
    'GND': [('J2', str(G.J2_GND)), ('U1', 'GND'), ('C1', '-'), ('C2', '-')],
    'ESP_TX (ESP TXD -> PD1)': [('U1', 'TXD'), ('J2', str(G.J2_PD1))],
    'ESP_RX (PD0 -> ESP RXD)': [('J2', str(G.J2_PD0)), ('U1', 'RXD')],
    'ESP_RST (PD2 -> RST)': [('J2', str(G.J2_PD2)), ('U1', 'RST')],
    '5V': [('J4', '+5V'), ('J3', 'VCC5')],
    'GAS_AO': [('J3', 'AO'), ('R1', 'A')],
    'GAS_AN (-> J2-33 P41/AN001)': [('R1', 'B'), ('R2', 'A'), ('C3', 'GAS_AN'), ('J2', str(G.J2_GAS))],
}
NETS['GND'] += [('J4', 'GND'), ('J3', 'GND'), ('R2', 'B'), ('C3', 'GND'), ('TSL1', 'GND')]
NETS['I2C_SDA (J1 P17 -> TSL2591 SDA)'] = [('J1', str(G.J1_SDA)), ('TSL1', 'SDA')]
NETS['I2C_SCL (J1 P16 -> TSL2591 SCL)'] = [('J1', str(G.J1_SCL)), ('TSL1', 'SCL')]
# the routed PCB version carries NO light sensor: TSL1 (breadboard + schematic only) and the two J1 I2C pins are not part of the PCB netlist
PCB_SKIP_NETS = ('I2C_SDA (J1 P17 -> TSL2591 SDA)', 'I2C_SCL (J1 P16 -> TSL2591 SCL)')
PCB_SKIP_MEMBERS = {('TSL1', 'VIN'), ('TSL1', 'GND')}
POWER_NETS = ('3V3', 'GND', '5V')
ALLTITLES = ('J1', 'J2', 'U1', 'C1', 'C2', 'J3', 'J4', 'R1', 'R2', 'C3', 'TSL1')
USED_J2 = {G.J2_VCC, G.J2_GND, G.J2_PD2, G.J2_PD1, G.J2_PD0, G.J2_GAS}
USED_J1 = {G.J1_SDA, G.J1_SCL}
UNCONNECTED = [('J1', str(n)) for n in range(1, 41) if n not in USED_J1] + [('J2', str(n)) for n in range(1, 41) if n not in USED_J2] \
    + [('U1', 'GPIO0'), ('U1', 'GPIO2'), ('J3', 'DO'), ('TSL1', '3Vo'), ('TSL1', 'INT')]
UNCONNECTED_PCB_EXTRA = [('J1', str(n)) for n in sorted(USED_J1)]   # unconnected on the routed PCB
BB_OPTIONAL = set()

z = zipfile.ZipFile(FZZ)
files = {n: z.read(n) for n in z.namelist()}
print('fzz entries:', len(files))
for n, data in files.items():
    try:
        ET.fromstring(data)
    except ET.ParseError as e:
        err('XML parse error in %s: %s' % (n, e))
    if n.endswith('.svg'):
        t = data.decode('utf-8', 'replace')
        if re.search(r'<script|xlink:href\s*=\s*["\'](?!#)|\bhref\s*=\s*["\'](?!#)|@import|url\(\s*["\']?(http|//)|<foreignObject', t, re.I):
            err('suspicious content in %s' % n)
fz_name = [n for n in files if n.endswith('.fz')][0]
root = ET.fromstring(files[fz_name])

fzps = {}
for n, data in files.items():
    if n.startswith('part.') and n.endswith('.fzp'):
        r = ET.fromstring(data)
        fzps[r.get('moduleId')] = (n, r)


def part_info(r):
    conns = {}
    for c in r.iter('connector'):
        d = {'name': c.get('name')}
        for v in c.find('views'):
            d[v.tag] = [(p.get('layer'), p.get('svgId'), p.get('terminalId'), p.get('hybrid') == 'yes') for p in v.findall('p')]
        conns[c.get('id')] = d
    buses = [[m.get('connectorId') for m in b.findall('nodeMember')] for b in r.iter('bus')]
    imgs = {}
    for v in r.find('views'):
        lay = v.find('layers')
        if lay is not None:
            imgs[v.tag] = lay.get('image')
    return conns, buses, imgs


inst = {}
for i in root.find('instances'):
    d = {'module': i.get('moduleIdRef'), 'title': (i.findtext('title') or ''), 'views': {}}
    for v in (i.find('views') if i.find('views') is not None else []):
        g = v.find('geometry')
        d['views'][v.tag] = {'layer': v.get('layer'), 'geom': g.attrib if g is not None else {},
                             'conns': [(c.get('connectorId'), c.get('layer'),
                                        [(k.get('modelIndex'), k.get('connectorId'), k.get('layer')) for k in c.iter('connect')])
                                       for c in v.iter('connector')]}
        we = v.find('wireExtras')
        if we is not None:
            d['views'][v.tag]['extras'] = we.attrib
    inst[i.get('modelIndex')] = d
by_title = {d['title']: k for k, d in inst.items()}
missing = [t for t in ['FPB1', 'SB1', 'J1', 'J2', 'U1', 'C1', 'C2', 'J3', 'J4', 'R1', 'R2', 'C3', 'MQ1', 'TSL1'] if t not in by_title]
if missing:
    err('missing instances: %s' % missing)


class UF:
    def __init__(self):
        self.p = {}

    def f(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def u(self, a, b):
        self.p[self.f(a)] = self.f(b)


bb_buses = [[m.get('connectorId') for m in b.findall('nodeMember')] for b in ET.parse(BB_FZP).getroot().iter('bus')]


def build(view):
    uf = UF()
    for mi, d in inst.items():
        v = d['views'].get(view)
        if not v:
            continue
        if d['module'] == 'WireModuleID':
            uf.u((mi, 'connector0'), (mi, 'connector1'))
        for cid, layer, cons in v['conns']:
            for (omi, ocid, ol) in cons:
                if omi not in inst:
                    err('%s: dangling connect to modelIndex %s' % (view, omi))
                    continue
                back = [c for c in inst[omi]['views'].get(view, {}).get('conns', []) if c[0] == ocid]
                if not any(mi == x[0] and cid == x[1] for c in back for x in c[2]):
                    err('%s: connect %s.%s -> %s.%s not mirrored' % (view, d['title'], cid, inst[omi]['title'], ocid))
                uf.u((mi, cid), (omi, ocid))
        if d['module'] in fzps:
            for bus in part_info(fzps[d['module']][1])[1]:
                for m in bus[1:]:
                    uf.u((mi, bus[0]), (mi, m))
        if view == 'breadboardView' and d['module'].startswith('Breadboard'):
            for bus in bb_buses:
                for m in bus[1:]:
                    uf.u((mi, bus[0]), (mi, m))
    return uf


def member_cid(title, name):
    mi = by_title[title]
    if name.startswith('#'):
        return mi, name[1:]
    conns = part_info(fzps[inst[mi]['module']][1])[0]
    c = [k for k, d in conns.items() if d['name'] == name]
    if len(c) != 1:
        err('%s: connector named %s found %d times' % (title, name, len(c)))
    return mi, c[0]




def is_hybrid(mi, cid, view):
    mod = inst[mi]['module']
    if mod not in fzps:
        return False
    c = part_info(fzps[mod][1])[0].get(cid)
    return bool(c and c.get(view) and all(p[3] for p in c[view]))


results = {}
for view in ('breadboardView', 'schematicView', 'pcbView'):
    uf = build(view)
    ok = 0
    groups = {}
    for net, members in NETS.items():
        if view == 'pcbView' and net in PCB_SKIP_NETS:
            continue
        live = [member_cid(t, n) for t, n in members if not (view == 'breadboardView' and (t, n) in BB_OPTIONAL)
                and not (view == 'pcbView' and (t, n) in PCB_SKIP_MEMBERS)]
        live = [m for m in live if not is_hybrid(m[0], m[1], view)]
        roots = {uf.f(m) for m in live}
        if len(roots) == 1:
            ok += 1
        else:
            err('%s: net %s is split into %d groups (unrouted)' % (view, net, len(roots)))
        for r in roots:
            groups.setdefault(r, set()).add(net)
    for r, s in groups.items():
        if len(s) > 1:
            err('%s: short between %s' % (view, sorted(s)))
    # the connectors that must stay unconnected: nothing but their own pin (and, in the breadboard, the FPB/breadboard pin it sits in)
    for t, n in UNCONNECTED + (UNCONNECTED_PCB_EXTRA if view == 'pcbView' else []):
        mi_, cid_ = member_cid(t, n)
        root_ = uf.f((mi_, cid_))
        for (omi, ocid) in [k for k in list(uf.p) if uf.f(k) == root_ and k != (mi_, cid_)]:
            od = inst[omi]
            if (t, n) == ('J3', 'DO') and view == 'breadboardView' and (od['module'] == 'WireModuleID' or od['title'] == 'MQ1'):
                continue    # breadboard only: the DO wire to the MQ module (n.c. on the shield)
            if od['module'] == 'WireModuleID' or od['title'] in ALLTITLES:
                err('%s: %s.%s must be unconnected but shares a net with %s.%s' % (view, t, n, od['title'], ocid))
    dangling = 0
    for mi, d in inst.items():
        v = d['views'].get(view)
        if d['module'] != 'WireModuleID' or not v:
            continue
        have = {c[0] for c in v['conns'] if c[2]}
        for k in ('connector0', 'connector1'):
            if k not in have:
                dangling += 1
                err('%s: wire %s (%s) end %s is not connected' % (view, mi, d['title'], k))
    nn = len(NETS) - (len(PCB_SKIP_NETS) if view == 'pcbView' else 0)
    results[view] = '%d/%d nets complete (exactly the specified netlist), %d dangling wire ends' % (ok, nn, dangling)
for v, r in results.items():
    print('%-15s %s' % (v, r))

# breadboard only: MQ-2 module wired to J3, 5 V from FPB J7 pin 3 wired to J4 (no external supply)
ufb = build('breadboardView')
def _root(t, n):
    return ufb.f(member_cid(t, n))
for (t, n), (t2, n2) in ((('MQ1', 'VCC'), ('J3', 'VCC5')), (('MQ1', 'GND'), ('J3', 'GND')), (('MQ1', 'DO'), ('J3', 'DO')),
                         (('MQ1', 'AO'), ('J3', 'AO')), (('FPB1', 'J7-3'), ('J4', '+5V')), (('FPB1', 'J7-3'), ('MQ1', 'VCC'))):
    if _root(t, n) != _root(t2, n2):
        err('breadboard: %s.%s is not wired to %s.%s' % (t, n, t2, n2))
print('breadboard: MQ-2 module VCC/GND/DO/AO wired to J3; 5 V from FPB J7 pin 3 wired to J4 +5V (no external supply)')

# ---------- PCB geometric DRC (mm) ----------
uf = build('pcbView')
shapes = []
vias = [mi for mi, d in inst.items() if d['module'] == 'ViaModuleID']
for mi, d in inst.items():
    if 'via' in d['module'].lower() and d['module'] != 'ViaModuleID':
        err('unknown via module %s' % d['module'])


def pcb_svg_for(mi):
    img = part_info(fzps[inst[mi]['module']][1])[2]['pcbView']
    view, fname = img.split('/', 1)
    return Svg(files['svg.%s.%s' % (view, fname)].decode('utf-8'))


pads_tht = []   # (title, cid, centre) for keep-out check
for mi, d in inst.items():
    if d['module'] not in fzps or 'pcbView' not in d['views']:
        continue
    s = pcb_svg_for(mi)
    g = d['views']['pcbView']['geom']
    ox, oy = float(g['x']) / PXMM, float(g['y']) / PXMM
    k = s.sx * 25.4
    conns = part_info(fzps[d['module']][1])[0]
    svgid2cid = {}
    for cid, cd in conns.items():
        for layer, sid, tid, hyb in cd.get('pcbView', []):
            if not hyb:
                svgid2cid[sid] = cid

    def walk(el, m, layers):
        m2 = _mat_mul(m, parse_transform(el.get('transform')))
        lid = el.get('id')
        lay2 = layers | ({lid} if lid in ('copper0', 'copper1') else set())
        tag = el.tag.split('}')[-1]
        if lay2 and tag in ('circle', 'rect', 'ellipse', 'path'):
            cid = svgid2cid.get(lid)
            net = uf.f((mi, cid)) if cid else ('iso', mi, lid or id(el))
            if tag == 'circle':
                cx, cy = _apply(m2, float(el.get('cx', 0)), float(el.get('cy', 0)))
                r = float(el.get('r')) + float(el.get('stroke-width', 0)) / 2
                c = (ox + (cx - s.vb[0]) * k, oy + (cy - s.vb[1]) * k)
                for L in lay2:
                    shapes.append({'kind': 'c', 'layer': L, 'net': net, 'c': c, 'r': r * k, 'who': '%s.%s' % (d['title'], cid or lid)})
                if len(lay2) == 2 and float(el.get('stroke-width', 0)) > 0:
                    pads_tht.append((d['title'], cid, c))
            else:
                x0, y0, x1, y1 = s.bbox(lid) if lid else (0, 0, 0, 0)
                for L in lay2:
                    shapes.append({'kind': 'r', 'layer': L, 'net': net,
                                   'rect': (ox + x0 * k, oy + y0 * k, ox + x1 * k, oy + y1 * k), 'who': '%s.%s' % (d['title'], cid or lid)})
        for ch in el:
            walk(ch, m2, lay2)
    walk(s.root, IDENT, set())

# vias: a ring on both copper layers; geometry like the Hole (2 px margin at 90 dpi)
for mi in vias:
    d = inst[mi]
    el = [i for i in root.find('instances') if i.get('modelIndex') == mi][0]
    props = {p.get('name'): p.get('value') for p in el.findall('property')}
    hole, ring = (float(x.replace('mm', '')) for x in props['hole size'].split(','))
    g = d['views']['pcbView']['geom']
    off = hole / 2 + ring + 25.4 * 2 / 90.0
    c = (float(g['x']) / PXMM + off, float(g['y']) / PXMM + off)
    net = uf.f((mi, 'connector0'))
    for L in ('copper0', 'copper1'):
        shapes.append({'kind': 'c', 'layer': L, 'net': net, 'c': c, 'r': hole / 2 + ring, 'who': '%s.connector0' % d['title']})
    pads_tht.append((d['title'], 'connector0', c))
    layers = {cl for cid, cl, cons in d['views']['pcbView']['conns'] if cons}
    if layers != {'copper0', 'copper1'}:
        err('%s has traces only on %s' % (d['title'], sorted(layers)))
    notes.append('%s at (%.2f, %.2f) mm, hole %.1f mm, ring %.1f mm' % (d['title'], c[0], c[1], hole, ring))

traces = []
for mi, d in inst.items():
    v = d['views'].get('pcbView')
    if d['module'] != 'WireModuleID' or not v:
        continue
    g = v['geom']
    if int(g.get('wireFlags', 0)) & 4 == 0:
        continue
    x, y = float(g['x']), float(g['y'])
    p0 = ((x + float(g['x1'])) / PXMM, (y + float(g['y1'])) / PXMM)
    p1 = ((x + float(g['x2'])) / PXMM, (y + float(g['y2'])) / PXMM)
    w = float(v['extras']['mils']) * 0.0254
    layer = 'copper1' if v['layer'] == 'copper1trace' else 'copper0'
    net = uf.f((mi, 'connector0'))
    traces.append({'mi': mi, 'p0': p0, 'p1': p1, 'w': w, 'layer': layer, 'net': net, 'conns': v['conns']})
    shapes.append({'kind': 's', 'layer': layer, 'net': net, 'a': p0, 'b': p1, 'r': w / 2, 'who': 'trace %s %s' % (mi, d['title'])})


def d_pt_seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def seg_inter(a, b, c, d):
    def cr(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
    d1, d2, d3, d4 = cr(c, d, a), cr(c, d, b), cr(a, b, c), cr(a, b, d)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def d_seg_seg(a, b, c, d):
    if seg_inter(a, b, c, d):
        return 0.0
    return min(d_pt_seg(a, c, d), d_pt_seg(b, c, d), d_pt_seg(c, a, b), d_pt_seg(d, a, b))


def d_pt_rect(p, r):
    return math.hypot(max(r[0] - p[0], 0, p[0] - r[2]), max(r[1] - p[1], 0, p[1] - r[3]))


def d_seg_rect(a, b, r):
    corners = [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]
    if d_pt_rect(a, r) == 0 or d_pt_rect(b, r) == 0:
        return 0.0
    m = min(d_pt_rect(a, r), d_pt_rect(b, r))
    for i in range(4):
        m = min(m, d_seg_seg(a, b, corners[i], corners[(i + 1) % 4]))
    return m


def gap(s, t):
    if s['kind'] == 'c' and t['kind'] == 'c':
        return math.dist(s['c'], t['c']) - s['r'] - t['r']
    if s['kind'] == 's' and t['kind'] == 's':
        return d_seg_seg(s['a'], s['b'], t['a'], t['b']) - s['r'] - t['r']
    if s['kind'] == 'c' and t['kind'] == 's':
        return d_pt_seg(s['c'], t['a'], t['b']) - s['r'] - t['r']
    if s['kind'] == 'r' and t['kind'] == 'r':
        r, q = s['rect'], t['rect']
        return math.hypot(max(q[0] - r[2], r[0] - q[2], 0), max(q[1] - r[3], r[1] - q[3], 0))
    if s['kind'] == 'r' and t['kind'] == 'c':
        return d_pt_rect(t['c'], s['rect']) - t['r']
    if s['kind'] == 'r' and t['kind'] == 's':
        return d_seg_rect(t['a'], t['b'], s['rect']) - t['r']
    return gap(t, s)


viol = []
min_gap = 1e9
for i in range(len(shapes)):
    for j in range(i + 1, len(shapes)):
        s, t = shapes[i], shapes[j]
        if s['layer'] != t['layer'] or s['net'] == t['net']:
            continue
        if s['kind'] != 's' and t['kind'] != 's' and s['who'].split('.')[0] == t['who'].split('.')[0]:
            continue
        gp = gap(s, t)
        if s['kind'] == 's' or t['kind'] == 's':
            min_gap = min(min_gap, gp)
        if gp < KEEPOUT_MM - 1e-6:
            viol.append((round(gp, 3), s['layer'], s['who'], t['who']))
for v in sorted(viol):
    err('DRC clearance %.3f mm < %.3f on %s: %s <-> %s' % (v[0], KEEPOUT_MM, v[1], v[2], v[3]))
print('PCB: %d copper shapes, %d trace segments (%d top, %d bottom), %d vias, min trace clearance to other nets = %.3f mm'
      % (len(shapes), len(traces), sum(t['layer'] == 'copper1' for t in traces), sum(t['layer'] == 'copper0' for t in traces),
         len(vias), min_gap))

for net, members in NETS.items():
    if net in PCB_SKIP_NETS:
        continue
    mi, cid = member_cid(*[m for m in members if not is_hybrid(*member_cid(*m), 'pcbView') and m not in PCB_SKIP_MEMBERS][0])
    root_ = uf.f((mi, cid))
    ws = [t['w'] for t in traces if t['net'] == root_]
    need = 0.6 if net in POWER_NETS else 0.3
    if not ws:
        err('no traces on net %s' % net)
    elif min(ws) + 1e-4 < need:
        err('trace width %.3f mm < %.2f mm on %s' % (min(ws), need, net))

pad_center = {}
for s in shapes:
    if s['kind'] == 'c':
        pad_center[s['who']] = s['c']
title_of = {mi: d['title'] for mi, d in inst.items()}
tr_by_mi = {t['mi']: t for t in traces}
for t in traces:
    for key, pt in (('connector0', t['p0']), ('connector1', t['p1'])):
        cons = [c for c in t['conns'] if c[0] == key]
        if not cons or not cons[0][2]:
            err('trace %s %s is unconnected' % (t['mi'], key))
            continue
        for (omi, ocid, ol) in cons[0][2]:
            if omi in tr_by_mi:
                o = tr_by_mi[omi]
                q = o['p0'] if ocid == 'connector0' else o['p1']
            else:
                q = pad_center.get('%s.%s' % (title_of[omi], ocid))
            if q is None or math.dist(pt, q) > 0.01:
                err('trace %s %s end %s not on %s.%s (%s)' % (t['mi'], key, pt, title_of[omi], ocid, q))


# ---------- board outline, antenna keep-out, orientation, capacitors ----------
board = None
for mi, d in inst.items():
    if d['module'] == 'TwoLayerRectanglePCBModuleID':
        g = d['views']['pcbView']['geom']
        el = [i for i in root.find('instances') if i.get('modelIndex') == mi][0]
        props = {p.get('name'): p.get('value') for p in el.findall('property')}
        bx, by = float(g['x']) / PXMM, float(g['y']) / PXMM
        bw, bh = float(props['width']), float(props['height'])
        board = (bx, by, bw, bh)
        # copper must stay inside the board outline (the ESP-01S antenna overhangs the left edge, copper-free)
        for s in shapes:
            if s['kind'] == 'c':
                x0, y0, x1, y1 = s['c'][0] - s['r'], s['c'][1] - s['r'], s['c'][0] + s['r'], s['c'][1] + s['r']
            elif s['kind'] == 'r':
                x0, y0, x1, y1 = s['rect']
            else:
                x0, x1 = min(s['a'][0], s['b'][0]) - s['r'], max(s['a'][0], s['b'][0]) + s['r']
                y0, y1 = min(s['a'][1], s['b'][1]) - s['r'], max(s['a'][1], s['b'][1]) + s['r']
            if x0 < bx + KEEPOUT_MM or y0 < by + KEEPOUT_MM or x1 > bx + bw - KEEPOUT_MM or y1 > by + bh - KEEPOUT_MM:
                err('copper outside/too close to board edge: %s' % s['who'])
        print('board %.2f x %.2f mm at (%.2f, %.2f) mm (scene)' % (bw, bh, bx, by))
if board is None:
    err('no PCB board instance')
bx, by = (board[0], board[1]) if board else (0, 0)
if board and (abs(board[2] - G.BOARD_W) > 1e-6 or abs(board[3] - G.BOARD_H) > 1e-6):
    err('board size differs from the generator constants')


def bpad(who):
    c = pad_center.get(who)
    return None if c is None else (c[0] - bx, c[1] - by)


# vias: must be zero
if vias:
    err('%d vias present, 0 expected' % len(vias))
print('vias: %d (0 expected)' % len(vias))

# shield sockets: pads at the FPB header positions (FPB frame), 2.54 mm pitch; pin-1 positions as in the manual
for which, fn, title in ((1, G.j1_xy, 'J1'), (2, G.j2_xy, 'J2')):
    for n in range(1, 41):
        want = (fn(n)[0] - G.SX0, fn(n)[1] - G.SY0)
        got = bpad('%s.connector%d' % (title, n - 1))
        if got is None or math.dist(want, got) > 0.005:
            err('%s pad %d at %s, expected %s' % (title, n, got, want))
if abs(G.j1_xy(1)[0] - 71.18) > 1e-6 or abs(G.j1_xy(1)[1] - (55 - 46.55)) > 1e-6:
    err('J1 pin 1 is not at the right end of the outer row (x 71.18, y 46.55 from the bottom)')
if abs(G.j2_xy(1)[0] - 22.92) > 1e-6 or abs(G.j2_xy(1)[1] - (55 - 8.45)) > 1e-6:
    err('J2 pin 1 is not at the left end of the outer row (x 22.92, y 8.45 from the bottom)')
for n in range(1, 40):
    for fn in (G.j1_xy, G.j2_xy):
        a_, b_ = fn(n), fn(n + 1)
        dx = abs(a_[0] - b_[0]); dy = abs(a_[1] - b_[1])
        if n % 2 == 1 and not (dx < 1e-9 and abs(dy - G.PITCH) < 1e-6):
            err('pin %d/%d are not one column, 2.54 mm apart' % (n, n + 1))
# every used J2 pin is the one in the specification (column 4 inner, 5 inner, 12 inner, 13 outer, 13 inner)
for n, (col, row) in {G.J2_VCC: (4, 'inner'), G.J2_GND: (5, 'inner'), G.J2_PD2: (12, 'inner'), G.J2_PD1: (13, 'outer'), G.J2_PD0: (13, 'inner')}.items():
    x, y = G.j2_xy(n)
    if abs(x - (22.92 + 2.54 * (col - 1))) > 1e-6 or abs(y - (55 - 10.99 if row == 'inner' else 55 - 8.45)) > 1e-6:
        err('J2 pin %d is not column %d %s' % (n, col, row))
# the socket pads sit on the header pins: plug links in the breadboard view are checked in gen_fritzing (pin n on pin n)
# shield outline inside x 19..75, y 5.5..49.5 and clear of the Arduino header rows (y 3.37 / 51.63, +-1.27 body)
if board:
    ox0, oy0 = G.SX0, G.SY0
    if not (ox0 >= 19 - 1e-6 and ox0 + board[2] <= 75 + 1e-6 and oy0 >= 5.5 - 1e-6 and oy0 + board[3] <= 49.5 + 1e-6):
        err('shield outline x %.1f..%.1f, y %.1f..%.1f is outside 19..75 / 5.5..49.5' % (ox0, ox0 + board[2], oy0, oy0 + board[3]))
    ard_top, ard_bot = G.ARD_TOP_Y + 1.27, G.ARD_BOT_Y - 1.27
    gap_arduino = min(oy0 - ard_top, ard_bot - (oy0 + board[3]))
    if gap_arduino < 0.5:
        err('shield is %.2f mm from the Arduino headers' % gap_arduino)
    print('shield outline x %.1f..%.1f, y %.1f..%.1f mm (FPB frame): %.2f mm from the Arduino header bodies (J10/J12, J9/J11), they stay free'
          % (ox0, ox0 + board[2], oy0, oy0 + board[3], gap_arduino))
# ESP socket pads
for nm, col, row in G.ESP_PINS:
    want = (G.esp_xy(nm)[0] - G.SX0, G.esp_xy(nm)[1] - G.SY0)
    got = bpad('U1.connector%d' % [p[0] for p in G.ESP_PINS].index(nm))
    if got is None or math.dist(want, got) > 0.005:
        err('U1 pad %s at %s, expected %s' % (nm, got, want))
print('J1 / J2: 40 pads each on the FPB header pins (pin n on pin n, J1 pin 1 right end outer row, J2 pin 1 left end outer row)')

# ESP-01S antenna: no copper of any net on either layer inside the keep-out (module antenna end + margin)
kx0, ky0, kx1, ky1 = (G.ANT_KEEPOUT[0] - G.SX0 + bx, G.ANT_KEEPOUT[1] - G.SY0 + by, G.ANT_KEEPOUT[2] - G.SX0 + bx, G.ANT_KEEPOUT[3] - G.SY0 + by)
ant_min = 1e9
for s_ in shapes:
    if s_['kind'] == 'c':
        dd = d_pt_rect(s_['c'], (kx0, ky0, kx1, ky1)) - s_['r']
    elif s_['kind'] == 's':
        dd = d_seg_rect(s_['a'], s_['b'], (kx0, ky0, kx1, ky1)) - s_['r']
    else:
        dd = gap(s_, {'kind': 'r', 'rect': (kx0, ky0, kx1, ky1)})
    ant_min = min(ant_min, dd)
    if dd < 0:
        err('copper %s inside the ESP-01S antenna keep-out' % s_['who'])
print('ESP-01S antenna keep-out (%.1f..%.1f, %.1f..%.1f mm, board frame): copper free on both layers, nearest copper %.2f mm away'
      % (G.ANT_KEEPOUT[0], G.ANT_KEEPOUT[2], G.ANT_KEEPOUT[1], G.ANT_KEEPOUT[3], ant_min))
if abs(G.ESP_MOD[0] + G.ESP_ANT_L - G.SX0) > 1e-6:
    err('the antenna end of the module does not end at the left shield edge')
# ESP-01S sits in the bottom-left corner region: antenna overhangs the LEFT edge, 8.8 mm
print('ESP-01S in the left corner, antenna overhangs the left shield edge by %.1f mm; module body %.1f..%.1f x %.1f..%.1f mm'
      % (G.ESP_ANT_L, G.ESP_MOD[0], G.ESP_MOD[2], G.ESP_MOD[1], G.ESP_MOD[3]))

# ---- bathroom additions: positions, J2 pin 33, RF/heat distance
if (abs(G.j2_xy(G.J2_GAS)[0] - 63.56) > 1e-6 or abs(G.j2_xy(G.J2_GAS)[1] - (55 - 8.45)) > 1e-6 or G.J2_GAS != 33):
    err('J2 pin 33 is not column 17 outer row (x 63.56, y 8.45 from the bottom)')
for ref, who, want in (('J3-1', 'J3.connector0', (G.JX, G.J3_Y[0])), ('J3-4', 'J3.connector3', (G.JX, G.J3_Y[3])),
                       ('J4-1', 'J4.connector0', (G.JX, G.J4_Y[1])), ('J4-2', 'J4.connector1', (G.JX, G.J4_Y[0])),
                       ('R1.A', 'R1.connector0', G.R1_A), ('R1.B', 'R1.connector1', G.R1_B), ('R2.A', 'R2.connector0', G.R2_A),
                       ('R2.B', 'R2.connector1', G.R2_B), ('C3.0', 'C3.connector0', G.C3_0), ('C3.1', 'C3.connector1', G.C3_1)):
    got = bpad(who)
    exp = (want[0] - G.SX0, want[1] - G.SY0)
    if got is None or math.dist(exp, got) > 0.005:
        err('%s pad at %s, expected %s' % (ref, got, exp))
for k in range(3):
    if abs(bpad('J3.connector%d' % (k + 1))[1] - bpad('J3.connector%d' % k)[1] - G.PITCH) > 1e-6:
        err('J3 pins are not 2.54 mm apart')
if abs(bpad('J4.connector0')[1] - bpad('J4.connector1')[1] - G.PITCH) > 1e-6:
    err('J4 pins are not 2.54 mm apart')
if abs((G.R1_A[0] - G.R1_B[0]) - G.RPITCH) > 1e-6 or abs((G.R2_B[0] - G.R2_A[0]) - G.RPITCH) > 1e-6:
    err('resistor pitch is not 7.62 mm')
# J3 on the right side, far from the ESP-01S (heat + RF)
d_esp = min(math.dist(pad_center['J3.connector%d' % k], pad_center['U1.connector%d' % i]) for k in range(4) for i in range(8))
if G.JX < G.SX0 + 0.75 * G.SW or d_esp < 30.0:
    err('J3 is not on the right side / too close to the ESP-01S (%.1f mm)' % d_esp)
print('J3 (MQ) at x = %.1f mm (right side), %.1f mm from the nearest ESP-01S pad; J4 5V IN above it; R1/R2/C3 divider at x 62..70 mm' % (G.JX, d_esp))
for t in traces:
    pass
# J3 DO has no copper trace
for t in traces:
    for key in ('p0', 'p1'):
        if math.dist(t[key], pad_center['J3.connector2']) < 0.5:
            err('a trace touches J3 DO (must stay n.c.)')
# GAS_AN trace ends on J2 pin 33
if not any(math.dist(t[k], pad_center['J2.connector%d' % (G.J2_GAS - 1)]) < 0.01 for t in traces for k in ('p0', 'p1')):
    err('no trace ends on J2 pin 33')
# no pad of the added parts may be left out of the netlist except J3 DO
# C1 / C2 close to U1 3V3 and GND
for c in ('C1', 'C2'):
    for pin, other in (('connector0', 'U1.connector%d' % [p[0] for p in G.ESP_PINS].index('3V3')),
                       ('connector1', 'U1.connector%d' % [p[0] for p in G.ESP_PINS].index('GND'))):
        a_, b_ = pad_center.get('%s.%s' % (c, pin)), pad_center.get(other)
        dd = math.dist(a_, b_)
        if dd > 12.0:
            err('%s %s is %.1f mm from %s (limit 12 mm)' % (c, pin, dd, other))
        notes.append('%s %s -> %s: %.1f mm' % (c, pin, other, dd))

# ---------- STRIPBOARD strip-level connectivity check ----------
hn = G.hole_name
SBS, SBR = G.SB_STRIPS, G.SB_ROWS
holes_all = {(a, b) for a in range(SBS) for b in range(SBR)}
if SBS > G.SB_STOCK[0] or SBR > G.SB_STOCK[1]:
    err('stripboard piece %dx%d does not fit the stock board %s' % (SBS, SBR, G.SB_STOCK))
# -- sanity of the model
for (a, b) in G.SB_CUTS:
    if not (0 <= a < SBS and 0 <= b < SBR - 1):
        err('cut %s|%s is not between two holes of a strip' % (hn(a, b), hn(a, b + 1)))
if len(set(G.SB_CUTS)) != len(G.SB_CUTS):
    err('duplicate cut')
used = {}
for (t, nm), h in G.SB_PINS.items():
    if h not in holes_all:
        err('%s.%s hole %s outside the board' % (t, nm, h))
    if h in used:
        err('%s.%s and %s.%s share hole %s' % (t, nm, used[h][0], used[h][1], hn(*h)))
    used[h] = (t, nm)
for lab, col, ha, hb in G.SB_LINKS:
    for h in (ha, hb):
        if h not in holes_all:
            err('link %s: hole %s outside the board' % (lab, h))
        if h in used and h not in G.SB_TAIL_HOLES:
            err('link %s ends in the occupied hole %s (%s.%s)' % (lab, hn(*h), used[h][0], used[h][1]))
        if h in G.SB_TAIL_HOLES and used.get(h, ('', ''))[0] != 'J1' and h in used and used[h][0] != 'link':
            err('link %s: tail hole %s is not a J1 socket pin' % (lab, hn(*h)))
        used[h] = ('link', lab)
    if ha == hb:
        err('link %s has the same hole at both ends' % lab)
# links on the same row must not overlap each other (they lie flat on the underside)
for k1, l1 in enumerate(G.SB_LINKS):
    for l2 in G.SB_LINKS[k1 + 1:]:
        if l1[2][1] == l1[3][1] == l2[2][1] == l2[3][1]:
            a1, b1 = sorted((l1[2][0], l1[3][0]))
            a2, b2 = sorted((l2[2][0], l2[3][0]))
            if max(a1, a2) <= min(b1, b2):
                err('links %r and %r overlap on row %d' % (l1[0], l2[0], l1[2][1] + 1))
# every J1/J2 pin hole is where the FPB header pin is (strip x / hole y = FPB header coordinates)
for (t, nm), (a, b) in G.SB_PINS.items():
    if t in ('J1', 'J2'):
        xy = (G.j1_xy if t == 'J1' else G.j2_xy)(int(nm))
        if math.dist(xy, (G.sb_x(a), G.sb_y(b))) > 1e-6:
            err('%s pin %s hole %s is not at the FPB header pin %s' % (t, nm, hn(a, b), xy))
# resistors bridge a 3-hole gap (7.62 mm); R1 stands along its strip over a cut; capacitors on 1 hole
for r_, ex in (('R1', None), ('R2', None)):
    (a0, b0), (a1, b1) = G.SB_PINS[(r_, 'A')], G.SB_PINS[(r_, 'B')]
    if abs(a1 - a0) + abs(b1 - b0) != 3 or (a0 != a1 and b0 != b1):
        err('%s legs are not 3 holes (7.62 mm) apart in a line' % r_)
(a0, b0), (a1, b1) = G.SB_PINS[('R1', 'A')], G.SB_PINS[('R1', 'B')]
if a0 != a1 or not any(c[0] == a0 and b0 <= c[1] < b1 for c in G.SB_CUTS):
    err('R1 must bridge a knife cut on its strip')
for c_ in ('C1', 'C2', 'C3'):
    ha_, hb_ = G.SB_PINS[(c_, 'GAS_AN' if c_ == 'C3' else '+')], G.SB_PINS[(c_, 'GND' if c_ == 'C3' else '-')]
    if abs(ha_[0] - hb_[0]) + abs(ha_[1] - hb_[1]) != 1:
        err('%s legs are not on adjacent holes' % c_)
# -- conductors: strip segments (after the cuts) + wire links
suf = UF()
for sg in G.sb_segments():
    for h in sg[1:]:
        suf.u(sg[0], h)
for lab, col, ha, hb in G.SB_LINKS:
    suf.u(ha, hb)
pin_class = {k: suf.f(h) for k, h in G.SB_PINS.items()}
want = {}
for net, members in NETS.items():
    for m in members:
        want[m] = net
classes = {}
for k, c in pin_class.items():
    classes.setdefault(c, []).append(k)
got = {}
for c, mem in classes.items():
    tags = {want.get(m) for m in mem}
    if len(tags) > 1:
        err('SHORT on the stripboard: %s' % sorted(mem))
    got[c] = tags
for net, members in NETS.items():
    cs = {pin_class[m] for m in members if m in pin_class}
    missing_pins = [m for m in members if m not in pin_class]
    if missing_pins:
        err('net %s: pins not placed on the stripboard: %s' % (net, missing_pins))
    if len(cs) != 1:
        err('OPEN on the stripboard: net %s is split into %d groups' % (net, len(cs)))
for k in pin_class:
    if k not in want:      # fitted but unused pins: must be alone on their conductor (no other pin, no wire link end)
        c = pin_class[k]
        if len(classes[c]) != 1:
            err('unused pin %s.%s shares its conductor with %s' % (k[0], k[1], [m for m in classes[c] if m != k]))
        if any(suf.f(h) == c for lab, col, ha, hb in G.SB_LINKS for h in (ha, hb)):
            err('unused pin %s.%s sits on a conductor that carries a wire link' % k)
for lab, col, ha, hb in G.SB_LINKS:
    for h in (ha, hb):
        if not any(want.get(m) for m in classes.get(suf.f(h), [])):
            err('link %s ends on a conductor with no net pin (dangling): %s' % (lab, hn(*h)))
print('STRIPBOARD %d strips x %d holes (stock %dx%d): %d nets, %d fitted pins, %d knife cuts, %d wire links -> netlist EXACT (no shorts, no opens)'
      % (SBS, SBR, G.SB_STOCK[0], G.SB_STOCK[1], len(NETS), len(pin_class), len(G.SB_CUTS), len(G.SB_LINKS)))
print('  cut list (cut the copper between the two holes):')
for k_, (a, b) in enumerate(G.SB_CUTS, 1):
    print('    c%d strip %s: %s | %s' % (k_, chr(65 + a), hn(a, b), hn(a, b + 1)))
print('  link list (insulated wire, component side):')
for lab, col, ha, hb in G.SB_LINKS:
    print('    %-4s - %-4s  %s' % (hn(*ha), hn(*hb), lab))
# -- TSL2591 breakout (flat, face up, on top of the copper side): body 25.4 x 17.78 mm, pad row at hole row SB_TSL_R, header 2.54 from the south edge
tx0, ty0 = G.sb_x(G.SB_TSL_S0) - 6.35, G.sb_y(G.SB_TSL_R) - 15.24
tx1, ty1 = tx0 + 25.4, ty0 + 17.78
bx0_, bx1_ = G.sb_x(0) - G.PITCH / 2, G.sb_x(SBS - 1) + G.PITCH / 2
by0_, by1_ = G.sb_y(0) - G.PITCH / 2, G.sb_y(SBR - 1) + G.PITCH / 2
if not (tx0 >= bx0_ - 1e-6 and tx1 <= bx1_ + 1e-6 and ty0 >= by0_ - 1e-6 and ty1 <= by1_ + 1e-6):
    err('TSL2591 body %.1f..%.1f x %.1f..%.1f mm is not inside the stripboard piece' % (tx0, tx1, ty0, ty1))
for (t, nm), (a, b) in G.SB_PINS.items():     # no TALL part (pins up: J3 / J4 headers) and no other socket under / inside the breakout outline
    if t in ('J3', 'J4') and tx0 - 1.27 < G.sb_x(a) < tx1 + 1.27 and ty0 - 1.27 < G.sb_y(b) < ty1 + 1.27:
        err('TSL2591 body overlaps the tall header pin %s.%s' % (t, nm))
for nm in G.SB_TSL_PADS:
    if nm not in G.SB_TSL_FITTED and ('TSL1', nm) in G.SB_PINS:
        err('TSL2591 pad %s must stay unfitted (3Vo is a regulator output, INT is n.c.)' % nm)
ant = (G.sb_x(6) - G.PITCH / 2, G.sb_y(0), G.sb_x(9) + G.PITCH / 2, G.sb_y(5))   # ESP-01S antenna end under strips G..J, hole rows 1..6
d_ant = max(tx0 - ant[2], ant[0] - tx1, ty0 - ant[3], ant[1] - ty1, 0)
if d_ant < 1.0:
    err('TSL2591 is only %.1f mm from the ESP-01S antenna area' % d_ant)
print('  TSL2591 body x %.1f..%.1f, y %.1f..%.1f mm (FPB frame): inside the board, clear of J3/J4 pins, %.1f mm beside the ESP-01S antenna area (under strips G..J, holes 1..6); '
      'pads 3Vo / INT unfitted' % (tx0, tx1, ty0, ty1, d_ant))
# -- the Fritzing file must carry exactly this model
sbmi = by_title['SB1']
sb_conns, sb_buses, _ = part_info(fzps[inst[sbmi]['module']][1])
cname = {cid: d['name'] for cid, d in sb_conns.items()}
want_seg = {frozenset(G.sb_cid(*h) for h in sg) for sg in G.sb_segments() if len(sg) > 1}
if {frozenset(b) for b in sb_buses} != want_seg:
    err('fz stripboard buses differ from the cut model')
bbv = inst[sbmi]['views']['breadboardView']['conns']
fz_links, fz_pins = set(), {}
for mi, d in inst.items():
    v = d['views'].get('breadboardView')
    if not v:
        continue
    if d['module'] == 'WireModuleID':
        ends = {}
        for cid, layer, cons in v['conns']:
            for (omi, ocid, ol) in cons:
                if omi == sbmi:
                    ends[cid] = cname[ocid]
        if len(ends) == 2 and d['title'].startswith('Wire Link'):
            fz_links.add(frozenset(ends.values()))
    elif d['title'] not in ('SB1', 'FPB1'):
        for cid, layer, cons in v['conns']:
            for (omi, ocid, ol) in cons:
                if omi == sbmi:
                    pn = part_info(fzps[d['module']][1])[0][cid]['name']
                    fz_pins[(d['title'], pn)] = cname[ocid]
if fz_links != {frozenset((hn(*ha), hn(*hb))) for lab, col, ha, hb in G.SB_LINKS}:
    err('fz wire links differ from SB_LINKS')
if fz_pins != {k: hn(*h) for k, h in G.SB_PINS.items()}:
    err('fz part pins on the stripboard differ from SB_PINS: %s' % (set(fz_pins.items()) ^ {(k, hn(*h)) for k, h in G.SB_PINS.items()}))
print('  fz file: strip buses, %d wire links and %d part pins on the board equal the model' % (len(fz_links), len(fz_pins)))

for n in notes:
    print('note:', n)
if errors:
    print('\nFAILED (%d):' % len(errors))
    for e in errors[:80]:
        print(' -', e)
    sys.exit(1)
print('\nALL CHECKS PASSED')
