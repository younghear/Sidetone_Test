# -*- coding: utf-8 -*-
"""Compare the exported netlist against the truth netlist, pin by pin.

Usage:
    python verify_netlist.py nets_truth.json nets_now.json

nets_truth.json : { netName: ["REF-pin", ...], ... }
nets_now.json   : output of the CLI dump step:
                  { "REF": { "1": "NET", "2": "", ... }, ... }      (designator -> pin -> net)

Exit code 0 when identical (same nets, same pin membership), 1 otherwise.
"""
import argparse
import json
import sys
import collections


def main():
    ap = argparse.ArgumentParser(
        description="Compare exported netlist (designator -> pin -> net) against truth netlist (net -> [REF-pin]).")
    ap.add_argument("truth", help="nets_truth.json: {netName: [REF-pin, ...]}")
    ap.add_argument("now", help="netlist now: {REF: {pin: netName}} (empty string = unconnected)")
    a = ap.parse_args()
    truth = json.load(open(a.truth, encoding='utf-8'))
    now = json.load(open(a.now, encoding='utf-8'))

    cur = collections.defaultdict(list)
    cur_pin = {}
    for des, pins in now.items():
        for p, n in pins.items():
            if n:
                cur[n].append("%s-%s" % (des, p))
                cur_pin[(des, str(p))] = n

    truth_pin = {}
    for n, ps in truth.items():
        for p in ps:
            r, pn = p.rsplit('-', 1)
            truth_pin[(r, pn)] = n

    wrong = [(k, truth_pin[k], cur_pin.get(k)) for k in truth_pin if cur_pin.get(k) != truth_pin[k]]
    extra = [(k, n) for k, n in cur_pin.items() if k not in truth_pin]
    missing_nets = [n for n in truth if n not in cur]
    extra_nets = [n for n in cur if n not in truth]
    count_diff = [(n, len(cur[n]), len(truth[n])) for n in truth
                  if n in cur and len(cur[n]) != len(truth[n])]

    print("truth pins", len(truth_pin), "current wired pins", len(cur_pin))
    print("wrong:", len(wrong))
    for w in wrong[:30]:
        print("   ", w)
    print("extra pins:", len(extra), extra[:20])
    print("missing nets:", missing_nets)
    print("extra nets:", extra_nets)
    print("pin-count mismatch:", count_diff)
    ok = not (wrong or extra or missing_nets or extra_nets or count_diff)
    print("NETLIST IDENTICAL" if ok else "NETLIST MISMATCH")
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
