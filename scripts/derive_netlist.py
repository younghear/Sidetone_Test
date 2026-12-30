# -*- coding: utf-8 -*-
"""Derive pin->net from a text_dump + geom snapshot, for pre/post netlist equivalence.

Usage:
    python scripts/derive_netlist.py text_dump.json geom.json [-o nets.json] [--compare live_nets.json]

Wires are grouped into connected components by shared endpoints / T-intersections
(same-net only), then each component is named by the explicit NetLabel / NetFlag /
Wire.net attached to it.  Every component must resolve to exactly one net name,
otherwise a conflict is reported.
"""
import argparse
import collections
import json
import sys


def on_seg(p, a, b, tol=0.6):
    x, y = p
    (x1, y1), (x2, y2) = a, b
    if abs(x1 - x2) < 1e-6:
        return abs(x - x1) <= tol and min(y1, y2) - tol <= y <= max(y1, y2) + tol
    if abs(y1 - y2) < 1e-6:
        return abs(y - y1) <= tol and min(x1, x2) - tol <= x <= max(x1, x2) + tol
    return False


def derive(dump, geom):
    if isinstance(dump, dict) and isinstance(dump.get('value'), dict):
        dump = dump['value']
    wires = [it for it in dump['items'] if it.get('type') == 'Wire' and it.get('line')]
    labels = [it for it in dump['items'] if it.get('type') == 'NetLabel']
    flags = [it for it in dump['items'] if it.get('type') == 'NetFlag']
    names = {}
    for e in labels + flags:
        if e.get('net') and e.get('x') is not None:
            names[(round(e['x'], 1), round(e['y'], 1))] = e['net']

    # Union-find over wire segments by exact contact (endpoint or T-junction)
    n = len(wires)
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    def seg_contact(a, b):
        for (x1, y1), (x2, y2) in zip(a, b):
            if any(on_seg(p, c, d, 0.65) for p in ((x1, y1), (x2, y2))
                   for c, d in zip(b, b[1:])):
                return True
            if any(on_seg(p, c, d, 0.65) for p in (b[0], b[-1])
                   for c, d in zip(a, a[1:])):
                return True
        return False

    for i in range(n):
        for j in range(i + 1, n):
            if wires[i].get('net') != wires[j].get('net'):
                continue
            if seg_contact(wires[i]['line'], wires[j]['line']):
                union(i, j)

    comps = collections.defaultdict(list)
    for i, w in enumerate(wires):
        comps[find(i)].append(w)

    comp_net = {}
    unnamed = []
    conflicts = []
    for cid, ws in comps.items():
        nets = set()
        for w in ws:
            if w.get('net') and not str(w['net']).startswith('$'):
                nets.add(w['net'])
            for a, b in zip(w['line'], w['line'][1:]):
                for p in (a, b):
                    key = (round(p[0], 1), round(p[1], 1))
                    if key in names:
                        nets.add(names[key])
        if len(nets) > 1:
            conflicts.append({'comp': cid, 'nets': sorted(nets),
                              'wires': [w['primitiveId'] for w in ws]})
        if not nets:
            unnamed.append({'comp': cid, 'wires': [w['primitiveId'] for w in ws],
                            'lines': [w['line'] for w in ws]})
        comp_net[cid] = sorted(nets)[0] if nets else ''

    out = {}
    for ref, g in geom.items():
        if ref.startswith('__') or not isinstance(g, dict):
            continue
        for p in g.get('pins', []) or []:
            pt = (p['x'], p['y'])
            hit = []
            for cid, ws in comps.items():
                if any(on_seg(pt, a, b) for w in ws for a, b in zip(w['line'], w['line'][1:])):
                    hit.append(comp_net[cid])
            out[(ref, str(p.get('no')))] = sorted(set(hit))
    return out, conflicts, unnamed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('text_dump')
    ap.add_argument('geom')
    ap.add_argument('-o', '--out', default=None)
    ap.add_argument('--compare', default=None, help='live pin->net JSON to compare')
    a = ap.parse_args()
    dump = json.load(open(a.text_dump, encoding='utf-8'))
    if isinstance(dump, dict) and isinstance(dump.get('value'), dict):
        dump = dump['value']
    geom = json.load(open(a.geom, encoding='utf-8'))
    derived, conflicts, unnamed = derive(dump, geom)
    print('pins=%d wires=%d comps=%d unnamed_comps=%d conflicts=%d'
          % (len(derived), sum(1 for it in dump['items'] if it['type'] == 'Wire'),
             len(set(str(k) for k in derived)), len(unnamed), len(conflicts)))
    for c in conflicts[:10]:
        print('  CONFLICT', c['nets'], c['wires'])
    for u in unnamed[:10]:
        print('  UNNAMED', u['lines'])
    if a.out:
        json.dump({'|'.join(k): v for k, v in derived.items()},
                  open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if a.compare:
        live = json.load(open(a.compare, encoding='utf-8'))
        diffs = []
        for k, nets in derived.items():
            ref, pin = k
            ln = live.get(ref, {}).get(pin, '')
            if not nets:
                if ln:
                    diffs.append((k, nets, ln))
            elif ln not in nets:
                diffs.append((k, nets, ln))
        print('derived-vs-live diffs', len(diffs))
        for d in diffs[:20]:
            print('  DIFF', d)
        sys.exit(1 if diffs else 0)


if __name__ == '__main__':
    main()
