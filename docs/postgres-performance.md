# Karya PostgreSQL benchmark

[Measurement history](index.md#performance-and-regression-history) · [Related study](local-sweep.md) · [Next study](bulk-performance.md)

The [19 December workflow benchmarks](workflow-performance.md) cover 15 routes, committed saves and larger workspaces.

See the [19 December follow-up](regression-performance.md) for bulk archive, home, board interactions and a repeat of the 15-route benchmark against `ac85e46`.

18 December 2026 · Baseline `df07b2e` · [Benchmark script](../tools/benchmark.py)

Across 15 direct visits at 1,500 tasks, the sum of the six-trial medians fell from 3,775.5 ms to 1,516.5 ms (2.49×). The sum gives every route equal weight, so it cannot predict a typical session length.

Editing a 1,498-link dependency chain showed the largest improvement for a single interaction. It took 92 ms, down from 1,141 ms. The app did not reach 100×.

## Browser results

Each cell in the four run columns lists three timings in milliseconds. Both passes used production builds and the same test script. We started with the original build in pass 1 and the optimized build in pass 2. Medians pool all six samples per build. Ratios below 1 indicate a slowdown.

| Route or action | Original 1 | Original 2 | New 1 | New 2 | Original median | New median | Speedup |
|---|---|---|---|---|---:|---:|---:|
| dashboard | 470, 428, 423 | 440, 414, 415 | 132, 115, 97 | 125, 109, 113 | 425.5 | 114.0 | 3.73× |
| my-tasks | 126, 117, 116 | 112, 117, 111 | 98, 98, 114 | 110, 102, 109 | 116.5 | 105.5 | 1.10× |
| projects | 125, 131, 130 | 129, 130, 129 | 103, 79, 86 | 89, 83, 92 | 129.5 | 87.5 | 1.48× |
| calendar | 155, 145, 130 | 149, 132, 130 | 103, 114, 98 | 93, 97, 97 | 138.5 | 97.5 | 1.42× |
| inbox | 128, 129, 130 | 141, 146, 130 | 99, 98, 98 | 100, 98, 97 | 130.0 | 98.0 | 1.33× |
| settings | 426, 411, 464 | 409, 414, 429 | 91, 77, 112 | 72, 83, 130 | 420.0 | 87.0 | 4.83× |
| projects/1/list | 442, 429, 424 | 467, 420, 427 | 109, 98, 97 | 107, 97, 98 | 428.0 | 98.0 | 4.37× |
| projects/1/calendar | 142, 151, 168 | 148, 153, 133 | 100, 97, 98 | 95, 98, 98 | 149.5 | 98.0 | 1.53× |
| projects/1/timeline | 484, 459, 465 | 471, 493, 554 | 90, 98, 98 | 122, 97, 97 | 477.5 | 97.5 | 4.90× |
| projects/1/analytics | 411, 434, 420 | 421, 431, 413 | 106, 100, 111 | 109, 98, 98 | 420.5 | 103.0 | 4.08× |
| projects/1/team | 403, 428, 429 | 421, 429, 429 | 92, 97, 97 | 97, 97, 98 | 428.5 | 97.0 | 4.42× |
| projects/1/archive | 132, 131, 130 | 155, 114, 131 | 95, 98, 97 | 97, 98, 98 | 131.0 | 97.5 | 1.34× |
| projects/1/assistant | 134, 133, 129 | 134, 128, 130 | 115, 101, 121 | 115, 114, 114 | 131.5 | 114.5 | 1.15× |
| tasks/1500 | 144, 147, 131 | 182, 164, 131 | 156, 115, 131 | 115, 131, 132 | 145.5 | 131.0 | 1.11× |
| Board 1500 | 108, 107, 93 | 100, 110, 100 | 84, 122, 97 | 108, 80, 80 | 103.5 | 90.5 | 1.14× |
| Drawer 1500 | 64, 62, 64 | 58, 61, 54 | 64, 65, 58 | 64, 63, 55 | 61.5 | 63.5 | 0.97× |
| Status 1500 | 97, 97, 64 | 64, 65, 64 | 64, 65, 98 | 65, 65, 65 | 64.5 | 65.0 | 0.99× |
| Dependency edit | 1229, 995, 984 | 1220, 1157, 1125 | 92, 85, 92 | 92, 155, 94 | 1141.0 | 92.0 | 12.40× |
| Board 30 | 190, 153, 97 | 157, 106, 96 | 166, 140, 103 | 164, 152, 101 | 129.5 | 146.0 | 0.89× |
| Drawer 30 | 54, 59, 59 | 57, 61, 53 | 56, 51, 63 | 51, 64, 54 | 58.0 | 55.0 | 1.05× |
| Status 30 | 97, 64, 64 | 98, 131, 64 | 98, 65, 65 | 98, 64, 64 | 80.5 | 65.0 | 1.24× |
| Board 300 | 112, 97, 109 | 90, 97, 96 | 127, 108, 85 | 104, 107, 82 | 97.0 | 105.5 | 0.92× |
| Drawer 300 | 63, 55, 64 | 61, 54, 59 | 57, 62, 54 | 66, 54, 53 | 60.0 | 55.5 | 1.08× |
| Status 300 | 96, 64, 64 | 64, 64, 64 | 63, 65, 64 | 97, 64, 64 | 64.0 | 64.0 | 1.00× |

The first 15 rows form the route comparison. The 30-task board includes the first browser navigation. The 30- and 300-task board medians increased by 16.5 and 8.5 ms. The larger board's drawer and status changes were nearly flat.

The main JS bundle grew from 132.88 to 137.51 kB gzip as views moved into the initial bundle. Recheck cold startup on slower devices before drawing conclusions from small differences.

## What changed

- Configuration and authenticated state load concurrently. Common views render without waiting for a separate React module. Projects and Settings can start without a task index. Other index views request up to 2,000 tasks initially, then continue in groups of 500.
- Calendar days and Timeline virtualize long lists. With all 1,500 deadlines together, the global calendar dropped from 1,681 to 201 DOM elements and Timeline from 7,695 to 293. The browser test scrolls to task 1,500.
- PostgreSQL counts tasks by stage and reads the first 32 cards per stage with a lateral join using the existing ordering index. Session and membership joins reduce queries. The 1,500-task board read used 8 statements instead of 11. The ten-request legacy snapshot used 25 instead of 37.
- After four dependency nodes, validation loads the active project's edges in one query. Each long edit used 21 SQL statements instead of 3,009. A moderately long chain in a much larger project could pay extra for reading unrelated edges. Quick Open stops after 60 matches.

## API and load

Each value below is the median of seven warm reads including JSON decoding, in milliseconds. Snapshot reads collect every legacy page. Scoped reads request just the initial board. Task counts follow each operation.

| Read | Original 1 | Original 2 | New 1 | New 2 |
|---|---:|---:|---:|---:|
| snapshot 30 | 9.7 | 17 | 7.7 | 7.4 |
| scoped 30 | 14 | 25 | 9.9 | 9.7 |
| snapshot 300 | 21.7 | 28.3 | 33.8 | 19.7 |
| scoped 300 | 17.1 | 11.9 | 23.5 | 15.4 |
| snapshot 1500 | 122 | 79.6 | 110.7 | 92.1 |
| scoped 1500 | 17.9 | 11.9 | 18.1 | 13.5 |

The 300-task scoped API read was slower in both passes. Even with fewer queries, the request could take longer. Five Locust clients sharing one account read the board for eight seconds per run after the dependency fixture changed the stage distribution. All requests succeeded.

| Run | Requests | Requests/s | Approximate p95 ms |
|---|---:|---:|---:|
| Original 1 | 269 | 34.14 | 81 |
| Original 2 | 265 | 33.75 | 77 |
| New 1 | 269 | 34.12 | 85 |
| New 2 | 281 | 35.64 | 67 |

## Reproduction and limits

Follow the [local setup](performance.md#how-to-reproduce). Run `npm run build` then `PYTHONPATH=. .venv/bin/python tools/benchmark.py` from each checkout with the same updated benchmark script. Install Playwright Chromium before the browser runs. The benchmark script skips throughput measurements when `.local/load-venv/bin/locust` is absent. Each run creates, migrates and drops a disposable database in the local PostgreSQL container.

Tests used headless Chromium, one local API worker, PostgreSQL 17.12, one signed-in manager, one project and 200-character task descriptions.

Route timing runs from navigation start to the expected view heading without the loading placeholder, plus two animation frames. Board readiness requires a card and direct task readiness requires the drawer. Interaction timers include frame polling. The dependency timer starts at form submission and ends after the editor closes.

The script checks HTTP success and reads back the stored title and dependency separately. It also checks cursor coverage and idempotent concurrent commands.

These samples exclude live providers, hosted network latency, sign-in timing, admin-only routes and sustained multi-account traffic. See [the later visibility study](visibility-performance.md) for separate Team review and Independent tasks results. Frame waits alone exceed the roughly 2.5 ms per visit that the 100× target would allow under this measurement.
