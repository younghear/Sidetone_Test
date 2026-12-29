#!/usr/bin/env python3
"""Rule 17 connectivity / visual-attachment audit for JLCEDA schematics.

Inputs:
  - text_dump.json : output of st_dump_text.js (attrs, texts, items: Wire/NetLabel/NetFlag)
  - geom.json      : {designator: {body:[minX,minY,maxX,maxY], pins:[{x,y,...}]}}
  - pins.json      : optional st_export_pins.js output (used for floating pin detection)

Checks:
  1. DETACHED_LABEL  - NetLabel anchor is not on its parent wire (distance > tol),
                       or label is rotated (labels must be horizontal).
  2. ORPHAN_FLAG     - Power/Ground symbol anchor is not on a same-net wire.
  3. DANGLING_STUB   - Wire endpoint with no pin, no same-net flag, and no NetLabel
                       anchored at it (a visually isolated wire end).
  4. FLOATING_PIN    - Component pin with empty net (intentionally NC pins must be
                       reported explicitly, and marked "NC" in the schematic).
  5. POWER_NETLABEL  - Power/GND net expressed as a NetLabel instead of a symbol.

Pass criteria: detached_labels=0, orphan_flags=0, dangling_stubs=0, power_netlabels=0.
Floating pins are informational (and must be marked NC).
"""
import argparse
import json
import math
import sys

POWER_NETS = {
    '+5V_IN', '3V3_AVDD', '+3V3', '3V3', '5V', '+5V', 'VCC', 'VDD',
    'AGND', 'DGND', 'LINE_GND', 'GND', 'PGND',
}


def pt_seg_dist(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return math.hypot(p[0] - ax, p[1] - ay)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / l2))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))


def audit(dump, geom, pins_doc=None, tol=2.0):
    items = dump.get('items', [])
    wires = [e for e in items if e.get('type') == 'Wire' and e.get('line')]
    labels = [e for e in items if e.get('type') == 'NetLabel']
    flags = [e for e in items if e.get('type') == 'NetFlag']
    wire_by_id = {w['primitiveId']: w for w in wires}
    wires_by_id = wire_by_id

    def on_wire(pt, net, wlist=None):
        for w in (wlist if wlist is not None else wires):
            if net is not None and w.get('net') != net:
                continue
            for a, b in zip(w['line'], w['line'][1:]):
                if pt_seg_dist(pt, a, b) <= tol:
                    return True
        return False

    detached = []
    for lb in labels:
        parent = wire_by_id.get(lb.get('parentId'))
        d = min((pt_seg_dist((lb['x'], lb['y']), a, b)
                 for a, b in zip(parent['line'], parent['line'][1:])),
                default=9999.0) if parent else 9999.0
        rot = int(lb.get('rotation') or 0)
        if d > tol or rot % 180 != 0:
            detached.append({'net': lb.get('net'), 'id': lb.get('primitiveId'),
                             'anchor': [lb['x'], lb['y']], 'dist': round(d, 2),
                             'rotation': rot, 'parent': lb.get('parentId')})

    orphan_flags = []
    for fl in flags:
        if not on_wire((fl['x'], fl['y']), fl.get('net')):
            orphan_flags.append({'net': fl.get('net'), 'id': fl.get('primitiveId'),
                                 'anchor': [fl['x'], fl['y']]})

    pin_pts = set()
    for ref, g in geom.items():
        for p in g.get('pins', ()) or ():
            if isinstance(p, dict):
                pin_pts.add((round(p['x'], 2), round(p['y'], 2)))
    if pins_doc:
        for c in pins_doc.get('comps', ()):
            for p in c.get('pins', ()):
                pin_pts.add((round(p['x'], 2), round(p['y'], 2)))

    label_pts = {(round(lb['x'], 2), round(lb['y'], 2)) for lb in labels}
    flag_pts = {(round(fl['x'], 2), round(fl['y'], 2)) for fl in flags}
    # All wire endpoints (unique) with degree = number of distinct wires touching them
    # at any vertex or along a segment (T / colinear junctions).
    endpoints = {}
    for w in wires:
        for p in (w['line'][0], w['line'][-1]):
            key = (round(p[0], 2), round(p[1], 2))
            endpoints.setdefault(key, set()).add(w['primitiveId'])
    for key in endpoints:
        pt = key
        for w in wires:
            for a, b in zip(w['line'], w['line'][1:]):
                if pt_seg_dist(pt, a, b) <= tol:
                    endpoints[key].add(w['primitiveId'])
                    break
    dangling = []
    for (x, y), w in endpoints.items():
        if len(w) > 1:
            continue  # real T / colinear junction between polylines
        if (round(x, 2), round(y, 2)) in pin_pts or (round(x, 2), round(y, 2)) in flag_pts:
            continue
        if (round(x, 2), round(y, 2)) in label_pts:
            continue
        dangling.append({'point': [x, y], 'net': wires_by_id[next(iter(w))].get('net')})

    power_labels = [{'net': lb.get('net'), 'id': lb.get('primitiveId')}
                    for lb in labels if lb.get('net') in POWER_NETS]

    floating = []
    if pins_doc:
        by_comp = {}
        for c in pins_doc.get('comps', ()):
            for p in c.get('pins', ()):
                by_comp.setdefault((c['designator'], p['num']), (p['x'], p['y']))
        # Floating pins are those not present in any named net of the dump's wires.
        wired_nets = {w.get('net') for w in wires if w.get('net')}
        for (des, num), pt in sorted(by_comp.items()):
            hit = False
            for w in wires:
                if w.get('net') not in wired_nets:
                    continue
                for a, b in zip(w['line'], w['line'][1:]):
                    if pt_seg_dist(pt, a, b) <= tol:
                        hit = True
                        break
                if hit:
                    break
            if not hit:
                floating.append({'pin': f'{des}-{num}', 'point': list(pt)})

    summary = {
        'wires': len(wires), 'netlabels': len(labels), 'netflags': len(flags),
        'detached_labels': len(detached), 'orphan_flags': len(orphan_flags),
        'dangling_stubs': len(dangling), 'power_netlabels': len(power_labels),
        'floating_pins': len(floating),
    }
    passed = (summary['detached_labels'] == 0 and summary['orphan_flags'] == 0
              and summary['dangling_stubs'] == 0 and summary['power_netlabels'] == 0)
    return {'summary': summary, 'passed': passed,
            'detached': detached, 'orphan_flags': orphan_flags,
            'dangling': dangling, 'power_labels': power_labels,
            'floating_pins': floating}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dump')
    ap.add_argument('geom', nargs='?')
    ap.add_argument('--pins')
    ap.add_argument('--tol', type=float, default=2.0)
    ap.add_argument('-o', '--output')
    args = ap.parse_args()
    dump = json.load(open(args.dump, encoding='utf-8'))
    if isinstance(dump.get('value'), dict):
        dump = dump['value']
    geom = json.load(open(args.geom, encoding='utf-8')) if args.geom else {}
    if isinstance(geom.get('value'), dict):
        geom = geom['value']
    pins_doc = json.load(open(args.pins, encoding='utf-8')) if args.pins else None
    if isinstance(pins_doc.get('value'), dict):
        pins_doc = pins_doc['value']
    rep = audit(dump, geom, pins_doc, args.tol)
    text = json.dumps(rep, ensure_ascii=False, indent=2)
    if args.output:
        open(args.output, 'w', encoding='utf-8').write(text + '\n')
    print('SUMMARY', json.dumps(rep['summary'], ensure_ascii=False))
    if rep['detached']:
        print('DETACHED_LABELS:')
        for x in rep['detached']:
            print(' ', x['net'], x['anchor'], 'dist', x['dist'], 'rot', x['rotation'])
    if rep['orphan_flags']:
        print('ORPHAN_FLAGS:')
        for x in rep['orphan_flags']:
            print(' ', x['net'], x['anchor'])
    if rep['dangling']:
        print('DANGLING_STUBS:')
        for x in rep['dangling']:
            print(' ', x['net'], x['point'])
    if rep['power_labels']:
        print('POWER_NETLABELS:', [x['net'] for x in rep['power_labels']])
    if rep['floating_pins']:
        print('FLOATING_PINS:', [x['pin'] for x in rep['floating_pins']])
    print('RESULT', 'PASS' if rep['passed'] else 'FAIL')
    return 0 if rep['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
