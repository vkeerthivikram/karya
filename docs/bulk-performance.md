# Bulk archive and workspace startup

[Measurement history](index.md#performance-and-regression-history) · [Related study](postgres-performance.md) · [Next study](regression-performance.md)

This report covers the first pass. See [the regression follow-up](regression-performance.md) for the follow-up route, interaction and archive measurements.

19 December 2026 · Local production builds · Baseline [ac85e46](https://github.com/vkeerthivikram/karya/commit/ac85e46d4af21e3daf806353c73c831abec5aceb) · [Benchmark script](../tools/benchmark.py)

On a 15,000-task project, a 100-task archive through the API took **52.5 ms**, down from **12,960.2 ms** (247×). List shows 50 tasks per page. Archiving that page took **89 ms** through the next paint, down from **6,611.6 ms** (74×). Opening the workspace at `/` took 166 ms instead of 881 ms (5.3×).

The app fell short of the 100× target. At 1,500 tasks, the [15-route comparison](postgres-performance.md) fell from 1,484.5 to 1,457.5 ms (1.02×). Each route contributes its median once, regardless of how often a user visits it.

## Bulk archive and home

Times are medians in milliseconds. Each build used three fresh databases per project size. Each trial started with a manager, one project, three stages, 200-character descriptions and no task dependencies.

The 1,500-task case matches the existing project size. The 15,000-task case tests how the same operations scale at ten times that size.

| Operation | Project tasks | Baseline samples | Updated samples | Before | After | Speedup |
|---|---:|---|---|---:|---:|---:|
| Home to board | 1,500 | 195.5, 225.9, 209.3 | 158.9, 160.5, 159.5 | 209.3 | 159.5 | 1.31× |
| List archive, 50 tasks | 1,500 | 765.8, 815, 772.7 | 78.1, 120.6, 94.5 | 772.7 | 94.5 | 8.18× |
| List archive, server time | 1,500 | 713.84, 768.55, 716.48 | 35.44, 66.76, 37.21 | 716.48 | 37.21 | 19.26× |
| API archive, 100 tasks | 1,500 | 1297.2, 1238.4, 1285.3 | 74.7, 78.6, 60.8 | 1285.3 | 74.7 | 17.21× |
| Home to board | 15,000 | 964.8, 881.3, 769 | 153.6, 181, 166 | 881.3 | 166 | 5.31× |
| List archive, 50 tasks | 15,000 | 6533.1, 6611.6, 6695.6 | 95.4, 86.4, 89 | 6611.6 | 89 | 74.29× |
| List archive, server time | 15,000 | 6484.6, 6569.31, 6649.26 | 43.29, 41.22, 46.31 | 6569.31 | 43.29 | 151.75× |
| API archive, 100 tasks | 15,000 | 13026.2, 12960.2, 12728.6 | 65.3, 47.8, 52.5 | 12960.2 | 52.5 | 246.86× |

- Home measures navigation to `/`, the redirect to the first project, the first visible card and two animation frames. The test checks all lane counts.
- List archive starts when the form submits after selecting 50 rows. It includes automatic confirmation, the server response, replacement of the first row by task 51 and two animation frames. List server is the same request measured by the server's timing middleware. Do not add these times together.
- The API trial then sends the next 100 untouched tasks to `POST /api/do/bulk`. It includes the HTTP round trip and decoding the result. The test verifies 150 changed versions, 150 archive events and the untouched rows in PostgreSQL. SQL statements for the 50-item request fell from 258 to 12 and for the 100-item request from 508 to 12. Counts include session and receipt checks.
- Each median covers just three samples. API time varied enough that the larger project sometimes finished sooner. Use these measurements as local estimates.

## Direct visits and interactions

Each build ran twice with three trials per run. Medians pool all six samples for each build. The first 15 rows form the comparison. Visits use the existing view readiness checks and two animation frames. The task visit opens the drawer.

At 60 Hz, even a single frame takes about 16.7 ms. A 100× gain on this route comparison would require an average of 0.99 ms per visit, below the measurement's frame waits.

The dependency edit starts at submission, after opening the editor and selecting a prerequisite in a 1,498-link chain.

| Route or interaction | Baseline samples | Updated samples | Before | After | Speedup |
|---|---|---|---:|---:|---:|
| dashboard | 105, 108, 83, 134, 114, 114 | 110, 91, 84, 106, 93, 97 | 111 | 95 | 1.17× |
| my-tasks | 96, 101, 93, 111, 105, 97 | 96, 114, 97, 130, 97, 98 | 99 | 97.5 | 1.02× |
| projects | 83, 64, 85, 82, 82, 82 | 82, 64, 100, 84, 84, 87 | 82 | 84 | 0.98× |
| calendar | 79, 95, 97, 95, 97, 98 | 91, 98, 96, 92, 98, 97 | 96 | 96.5 | 0.99× |
| inbox | 100, 97, 131, 89, 82, 98 | 104, 98, 147, 92, 98, 98 | 97.5 | 98 | 0.99× |
| settings | 83, 80, 80, 86, 126, 95 | 71, 83, 78, 81, 80, 81 | 84.5 | 80.5 | 1.05× |
| projects/1/list | 95, 98, 96, 98, 97, 97 | 114, 114, 96, 115, 149, 83 | 97 | 114 | 0.85× |
| projects/1/calendar | 97, 98, 98, 97, 97, 98 | 94, 97, 98, 88, 97, 97 | 97.5 | 97 | 1.01× |
| projects/1/timeline | 91, 104, 92, 90, 98, 96 | 91, 98, 97, 101, 98, 97 | 94 | 97.5 | 0.96× |
| projects/1/analytics | 122, 98, 98, 112, 98, 114 | 112, 98, 98, 91, 97, 98 | 105 | 98 | 1.07× |
| projects/1/team | 114, 97, 97, 96, 97, 97 | 95, 98, 81, 97, 97, 97 | 97 | 97 | 1.00× |
| projects/1/archive | 99, 98, 98, 96, 98, 96 | 79, 114, 97, 110, 98, 99 | 98 | 98.5 | 0.99× |
| projects/1/assistant | 128, 114, 118, 115, 117, 111 | 110, 103, 104, 112, 114, 102 | 116 | 107 | 1.08× |
| tasks/1500 | 126, 131, 114, 110, 114, 114 | 109, 91, 92, 108, 97, 89 | 114 | 94.5 | 1.21× |
| Board 1500 | 95, 92, 123, 97, 77, 112 | 115, 109, 91, 98, 94, 107 | 96 | 102.5 | 0.94× |
| Board 30 | 166, 127, 88, 152, 149, 112 | 152, 150, 85, 130, 144, 95 | 138 | 137 | 1.01× |
| Drawer 30 | 52, 51, 64, 60, 53, 53 | 64, 51, 54, 60, 57, 61 | 53 | 58.5 | 0.91× |
| Status 30 | 98, 64, 64, 97, 64, 63 | 98, 65, 65, 98, 94, 64 | 64 | 79.5 | 0.81× |
| Board 300 | 85, 107, 93, 90, 106, 105 | 78, 109, 122, 100, 110, 97 | 99 | 104.5 | 0.95× |
| Drawer 300 | 60, 64, 59, 64, 53, 66 | 53, 63, 65, 62, 61, 60 | 62 | 61.5 | 1.01× |
| Status 300 | 64, 64, 64, 64, 64, 64 | 64, 94, 97, 65, 64, 64 | 64 | 64.5 | 0.99× |
| Drawer 1500 | 59, 58, 63, 58, 61, 58 | 65, 56, 64, 64, 64, 58 | 58.5 | 64 | 0.91× |
| Status 1500 | 64, 97, 62, 64, 64, 97 | 64, 64, 65, 65, 65, 97 | 64 | 65 | 0.98× |
| Dependency edit | 90, 85, 84, 92, 90, 92 | 88, 89, 88, 85, 91, 90 | 90 | 88.5 | 1.02× |

Opening List directly took 17 ms longer. Changing status on the small board took 15.5 ms longer and the 1,500-task board took 6.5 ms longer. Frame polling and machine load make small changes difficult to interpret.

Five local clients sharing one account completed 557 baseline and 521 updated board reads without errors over two eight-second runs per build. Approximate p95 went from 72 and 77 ms to 87 and 97 ms. The measurements do not show an improvement in sustained board reads.

## What changed

- Bulk actions lock the selected tasks in ID order. Archive and reopen check active reverse links in one query and apply the rules in submission order. An earlier child can be archived before a parent. A later child or an unselected dependent still blocks the operation. Invalid batches roll back. The number of rows examined by PostgreSQL can still increase with project size.
- Home now requests the first board page. Direct task links include the selected task even beyond the first page. The client requests a project index when an editor or relationship needs it. A regression test reloads a card from page two with browser history intact and checks for one workspace read.
- Startup begins state and configuration reads before React initializes. Signed-in sessions defer the Firebase login module until needed. Only the active admin panel mounts, and panels without task links skip the task catalog. Long archives render a window of rows. The initial JS bundle grew from 137.51 to 138.05 kB gzip. The deferred cloud login module is 37.31 kB gzip.
- Plan creation flushes new tasks together. AI requests load membership data before committing quota, freeing the database connection while waiting for the provider.

## Reproduce

Follow [local setup](performance.md#how-to-reproduce) and use the same updated `tools/benchmark.py` on each checkout. Run from each project root with `karya-local-postgres` running on port 55498. The benchmark script reads the matching local connection file and starts a separate server on port 8193. The Compose demo on port 55571 cannot substitute for the workstation database.

These commands create and drop disposable databases. Keep the regular workspace and hosted credentials out of the test fixtures.

```sh
npm run build
PYTHONPATH=. .venv/bin/python tools/benchmark.py
PYTHONPATH=. .venv/bin/python tools/benchmark.py
for size in 1500 15000 1500 15000 1500 15000
do
  PYTHONPATH=. .venv/bin/python tools/benchmark.py --bulk "$size"
done
```

For correctness on the updated checkout, run `.venv/bin/python -m pytest -q`, `.venv/bin/python verify_local.py` and `PYTHONPATH=. .venv/bin/python tools/retry_browser.py`. The last script also checks archive scrolling, restoring the last row, failed saves, cross-tab updates and cloud sign-in module loading with intercepted responses.

Tests used local PostgreSQL 17.12, one workstation server and headless Chromium. Production Cloud Run, Neon, live Firebase authentication, external providers and sustained multi-account traffic remain unmeasured.
