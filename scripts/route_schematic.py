# -*- coding: utf-8 -*-
"""Orthogonal schematic router (A* on a lattice).

Usage:
    python route_schematic.py geom.json nets.json plan.json -o route.json

geom.json / nets.json  : see board_model.py
plan.json:
    {
      "grid": 5,
      "bounds": [5, 2215, 80, 1520],          # xmin, xmax, ymin, ymax
      "body_margin": 4,                        # halo around a symbol body
      "stub_dists": [10, 15, 20, 25, 30, 35, 40],
      "bend_penalty": 0.9,
      "pwr":   {"AGND": "Ground", "DGND": "Ground", "+5V_IN": "Power"},
      "label": ["BRIDGE_DC", "V_RX", ...],     # cross-module nets -> NetLabel
      "single": [...],                         # one-pin nets -> NetLabel
      "explicit": [                            # optional hand-laid buses
          {"net": "KEY_C1", "pts": [[1730,1335],[1750,1335],[1750,1395],[1950,1395]]}
      ],
      "text_boxes": [                          # rule 12: fixed text to avoid
          {"kind": "DESIGNATOR", "label": "R1", "rect": [x1,y1,x2,y2]}
      ],
      "text_margin": 5,                         # min clearance (px) around fixed text boxes
      "label_clearance": 5,                     # min gap (px) around generated labels/flags
      "tree_routing": true                      # rule 14: T-branch tree instead of star/U detours
    }

Output route.json:
    {"wires":   [{"pts": [[x,y],...], "net": "...", "kind": "stub|link|bus"}],
     "labels":  [{"net": "...", "x": 0, "y": 0, "rot": 0}],
     "flags":   [{"net": "...", "x": 0, "y": 0, "type": "Ground|Power"}],
     "fail":    [...]}

Rules encoded (see SKILL.md): every pin gets an escape stub first; power/ground pins get
a power-flag symbol at the stub end; cross-module nets get a NetLabel; a module-internal
net is routed with A* that refuses bodies, foreign pin bars, foreign escape rays,
foreign-net occupancy and fixed text boxes (silkscreen/designator/value/comments, rule 12);
all segments are axis-aligned. With `tree_routing` (default true, rule 14), each new pin of a
multi-pin net connects to the nearest point of the already-routed tree and the hit wire is split at
that T point, minimizing connection points, bends and total length instead of star/U detours.
"""
import argparse
import collections
import heapq
import json
import sys

import board_model

SIDEV = {'left': (-1, 0), 'right': (1, 0), 'top': (0, 1), 'bottom': (0, -1)}


class Router(object):
    def __init__(self, B, plan):
        self.B = B
        self.plan = plan
        self.G = plan.get('grid', 5)
        self.BOUNDS = tuple(plan.get('bounds', (0, 3000, 0, 2000)))
        R = plan.get('body_margin', 4)
        self.SOLID = {ref: (bb[0] - R, bb[1] - R, bb[2] + R, bb[3] + R)
                      for ref, bb in B.BODY.items()}
        self.PIN = B.P
        self.PIN_XY = {k: (d['x'], d['y']) for k, d in B.P.items()}
        self.XY_TO_PIN = collections.defaultdict(list)
        for k, v in self.PIN_XY.items():
            self.XY_TO_PIN[v].append(k)

        self.occ = collections.defaultdict(set)       # lattice point -> set(net)
        self.wires = []
        self.labels = []
        self.flags = []
        self.fail = []
        self.covered = set()

        # Rules 12 & 13: fixed text boxes (designator / value / pin text / comments)
        # and generated NetLabel / NetFlag text must keep a real clearance, not just
        # avoid overlap. Default 5 px = one routing grid (~0.6x text height).
        m = plan.get('text_margin', 5)
        self.LABEL_CLEARANCE = plan.get('label_clearance', m)
        self.TEXT_RAW = [tuple(tb['rect'] if isinstance(tb, dict) else tb)
                         for tb in plan.get('text_boxes', [])]
        self.TEXT = [(r[0] - m, r[1] - m, r[2] + m, r[3] + m)
                     for r in self.TEXT_RAW]
        self.LABEL_BOXES = []
        self.LABEL_KIND = {}   # net -> 'label' | 'flag'

        self._build_pin_bars()
        self._build_escape_rays()

    # ---------- geometry helpers ----------
    def seg_pts(self, a, b):
        (x1, y1), (x2, y2) = a, b
        g = self.G
        if x1 == x2:
            return [(x1, y) for y in range(min(y1, y2), max(y1, y2) + 1, g)]
        if y1 == y2:
            return [(x, y1) for x in range(min(x1, x2), max(x1, x2) + 1, g)]
        return []

    @staticmethod
    def seg_pts_all(a, b):
        (x1, y1), (x2, y2) = a, b
        if x1 == x2:
            return [(x1, y) for y in range(min(y1, y2), max(y1, y2) + 1)]
        if y1 == y2:
            return [(x, y1) for x in range(min(x1, x2), max(x1, x2) + 1)]
        return []

    @staticmethod
    def seg_hits_rect(a, b, r):
        (x1, y1), (x2, y2) = a, b
        rx1, ry1, rx2, ry2 = r
        if x1 == x2:
            if not (rx1 < x1 < rx2):
                return False
            lo, hi = min(y1, y2), max(y1, y2)
            return lo < ry2 and hi > ry1
        if y1 == y2:
            if not (ry1 < y1 < ry2):
                return False
            lo, hi = min(x1, x2), max(x1, x2)
            return lo < rx2 and hi > rx1
        return True

    def body_hit(self, a, b, ignore=()):
        for ref, r in self.SOLID.items():
            if ref in ignore:
                continue
            if self.seg_hits_rect(a, b, r):
                return ref
        return None

    def text_hit(self, a, b):
        for r in self.TEXT:
            if self.seg_hits_rect(a, b, r):
                return r
        return None

    @staticmethod
    def rect_intersect(a, b):
        return (a[0] < b[2] and b[0] < a[2] and
                a[1] < b[3] and b[1] < a[3])

    def label_rect(self, x, y, net, kind, side=None):
        if kind == 'flag':
            return (x - 11, y - 11, x + 11, y + 11)
        w = 4.2 * len(str(net)) + 2
        # Place the label text on the outward side of the pin, away from the symbol body.
        if side == 'left':
            return (x - w, y - 8, x, y)
        if side == 'top':
            return (x - 8, y, x, y + w)
        if side == 'bottom':
            return (x, y - w, x + 8, y)
        return (x, y, x + w, y + 8)

    def label_rect_ok(self, x, y, net, kind, side=None):
        c = self.LABEL_CLEARANCE
        r = self.label_rect(x, y, net, kind, side)
        rc = (r[0] - c, r[1] - c, r[2] + c, r[3] + c)
        for br in self.B.BODY.values():
            if self.rect_intersect(rc, br):
                return False
        for tr in self.TEXT_RAW:
            if self.rect_intersect(rc, tr):
                return False
        for lr in self.LABEL_BOXES:
            if self.rect_intersect(rc, lr):
                return False
        # no wire may come within `c` of a generated label (its own anchor excepted)
        for qx in range(int(rc[0]) // self.G * self.G, int(rc[2]) + 1, self.G):
            for qy in range(int(rc[1]) // self.G * self.G, int(rc[3]) + 1, self.G):
                if (qx, qy) == (x, y):
                    continue
                if any(n != net for n in self.occ.get((qx, qy), ())):
                    return False
        return True

    def reserve_label_rect(self, x, y, net, kind, side=None):
        c = self.LABEL_CLEARANCE
        r = self.label_rect(x, y, net, kind, side)
        self.LABEL_BOXES.append(r)
        # From here on, later wires (explicit buses and A* links) must avoid
        # generated NetLabel / NetFlag text with the full clearance (rules 12 & 13).
        # On dense sheets set plan["defer_label_avoidance"]=true and fix the
        # resulting label collisions after writing with updateNetLabel.
        if not self.plan.get('defer_label_avoidance'):
            self.TEXT.append((r[0] - c, r[1] - c, r[2] + c, r[3] + c))

    def pin_net(self, k):
        return self.B.PIN2NET.get(k)

    def _build_pin_bars(self):
        # pin bar: from the tip back to the body edge; foreign nets must not touch it
        self.PINLINE_AT = collections.defaultdict(list)
        for k, d in self.PIN.items():
            dx, dy = SIDEV[d['side']]
            n = self.B.PIN2NET.get(k)
            self.PINLINE_AT[(d['x'], d['y'])]  # touch
            for i in range(1, d['len'] + 1):
                self.PINLINE_AT[(d['x'] - dx * i, d['y'] - dy * i)].append((k, n))

    def _build_escape_rays(self):
        # the stub-side ray of every pin: foreign wires must not overlap an escape stub
        self.FOREIGN_RAY = collections.defaultdict(list)
        for k, d in self.PIN.items():
            dx, dy = SIDEV[d['side']]
            n = self.B.PIN2NET.get(k)
            for i in range(1, 9):
                q = (d['x'] + dx * self.G * i, d['y'] + dy * self.G * i)
                self.FOREIGN_RAY[q].append((k, n))

    def seg_ok_raw(self, a, b, net, ignore=()):
        """like seg_ok but the body test uses the real (unpadded) symbol bbox"""
        if (a[0] != b[0]) and (a[1] != b[1]):
            return False
        for ref, r in self.B.BODY.items():
            if ref in ignore:
                continue
            if self.seg_hits_rect(a, b, r):
                return False
        if self.text_hit(a, b):
            return False
        for q in self.seg_pts(a, b):
            if any(n != net for n in self.occ.get(q, ())):
                return False
        for q in self.seg_pts_all(a, b):
            if q != a and q != b:
                if any(self.pin_net(k) != net for k in self.XY_TO_PIN.get(q, [])):
                    return False
            if any(n is not None and n != net for _k, n in self.PINLINE_AT.get(q, ())):
                return False
        return True

    def seg_ok(self, a, b, net, ignore=()):
        if (a[0] != b[0]) and (a[1] != b[1]):
            return False
        if self.body_hit(a, b, ignore):
            return False
        if self.text_hit(a, b):
            return False
        for q in self.seg_pts(a, b):
            if any(n != net for n in self.occ.get(q, ())):
                return False
        for q in self.seg_pts_all(a, b):
            if q != a and q != b:
                if any(self.pin_net(k) != net for k in self.XY_TO_PIN.get(q, [])):
                    return False
            if any(n is not None and n != net for _k, n in self.PINLINE_AT.get(q, ())):
                return False
        return True

    def addwire(self, pts, net, kind):
        pts = [tuple(p) for p in pts]
        cp = [pts[0]]
        for i in range(1, len(pts) - 1):
            x0, y0 = cp[-1]
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            if (x1 - x0) * (y2 - y1) == (y1 - y0) * (x2 - x1) and \
               (x1 - x0) * (x2 - x1) + (y1 - y0) * (y2 - y1) > 0:
                continue
            cp.append((x1, y1))
        if len(pts) > 1:
            cp.append(pts[-1])
        self.wires.append({'pts': cp, 'net': net, 'kind': kind})
        for u, v in zip(cp, cp[1:]):
            for q in self.seg_pts(u, v):
                self.occ[q].add(net)
        return cp

    # ---------- escape stubs ----------
    def pin_escape(self, k):
        if k in self.covered:
            return None
        ref, _pn = k
        d = self.PIN[k]
        dx, dy = SIDEV[d['side']]
        a = (d['x'], d['y'])
        net = self.pin_net(k)
        dists = self.plan.get('stub_dists', [10, 15, 20, 25, 30, 35, 40])
        fallback = None
        for dd in dists:
            b = (a[0] + dx * dd, a[1] + dy * dd)
            if not self.seg_ok_raw(a, b, net, ignore=[ref]):
                continue
            if any(self.pin_net(k2) != net for k2 in self.XY_TO_PIN.get(b, [])):
                continue
            lk = self.LABEL_KIND.get(net)
            if lk and not self.label_rect_ok(b[0], b[1], net, lk, side=d['side']):
                if fallback is None:
                    fallback = b
                continue
            return b
        return fallback

    def lay_stub(self, k):
        net = self.pin_net(k)
        b = self.pin_escape(k)
        if b is None:
            self.fail.append({'pin': list(k), 'net': net, 'error': 'no escape'})
            return None
        a = self.PIN_XY[k]
        self.addwire([a, b], net, 'stub')
        self.covered.add(k)
        return b

    def stub_end(self, k):
        a = self.PIN_XY[k]
        for w in self.wires:
            if w['kind'] == 'stub' and len(w['pts']) == 2 and tuple(w['pts'][0]) == a:
                return tuple(w['pts'][1])
        return None

    # ---------- A* ----------
    def astar(self, src, dst, net, bend=None, targets=None):
        """Find an orthogonal path from src to dst, or (rule 14) to any tree point."""
        if targets is None:
            if src == dst:
                return [src]
            goals = {dst}
        else:
            goals = set(targets)
            goals.discard(src)
            if not goals:
                return None
            if src in goals:
                return [src]
        if bend is None:
            bend = self.plan.get('bend_penalty', 0.9)
        xmin, xmax, ymin, ymax = self.BOUNDS
        G = self.G

        def nb(x, y):
            return xmin <= x <= xmax and ymin <= y <= ymax

        def h(x, y):
            return min(abs(x - gx) + abs(y - gy) for gx, gy in goals) / G

        start = (src[0], src[1], None)
        dist = {start: 0.0}
        prev = {}
        pq = [(h(src[0], src[1]), 0.0, src[0], src[1], None)]
        DIRS = [(G, 0), (-G, 0), (0, G), (0, -G)]
        seen = set()
        while pq:
            f, g, x, y, d = heapq.heappop(pq)
            if (x, y) in goals:
                path = [(x, y)]
                while (x, y, d) in prev:
                    x, y, d = prev[(x, y, d)]
                    path.append((x, y))
                path.reverse()
                return path
            if (x, y, d) in seen:
                continue
            seen.add((x, y, d))
            for di, (dx, dy) in enumerate(DIRS):
                nx, ny = x + dx, y + dy
                if not nb(nx, ny):
                    continue
                if (nx, ny) not in goals:
                    if self.body_hit((x, y), (nx, ny)):
                        continue
                    if self.text_hit((x, y), (nx, ny)):
                        continue
                    if any(self.pin_net(k) != net for k in self.XY_TO_PIN.get((nx, ny), [])):
                        continue
                    if any(n is not None and n != net for _k, n in self.PINLINE_AT.get((nx, ny), ())):
                        continue
                    if any(n is not None and n != net for _k, n in self.FOREIGN_RAY.get((nx, ny), ())):
                        continue
                    if any(n is not None and n != net
                           for q in self.seg_pts_all((x, y), (nx, ny))
                           for _k, n in self.PINLINE_AT.get(q, ())):
                        continue
                    if any(n is not None and n != net
                           for q in self.seg_pts_all((x, y), (nx, ny))
                           for _k, n in self.FOREIGN_RAY.get(q, ())):
                        continue
                    if any(self.pin_net(k) != net
                           for q in self.seg_pts_all((x, y), (nx, ny))
                           for k in self.XY_TO_PIN.get(q, [])):
                        continue
                if any(n != net for n in self.occ.get((nx, ny), ())):
                    continue
                step = 1.0
                if d is not None and di != d:
                    step += bend
                ng = g + step
                st = (nx, ny, di)
                if ng < dist.get(st, 1e18):
                    dist[st] = ng
                    prev[st] = (x, y, d)
                    heapq.heappush(pq, (ng + h(nx, ny), ng, nx, ny, di))
        return None

    @staticmethod
    def simplify_path(p):
        cp = [p[0]]
        for i in range(1, len(p) - 1):
            x0, y0 = cp[-1]
            x1, y1 = p[i]
            x2, y2 = p[i + 1]
            if (x1 - x0) * (y2 - y1) == (y1 - y0) * (x2 - x1) and \
               (x1 - x0) * (x2 - x1) + (y1 - y0) * (y2 - y1) > 0:
                continue
            cp.append((x1, y1))
        if len(p) > 1:
            cp.append(p[-1])
        return cp

    def route(self, net, a, b):
        p = self.astar(a, b, net)
        if p is None:
            for bd in (2.0, 4.0):
                p = self.astar(a, b, net, bend=bd)
                if p is not None:
                    break
        if p is None:
            return False
        self.addwire(self.simplify_path(p), net, 'link')
        return True

    # ---------- rule 14: T-branch tree routing (minimize connection points) ----------
    def tree_points(self, net):
        """Lattice points on already-laid same-net link/bus wires (T-branch anchors)."""
        pts = set()
        for w in self.wires:
            if w['net'] != net or w['kind'] == 'stub':
                continue
            for a, b in zip(w['pts'], w['pts'][1:]):
                for q in self.seg_pts(a, b):
                    pts.add(q)
        return pts

    def split_wire_at(self, net, t):
        """Split a same-net wire at an interior point so the renderer draws a T junction dot."""
        for idx, w in enumerate(self.wires):
            if w['net'] != net or w['kind'] == 'stub':
                continue
            pts = w['pts']
            for i in range(len(pts) - 1):
                a, b = pts[i], pts[i + 1]
                if t == a or t == b:
                    continue
                if (a[0] == t[0] == b[0] and min(a[1], b[1]) < t[1] < max(a[1], b[1])) or \
                   (a[1] == t[1] == b[1] and min(a[0], b[0]) < t[0] < max(a[0], b[0])):
                    self.wires[idx:idx + 1] = [
                        {'pts': pts[:i + 1] + [t], 'net': net, 'kind': w['kind']},
                        {'pts': [t] + pts[i + 1:], 'net': net, 'kind': w['kind']}
                    ]
                    return True
        return False

    def route_tree(self, net, eps):
        """Grow a rectilinear Steiner-like tree: each pin joins the nearest tree point
        via a T-branch, avoiding parallel U-shaped detours (rule 14)."""
        connected = [eps[0]]
        remaining = list(eps[1:])
        while remaining:
            tree_pts = self.tree_points(net) | {e for _, e in connected}
            best = None
            for k, e in remaining:
                d = min(abs(e[0] - p[0]) + abs(e[1] - p[1]) for p in tree_pts)
                if best is None or d < best[0]:
                    best = (d, k, e)
            _, k, e = best
            targets = tree_pts - {e}
            p = self.astar(e, None, net, targets=targets)
            if p is None:
                for bd in (2.0, 4.0):
                    p = self.astar(e, None, net, bend=bd, targets=targets)
                    if p is not None:
                        break
            if p is None:
                # Fallback: join the tree root directly (star branch) so a greedy
                # T-point choice never loses a pin that the explicit corridor can reach.
                root = connected[0][1]
                if self.route(net, root, e):
                    connected.append((k, e))
                else:
                    self.fail.append({'net': net, 'pin': list(k), 'error': 'route fail',
                                      'a': e, 'b': root})
            else:
                self.split_wire_at(net, p[-1])
                self.addwire(self.simplify_path(p), net, 'link')
                connected.append((k, e))
            remaining.remove((k, e))

    # ---------- main flow ----------
    def run(self):
        plan = self.plan
        PWR = plan.get('pwr', {})
        LABEL = plan.get('label', [])
        EXPLICIT = [it['net'] for it in plan.get('explicit', [])]
        # one-pin nets default to NetLabel unless the plan says otherwise
        SINGLE = plan.get('single')
        if SINGLE is None:
            SINGLE = [n for n, ps in self.B.NETS.items() if len(ps) == 1]
        DIRECT = [n for n, ps in self.B.NETS.items()
                  if len(ps) > 1 and n not in PWR and n not in LABEL
                  and n not in EXPLICIT]

        # 0) reserve every escape stub first
        for n in PWR:
            self.LABEL_KIND[n] = 'flag'
        for n in list(SINGLE) + list(LABEL):
            self.LABEL_KIND[n] = 'label'
        for n in list(SINGLE) + list(LABEL) + list(PWR) + list(EXPLICIT):
            for k in self.B.NETS.get(n, []):
                self.lay_stub(k)
        for n in DIRECT:
            for k in self.B.NETS[n]:
                self.lay_stub(k)

        # 1) single-pin nets -> NetLabel
        for n in SINGLE:
            for k in self.B.NETS[n]:
                e = self.stub_end(k)
                if e:
                    self.reserve_label_rect(e[0], e[1], n, 'label', side=self.PIN[k]['side'])
                    self.labels.append({'net': n, 'x': e[0], 'y': e[1], 'rot': 0})

        # 2) power/ground -> power-flag symbol
        for n, ftype in PWR.items():
            for k in self.B.NETS.get(n, []):
                e = self.stub_end(k)
                if e:
                    self.reserve_label_rect(e[0], e[1], n, 'flag')
                    self.flags.append({'net': n, 'x': e[0], 'y': e[1], 'type': ftype})

        # 3) cross-module nets -> NetLabel
        for n in LABEL:
            for k in self.B.NETS.get(n, []):
                e = self.stub_end(k)
                if e:
                    self.reserve_label_rect(e[0], e[1], n, 'label', side=self.PIN[k]['side'])
                    self.labels.append({'net': n, 'x': e[0], 'y': e[1], 'rot': 0})

        # 4) explicit buses (hand-laid, e.g. keypad): the bus points already start/end
        #    on the escape-stub ends, so every pin keeps its own stub wire.
        for item in plan.get('explicit', []):
            pts = [tuple(p) for p in item['pts']]
            for u, v in zip(pts, pts[1:]):
                if self.text_hit(u, v) or any(self.seg_hits_rect(u, v, r)
                                              for r in self.B.BODY.values()):
                    self.fail.append({'net': item['net'], 'error': 'explicit bus hits text/body',
                                      'a': u, 'b': v})
            self.addwire(pts, item['net'], 'bus')

        # 5) module-internal nets -> A*
        for n in DIRECT:
            eps = [(k, self.stub_end(k)) for k in self.B.NETS[n]]
            eps = [(k, e) for k, e in eps if e]
            if len(eps) < 2:
                continue
            if plan.get('tree_routing', True):
                self.route_tree(n, eps)
            else:
                root = eps[0][1]
                for k, e in eps[1:]:
                    if not self.route(n, root, e):
                        self.fail.append({'net': n, 'pin': list(k), 'error': 'route fail',
                                          'a': root, 'b': e})

        return {'wires': self.wires, 'labels': self.labels,
                'flags': self.flags, 'fail': self.fail}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('geom')
    ap.add_argument('nets')
    ap.add_argument('plan')
    ap.add_argument('-o', '--out', default='route.json')
    ap.add_argument('--unit-valid', default=None,
                    help='optional JSON: {ref: [pinNo, ...]} for multi-unit symbols')
    ap.add_argument('--board', action='store_true',
                    help='load board_model + plan and export anchor list (helper)')
    a = ap.parse_args()

    uv = None
    if a.unit_valid:
        uv = {k: set(map(str, v)) for k, v in json.load(open(a.unit_valid, encoding='utf-8')).items()}
    B = board_model.load(a.geom, a.nets, unit_valid=uv)
    plan = json.load(open(a.plan, encoding='utf-8'))
    R = Router(B, plan)
    out = R.run()
    json.dump(out, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False)
    print("wires", len(out['wires']), "labels", len(out['labels']),
          "flags", len(out['flags']), "fail", len(out['fail']))
    for f in out['fail'][:20]:
        print("FAIL", f)


if __name__ == '__main__':
    main()
