#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rule 21 audit: avoidable wire crossings / pin-escape intrusion.

A component must be placed on the side of the existing trunks its net already
occupies, so that no foreign-net wire runs through its pin-escape corridor.
Scripts for rules 12-19 only check text/body clearance and same-net topology;
they cannot tell that a foreign wire passing 5 px from a pin visually cuts the
pin's escape wire.  This audit closes that gap.

Checks (fail criteria):
  - PIN_ESCAPE_CROSS : a foreign-net wire segment passes within `clearance`
                       (default 5 px, inclusive) of a connected component pin.
  - NEAR_ENDPOINT    : a wire endpoint of net A is strictly closer than
                       `clearance` to a foreign-net wire segment.

Reported for human review (rule 4, not an automatic failure):
  - CROSSING         : two different-net orthogonal segments intersect strictly
                       inside both segments (no junction dot).  Review whether
                       moving a component / re-routing can eliminate it.
"""
import argparse
import json
import math
import sys


def pt_seg_dist(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return math.hypot(p[0] - ax, p[1] - ay)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / l2))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))


def proper_cross(a, b, c, d):
    """Orthogonal crossing strictly inside both segments."""
    if a[0] == b[0] and c[1] == d[1]:
        x, y = a[0], c[1]
        if min(a[1], b[1]) < y < max(a[1], b[1]) and \
           min(c[0], d[0]) < x < max(c[0], d[0]):
            return (x, y)
    if a[1] == b[1] and c[0] == d[0]:
        x, y = c[0], a[1]
        if min(c[1], d[1]) < y < max(c[1], d[1]) and \
           min(a[0], b[0]) < x < max(a[0], b[0]):
            return (x, y)
    return None


def audit(dump, pins_doc=None, clearance=5.0):
    items = dump.get('items', [])
    wires = [e for e in items if e.get('type') == 'Wire' and e.get('line')]
    segs = []
    for w in wires:
        for a, b in zip(w['line'], w['line'][1:]):
            segs.append((w.get('net') or '', a, b, w.get('primitiveId')))

    pin_pts = []
    if pins_doc:
        pins = pins_doc.get('value', pins_doc) if isinstance(pins_doc, dict) else pins_doc
        for c in pins.get('comps', ()):
            for p in c.get('pins', ()):
                pin_pts.append((f"{c['designator']}-{p['num']}", (p['x'], p['y'])))

    pin_cross = []
    for name, pt in pin_pts:
        # connected pins: at least one same-net wire passes through the pin
        own = [s for s in segs if pt_seg_dist(pt, s[1], s[2]) <= 0.6]
        if not own:
            continue
        own_nets = {s[0] for s in own}
        for net, a, b, wid in segs:
            if net in own_nets:
                continue
            gap = pt_seg_dist(pt, a, b)
            if gap <= clearance + 1e-6:
                pin_cross.append({'pin': name, 'net': sorted(own_nets)[0],
                                  'foreign_net': net, 'point': list(pt),
                                  'gap': round(gap, 2),
                                  'wire': wid[:8] if wid else None})

    near = []
    for net, a, b, wid in segs:
        for pt in (a, b):
            for fnet, c, d, fwid in segs:
                if fnet == net:
                    continue
                gap = pt_seg_dist(pt, c, d)
                if 0 < gap < clearance - 1e-6:
                    near.append({'point': list(pt), 'net': net,
                                 'foreign_net': fnet, 'gap': round(gap, 2),
                                 'wire': wid[:8] if wid else None,
                                 'foreign_wire': fwid[:8] if fwid else None})

    crossings = []
    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            if segs[i][0] == segs[j][0]:
                continue
            p = proper_cross(segs[i][1], segs[i][2], segs[j][1], segs[j][2])
            if p:
                crossings.append({'point': list(p), 'a': segs[i][0], 'b': segs[j][0]})
    # de-duplicate
    seen, uniq = set(), []
    for c in crossings:
        k = (tuple(c['point']), tuple(sorted((c['a'], c['b']))))
        if k not in seen:
            seen.add(k)
            uniq.append(c)

    summary = {
        'pin_escape_cross': len(pin_cross),
        'near_endpoints': len(near),
        'crossings_review': len(uniq),
    }
    passed = summary['pin_escape_cross'] == 0 and summary['near_endpoints'] == 0
    return {'summary': summary, 'passed': passed,
            'pin_escape_cross': pin_cross, 'near_endpoints': near,
            'crossings': uniq}


def main():
    ap = argparse.ArgumentParser(description='Rule 21 crossing / pin-escape audit')
    ap.add_argument('dump')
    ap.add_argument('--pins')
    ap.add_argument('--clearance', type=float, default=5.0)
    ap.add_argument('-o', '--output')
    args = ap.parse_args()
    dump = json.load(open(args.dump, encoding='utf-8'))
    if isinstance(dump.get('value'), dict):
        dump = dump['value']
    pins = json.load(open(args.pins, encoding='utf-8')) if args.pins else None
    rep = audit(dump, pins, args.clearance)
    if args.output:
        json.dump(rep, open(args.output, 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
    print('CROSSINGS', json.dumps(rep['summary'], ensure_ascii=False))
    for x in rep['pin_escape_cross']:
        print('  PIN_ESCAPE_CROSS', x['pin'], x['net'], 'vs', x['foreign_net'],
              x['point'], 'gap=%.2f' % x['gap'])
    for x in rep['near_endpoints']:
        print('  NEAR_ENDPOINT', x['point'], x['net'], 'vs', x['foreign_net'],
              'gap=%.2f' % x['gap'])
    for x in rep['crossings']:
        print('  REVIEW_CROSSING', x['point'], x['a'], 'vs', x['b'])
    print('RESULT', 'PASS' if rep['passed'] else 'FAIL')
    return 0 if rep['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
