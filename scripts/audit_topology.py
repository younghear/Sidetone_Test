# -*- coding: utf-8 -*-
"""Rules 14 & 15 topology audit: prefer T-junctions, forbid unnecessary small jogs.

Usage:
    python audit_topology.py text_dump.json [--max-sep 90] [--min-overlap 30]
                           [--max-jog 15] [-o report.json]

Detects:
- U-shaped detours (rule 14): two parallel legs of the same net joined by a cap at
  one end, where the outer leg's far end exits sideways.  Collapse into a single
  trunk with a T-branch (fewer bends / connection points, shorter wire length).
- Small jogs (rule 15): a short straight segment (<= max_jog, default 15 px) whose
  two ends both meet perpendicular same-net segments, i.e. a tiny stair-step in
  an otherwise straight run.  Fix by translating the component or aligning the
  trunk coordinate so that the pin lies directly on the trunk (straight line),
  rather than accepting a 5 px dog-leg.

Also reports per-net wire objects, junction points (degree >= 3), and total wire
length.  Both `u_detours` and `jogs` must be 0 for a clean sheet.
"""
import argparse
import collections
import json
import sys

EPS = 0.01


def _num(v):
    return round(float(v), 2)


def load_wires(dump):
    d = dump.get('value', dump) if isinstance(dump, dict) else dump
    if isinstance(d, dict) and isinstance(d.get('value'), dict):
        d = d['value']
    items = d.get('items', []) if isinstance(d, dict) else []
    out = []
    for it in items:
        if it.get('type') != 'Wire':
            continue
        pts = [(_num(p[0]), _num(p[1])) for p in it.get('line', [])]
        if len(pts) >= 2:
            out.append({'id': it.get('primitiveId'), 'net': it.get('net') or '',
                        'pts': pts})
    return out, d


def unit_segments(wires):
    segs = []
    for w in wires:
        for a, b in zip(w['pts'], w['pts'][1:]):
            if a == b:
                continue
            if a[0] != b[0] and a[1] != b[1]:
                continue  # diagonal (reported elsewhere)
            segs.append((w['net'], a, b, w['id']))
    return segs


def split_segments(segs):
    """Split segments at every same-net endpoint / intersection point."""
    by_net = collections.defaultdict(list)
    for net, a, b, wid in segs:
        by_net[net].append((a, b, wid))
    out = []
    for net, group in by_net.items():
        xs = set()
        ys = set()
        for a, b, _ in group:
            xs.add(a[0]); xs.add(b[0])
            ys.add(a[1]); ys.add(b[1])
        for a, b, wid in group:
            if a[0] == b[0]:
                x = a[0]
                cuts = sorted(y for y in ys if min(a[1], b[1]) - EPS <= y <= max(a[1], b[1]) + EPS)
                for y1, y2 in zip(cuts, cuts[1:]):
                    out.append((net, (x, y1), (x, y2), wid))
            else:
                y = a[1]
                cuts = sorted(x for x in xs if min(a[0], b[0]) - EPS <= x <= max(a[0], b[0]) + EPS)
                for x1, x2 in zip(cuts, cuts[1:]):
                    out.append((net, (x1, y), (x2, y), wid))
    return out


def maximal_runs(segs):
    """Merge collinear contiguous same-net unit segments into maximal runs."""
    runs = collections.defaultdict(
        lambda: {'V': collections.defaultdict(list), 'H': collections.defaultdict(list)})
    for net, a, b, wid in segs:
        if a[0] == b[0]:
            runs[net]['V'][a[0]].append((min(a[1], b[1]), max(a[1], b[1])))
        else:
            runs[net]['H'][a[1]].append((min(a[0], b[0]), max(a[0], b[0])))
    merged = {}
    for net, by_dir in runs.items():
        merged[net] = {}
        for orient, by_coord in by_dir.items():
            res = []
            for coord, ivs in by_coord.items():
                ivs.sort()
                cur = list(ivs[0])
                for lo, hi in ivs[1:]:
                    if lo <= cur[1] + EPS:
                        cur[1] = max(cur[1], hi)
                    else:
                        res.append((coord, cur[0], cur[1]))
                        cur = [lo, hi]
                res.append((coord, cur[0], cur[1]))
            merged[net][orient] = res
    return merged


def graph_stats(segs):
    """Bends = interior polyline vertices; junctions = degree>=3 graph nodes."""
    adj = collections.defaultdict(set)
    for net, a, b, _ in segs:
        adj[(net, a)].add(b)
        adj[(net, b)].add(a)
    junctions = collections.defaultdict(list)
    for (net, p), nb in adj.items():
        if len(nb) >= 3:
            junctions[net].append(p)
    # count bends from original polylines (collinear vertices excluded)
    bends = collections.Counter()
    length = collections.Counter()
    for net, a, b, _ in segs:
        length[net] += abs(a[0] - b[0]) + abs(a[1] - b[1])
    return {n: {'junctions': sorted(junctions.get(n, [])),
                'junction_count': len(junctions.get(n, [])),
                'length': round(length[n], 1)} for n in length}


def find_u_detours(wires, max_sep=90.0, min_overlap=30.0):
    segs = split_segments(unit_segments(wires))
    runs = maximal_runs(segs)
    detours = []
    for net, dirs in sorted(runs.items()):
        verts = dirs.get('V', [])
        hors = dirs.get('H', [])
        # cap at bottom (y=cap_y) joining x1 and x2; outer leg exits sideways at its top
        for i in range(len(verts)):
            x1, lo1, hi1 = verts[i]
            for j in range(i + 1, len(verts)):
                x2, lo2, hi2 = verts[j]
                sep = abs(x2 - x1)
                if sep > max_sep or sep < EPS:
                    continue
                ov_lo, ov_hi = max(lo1, lo2), min(hi1, hi2)
                if ov_hi - ov_lo < min_overlap:
                    continue
                for cap_y in (ov_lo, ov_hi):
                    cap = [h for h in hors
                           if abs(h[0] - cap_y) < EPS and
                           min(h[1], h[2]) <= min(x1, x2) + EPS and
                           max(h[1], h[2]) >= max(x1, x2) - EPS]
                    if not cap:
                        continue
                    # outer leg = the leg whose far end is on the opposite side of the cap
                    for x_trunk, trunk, x_outer, outer in ((x1, (lo1, hi1), x2, (lo2, hi2)),
                                                           (x2, (lo2, hi2), x1, (lo1, hi1))):
                        far_y = outer[1] if abs(cap_y - outer[0]) < EPS else outer[0]
                        if abs(far_y - cap_y) < min_overlap:
                            continue
                        # exit sideways from outer leg's far end, away from trunk
                        away = 1 if x_outer > x_trunk else -1
                        exits = [h for h in hors
                                 if abs(h[0] - far_y) < EPS and
                                 ((away > 0 and h[2] >= x_outer - EPS) or
                                  (away < 0 and h[1] <= x_outer + EPS))]
                        if not exits:
                            continue
                        # trunk must extend to far_y or beyond, so T can be placed on it
                        if not (trunk[0] - EPS <= far_y <= trunk[1] + EPS):
                            continue
                        ex = max(exits, key=lambda h: h[2]) if away > 0 else min(exits, key=lambda h: h[1])
                        exit_end = ex[2] if away > 0 else ex[1]
                        old_len = sep + abs(far_y - cap_y) + abs(exit_end - x_outer)
                        new_len = abs(x_trunk - exit_end)
                        detours.append({
                            'net': net, 'pattern': 'U_detour',
                            'cap_y': cap_y, 'trunk_x': x_trunk, 'outer_x': x_outer,
                            'far_y': far_y, 'exit_end_x': exit_end,
                            'suggested_T': [x_trunk, far_y],
                            'old_length': round(old_len, 1), 'new_length': round(new_len, 1),
                            'saving': round(old_len - new_len, 1)
                        })
                        break
                    if detours and detours[-1]['net'] == net and detours[-1]['far_y'] == far_y:
                        break
    # deduplicate (same net + T point)
    seen = set()
    uniq = []
    for d in detours:
        key = (d['net'], d['cap_y'], d['trunk_x'], d['outer_x'], d['far_y'])
        if key not in seen:
            seen.add(key)
            uniq.append(d)
    return uniq


def find_jogs(runs, max_jog=15.0, min_side=20.0):
    """Rule 15: tiny stair-step segment between two perpendicular same-net runs.

    A short segment (<= max_jog px) whose both ends meet a perpendicular same-net
    run and at least one side is >= min_side px is an unnecessary dog-leg.  It can
    usually be eliminated by translating a component or aligning the trunk so the
    pin lies directly on the trunk (one straight line) — no jog, one fewer bend.
    """
    jogs = []
    for net, dirs in sorted(runs.items()):
        for short_ori, long_ori in (('H', 'V'), ('V', 'H')):
            for coord, lo, hi in dirs.get(short_ori, []):
                span = hi - lo
                if span < EPS or span > max_jog:
                    continue

                def touching(end):
                    best = 0.0
                    for lc, llo, lhi in dirs.get(long_ori, []):
                        if abs(lc - end) < EPS and \
                           (abs(llo - coord) < EPS or abs(lhi - coord) < EPS):
                            best = max(best, lhi - llo)
                    return best

                l1, l2 = touching(lo), touching(hi)
                if l1 > EPS and l2 > EPS and max(l1, l2) >= min_side:
                    jogs.append({
                        'net': net, 'pattern': 'small_jog',
                        'orientation': short_ori, 'coord': coord,
                        'span': [lo, hi], 'length': round(span, 1),
                        'side_lengths': [round(l1, 1), round(l2, 1)],
                        'suggestion': 'translate component or align trunk to make a straight connection',
                    })
    return jogs


def audit(dump, max_sep=90.0, min_overlap=30.0, max_jog=15.0):
    wires, d = load_wires(dump)
    segs = split_segments(unit_segments(wires))
    stats = graph_stats(segs)
    runs = maximal_runs(segs)
    detours = find_u_detours(wires, max_sep, min_overlap)
    jogs = find_jogs(runs, max_jog)
    by_wire = collections.Counter(w['net'] for w in wires)
    for n, st in stats.items():
        st['wire_objects'] = by_wire[n]
    total_len = round(sum(st['length'] for st in stats.values()), 1)
    total_junc = sum(st['junction_count'] for st in stats.values())
    rep = {
        'summary': {
            'wire_objects': len(wires),
            'nets': len(stats),
            'total_length': total_len,
            'junction_points': total_junc,
            'u_detours': len(detours),
            'jogs': len(jogs),
            'potential_saving': round(sum(d['saving'] for d in detours), 1),
        },
        'detours': sorted(detours, key=lambda x: -x['saving']),
        'jogs': sorted(jogs, key=lambda x: -(x['side_lengths'][0] + x['side_lengths'][1])),
        'per_net': stats,
    }
    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('text_dump')
    ap.add_argument('--max-sep', type=float, default=90.0)
    ap.add_argument('--min-overlap', type=float, default=30.0)
    ap.add_argument('--max-jog', type=float, default=15.0)
    ap.add_argument('-o', '--output')
    args = ap.parse_args()
    dump = json.load(open(args.text_dump, encoding='utf-8'))
    rep = audit(dump, args.max_sep, args.min_overlap, args.max_jog)
    s = rep['summary']
    print('TOPOLOGY: wires=%d nets=%d length=%.1f junctions=%d U_detours=%d '
          'jogs=%d saving=%.1f'
          % (s['wire_objects'], s['nets'], s['total_length'], s['junction_points'],
             s['u_detours'], s['jogs'], s['potential_saving']))
    for d in rep['detours']:
        print('  U_DETOUR %-18s cap_y=%.1f trunk_x=%.1f outer_x=%.1f far_y=%.1f '
              'T=%s saving=%.1f'
              % (d['net'], d['cap_y'], d['trunk_x'], d['outer_x'], d['far_y'],
                 d['suggested_T'], d['saving']))
    for j in rep['jogs']:
        print('  SMALL_JOG %-18s %s coord=%.1f span=%s sides=%s'
              % (j['net'], j['orientation'], j['coord'], j['span'], j['side_lengths']))
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
    return 1 if (rep['detours'] or rep['jogs']) else 0


if __name__ == '__main__':
    sys.exit(main())
