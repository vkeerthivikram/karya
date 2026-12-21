# Operational task management

[Implementation decisions](design.md) · [FR-01 through FR-10 tests](test-plan.md) · [Release evidence](verification.md)

This specification covers the independent workflow. The [earlier product record](prd.md) describes team review. Both use the same board, drawer, collaboration and accounts.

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

- **My work** uses current assignment for current tasks and assignment at completion for history. **Work I manage** uses task creator. Both require active project membership and exclude archived work. A parent and its children are distinct records.
- **Completed** means currently Done. **Completed this week** uses Monday midnight through the following Monday, end exclusive. Each of six bars represents one business week. The business timezone defaults to Asia/Kolkata. Due-date filters include both calendar dates. Overdue means incomplete and due strictly before the current instant. Next 7 days covers the rolling 168 hours starting at the reported instant.
- **Delivery desk** shows active accounts and job states. Seven daily bars count attempt outcomes including retries. These are attempts, so repeated failures may appear on multiple days. Sent means transport acceptance. A worker check older than five minutes is flagged.
- **Home** retains the team overview, personal planner or admin review queue. Recent activity on Home counts events and is intentionally distinct from weekly reports.

## Scope decisions

Approved project membership grants shared board visibility. Someone outside the project cannot open its tasks even by ID. The independent workflow restricts edits to relationships with the work. It does not make tasks private from fellow project members. Removing access transfers open assignments to the manager. Team review remains the default for compatibility, with review gates, escalation and recurring notices. The [demo](demo.md) explicitly selects independent behavior.
