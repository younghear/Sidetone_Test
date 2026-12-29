# -*- coding: utf-8 -*-
"""Rule 16 audit: power / ground nets must use dedicated Power/Ground symbols (NetFlag),
never NetLabel text; every NetFlag must be electrically anchored on a same-net wire.

Usage:
    python audit_power_flags.py text_dump.json [-o report.json] [--power-nets AGND,DGND,...]

text_dump.json: output of scripts/dump_text.js (attrs, texts, items).
A net is treated as power/GND if its name matches the default patterns or is listed
in --power-nets (comma separated). Patterns (case-insensitive):
    GND, AGND, DGND, LINE_GND, PGND, VCC, ACC, VDD, VBAT, +5V, +3V3, 3V3_*, 5V_*
Exit code 0 when clean, 1 otherwise.
"""
import argparse
import json
import math
import re
import sys

DEFAULT_PATTERNS = [
    r'GND$', r'(^|_)GND(_|$)', r'^VCC', r'^ACC', r'^VDD', r'^VBAT',
    r'^\+?5V', r'^\+?3V3', r'^3V3_', r'^5V_',
]


def is_power_net(name, explicit, patterns):
    n = str(name or '').upper()
    if n in explicit:
        return True
    return any(re.search(p, n) for p in patterns)


def point_seg_dist(p, a, b):
    (px, py), (x1, y1), (x2, y2) = p, a, b
    if x1 == x2:
        return max(x1 - px, px - x1, 0) + (0 if min(y1, y2) <= py <= max(y1, y2)
                                           else min(abs(py - y1), abs(py - y2)))
    if y1 == y2:
        return max(y1 - py, py - y1, 0) + (0 if min(x1, x2) <= px <= max(x1, x2)
                                           else min(abs(px - x1), abs(px - x2)))
    return math.hypot(px - x1, py - y1)


def audit(dump, explicit=(), patterns=None, tol=5.0):
    patterns = patterns or DEFAULT_PATTERNS
    items = dump.get('items', [])
    wires = [e for e in items if e.get('type') == 'Wire' and e.get('line')]
    labels = [e for e in items if e.get('type') == 'NetLabel']
    flags = [e for e in items if e.get('type') == 'NetFlag']
    pw_nets = sorted({str(e.get('net')) for e in labels + flags
                      if is_power_net(e.get('net'), explicit, patterns)})
    pw_set = set(pw_nets)
    label_viol = [{'primitiveId': e.get('primitiveId'), 'net': e.get('net'),
                   'x': e.get('x'), 'y': e.get('y')}
                  for e in labels if e.get('net') in pw_set]
    floating = []
    for f in flags:
        p = (f.get('x'), f.get('y'))
        same = [w for w in wires if w.get('net') == f.get('net')]
        d = min((point_seg_dist(p, a, b) for w in same
                 for a, b in zip(w['line'], w['line'][1:])), default=999.0)
        if d > tol:
            floating.append({'primitiveId': f.get('primitiveId'), 'net': f.get('net'),
                             'x': p[0], 'y': p[1], 'dist_to_wire': round(d, 2)})
    return {
        'summary': {
            'power_nets': pw_nets,
            'netflags': len(flags),
            'netlabels': len(labels),
            'netlabel_violations': len(label_viol),
            'floating_flags': len(floating),
            'ok': not label_viol and not floating,
        },
        'netlabel_violations': label_viol,
        'floating_flags': floating,
    }


def main():
    ap = argparse.ArgumentParser(description='Rule 16 power/GND symbol audit')
    ap.add_argument('dump', help='text_dump.json from dump_text.js')
    ap.add_argument('-o', '--output', help='optional JSON report path')
    ap.add_argument('--power-nets', default='', help='comma-separated power/GND net names')
    ap.add_argument('--tol', type=float, default=5.0, help='max flag anchor distance to wire (px)')
    a = ap.parse_args()
    dump = json.load(open(a.dump, encoding='utf-8'))
    if isinstance(dump, dict) and 'value' in dump and isinstance(dump['value'], dict) \
            and 'items' in dump['value']:
        dump = dump['value']
    explicit = {s.strip().upper() for s in a.power_nets.split(',') if s.strip()}
    rep = audit(dump, explicit, tol=a.tol)
    s = rep['summary']
    print('power_nets=%d netflags=%d netlabels=%d netlabel_violations=%d floating_flags=%d ok=%s'
          % (len(s['power_nets']), s['netflags'], s['netlabels'],
             s['netlabel_violations'], s['floating_flags'], s['ok']))
    for v in rep['netlabel_violations']:
        print('  NETLABEL_ON_POWER', v['net'], v['x'], v['y'], v['primitiveId'])
    for v in rep['floating_flags']:
        print('  FLOATING_FLAG', v['net'], v['x'], v['y'], 'dist', v['dist_to_wire'])
    if a.output:
        json.dump(rep, open(a.output, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    sys.exit(0 if s['ok'] else 1)


if __name__ == '__main__':
    main()
