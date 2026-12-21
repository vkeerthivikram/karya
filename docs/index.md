# Karya documentation

Start with the [local setup](../README.md#try-it-locally) or [contributor guide](../AGENTS.md). For the December production rollout, see [verification](verification.md) and [release history](sdlc.md).

## Choose a workflow

| Decision | Team review | Independent tasks |
| --- | --- | --- |
| When can a parent close? | After its children finish and review conditions pass | While children remain open, subject to explicit dependencies |
| Who controls progress? | Project rules allow manager intervention | Creator and assignee. A manager title alone grants no override |
| What gets scheduled? | Configurable warnings, recurring overdue mail and escalation | One overdue notice per task, recipient and deadline revision |
| Where are the rules? | [Original requirements](prd.md) | [Operational requirements](operational-requirements.md) |

Both modes require approved membership to view project work. A task and its children count separately. For a demonstration with synthetic users and captured mail, follow the [demo guide](demo.md).

## Find an answer

- **Why does a report differ from Home?** Check [reporting decisions](design.md#reporting), the [request diagrams](diagrams/brief.md) and [acceptance cases](test-plan.md).
- **Who may change a task?** Follow [architecture and visibility](architecture.md#identity-and-visibility). Review [keyboard and motion behavior](ui-character.md) before changing the interface.
- **Why did a reminder fail?** Trace the job in [operations](operations.md#delivery-and-recovery) and check [hosted capacity and recovery](infra.md#capacity-and-recovery).
- **How do I release or recover?** Use the [runbook](deployment.md), [GitHub setup](github.md) or [workstation provisioning guide](deploy.md).

## Performance and regression history

Each report preserves its original fixture, baseline and measurement method. Compare matched workloads within a report. These local timings do not establish production latency.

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
