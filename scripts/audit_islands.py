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

    def zone_of(x, y):
        if not sections:
            return 'ALL'
        sx, sy, title = min(sections, key=lambda s: math.hypot(s[0] - x, s[1] - y))
        return title

    # Rule 18: same signal net appearing as >=2 NetLabels in one functional zone
    zones = {}
    for e in labels:
        net = str(e.get('net', ''))
        if is_power(net) or e.get('x') is None:
            continue
        z = zone_of(e['x'], e['y'])
        zones.setdefault((z, net), []).append((e['primitiveId'], e['x'], e['y']))
    islands = [{'zone': z, 'net': net, 'labels': pts}
               for (z, net), pts in sorted(zones.items()) if len(pts) >= 2]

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
        'summary': {'sections': len(sections), 'signal_labels': len(zones),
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
