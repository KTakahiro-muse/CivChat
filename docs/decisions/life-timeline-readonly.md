# `run.py life` is a read-only view

対応 PR: #2（年表表示の拡張は #47）
- `python run.py life --run RUN --actor ID [--limit N]` prints one actor's profile, stated aspiration (profile text, current life goal, values, needs, top preferences), activity hours and a chronological event list.
- It reads the checkpoint and `events.sqlite` only (opened `mode=ro`). It never commits, so simulation output is unchanged.
- Events come from the journal, not `w['events']`, because the latter is compacted each year.
- Goal choices are listed only when the goal changes. The timeline keeps the newest `--limit` rows.
- Purpose: show occupation next to aspirations and goals so cases where the job only supplies income are visible.
