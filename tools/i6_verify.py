#!/usr/bin/env python3
"""I6 real-scale verification helpers (U19-i, implementation plan 1.8).

Run on GitHub Actions against the restored run100 period-400 checkpoint
(the seg100 s4 continuation bundle, whose trajectory is identical to
run100_sfoff). Three modes:

  read    --run-dir DIR --out JSON
      play.read the checkpoint under the caller's runtime flags
      (CIVCHAT_EMOTION_LAZY / CIVCHAT_PHENOMENA_COLD select the restore
      path) and record: the materialized world logical digest
      (condition 2), the emotion-records logical digest, and SHA-256
      hashes of serialized observation outputs (condition 4:
      emotions.history / emotions.summary, phenomena.summary /
      phenomena.context, life_timeline.timeline,
      affective_culture.recall).
  final   --run-dir DIR --out JSON
      play.read an advanced fork (default flags) and record the
      materialized world logical digest and period, for the on/off
      resume-continuation comparison.
  compare --a JSON --b JSON
      Compare two `read` outputs: digests and every condition-4 hash
      must be identical. Exit 1 on any mismatch.

The script never writes to the run directory it reads.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import emotion_storage
import phenomena as ph
import play
import storage_profile
from fast_storage import dumps


def materialized(w):
    records = w['emotion_records']
    if isinstance(records, emotion_storage.EmotionStore):
        records = records.materialize_all()
    out = {**w, 'emotion_records': records}
    s = ph.state(out)
    items = s['items']
    if isinstance(items, ph.ColdItems):
        items = items.materialize()
    return {**out, 'phenomena': {**s, 'items': items}}, records


def h(obj):
    return hashlib.sha256(dumps(obj)).hexdigest()


def read_mode(args):
    import affective_culture
    import emotions
    import engine as engine_api
    import life_timeline

    root = Path(args.run_dir)
    w, _p = play.read(root)
    mw, records = materialized(w)
    result = {
        'checkpoint': (root / 'LATEST').read_text().strip(),
        'period': w['period'],
        'lazy_flag': emotion_storage.lazy_enabled(),
        'cold_flag': ph.cold_enabled(),
        'world_digest': storage_profile.logical_digest(mw),
        'emotion_digest': storage_profile.logical_digest(records),
        'emotion_actors': len(records),
        'emotion_rows': sum(len(r) for r in records.values()),
        'phenomena_items': len(mw['phenomena']['items']),
    }
    cond4 = {}
    actors = sorted(records.keys())
    sample = actors[:6]
    if '01' in records and '01' not in sample:
        sample.append('01')
    for actor in sample:
        for limit in (5, 20):
            cond4[f'history:{actor}:{limit}'] = h(
                emotions.history(w, actor, limit))
        cond4[f'history:{actor}:20:p-8'] = h(
            emotions.history(w, actor, 20, period=w['period'] - 8))
    cond4['summary:span1'] = h(emotions.summary(w, w['period'], engine_api, span=1))
    cond4['summary:span4'] = h(emotions.summary(w, w['period'], engine_api, span=4))
    cond4['phenomena:summary'] = h(ph.summary(w))
    persons = [k for k, a in sorted(w['actors'].items())
               if a.get('type') == 'person'][:3]
    for actor in persons:
        cond4[f'phenomena:context:{actor}'] = h(ph.context(w, actor, 12))
        cond4[f'life:timeline:{actor}'] = h(
            life_timeline.timeline(w, actor, w.get('events', [])))
    memory = w.get('affective_culture', {}).get('memory', {})
    for actor in sample[:3]:
        if actor in memory:
            cond4[f'recall:{actor}'] = h(
                affective_culture.recall(w, actor, engine_api, 'i6-verify'))
    result['cond4'] = cond4
    Path(args.out).write_text(json.dumps(result, indent=1, sort_keys=True))
    print(json.dumps({k: result[k] for k in
                      ('period', 'world_digest', 'emotion_digest',
                       'emotion_actors', 'emotion_rows', 'phenomena_items')},
                     indent=1))
    print('cond4 queries:', len(cond4))


def final_mode(args):
    root = Path(args.run_dir)
    w, _p = play.read(root)
    mw, records = materialized(w)
    result = {
        'checkpoint': (root / 'LATEST').read_text().strip(),
        'period': w['period'],
        'world_digest': storage_profile.logical_digest(mw),
        'emotion_digest': storage_profile.logical_digest(records),
        'phenomena_items': len(mw['phenomena']['items']),
    }
    Path(args.out).write_text(json.dumps(result, indent=1, sort_keys=True))
    print(json.dumps(result, indent=1))


def compare_mode(args):
    a = json.loads(Path(args.a).read_text())
    b = json.loads(Path(args.b).read_text())
    bad = []
    for key in ('world_digest', 'emotion_digest', 'emotion_actors',
                'emotion_rows', 'phenomena_items', 'period'):
        if a[key] != b[key]:
            bad.append(f'{key}: {a[key]} != {b[key]}')
    keys = sorted(set(a['cond4']) | set(b['cond4']))
    for key in keys:
        if a['cond4'].get(key) != b['cond4'].get(key):
            bad.append(f'cond4 {key}')
    if bad:
        print('MISMATCH')
        for line in bad:
            print(' -', line)
        sys.exit(1)
    print(f'MATCH (world {a["world_digest"][:12]}…, '
          f'{len(keys)} condition-4 queries identical)')


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='mode', required=True)
    for name in ('read', 'final'):
        p = sub.add_parser(name)
        p.add_argument('--run-dir', required=True)
        p.add_argument('--out', required=True)
    p = sub.add_parser('compare')
    p.add_argument('--a', required=True)
    p.add_argument('--b', required=True)
    args = ap.parse_args()
    {'read': read_mode, 'final': final_mode,
     'compare': compare_mode}[args.mode](args)


if __name__ == '__main__':
    main()
