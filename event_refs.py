"""The index is a derived, read-only reconstruction artifact.

Groupings are the analyst's reconstruction, distinct from what contemporary
actors recognized. Nothing here writes to the world or the journal.
"""

import argparse
import json
from pathlib import Path


REF_FIELDS = {
    'actor': 'actor', 'peer': 'actor', 'payer': 'actor', 'payee': 'actor',
    'institution': 'institution', 'object': 'object',
    'phenomenon': 'phenomenon', 'method': 'method',
}


def extract(event) -> dict:
    refs = {}
    for field, reftype in REF_FIELDS.items():
        value = event.get(field)
        if isinstance(value, str) and value:
            refs.setdefault(reftype, set()).add(value)
    return dict(event=event['id'], period=event['period'], kind=event['kind'],
                refs={key: sorted(ids) for key, ids in refs.items()})


def build_index(events) -> dict:
    records = {}
    refs = {}
    for event in sorted(events, key=lambda e: e['id']):
        record = extract(event)
        records[str(event['id'])] = record
        for reftype, ids in record['refs'].items():
            by_id = refs.setdefault(reftype, {})
            for refid in ids:
                by_id.setdefault(refid, []).append(event['id'])
    return dict(events=records, refs=refs)


def episode(index, reftype, refid) -> dict:
    ids = index['refs'].get(reftype, {}).get(refid, [])
    records = [index['events'][str(event_id)] for event_id in ids]
    records.sort(key=lambda e: (e['period'], e['event']))
    return dict(ref=dict(type=reftype, id=refid), reconstruction=True, events=records)


def build_index_file(events, out_path) -> dict:
    index = build_index(events)
    Path(out_path).write_text(json.dumps(index, sort_keys=True, ensure_ascii=False),
                              encoding='utf-8')
    return dict(events=len(index['events']),
                refs={key: len(ids) for key, ids in index['refs'].items()})


def save_index(root, out_path=None) -> dict:
    import event_journal

    events = event_journal.query(root, limit=10**9)['events']
    return build_index_file(events, out_path or Path(root) / 'event_refs.json')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    build = commands.add_parser('build')
    build.add_argument('run_root')
    build.add_argument('out_path', nargs='?')
    show = commands.add_parser('episode')
    show.add_argument('index_json_path', type=Path)
    show.add_argument('reftype')
    show.add_argument('refid')
    args = parser.parse_args()
    if args.command == 'build':
        result = save_index(args.run_root, args.out_path)
    else:
        index = json.loads(args.index_json_path.read_text(encoding='utf-8'))
        result = episode(index, args.reftype, args.refid)
    print(json.dumps(result, sort_keys=True, ensure_ascii=False))


if __name__ == '__main__':
    main()
