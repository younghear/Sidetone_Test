# -*- coding: utf-8 -*-
"""Case 8: rules 18 & 19 — continuous functional loop and flag-glyph clearance.

Run: python tests/case8_rules1819.py
Expected:
  - synthetic clean single-label zone + flag clear of body -> PASS
  - same-zone duplicate signal NetLabel -> island_labels >= 1
  - NetFlag glyph overlapping component body -> flag_body_clashes >= 1
  - real repaired hook zone: BRIDGE_DC has one label in zone 4, RV_hook has
    no flag glyph/name within 5 px of its body
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from audit_islands import audit

FX = os.path.join(ROOT, 'tests', 'fixtures')

GEOM = {
    'R1': {'primitiveId': 'c1', 'body': [100, 100, 120, 120], 'pins': []},
    '__f1': {'geom': [{'bodyBBox': {'minX': 140, 'minY': 160, 'maxX': 160, 'maxY': 179}}]},
}

BASE = {
    'texts': [
        {'content': '4. Manual off-hook loop', 'bbox': {'minX': 0, 'maxX': 120, 'minY': 0, 'maxY': 8}},
    ],
    'items': [
        {'primitiveId': 'n1', 'type': 'NetLabel', 'net': 'BRIDGE_DC', 'x': 130, 'y': 110,
         'bbox': {'minX': 130, 'maxX': 170, 'minY': 110, 'maxY': 118}},
        {'primitiveId': 'f1', 'type': 'NetFlag', 'net': 'LINE_GND', 'x': 150, 'y': 160,
         'rotation': 0, 'bbox': {'minX': 139.5, 'maxX': 160.5, 'minY': 140.5, 'maxY': 150.5}},
    ],
}


def main():
    print('--- Case 8 positive: one signal label per zone, flag clear of body ---')
    ok = audit(BASE, GEOM, 5.0)
    assert ok['summary']['ok'], ok['summary']
    assert ok['summary']['island_labels'] == 0 and ok['summary']['flag_body_clashes'] == 0

    print('--- Case 8 negative A: duplicate signal NetLabel in same zone ---')
    dup = json.loads(json.dumps(BASE))
    dup['items'].append({'primitiveId': 'n2', 'type': 'NetLabel', 'net': 'BRIDGE_DC',
                         'x': 130, 'y': 150,
                         'bbox': {'minX': 130, 'maxX': 170, 'minY': 150, 'maxY': 158}})
    # Two physically disconnected wires carrying the same net -> rule 18 island
    dup['items'].extend([
        {'primitiveId': 'w1', 'type': 'Wire', 'net': 'BRIDGE_DC', 'line': [[120, 110], [180, 110]]},
        {'primitiveId': 'w2', 'type': 'Wire', 'net': 'BRIDGE_DC', 'line': [[120, 150], [180, 150]]},
    ])
    bad_a = audit(dup, GEOM, 5.0)
    assert bad_a['summary']['island_labels'] >= 1, bad_a['summary']

    print('--- Case 8 negative B: NetFlag glyph overlapping component body ---')
    occ = json.loads(json.dumps(BASE))
    occ['items'][1]['x'] = 110
    occ['items'][1]['y'] = 115
    occ['items'][1]['bbox'] = {'minX': 99.5, 'maxX': 120.5, 'minY': 95.5, 'maxY': 105.5}
    occ_geom = {'R1': GEOM['R1'],
                '__f1': {'geom': [{'bodyBBox': {'minX': 100, 'minY': 115, 'maxX': 120, 'maxY': 134}}]}}
    bad_b = audit(occ, occ_geom, 5.0)
    assert bad_b['summary']['flag_body_clashes'] >= 1, bad_b['summary']

    print('--- Case 8 real sheet: repaired hook zone (BRIDGE_DC direct, RV_hook clear) ---')
    dump = json.load(open(os.path.join(FX, 'text_dump_rules1819.json'), encoding='utf-8'))
    geom = json.load(open(os.path.join(FX, 'geom_rules1819.json'), encoding='utf-8'))
    rep = audit(dump, geom, 5.0)
    hook = [i for i in rep['islands'] if '4.' in i['zone'] and i['net'] == 'BRIDGE_DC']
    rv = [c for c in rep['clashes'] if c['body_ref'] == 'RV_hook']
    print('  hook-zone BRIDGE_DC islands:', len(hook), '| RV_hook flag clashes:', len(rv))
    assert not hook, hook
    assert not rv, rv
    print('PASS case8: rule-18 island and rule-19 flag-glyph occlusion detected & repaired')


if __name__ == '__main__':
    main()
