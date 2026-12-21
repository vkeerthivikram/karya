# Karya workflow guide

Follow a task from [creation](#create-a-task) through [review](#team-review-sign-off) and [weekly reporting](#weekly-completions). For a missing reminder, start with the [delivery desk](#delivery-desk-recovery). Check [roles and permissions](rbac.md) when a teammate sees different results.

Each diagram reads from left to right. The purple question leads to **Yes** above or **No** below. Each PNG contains an editable Excalidraw scene. Download the original PNG or the linked source file and open it in Excalidraw. When changing a diagram, export the PNG with **Embed scene** enabled and keep both files together.

## Find a flow

| Area | Flows |
| --- | --- |
| [Identity and sessions](#identity-and-sessions) | [Hosted registration](#hosted-registration) · [Hosted sign-in](#hosted-sign-in) · [First local administrator](#first-local-administrator) · [Local registration](#local-registration) · [Local sign-in](#local-sign-in) · [Local password reset](#local-password-reset) · [Authenticator replacement](#authenticator-replacement) · [Session renewal and revocation](#session-renewal-and-revocation) |
| [Administration and projects](#administration-and-projects) | [Account approval](#account-approval) · [Suspension and departure](#suspension-and-departure) · [Project creation](#project-creation) · [Project settings](#project-settings) · [Project archive and restore](#project-archive-and-restore) · [Add a teammate](#add-a-teammate) · [Remove a teammate](#remove-a-teammate) · [Project handover](#project-handover) |
| [Workspace and reports](#workspace-and-reports) | [Workspace refresh](#workspace-refresh) · [Home and personal tasks](#home-and-personal-tasks) · [Report drill-down](#report-drill-down) · [Weekly completions](#weekly-completions) · [Quick Open and saved links](#quick-open-and-saved-links) · [Board and List](#board-and-list) · [Calendar and timeline](#calendar-and-timeline) · [Project analytics](#project-analytics) · [Profile and Inbox](#profile-and-inbox) · [Audit and operations](#audit-and-operations) |
| [Task lifecycle](#task-lifecycle) | [Create a task](#create-a-task) · [Edit a task](#edit-a-task) · [Reassign work](#reassign-work) · [Duplicate work](#duplicate-work) · [Task templates](#task-templates) · [Create a subtask](#create-a-subtask) · [Detach a subtask](#detach-a-subtask) · [Set a prerequisite](#set-a-prerequisite) · [Reorder a board lane](#reorder-a-board-lane) · [Change task status](#change-task-status) · [Team review sign-off](#team-review-sign-off) · [Independent completion](#independent-completion) · [Reopen completed work](#reopen-completed-work) · [Recurring tasks](#recurring-tasks) · [Bulk changes](#bulk-changes) · [Archive or trash](#archive-or-trash) · [Restore a task](#restore-a-task) · [Discussion and replies](#discussion-and-replies) · [File attachments](#file-attachments) · [Retry a task update](#retry-a-task-update) |
| [Assistant](#assistant) | [Configure and test AI](#configure-and-test-ai) · [Ask and search](#ask-and-search) · [Summaries and risks](#summaries-and-risks) · [Assignment and drafting](#assignment-and-drafting) · [Review an AI plan](#review-an-ai-plan) |
| [Reminders and delivery](#reminders-and-delivery) | [Configure email](#configure-email) · [Team review reminders](#team-review-reminders) · [Manager escalation](#manager-escalation) · [Independent overdue notice](#independent-overdue-notice) · [Manual reminder](#manual-reminder) · [Cancel stale mail](#cancel-stale-mail) · [Worker and delivery lease](#worker-and-delivery-lease) · [Automatic retries](#automatic-retries) · [Delivery desk recovery](#delivery-desk-recovery) · [Provider receipts](#provider-receipts) |
| [Operations and recovery](#operations-and-recovery) | [Health and missed work](#health-and-missed-work) · [Local backup and restore](#local-backup-and-restore) · [Release verification](#release-verification) · [Production rollout](#production-rollout) · [Release recovery](#release-recovery) |

[Command reference](#command-reference) · [Architecture](architecture.md) · [Acceptance tests](test-plan.md) · [Operations](operations.md)

## Identity and sessions

### Hosted registration

Use `/register` for email registration. Firebase handles verification and password reset by email. Google sign-in also requires a verified account and second factor.

![Choose email or Google → Verify email. Authenticator enrolled? Yes → Sign in with a fresh code. No → Enroll and sign in again.](diagrams/flows/hosted-registration.png)

[01 · Editable Excalidraw](diagrams/flows/hosted-registration.excalidraw) · [Full-size PNG](diagrams/flows/hosted-registration.png) · [src/login.tsx](../src/login.tsx) · [All flows](#find-a-flow)

### Hosted sign-in

The client reads `/api/config` and exchanges the ID token at `/api/session`. A new user waits for approval unless they are the configured bootstrap administrator.

![Open /login → Complete Firebase challenge. Token accepted? Yes → Issue session cookie. No → Return to sign-in.](diagrams/flows/hosted-sign-in.png)

[02 · Editable Excalidraw](diagrams/flows/hosted-sign-in.excalidraw) · [Full-size PNG](diagrams/flows/hosted-sign-in.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### First local administrator

GET `/api/local/setup` checks initialization. POST `/api/local/setup` starts enrollment. Resume interrupted setup with the original email and password.

![Open local setup → Set credentials. First account setup valid? Yes → Pair authenticator and log in. No → Resume setup or sign in.](diagrams/flows/first-local-administrator.png)

[03 · Editable Excalidraw](diagrams/flows/first-local-administrator.excalidraw) · [Full-size PNG](diagrams/flows/first-local-administrator.png) · [workstation.py](../workstation.py) · [All flows](#find-a-flow)

### Local registration

After mail setup, `/api/local/register` sends a verification code. Use `/api/local/resend` after the cooldown. Finish through `/api/local/login` and wait for approval.

![Submit registration → Enter emailed code. Code current and valid? Yes → Pair authenticator. No → Request a fresh code.](diagrams/flows/local-registration.png)

[04 · Editable Excalidraw](diagrams/flows/local-registration.excalidraw) · [Full-size PNG](diagrams/flows/local-registration.png) · [workstation.py](../workstation.py) · [All flows](#find-a-flow)

### Local sign-in

Local login rejects reused time steps. Five failed attempts trigger a five-minute lock. A pending account can check its approval state.

![Enter credentials → Enter current code. Valid and unused? Yes → Start local session. No → Wait for a new code or lock expiry.](diagrams/flows/local-sign-in.png)

[05 · Editable Excalidraw](diagrams/flows/local-sign-in.excalidraw) · [Full-size PNG](diagrams/flows/local-sign-in.png) · [workstation.py](../workstation.py) · [All flows](#find-a-flow)

### Local password reset

Generate single-use codes through `/api/local/recovery-codes` while signed in. Reset consumes one code and requires the current authenticator.

![Choose new password → Supply recovery and TOTP codes. Both accepted? Yes → Replace password and sessions. No → Keep existing credentials.](diagrams/flows/local-password-reset.png)

[06 · Editable Excalidraw](diagrams/flows/local-password-reset.excalidraw) · [Full-size PNG](diagrams/flows/local-password-reset.png) · [workstation.py](../workstation.py) · [All flows](#find-a-flow)

### Authenticator replacement

Complete the replacement challenge within five minutes. Success consumes the recovery code and removes old sessions.

![Enter password and recovery code → Pair new authenticator. Challenge and code valid? Yes → Replace factor and sessions. No → Restart pairing.](diagrams/flows/authenticator-replacement.png)

[07 · Editable Excalidraw](diagrams/flows/authenticator-replacement.excalidraw) · [Full-size PNG](diagrams/flows/authenticator-replacement.png) · [workstation.py](../workstation.py) · [All flows](#find-a-flow)

### Session renewal and revocation

Use `/api/sessions` to inspect devices, `/api/sessions/revoke/{target}` to revoke one and `/api/logout` to exit. Renewal uses `/api/renew`. Sensitive writes can require fresh confirmation with HTTP 428.

![Open a session → Check expiry and revocation. Still authorized? Yes → Continue or renew. No → Sign in again.](diagrams/flows/session-renewal-and-revocation.png)

[08 · Editable Excalidraw](diagrams/flows/session-renewal-and-revocation.excalidraw) · [Full-size PNG](diagrams/flows/session-renewal-and-revocation.png) · [main.py](../main.py) · [All flows](#find-a-flow)

## Administration and projects

### Account approval

An admin uses `role` to activate a pending employee or manager. Only an existing member or manager can become an administrator. A role alone grants no project membership.

![Open Approvals → Select another user. Role change allowed? Yes → Apply role and reload. No → Resolve role restrictions.](diagrams/flows/account-approval.png)

[09 · Editable Excalidraw](diagrams/flows/account-approval.excalidraw) · [Full-size PNG](diagrams/flows/account-approval.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Suspension and departure

For a departing manager, an administrator can take over during suspension. Unfinished assignments transfer to the responsible project manager. Reactivation requires checking membership again.

![Select account → Review managed projects. Ownership resolved? Yes → Revoke sessions and memberships. No → Transfer projects first.](diagrams/flows/suspension-and-departure.png)

[10 · Editable Excalidraw](diagrams/flows/suspension-and-departure.excalidraw) · [Full-size PNG](diagrams/flows/suspension-and-departure.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Project creation

The `project` command makes the creator project manager. Choose Team review for shared work or Independent tasks for creator and assignee access.

![Open Projects → Name project and choose workflow. Manager role and valid title? Yes → Create project and membership. No → Correct title or role.](diagrams/flows/project-creation.png)

[11 · Editable Excalidraw](diagrams/flows/project-creation.excalidraw) · [Full-size PNG](diagrams/flows/project-creation.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Project settings

Use `project-edit` for up to four extra stages. Switching the access model changes task visibility and cancels obsolete jobs. Review the effect on existing members before switching.

![Open Team → Edit dates, stages or milestones. Stages valid and unused if removed? Yes → Save workflow. No → Move tasks or rename stages.](diagrams/flows/project-settings.png)

[12 · Editable Excalidraw](diagrams/flows/project-settings.excalidraw) · [Full-size PNG](diagrams/flows/project-settings.png) · [collaboration.py](../collaboration.py) · [All flows](#find-a-flow)

### Project archive and restore

Archive through project settings. Restoring a project preserves individual task archive states. Check active work separately after restoration.

![Choose archive or restore → Check project manager. Archiving? Yes → Stop normal work and reminders. No → Restore project and review deadlines.](diagrams/flows/project-archive-and-restore.png)

[13 · Editable Excalidraw](diagrams/flows/project-archive-and-restore.excalidraw) · [Full-size PNG](diagrams/flows/project-archive-and-restore.png) · [collaboration.py](../collaboration.py) · [All flows](#find-a-flow)

### Add a teammate

Use `request` under Team and `approve` under Approvals. A pending addition grants no access. Independent tasks still require a creator or assignee relationship.

![Manager requests addition → Admin reviews request. Accepted? Yes → Activate membership. No → Leave access unchanged.](diagrams/flows/add-a-teammate.png)

[14 · Editable Excalidraw](diagrams/flows/add-a-teammate.excalidraw) · [Full-size PNG](diagrams/flows/add-a-teammate.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Remove a teammate

Approval transfers unfinished assignments and cancels their stale jobs. Check both parent and child links after removal. The current project manager must hand over first.

![Request removal → Keep access pending review. Accepted? Yes → Transfer open work and revoke access. No → Keep membership.](diagrams/flows/remove-a-teammate.png)

[15 · Editable Excalidraw](diagrams/flows/remove-a-teammate.excalidraw) · [Full-size PNG](diagrams/flows/remove-a-teammate.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Project handover

An admin can take over directly. An admin managing the project can use `handover` to select an active manager with no pending request. The outgoing manager loses project membership.

![Open Ownership → Confirm admin identity. Valid takeover or successor? Yes → Transfer work and management. No → Resolve membership first.](diagrams/flows/project-handover.png)

[16 · Editable Excalidraw](diagrams/flows/project-handover.excalidraw) · [Full-size PNG](diagrams/flows/project-handover.png) · [main.py](../main.py) · [All flows](#find-a-flow)

## Workspace and reports

### Workspace refresh

The client uses `/api/state` and `/api/version`. Local sessions can receive `/api/local/updates`. A changed revision triggers a fresh view subject to current permissions.

![Open a route → Compare revision. Workspace changed? Yes → Fetch visible state. No → Keep current view.](diagrams/flows/workspace-refresh.png)

[17 · Editable Excalidraw](diagrams/flows/workspace-refresh.excalidraw) · [Full-size PNG](diagrams/flows/workspace-refresh.png) · [src/app.tsx](../src/app.tsx) · [All flows](#find-a-flow)

### Home and personal tasks

My tasks lists personal work. On Home, Work I manage follows creator identity. The administrator also has operational cards. Open a task to inspect its current status.

![Open Dashboard → Choose work scope. My work? Yes → Show assigned tasks. No → Show work I created.](diagrams/flows/home-and-personal-tasks.png)

[18 · Editable Excalidraw](diagrams/flows/home-and-personal-tasks.excalidraw) · [Full-size PNG](diagrams/flows/home-and-personal-tasks.png) · [insights.py](../insights.py) · [All flows](#find-a-flow)

### Report drill-down

GET `/api/insights` uses the selected metric and period. Compare the card with all pages. Open a record and return to refresh the count.

![Select a card or bar → Apply dates and filters. Any matching rows? Yes → Page through 25 at a time. No → Show empty results.](diagrams/flows/report-drill-down.png)

[19 · Editable Excalidraw](diagrams/flows/report-drill-down.excalidraw) · [Full-size PNG](diagrams/flows/report-drill-down.png) · [insights.py](../insights.py) · [All flows](#find-a-flow)

### Weekly completions

Reopening changes current totals while preserving completion history. The business timezone defaults to Asia/Kolkata. A later reassignment does not rewrite the completion snapshot.

![Mark work Done → Record assignee and time. More than one completion this week? Yes → Use latest in week. No → Use single snapshot.](diagrams/flows/weekly-completions.png)

[20 · Editable Excalidraw](diagrams/flows/weekly-completions.excalidraw) · [Full-size PNG](diagrams/flows/weekly-completions.png) · [insights.py](../insights.py) · [All flows](#find-a-flow)

### Quick Open and saved links

POST `/api/quick` searches visible work. GET `/api/tasks/{tid}` and `/api/tasks/{tid}/focus` recheck access. An independent child can show a parent ID while the parent title stays hidden.

![Search or follow link → Check project and task access. Visible to viewer? Yes → Open focused task. No → Omit hit or return 404.](diagrams/flows/quick-open-and-saved-links.png)

[21 · Editable Excalidraw](diagrams/flows/quick-open-and-saved-links.excalidraw) · [Full-size PNG](diagrams/flows/quick-open-and-saved-links.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Board and List

Board uses `/api/boards/{pid}/lane`. List uses `/api/tasks`. Open a card for details or select multiple visible rows for a bulk change.

![Choose a project → Filter tasks or lane. More results? Yes → Load next page. No → Show final or empty view.](diagrams/flows/board-and-list.png)

[22 · Editable Excalidraw](diagrams/flows/board-and-list.excalidraw) · [Full-size PNG](diagrams/flows/board-and-list.png) · [src/app.tsx](../src/app.tsx) · [All flows](#find-a-flow)

### Calendar and timeline

Personal dates use the browser clock. Project calendar and timeline use `/api/projects/{pid}/dates` and `/api/projects/{pid}/timeline`. Select a visible item to inspect its task.

![Open All dates or project → Choose time window. Timeline view? Yes → Show spans and milestones. No → Show calendar deadlines.](diagrams/flows/calendar-and-timeline.png)

[23 · Editable Excalidraw](diagrams/flows/calendar-and-timeline.excalidraw) · [Full-size PNG](diagrams/flows/calendar-and-timeline.png) · [src/app.tsx](../src/app.tsx) · [All flows](#find-a-flow)

### Project analytics

Project analytics follows visible work. A manager in Independent tasks may see fewer tasks than the whole project contains.

![Open Analytics → Review visible tasks. Any visible work? Yes → Inspect progress and workload. No → Check scope and membership.](diagrams/flows/project-analytics.png)

[24 · Editable Excalidraw](diagrams/flows/project-analytics.excalidraw) · [Full-size PNG](diagrams/flows/project-analytics.png) · [src/Views.tsx](../src/Views.tsx) · [All flows](#find-a-flow)

### Profile and Inbox

The `profile` command saves name, capacity and all, mentions or none. The `read` command caps the read position at the current workspace revision.

![Open Settings → Save notification preference. Unread activity? Yes → Review Inbox and mark read. No → Keep current read position.](diagrams/flows/profile-and-inbox.png)

[25 · Editable Excalidraw](diagrams/flows/profile-and-inbox.excalidraw) · [Full-size PNG](diagrams/flows/profile-and-inbox.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Audit and operations

The Audit log records actions. Administrators can inspect `/api/operations` and the operations scope of `/api/insights`. Delivery metadata does not grant access to task content.

![Open admin settings → Inspect audit events. Delivery issue? Yes → Check worker and job history. No → Review account or project changes.](diagrams/flows/audit-and-operations.png)

[26 · Editable Excalidraw](diagrams/flows/audit-and-operations.excalidraw) · [Full-size PNG](diagrams/flows/audit-and-operations.png) · [main.py](../main.py) · [All flows](#find-a-flow)

## Task lifecycle

### Create a task

Use `/api/choices/{pid}` for project choices. The `create` command validates priority and rejects a start later than the deadline.

![Open New task → Set title, assignee and deadline. Active member and valid dates? Yes → Save and schedule checks. No → Correct fields.](diagrams/flows/create-a-task.png)

[27 · Editable Excalidraw](diagrams/flows/create-a-task.excalidraw) · [Full-size PNG](diagrams/flows/create-a-task.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Edit a task

The creator or Team review project manager can `edit` details. A changed due date increments the deadline revision even if it returns to a previous value.

![Open task details → Submit changes and version. Allowed and current? Yes → Save and advance version. No → Refresh or check permissions.](diagrams/flows/edit-a-task.png)

[28 · Editable Excalidraw](diagrams/flows/edit-a-task.excalidraw) · [Full-size PNG](diagrams/flows/edit-a-task.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Reassign work

Reassignment cancels obsolete mail. An independent task disappears for the previous assignee unless they created it. An assignment to another person records an assignment event.

![Choose new owner → Check edit permission. New assignee active? Yes → Move work and reset reminders. No → Keep original owner.](diagrams/flows/reassign-work.png)

[29 · Editable Excalidraw](diagrams/flows/reassign-work.excalidraw) · [Full-size PNG](diagrams/flows/reassign-work.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Duplicate work

The `duplicate` command assigns the copy to the caller. The original keeps its owner and deadline.

![Select Duplicate → Choose new due date. Visible and active? Yes → Create copy for caller. No → Check access or restore first.](diagrams/flows/duplicate-work.png)

[30 · Editable Excalidraw](diagrams/flows/duplicate-work.excalidraw) · [Full-size PNG](diagrams/flows/duplicate-work.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Task templates

Select Use template to copy title, description, priority, labels and custom fields. Choose an assignee and deadline before creating the task. The source remains unchanged.

![Offer as a template → Open new task form. Visible template available? Yes → Copy fields into draft. No → Start with blank fields.](diagrams/flows/task-templates.png)

[31 · Editable Excalidraw](diagrams/flows/task-templates.excalidraw) · [Full-size PNG](diagrams/flows/task-templates.png) · [src/app.tsx](../src/app.tsx) · [All flows](#find-a-flow)

### Create a subtask

Only a top-level task can have children. In Team review, reopen a completed parent first. An independent child can have a different audience from its parent.

![Open parent → Choose child assignee. Eligible parent and creator rights? Yes → Create linked child. No → Check parent and workflow.](diagrams/flows/create-a-subtask.png)

[32 · Editable Excalidraw](diagrams/flows/create-a-subtask.excalidraw) · [Full-size PNG](diagrams/flows/create-a-subtask.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Detach a subtask

The `detach` command preserves the task. It requires child access and parent creator rights or the Team review project manager override.

![Open linked child → Check parent authority. Can detach? Yes → Remove parent link. No → Ask parent creator.](diagrams/flows/detach-a-subtask.png)

[33 · Editable Excalidraw](diagrams/flows/detach-a-subtask.excalidraw) · [Full-size PNG](diagrams/flows/detach-a-subtask.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Set a prerequisite

Both workflows enforce explicit blockers. A task with an unfinished prerequisite cannot move to Done, even if it has no children.

![Choose blocker → Validate project and links. Valid without cycles? Yes → Save dependency. No → Choose a different task.](diagrams/flows/set-a-prerequisite.png)

[34 · Editable Excalidraw](diagrams/flows/set-a-prerequisite.excalidraw) · [Full-size PNG](diagrams/flows/set-a-prerequisite.png) · [collaboration.py](../collaboration.py) · [All flows](#find-a-flow)

### Reorder a board lane

The `order` command places the task before or after an active visible neighbor. Moving across stages uses a status change.

![Move a card → Pick position near another card. Same lane and valid anchor? Yes → Save new order. No → Reload lane and retry.](diagrams/flows/reorder-a-board-lane.png)

[35 · Editable Excalidraw](diagrams/flows/reorder-a-board-lane.excalidraw) · [Full-size PNG](diagrams/flows/reorder-a-board-lane.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Change task status

PATCH `/api/tasks/{tid}` requires an operation key. POST `/api/do/status` uses the same transition rules. The creator, assignee or Team review manager can act subject to completion checks.

![Select new stage → Check rights and task version. Stage and transition valid? Yes → Save and refresh task. No → Resolve conflict first.](diagrams/flows/change-task-status.png)

[36 · Editable Excalidraw](diagrams/flows/change-task-status.excalidraw) · [Full-size PNG](diagrams/flows/change-task-status.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Team review sign-off

When subtasks remain linked, only the parent assignee can sign off. A manager cannot override that review. Reopen the parent before changing a linked child.

![Close a parent → Check open children. All finished or detached? Yes → Check assignee and blocker. No → Finish or detach children.](diagrams/flows/team-review-sign-off.png)

[37 · Editable Excalidraw](diagrams/flows/team-review-sign-off.excalidraw) · [Full-size PNG](diagrams/flows/team-review-sign-off.png) · [collaboration.py](../collaboration.py) · [All flows](#find-a-flow)

### Independent completion

Independent tasks do not require parent sign-off. Closing a parent leaves its children in their existing stages. Project management alone confers no override.

![Creator or owner selects Done → Check prerequisite. Prerequisite satisfied or absent? Yes → Close even with open children. No → Finish prerequisite first.](diagrams/flows/independent-completion.png)

[38 · Editable Excalidraw](diagrams/flows/independent-completion.excalidraw) · [Full-size PNG](diagrams/flows/independent-completion.png) · [collaboration.py](../collaboration.py) · [All flows](#find-a-flow)

### Reopen completed work

Reopen completed dependents before their prerequisite. Team review also checks the parent. Earlier weekly completion records remain available.

![Choose active stage → Inspect linked work. Parent and dependents allow it? Yes → Reopen and keep history. No → Reopen conflicting work first.](diagrams/flows/reopen-completed-work.png)

[39 · Editable Excalidraw](diagrams/flows/reopen-completed-work.excalidraw) · [Full-size PNG](diagrams/flows/reopen-completed-work.png) · [collaboration.py](../collaboration.py) · [All flows](#find-a-flow)

### Recurring tasks

Completion creates a follow-up at a future interval. The deadline advances past missed intervals instead of creating a backlog of copies.

![Complete recurring task → Check next assignment. Assignee still active? Yes → Schedule next occurrence. No → Reassign before closing.](diagrams/flows/recurring-tasks.png)

[40 · Editable Excalidraw](diagrams/flows/recurring-tasks.excalidraw) · [Full-size PNG](diagrams/flows/recurring-tasks.png) · [collaboration.py](../collaboration.py) · [All flows](#find-a-flow)

### Bulk changes

Use `bulk` for status, assignment, priority, archive, trash or restore. Each item must pass the relevant checks. A failed batch does not partially apply.

![Select tasks → Choose batch action. Every row valid and current? Yes → Commit batch. No → Refresh selection and correct.](diagrams/flows/bulk-changes.png)

[41 · Editable Excalidraw](diagrams/flows/bulk-changes.excalidraw) · [Full-size PNG](diagrams/flows/bulk-changes.png) · [collaboration.py](../collaboration.py) · [All flows](#find-a-flow)

### Archive or trash

The `archive` and `trash` commands retain the record. Open the project Archive to page through saved items via `/api/projects/{pid}/archive`.

![Choose destination → Check linked work. Removal allowed? Yes → Hide task and stop jobs. No → Resolve remaining links.](diagrams/flows/archive-or-trash.png)

[42 · Editable Excalidraw](diagrams/flows/archive-or-trash.excalidraw) · [Full-size PNG](diagrams/flows/archive-or-trash.png) · [collaboration.py](../collaboration.py) · [All flows](#find-a-flow)

### Restore a task

The `restore` command checks parent availability and dependencies. Reopen a completed Team review parent first. Unfinished work resumes deadline checks.

![Select archived item → Recheck links. Parent and blocker valid? Yes → Restore to active views. No → Repair related work.](diagrams/flows/restore-a-task.png)

[43 · Editable Excalidraw](diagrams/flows/restore-a-task.excalidraw) · [Full-size PNG](diagrams/flows/restore-a-task.png) · [collaboration.py](../collaboration.py) · [All flows](#find-a-flow)

### Discussion and replies

GET `/api/notes/{tid}` loads the discussion. The `comment` command verifies that a reply belongs to this task and a named recipient is an active member.

![Open discussion → Write note or reply. Active task and valid reply? Yes → Save note and activity. No → Refresh or restore task.](diagrams/flows/discussion-and-replies.png)

[44 · Editable Excalidraw](diagrams/flows/discussion-and-replies.excalidraw) · [Full-size PNG](diagrams/flows/discussion-and-replies.png) · [collaboration.py](../collaboration.py) · [All flows](#find-a-flow)

### File attachments

Attach a supported document or image through the comment form. GET `/api/files/{nid}` checks access before returning the attachment.

![Attach file to note → Check name and payload. Accepted file? Yes → Save with note. No → Correct type or size.](diagrams/flows/file-attachments.png)

[45 · Editable Excalidraw](diagrams/flows/file-attachments.excalidraw) · [Full-size PNG](diagrams/flows/file-attachments.png) · [collaboration.py](../collaboration.py) · [All flows](#find-a-flow)

### Retry a task update

Reuse a key only for the same operation. A stale version returns HTTP 409. Refresh the task and review newer edits before submitting a different change.

![Response lost → Retry same operation key. Saved matching result? Yes → Return prior result. No → Check version before writing.](diagrams/flows/retry-a-task-update.png)

[46 · Editable Excalidraw](diagrams/flows/retry-a-task-update.excalidraw) · [Full-size PNG](diagrams/flows/retry-a-task-update.png) · [commands.py](../commands.py) · [All flows](#find-a-flow)

## Assistant

### Configure and test AI

The admin confirms identity for `settings` and `test-provider`. Test sends a small prompt. Normal requests also check remaining monthly allowance.

![Open Reminders & AI → Save provider, model and limit. Provider test succeeds? Yes → Enable team use of saved setup. No → Review credentials and model.](diagrams/flows/configure-and-test-ai.png)

[47 · Editable Excalidraw](diagrams/flows/configure-and-test-ai.excalidraw) · [Full-size PNG](diagrams/flows/configure-and-test-ai.png) · [ai.py](../ai.py) · [All flows](#find-a-flow)

### Ask and search

The `ai` command selects context for the question. Compare suggested references with current task details. Independent projects filter the available context.

![Select project → Choose Ask or Search. Visible context available? Yes → Review relevant tasks in answer. No → Narrow or revise question.](diagrams/flows/ask-and-search.png)

[48 · Editable Excalidraw](diagrams/flows/ask-and-search.excalidraw) · [Full-size PNG](diagrams/flows/ask-and-search.png) · [ai.py](../ai.py) · [All flows](#find-a-flow)

### Summaries and risks

These modes summarize visible work. Verify deadlines against the task before acting. A generated summary leaves task state unchanged.

![Select Summary, Risks or Daily briefing → Load project context. Provider returns an answer? Yes → Review dates and blockers. No → Check quota and provider.](diagrams/flows/summaries-and-risks.png)

[49 · Editable Excalidraw](diagrams/flows/summaries-and-risks.excalidraw) · [Full-size PNG](diagrams/flows/summaries-and-risks.png) · [ai.py](../ai.py) · [All flows](#find-a-flow)

### Assignment and drafting

Assignment advice and draft text require a separate user action. Saving a task still checks the assignee, editor rights and version.

![Choose Assign, Balance workload or Draft → Review suggestion. Accept suggestion? Yes → Apply through task form. No → Revise or discard.](diagrams/flows/assignment-and-drafting.png)

[50 · Editable Excalidraw](diagrams/flows/assignment-and-drafting.excalidraw) · [Full-size PNG](diagrams/flows/assignment-and-drafting.png) · [ai.py](../ai.py) · [All flows](#find-a-flow)

### Review an AI plan

The `plan` command creates one task per reviewed line. A selected parent adds subtask checks. Generating the plan alone creates no work.

![Generate Plan → Edit titles, owner and deadline. Confirm valid plan? Yes → Create tasks or subtasks. No → Keep editing.](diagrams/flows/review-an-ai-plan.png)

[51 · Editable Excalidraw](diagrams/flows/review-an-ai-plan.excalidraw) · [Full-size PNG](diagrams/flows/review-an-ai-plan.png) · [src/Views.tsx](../src/Views.tsx) · [All flows](#find-a-flow)

## Reminders and delivery

### Configure email

A local admin who recently confirmed their identity uses GET and POST `/api/local/mail`. The test sends real mail before saving a new key. The disposable SMTP demo locks this setting and captures messages in Mailpit.

![Open Email settings → Send test message. Provider accepts? Yes → Save key and check inbox. No → Check key and sender.](diagrams/flows/configure-email.png)

[52 · Editable Excalidraw](diagrams/flows/configure-email.excalidraw) · [Full-size PNG](diagrams/flows/configure-email.png) · [workstation.py](../workstation.py) · [All flows](#find-a-flow)

### Team review reminders

Before the deadline the worker schedules a warning. Afterward, repeat timing follows the configured interval until completion or cancellation.

![Worker checks open task → Compare deadline with clock. Deadline reached? Yes → Send overdue and plan repeats. No → Warn in configured window.](diagrams/flows/team-review-reminders.png)

[53 · Editable Excalidraw](diagrams/flows/team-review-reminders.excalidraw) · [Full-size PNG](diagrams/flows/team-review-reminders.png) · [delivery.py](../delivery.py) · [All flows](#find-a-flow)

### Manager escalation

When the manager is also the assignee and both notices fall together, the worker combines them. Escalation is separate from recurring overdue mail.

![Check overdue task → Compare escalation delay. Due and still unsent? Yes → Notify project manager. No → Wait or skip repeat.](diagrams/flows/manager-escalation.png)

[54 · Editable Excalidraw](diagrams/flows/manager-escalation.excalidraw) · [Full-size PNG](diagrams/flows/manager-escalation.png) · [delivery.py](../delivery.py) · [All flows](#find-a-flow)

### Independent overdue notice

The key includes task, recipient and deadline revision. This mode skips advance warnings, recurring overdue notices and manager escalation.

![Check open task → Build recipient and revision key. Overdue with new key? Yes → Queue one overdue notice. No → Wait or skip duplicate.](diagrams/flows/independent-overdue-notice.png)

[55 · Editable Excalidraw](diagrams/flows/independent-overdue-notice.excalidraw) · [Full-size PNG](diagrams/flows/independent-overdue-notice.png) · [delivery.py](../delivery.py) · [All flows](#find-a-flow)

### Manual reminder

The `manual` command uses a separate token. Independent tasks require a passed deadline. Closed or archived work cannot receive manual reminders.

![Open task → Check rights and cooldown. Eligible to send? Yes → Queue manual notice. No → Wait or correct task state.](diagrams/flows/manual-reminder.png)

[56 · Editable Excalidraw](diagrams/flows/manual-reminder.excalidraw) · [Full-size PNG](diagrams/flows/manual-reminder.png) · [delivery.py](../delivery.py) · [All flows](#find-a-flow)

### Cancel stale mail

Completion, reassignment, rescheduling, archiving and membership changes can invalidate pending work. Messages already submitted cannot be recalled.

![Task or membership changes → Recheck queued job. Still eligible? Yes → Keep scheduled work. No → Cancel obsolete job.](diagrams/flows/cancel-stale-mail.png)

[57 · Editable Excalidraw](diagrams/flows/cancel-stale-mail.excalidraw) · [Full-size PNG](diagrams/flows/cancel-stale-mail.png) · [delivery.py](../delivery.py) · [All flows](#find-a-flow)

### Worker and delivery lease

Cloud callbacks use `/internal/tick`. Local demos use a separate worker. A 90-second lease protects the claim. A crash after submission can still cause another attempt.

![Worker wakes → Claim due job. Current lease and valid job? Yes → Submit to transport. No → Skip stale work.](diagrams/flows/worker-and-delivery-lease.png)

[58 · Editable Excalidraw](diagrams/flows/worker-and-delivery-lease.excalidraw) · [Full-size PNG](diagrams/flows/worker-and-delivery-lease.png) · [delivery.py](../delivery.py) · [All flows](#find-a-flow)

### Automatic retries

Delay starts at five minutes and doubles to a one-hour ceiling. Check the attempt history before assuming a failed response means no delivery.

![Submission fails → Count consecutive failures. Fewer than eight? Yes → Schedule another attempt. No → Mark Failed.](diagrams/flows/automatic-retries.png)

[59 · Editable Excalidraw](diagrams/flows/automatic-retries.excalidraw) · [Full-size PNG](diagrams/flows/automatic-retries.png) · [delivery.py](../delivery.py) · [All flows](#find-a-flow)

### Delivery desk recovery

POST `/api/retry-mail` resets consecutive failures and keeps attempt history. The worker rechecks eligibility. Authorized users can inspect `/api/tasks/{tid}/reminders`.

![Inspect Failed job → Fix underlying problem. Fresh admin confirmation? Yes → Return job to Pending. No → Confirm identity.](diagrams/flows/delivery-desk-recovery.png)

[60 · Editable Excalidraw](diagrams/flows/delivery-desk-recovery.excalidraw) · [Full-size PNG](diagrams/flows/delivery-desk-recovery.png) · [main.py](../main.py) · [All flows](#find-a-flow)

### Provider receipts

POST `/api/webhooks/resend` rejects invalid signatures. Delivered, bounced, complaint and failed events link by provider message ID. A Sent job alone does not confirm inbox delivery.

![Resend posts event → Verify webhook. Supported matching event? Yes → Record delivery outcome. No → Ignore unmatched event.](diagrams/flows/provider-receipts.png)

[61 · Editable Excalidraw](diagrams/flows/provider-receipts.excalidraw) · [Full-size PNG](diagrams/flows/provider-receipts.png) · [delivery.py](../delivery.py) · [All flows](#find-a-flow)

## Operations and recovery

### Health and missed work

GET `/api/ready` checks database readiness. Check Delivery desk separately. Compare live recovery scheduling with infrastructure configuration before changing it.

![Check readiness → Inspect worker heartbeat. Worker current? Yes → Inspect individual jobs. No → Check scheduler or worker.](diagrams/flows/health-and-missed-work.png)

[62 · Editable Excalidraw](diagrams/flows/health-and-missed-work.excalidraw) · [Full-size PNG](diagrams/flows/health-and-missed-work.png) · [docs/operations.md](../docs/operations.md) · [All flows](#find-a-flow)

### Local backup and restore

Follow the local recovery guide. Keep restored data disconnected from outgoing mail and compare records before using a recovered workspace.

![Choose recovery point → Restore in isolation. Data and access verified? Yes → Plan controlled recovery. No → Preserve original workspace.](diagrams/flows/local-backup-and-restore.png)

[63 · Editable Excalidraw](diagrams/flows/local-backup-and-restore.excalidraw) · [Full-size PNG](diagrams/flows/local-backup-and-restore.png) · [docs/operations.md](../docs/operations.md) · [All flows](#find-a-flow)

### Release verification

The manual workflow separates verify, prepare and deploy. Verify uses disposable services. Prepare can change the database even before a service rollout.

![Select candidate → Run verify checks. Checks pass? Yes → Review release approval. No → Fix candidate and rerun.](diagrams/flows/release-verification.png)

[64 · Editable Excalidraw](diagrams/flows/release-verification.excalidraw) · [Full-size PNG](diagrams/flows/release-verification.png) · [docs/deployment.md](../docs/deployment.md) · [All flows](#find-a-flow)

### Production rollout

For first provisioning, use the prepared image digest and admin UID. For an existing service, match the run SHA, check both public hosts and inspect Cloud Run traffic.

![Back up and migrate → Apply grants and verify image. Existing service? Yes → Deploy API and Hosting. No → Prepare foundation first.](diagrams/flows/production-rollout.png)

[65 · Editable Excalidraw](diagrams/flows/production-rollout.excalidraw) · [Full-size PNG](diagrams/flows/production-rollout.png) · [docs/deployment.md](../docs/deployment.md) · [All flows](#find-a-flow)

### Release recovery

Preserve additive schema and completion history. Check permissions, both hosts and worker health after recovery. Follow the runbook before any schema downgrade.

![Detect regression → Pause incompatible writes. Previous code compatible? Yes → Restore known good release. No → Use isolated recovery plan.](diagrams/flows/release-recovery.png)

[66 · Editable Excalidraw](diagrams/flows/release-recovery.excalidraw) · [Full-size PNG](diagrams/flows/release-recovery.png) · [docs/deployment.md](../docs/deployment.md) · [All flows](#find-a-flow)

## Command reference

The server registers these [commands](../contracts.py) at `POST /api/do/{operation}`. The [route handlers](../main.py) also accept status changes through PATCH. See [client routes](../src/routes.tsx) for page names and [local authentication](../workstation.py) for the `/api/local/{action}` endpoints.

| Operation | Flow |
| --- | --- |
| `role` | [Account approval](#account-approval) |
| `project` | [Project creation](#project-creation) |
| `project-edit` | [Project settings](#project-settings) |
| `request` | [Add a teammate](#add-a-teammate) |
| `approve` | [Add a teammate](#add-a-teammate) |
| `handover` | [Project handover](#project-handover) |
| `profile` | [Profile and Inbox](#profile-and-inbox) |
| `read` | [Profile and Inbox](#profile-and-inbox) |
| `create` | [Create a task](#create-a-task) |
| `edit` | [Edit a task](#edit-a-task) |
| `duplicate` | [Duplicate work](#duplicate-work) |
| `detach` | [Detach a subtask](#detach-a-subtask) |
| `order` | [Reorder a board lane](#reorder-a-board-lane) |
| `status` | [Change task status](#change-task-status) |
| `bulk` | [Bulk changes](#bulk-changes) |
| `archive` | [Archive or trash](#archive-or-trash) |
| `trash` | [Archive or trash](#archive-or-trash) |
| `restore` | [Restore a task](#restore-a-task) |
| `comment` | [Discussion and replies](#discussion-and-replies) |
| `settings` | [Configure and test AI](#configure-and-test-ai) |
| `test-provider` | [Configure and test AI](#configure-and-test-ai) |
| `ai` | [Ask and search](#ask-and-search) |
| `plan` | [Review an AI plan](#review-an-ai-plan) |
| `manual` | [Manual reminder](#manual-reminder) |
