# One name per life

対応 PR: #13
Decision: when `names.ensure_actor` replaces a placeholder name (`region・occupation・Nxxxx`), it also rewrites `name` in that actor's existing `emotion_records` rows that still carry the placeholder.

- Cause: the adult-entry asset payment emits an affect row before civil-life naming runs, so the row snapshots the placeholder. In the 10-year emergent save, 4 of 979 actors (N0390, N0476, N0491, N0619) had this split; all other actors were consistent.
- The diagnosis example N0384 is consistent in that save and event log (ヴァルナ・ロルン); the mismatch is real but rarer than reported (4 actors, one row each).
- Only the stored display name changes. No RNG draws, event ids or outcomes change; existing worlds are not rewritten except for rows touched at the moment of renaming.
- Already-saved worlds keep their 4 stale rows (not migrated, YAGNI).
- Open follow-up from unique-person-names: `--legacy` (`legacy_names`) is still not wired in `run.py`; not part of this fix.
