# -*- coding: utf-8 -*-
"""Case 12: rules 25 & 26 — pin-lead occlusion and trunk detour before accepting a crossing.

Positive: current live Sidetone_Test layout -> wire_body_cross = 0,
          wire_lead_cross = 0, pin_escape_cross = 0, near_endpoints = 0.
Negative A (user screenshot 2): old R5 at (420,930) with U4A_INP vertical wire
          x=430 (y=920..970) grazing R5 body edge and cutting through R5-2's pin
          escape lead (430,930)->(440,930) -> WIRE_LEAD_CROSS detected.
Negative B (user screenshot 1): old V_REF horizontal y=865 crossing BAL_MID
          vertical x=320 -> REVIEW_CROSSING at (320,865) with TRUNK_DETOUR_HINT
          proposing a clear band (y=735) outside the BAL_MID branch group.
"""
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import audit_crossings as A  # noqa: E402

# sync_wires.py rebuilds canonical Wire polylines from the saved P1.esch2
DUMP = os.path.join(ROOT, '.workbuddy', 'audit_text.json')
PINS = os.path.join(ROOT, '.workbuddy', 'pins_now.json')
GEOM = os.path.join(ROOT, '.workbuddy', 'geom_flat.json')
OUT = os.path.join(ROOT, 'tests', 'out')
os.makedirs(OUT, exist_ok=True)


def main():
    dump = json.load(open(DUMP, encoding='utf-8'))
    if isinstance(dump.get('value'), dict):
        dump = dump['value']
    pins = json.load(open(PINS, encoding='utf-8'))
    geom = json.load(open(GEOM, encoding='utf-8'))
    if isinstance(geom.get('value'), dict):
        geom = geom['value']

    rep = A.audit(dump, pins, geom)
    s = rep['summary']
    print('positive:', json.dumps(s, ensure_ascii=False))
    assert rep['passed'], s
    assert s['wire_body_cross'] == 0 and s['wire_lead_cross'] == 0
    assert s['pin_escape_cross'] == 0 and s['near_endpoints'] == 0
    assert all('detour_hint' in c for c in rep['crossings'])

    # Negative A: restore R5 to the old y=930 row with the U4A_INP x=430 wire
    bad_a = copy.deepcopy(dump)
    bad_a['items'].append({'primitiveId': 'fake_u4ainp_lead', 'type': 'Wire',
                           'net': 'U4A_INP', 'line': [[430, 920], [430, 970]]})
    bad_a['items'].append({'primitiveId': 'fake_r5_inn', 'type': 'Wire',
                           'net': 'U4A_INN', 'line': [[440, 930], [440, 926], [670, 926]]})
    bad_a['items'].append({'primitiveId': 'fake_r5_nodeb', 'type': 'Wire',
                           'net': 'NODE_B', 'line': [[280, 930], [400, 930]]})
    pins_a = copy.deepcopy(pins)
    geom_a = copy.deepcopy(geom)
    for c in pins_a['comps']:
        if c['designator'] == 'R5':
            c['pins'] = [{'num': '2', 'x': 440, 'y': 930},
                         {'num': '1', 'x': 400, 'y': 930}]
    geom_a['R5']['geom'] = [{'bodyBBox': {'minX': 410, 'minY': 926,
                                          'maxX': 430, 'maxY': 934}}]
    rep_a = A.audit(bad_a, pins_a, geom_a)
    sa = rep_a['summary']
    print('negative A (U4A_INP crossing R5-2 lead):', json.dumps(sa, ensure_ascii=False))
    assert not rep_a['passed']
    assert sa['wire_lead_cross'] >= 1 or sa['wire_body_cross'] >= 1
    assert any(x['component'] == 'R5' for x in rep_a['wire_lead_cross'])

    # Negative B: restore old V_REF / BAL_MID crossing at (320,865)
    bad_b = copy.deepcopy(dump)
    bad_b['items'].append({'primitiveId': 'fake_vref_cross', 'type': 'Wire',
                           'net': 'V_REF',
                           'line': [[170, 765], [170, 865], [435, 865], [435, 880]]})
    bad_b['items'].append({'primitiveId': 'fake_balmid_cross', 'type': 'Wire',
                           'net': 'BAL_MID',
                           'line': [[320, 890], [320, 830], [390, 830]]})
    rep_b = A.audit(bad_b, pins, geom)
    hit = [c for c in rep_b['crossings'] if c['point'] == [320, 865]]
    print('negative B (V_REF x BAL_MID crossing):', hit[0]['detour_hint'] if hit else None)
    assert hit, 'expected (320,865) V_REF x BAL_MID crossing'
    bands = hit[0]['detour_hint']['clear_bands']
    assert bands, 'expected at least one clear detour band outside the branch group'
    # Every proposed band must be >=5 px clear of nearby component bodies
    for y in bands:
        for ref, rect in geom.items():
            if ref.startswith('__'):
                continue
            bb = rect.get('body') or rect.get('geom', [{}])[0].get('bodyBBox')
            if isinstance(bb, dict):
                bb = [bb['minX'], bb['minY'], bb['maxX'], bb['maxY']]
            if bb and min(bb[0], bb[2]) <= 460 and max(bb[0], bb[2]) >= 320 \
               and bb[1] - 5 <= y <= bb[3] + 5:
                raise AssertionError('band %s not clear of %s %s' % (y, ref, bb))

    json.dump(rep, open(os.path.join(OUT, 'case12_lead_cross.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('PASS case12: pin-lead occlusion detected; trunk detour planned before accepting crossing')


if __name__ == '__main__':
    main()
