# Lossless event history, integer keys and immutable blocks

The event journal is primarily an observer archive, not a source of replayed
actor memories. Do not drop or aggregate original event payloads; their order,
identity and provenance are valuable independently of future simulation state.

## Commands (idle run only)

```sh
python run.py optimize-events --run RUN
python run.py archive-events --run RUN --keep-segments 2
python run.py verify-events --run RUN --digest
python run.py export-events --run RUN --out standalone.sqlite
```

- New journals use integer dictionary keys and a clustered composite primary
  key (`WITHOUT ROWID`). Legacy runs continue to work unchanged until an
  explicit schema migration. Migration verifies the original payload bytes,
  metadata, all segments (including orphans) and derived subject index before
  replacing the DB. It requires temporary disk space.
- New compact hot rows default to raw JSON to avoid initializing a compressor
  per event. Set `CIVCHAT_HOT_EVENT_CODEC=compressed` for per-row compression
  if hot disk space matters more than write throughput. Legacy journals retain
  their previous codec.
- `archive-events` is an explicit offline task, not part of seasonal advances.
  It moves complete, committed, nonempty segments except the most recent two by
  default. It does not discard any event and does not renumber anything.
  Every block is verified before the same SQLite transaction publishes its
  metadata and removes the hot rows. Unindexable legacy segments are retained
  hot; an interrupted operation can leave unreferenced immutable files.
- `events.sqlite` contains lineage, indexes, the hot rows and block references.
  `event_blocks/*.gz` contains the original cold event JSON with metadata.
  The SQL view `events` shows **hot rows only**. Use `run.py events` and
  `run.py life` for full history, or `export-events` to create a standalone
  SQLite file suitable for ordinary SQL clients. Older programs that query
  the journal directly must use the export for complete history.
- Forks hard-link immutable blocks (copy when linking is unsupported) and
  independently copy the mutable SQLite DB. Packages include all referenced
  event blocks. Do not remove referenced files or edit them in place.
- `verify-events` performs a full range/checksum audit, separate from the
  cheap checkpoint load (which validates lineage and existence of block files).
  It is not a guarantee that an arbitrary external program did not tamper with
  both a manifest and all of its contents.

The archive keeps exact logical event JSON, event IDs, kind, period, ancestry,
and original SQLite TEXT/BLOB distinction. Reconstituted compressed BLOB byte
representations may differ across zlib versions; their decoded bytes match.
Block files are content-addressed by SHA-256 of their uncompressed representation.
They are independently seekable in groups of up to 4096 events. Cold queries
may be slower than hot queries, especially for a single person spanning many
blocks; this is the trade-off for reducing branch-copy I/O. No schema-2 rule,
actor state, random draw, or simulation output format is changed.
