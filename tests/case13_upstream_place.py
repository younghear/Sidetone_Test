# -*- coding: utf-8 -*-
"""Case 13: rule 27 — relocate the whole source/load group above to avoid a crossing.

Positive: current live Sidetone_Test layout after moving the V_REF divider
          (R_b1/R_b2/C_b + 3V3_AVDD/AGND flags) and R4 into the clear upper
          band, with V_REF descending from y=1065 to R4-1 -> crossings_review=0
          and all hard crossing checks = 0.
Negative: restore the old V_REF horizontal trunk (y=880) crossing the U4A_INN
          vertical branch at (450,880) -> UPSTREAM_PLACE_HINT reports the
          horizontal trunk net and a clear upper band above the local parts.
"""
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import audit_crossings as A  # noqa: E402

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
    print('positive (source/load group above):', json.dumps(s, ensure_ascii=False))
    assert rep['passed'], s
    assert s['crossings_review'] == 0, 'rule 27 target is zero crossings'
    assert all('upstream_hint' in c for c in rep['crossings'])

    # Negative: the old lower V_REF trunk y=880 crosses U4A_INN x=450 at (450,880)
    bad = copy.deepcopy(dump)
    bad['items'].append({'primitiveId': 'fake_vref_lower', 'type': 'Wire',
                         'net': 'V_REF', 'line': [[320, 880], [480, 880]]})
    bad['items'].append({'primitiveId': 'fake_inn_vertical', 'type': 'Wire',
                         'net': 'U4A_INN', 'line': [[450, 870], [450, 926]]})
    rep_bad = A.audit(bad, pins, geom)
    hit = [c for c in rep_bad['crossings'] if c['point'] == [450, 880]]
    print('negative (V_REF x U4A_INN at 450,880):', hit[0]['upstream_hint'] if hit else None)
    assert hit, 'expected (450,880) V_REF x U4A_INN crossing'
    up = hit[0]['upstream_hint']
    assert up is not None
    assert up['trunk_net'] == 'V_REF'
    assert up['suggested_upper_band'] > 880, 'upper band must be visually above the crossing'
    assert up['upper_parts'], 'expected nearby upper parts to move as a group'

    json.dump(rep, open(os.path.join(OUT, 'case13_upstream_place.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('PASS case13: upstream group placement is planned before accepting a crossing')


if __name__ == '__main__':
    main()
