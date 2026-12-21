# Operational task management

[Implementation decisions](design.md) · [FR-01 through FR-10 tests](test-plan.md) · [Release evidence](verification.md)

The task rules below cover **Independent tasks**. The dashboard reports and Delivery desk support both workflows. The [earlier product record](prd.md) describes **Team review**. Both use the same board, drawer, collaboration and accounts.

## People and acceptance criteria

| ID | User outcome | Acceptance check |
|---|---|---|
| FR-01 | Inspect a number and act on its records | Each My work, Work I manage and Delivery desk metric opens its records, including zero. Match total and IDs across 25-row pages. Keep scope, metric, range and filters in the URL. Open a task, change it and return to refreshed totals. |
| FR-02 | Use one set of task screens | Filter by current status, assignee where applicable and due dates. Show parent ID, title, assignee, status, due date and historical completion where applicable. Open the shared drawer for fields, children, authorized activity and reminders. Show loading, errors and empty results. |
| FR-03 | Work as both creator and assignee | Sign in with verified credentials. Switch between both scopes using the same account. Restrict Delivery desk to administrators. Sign out and verify that saved links cannot expose work. |
| FR-04 | Manage work without losing its history | As creator, create and edit the title, description, assignment and deadline. Reject archive while children remain attached and active. Archive children first. Keep archived records out of active work and reminder processing. |
| FR-05 | Update progress | Creator and assignee can move among To do, In progress and Done and reopen work. Keep actor and time. An administrator role alone grants no task editing authority. |
| FR-06 | Delegate one level | Create a parent and two separately assigned children. Each counts individually. Show child progress. Allow closing the parent while work continues on its children in independent mode. Reject grandchildren. |
| FR-07 | Compare weeks accurately | Record UTC instants. In the business calendar count a task once per week using its last completion in that week. Reopening keeps history and changes current status. |
| FR-08 | Operate the workspace | Manage roles, suspend access, transfer open work, inspect failed mail, retry exhausted deliveries and inspect worker health. Require fresh authentication for sensitive actions. |
| FR-09 | Send one overdue notice | In independent mode, no advance mail. Queue once per task, recipient and deadline revision. Require an overdue item for manual sends, honor command receipts and cooldown. Check eligibility at claim time. |
| FR-10 | Recover after transport failures | Record attempts and state changes. Recover expired leases. Back off, exhaust after eight consecutive failures, support administrator retry and cancel obsolete work with a reason. |

## Dashboard definitions

- **My work** uses current assignment for current tasks and assignment at completion for history. **Work I manage** counts tasks you created. Both require active project membership and exclude archived work. A parent and its children are distinct records. A weekly row shows the current status and assignee, even when the recorded assignee at completion was different.
- **Completed** means currently Done. **Completed this week** counts completions from midnight on Monday up to, but excluding, midnight the following Monday. Each of six bars represents one business week. The business timezone defaults to Asia/Kolkata.
- Due-date filters include both calendar dates. Overdue means incomplete and due strictly before the current instant. Next 7 days covers the rolling 168 hours starting at the reported instant.
- **Delivery desk** shows active accounts and job states. Each of the seven daily bars counts every attempt, including retries. One message can appear on several days. Sent means transport acceptance. The desk flags worker checks older than five minutes.
- **Home** retains the team overview, personal planner or admin review queue. Recent activity on Home counts events and is intentionally distinct from weekly reports.

## Scope decisions

Team review gives active members a shared board. In an independent project, a member sees tasks they created or currently own. The server applies that rule separately to each subtask. A child may carry a parent ID even when the parent's title and details are unavailable. Managers and administrators need the same task relationship to see those details. See [read filtering](../visibility.py) and the [cross-assignment test](../tests/test_delivery_brief.py).

Removing access transfers open assignments to the manager. Team review remains the default for compatibility, with review gates, escalation and recurring notices. The [briefing](demo.md#defence-presentation) uses independent tasks. The [launch rehearsal](demo.md#seven-minute-walkthrough) uses Team review.
