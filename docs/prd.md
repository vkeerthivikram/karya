# Karya product requirements

**21 December update.** Team review remains the default. [Independent tasks](operational-requirements.md) adds separate parent closure, creator and assignee permissions, weekly completion history and overdue delivery tracking. Use [the acceptance matrix](test-plan.md) for these rules. The original requirements below describe Team review.

[README](../README.md) · [Development and release history](sdlc.md) · [Demo](demo.md)

**Baseline** — 20 December 2026, [159ff5d](https://github.com/vkeerthivikram/karya/commit/159ff5d). This retrospective PRD combines the original task-management brief with the scope delivered by this release. The acceptance checks describe expected behavior. The [evidence record](sdlc.md#verification-by-requirement) identifies which checks ran and where.

## Product decision

A team needs to know who owes the next action, when it is due and who takes over if someone leaves. A single completion checkbox loses that distinction when one person prepares work and another accepts it. Karya gives each deliverable its own owner and deadline, keeps final review with the parent task and escalates unresolved delays to the project manager.

**The primary success case** is a manager assigning a review, a teammate finishing a separately due subtask, and the reviewer deliberately closing the parent. If the teammate loses access first, the manager inherits the open work with its original deadline. A saved link and a queued reminder must both respect the change.

## People and authority

| Person | Decision they need to make | Boundary |
| --- | --- | --- |
| Administrator | Who may use the workspace, manage projects or join a team? | Account approval and project membership are separate. An approval record alone grants no project access. |
| Project manager | Who owns each deliverable and which delays need intervention? | Creates and manages own projects. Requests membership changes for admin review. |
| Employee or member | What should I do next and what can I close? | Creates and assigns work within joined projects. Creators edit their items. Assignees report progress. |

Creator and assignee are relationships to a task. An assignment alone does not grant permission to edit the deadline or manage the team.

## Core requirements and acceptance checks

| ID | Requirement | Observable acceptance check |
| --- | --- | --- |
| R1 | Verify identity and gate admission | A new user verifies email and enrolls an authenticator. A pending account cannot read project work. After account approval, a private project link still fails until membership is granted. |
| R2 | Govern project access | A designated manager creates a project and requests an addition. The manager cannot approve it. Admin approval unlocks the board. A pending removal leaves access intact. Rejection leaves membership unchanged. |
| R3 | Assign independent work | Create a task with an assignee and deadline. The parent creator or manager adds a child for another member with a different deadline. Reload and verify both owners and dates. Reject a third level. |
| R4 | Preserve review and dependencies | Refuse completion with an unfinished child or unmet prerequisite. Finishing the last child leaves the parent open for explicit review. Detaching a child preserves its owner as standalone work. |
| R5 | Act on deadlines | Accept past due dates. With defaults, create a task four days overdue and run two checks. Expect one overdue notice and one escalation for distinct recipients. A second immediate manual reminder returns 429. Completion clears the next wake. |
| R6 | Transfer responsibility safely | Approve removal while a member owns open work and a completed item. Transfer open tasks and subtasks to the manager, preserve deadlines and completed history, deny fresh reads via saved links and suppress stale queued mail. |

### Deadline example

For an open task due Monday at 10:00, default eligibility begins Sunday at 10:00 for the warning and Monday at 10:00 for overdue mail. Overdue notices recur every 24 hours. On Thursday at 10:00 the manager becomes eligible for escalation. A late worker evaluates the current stage and skips missed intervals. The same recipient can receive a combined notice. Administrators can adjust timing. Creators and managers can send manual reminders subject to a default 60-minute cooldown.

Completion and archive stop scheduling. Before claiming a message, the worker checks ownership, membership, deadline and status again. A scheduled job, provider acceptance and inbox arrival are three different observations. A message already sent cannot be recalled.

## Additional scope delivered

| ID | Capability | Observable acceptance check |
| --- | --- | --- |
| R7 | Role-specific Home | Admins reach the review queue. Managers can open workload and deadline details. Employees can open their own Underway list. With filters cleared, each count must reconcile with the corresponding visible records. |
| R8 | Planning and collaboration | Find the same task through Board, List and a direct link. Inspect dates in Calendar and Timeline. Mention a teammate and follow the Inbox link. Archive and restore without losing discussion. Distinguish completion events from unique tasks in Analytics. |
| R9 | Reliable edits | A stale version returns 409 without overwriting the winner. Retrying a supported command with the same operation key and payload creates one result. An invalid bulk change rolls back the batch. |
| R10 | Optional Astra assistance | Summaries and risks use authorized project context. Completed prerequisites must not appear as active blockers. A plan remains editable until explicitly applied. Without a provider the core assignment flow still works. |

## Quality and boundaries

- **Access and recovery.** Enforce permissions at the API for direct links, search and subsequent pages. Revoked sessions must fail on the next authenticated read. Previously displayed content may remain visible offline. Keep provider credentials server-side.
- **Usability.** Support keyboard navigation, narrow screens and reduced motion. Show confirmed changes after a successful save. A conflict must give the user a way to reload and review.
- **Scale.** Page large collections and preserve accurate totals. Compare route content, action latency and slow samples separately on matched fixtures. Historical local timings are not a hosted service guarantee.
- **Limits.** One child level and one blocking dependency per task. Recurrence supports 1, 7, 14 or 30 days. Up to ten attachments of 1 MiB each per task. Downloads have no malware scanning. Saved views and favourites are device-local.
- **Outside the release.** Arbitrarily nested work, autonomous AI approval and guaranteed inbox arrival at an exact minute are outside scope.

## How to judge success

Use a controlled three-person project and record the release, environment and result for each check. For access changes, count successful unauthorized reads and open items left with the removed owner. Both counts must be zero. For reminders, compare eligible task and recipient pairs with observed messages and inspect missing or duplicate deliveries. For review, attempt early closure and verify the final state after reload. For Home, compare each selected count with the task IDs returned under the same filters.

These are release checks. No adoption rate, reduction in overdue work or production latency target has been established from these tests. The next product decision is whether the new Home reliably points each role to the correct work in production.
