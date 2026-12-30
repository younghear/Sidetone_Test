# -*- coding: utf-8 -*-
"""Case 11: rule 24 — swap whole opposite-net branches before accepting a crossing.

Negative (old layout from the user screenshot): NODE_A horizontal trunk y=970
crosses NODE_B vertical branch x=320, with R2 (NODE_B) above the trunk and
D3/D4 (NODE_A) below it -> crossing exists and `branch_swap_hint` lists the
upper/lower parts whose groups should be swapped.

Positive (swapped layout): D3/D4 moved above the trunk, R2/R5 moved below it;
each net stays on one side of its trunk -> crossings_review = 0.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import audit_crossings as A  # noqa: E402


def wire(wid, net, line):
    return {'primitiveId': wid, 'type': 'Wire', 'net': net, 'line': line}


def main():
    geom_old = {
        'R2': {'body': [250, 1026, 270, 1034]},
        'R5': {'body': [410, 1006, 430, 1014]},
        'D3': {'body': [254.5, 890.5, 270.5, 909.5]},
        'D4': {'body': [169.5, 890.5, 185.5, 909.5]},
        'R_bal1': {'body': [316, 900, 324, 920]},
    }
    geom_new = {
        'R2': {'body': [250, 896, 270, 904]},
        'R5': {'body': [410, 926, 430, 934]},
        'D3': {'body': [254.5, 1020.5, 270.5, 1039.5]},
        'D4': {'body': [169.5, 1020.5, 185.5, 1039.5]},
        'R_bal1': {'body': [316, 900, 324, 920]},
    }

    # Old layout: R2 (NODE_B) above, D3 (NODE_A) below, NODE_B crosses NODE_A.
    bad = {'items': [
        wire('w1', 'NODE_A', [[280, 970], [400, 970]]),
        wire('w2', 'NODE_A', [[280, 900], [280, 970]]),
        wire('w3', 'NODE_B', [[320, 930], [320, 1010], [400, 1010]]),
        wire('w4', 'NODE_B', [[320, 1010], [320, 1030], [280, 1030]]),
        wire('w5', 'TX_AC', [[235, 970], [235, 1030], [240, 1030]]),
    ]}
    rep_bad = A.audit(bad, None, geom_old)
    sb = rep_bad['summary']
    print('negative (old branches):', json.dumps(sb, ensure_ascii=False))
    assert sb['crossings_review'] == 1
    c = rep_bad['crossings'][0]
    assert c['point'] == [320, 970]
    hint = c.get('swap_hint')
    assert hint and hint['trunk_net'] == 'NODE_A' and hint['branch_net'] == 'NODE_B'
    upper = [p['ref'] for p in hint['upper_parts']]
    lower = [p['ref'] for p in hint['lower_parts']]
    assert 'R2' in upper and 'D3' in lower, (upper, lower)

    # Swapped layout: D3/D4 above NODE_A, R2/R5/R_bal1 below -> no crossing.
    good = {'items': [
        wire('w1', 'NODE_A', [[280, 970], [400, 970]]),
        wire('w2', 'NODE_A', [[280, 1030], [280, 970]]),
        wire('w3', 'NODE_B', [[280, 900], [280, 930], [320, 930], [400, 930]]),
        wire('w4', 'TX_AC', [[235, 970], [235, 900], [240, 900]]),
    ]}
    rep_good = A.audit(good, None, geom_new)
    sg = rep_good['summary']
    print('positive (swapped branches):', json.dumps(sg, ensure_ascii=False))
    assert sg['crossings_review'] == 0
    assert sg['wire_body_cross'] == 0 and rep_good['passed']

    OUT = os.path.join(ROOT, 'tests', 'out')
    os.makedirs(OUT, exist_ok=True)
    json.dump({'negative': rep_bad, 'positive': rep_good},
              open(os.path.join(OUT, 'case11_branch_swap.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('PASS case11: branch-swap hint detects opposite-net branches and swap removes crossing')


if __name__ == '__main__':
    main()
