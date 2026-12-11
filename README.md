# PrefetchGate

Local calibration and serving tools for shadow inference prefetch rules.

## 本机 Python 测试与 CLI 探测

```sh
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s tests -v
pytest -q
python3 -m prefetchgate demo
python3 -m prefetchgate bench --count 512 --runs 4
python3 -m prefetchgate fuzz --seed 47 --rounds 20
```

The demo trains a priority rule, fills a data page and runs the first client demand. A disk-backed rehearsal can use an existing operator card and the same persisted staging and read paths.

```sh
db=$(mktemp)
gate() { python3 -m prefetchgate --db "$db" "$@"; }
gate open @fixtures/show-config.json
gate schedule @fixtures/show-requests.json
python3 -c 'import json; print(json.dumps(dict(run="show",shard="show-all",rows=json.load(open("fixtures/show-rows.json")))))' | while IFS= read -r body; do gate ingest "$body"; done
gate seal '{"run":"show"}'
gate fit '{"run":"show","min_support":6,"min_bps":6666}'
gate manual @fixtures/manual-card.json
gate host @fixtures/show-host.json
gate warm '{"host":"host","rule":"manual"}'
gate begin '{"host":"host","rule":"manual","request":"wide-work"}'
gate step '{"host":"host","request":"wide-work","event":"first","count":1}'
gate demand '{"host":"host","request":"wide-work"}'
gate receipt '{"host":"host","event":"first"}'
```

Start the HTTP service with `python3 -m prefetchgate --db /tmp/prefetchgate.sqlite serve`, then use `GET /healthz`, `GET /routes`, and the same action bodies at `POST /prefetch/<action>`. Keep the database to resume from another process. `docs/SPEC.md` describes the measurement and serving contracts.

## 可选 Docker Compose 部署

`docker compose up --build` starts the sole app on port 23461. The container stores its local SQLite file in `/tmp`.
