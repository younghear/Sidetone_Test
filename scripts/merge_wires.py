# -*- coding: utf-8 -*-
"""Merge collinear/overlapping wire polylines per net into the minimal segment union.

Usage:
    python merge_wires.py route.json out_route.json [--pins geom.json]

The merge is a true union: the unit-length sample set of every net is unchanged.
IMPORTANT: a break point is kept at EVERY pin coordinate (from geom.json) and at every
original polyline endpoint.  The CAD connectivity engine only joins at endpoints, so a
pin that ends up in the middle of a merged segment silently loses its connection.
"""
import argparse
import collections
import json


def unit_cells(lines):
    s = set()
    for line in lines:
        for a, b in zip(line, line[1:]):
            a = tuple(a)
            b = tuple(b)
            if a[0] == b[0]:
                for y in range(min(a[1], b[1]), max(a[1], b[1]) + 1):
                    s.add((a[0], y))
            else:
                for x in range(min(a[0], b[0]), max(a[0], b[0]) + 1):
                    s.add((x, a[1]))
    return s


def merge_net(lines, breakpoints):
    """Union of axis-aligned polylines -> minimal segment list, split at breakpoints."""
    horiz = collections.defaultdict(list)
    vert = collections.defaultdict(list)
    for line in lines:
        for a, b in zip(line, line[1:]):
            a = tuple(a)
            b = tuple(b)
            if a[1] == b[1]:
                horiz[a[1]].append((min(a[0], b[0]), max(a[0], b[0])))
            else:
                vert[a[0]].append((min(a[1], b[1]), max(a[1], b[1])))
    out = []
    for y, ivs in horiz.items():
        ts = sorted({p[0] for p in breakpoints if p[1] == y})
        ivs.sort()
        cs, ce = ivs[0]
        merged = []
        for s, e in ivs[1:]:
            if s <= ce:
                ce = max(ce, e)
            else:
                merged.append((cs, ce))
                cs, ce = s, e
        merged.append((cs, ce))
        for s, e in merged:
            pts = sorted({s, e} | {t for t in ts if s < t < e})
            for a, b in zip(pts, pts[1:]):
                out.append([(a, y), (b, y)])
    for x, ivs in vert.items():
        ts = sorted({p[1] for p in breakpoints if p[0] == x})
        ivs.sort()
        cs, ce = ivs[0]
        merged = []
        for s, e in ivs[1:]:
            if s <= ce:
                ce = max(ce, e)
            else:
                merged.append((cs, ce))
                cs, ce = s, e
        merged.append((cs, ce))
        for s, e in merged:
            pts = sorted({s, e} | {t for t in ts if s < t < e})
            for a, b in zip(pts, pts[1:]):
                out.append([(x, a), (x, b)])
    return out


def load_pin_points(geom_path, route, nets_path=None):
    """Return {net: set((x, y))} of pin endpoints that belong to each net."""
    import board_model
    raw = json.load(open(geom_path, encoding='utf-8'))
    geom = board_model.normalize_geom(raw)
    # pin coords per ref-pin
    P = {}
    for ref, g in geom.items():
        for p in g.get('pins', []):
            P[(ref, str(p[0]))] = (int(p[1]), int(p[2]))

    by_net = {}
    explicit = route.get('pin_net') or {}
    for net, pts in explicit.items():
        by_net.setdefault(net, set()).update(tuple(p) for p in pts)

    if nets_path:
        nets = json.load(open(nets_path, encoding='utf-8'))
        for net, rps in nets.items():
            s = by_net.setdefault(net, set())
            for rp in rps:
                ref, pin = rp.rsplit('-', 1)
                if (ref, pin) in P:
                    s.add(P[(ref, pin)])
    return by_net


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('route')
    ap.add_argument('out')
    ap.add_argument('--pins', default=None, help='geom.json with pin coordinates')
    ap.add_argument('--nets', default=None, help='nets_truth.json (net -> REF-pin)')
    a = ap.parse_args()

    route = json.load(open(a.route, encoding='utf-8'))
    bynet = collections.defaultdict(list)
    for w in route['wires']:
        pts = [tuple(p) for p in w['pts']]
        if len(pts) > 1:
            bynet[w['net']].append(pts)

    net_pins = load_pin_points(a.pins, route, a.nets) if a.pins else {}

    segs = {}
    for net, lines in bynet.items():
        bps = set()
        for line in lines:
            bps.update(line)
        bps.update(net_pins.get(net, ()))
        segs[net] = merge_net(lines, bps)

    ok = all(unit_cells(bynet[n]) == unit_cells(segs[n]) for n in bynet)
    print("nets", len(segs), "segments", sum(len(v) for v in segs.values()),
          "union_equal", ok)
    if not ok:
        raise SystemExit("union mismatch — refusing to write")
    json.dump(segs, open(a.out, 'w', encoding='utf-8'))


if __name__ == '__main__':
    main()
