# Role-based access control (RBAC)

Can a manager open a task? Check three things in order.

1. **Account role** determines what the person can do across Karya.
2. **Active project membership** gives them access to the project. The project also names one person as its manager.
3. **Workflow and task relationship** determine which tasks they can see and change. In Independent tasks, even the project manager must be the creator or current assignee to open a task.

## Account roles

| Role | What the account can do |
| --- | --- |
| Pending (`pending`) | Check approval status while waiting for an administrator to assign a role. |
| Employee (`member`) | Create and work on tasks in projects they have joined. |
| Manager (`manager`) | Create projects. In projects they manage, edit project settings and request membership changes. In other projects they follow ordinary member rules. |
| Administrator (`admin`) | Assign roles, decide membership requests, manage providers, oversee delivery and take over projects. Ordinary task access still requires membership. Only the manager account role can create a project. |
| Suspended (`suspended`) | Cannot use the workspace. Suspension revokes sessions and deactivates memberships. |

An administrator must confirm their identity recently to change roles, decide membership requests, hand over a project or change provider settings. The server returns HTTP 428 when confirmation is due. Administrators cannot change their own role or decide a membership request about themselves.

## Task permissions

The table assumes active membership and a writable project. **Creator** means the person who created that specific task. **Assignee** means its current owner. **Project manager** means the person named on that project.

| Action | Team review | Independent tasks |
| --- | --- | --- |
| Open a task or comment on active work | Any project member | Creator or assignee |
| Create a top-level task | Any member | Any member |
| Add a subtask | Parent creator or project manager | Parent creator |
| Edit details, reassign, archive or restore | Creator or project manager | Creator |
| Change status or reorder a card | Creator, assignee or project manager | Creator or assignee |
| Mark a parent with subtasks Done | Parent assignee after all open children finish or detach | Parent creator or assignee, even with open children |
| Read task reminder history | Creator, assignee or project manager | Creator or assignee |
| Trigger a manual reminder | Creator or project manager | Creator, after the deadline |

Both workflows require an active assignee and block completion until an explicit prerequisite is done. In Team review, reopen a completed parent before changing a child's status. In either workflow, reopen completed dependents before reopening their prerequisite.

## When access changes

- **Joining a project.** The project manager requests access for a member or manager under **Team**. An administrator accepts or rejects the request. A pending addition grants no access.
- **Reassignment.** If Ana creates an independent task for Dev and later assigns it to Sam, Ana keeps creator access. Sam gains assignee access and Dev loses access. In Team review, Dev can still read the task while a member.
- **Leaving a project.** A pending removal leaves access active. Approval ends membership and transfers unfinished assignments to the project manager. Even the original creator loses access on removal.
- **Manager handover.** An administrator can take over a project. The handover transfers unfinished assignments from the outgoing manager and deactivates their membership. The new manager follows the same independent task rules.

## Reports and delivery

**My work** shows current assignments. **Work I manage** shows tasks the viewer created, including work assigned to others. Neither view grants extra access. For historical counts, see [dashboard definitions](operational-requirements.md#dashboard-definitions).

Administrators can inspect job IDs, recipient IDs, attempts and outcomes in the [Delivery desk](operations.md#delivery-and-recovery). Opening the related task still requires permission.

## Check a saved link

In an independent project, give a member only a child task. The child opens and may include its parent ID. The parent's focus request returns HTTP 404 and the workspace snapshot omits the parent title. After membership ends, both links return 404. In Team review, active members can open both tasks.

Run the [workflow tests](../test_karya.py) and [independent access tests](../tests/test_delivery_brief.py) locally with `npm test -- -q test_karya.py tests/test_delivery_brief.py`.

Trace a decision through [account and command checks](../main.py), [task visibility](../visibility.py), [status and bulk changes](../collaboration.py) and [report filters](../insights.py).
