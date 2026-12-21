# Karya documentation

[Watch the product tour](../README.md#product-tour) · [Jump to a chapter](demo.md#tour-chapters) · [Run the demo](demo.md#defence-presentation)

Start with the [local setup](../README.md#try-it-locally) or [contributor guide](../AGENTS.md). For the December production rollout, see [verification](verification.md) and [release history](sdlc.md).

[Explore all 66 workflows and editable Excalidraw diagrams](flows.md)

## Choose a workflow

| Decision | Team review | Independent tasks |
| --- | --- | --- |
| Who can read a task? | Active project members | Its creator and current assignee, while they remain members |
| When can a parent close? | The assignee signs off once subtasks and prerequisites are complete. | Once prerequisites are complete, even with open subtasks. |
| Who can change status? | The creator, assignee or project manager, subject to parent review | The creator or assignee |
| What gets scheduled? | Configurable warnings, recurring overdue mail and escalation | One overdue notice per task, recipient and deadline revision |
| Where are the rules? | [Original requirements](prd.md) | [Operational requirements](operational-requirements.md) |

Each task and subtask counts separately. Assigning an independent subtask does not grant access to its parent. See [dashboard definitions](operational-requirements.md#dashboard-definitions) for how reassignment affects history, or try the [demo](demo.md) with test accounts and captured mail.

## Find an answer

- **Why does a report differ from Home?** Check [reporting decisions](design.md#reporting), the [request diagrams](diagrams/brief.md) and [acceptance cases](test-plan.md).
- **Who may change a task?** See the [RBAC permission table](rbac.md#task-permissions) and [architecture and visibility](architecture.md#identity-and-visibility). Review [keyboard and motion behavior](ui-character.md) before changing the interface.
- **Why did a reminder fail?** Trace the job in [operations](operations.md#delivery-and-recovery) and check [hosted capacity and recovery](infra.md#capacity-and-recovery).
- **How do I release or recover?** Use the [runbook](deployment.md), [GitHub setup](github.md) or [workstation provisioning guide](deploy.md).

## Performance and regression history

Compare runs that used the same test data, baseline and timing method. These reports measure local performance.

- [Dashboard, Assistant and task detail](route-performance.md)
- [Workspace visibility and page speed](visibility-performance.md)
- [Karya workflow timings and regression checks](workflow-performance.md)
- [Karya interaction and navigation benchmarks](interaction-performance.md)
- [Karya performance after the regression fixes](regression-performance.md)
- [Bulk archive and workspace startup](bulk-performance.md)
- [Karya PostgreSQL benchmark](postgres-performance.md)
- [Karya local regression and performance sweep](local-sweep.md)
- [Karya local performance and integration checks](performance.md)
- [Karya integration review · 18 December 2026](integration-review.md)
