# Karya architecture

[README](../README.md) · [Infrastructure](infra.md) · [Release runbook](deployment.md) · [Operations](operations.md)

Karya uses one React client and one FastAPI application. PostgreSQL holds the workspace, session records and pending mail. The API handles both browser commands and authenticated worker callbacks. Local development swaps the identity provider, static file server and wake-up mechanism while keeping the task rules in the same Python modules.

![React uses Firebase Auth and Hosting. Cloud Run handles API calls and reminder callbacks, stores data in Neon and calls Resend and the configured AI provider.](diagrams/architecture.png)

[Full-size image](diagrams/architecture.png) · [Editable Excalidraw file](diagrams/architecture.excalidraw)

## Start with a task

In the [recorded release review](media/karya.webm), Asha has finished her subtask. The counter reads 1/1, but Noor still has to review and close the overdue parent task.

![Noor closes a task. FastAPI checks its version and operation key, then commits, replays a saved result or rejects a conflict. Reloading fetches visible work.](diagrams/task-update.png)

[Full-size image](diagrams/task-update.png) · [Editable Excalidraw file](diagrams/task-update.excalidraw)

The diagram shows how PostgreSQL handles a write. The recording uses SQLite for portability. Reloading confirms that the change persists. It doesn't test PostgreSQL locking or a hosted worker.

## Code map

| Responsibility | Start here | Follow the call |
| --- | --- | --- |
| Navigation and state | [routes.tsx](../src/routes.tsx), [app.tsx](../src/app.tsx) | Resolve workspace, project or task URL and select the view |
| HTTP and types | [client.tsx](../src/client.tsx), [contracts.py](../contracts.py) | Request headers, typed response shapes and [generated types](../src/api.generated.ts) |
| Identity and policy | [main.py](../main.py), [workstation.py](../workstation.py) | Session lookup, access checks, command routing and local authentication |
| Reads and writes | [commands.py](../commands.py), [models.py](../models.py) | Board lanes, list windows, receipts and persistent entities |
| Operational dashboards | [Insights.tsx](../src/Insights.tsx), [insights.py](../insights.py) | Scoped cards and paginated records share predicates. Weekly reports use completion snapshots. |
| Supporting features | [collaboration.py](../collaboration.py), [reports.py](../reports.py) | Task discussion and reporting logic |
| External services | [delivery.py](../delivery.py), [ai.py](../ai.py) | Reminder scheduling, transport and model adapters |
| Schema evolution | [migrations](../migrations/versions), [provision_db.py](../provision_db.py) | Upgrade order and permissions for the runtime login |

## Identity and visibility

Hosted sign-in exchanges a recent Firebase ID token with verified email and TOTP evidence at `POST /api/session`. The client then signs out of Firebase. The workstation verifies password and authenticator locally. Both paths issue a session with a stored token digest. The hosted `__session` cookie is HttpOnly, Secure, SameSite Strict and scoped to `/api`. Browser API calls use the same origin and the `X-Karya` header.

A session normally lasts seven days. Even if the session renews, a privileged change can return 428 once the last MFA check is more than five minutes old. The client prompts for MFA on the same account and retries once. Revocation stops subsequent authenticated reads. It cannot erase an already rendered offline view.

| Decision | Rule |
| --- | --- |
| Can a new account see project work? | Pending accounts see their status. Active accounts need project membership for ordinary project access. |
| Who can create a project? | An administrator designates a manager. The manager creates and owns projects. |
| Who controls membership? | Managers request additions or removals. Admins accept or reject them. A pending removal leaves access active. |
| Who owns task changes? | Members create work. Creators can edit and reassign their items. Assignees update progress. Team review allows manager overrides. In independent projects, manager status alone grants no task edit rights. |
| Who can split a task? | The parent creator can add or detach children. Team review also permits the project manager to do so. A child has its own owner and due time. Nesting stops at one level. |
| What happens on approved removal? | The transfer updates unfinished rows, including children, increments versions and resets reminder state. Deadlines and completed history stay intact. |
| What if the manager leaves? | A recorded admin handover transfers ownership. Suspension of an owner requires an explicit takeover. |

## Reads, retries and concurrent changes

- `GET /api/state` selects the workspace for the authenticated viewer. Board lanes, task lists, timeline and archive support partial reads. `GET /api/tasks/{tid}/focus` loads task context. The API checks access even if the viewer has a saved link.
- PostgreSQL maintains `task_stage_totals` in the same transaction as the task update. The board can show a total before fetching every lane page. Filtering changes the visible set. Clear filters before comparing full-project progress.
- A status PATCH requires the task version and an operation key of 12–64 letters, digits, underscores or hyphens. Retry a lost response with the same key and payload. A reused key with a different payload returns 409. For a stale version, reload, review the new state and issue a fresh change.
- On PostgreSQL, `begin_command` takes a transaction-scoped advisory lock per actor before reading receipts. Project and task locks protect shared edits. Receipts are scoped to the actor. Receipts exclude settings, provider tests and AI calls. Check the outcome before retrying a provider request.
- Local tabs use authenticated long polling. Visible hosted tabs check the revision periodically. A revision check alone does not prolong a login.

## What happens after a deadline

`Task.wake` marks the next check. A worker scans up to 25 due IDs and rechecks each row under a lock that skips competing workers. Completed or archived work stops scheduling. In **Independent tasks**, an unfinished task qualifies only after its deadline. The scheduled notice key includes task, assignee and deadline revision. Retries reuse that key.

In **Team review**, defaults in [Config](../models.py) are a warning 24 hours before the deadline, overdue reminders every 24 hours and escalation after 72 hours. Admin settings can change these values.

For a Monday 10:00 deadline under those defaults, the first warning is due Sunday at 10:00. An open task becomes eligible for its first overdue notice Monday at 10:00 and escalation Thursday at 10:00. Worker availability affects actual delivery. The manager and assignee can be the same person, in which case simultaneous notices can be combined.

`send` records a mail job. `claim` checks the current task, owner, deadline, recipient and membership, then leases eligible work for 90 seconds. `dispatch` contacts the provider outside the transaction. The worker discards stale jobs before claiming them. Failures back off from five minutes to an hour with a limit of eight attempts. Provider idempotency keys reduce duplicate sends if a process crashes after submission. Check provider acceptance, delivery receipts and the recipient's inbox separately.

## Astra and contract changes

Astra selects project context for the requested mode. Plan returns suggestions you can edit. Check the selected project, assignee and deadline before applying a plan. The provider sees the submitted context and may charge for the request. Keep credentials server-side. [Astra tests](../test_astra.py) cover behavior independently of the browser.

After editing a request or response model, regenerate the client contract from the repository root and inspect the diff.

```sh
npm ci --prefix tools/contracts
.venv/bin/python tools/generate_contracts.py
git diff -- src/api.generated.ts
npm run build
.venv/bin/python -m pytest -q
```

For changes affecting locking, totals or grants, also use a disposable PostgreSQL database and the [release checks](deployment.md). SQLite tests alone cannot verify those paths.
