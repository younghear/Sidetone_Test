# -*- coding: utf-8 -*-
"""Rules 18 & 19 audit: no signal label islands inside a functional block, and
power/ground symbols must never cover or crowd a component.

Usage:
    python scripts/audit_islands.py text_dump.json geom.json [--clearance 5]

Rule 18  A signal net (non power/GND) must not appear as two or more disconnected
         NetLabels inside the same functional zone.  Zone membership is assigned
         by the nearest section comment (sch_PrimitiveText) centre.  Within one
         zone, join the points with a real wire instead of relying on same-name
         labels; cross-zone signals legitimately use NetLabel (rule 5).
Rule 19  A NetFlag's *glyph* AND its name text must keep >= clearance (5 px)
         from every component symbol body, and two flags of the same net must
         not be stacked on / pressed against the same component.

geom.json accepts either normalized {REF:{body,pins}} or the raw CLI dump
{REF:{geom,pins}} with '__<flagId>' glyph-body entries.
"""
import argparse
import json
import math
import re
import sys

POWER_RE = re.compile(r'(^|[+_-])(5V|3V3|VCC|ACC|VB|GND|AGND|DGND|LINE_GND|VREF|V_REF)($|[+_-])', re.I)


def rect_of(bb):
    return (bb['minX'], bb['minY'], bb['maxX'], bb['maxY'])


def rect_gap(a, b):
    dx = max(a[0] - b[2], b[0] - a[2], 0)
    dy = max(a[1] - b[3], b[1] - a[3], 0)
    return round(math.hypot(dx, dy), 2)


def body_of(g):
    if g.get('body'):
        return tuple(g['body'])
    bbs = [e.get('bodyBBox') for e in g.get('geom', []) if isinstance(e, dict) and e.get('bodyBBox')]
    if bbs:
        return (min(b['minX'] for b in bbs), min(b['minY'] for b in bbs),
                max(b['maxX'] for b in bbs), max(b['maxY'] for b in bbs))
    return None


def flag_rect(it, flag_bodies):
    fid = it.get('primitiveId')
    if fid in flag_bodies:
        return flag_bodies[fid]
    x, y = it.get('x'), it.get('y')
    if x is None or y is None:
        return None
    rot = int(it.get('rotation') or 0) % 360
    corners = [(-10.5, 0.0), (10.5, 0.0), (-10.5, 19.0), (10.5, 19.0)]
    if rot == 90:
        corners = [(-dy, dx) for dx, dy in corners]
    elif rot == 180:
        corners = [(-dx, -dy) for dx, dy in corners]
    elif rot == 270:
        corners = [(dy, -dx) for dx, dy in corners]
    xs = [x + dx for dx, dy in corners]
    ys = [y + dy for dx, dy in corners]
    return (min(xs), min(ys), max(xs), max(ys))


def is_power(net):
    return bool(POWER_RE.search(str(net)))


def audit(dump, geom, clearance=5.0):
    flag_bodies = {k[2:]: body_of(v) for k, v in geom.items()
                   if k.startswith('__') and body_of(v)}
    bodies = {k: body_of(v) for k, v in geom.items()
              if not k.startswith('__') and body_of(v)}
    sections = []
    for t in dump.get('texts', []):
        c = str(t.get('content', ''))
        if re.match(r'^\s*\d+\.', c) and t.get('bbox'):
            bb = rect_of(t['bbox'])
            sections.append(((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2, c[:50]))
    labels = [e for e in dump.get('items', []) if e.get('type') == 'NetLabel']
    flags = [e for e in dump.get('items', []) if e.get('type') == 'NetFlag']

    # Infer the 2x2 module grid from the widest empty gaps between component bodies:
    # y_split = widest vertical gap (separates upper/lower functional rows),
    # x_split = widest horizontal gap among upper-row bodies (separates left/right columns).
    # Nearest-title Euclidean distance misassigns labels near a column boundary.
    def widest_gap(intervals):
        best, split = 0.0, None
        for (_, lo), (hi, _) in zip(intervals, intervals[1:]):
            if hi - lo > best:
                best, split = hi - lo, (lo + hi) / 2
        return split

    y_split = widest_gap(sorted((b[1], b[3]) for b in bodies.values()))
    upper = [b for b in bodies.values() if (b[1] + b[3]) / 2 > (y_split or 0)]
    x_split = widest_gap(sorted((b[0], b[2]) for b in upper))
    cell_title = {}
    for sx, sy, title in sections:
        cell_title[(sx >= x_split if x_split is not None else False,
                    sy >= y_split if y_split is not None else False)] = title

    def zone_of(x, y):
        if not sections:
            return 'ALL'
        key = (x >= x_split if x_split is not None else False,
               y >= y_split if y_split is not None else False)
        return cell_title.get(key,
                              min(sections, key=lambda s: math.hypot(s[0] - x, s[1] - y))[2])

    # Rule 18: same signal net appearing as >=2 NetLabels in *physically disconnected*
    # wire components inside one functional zone.  JLCEDA stores `net` per wire object,
    # so every wire segment needs an anchored NetLabel to keep its name even after the
    # segments are joined by real wires.  Labels on physically connected wires are
    # therefore legitimate; only disconnected same-name label islands fail.
    wires = [e for e in dump.get('items', []) if e.get('type') == 'Wire' and e.get('line')]

    def on_seg(p, a, b, tol=0.65):
        x, y = p
        (x1, y1), (x2, y2) = a, b
        if abs(x1 - x2) < 1e-6:
            return abs(x - x1) <= tol and min(y1, y2) - tol <= y <= max(y1, y2) + tol
        if abs(y1 - y2) < 1e-6:
            return abs(y - y1) <= tol and min(x1, x2) - tol <= x <= max(x1, x2) + tol
        return False

    parent = list(range(len(wires)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def wires_touch(w1, w2):
        pts1 = w1['line']
        pts2 = w2['line']
        return (any(on_seg(p, a, b)
                    for p in pts1 for a, b in zip(w2['line'], w2['line'][1:])) or
                any(on_seg(p, a, b)
                    for p in pts2 for a, b in zip(w1['line'], w1['line'][1:])))

    for i in range(len(wires)):
        for j in range(i + 1, len(wires)):
            if wires[i].get('net') != wires[j].get('net'):
                continue
            if wires_touch(wires[i], wires[j]):
                ra, rb = find(i), find(j)
                if ra != rb:
                    parent[rb] = ra

    def label_comp(e):
        x, y = e.get('x'), e.get('y')
        if x is None or y is None:
            return None
        # a NetLabel's anchor lies on its parent wire (or within 2 px of it)
        for i, w in enumerate(wires):
            if w.get('primitiveId') == e.get('parentId'):
                return find(i)
        best = None
        for i, w in enumerate(wires):
            if w.get('net') != e.get('net'):
                continue
            if any(on_seg((x, y), a, b, 2.0)
                   for a, b in zip(w['line'], w['line'][1:])):
                return find(i)
        return None

    groups = {}
    for e in labels:
        net = str(e.get('net', ''))
        if is_power(net) or e.get('x') is None:
            continue
        z = zone_of(e['x'], e['y'])
        groups.setdefault((z, net), []).append(
            (label_comp(e), e['primitiveId'], e['x'], e['y']))
    islands = []
    for (z, net), entries in sorted(groups.items()):
        comps = {c for c, *_ in entries if c is not None}
        if len(comps) >= 2:
            islands.append({'zone': z, 'net': net,
                            'labels': [(pid, x, y) for _, pid, x, y in entries]})

    # Rule 19: flag glyph / name text clearance from component bodies
    clashes = []
    for f in flags:
        fr = flag_rect(f, flag_bodies)
        tr = rect_of(f['bbox']) if f.get('bbox') else None
        for ref, br in sorted(bodies.items()):
            for part, rr in (('glyph', fr), ('name', tr)):
                if not rr:
                    continue
                gap = rect_gap(rr, br)
                if gap < clearance:
                    clashes.append({'flag': f.get('primitiveId'), 'net': f.get('net'),
                                    'part': part, 'body_ref': ref, 'gap': gap,
                                    'flag_rect': rr, 'body_rect': br})
    # multiple flags pressed against the same component (<= 15 px from body)
    crowded = []
    for ref, br in sorted(bodies.items()):
        near = []
        for f in flags:
            fr = flag_rect(f, flag_bodies)
            if fr and rect_gap(fr, br) <= 15:
                near.append((f.get('net'), rect_gap(fr, br)))
        if len(near) >= 2:
            crowded.append({'body_ref': ref, 'flags': near})
    ok = not (islands or clashes or crowded)
    return {
        'summary': {'sections': len(sections), 'signal_labels': len(groups),
                    'island_labels': len(islands), 'flag_body_clashes': len(clashes),
                    'crowded_components': len(crowded), 'clearance_px': clearance,
                    'ok': ok},
        'islands': islands, 'clashes': clashes, 'crowded': crowded,
    }


def main():
    ap = argparse.ArgumentParser(description="Rules 18 & 19 signal-island / flag-occlusion audit")
    ap.add_argument('text_dump')
    ap.add_argument('geom')
    ap.add_argument('--clearance', type=float, default=5.0)
    ap.add_argument('-o', '--out', default=None)
    a = ap.parse_args()
    dump = json.load(open(a.text_dump, encoding='utf-8'))
    if isinstance(dump, dict) and isinstance(dump.get('value'), dict):
        dump = dump['value']
    geom = json.load(open(a.geom, encoding='utf-8'))
    rep = audit(dump, geom, a.clearance)
    s = rep['summary']
    print("sections=%d signal_nets=%d island_labels=%d flag_body_clashes=%d crowded_components=%d"
          % (s['sections'], s['signal_labels'], s['island_labels'],
             s['flag_body_clashes'], s['crowded_components']))
    for i in rep['islands']:
        print("  ISLAND", i['zone'], '|', i['net'], i['labels'])
    for c in rep['clashes'][:15]:
        print("  OCCLUSION", c['net'], c['part'], 'vs', c['body_ref'], 'gap=%.2f' % c['gap'])
    for c in rep['crowded'][:10]:
        print("  CROWDED", c['body_ref'], c['flags'])
    print("RESULT", "PASS" if s['ok'] else "FAIL")
    if a.out:
        json.dump(rep, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    sys.exit(0 if s['ok'] else 1)


if __name__ == '__main__':
    main()
