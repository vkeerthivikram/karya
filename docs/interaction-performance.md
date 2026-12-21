# Karya interaction and navigation benchmarks

[Measurement history](index.md#performance-and-regression-history) · [Related study](regression-performance.md) · [Next study](workflow-performance.md)

See the [workspace visibility retest](visibility-performance.md) for shared and independent project timings.

See the [workflow follow-up](workflow-performance.md) for the Timeline, Team and save retests against this build.

19 December 2026 · Local PostgreSQL 17.12 and headless Chromium · [Benchmark script](../tools/benchmark.py) · [Prior results](regression-performance.md)

The original browser timers recorded a drop from 55 to 27 ms for opening a drawer at 30 tasks and from 64 to 63 ms for changing status at 300 tasks. A 1 ms change in the status timer tells us little about when the card moved. The [content check](#why-the-two-timers-differ) measured when the card appeared in its new lane. That time fell from 28 to 20.9 ms.

Across 15 direct visits at 1,500 tasks, the sum of medians fell from **933 to 880 ms** (5.7% less time, 1.06×). Eleven routes improved, two tied and two were slower. All 15 were faster than the historical original, which totaled 1,501.5 ms (1.71× comparing across runs). The results fell short of the 100× goal. These equal-weight visits exclude process startup, login, external providers and hosted network time.

## Direct visits and interactions

The "Previous" build already had the List index. "Updated" includes this round of changes. "Historical original" refers to the [ac85e46](https://github.com/vkeerthivikram/karya/commit/ac85e46d4af21e3daf806353c73c831abec5aceb) measurement. Speedup compares the two local builds.

Each build has three runs of three samples per action. The final run added a home-only shortcut that does not run on these direct routes. The first 15 rows form the route total. The first two runs of the updated build already include the hashed theme script. The large-project navigation test and first profile used the same build. Each column of samples is in run order. All times are milliseconds.

| Visit or action | Previous samples | Updated samples | Previous | Updated | Speedup | Historical original |
|---|---|---|---:|---:|---:|---:|
| Board 1500 | 78, 68, 63, 64, 61, 57, 113, 76, 61 | 89, 71, 62, 50, 76, 71, 61, 59, 51 | 64 | 62 | 1.03× | 103.5 |
| dashboard | 101, 91, 68, 71, 83, 75, 83, 78, 81 | 110, 70, 81, 88, 77, 80, 93, 67, 65 | 81 | 80 | 1.01× | 112 |
| my-tasks | 58, 71, 58, 48, 48, 65, 61, 63, 65 | 48, 46, 48, 68, 62, 66, 55, 56, 49 | 61 | 55 | 1.11× | 98 |
| projects | 48, 47, 47, 47, 48, 48, 45, 48, 63 | 50, 45, 63, 44, 48, 48, 45, 48, 46 | 48 | 48 | 1.00× | 82 |
| calendar | 63, 72, 74, 76, 82, 64, 94, 67, 62 | 72, 81, 66, 63, 65, 62, 74, 69, 59 | 72 | 66 | 1.09× | 98 |
| inbox | 60, 48, 48, 59, 62, 64, 44, 48, 63 | 43, 48, 46, 51, 48, 64, 46, 48, 63 | 59 | 48 | 1.23× | 97.5 |
| settings | 60, 48, 47, 52, 63, 46, 59, 64, 47 | 49, 47, 47, 50, 48, 47, 39, 48, 48 | 52 | 48 | 1.08× | 80 |
| projects/1/list | 69, 62, 64, 60, 66, 44, 65, 60, 48 | 48, 47, 51, 61, 48, 48, 65, 62, 43 | 62 | 48 | 1.29× | 105.5 |
| projects/1/calendar | 78, 83, 61, 65, 64, 66, 83, 58, 64 | 63, 69, 59, 68, 60, 64, 65, 79, 64 | 65 | 64 | 1.02× | 97 |
| projects/1/timeline | 62, 78, 64, 78, 64, 64, 62, 79, 80 | 73, 64, 65, 70, 87, 91, 58, 87, 58 | 64 | 70 | 0.91× | 97.5 |
| projects/1/analytics | 61, 83, 106, 69, 64, 125, 76, 61, 67 | 61, 80, 66, 90, 73, 64, 60, 64, 64 | 69 | 64 | 1.08× | 97 |
| projects/1/team | 101, 46, 48, 49, 64, 47, 45, 47, 47 | 58, 45, 48, 59, 47, 48, 47, 45, 48 | 47 | 48 | 0.98× | 98 |
| projects/1/archive | 61, 48, 48, 49, 48, 47, 44, 48, 48 | 44, 48, 48, 46, 45, 48, 61, 44, 48 | 48 | 48 | 1.00× | 98 |
| projects/1/assistant | 73, 96, 81, 74, 95, 77, 77, 72, 126 | 70, 84, 70, 71, 97, 68, 69, 73, 64 | 77 | 70 | 1.10× | 115.5 |
| tasks/1500 | 61, 64, 67, 61, 62, 64, 56, 65, 65 | 61, 53, 60, 54, 63, 61, 54, 62, 61 | 64 | 61 | 1.05× | 122 |
| Board 30 | 191, 60, 84, 140, 62, 57, 133, 72, 78 | 136, 62, 45, 149, 59, 44, 167, 66, 58 | 78 | 62 | 1.26× | 139 |
| Drawer 30 | 57, 54, 54, 52, 52, 58, 55, 56, 59 | 26, 27, 25, 27, 30, 23, 28, 34, 31 | 55 | 27 | 2.04× | 58.5 |
| Status 30 | 93, 64, 64, 97, 64, 63, 97, 64, 64 | 93, 60, 56, 58, 66, 58, 89, 64, 56 | 64 | 60 | 1.07× | 65 |
| Board 300 | 68, 61, 77, 69, 60, 72, 52, 69, 73 | 68, 75, 71, 80, 59, 61, 57, 69, 55 | 69 | 68 | 1.01× | 87 |
| Drawer 300 | 63, 56, 63, 62, 62, 62, 59, 56, 65 | 28, 22, 28, 24, 31, 33, 26, 30, 30 | 62 | 28 | 2.21× | 59.5 |
| Status 300 | 64, 64, 64, 65, 64, 64, 64, 63, 64 | 59, 65, 63, 61, 65, 59, 60, 64, 63 | 64 | 63 | 1.02× | 64 |
| Drawer 1500 | 51, 52, 57, 63, 63, 60, 60, 56, 58 | 29, 28, 24, 28, 25, 27, 31, 25, 26 | 58 | 27 | 2.15× | 59.5 |
| Status 1500 | 65, 64, 64, 63, 65, 64, 65, 65, 64 | 67, 65, 64, 65, 64, 58, 58, 60, 64 | 64 | 64 | 1.00× | 64 |
| Dependency edit | 86, 96, 62, 99, 87, 84, 90, 64, 88 | 92, 92, 88, 94, 90, 90, 66, 66, 94 | 87 | 90 | 0.97× | 87.5 |

**Slower medians** included Timeline (+6 ms), Team (+1 ms), and editing a dependency on a 1,498-link chain (+3 ms). Timeline had a large spread, with updated run medians of 65, 87 and 58 ms. The large project trials also had small increases for the List archive (+1.2 ms) and the API archive (+2.1 ms). We ran too few trials to know whether these small increases would persist.

## Why the two timers differ

The original interaction timer checks for the drawer in pairs of animation frames and waits two more frames after detection. The drawer can be ready immediately and still wait two frames for detection. Task links now use one click handler on the workspace. For a normal click React commits navigation and focuses the drawer before control returns. Modified clicks and opening links in a new tab keep their browser behavior. This removes a polling interval, so the ratio from the original timer overstates the reduction in actual rendering work.

The separate observer in [the benchmark](../tools/benchmark.py) starts before each action. Drawer readiness requires the right title and an enabled status control. Status readiness requires the drawer to close and the correct card to appear in its new lane. Every PATCH must succeed and advance the expected version. Server time ends at response headers. Frame 2 is the second frame callback after the observed change. The callbacks are sensitive to when in a frame the change occurred.

For each action and build, we excluded one warm-up and pooled two sets of 12 trials to calculate the median. The second profile added Timeline and Team to check the slower direct route results. Those two have 12 observations per build. Timeline requires a real task button. Team requires both the project editor and a member row. Both appeared sooner in this check.

At 30 tasks the DOM was ready in 11.55 ms instead of 12.45 ms. The second callback came later (30.05 vs 21.95 ms), so the original timer's 2.04× speedup doesn't establish that the drawer rendered 2× faster. At 300 tasks the saved card appeared 7.1 ms sooner, and the second callback also came sooner.

| Interaction | Previous DOM | Updated DOM | Previous frame 2 | Updated frame 2 | Previous server | Updated server |
|---|---:|---:|---:|---:|---:|---:|
| board 30 | 38.35 | 28.2 | 62.95 | 45.7 | 10.96 | 8.93 |
| drawer 30 | 12.45 | 11.55 | 21.95 | 30.05 | — | — |
| status 30 | 28.5 | 20.6 | 48.1 | 44.75 | 16.95 | 15.36 |
| board 300 | 47.3 | 40.2 | 60.9 | 45.9 | 12.22 | 10.27 |
| drawer 300 | 11.55 | 11.05 | 30.4 | 30.45 | — | — |
| status 300 | 28 | 20.9 | 46.1 | 42.95 | 17.59 | 15.76 |
| board 1500 | 52.25 | 40.5 | 62.2 | 46.1 | 12.8 | 10.99 |
| drawer 1500 | 12.6 | 11.5 | 27.85 | 29.35 | — | — |
| status 1500 | 29.55 | 19.9 | 50.95 | 43.8 | 19.07 | 15.02 |
| list 1500 | 39.95 | 31 | 63.1 | 48.05 | 14.27 | 13.24 |
| timeline 1500 | 56 | 53.5 | 66.4 | 64.2 | 23.29 | 21.47 |
| team 1500 | 36.5 | 27.5 | 63.25 | 46.65 | 12.82 | 8.86 |

## Repeat check before caching the theme

Before the startup asset change, the first six samples showed a rise from 64 to 64.5 ms for a status change at 300 tasks. We kept that result and ran four additional alternating pairs of three trials per build with `--boards-only`. Both builds had a pooled median of 64 ms. Opening the drawer at 30 tasks fell from 56.5 to 28 ms in the same 18 trials. The six original samples for the previous build are the first six in the direct visit table. These diagnostics are separate from the updated-build comparison above.

| Action | Extra 12 previous | Extra 12 updated | Initial 6 updated | Previous 18 | Updated 18 |
|---|---|---|---|---:|---:|
| Board 30 | 157, 70, 59, 182, 94, 72, 157, 86, 78, 138, 90, 63 | 125, 73, 60, 136, 59, 64, 159, 59, 57, 147, 58, 48 | 152, 63, 45, 181, 64, 50 | 85 | 63.5 |
| Drawer 30 | 66, 62, 58, 54, 67, 58, 63, 58, 51, 52, 51, 56 | 38, 27, 29, 32, 25, 25, 29, 27, 26, 27, 28, 30 | 28, 27, 18, 29, 28, 28 | 56.5 | 28 |
| Status 30 | 64, 65, 65, 98, 64, 64, 97, 65, 64, 96, 64, 64 | 89, 62, 66, 92, 59, 62, 98, 63, 65, 91, 60, 61 | 157, 61, 63, 90, 57, 62 | 64 | 63 |
| Board 300 | 61, 73, 87, 76, 75, 60, 61, 60, 60, 77, 62, 71 | 63, 71, 55, 66, 60, 61, 56, 64, 56, 61, 58, 59 | 74, 58, 59, 61, 57, 60 | 68.5 | 60 |
| Drawer 300 | 65, 61, 60, 57, 56, 62, 55, 63, 63, 62, 56, 62 | 29, 29, 26, 37, 27, 32, 24, 26, 26, 28, 26, 27 | 24, 31, 27, 20, 29, 28 | 62 | 27 |
| Status 300 | 64, 64, 64, 64, 95, 64, 64, 65, 64, 64, 65, 64 | 65, 65, 65, 54, 65, 65, 62, 63, 63, 64, 63, 62 | 63, 64, 65, 65, 64, 65 | 64 | 64 |
| Board 1500 | 73, 59, 58, 50, 71, 75, 59, 60, 59, 75, 57, 76 | 66, 75, 73, 50, 71, 73, 60, 73, 58, 92, 65, 59 | 54, 73, 73, 62, 61, 61 | 62 | 65.5 |
| Drawer 1500 | 59, 57, 59, 59, 64, 51, 53, 57, 60, 62, 52, 60 | 29, 24, 29, 27, 28, 31, 29, 35, 27, 21, 21, 29 | 26, 29, 30, 30, 29, 28 | 59 | 29 |
| Status 1500 | 64, 64, 64, 64, 64, 97, 64, 64, 65, 65, 64, 63 | 64, 65, 65, 64, 63, 64, 64, 91, 65, 64, 64, 65 | 65, 58, 65, 64, 65, 64 | 64 | 64 |

## Large-project navigation

On the 15,000-task project, switching from List to Board carried over the List page number. Board then loaded the entire catalog. It now fetches one board page with counts. A complete dashboard still reads all tasks. Continuations now use the same 2,000-row limit as the first page. The normal compact API default remains 500. A superseded route cancels its pending fetch. Reusing an already complete workspace avoids redundant reads on compatible routes.

Each build had one excluded warm-up and three trials. Dashboard waits for the distribution to include all 15,000 tasks. Tab navigation starts on List page two with task 51 visible and ends with a card, correct totals for all lanes and two frames. Request counts and decoded bytes include only workspace and catalog responses.

| Action | Previous samples | Updated samples | Previous median | Updated median | Requests | Decoded bytes |
|---|---|---|---:|---:|---|---|
| Dashboard | 520.2, 562.7, 518.8 | 286.6, 331.8, 299.4 | 520.2 | 299.4 | 27 → 8 | 3,198,751 → 3,198,307 |
| List page 2 → Board | 525.5, 558.9, 543.2 | 69, 70.6, 67.2 | 543.2 | 69 | 27 → 1 | 3,198,751 → 41,744 |

### Cold home and archive checks

The first cold home comparison slowed from 143.3 to 165.6 ms. The measured build mounted the loaded board directly. These timings predate the role dashboards now served at home. Sign-in, legacy task links, approval and empty workspaces retain their existing entry flow.

After that change, we tested five fresh databases per build and alternated which build ran first. List ready starts at navigation. List archive starts after selection and waits for the committed response, replacement rows and two frame callbacks. The API then archives another 100 tasks. All 150 rows and events are checked in PostgreSQL.

| Action | Previous samples | Updated samples | Previous | Updated | Speedup | Historical original |
|---|---|---|---:|---:|---:|---:|
| Home to board 15000 | 148.8, 147.6, 159, 145.6, 181.4 | 139.4, 150, 147.1, 148.4, 145.3 | 148.8 | 147.1 | 1.01× | 812 |
| List ready 15000 | 68.2, 70.2, 82.8, 70.9, 74.1 | 64.8, 69.7, 54.5, 63.4, 73.9 | 70.9 | 64.8 | 1.09× | — |
| List archive 50 15000 | 97.7, 94, 143.5, 122.5, 102.4 | 104.7, 103.6, 101.5, 90.6, 111 | 102.4 | 103.6 | 0.99× | 6631.9 |
| List server 15000 | 54.95, 50.44, 85.16, 65.58, 50.66 | 61.17, 51.18, 52.03, 47.89, 60.89 | 54.95 | 52.03 | 1.06× | 6577.73 |
| API archive 100 15000 | 56.2, 44.1, 74.3, 48.3, 60 | 104.2, 45.6, 77.1, 58.3, 54.3 | 56.2 | 58.3 | 0.96× | 12871.8 |

## Board reads under load

Five clients shared one account, with 100 ms between reads for eight seconds. The read path uses direct ASGI response hooks for headers and timing. The local server installs the session handler at startup, avoiding per-request dependency reconstruction. Hosted authentication continues to check the account. The outbound Cloud Tasks client now reuses its transport, which was tested with a mock. No live cloud latency was measured.

| Build | Requests per pass | Requests per second | Approximate p95 in ms |
|---|---|---|---|
| Previous | 318, 318, 327 | 40.00, 40.39, 41.93 | 43, 38, 40 |
| Final | 326, 329, 318 | 41.79, 41.93, 40.68 | 38, 36, 40 |

## Other changes and correctness checks

- Card links no longer subscribe individually to every route change. Stable lane arrays and virtual row keys reduce repeat measurement. The updated client closes the drawer after a confirmed save, guards against a late response closing a different task and preserves Back and Forward. The login module remains deferred. The production build fingerprints the theme file to reuse it across visits without delaying theme selection until React starts.
- The project write now reads its revision alongside membership after locking the project. An interleaved edit before the lock previously returned base 0 when the last committed event was 1, allowing the client to miss another actor's change. The status and bulk regression cases now return 1. A two-session PostgreSQL test also checks the actual commit boundary.
- The timeline scans date bounds without passing every timestamp as a function argument. Activity charts count completions by local day. Assignment and comment lookups reuse maps instead of scanning all tasks or comments for each entry.
- Tests covered keyboard focus, modified clicks, local home, legacy links, navigation during a delayed save, conflict rollback, API replay, cancellation, cross-tab refresh, pagination, membership visibility, session renewal, access revocation and migration rollback. The local provider tests use mocks. Production capacity, long-running multi-account sessions and hosted provider times remain unmeasured.

## Reproduction

Use [the local setup](bulk-performance.md#reproduce) with the same updated script in each checkout. The current script visits Dashboard directly. Keep the same [route readiness checks](../tools/benchmark.py) on both sides of a comparison and distinguish Home from the newer report tabs.

We recorded the previous local build's results here because that build was never committed.

Run from each project root with the local PostgreSQL container available. Each invocation creates a disposable database.

```sh
npm run build
for run in 1 2 3
do
  PYTHONPATH=. .venv/bin/python tools/benchmark.py
done
PYTHONPATH=. .venv/bin/python tools/benchmark.py --profile 12
PYTHONPATH=. .venv/bin/python tools/benchmark.py --catalog 15000
for run in 1 2 3 4 5
do
  PYTHONPATH=. .venv/bin/python tools/benchmark.py --bulk 15000
done
```
