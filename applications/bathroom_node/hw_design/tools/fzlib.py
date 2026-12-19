"""Small helpers shared by gen_fritzing.py and check_fritzing.py.

SVG geometry: find the centre of an element (by id) in inches, honouring
nested transforms, the viewBox and the physical width/height of the file.
Fritzing places connectors at the centre of the element's bounding box and
uses 90 px per inch for scene coordinates.
"""
import math
import re
import xml.etree.ElementTree as ET

DPI = 90.0  # Fritzing scene units per inch


def _num(s):
    return [float(x) for x in re.findall(r'[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?', s)]


def _mat_mul(a, b):
    # 2D affine as (a,b,c,d,e,f): x' = a x + c y + e ; y' = b x + d y + f
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1],
            a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


IDENT = (1, 0, 0, 1, 0, 0)


def parse_transform(t):
    m = IDENT
    if not t:
        return m
    for name, args in re.findall(r'(\w+)\s*\(([^)]*)\)', t):
        v = _num(args)
        if name == 'matrix':
            n = tuple(v[:6])
        elif name == 'translate':
            n = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == 'scale':
            n = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == 'rotate':
            a = math.radians(v[0])
            r = (math.cos(a), math.sin(a), -math.sin(a), math.cos(a), 0, 0)
            if len(v) == 3:
                n = _mat_mul(_mat_mul((1, 0, 0, 1, v[1], v[2]), r), (1, 0, 0, 1, -v[1], -v[2]))
            else:
                n = r
        else:
            continue
        m = _mat_mul(m, n)
    return m


def _apply(m, x, y):
    return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])


def _local_points(el):
    tag = el.tag.split('}')[-1]
    g = lambda k, d=0.0: float(el.get(k, d))
    if tag == 'circle':
        cx, cy, r = g('cx'), g('cy'), g('r')
        return [(cx - r, cy - r), (cx + r, cy + r)]
    if tag == 'ellipse':
        cx, cy, rx, ry = g('cx'), g('cy'), g('rx'), g('ry')
        return [(cx - rx, cy - ry), (cx + rx, cy + ry)]
    if tag == 'rect':
        x, y, w, h = g('x'), g('y'), g('width'), g('height')
        return [(x, y), (x + w, y + h)]
    if tag == 'line':
        return [(g('x1'), g('y1')), (g('x2'), g('y2'))]
    if tag in ('polygon', 'polyline'):
        v = _num(el.get('points', ''))
        return list(zip(v[0::2], v[1::2]))
    if tag == 'path':  # coarse: absolute coordinates only (good enough for bboxes we use)
        v = _num(el.get('d', ''))
        return list(zip(v[0::2], v[1::2]))
    if tag == 'g':
        pts = []
        for ch in el:
            m = parse_transform(ch.get('transform'))
            pts += [_apply(m, *p) for p in _local_points(ch)]
        return pts
    return []


class Svg:
    def __init__(self, path_or_text, illustrator_px_dpi=None):
        text = path_or_text
        if not text.lstrip().startswith('<'):
            text = open(path_or_text, encoding='utf-8').read()
        self.text = text
        self.root = ET.fromstring(text.encode('utf-8'))
        w, h = self.root.get('width'), self.root.get('height')
        vb = _num(self.root.get('viewBox', ''))
        self.w_in = self._to_in(w, illustrator_px_dpi)
        self.h_in = self._to_in(h, illustrator_px_dpi)
        if len(vb) == 4:
            self.vb = vb
        else:
            self.vb = [0, 0, float(_num(w)[0]), float(_num(h)[0])]
        self.sx = self.w_in / self.vb[2]
        self.sy = self.h_in / self.vb[3]
        self._index()

    def _to_in(self, s, px_dpi):
        v = _num(s)[0]
        if s.endswith('in'):
            return v
        if s.endswith('mm'):
            return v / 25.4
        if s.endswith('cm'):
            return v / 2.54
        if s.endswith('pt'):
            return v / 72.0
        # px or unitless: Illustrator files are 72 dpi, others 90
        dpi = px_dpi or (72.0 if 'Illustrator' in self.text[:600] else 90.0)
        return v / dpi

    def _index(self):
        self.ids = {}

        def walk(el, m):
            m2 = _mat_mul(m, parse_transform(el.get('transform')))
            i = el.get('id')
            if i is not None:
                self.ids[i] = (el, m2)
            for ch in el:
                walk(ch, m2)
        walk(self.root, IDENT)

    def bbox(self, id_):
        el, m = self.ids[id_]
        # m already includes the element's own transform
        pts = [_apply(m, *p) for p in _local_points(el)]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)

    def center_in(self, id_):
        x0, y0, x1, y1 = self.bbox(id_)
        return (((x0 + x1) / 2 - self.vb[0]) * self.sx, ((y0 + y1) / 2 - self.vb[1]) * self.sy)

    def has(self, id_):
        return id_ in self.ids
