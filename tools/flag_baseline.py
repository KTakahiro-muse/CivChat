"""Flag-on digest baselines for run.py advance feature flags.

Why this exists (Opus consultation, 2026-12-17): the standing gate only
proves that trajectories are unchanged while every feature flag is OFF.
Any future rewiring of engine.py period hooks (e.g. the static wiring
table planned after P10) can change flag-ON trajectories without the
gate noticing. This script runs a fixed one-year world for each opt-in
feature flag on its own and for all of them combined, and records the
world digest (run_compare.digest of the loaded world) and the event
stream digest (run_compare.digest of run_compare.event_stream), which
are the same canonical forms the replay comparison uses.

Usage:
    python tools/flag_baseline.py record   # (re)write the golden file
    python tools/flag_baseline.py check    # compare against the golden

The golden file is tools/flag_baseline_golden.json. A digest change is
not automatically wrong, but it must be explainable from the change
that caused it; an unexplained change means a flag combination started
interfering with another feature's trajectory.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
GOLDEN = BASE / 'tools' / 'flag_baseline_golden.json'

EXP = ['--experimental']

# name -> extra argv for `advance` (base argv is added by the runner).
# Only feature-activation flags are listed; run-control flags (--years,
# --phase, --out, ...) are not features. New-world defaults that a year0
# branch always carries (stable-event-identity, artifact-dependencies,
# universal-travel, interaction-metrics) are part of every config,
# including "base". --timing is a creation-time alternative and stays at
# its default except in its own config.
CONFIGS = [
    ('base', []),
    ('sf_off', ['--sf-off'] + EXP),
    ('learning', ['--learning'] + EXP),
    ('history_records', ['--history-records'] + EXP),
    ('precedent', ['--history-records', '--precedent'] + EXP),
    ('econ_records', ['--econ-records'] + EXP),
    ('econ_base', ['--econ-records', '--econ-base'] + EXP),
    ('affect_contagion', ['--affect-contagion', '0.3'] + EXP),
    ('political_history', ['--political-history']),
    ('diplomatic_negotiation', ['--diplomatic-negotiation']),
    ('demographic_cohorts', ['--demographic-cohorts'] + EXP),
    ('cohort_migration', ['--demographic-cohorts', '--cohort-migration'] + EXP),
    ('material_economy', ['--demographic-cohorts', '--material-economy'] + EXP),
    ('conditional_history', ['--conditional-history'] + EXP),
    ('causal_opportunities', ['--causal-opportunities'] + EXP),
    ('opaque_dynamics', ['--opaque-dynamics'] + EXP),
    ('functional_culture', ['--functional-culture']),
    ('relational_emergence', ['--relational-emergence']),
    ('structural_evolution', ['--structural-evolution']),
    ('affective_culture', ['--affective-culture']),
    ('ordinary_credit_term', ['--ordinary-credit-term', '12'] + EXP),
    ('observation', ['--observe-count', '100', '--observe-log', 'observed']),
    ('mortality_law', ['--mortality-law', 'ordinary'] + EXP),
    ('innovation_randomness', ['--innovation-randomness', '50']),
    ('annual_review_on', ['--annual-review', 'on']),
    ('timing_immediate', ['--timing', 'immediate']),
    ('all_on', ['--sf-off', '--learning', '--history-records', '--precedent',
                '--econ-records', '--econ-base',
                '--affect-contagion', '0.3', '--political-history',
                '--diplomatic-negotiation', '--demographic-cohorts',
                '--cohort-migration', '--material-economy',
                '--conditional-history', '--causal-opportunities',
                '--opaque-dynamics', '--functional-culture',
                '--relational-emergence', '--structural-evolution',
                '--affective-culture', '--ordinary-credit-term', '12',
                '--observe-count', '100', '--observe-log', 'observed',
                '--mortality-law', 'ordinary', '--innovation-randomness', '50',
                '--annual-review', 'on'] + EXP),
]

DIGEST_CODE = r'''
import json, sys
sys.path.insert(0, {base!r})
from pathlib import Path
import run, run_compare
root = Path(sys.argv[1])
w, _p = run.load(root)
stream = run_compare.event_stream(root)
print(json.dumps(dict(period=w['period'],
                      world=run_compare.digest(w),
                      events=run_compare.digest(stream),
                      event_count=len(stream))))
'''


def run_config(name, extra, workdir):
    out = Path(workdir) / name
    argv = [sys.executable, 'run.py', 'advance', '--start', 'year0',
            '--out', str(out), '--years', '1', '--warmup', '0'] + extra
    started = time.monotonic()
    proc = subprocess.run(argv, cwd=BASE, capture_output=True, text=True,
                          timeout=900)
    seconds = round(time.monotonic() - started, 1)
    if proc.returncode != 0:
        return dict(name=name, argv=extra, error=proc.returncode,
                    stderr=proc.stderr.strip().splitlines()[-1:]
                    if proc.stderr.strip() else [], seconds=seconds)
    stop = None
    for line in proc.stdout.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get('event') == 'stop':
            stop = row
    digest_proc = subprocess.run(
        [sys.executable, '-c', DIGEST_CODE.format(base=str(BASE)), str(out)],
        cwd=BASE, capture_output=True, text=True, timeout=300)
    if digest_proc.returncode != 0:
        return dict(name=name, argv=extra, error='digest',
                    stderr=digest_proc.stderr.strip().splitlines()[-3:],
                    seconds=seconds)
    dig = json.loads(digest_proc.stdout.strip().splitlines()[-1])
    return dict(name=name, argv=extra, period=dig['period'],
                gate=stop.get('gate') if stop else None,
                world_digest=dig['world'], events_digest=dig['events'],
                event_count=dig['event_count'], seconds=seconds)


def compute_all():
    results = []
    # The workdir must live on the repo filesystem, not /tmp (a small
    # tmpfs): one run output is tens of MB. Each config's output is
    # deleted right after its digest is taken.
    with tempfile.TemporaryDirectory(prefix='.flag_baseline_', dir=BASE) as workdir:
        for name, extra in CONFIGS:
            row = run_config(name, extra, workdir)
            results.append(row)
            shutil.rmtree(Path(workdir) / name, ignore_errors=True)
            state = row.get('world_digest', 'ERROR')[:12]
            print(f"{name}: period={row.get('period')} events={row.get('event_count')} "
                  f"world={state} ({row.get('seconds')}s)", flush=True)
    return results


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'check'
    results = compute_all()
    if mode == 'record':
        GOLDEN.write_text(json.dumps(results, ensure_ascii=False, indent=1),
                          encoding='utf-8')
        print(f'recorded {len(results)} configs to {GOLDEN}')
        return 0
    golden = {row['name']: row for row in json.loads(GOLDEN.read_text(encoding='utf-8'))}
    fields = ('period', 'gate', 'world_digest', 'events_digest', 'event_count')
    diffs = []
    for row in results:
        old = golden.get(row['name'])
        if old is None:
            diffs.append((row['name'], 'missing from golden'))
            continue
        for field in fields:
            if row.get(field) != old.get(field):
                diffs.append((row['name'], field, old.get(field), row.get(field)))
    if diffs:
        print('BASELINE DIFFS:')
        for diff in diffs:
            print(' ', diff)
        return 1
    print(f'baseline OK: {len(results)} configs match the golden')
    return 0


if __name__ == '__main__':
    sys.exit(main())
