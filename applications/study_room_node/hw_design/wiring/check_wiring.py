#!/usr/bin/env python3
"""Validate FPB_RX140_study_room_wiring.fzz (jumper-wire diagram) without Fritzing.

For breadboard and schematic view:
  * geometry: every wire end must sit exactly (<= 0.05 px) on a part connector or on another wire end (no dangling ends),
  * connectivity built from the wire GEOMETRY (union of coincident ends, wire = conductor) must equal the expected netlist exactly
    (nothing extra connected, nothing missing),
  * the connections stored in the .fz XML (<connects>) must give the same nets as the geometry.
PCB view: parts placed, no wires (the PCB view is not used).
Also: no capacitor / resistor / stripboard / MQ / TSL part in the sketch.
Usage: check_wiring.py [file.fzz]      check_wiring.py --selftest   (mutation test: moving one wire end must make the check FAIL)
"""
import os
import shutil
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'tools'))
import gen_fritzing as G  # noqa: E402

DEFAULT = os.path.join(HERE, 'FPB_RX140_study_room_wiring.fzz')
TOL = 0.05
VIEWS = {'breadboardView': 'breadboardWire', 'schematicView': 'schematicTrace'}

# expected nets: (instance title, connector NAME)
EXPECTED = {
    '3V3': {('FPB1', 'J9-4'), ('U1', '3V3')},
    'GND': {('FPB1', 'J9-6'), ('U1', 'GND')},
    'ESP_EN': {('FPB1', 'J12-5'), ('U1', 'EN')},
    'ESP_TX': {('U1', 'TXD'), ('FPB1', 'J12-1')},
    'ESP_RX': {('FPB1', 'J12-2'), ('U1', 'RXD')},
    'BME_3V3': {('FPB1', 'J9-2'), ('BME1', 'VCC')},
    'BME_GND': {('FPB1', 'J10-7'), ('BME1', 'GND')},
    'I2C_SDA': {('FPB1', 'J10-9'), ('BME1', 'SDA')},
    'I2C_SCL': {('FPB1', 'J10-10'), ('BME1', 'SCL')},
    'LOG_TX': {('FPB1', 'J2-13'), ('UART1', 'RXD')},
    'LOG_GND': {('FPB1', 'J2-10'), ('UART1', 'GND')},
}
FORBIDDEN_MODULE_WORDS = ('Cap_', 'Res_', 'Stripboard', 'MQ_', 'TSL', 'capacitor', 'resistor', 'ceramic', 'Resistor')


class UF:
    def __init__(self):
        self.p = {}

    def find(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def load(fzz):
    z = zipfile.ZipFile(fzz)
    names = z.namelist()
    fz = [n for n in names if n.endswith('.fz')][0]
    root = ET.fromstring(z.read(fz))
    parts = {}          # modelIndex -> (title, G.Part)
    wires = []          # dicts
    modules = []
    for inst in root.iter('instance'):
        mod = inst.get('moduleIdRef')
        idx = inst.get('modelIndex')
        title = inst.find('title').text
        modules.append(mod)
        if mod == 'WireModuleID':
            for vname in VIEWS:
                v = inst.find('views/' + vname)
                if v is None:
                    continue
                g = v.find('geometry')
                x, y = float(g.get('x')), float(g.get('y'))
                conns = {}
                for c in v.iter('connector'):
                    conns[c.get('connectorId')] = [(cc.get('modelIndex'), cc.get('connectorId')) for cc in c.iter('connect')]
                wires.append({'idx': idx, 'view': vname, 'layer': v.get('layer'),
                              'p0': (x + float(g.get('x1')), y + float(g.get('y1'))),
                              'p1': (x + float(g.get('x2')), y + float(g.get('y2'))), 'conns': conns})
            continue
        if mod == 'TwoLayerRectanglePCBModuleID':
            continue
        files = {n: z.read(n).decode('utf-8') for n in names if mod in n}
        part = G.Part(files, title)
        for vname in ('breadboardView', 'schematicView', 'pcbView'):
            v = inst.find('views/' + vname)
            if v is not None and v.find('geometry') is not None:
                g = v.find('geometry')
                part.pos[vname] = (float(g.get('x')), float(g.get('y')))
        part.links = {}
        for vname in ('breadboardView', 'schematicView'):
            v = inst.find('views/' + vname)
            if v is None:
                continue
            for c in v.iter('connector'):
                part.links.setdefault(vname, {})[c.get('connectorId')] = [(cc.get('modelIndex'), cc.get('connectorId')) for cc in c.iter('connect')]
        parts[idx] = (title, part)
    return parts, wires, modules


def check(fzz, verbose=True):
    errors = []
    err = errors.append
    parts, wires, modules = load(fzz)
    for m in modules:
        for w in FORBIDDEN_MODULE_WORDS:
            if w in m:
                err('forbidden part in the sketch: %s' % m)
    titles = sorted(t for t, _ in parts.values())
    if titles != sorted(['FPB1', 'U1', 'NOTES1', 'UART1', 'BME1']):
        err('unexpected part list: %s' % titles)
    for view, layer in VIEWS.items():
        ws = [w for w in wires if w['view'] == view and w['layer'] == layer]
        if not ws:
            err('%s: no wires' % view)
            continue
        # connector positions
        cpos = []       # (x, y, title, name, idx, cid)
        for idx, (title, part) in parts.items():
            if view not in part.pos or view not in part.svgs:
                continue
            for cid, info in part.conn.items():
                if view not in info:
                    continue
                x, y = part.scene(view, cid)
                cpos.append((x, y, title, info['name'], idx, cid))
        uf = UF()
        ends = []
        for w in ws:
            uf.union(('w', w['idx'], 0), ('w', w['idx'], 1))
            for k in (0, 1):
                ends.append((w['p0'] if k == 0 else w['p1'], ('w', w['idx'], k)))
        # geometry: end on connector
        used_conn = set()
        for pt, node in ends:
            hit = [c for c in cpos if abs(c[0] - pt[0]) <= TOL and abs(c[1] - pt[1]) <= TOL]
            other = [n for p2, n in ends if n[:2] != node[:2] and abs(p2[0] - pt[0]) <= TOL and abs(p2[1] - pt[1]) <= TOL]
            if not hit and not other:
                err('%s: dangling wire end %s of wire %s' % (view, tuple(round(v, 2) for v in pt), node[1]))
            for c in hit:
                uf.union(node, ('c', c[4], c[5]))
                used_conn.add((c[2], c[3]))
            for n2 in other:
                uf.union(node, n2)
        groups = {}
        for node in list(uf.p):
            groups.setdefault(uf.find(node), set()).add(node)
        names = {(c[4], c[5]): (c[2], c[3]) for c in cpos}
        nets = []
        for g in groups.values():
            mem = {names[(n[1], n[2])] for n in g if n[0] == 'c'}
            if mem:
                nets.append(mem)
        exp = list(EXPECTED.values())
        for e in exp:
            if e not in nets:
                err('%s: expected net missing/different: %s' % (view, sorted(e)))
        for n in nets:
            if n not in exp:
                err('%s: unexpected net: %s' % (view, sorted(n)))
        # XML <connects> must give the same nets as the geometry
        uf2 = UF()
        for w in ws:
            uf2.union(('w', w['idx'], 0), ('w', w['idx'], 1))
            for cid, lst in w['conns'].items():
                k = 0 if cid == 'connector0' else 1
                for (mi, mc) in lst:
                    if mi in parts:
                        uf2.union(('w', w['idx'], k), ('c', mi, mc))
                    else:
                        uf2.union(('w', w['idx'], k), ('w', mi, 0 if mc == 'connector0' else 1))
        groups2 = {}
        for node in list(uf2.p):
            groups2.setdefault(uf2.find(node), set()).add(node)
        nets2 = []
        for g in groups2.values():
            mem = {names[(n[1], n[2])] for n in g if n[0] == 'c' and (n[1], n[2]) in names}
            if mem:
                nets2.append(mem)
        for n in nets2:
            if n not in nets:
                err('%s: XML connection net differs from geometry: %s' % (view, sorted(n)))
        for n in nets:
            if n not in nets2:
                err('%s: geometry net not stored in the XML connections: %s' % (view, sorted(n)))
        if verbose:
            print('%s: %d wire segments, %d nets, every wire end on a connector/wire end' % (view, len(ws), len(nets)))
    # PCB: no wires
    pcb = [w for w in wires if w['view'] == 'pcbView']
    if pcb:
        err('pcb view has wires')
    return errors


def mutate(src, dst, view):
    """Move the last end of the first wire of `view` by 5 px (breaks the exact connector hit)."""
    zin = zipfile.ZipFile(src)
    with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as zout:
        for n in zin.namelist():
            data = zin.read(n)
            if n.endswith('.fz'):
                root = ET.fromstring(data)
                done = False
                for inst in root.iter('instance'):
                    if inst.get('moduleIdRef') != 'WireModuleID' or done:
                        continue
                    v = inst.find('views/' + view)
                    if v is None:
                        continue
                    g = v.find('geometry')
                    g.set('x2', '%.4f' % (float(g.get('x2')) + 5.0))
                    done = True
                data = ET.tostring(root, encoding='utf-8')
            zout.writestr(n, data)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == '--selftest':
        base = check(DEFAULT, verbose=False)
        if base:
            print('FAIL: unmutated file already fails:', base[:3])
            return 1
        tmp = tempfile.mkdtemp()
        try:
            ok = True
            for view in VIEWS:
                m = os.path.join(tmp, 'mut_%s.fzz' % view)
                mutate(DEFAULT, m, view)
                e = check(m, verbose=False)
                print('mutation (%s, wire end moved 5 px): %s (%d errors)' % (view, 'detected' if e else 'NOT DETECTED', len(e)))
                ok = ok and bool(e)
            print('SELFTEST PASS' if ok else 'SELFTEST FAIL')
            return 0 if ok else 1
        finally:
            shutil.rmtree(tmp)
    fzz = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    errors = check(fzz)
    for e in errors:
        print('ERROR:', e)
    if errors:
        print('FAIL: %d error(s)' % len(errors))
        return 1
    print('PASS: breadboard + schematic netlists match the expected %d nets exactly (%s)' % (len(EXPECTED), os.path.basename(fzz)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
