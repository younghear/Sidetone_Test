# -*- coding: utf-8 -*-
"""Rules 12 & 13 audit: silkscreen / designator / value / net label / net flag / comment text
must not be occluded by wires or component bodies (rule 12), must not overlap each other
(rule 13), AND must keep a minimum clear gap from wires, component bodies and other text.

Usage:
    python scripts/audit_text.py text_dump.json geom.json [-o report.json]
                                     [--text-boxes-out text_boxes.json]
                                     [--clearance 5] [--text-gap 5]

text_dump.json  : output of scripts/dump_text.js (attrs, texts, items)
geom.json       : normalized geometry {REF: {anchor, body, pins}, ...}
                  (see board_model.py)

Clearance policy (default 5 px = one 5 px routing grid, ~0.6x text height):
  - Text <-> Wire        : gap >= clearance   (rule 12)
  - Text <-> Symbol body : gap >= clearance   (rule 12)
  - Text <-> Text        : gap >= text_gap    (rule 13, defaults to clearance)
  Zero-overlap is NOT enough: a label touching a wire/symbol with 0-1 px gap fails.
  Pin name/number text drawn inside its own library symbol stays exempt (inherent).
"""
import argparse
import collections
import json
import math

FIXED_KINDS = ('DESIGNATOR', 'VALUE', 'PIN_NAME', 'PIN_NUMBER', 'COMMENT')
DEFAULT_CLEARANCE = 5.0


def rect_of(bb):
    return (bb['minX'], bb['minY'], bb['maxX'], bb['maxY'])


def _body_of(g):
    body = g.get('body')
    if not body and g.get('geom'):
        bbs = [e.get('bodyBBox') for e in g['geom'] if isinstance(e, dict) and e.get('bodyBBox')]
        if bbs:
            body = (min(b['minX'] for b in bbs), min(b['minY'] for b in bbs),
                    max(b['maxX'] for b in bbs), max(b['maxY'] for b in bbs))
    return tuple(body) if body else None


def normalize_geom(geom):
    """Accept both normalized {REF:{body,pins}} and raw CLI dump {REF:{geom,pins}}.

    Entries keyed '__<primitiveId>' in a raw CLI dump are NetFlag *glyph bodies*,
    not components; they are stripped from the component body map and returned
    separately by extract_flag_bodies() so rule 19 checks the real glyph box.
    """
    out = {}
    for ref, g in geom.items():
        if not isinstance(g, dict) or ref.startswith('__'):
            continue
        pins = g.get('pins', ()) or ()
        if pins and isinstance(pins[0], dict):
            pins = [(p['x'], p['y']) for p in pins if 'x' in p and 'y' in p]
        elif pins and isinstance(pins[0], list):
            pins = [(p[1], p[2]) for p in pins if len(p) >= 3]
        out[ref] = {'primitiveId': g.get('primitiveId'), 'anchor': g.get('anchor'),
                    'body': _body_of(g), 'pins': list(pins)}
    return out


def extract_flag_bodies(geom):
    """Return {flagPrimitiveId: glyphBBox} from raw CLI '__<id>' entries."""
    out = {}
    for ref, g in geom.items():
        if not isinstance(g, dict) or not ref.startswith('__'):
            continue
        bb = _body_of(g)
        if bb:
            out[ref[2:]] = bb
    return out


def flag_graphic_rect(it, flag_bodies=None):
    """Symbol-body bbox of a NetFlag (below its anchor).

    getPrimitivesBBox() returns only the flag's *name text* (above the anchor);
    the drawn power/ground glyph extends below it (typically x±10, y..y+19).
    Use the measured '__<flagId>' bodyBBox from the geometry dump when available.
    """
    fid = it.get('primitiveId')
    if flag_bodies and fid in flag_bodies:
        return flag_bodies[fid]
    x, y = it.get('x'), it.get('y')
    if x is None or y is None:
        return None
    rot = int(it.get('rotation') or 0) % 360
    corners = [(-10.5, 0.0), (10.5, 0.0), (-10.5, 19.0), (10.5, 19.0)]
    if rot == 90:
        corners = [(-dy, dx) for dx, dy in corners]
    elif rot == 180:
        corners = [(-dx, -dy) for dx, dy in corners]
    elif rot == 270:
        corners = [(dy, -dx) for dx, dy in corners]
    xs = [x + dx for dx, dy in corners]
    ys = [y + dy for dx, dy in corners]
    return (min(xs), min(ys), max(xs), max(ys))


def rect_intersect(a, b, margin=0.0):
    """True when the gap between rects a and b is strictly less than `margin`."""
    return (a[0] < b[2] + margin and b[0] < a[2] + margin and
            a[1] < b[3] + margin and b[1] < a[3] + margin)


def seg_hits_rect(a, b, r, margin=0.0):
    """True if an axis-aligned segment comes within `margin` of rect r.

    With margin=0 this means the segment crosses the interior of r.
    """
    (x1, y1), (x2, y2) = a, b
    rx1, ry1, rx2, ry2 = r[0] - margin, r[1] - margin, r[2] + margin, r[3] + margin
    if x1 == x2:
        if not (rx1 < x1 < rx2):
            return False
        return min(y1, y2) < ry2 and max(y1, y2) > ry1
    if y1 == y2:
        if not (ry1 < y1 < ry2):
            return False
        return min(x1, x2) < rx2 and max(x1, x2) > rx1
    return True


def seg_rect_gap(a, b, r):
    """Euclidean distance between an axis-aligned segment and rect r (0 if intersecting)."""
    (x1, y1), (x2, y2) = a, b
    rx1, ry1, rx2, ry2 = r
    if x1 == x2:
        dx = max(rx1 - x1, x1 - rx2, 0)
        dy = max(ry1 - max(y1, y2), min(y1, y2) - ry2, 0)
    elif y1 == y2:
        dx = max(rx1 - max(x1, x2), min(x1, x2) - rx2, 0)
        dy = max(ry1 - y1, y1 - ry2, 0)
    else:
        return 0.0
    return round(math.hypot(dx, dy), 2)


def rect_gap(a, b):
    """Euclidean distance between two rects (0 if overlapping)."""
    dx = max(a[0] - b[2], b[0] - a[2], 0)
    dy = max(a[1] - b[3], b[1] - a[3], 0)
    return round(math.hypot(dx, dy), 2)


def collect_texts(dump, geom):
    """Return list of {kind, label, owner, rect} for every *unique* visible text box.

    Deduplication (verified on the reference project):
      - NetLabel display text appears both as a `Name` attribute (value = net name,
        parent = Wire id) and as a NetLabel item bbox -> keep only the NetLabel item.
      - NetFlag designator appears both as a `Designator` attribute (parent = NetFlag
        id) and as a NetFlag item bbox -> keep only the NetFlag item.
      - Component value display is a `Name` attribute starting with '=' (parent =
        component id); pin annotations are `Pin Number` / `Pin Name` attributes.
    """
    comp_ids = {g['primitiveId'] for g in geom.values() if g.get('primitiveId')}
    texts = []
    for a in dump.get('attrs', []):
        if not a.get('visible') or not a.get('bbox'):
            continue
        key = a.get('key')
        parent = str(a.get('parent', ''))
        val = str(a.get('value'))
        if key == 'Designator' and parent in comp_ids:
            kind = 'DESIGNATOR'
        elif key == 'Name' and val.startswith('='):
            kind = 'VALUE'
        elif key == 'Pin Number':
            kind = 'PIN_NUMBER'
        elif key == 'Pin Name':
            kind = 'PIN_NAME'
        else:
            continue
        texts.append({'kind': kind, 'label': val, 'owner': parent,
                      'rect': rect_of(a['bbox'])})
    for t in dump.get('texts', []):
        if t.get('bbox'):
            texts.append({'kind': 'COMMENT', 'label': t.get('content', '')[:60],
                          'owner': None, 'rect': rect_of(t['bbox'])})
    for it in dump.get('items', []):
        if not it.get('bbox'):
            continue
        if it.get('type') == 'NetLabel':
            texts.append({'kind': 'NETLABEL', 'label': str(it.get('net')),
                          'owner': it.get('primitiveId'), 'rect': rect_of(it['bbox'])})
        elif it.get('type') == 'NetFlag':
            texts.append({'kind': 'NETFLAG', 'label': str(it.get('net')),
                          'owner': it.get('primitiveId'), 'rect': rect_of(it['bbox'])})
    # Zero-area bboxes (empty Designator attributes on unnamed primitives) are not visible text.
    return [t for t in texts if t['rect'][2] > t['rect'][0] and t['rect'][3] > t['rect'][1]]


def fixed_text_boxes(texts):
    """Boxes of fixed (non-wiring-generated) text for plan.json['text_boxes']."""
    return [{'kind': t['kind'], 'label': t['label'],
             'rect': [round(v, 2) for v in t['rect']]}
            for t in texts if t['kind'] in FIXED_KINDS]


def audit(dump, geom, clearance=DEFAULT_CLEARANCE, text_gap=None):
    if text_gap is None:
        text_gap = clearance
    flag_bodies = extract_flag_bodies(geom)
    geom = normalize_geom(geom)
    texts = collect_texts(dump, geom)
    bodies = {r: tuple(g['body']) for r, g in geom.items() if g.get('body')}
    comp_pid = {r: g['primitiveId'] for r, g in geom.items() if g.get('primitiveId')}
    flag_graphics = []
    for it in dump.get('items', []):
        if it.get('type') == 'NetFlag':
            fr = flag_graphic_rect(it, flag_bodies)
            if fr:
                flag_graphics.append((it.get('primitiveId'), str(it.get('net')), fr))
    segs = []
    flag_pts = {}
    label_parent = {}
    for it in dump.get('items', []):
        if it.get('type') == 'Wire' and it.get('line'):
            for a, b in zip(it['line'], it['line'][1:]):
                segs.append((a, b, it.get('net'), it.get('primitiveId')))
        elif it.get('type') == 'NetFlag':
            flag_pts[it.get('primitiveId')] = (it.get('x'), it.get('y'))
        elif it.get('type') == 'NetLabel':
            label_parent[it.get('primitiveId')] = it.get('parentId')

    # Pin coordinates per component, for the inherent pin-label / own-pin-wire exemption.
    pin_pts_by_comp = {}
    for ref, g in geom.items():
        cpid = g.get('primitiveId')
        if not cpid:
            continue
        pts = set()
        for p in g.get('pins', ()) or ():
            if isinstance(p, dict):
                pts.add((round(p['x'], 2), round(p['y'], 2)))
            elif isinstance(p, (list, tuple)) and len(p) == 2:
                pts.add((round(float(p[0]), 2), round(float(p[1]), 2)))
            elif isinstance(p, (list, tuple)) and len(p) >= 3:
                pts.add((round(p[1], 2), round(p[2], 2)))
        pin_pts_by_comp[str(cpid)] = pts

    wire_hits, body_hits, inherent, inherent_wire, text_hits = [], [], [], [], []
    flag_body_hits = []
    for t in texts:
        r = t['rect']
        for a, b, net, wid in segs:
            if seg_rect_gap(a, b, r) >= clearance:
                continue
            rec = {'kind': t['kind'], 'label': t['label'],
                   'net': net, 'seg': [a, b], 'text_rect': r,
                   'wire_id': wid, 'text_owner': t['owner'],
                   'gap': seg_rect_gap(a, b, r),
                   'overlap': seg_hits_rect(a, b, r, 0.0)}
            # A library symbol draws its pin number/name beside the pin at a fixed
            # ~4.8 px offset; a wire that must attach to that very pin cannot exceed it.
            # Exempt only that pin's own escape wire, never other wires.
            if t['kind'] in ('PIN_NAME', 'PIN_NUMBER') and '-' in str(t['owner']):
                cpid = str(t['owner']).split('-')[0]
                if (round(a[0], 2), round(a[1], 2)) in pin_pts_by_comp.get(cpid, ()) or \
                   (round(b[0], 2), round(b[1], 2)) in pin_pts_by_comp.get(cpid, ()):
                    inherent_wire.append(rec)
                    continue
            # A NetLabel must be anchored on its own wire to connect; its bbox starts at
            # that anchor, so the tangent contact with the parent wire is inherent.
            # Same-net wires can never short; exempt only same-net wires, never foreign nets.
            if t['kind'] == 'NETLABEL' and net == t['label']:
                if wid == label_parent.get(t['owner']) or net == t['label']:
                    inherent_wire.append(rec)
                    continue
            # Tightly pitched connector pins (<= 12 px pitch) cannot place two horizontal
            # 8 px-tall NetLabels on adjacent escape wires with 5 px clearance. Exempt a
            # NetLabel anchored at one pin escape of a component against a neighboring
            # pin escape of the SAME component, provided there is no actual overlap.
            if t['kind'] == 'NETLABEL' and not rec['overlap']:
                anchor = (t['rect'][0], t['rect'][1])
                for cpid, pts in pin_pts_by_comp.items():
                    near_owner = [p for p in pts if math.hypot(p[0]-anchor[0], p[1]-anchor[1]) <= 4]
                    near_wire = [p for p in pts
                                 if min(math.hypot(p[0]-a[0], p[1]-a[1]),
                                        math.hypot(p[0]-b[0], p[1]-b[1])) <= 4]
                    if near_owner and near_wire:
                        dmin = min(math.hypot(p[0]-q[0], p[1]-q[1])
                                   for p in near_owner for q in near_wire)
                        if 0 < dmin <= 12:
                            inherent_wire.append(rec)
                            break
                else:
                    pass
                if rec in inherent_wire:
                    continue
            # A Power/Ground symbol places its net name beside the very wire it attaches
            # to; that short same-net attach stub is inherent to the symbol. Exempt only
            # the stub whose endpoint touches the flag anchor, never foreign wires.
            if t['kind'] == 'NETFLAG' and net == t['label']:
                fp = flag_pts.get(t['owner'])
                if fp and fp[0] is not None and fp[1] is not None:
                    if min(math.hypot(p[0] - fp[0], p[1] - fp[1]) for p in (a, b)) <= 15:
                        inherent_wire.append(rec)
                        continue
            wire_hits.append(rec)
        for ref, br in bodies.items():
            if not rect_intersect(r, br, clearance):
                continue
            rec = {'kind': t['kind'], 'label': t['label'], 'body_ref': ref,
                   'text_rect': r, 'body_rect': br, 'text_owner': t['owner'],
                   'gap': rect_gap(r, br),
                   'overlap': rect_intersect(r, br, 0.0)}
            # Pin name/number attributes laid out by their own library symbol are inherent
            # to that symbol (their distance to the symbol outline is fixed by the library),
            # so exempt them from the self-body clearance check. They still must keep the
            # clearance from wires, foreign bodies and all other texts.
            if t['kind'] in ('PIN_NAME', 'PIN_NUMBER') and \
                    str(t['owner']).startswith(str(comp_pid[ref]) + '-'):
                inherent.append(rec)
            else:
                body_hits.append(rec)

    # Rule 13: *all* visible text boxes pairwise disjoint with `text_gap` breathing room
    # (including NetLabel / NetFlag), excluding pin name/number labels laid out by the
    # same library symbol.
    for i, a in enumerate(texts):
        for b in texts[i + 1:]:
            if not rect_intersect(a['rect'], b['rect'], text_gap):
                continue
            oa, ob = str(a['owner']), str(b['owner'])
            if '-e' in oa and ob.startswith(oa.split('-')[0] + '-'):
                continue
            if '-e' in ob and oa.startswith(ob.split('-')[0] + '-'):
                continue
            # A Power/Ground symbol attached to a pin sits beside that library
            # symbol's fixed pin number/name text; exempt only when the flag
            # anchor is within 20 px of the pin annotation (inherent pairing).
            flag_t, pin_t = (a, b) if a['kind'] == 'NETFLAG' else (b, a)
            if flag_t['kind'] == 'NETFLAG' and pin_t['kind'] in ('PIN_NUMBER', 'PIN_NAME'):
                fp = flag_pts.get(flag_t['owner'])
                if fp and fp[0] is not None and fp[1] is not None:
                    cx = (pin_t['rect'][0] + pin_t['rect'][2]) / 2
                    cy = (pin_t['rect'][1] + pin_t['rect'][3]) / 2
                    if math.hypot(fp[0] - cx, fp[1] - cy) <= 20:
                        continue
            text_hits.append({'a': (a['kind'], a['label'], a['rect']),
                              'b': (b['kind'], b['label'], b['rect']),
                              'gap': rect_gap(a['rect'], b['rect']),
                              'overlap': rect_intersect(a['rect'], b['rect'], 0.0)})

    # Rule 19: the NetFlag *glyph* (not just its name text) must keep `clearance`
    # from every component body, other flag glyph and every text box.
    for fid, fnet, fr in flag_graphics:
        for ref, br in bodies.items():
            if rect_intersect(fr, br, clearance):
                flag_body_hits.append({'kind': 'NETFLAG_GRAPHIC_BODY', 'label': fnet,
                                       'flag_id': fid, 'body_ref': ref,
                                       'flag_rect': fr, 'body_rect': br,
                                       'gap': rect_gap(fr, br),
                                       'overlap': rect_intersect(fr, br, 0.0)})
        for t in texts:
            if t['owner'] == fid:
                continue
            if rect_intersect(fr, t['rect'], clearance):
                flag_body_hits.append({'kind': 'NETFLAG_GRAPHIC_TEXT', 'label': fnet,
                                       'flag_id': fid, 'body_ref': t['kind'] + ':' + t['label'],
                                       'flag_rect': fr, 'body_rect': t['rect'],
                                       'gap': rect_gap(fr, t['rect']),
                                       'overlap': rect_intersect(fr, t['rect'], 0.0)})

    return {
        'summary': {
            'texts': len(texts), 'wires': len(segs), 'bodies': len(bodies),
            'clearance_px': clearance, 'text_gap_px': text_gap,
            'wire_text_violations': len(wire_hits),
            'body_text_violations': len(body_hits),
            'text_text_violations': len(text_hits),
            'flag_graphic_violations': len(flag_body_hits),
            'wire_text_overlaps': sum(1 for h in wire_hits if h['overlap']),
            'body_text_overlaps': sum(1 for h in body_hits if h['overlap']),
            'text_text_overlaps': sum(1 for h in text_hits if h['overlap']),
            'inherent_pin_text_in_own_body': len(inherent),
            'inherent_pin_text_vs_own_pin_wire': len(inherent_wire),
            'by_kind_wire': dict(collections.Counter(h['kind'] for h in wire_hits)),
            'by_kind_body': dict(collections.Counter(h['kind'] for h in body_hits)),
        },
        'wire_hits': wire_hits,
        'body_hits': body_hits,
        'text_hits': text_hits,
        'flag_graphic_hits': flag_body_hits,
        'inherent': inherent,
        'inherent_wire': inherent_wire,
        'fixed_text_boxes': fixed_text_boxes(texts),
    }


def main():
    ap = argparse.ArgumentParser(description="Rules 12 & 13 silkscreen/label clearance audit")
    ap.add_argument('text_dump', help="output of scripts/dump_text.js")
    ap.add_argument('geom', help="normalized geometry JSON")
    ap.add_argument('-o', '--out', default=None, help="write full report JSON")
    ap.add_argument('--text-boxes-out', default=None,
                    help="write fixed text boxes for plan.json['text_boxes']")
    ap.add_argument('--clearance', type=float, default=DEFAULT_CLEARANCE,
                    help="minimum gap (px) between text and wires / symbol bodies (default 5)")
    ap.add_argument('--text-gap', type=float, default=None,
                    help="minimum gap (px) between two text boxes (default = clearance)")
    a = ap.parse_args()
    dump = json.load(open(a.text_dump, encoding='utf-8'))
    if isinstance(dump, dict) and isinstance(dump.get('value'), dict):
        dump = dump['value']   # accept raw CLI output {ok, value, logs, durationMs}
    geom = json.load(open(a.geom, encoding='utf-8'))
    rep = audit(dump, geom, a.clearance, a.text_gap)
    s = rep['summary']
    print("texts=%d wires=%d bodies=%d clearance=%.1f text_gap=%.1f"
          % (s['texts'], s['wires'], s['bodies'], s['clearance_px'], s['text_gap_px']))
    print("VIOLATIONS: wire-text=%d body-text=%d text-text=%d flag-graphic=%d (inherent pin body=%d, pin wire=%d)"
          % (s['wire_text_violations'], s['body_text_violations'],
             s['text_text_violations'], s['flag_graphic_violations'],
             s['inherent_pin_text_in_own_body'],
             s['inherent_pin_text_vs_own_pin_wire']))
    print("  real overlaps: wire-text=%d body-text=%d text-text=%d"
          % (s['wire_text_overlaps'], s['body_text_overlaps'], s['text_text_overlaps']))
    print("  by kind (wire):", s['by_kind_wire'])
    print("  by kind (body):", s['by_kind_body'])
    for h in rep['wire_hits'][:10]:
        print("  WIRE", h['kind'], h['label'], h['net'], h['seg'], "gap=%.2f" % h['gap'])
    for h in rep['body_hits'][:10]:
        print("  BODY", h['kind'], h['label'], "covered by", h['body_ref'], "gap=%.2f" % h['gap'])
    for h in rep['text_hits'][:10]:
        print("  TEXT", h['a'][:2], "vs", h['b'][:2], "gap=%.2f" % h['gap'])
    for h in rep['flag_graphic_hits'][:10]:
        print("  FLAG-GRAPHIC", h['kind'], h['label'], "vs", h['body_ref'], "gap=%.2f" % h['gap'])
    if a.out:
        json.dump(rep, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if a.text_boxes_out:
        json.dump(rep['fixed_text_boxes'],
                  open(a.text_boxes_out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
