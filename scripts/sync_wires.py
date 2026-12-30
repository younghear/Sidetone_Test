#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rebuild Wire `line` polylines from the authoritative saved P1.esch2 LINE records.

JLCEDA Pro's `sch_Document.getElementsInRegion` sometimes returns a Wire's `line`
as unordered LINE endpoint pairs instead of a connected polyline (observed after
repeated wire delete/re-add).  All audit scripts assume a connected polyline, so
this helper replaces each Wire's `line` with the exact polyline reconstructed from
`{"type":"LINE", ... "lineGroup":<wireId>}` records in the saved schematic file.

Usage:
  python scripts/sync_wires.py <dump.json> [P1.esch2] [-o <out.json>]
"""
import argparse
import json
import os
import re

LINE_RE = re.compile(
    r'\{"type":"LINE","ticket":(\d+),"id":"[0-9a-f]+"\}\|\|\{([^}]*)\}')


def load_disk_lines(esch2_path):
    """Return {wireId: [(ticket, (x0,y0), (x1,y1)), ...]} sorted by ticket."""
    text = open(esch2_path, encoding='utf-8').read()
    groups = {}
    for m in LINE_RE.finditer(text):
        try:
            obj = json.loads('{' + m.group(2) + '}')
        except ValueError:
            continue
        gid = obj.get('lineGroup')
        if not gid:
            continue
        groups.setdefault(gid, []).append((
            int(m.group(1)),
            (obj['startX'], obj['startY']),
            (obj['endX'], obj['endY']),
        ))
    for gid in groups:
        groups[gid].sort(key=lambda e: e[0])
    return groups


def chain_polyline(recs):
    """Chain ordered LINE segments into a connected polyline."""
    if not recs:
        return []
    segs = [(tuple(a), tuple(b)) for _, a, b in recs]
    pts = [list(segs[0][0]), list(segs[0][1])]
    used = [False] * len(segs)
    used[0] = True
    while True:
        tail = tuple(pts[-1])
        hit = -1
        nxt = None
        for i, (a, b) in enumerate(segs):
            if used[i]:
                continue
            if a == tail:
                hit, nxt = i, list(b)
                break
            if b == tail:
                hit, nxt = i, list(a)
                break
        if hit < 0:
            break
        used[hit] = True
        pts.append(nxt)
    for i, (a, b) in enumerate(segs):
        if not used[i]:
            pts.extend([list(a), list(b)])
    return pts


def sync(dump, esch2_path):
    groups = load_disk_lines(esch2_path)
    items = dump.get('items', dump.get('value', {}).get('items', []))
    fixed = 0
    for e in items:
        if e.get('type') != 'Wire':
            continue
        recs = groups.get(e.get('primitiveId'))
        if recs:
            e['line'] = chain_polyline(recs)
            fixed += 1
    return dump, fixed


def main():
    ap = argparse.ArgumentParser(description='Sync wire polylines from saved esch2')
    ap.add_argument('dump')
    ap.add_argument('esch2', nargs='?')
    ap.add_argument('-o', '--output')
    args = ap.parse_args()
    dump = json.load(open(args.dump, encoding='utf-8'))
    esch2 = args.esch2
    if not esch2:
        candidates = [
            os.path.join(os.path.dirname(os.path.abspath(args.dump)),
                         '..', 'sch', 'Schematic1', 'P1.esch2'),
            os.path.join(os.getcwd(), 'sch', 'Schematic1', 'P1.esch2'),
        ]
        esch2 = next((p for p in candidates if os.path.isfile(p)), candidates[0])
    out, fixed = sync(dump, esch2)
    dst = args.output or args.dump
    with open(dst, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print('SYNC_WIRES', fixed, 'wires from', os.path.basename(esch2), '->', dst)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
