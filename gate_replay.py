"""Gate replay driver (Q3): re-apply a recorded gate decision sequence.

Forks a gated run's starting checkpoint into a fresh branch and drives
it with gate_session, consuming the source run's gate_decisions.jsonl
(gate_log) in order. Every entry is context-checked against the world
the replay actually reaches (pending request ids, current request,
period) before its payload is applied; any mismatch aborts the replay
instead of silently diverging. At the end the replayed branch is
compared with the source run (world digest and event stream, via
run_compare), which is what makes G1 / G3 checks under gated conditions
possible at all.

``equal`` in the result is a *complete* replay verdict: it requires the
comparison to match (world, events with coverage, and physics -- see
run_compare) AND every recorded decision to have been consumed
(``complete``). A replay that reaches its target period with decisions
left over is a partial replay: it is reported, with
``decisions_unconsumed`` counting the remainder, but it does not pass
as equal (review包1 #28).

Scope: the session / batch flow (creation gates via batch-propose and
batch-answer, annual review via review). Decisions recorded from the
single-request play flow ('answer' / 'implement' entries) are logged for
completeness, but this driver raises on them rather than guessing.
Branch settings are taken from the start checkpoint, so a run whose
settings were changed mid-run by a separate invocation (e.g. toggling
--annual-review at a year boundary) is outside what the log records.
"""

import json
import shutil
from pathlib import Path

import gate_log
import gate_session
import innovation_selection as selection
import run
import run_compare


def start_checkpoint(source):
    """The checkpoint the run actually started advancing from.

    A run directory can hold several checkpoints at its start period
    (the fork copy, the settings commit, ...). Name order says nothing
    about which one the run began from, so walk the journal ancestry
    from LATEST and take the last checkpoint in the chain that still
    has the chain's minimum period -- the state preparation finished
    at. Without a journal, fall back to the earliest checkpoint dir.
    """
    source = Path(source)
    present = {p.name for p in source.iterdir()
               if p.is_dir() and p.name.startswith('season-')}
    if not present:
        raise ValueError(f'no checkpoints in {source}')
    marker = (source / 'LATEST').read_text().strip()
    chain = []
    db_path = source / 'events.sqlite'
    if db_path.exists():
        import sqlite3
        with sqlite3.connect(db_path) as db:
            seen = set()
            current = marker
            while current and current not in seen:
                seen.add(current)
                chain.append(current)
                row = db.execute(
                    'SELECT parent FROM segments WHERE checkpoint=?',
                    (current,)).fetchone()
                current = row[0] if row else None
    chain = [name for name in chain if name in present]
    if not chain:
        return min(present,
                   key=lambda n: (int(n.split('-')[1]), n))

    def period(name):
        return int(name.split('-')[1])

    minimum = min(period(name) for name in chain)
    for name in chain:  # chain is LATEST-first
        if period(name) == minimum:
            return name
    return chain[-1]


def fork_from_start(source, dest):
    """Fork dest from source's start checkpoint (see start_checkpoint).

    run.fork copies the LATEST checkpoint, which for a finished run is
    the end state -- useless for replay. This mirrors run.fork's steps
    with the start checkpoint instead. The journal is cloned whole
    (copy-on-write); segments past the start checkpoint are not
    ancestors of it, so they stay invisible, exactly as event_journal
    documents for orphan segments.
    """
    source, dest = Path(source), Path(dest)
    if dest.exists():
        raise ValueError(f'--out must be a new directory: {dest}')
    marker = start_checkpoint(source)
    dest.mkdir(parents=True)
    shutil.copytree(source / marker, dest / marker,
                    copy_function=run.clone_file)
    (dest / 'LATEST').write_text(marker)
    if (source / 'events.sqlite').exists():
        run.clone_file(source / 'events.sqlite', dest / 'events.sqlite')
        import event_archive
        event_archive.fork(source, dest)
    import chunk_storage
    if (source / 'origins').is_dir():
        shutil.copytree(source / 'origins', dest / 'origins',
                        copy_function=chunk_storage.link_immutable)
    chunk_storage.fork_chunks(source, dest, marker)
    shutil.copytree(run.rules_dir(source), dest / 'evolution_rules',
                    ignore=shutil.ignore_patterns('__pycache__'),
                    copy_function=run.clone_file)
    return marker


def _pending_ids(w):
    return sorted(q['id'] for q in w['requests']
                  if q['status'] in ('pending', 'ready_semantic')
                  and selection.active(q))


def _answer_context(w):
    pending = sorted(q['id'] for q in w['requests']
                     if q['status'] in ('pending', 'ready_semantic'))
    return {'requests': pending, 'current': w['request']['subject']['id']}


def replay_run(source, dest, target=None):
    source, dest = Path(source), Path(dest)
    entries = gate_log.load(source)
    decisions = [e for e in entries if e['gate'] != 'plan']
    plans = [e['payload'] for e in entries if e['gate'] == 'plan']
    if target is None:
        if not plans:
            raise ValueError('gate log has no plan entry; pass a target')
        target = plans[-1]['target']
    fork_from_start(source, dest)
    w, _ = run.load(dest)
    start = w['period']
    if plans:
        plan = dict(plans[-1])
    else:
        plan = {'segments': [{'end': target, 'phase': 'keep'}]}
    plan['start'] = start
    plan['target'] = target
    (dest / 'plan.json').write_text(
        json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
    cursor = gate_log.Cursor(decisions)
    session = gate_session.Session(dest)
    consumed = 0
    for _ in range(10000):
        result = session.execute({'command': 'resume'})
        gate = result['gate']
        period = result['period']
        if gate is None:
            if period >= target:
                break
            raise ValueError(
                f'replay stopped at period {period} with no gate, '
                f'before target {target}')
        if gate == 'creation':
            w = session.w
            nxt = cursor.peek()
            if nxt is not None and nxt['gate'] == 'batch_propose':
                entry = cursor.take('batch_propose', period,
                                    {'requests': _pending_ids(w)})
                session.execute({'command': 'batch-propose',
                                 'data': entry['payload']})
                consumed += 1
                w = session.w
            entry = cursor.take('batch_answer', period,
                                _answer_context(session.w))
            session.execute({'command': 'batch-answer',
                             'data': entry['payload']})
            consumed += 1
        elif gate == 'annual_review':
            entry = cursor.take('review', period, {})
            if entry['payload'].get('period') != period:
                raise ValueError(
                    f"review entry seq {entry['seq']} is for period "
                    f"{entry['payload'].get('period')}, run is at {period}")
            session.execute({'command': 'review', 'data': entry['payload']})
            consumed += 1
        else:
            raise ValueError(
                f'replay driver does not drive the {gate} gate; '
                'recorded decisions exist but session replay covers the '
                'batch flow and annual review only')
    else:
        raise ValueError('replay exceeded its iteration bound')
    report = run_compare.compare(source, dest)
    complete = cursor.exhausted()
    return {'source': str(source), 'dest': str(dest), 'start': start,
            'period': session.w['period'], 'target': target,
            'decisions_consumed': consumed,
            'decisions_recorded': len(decisions),
            'decisions_unconsumed': len(decisions) - consumed,
            'complete': complete,
            'world': report['world'], 'events': report['events'],
            'physics': report.get('physics'),
            'equal': bool(report['equal'] and complete)}
