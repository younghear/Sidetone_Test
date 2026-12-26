# -*- coding: utf-8 -*-
"""Rules 12 & 13 audit: silkscreen / designator / value / net label / net flag / comment text
must not be occluded by wires or component bodies (rule 12), and must not overlap each
other (rule 13).

Usage:
    python scripts/audit_text.py text_dump.json geom.json [-o report.json]
                                     [--text-boxes-out text_boxes.json]

text_dump.json  : output of scripts/dump_text.js (attrs, texts, items)
geom.json       : normalized geometry {REF: {anchor, body, pins}, ...}
                  (see board_model.py)
"""
import argparse
import collections
import json

FIXED_KINDS = ('DESIGNATOR', 'VALUE', 'PIN_NAME', 'PIN_NUMBER', 'COMMENT')


def rect_of(bb):
    return (bb['minX'], bb['minY'], bb['maxX'], bb['maxY'])


def rect_intersect(a, b, margin=0.0):
    return (a[0] < b[2] + margin and b[0] < a[2] + margin and
            a[1] < b[3] + margin and b[1] < a[3] + margin)


def seg_hits_rect(a, b, r):
    """True if an axis-aligned segment crosses the *interior* of rect r."""
    (x1, y1), (x2, y2) = a, b
    rx1, ry1, rx2, ry2 = r
    if x1 == x2:
        if not (rx1 < x1 < rx2):
            return False
        return min(y1, y2) < ry2 and max(y1, y2) > ry1
    if y1 == y2:
        if not (ry1 < y1 < ry2):
            return False
        return min(x1, x2) < rx2 and max(x1, x2) > rx1
    return True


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
    return texts


def fixed_text_boxes(texts):
    """Boxes of fixed (non-wiring-generated) text for plan.json['text_boxes']."""
    return [{'kind': t['kind'], 'label': t['label'],
             'rect': [round(v, 2) for v in t['rect']]}
            for t in texts if t['kind'] in FIXED_KINDS]


def audit(dump, geom):
    texts = collect_texts(dump, geom)
    bodies = {r: tuple(g['body']) for r, g in geom.items() if g.get('body')}
    pid2ref = {g['primitiveId']: r for r, g in geom.items() if g.get('primitiveId')}
    comp_pid = {r: g['primitiveId'] for r, g in geom.items() if g.get('primitiveId')}
    segs = []
    for it in dump.get('items', []):
        if it.get('type') == 'Wire' and it.get('line'):
            for a, b in zip(it['line'], it['line'][1:]):
                segs.append((a, b, it.get('net'), it.get('primitiveId')))

    wire_hits, body_hits, inherent, text_hits = [], [], [], []
    for t in texts:
        r = t['rect']
        for a, b, net, wid in segs:
            if seg_hits_rect(a, b, r):
                wire_hits.append({'kind': t['kind'], 'label': t['label'],
                                  'net': net, 'seg': [a, b], 'text_rect': r,
                                  'wire_id': wid, 'text_owner': t['owner']})
        for ref, br in bodies.items():
            if not rect_intersect(r, br):
                continue
            rec = {'kind': t['kind'], 'label': t['label'], 'body_ref': ref,
                   'text_rect': r, 'body_rect': br, 'text_owner': t['owner']}
            # Pin name/number attributes drawn inside their own library symbol are inherent
            if t['kind'] in ('PIN_NAME', 'PIN_NUMBER') and \
                    str(t['owner']).startswith(str(comp_pid[ref]) + '-'):
                inherent.append(rec)
            else:
                body_hits.append(rec)

    # Rule 13: *all* visible text boxes pairwise disjoint (including NetLabel / NetFlag),
    # excluding pin name/number labels laid out inside the same library symbol.
    GAP = 1.5
    for i, a in enumerate(texts):
        for b in texts[i + 1:]:
            if not rect_intersect(a['rect'], b['rect'], GAP):
                continue
            oa, ob = str(a['owner']), str(b['owner'])
            if '-e' in oa and ob.startswith(oa.split('-')[0] + '-'):
                continue
            if '-e' in ob and oa.startswith(ob.split('-')[0] + '-'):
                continue
            text_hits.append({'a': (a['kind'], a['label'], a['rect']),
                              'b': (b['kind'], b['label'], b['rect'])})

    return {
        'summary': {
            'texts': len(texts), 'wires': len(segs), 'bodies': len(bodies),
            'wire_text_violations': len(wire_hits),
            'body_text_violations': len(body_hits),
            'text_text_violations': len(text_hits),
            'inherent_pin_text_in_own_body': len(inherent),
            'by_kind_wire': dict(collections.Counter(h['kind'] for h in wire_hits)),
            'by_kind_body': dict(collections.Counter(h['kind'] for h in body_hits)),
        },
        'wire_hits': wire_hits,
        'body_hits': body_hits,
        'text_hits': text_hits,
        'inherent': inherent,
        'fixed_text_boxes': fixed_text_boxes(texts),
    }


def main():
    ap = argparse.ArgumentParser(description="Rule-12 silkscreen/label occlusion audit")
    ap.add_argument('text_dump', help="output of scripts/dump_text.js")
    ap.add_argument('geom', help="normalized geometry JSON")
    ap.add_argument('-o', '--out', default=None, help="write full report JSON")
    ap.add_argument('--text-boxes-out', default=None,
                    help="write fixed text boxes for plan.json['text_boxes']")
    a = ap.parse_args()
    dump = json.load(open(a.text_dump, encoding='utf-8'))
    if isinstance(dump, dict) and isinstance(dump.get('value'), dict):
        dump = dump['value']   # accept raw CLI output {ok, value, logs, durationMs}
    geom = json.load(open(a.geom, encoding='utf-8'))
    rep = audit(dump, geom)
    s = rep['summary']
    print("texts=%d wires=%d bodies=%d" % (s['texts'], s['wires'], s['bodies']))
    print("VIOLATIONS: wire-text=%d body-text=%d text-text=%d (inherent pin text=%d)"
          % (s['wire_text_violations'], s['body_text_violations'],
             s['text_text_violations'], s['inherent_pin_text_in_own_body']))
    print("  by kind (wire):", s['by_kind_wire'])
    print("  by kind (body):", s['by_kind_body'])
    for h in rep['wire_hits'][:10]:
        print("  WIRE", h['kind'], h['label'], "crosses", h['net'], h['seg'])
    for h in rep['body_hits'][:10]:
        print("  BODY", h['kind'], h['label'], "covered by", h['body_ref'])
    for h in rep['text_hits'][:10]:
        print("  TEXT", h['a'][:2], "vs", h['b'][:2])
    if a.out:
        json.dump(rep, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if a.text_boxes_out:
        json.dump(rep['fixed_text_boxes'],
                  open(a.text_boxes_out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
