# Karya local performance and integration checks

[Measurement history](index.md#performance-and-regression-history) · [Related study](integration-review.md) · [Next study](local-sweep.md)

See the [follow-up PostgreSQL benchmark](postgres-performance.md) for 15 browser routes, dependency saves and repeated load tests against the merged revision.

18 December 2026 · [Original review](integration-review.md) · [Verification](verification.md)

## What changed

| Project size | Board ready, ms | Drawer open, ms | Status change, ms | DOM elements |
|---:|---:|---:|---:|---:|
| 30 | 119 → 143 | 59 → 60 | 98 → 96 | 762 → 762 |
| 300 | 125 → 94 | 61 → 62 | 144 → 65 | 5,892 → 621 |
| 1,500 | 524 → 98 | 168 → 63 | 531 → 64 | 28,692 → 621 |

A direct visit to a 1,500-task board rendered 81% sooner. A confirmed edit took 88% less time, including the server response and drawer close. The last large-board trial recorded no long task. The earlier trial recorded one lasting 160 ms.

The 30-task board was 24 ms slower and small-drawer differences were 1 ms. Three runs cannot establish the cause. Keep monitoring startup, especially on slower devices.

| Tasks | Full snapshot before → after, ms | Scoped board after, ms | Initial reads before → after | SQL statements | JSON bytes |
|---:|---:|---:|---:|---:|---:|
| 30 | 12.6 → 16.3 | 12.2 | 1 → 1 | 10 → 12 | 13,227 → 13,374 |
| 300 | 25.4 → 24.4 | 18.4 | 2 → 1 | 13 → 14 | 130,038 → 42,104 |
| 1,500 | 127.8 → 123.9 | 21.5 | 10 → 1 | 37 → 14 | 649,600 → 42,474 |

The full read still returns the same bytes in the same number of requests. The board saves time by requesting less data. It reads up to 32 cards per stage and counts all visible work. It virtualizes long lanes, fetches the next page during scrolling and keeps an explicit load button.

Status PATCH returns versioned changes and events. All nine timed edits completed with HTTP 200 and zero additional snapshot or task-page reads. Replays, stale revisions, complex relationship changes and administrative edits can still trigger a refresh.

Five concurrent clients sharing one account made 20 reads at 1,500 tasks. The original full snapshots ranged from 639 to 858 ms, the final full snapshots from 452 to 633 ms and scoped boards from 69 to 104 ms. The final eight-second Locust run completed 289 board reads with zero failures, 36.88 requests per second and approximate p95 of 76 ms. These short, single-account tests do not establish production capacity.

## How to reproduce

Start the [persistent local stack](../README.md#try-it-locally) and leave it running for the integration checks. The benchmark and retry scripts create and drop separate PostgreSQL databases. Their generated accounts and tasks never enter the regular workspace. Run from the repository root.

```sh
.venv/bin/playwright install chromium
npm ci --prefix tools/contracts
.venv/bin/python tools/generate_contracts.py
npm run build
.venv/bin/python -m pytest -q
.venv/bin/python verify_local.py
PYTHONPATH=. .venv/bin/python tools/retry_browser.py
uv venv .local/load-venv
uv pip install --python .local/load-venv/bin/python locust==2.48.0
PYTHONPATH=. .venv/bin/python tools/benchmark.py
```

Both builds ran on the same workstation with one API worker, local PostgreSQL, a production React bundle and Playwright Chromium. The fixture starts with one manager and three stages. Each task has a 200-character description.

Read medians cover seven warm runs including JSON decoding. Browser medians cover three trials per size with animation frames after first card, detail render and drawer close. The review lists the original browser timings. The final script also checks every cursor for omissions and duplicates, scrolls to a second page and checks concurrent write receipts.

The final benchmark overlapped local verification. Treat the timings as diagnostic samples. Measure cold starts, network delay and distinct user sessions in staging.

## Failure paths

- The browser lost a successful create response, retried with the same key, then received 503 on refresh. The editor closed, a read-only retry recovered and one task remained. A 409 restored the previous status. A second tab picked up a subsequent successful change.
- Four concurrent submissions each for create, plan and comment returned one original response and three replays per action. Reusing the key with a different payload returned 409. Clients must preserve the key across retries. Reloading the tab discards its in-memory attempt.
- The PostgreSQL smoke test acquired both project and task locks from another transaction during the simulated provider call. Mailpit captured local mail. Retry tests covered stale membership and duplicate suppression. Live providers and GCP were outside the local run.
- Global search and aggregate views still collect authorized compact pages. A filtered project board reads that project's compact index. Global aggregates and search should move server-side if those views become a bottleneck. Receipts and finished jobs need a retention policy before running at sustained high volume.
