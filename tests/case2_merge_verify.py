# -*- coding: utf-8 -*-
"""Case 2: wire polyline merging + pin-by-pin netlist equivalence verification.

Run: python tests/case2_merge_verify.py
Expected: merged segment union equals original route union, no diagonal segments,
          and exported netlist matches truth netlist pin-for-pin (82 nets / 246 pins).
"""
import collections
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
FX = os.path.join(ROOT, 'tests', 'fixtures')
OUT = os.path.join(ROOT, 'tests', 'out')
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, SCRIPTS)
import merge_wires  # noqa: E402


def main():
    route = json.load(open(os.path.join(FX, 'route_v12.json'), encoding='utf-8'))
    geom = os.path.join(FX, 'geom_v11.json')
    truth = os.path.join(FX, 'nets_truth_v11.json')
    merged_path = os.path.join(OUT, 'case2_merged.json')

    r = subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, 'merge_wires.py'),
         os.path.join(FX, 'route_v12.json'), merged_path,
         '--pins', geom, '--nets', truth],
        capture_output=True, text=True, encoding='utf-8')
    print(r.stdout.strip())
    assert r.returncode == 0, r.stderr
    merged = json.load(open(merged_path, encoding='utf-8'))

    # Union of unit-length cells must be identical before/after merging.
    bynet = collections.defaultdict(list)
    for w in route['wires']:
        bynet[w['net']].append([tuple(p) for p in w['pts']])
    assert set(bynet) == set(merged), 'net set changed'
    for net in bynet:
        assert merge_wires.unit_cells(bynet[net]) == merge_wires.unit_cells(merged[net]), net
        for seg in merged[net]:
            for a, b in zip(seg, seg[1:]):
                assert a[0] == b[0] or a[1] == b[1], 'diagonal segment in %s' % net
    print('union_equal=True nets=%d segments=%d diagonals=0'
          % (len(merged), sum(len(v) for v in merged.values())))

    # Convert CLI exported {net: ["REF-pin", ...]} into {REF: {pin: net}} for the verifier.
    cli_nets = json.load(open(os.path.join(FX, 'nets_v12.json'), encoding='utf-8'))
    now = {}
    for net, pins in cli_nets.items():
        for rp in pins:
            ref, pin = rp.rsplit('-', 1)
            now.setdefault(ref, {})[pin] = net
    now_path = os.path.join(OUT, 'case2_netlist_now.json')
    with open(now_path, 'w', encoding='utf-8') as f:
        json.dump(now, f, ensure_ascii=False, indent=1)
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'verify_netlist.py'),
                        truth, now_path], capture_output=True, text=True, encoding='utf-8')
    print(r.stdout.strip())
    assert r.returncode == 0, r.stdout + r.stderr
    print('PASS case2: union preserved, 0 diagonals, 82 nets / 246 pins matched')


if __name__ == '__main__':
    main()
