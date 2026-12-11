# PrefetchGate design

The offline runner supports model-head comparison from sealed telemetry and can exercise the corresponding priority orders against a host image. Verified outcomes are the return bytes at each delivery position, the first demand result, and the budget committed in DMA evidence.

| Package | Business data | Commands |
|---|---|---|
| `catalog` | Frozen profiles, rule head names, and serving requests | `open`, `schedule`, `seal` |
| `samples` | Calibration rows and replayable shard receipts | `ingest`, `sample`, `shard-overlap` |
| `pairfit` | Whole-profile weighted agreement with separate support and tie counts | `fit`, `fit-rank`, `fit-gates` |
| `policies` | Signed head-selection rule and serving order | `commission`, `deploy`, `manual`, `preview` |
| `topology` | Live mappings, immutable backing identities and copy-on-write history | `host`, `split`, `map-history` |
| `cache` | Resident data and rule pages, first-demand probes and DMA trace | `warm`, `cache`, `fills` |
| `delivery` | Per-request cursor and persisted delivery evidence | `begin`, `step`, `demand`, `receipt` |

Opening a host creates a logical address table and an immutable backing store. A split creates a fresh physical identity and changes exactly one logical mapping. Older physical copies and completed receipts remain usable for inspection. The storage layer writes a new checksummed SQLite generation in the same transaction as updating the request cursor and recording DMA. Write transactions serialize across tools and processes. Public reports retain the valid incoming row count and selected source stamps. Imports run in the same process as the CLI or HTTP handler.

Pair tallies are drawn from the deduplicated identity store, so comparable support spans every collector and is a function of the row set alone. The physical pages that the cache delivers come from immutable per-UID images, and a resident UID is charged one DMA no matter how many logical aliases map to it. `deploy` is the ordinary production admission: it needs no `policy` and signs the adaptive commitment (one qualifying head when it serves every profile, otherwise one per profile), while `commission` keeps the explicit `static`/`per-profile` choices and `manual` keeps the trusted hand-written card.

The benchmark measures full observation ingestion and weighted fitting and reports elapsed P95, observed throughput and peak memory. The fault replay verifies row admission and receipts under reorderings and duplicate additions. Module internals permit smaller direct tests without disk or network access.
