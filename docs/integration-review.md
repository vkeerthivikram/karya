# Karya integration review · 18 December 2026

[Measurement history](index.md#performance-and-regression-history) · [Next study](performance.md)

This review used a local production build of React, Chromium, one FastAPI worker and disposable PostgreSQL. It involved no cloud services, third-party traffic, real user data or application changes.

These findings describe the 18 December checkout. The line numbers refer to that build. Use [the later release evidence](verification.md) and [route retest](route-performance.md) to evaluate subsequent changes.

## Findings in priority order

1. **High · duplicate creation after a successful save.** The mutation and refresh share one error handler in src/app.tsx, lines 431–465. In a fresh workspace the first POST /api/do/create returned 200 and ID 1. Intercepting just the following GET /api/state with HTTP 503 left Save enabled and the editor open. A second click returned 200 and ID 2. A subsequent API read returned both tasks.

   Record the committed result separately from refresh, offer a read-only retry and enforce a per-user operation key at the database boundary. Verify delayed responses, network loss and identical concurrent retries for tasks, plan batches and comments.
2. **High at scale · every task page downloads before rendering and again after every status edit.** See src/app.tsx lines 109–115, 446 and 1444. The list renders 50 items at a time, but the snapshot still loads every visible project. The board mounted every card.

   Fetch summaries and the visible portion of each project, defer full descriptions, apply server-returned changes to the visible cache, and virtualize long lanes. Keep access removal and version conflicts covered by regression tests.
3. **Medium · mail waits inside database transactions.** main.py lines 650, 774, 838 and 903 and delivery.py lines 16–20, 147–186. A manual reminder holds the project and task locks through outbound delivery. Slow delivery can stall unrelated writes to that project.

   Store an outbound job in the transaction and send after commit, with delivery deduplication and permission rechecks. We found the lock in code. We didn't measure provider delay.
4. **Medium · the client and API leave operation types unspecified.** The generic command model and `Promise<any>` do not specify what each operation accepts and returns. Use per-operation request schemas and response models, generated TypeScript definitions and contract checks. Keep runtime checks for failed responses. See [FastAPI response models](https://fastapi.tiangolo.com/tutorial/response-model/).

## Measurements

| Tasks | Snapshot median | Reads | SQL statements | JSON bytes | Board median | Drawer median | Status edit median | DOM elements |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 30 | 12.6 ms | 1 | 10 | 13,227 | 119 ms | 59 ms | 98 ms | 762 |
| 300 | 25.4 ms | 2 | 13 | 130,038 | 125 ms | 61 ms | 144 ms | 5,892 |
| 1,500 | 127.8 ms | 10 | 37 | 649,600 | 524 ms | 168 ms | 531 ms | 28,692 |

One manager owned one project. Tasks had 200-character descriptions and split evenly across three stages. For each size, we timed seven warm snapshot reads including JSON decoding.

Three browser trials per size measured navigation to first card, click to drawer and status selection to drawer close, each followed by animation frames. Counts cover state and task-page requests alone, excluding the mutation, assets and background subscriptions.

At 1,500 tasks, five concurrent clients sharing one account completed 20 snapshots in 639–858 ms each. The sample is too small to forecast capacity. The last large-board trial recorded a 160 ms main-thread task. [Browser long tasks](https://web.dev/articles/optimize-long-tasks) start above 50 ms. These timings are not field INP measurements.

Both temporary databases were removed. The regular workspace remained empty of projects and tasks. Recheck with separate concurrent users, realistic network latency, large attachments and representative cloud configuration before a production sign-off.
