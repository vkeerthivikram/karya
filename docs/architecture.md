# Karya architecture

[README](../README.md) · [Infrastructure](infra.md) · [Release runbook](deployment.md) · [Operations](operations.md)

Karya uses one React client and one FastAPI application. PostgreSQL holds the workspace, session records and pending mail. The API handles both browser commands and authenticated worker callbacks. Local development swaps the identity provider, static file server and wake-up mechanism while keeping the task rules in the same Python modules.

![React uses Firebase Auth and Hosting. Cloud Run handles API calls and reminder callbacks, stores data in Neon and calls Resend and the configured AI provider.](diagrams/architecture.png)

[Full-size image](diagrams/architecture.png) · [Editable Excalidraw file](diagrams/architecture.excalidraw)

## Start with a task

Follow the [recorded release review](media/karya.webm). Asha owns the completed child. Noor owns the overdue parent. Closing the parent is a separate decision, even when the child count reads 1/1.

![Noor closes a task. FastAPI checks its version and operation key, then commits, replays a saved result or rejects a conflict. Reloading fetches visible work.](diagrams/task-update.png)

[Full-size image](diagrams/task-update.png) · [Editable Excalidraw file](diagrams/task-update.excalidraw)

The diagram shows the PostgreSQL write path. The recording uses SQLite for portability. A reload tests persistence across browser reads. It cannot demonstrate PostgreSQL locking or a hosted worker.

## Code map

| Responsibility | Start here | Follow the call |
| --- | --- | --- |
| Navigation and state | [routes.tsx](../src/routes.tsx), [app.tsx](../src/app.tsx) | Resolve workspace, project or task URL and select the view |
| HTTP and types | [client.tsx](../src/client.tsx), [contracts.py](../contracts.py) | Request headers, typed response shapes and [generated types](../src/api.generated.ts) |
| Identity and policy | [main.py](../main.py), [workstation.py](../workstation.py) | Session lookup, access checks, command routing and local authentication |
| Reads and writes | [commands.py](../commands.py), [models.py](../models.py) | Board lanes, list windows, receipts and persistent entities |
| Supporting features | [collaboration.py](../collaboration.py), [reports.py](../reports.py) | Task discussion and reporting logic |
| External services | [delivery.py](../delivery.py), [ai.py](../ai.py) | Reminder scheduling, transport and model adapters |
| Schema evolution | [migrations](../migrations/versions), [provision_db.py](../provision_db.py) | Upgrade order and permissions for the runtime login |

## Identity and visibility

Hosted sign-in exchanges a recent Firebase ID token with verified email and TOTP evidence at `POST /api/session`. The client then signs out of Firebase. The workstation verifies password and authenticator locally. Both paths issue a session with a stored token digest. The hosted `__session` cookie is HttpOnly, Secure, SameSite Strict and scoped to `/api`. Browser API calls use the same origin and the `X-Karya` header.

The normal lifetime is seven days. Renewal and fresh authentication serve different purposes. A privileged change can return 428 after five minutes even in an active session. The client prompts for MFA on the same account and retries once. Revocation stops subsequent authenticated reads. It cannot erase an already rendered offline view.

| Decision | Rule |
| --- | --- |
| Can a new account see project work? | Pending accounts see their status. Active accounts need project membership for ordinary project access. |
| Who can create a project? | An administrator designates a manager. The manager creates and owns projects. |
| Who controls membership? | Managers request additions or removals. Admins accept or reject them. A pending removal leaves access active. |
| Who owns task changes? | Members create work. Creators can edit and reassign their items. Assignees update progress. Managers manage work in their projects. |
| Who can split a task? | The parent creator or manager can add or detach children. A child has its own owner and due time. Nesting stops at one level. |
| What happens on approved removal? | The transfer updates unfinished rows, including children, increments versions and resets reminder state. Deadlines and completed history stay intact. |
| What if the manager leaves? | A recorded admin handover transfers ownership. Suspension of an owner requires an explicit takeover. |

## Reads, retries and concurrent changes

- **Scope before rendering.** `GET /api/state` selects the workspace for the authenticated viewer. Board lanes, task lists, timeline and archive support partial reads. `GET /api/tasks/{tid}/focus` loads task context. A URL or a cached link conveys no permission.
- **Keep totals independent of loaded cards.** PostgreSQL maintains `task_stage_totals` in the task transaction. The board can show a total before fetching every lane page. Filtering changes the visible set. Clear filters before comparing full-project progress.
- **Distinguish a retry from a new edit.** Status PATCH requires the task version and an operation key of 12–64 letters, digits, underscores or hyphens. Retry a lost response with the same key and payload. A reused key with a different payload returns 409. For a stale version, reload, review the new state and issue a fresh change.
- **Serialize competing writes.** On PostgreSQL, `begin_command` takes a transaction-scoped advisory lock per actor before reading receipts. Project and task locks protect shared edits. Receipts are scoped to the actor. Settings, provider tests and AI calls are excluded, so avoid blindly retrying provider requests.
- **Refresh active views.** Local tabs use authenticated long polling. Visible hosted tabs check the revision periodically. A revision check alone does not prolong a login.

## What happens after a deadline

`Task.wake` marks the next check. A worker scans up to 25 due IDs and rechecks each row under a lock that skips competing workers. Completed or archived work stops scheduling. Defaults in [Config](../models.py) are a warning 24 hours before the deadline, overdue reminders every 24 hours and escalation after 72 hours. Admin settings can change these values.

For a Monday 10:00 deadline under those defaults, the first warning is due Sunday at 10:00. An open task becomes eligible for its first overdue notice Monday at 10:00 and escalation Thursday at 10:00. Worker availability affects actual delivery. The manager and assignee can be the same person, in which case simultaneous notices can be combined.

`send` records a mail job. `claim` checks the current task, owner, deadline, recipient and membership, then leases eligible work for 90 seconds. `dispatch` contacts the provider outside the transaction. A job that became stale before claim is discarded. Failures back off from five minutes to an hour with a limit of eight attempts. Provider idempotency keys reduce duplicate sends if a process crashes after submission. Acceptance, delivery receipts and inbox visibility are separate observations.

## Astra and contract changes

Astra selects project context for the requested mode. Search and Risks answer different questions from Plan, which returns editable suggestions. Check the selected project, assignee and deadline before applying a plan. Provider access can incur cost and expose submitted context. Keep credentials server-side. [Astra tests](../test_astra.py) cover behavior independently of the browser.

After editing a request or response model, regenerate the client contract from the repository root and inspect the diff.

```sh
npm ci --prefix tools/contracts
.venv/bin/python tools/generate_contracts.py
git diff -- src/api.generated.ts
npm run build
.venv/bin/python -m pytest -q
```

For changes affecting locking, totals or grants, also use a disposable PostgreSQL database and the [release checks](deployment.md). SQLite tests alone cannot verify those paths.
