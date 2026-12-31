#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rules 1, 21, 23, 24 & 27 audit: wire-body intrusion, avoidable crossings, crossing plan.

Rule 1 (hard fail): no wire may pass over a component symbol body or its pin marks.
Rule 21 (hard fail): a component must be placed on the side of the existing trunks
its net already occupies, so that no foreign-net wire runs through its pin-escape
corridor.
Rule 23 (planning aid): when a structural crossing exists, report the nearest legal
connection point (pin / wire endpoint / T-junction) and nearby movable components
so the router can reposition parts to maximize direct links and minimize crossings.
Rule 24 (planning aid): when the crossing is caused by two branches sitting on
opposite sides of a trunk, report the parts on each side as a `branch_swap_hint`
so the router swaps whole branches (components + attributes + wires) before
accepting a crossing or drawing a detour.
Rule 27 (planning aid): when a horizontal trunk crosses a vertical branch, report
the upper-band group as an `upstream_place_hint` so the source/load group
(divider, load resistor, power/ground flags, attributes and NetLabels) of the
trunk net is moved as a unit to the clear upper band instead of detouring the wire.

Checks (fail criteria):
  - WIRE_BODY_CROSS  : a wire segment penetrates a component body interior by > 1 px
                       (rule 1; own pin escapes terminate at pin marks outside the body).
  - PIN_ESCAPE_CROSS : a foreign-net wire segment passes within `clearance`
                       (default 5 px, inclusive) of a connected component pin.
  - NEAR_ENDPOINT    : a wire endpoint of net A is strictly closer than
                       `clearance` to a foreign-net wire segment.

Reported for human review (rule 4 / rule 23, not an automatic failure):
  - CROSSING         : two different-net orthogonal segments intersect strictly
                       inside both segments (no junction dot).  Each entry carries
                       `nearest_anchor` and `nearby_components` for repositioning.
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


def lead_cross_point(p, q, a, b):
    """Crossing of a pin's escape lead (p=pin, q=body-edge end) by a foreign wire.

    Besides a strict interior crossing, also catches a wire passing through the
    body-side end q (a wire grazing the symbol body edge across the pin lead).
    """
    hit = proper_cross(p, q, a, b)
    if hit:
        return hit
    if a[0] == b[0] and q[0] == a[0] and p[1] == q[1] and \
       min(a[1], b[1]) < q[1] < max(a[1], b[1]):
        return q
    if a[1] == b[1] and q[1] == a[1] and p[0] == q[0] and \
       min(a[0], b[0]) < q[0] < max(a[0], b[0]):
        return q
    return None


def body_rect_of(g):
    """Return (minX, minY, maxX, maxY) from raw CLI geom or normalized fixture."""
    if not isinstance(g, dict):
        return None
    body = g.get('body')
    if body and len(body) == 4:
        return tuple(float(v) for v in body)
    for e in g.get('geom', ()) or ():
        if isinstance(e, dict) and e.get('bodyBBox'):
            bb = e['bodyBBox']
            return (float(bb['minX']), float(bb['minY']),
                    float(bb['maxX']), float(bb['maxY']))
    return None


def seg_body_penetration(a, b, rect, eps=1.0):
    """Positive depth (px) if an orthogonal segment enters a body rect interior."""
    x0, y0, x1, y1 = rect
    if a[0] == b[0]:  # vertical
        x = a[0]
        if x0 + eps < x < x1 - eps:
            lo, hi = min(a[1], b[1]), max(a[1], b[1])
            if lo < y1 - eps and hi > y0 + eps:
                depth = min(x - x0, x1 - x)
                return round(depth, 2)
    elif a[1] == b[1]:  # horizontal
        y = a[1]
        if y0 + eps < y < y1 - eps:
            lo, hi = min(a[0], b[0]), max(a[0], b[0])
            if lo < x1 - eps and hi > x0 + eps:
                depth = min(y - y0, y1 - y)
                return round(depth, 2)
    return 0.0


def crossing_plan(pt, segs, pin_pts, radius=60.0):
    """Rule 23: nearest legal connection points and nearby movable components."""
    anchors = []
    for net, a, b, wid in segs:
        for p in (a, b):
            d = math.hypot(p[0] - pt[0], p[1] - pt[1])
            if d <= radius:
                anchors.append({'point': list(p), 'net': net, 'dist': round(d, 2)})
    anchors.sort(key=lambda e: e['dist'])
    near_pins = []
    for name, p in pin_pts:
        d = math.hypot(p[0] - pt[0], p[1] - pt[1])
        if d <= radius:
            near_pins.append({'pin': name, 'point': list(p), 'dist': round(d, 2)})
    near_pins.sort(key=lambda e: e['dist'])
    return {'nearest_anchor': anchors[0] if anchors else None,
            'nearby_pins': near_pins[:4]}


def branch_swap_hint(pt, segs, bodies, radius=120.0):
    """Rule 24: for a horizontal-trunk x vertical-branch crossing, list the parts
    on each side of the trunk so two opposite-net branches can be swapped as units."""
    cx, cy = pt
    trunk = branch = None
    for net, a, b, wid in segs:
        if net == (trunk or branch):
            continue
        if a[1] == b[1] and abs(a[1] - cy) < 0.6 and \
           min(a[0], b[0]) <= cx <= max(a[0], b[0]):
            trunk = (net, a, b)
        elif a[0] == b[0] and abs(a[0] - cx) < 0.6 and \
             min(a[1], b[1]) <= cy <= max(a[1], b[1]):
            branch = (net, a, b)
    if not trunk or not branch:
        return None
    upper, lower = [], []
    for ref, rect in bodies.items():
        mx, my = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
        d = math.hypot(mx - cx, my - cy)
        if d <= radius:
            item = {'ref': ref, 'center': [round(mx, 1), round(my, 1)],
                    'dist': round(d, 1)}
            (upper if my > cy else lower).append(item)
    upper.sort(key=lambda e: e['dist'])
    lower.sort(key=lambda e: e['dist'])
    return {'trunk_net': trunk[0], 'branch_net': branch[0],
            'upper_parts': upper[:5], 'lower_parts': lower[:5],
            'advice': 'rule 24: swap the opposite-net upper/lower branch groups '
                      '(components + attributes + flags + wires) so each net stays '
                      'on one side of the trunk, then verify netlist equivalence'}


def trunk_detour_hint(pt, segs, bodies, radius=140.0):
    """Rule 26: before accepting a crossing, list clear horizontal bands outside
    the local component cluster where the horizontal trunk could be rerouted."""
    cx, cy = pt
    trunk = None
    for net, a, b, wid in segs:
        if a[1] == b[1] and abs(a[1] - cy) < 0.6 and \
           min(a[0], b[0]) <= cx <= max(a[0], b[0]):
            trunk = (net, a, b)
            break
    if not trunk:
        return None
    lo, hi = min(trunk[1][0], trunk[2][0]), max(trunk[1][0], trunk[2][0])
    nearby = []
    for ref, rect in bodies.items():
        if rect[2] >= lo - radius and rect[0] <= hi + radius and \
           rect[3] >= cy - radius and rect[1] <= cy + radius:
            nearby.append(rect)
    bands = []
    if nearby:
        all_bodies = [r for r in bodies.values() if r]
        for y in (min(r[1] for r in nearby) - 11, max(r[3] for r in nearby) + 11):
            # A band beyond the local cluster must still clear EVERY symbol graphic,
            # not just the ones inside `radius` (e.g. a relocated divider/capacitor).
            if all(y < r[1] - 5 or y > r[3] + 5 for r in all_bodies):
                bands.append(round(y, 1))
    return {'trunk_net': trunk[0], 'clear_bands': sorted(set(bands)),
            'advice': 'rule 26: before accepting a crossing, try rerouting the whole '
                      'horizontal trunk into a clear band outside the opposing branch '
                      'group (keep >=5 px from flag graphics and text), then verify '
                      'netlist equivalence'}


def upstream_place_hint(pt, segs, bodies, radius=140.0):
    """Rule 27: list the clear upper band and upper parts to relocate as a group.

    In JLCEDA coordinates larger `y` is visually higher. Before accepting a
    crossing, the source/load group of the horizontal trunk net should be moved
    as a whole into a clear upper band so the trunk descends from above straight
    to its load instead of crossing the opposing branch.
    """
    cx, cy = pt
    trunk = None
    for net, a, b, wid in segs:
        if a[1] == b[1] and abs(a[1] - cy) < 0.6 and \
           min(a[0], b[0]) <= cx <= max(a[0], b[0]):
            trunk = (net, a, b)
            break
    if not trunk:
        return None
    lo, hi = min(trunk[1][0], trunk[2][0]), max(trunk[1][0], trunk[2][0])
    nearby = []
    for ref, rect in bodies.items():
        if rect[2] >= lo - radius and rect[0] <= hi + radius and \
           rect[3] >= cy - radius and rect[1] <= cy + radius:
            nearby.append((ref, rect))
    upper = sorted([(ref, rect) for ref, rect in nearby
                    if (rect[1] + rect[3]) / 2 > cy],
                   key=lambda e: (e[1][1] + e[1][3]) / 2)
    band = max(r[3] for _, r in upper) + 11 if upper else cy + 40
    return {'trunk_net': trunk[0],
            'upper_parts': [ref for ref, _ in upper[:6]],
            'suggested_upper_band': round(band, 1),
            'advice': 'rule 27: move the source/load group (divider, load '
                      'resistor, power/ground flags, attributes and NetLabels) '
                      'of the horizontal trunk net as a unit into the clear '
                      'upper band, then route the trunk from above straight '
                      'down to the load; keep >=5 px clearance and verify '
                      'netlist equivalence'}


def audit(dump, pins_doc=None, geom_doc=None, clearance=5.0):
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

    # Rule 1: wire must not pass over any component symbol body
    body_cross = []
    bodies = {}
    comp_pins = {}
    if geom_doc:
        g = geom_doc.get('value', geom_doc) if isinstance(geom_doc, dict) else geom_doc
        for ref, entry in g.items():
            if ref.startswith('__') or not isinstance(entry, dict):
                continue
            rect = body_rect_of(entry)
            if rect:
                bodies[ref] = rect
    if pins_doc:
        pins = pins_doc.get('value', pins_doc) if isinstance(pins_doc, dict) else pins_doc
        for c in pins.get('comps', ()):
            comp_pins[c['designator']] = [(p['num'], (p['x'], p['y'])) for p in c.get('pins', ())]

    def net_of_pin(pt):
        hits = [s[0] for s in segs if pt_seg_dist(pt, s[1], s[2]) <= 0.6]
        return hits[0] if hits else None

    for net, a, b, wid in segs:
        for ref, rect in bodies.items():
            depth = seg_body_penetration(a, b, rect)
            if depth <= 0:
                continue
            # Exempt a component's own pin escape when the library symbol draws its
            # pin mark inside the body outline (RJ11 jack, potentiometer, ...).
            x0, y0, x1, y1 = rect
            exempt = False
            for pno, p in comp_pins.get(ref, ()):
                if not (x0 - 2 <= p[0] <= x1 + 2 and y0 - 2 <= p[1] <= y1 + 2):
                    continue
                if net_of_pin(p) == net and (pt_seg_dist(p, a, b) <= 0.6):
                    exempt = True
                    break
            if exempt:
                continue
            body_cross.append({'component': ref, 'net': net, 'wire': wid[:8] if wid else None,
                               'segment': [list(a), list(b)], 'depth': depth})

    # Rule 25: a foreign wire must not graze a component body (within clearance)
    # nor cross the external pin escape lead of a 2-pin discrete part.
    body_graze = []
    lead_cross = []
    pin_nets = {}
    if pins_doc:
        pins = pins_doc.get('value', pins_doc) if isinstance(pins_doc, dict) else pins_doc
        for c in pins.get('comps', ()):
            for p in c.get('pins', ()):
                pin_nets[(c['designator'], p['num'])] = net_of_pin((p['x'], p['y']))

    for net, a, b, wid in segs:
        for ref, rect in bodies.items():
            x0, y0, x1, y1 = rect
            own = [n for (r, _), n in pin_nets.items() if r == ref and n == net]
            if own:
                continue
            # exact distance from orthogonal segment to rectangle
            if a[0] == b[0]:
                x = a[0]
                lo, hi = min(a[1], b[1]), max(a[1], b[1])
                dx = 0.0 if x0 <= x <= x1 else min(abs(x - x0), abs(x - x1))
                dy = 0.0 if lo < y1 and hi > y0 else min(abs(lo - y1), abs(y0 - hi))
            else:
                y = a[1]
                lo, hi = min(a[0], b[0]), max(a[0], b[0])
                dy = 0.0 if y0 <= y <= y1 else min(abs(y - y0), abs(y - y1))
                dx = 0.0 if lo < x1 and hi > x0 else min(abs(lo - x1), abs(x0 - hi))
            gap = math.hypot(dx, dy)
            if gap < clearance - 1e-6:
                body_graze.append({'component': ref, 'net': net,
                                   'wire': wid[:8] if wid else None,
                                   'segment': [list(a), list(b)],
                                   'gap': round(gap, 2)})

    for ref in bodies:
        pins = comp_pins.get(ref, [])
        if len(pins) != 2:
            continue
        rect = bodies[ref]
        x0, y0, x1, y1 = rect
        for pno, p in pins:
            pnet = pin_nets.get((ref, pno))
            if not pnet:
                continue
            cx = min(max(p[0], x0), x1)
            cy = min(max(p[1], y0), y1)
            if (cx, cy) == p:
                continue
            if math.hypot(p[0] - cx, p[1] - cy) > 15.0:
                continue
            for net, a, b, wid in segs:
                if net == pnet:
                    continue
                hit = lead_cross_point(p, (cx, cy), a, b)
                if hit:
                    lead_cross.append({'component': ref, 'pin': f'{ref}-{pno}',
                                       'net': pnet, 'foreign_net': net,
                                       'point': list(hit), 'lead': [list(p), [cx, cy]],
                                       'wire': wid[:8] if wid else None})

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
            c['plan'] = crossing_plan(tuple(c['point']), segs, pin_pts)
            c['swap_hint'] = branch_swap_hint(tuple(c['point']), segs, bodies)
            c['detour_hint'] = trunk_detour_hint(tuple(c['point']), segs, bodies)
            c['upstream_hint'] = upstream_place_hint(tuple(c['point']), segs, bodies)
            uniq.append(c)

    summary = {
        'wire_body_cross': len(body_cross) + len(body_graze),
        'wire_lead_cross': len(lead_cross),
        'pin_escape_cross': len(pin_cross),
        'near_endpoints': len(near),
        'crossings_review': len(uniq),
    }
    passed = (summary['wire_body_cross'] == 0 and
              summary['wire_lead_cross'] == 0 and
              summary['pin_escape_cross'] == 0 and
              summary['near_endpoints'] == 0)
    return {'summary': summary, 'passed': passed,
            'wire_body_cross': body_cross + body_graze,
            'wire_lead_cross': lead_cross,
            'pin_escape_cross': pin_cross, 'near_endpoints': near,
            'crossings': uniq}


def main():
    ap = argparse.ArgumentParser(description='Rules 1/21/23 crossing & body-intrusion audit')
    ap.add_argument('dump')
    ap.add_argument('--pins')
    ap.add_argument('--geom', help='component geometry dump (raw or normalized)')
    ap.add_argument('--clearance', type=float, default=5.0)
    ap.add_argument('-o', '--output')
    args = ap.parse_args()
    dump = json.load(open(args.dump, encoding='utf-8'))
    if isinstance(dump.get('value'), dict):
        dump = dump['value']
    pins = json.load(open(args.pins, encoding='utf-8')) if args.pins else None
    geom = json.load(open(args.geom, encoding='utf-8')) if args.geom else None
    rep = audit(dump, pins, geom, args.clearance)
    if args.output:
        json.dump(rep, open(args.output, 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
    print('CROSSINGS', json.dumps(rep['summary'], ensure_ascii=False))
    for x in rep['wire_body_cross']:
        print('  WIRE_BODY_CROSS', x['component'], x['net'], x['segment'],
              'depth=%.2f' % x.get('depth', 0), 'gap=%.2f' % x.get('gap', 0))
    for x in rep['wire_lead_cross']:
        print('  WIRE_LEAD_CROSS', x['component'], x['pin'], x['net'],
              'vs', x['foreign_net'], 'at', x['point'], 'lead', x['lead'])
    for x in rep['pin_escape_cross']:
        print('  PIN_ESCAPE_CROSS', x['pin'], x['net'], 'vs', x['foreign_net'],
              x['point'], 'gap=%.2f' % x['gap'])
    for x in rep['near_endpoints']:
        print('  NEAR_ENDPOINT', x['point'], x['net'], 'vs', x['foreign_net'],
              'gap=%.2f' % x['gap'])
    for x in rep['crossings']:
        plan = x.get('plan') or {}
        anc = plan.get('nearest_anchor')
        print('  REVIEW_CROSSING', x['point'], x['a'], 'vs', x['b'],
              '| nearest_anchor=', anc)
        hint = x.get('swap_hint')
        if hint:
            up = [p['ref'] for p in hint['upper_parts']]
            lo = [p['ref'] for p in hint['lower_parts']]
            print('  BRANCH_SWAP_HINT trunk=%s branch=%s upper=%s lower=%s'
                  % (hint['trunk_net'], hint['branch_net'], up, lo))
        det = x.get('detour_hint')
        if det:
            print('  TRUNK_DETOUR_HINT trunk=%s clear_bands=%s'
                  % (det['trunk_net'], det['clear_bands']))
        up = x.get('upstream_hint')
        if up:
            print('  UPSTREAM_PLACE_HINT trunk=%s upper=%s suggested_upper_band=%s'
                  % (up['trunk_net'], up['upper_parts'], up['suggested_upper_band']))
    print('RESULT', 'PASS' if rep['passed'] else 'FAIL')
    return 0 if rep['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
