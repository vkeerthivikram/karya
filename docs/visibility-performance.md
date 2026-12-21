# Workspace visibility and page speed

[Measurement history](index.md#performance-and-regression-history) · [Related study](workflow-performance.md) · [Next study](route-performance.md)

See the [Dashboard, Assistant and task detail follow-up](route-performance.md) for the latest measurements.

21 December 2026 · PostgreSQL 17.12 · Chromium · Production client · [Benchmark script](../tools/benchmark.py)

Shared projects took **14.5% less time** than the working tree immediately before this fix. All 15 route medians improved.

Compared with [159ff5d](https://github.com/vkeerthivikram/karya/commit/159ff5d), the total was 2.9% lower. Dashboard, Assistant and task detail were still 1.10, 0.25 and 0.40 ms slower respectively. The server portion of the shared reads was also slightly higher than at that commit.

Independent projects took **6.4% less time** than before the fix. Analytics was 0.40 ms slower. The older release lacked equivalent privacy controls, so it has no independent-project column.

## Median time to content in milliseconds

| Route | 159ff5d shared | Shared before | Shared after | Independent before | Independent after |
|---|---:|---:|---:|---:|---:|
| projects/1/board | 39.55 | 44.30 | 38.80 | 44.45 | 41.80 |
| dashboard | 46.00 | 50.25 | 47.10 | 50.35 | 49.85 |
| my-tasks | 28.05 | 31.90 | 27.65 | 31.25 | 29.80 |
| projects | 24.75 | 26.50 | 23.30 | 25.70 | 23.85 |
| calendar | 39.20 | 41.75 | 34.45 | 41.15 | 38.35 |
| inbox | 24.25 | 27.00 | 23.25 | 26.20 | 24.30 |
| settings | 26.45 | 30.85 | 25.90 | 29.55 | 29.15 |
| projects/1/list | 29.15 | 35.95 | 28.30 | 36.50 | 31.30 |
| projects/1/calendar | 35.65 | 40.10 | 34.55 | 39.50 | 37.60 |
| projects/1/timeline | 36.85 | 44.70 | 34.70 | 41.45 | 38.00 |
| projects/1/analytics | 41.70 | 45.55 | 41.10 | 44.60 | 45.00 |
| projects/1/team | 25.10 | 28.15 | 24.10 | 27.10 | 25.95 |
| projects/1/archive | 28.20 | 31.20 | 26.45 | 31.75 | 29.15 |
| projects/1/assistant | 35.75 | 41.95 | 36.00 | 44.40 | 37.40 |
| tasks/1500 | 41.95 | 50.70 | 42.35 | 46.50 | 43.30 |
| Sum of route medians | 502.60 | 570.85 | 488.00 | 560.45 | 524.80 |
| Sum of median server times for `/api/state` | 148.28 | 204.59 | 152.53 | 199.06 | 188.34 |

The totals give each route equal weight. Server times through response headers overlap browser work. Each measured navigation issued one state request. Related reads such as notes and session lists remain separate.

## Method and limits

Each build used 1,500 synthetic tasks, a disposable local PostgreSQL database and the same browser test. Run `.venv/bin/python -m tools.benchmark --visits 5` after [benchmark setup](performance.md#how-to-reproduce). The script excludes the warm-up pass from the timings.

The script has no independent-mode switch. To reproduce the independent columns, create a separate disposable fixture and set the benchmark project's details to `{"independent": true}` at creation.

The signed-in manager created and owns every benchmark task. Mixed-reader privacy was tested separately in [verify_postgres.py](../verify_postgres.py).

Each round ran shared builds in order of release, before, after, after, before, release. Independent builds ran before, after, after, before. The second round followed the poll fix. Both rounds used the same page code.

The table pools 20 timed samples per route per column, 1,500 visits in total. After the change, the two shared runs totaled 498.55 and 483.25 ms against 501.25 and 507.25 ms for the release. Small differences can fall within run-to-run variation. These results exclude sign-in, writes, deployment latency, cold starts and live providers.

## Access checks and validation

The PostgreSQL state read checks active memberships in the same repeatable-read snapshot as the data. The server can use stored totals directly only when all active memberships are in shared projects. A session renewal ends that snapshot and restores full filtering.

Independent projects reuse SQL statement structures and bind each reader separately. No workspace responses are cached across users. The browser starts the matching state request early and loads dashboard styles with the initial stylesheet.

Tests covered privacy changes, alternating readers, renewal during a policy change and hidden events. Before the poll fix a hidden edit advanced the viewer's poll revision to 1313 while their workspace remained at 1310. After the fix, each reader's poll matched their visible workspace. The production build, 73 Python tests, 10 client checks, PostgreSQL suite, responsive and reduced-motion browser checks, and disposable Compose sign-in, dashboard and Mailpit checks passed.
