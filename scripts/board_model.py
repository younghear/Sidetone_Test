# -*- coding: utf-8 -*-
"""Board model for the schematic router.

Inputs (JSON files, produced by the CLI dump steps in SKILL.md):
  geom.json  : { ref: { anchor:[x,y], rot:int, mir:bool, body:[x1,y1,x2,y2],
                       pins:[[pinNo, x, y, side, len], ...] } }
  nets.json  : { netName: ["REF-pin", ...], ... }          (truth netlist)

Outputs (module attributes):
  P      : {(ref, pin): {'x': int, 'y': int, 'side': str, 'len': int}}
  PINS   : { ref: {pin: {...}} }
  BODY   : { ref: (x1, y1, x2, y2) }
  ANCH   : { ref: (x, y) }
  NETS   : OrderedDict{ net: [(ref, pin), ...] }
  PIN2NET: {(ref, pin): net}
  UNIT_VALID: { ref: set(pin) }   (multi-unit op-amps: only this unit's pins)

Usage:
  import board_model
  B = board_model.load('geom.json', 'nets.json')
"""
import json
import collections

SIDES = {'left': (-1, 0), 'right': (1, 0), 'top': (0, 1), 'bottom': (0, -1)}


class Board(object):
    def __init__(self, geom, nets, unit_valid=None):
        self.P = {}
        self.PINS = collections.defaultdict(dict)
        self.BODY = {}
        self.ANCH = {}
        self.TR = nets

        for ref, g in geom.items():
            self.BODY[ref] = tuple(g['body'])
            self.ANCH[ref] = tuple(g['anchor'])
            valid = unit_valid.get(ref) if unit_valid else None
            for p in g['pins']:
                pn = str(p[0])
                if valid is not None and pn not in valid:
                    continue  # multi-unit symbol: other units' duplicate pin
                d = {'x': int(p[1]), 'y': int(p[2]), 'side': p[3], 'len': int(p[4])}
                self.P[(ref, pn)] = d
                self.PINS[ref][pn] = d

        self.NETS = collections.OrderedDict()
        for n, ps in nets.items():
            self.NETS[n] = [tuple(p.rsplit('-', 1)) for p in ps]

        self.PIN2NET = {}
        for n, ps in self.NETS.items():
            for rp in ps:
                self.PIN2NET[rp] = n

        missing = [rp for rp in self.PIN2NET if rp not in self.P]
        if missing:
            raise SystemExit("missing pins in geometry: %s" % missing[:20])


def normalize_geom(raw):
    """Accept the flexible dump shapes and return {ref: {anchor, body, pins}}.

    Shapes handled:
      A) { "value": { "n": 79, "comps": [ {ref, x, y, pins:[{no,x,y,side,len}], bbox:[...]}, ... ] } }
      B) [ {ref, x, y, bbox, pins}, ... ] or { "comps": [...] }
      C) already normalized: { ref: {anchor:[x,y], body:[x1,y1,x2,y2], pins:[[no,x,y,side,len], ...]} }
    """
    if isinstance(raw, dict) and 'value' in raw and 'comps' in (raw['value'] or {}):
        raw = raw['value']
    if isinstance(raw, dict) and 'comps' in raw:
        raw = raw['comps']

    if isinstance(raw, list):
        out = {}
        for c in raw:
            pins = []
            for p in c.get('pins', []):
                if isinstance(p, dict):
                    pins.append([str(p['no']), int(p['x']), int(p['y']), p['side'], int(p['len'])])
                else:
                    pins.append([str(p[0]), int(p[1]), int(p[2]), p[3], int(p[4])])
            bbox = c.get('body') or c.get('bbox')
            if bbox is None:
                xs = [p[1] for p in pins] or [int(c.get('x', 0))]
                ys = [p[2] for p in pins] or [int(c.get('y', 0))]
                bbox = [min(xs), min(ys), max(xs), max(ys)]
            out[c['ref']] = {
                'anchor': [int(c.get('x', 0)), int(c.get('y', 0))],
                'body': [int(v) for v in bbox],
                'pins': pins,
            }
        return out

    # shape C: normalized or D (dict of refs where 'pins' holds dicts)
    out = {}
    for ref, g in raw.items():
        pins = []
        for p in g.get('pins', []):
            if isinstance(p, dict):
                pins.append([str(p['no']), int(p['x']), int(p['y']), p['side'], int(p['len'])])
            else:
                pins.append([str(p[0]), int(p[1]), int(p[2]), p[3], int(p[4])])
        body = g.get('body') or g.get('bbox')
        anchor = g.get('anchor') or [g.get('x', 0), g.get('y', 0)]
        out[ref] = {'anchor': [int(anchor[0]), int(anchor[1])],
                    'body': [int(v) for v in body], 'pins': pins}
    return out


def load(geom_path, nets_path, unit_valid=None):
    raw = json.load(open(geom_path, encoding='utf-8'))
    geom = normalize_geom(raw)
    nets = json.load(open(nets_path, encoding='utf-8'))
    return Board(geom, nets, unit_valid=unit_valid)


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description="Load geometry + truth nets into a Board model")
    ap.add_argument("geom", help="geom.json: {REF: {pins: [[num,x,y,side,len]], bbox: [...]}}")
    ap.add_argument("nets", help="nets_truth.json: {netName: [REF-pin, ...]}")
    ap.add_argument("--unit-valid", default=None, help="JSON list of valid REF-pin (multi-unit symbols)")
    a = ap.parse_args()
    uv = None
    if a.unit_valid:
        uv = set(json.load(open(a.unit_valid, encoding='utf-8')))
    B = load(a.geom, a.nets, unit_valid=uv)
    print("components", len(B.BODY), "nets", len(B.NETS), "pins", len(B.P))
