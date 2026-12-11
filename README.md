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
python3 -m prefetchgate reproduce production
python3 -m prefetchgate reproduce alias
```

The demo trains a priority rule, fills a data page and runs the first client demand. `reproduce production` fits the sealed `show` fixture, admits a rule through `deploy` (no caller `policy`), and drives the real `edge-work` and `wide-work` workers one position before their first demand; it also signs a per-profile rule so the extra rule page against its demand hits can be compared. `reproduce alias` runs `alias-work` twice on a clean host: once to show the shared physical page filled once, then again delivering the first position, splitting `sibling` mid-delivery, restarting, and requesting the remaining positions.

A disk-backed rehearsal can use an existing operator card and the same persisted staging and read paths.

```sh
db=$(mktemp)
gate() { python3 -m prefetchgate --db "$db" "$@"; }
gate open @fixtures/show-config.json
gate schedule @fixtures/show-requests.json
python3 -c 'import json; print(json.dumps(dict(run="show",shard="show-all",rows=json.load(open("fixtures/show-rows.json")))))' | while IFS= read -r body; do gate ingest "$body"; done
gate seal '{"run":"show"}'
gate fit '{"run":"show","min_support":6,"min_bps":6666}'
card=$(gate fit '{"run":"show","min_support":6,"min_bps":6666}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["card"])')
gate deploy "{\"run\":\"show\",\"card\":\"$card\",\"rule\":\"prod\"}"
gate commission "{\"run\":\"show\",\"card\":\"$card\",\"rule\":\"per-profile\",\"policy\":\"per-profile\"}"
gate manual @fixtures/manual-card.json
gate host @fixtures/show-host.json
gate warm '{"host":"host","rule":"prod"}'
gate begin '{"host":"host","rule":"prod","request":"wide-work"}'
gate step '{"host":"host","request":"wide-work","event":"first","count":1}'
gate demand '{"host":"host","request":"wide-work"}'
gate receipt '{"host":"host","event":"first"}'
```

The split-driven alias rehearsal on its own host and budget (the host is named `host` so `fixtures/split-sibling.json` applies verbatim):

```sh
db=$(mktemp)
gate() { python3 -m prefetchgate --db "$db" "$@"; }
gate open @fixtures/show-config.json
gate schedule @fixtures/show-requests.json
python3 -c 'import json; print(json.dumps(dict(run="show",shard="show-all",rows=json.load(open("fixtures/show-rows.json")))))' | while IFS= read -r body; do gate ingest "$body"; done
gate seal '{"run":"show"}'
gate manual @fixtures/manual-card.json
gate host '{"host":"host","backing":{"A":"6161","B":"6262"},"mapping":{"lead":"A","sibling":"A","spare":"B"},"fill_budget":2,"rule_slots":2}'
gate warm '{"host":"host","rule":"manual"}'
gate begin '{"host":"host","rule":"manual","request":"alias-work"}'
gate step '{"host":"host","request":"alias-work","event":"first","count":1}'
gate split @fixtures/split-sibling.json
gate step '{"host":"host","request":"alias-work","event":"second","count":4}'
gate output '{"host":"host","request":"alias-work"}'
gate fills '{"host":"host"}'
gate demand '{"host":"host","request":"alias-work"}'
```

Start the HTTP service with `python3 -m prefetchgate --db /tmp/prefetchgate.sqlite serve`, then use `GET /healthz`, `GET /routes`, and the same action bodies at `POST /prefetch/<action>`. `deploy` is exposed at `POST /prefetch/deploy` with `run`, `card` and `rule`. Keep the database to resume from another process. `docs/SPEC.md` describes the measurement and serving contracts.

## 可选 Docker Compose 部署

`docker compose up --build` starts the sole app on port 23461. The container stores its local SQLite file in `/tmp`.
