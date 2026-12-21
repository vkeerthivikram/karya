# Karya software development lifecycle

[Product requirements](prd.md) · [README](../README.md) · [Release runbook](deployment.md)

**18–21 December 2026 · Application history through [c21c164](https://github.com/vkeerthivikram/karya/commit/c21c164)**

Karya began as a Python task management brief. Tests of the hosted React and FastAPI app covered a project membership change, task completion and inbox delivery. The 20 December release replaced Home for all three roles. The next release added independent projects and scoped reports. Deployment passed. Signed-in checks of the new screens remain open.

The first published snapshot already contained a working system. The early history draws on the project handoff, Git commits, test reports and release runs. Some decisions predate the first commit.

## 1. Discovery and scope · 18 December

The original exercise required roles, separate subtask assignments and overdue email. Three decisions shaped the implementation.

1. Approval to use the workspace and permission to see a project became separate decisions. Managers request membership changes and administrators decide them.
2. Finishing a child leaves the parent open. The reviewer can reject premature closure and still see who completed each part.
3. Removing a teammate must leave every unfinished item owned. The manager inherits open work, and reminder eligibility follows the current owner.

The persistent workspace starts empty. Separate disposable fixtures support demos and reproducible tests. Planning views, collaboration, Astra and role-specific dashboards expanded the original scope. See [R1–R10](prd.md) for the resulting acceptance criteria.

## 2. Design and implementation · 18 December

![Karya client, API, database and reminder delivery](diagrams/architecture.png)

| Design pressure | Implementation and consequence |
| --- | --- |
| Consistent authorization | Hosted Firebase identity and local authentication lead to server sessions. [FastAPI](../main.py) checks the viewer on reads and commands, including saved links. |
| Two people editing one task | [Command handling](../commands.py) and [persistent records](../models.py) use versions and operation receipts. A conflicting edit can fail while a retry of a lost response can replay safely. |
| A deadline changes while email waits | The task and next wake persist together. [Delivery](../delivery.py) rechecks jobs before leasing them and calls the provider outside the transaction. |
| A large board needs correct totals | Partial lane reads and transactionally maintained stage totals let the client render counts before loading every card. |
| Optional model access | [Astra](../ai.py) selects project context. A person reviews proposed tasks before creation. |

The [first publication](https://github.com/vkeerthivikram/karya/commit/c588543) included deployment infrastructure. The team refined board reads and AI retrieval in `f7fd335`. [PR #1](https://github.com/vkeerthivikram/karya/pull/1) consolidated forms and pagination and removed obsolete assets. It merged as `df07b2e`. PostgreSQL measurements and dependency optimizations followed in `9918ffd`. [Architecture](architecture.md) traces the resulting request paths.

## 3. Integration and first production release · 18 December

[Initial checks](verification.md) covered a build, 15 API tests, a PostgreSQL migration smoke test and an encrypted snapshot restored to a temporary database. A [later sweep](local-sweep.md) covered 19 Python tests, concurrent edits, lost-response retries, browser checks and captured mail. The two runs tested different builds.

During provisioning, anonymous requests to `/api/state` returned **500** because Cloud Run could not validate the Neon TLS connection. Configuring the Linux system CA bundle restored the expected **401** while public configuration returned **200**. The [first successful deployment](https://github.com/vkeerthivikram/karya/actions/runs/50325803892) ran at `36c83bc`. Commit `ac85e46` recorded the connection configuration in source. A rendered login page alone would have missed the database failure.

## 4. Performance and interaction changes · 19–20 December

| Observation | Change and measured result |
| --- | --- |
| Bulk archive repeatedly read task data | On a local 15,000-task fixture, archiving 100 via API fell from 12,960.2 to 52.5 ms. The [first comparison](bulk-performance.md) measured 247× for that operation. The whole-app 100× goal was missed. |
| Some actions regressed between builds | Matched [workflow retests](workflow-performance.md) reduced the sum of 15 route content medians from 627.3 to 509.3 ms. The 50-item archive median improved, but its slowest sample rose from 124.1 to 223.5 ms. The 300-task Board API also slowed. |
| Loading and navigation delayed visible work | `920a2bd` improved reads and saves. `c01c4a4` reduced archive materialization. `0c7e436` removed a board image request. `d235c38` clarified handoffs and `7ae58e1` started List reads and off-page search earlier. |

These measurements used different baselines and workloads. They cannot be multiplied together or used to estimate the new dashboard's hosted latency. See the [regression report](regression-performance.md) and [interaction study](interaction-performance.md).

## 5. Hosted acceptance and corrective work · 20 December

The [7ae58e1 release](https://github.com/vkeerthivikram/karya/actions/runs/50587505941) applied migrations through `cc3d9927ad32`. Hosted testing then exercised the following sequence.

- An employee's board link returned 404 before membership. After a manager request and admin approval, the same board opened. Employee progress, threaded replies, completion and reopening survived manager reloads.
- K-2 could not close until K-1 finished. Three completed tasks produced four completion events because one was reopened and closed again. This explained the difference between the board count and activity history.
- Inbox checks confirmed overdue, due-soon and manual mail. A later escalation exercise confirmed receipt in both intended inboxes. A separate temporary worker exercised recovery. These checks cover selected deliveries.
- Astra described completed K-2 as blocked because its dependency ID was still present. Answers also displayed raw Markdown. The [correction](https://github.com/vkeerthivikram/karya/commit/e706d15) resolved active blockers and rendered formatted output safely. Hosted Summary and Risks subsequently showed four completed tasks, zero blockers and formatted tables. The handoff records the deployed tree under the earlier hash `c8b0cb8` and the equivalent signed commit as `e706d15`.

## 6. Documentation and dashboard release · 20 December

The team added a [demo](demo.md), technical guides, diagrams and a [narrated walkthrough](media/karya-tour.mp4) across `ebef635`, `339ba08` and `c642104`. The tour uses disposable SQLite data, captured mail and a prepared Astra response. It predates the new Home and skips authentication.

Release `159ff5d` introduced [admin controls](../src/AdminDashboard.tsx), [manager and employee views](../src/RoleDashboard.tsx) and [detail panels](../src/DashboardDetail.tsx). The local release record reports a successful build, 10 client checks, 66 Python tests, browser suites and a disposable PostgreSQL and Mailpit run.

[Verification](https://github.com/vkeerthivikram/karya/actions/runs/50648747076) and the [approved production deployment](https://github.com/vkeerthivikram/karya/actions/runs/50649008167) passed. The Cloud Run image digest matched the registry and the new revision received all traffic. Both public origins served the new bundle and denied anonymous state reads. Mobile and desktop dashboard requests redirected to sign-in. This release required no new schema migration or mail credential rotation.

## Verification by requirement

| PRD | Repeatable evidence | Where the result applies |
| --- | --- | --- |
| R1–R2 | [Browser integration](../verify_local.py), [access tests](../test_karya.py) | Local MFA, approval and revocation. Earlier hosted membership denial followed by access. |
| R3–R4 | [Parent, dependency and bulk tests](../test_karya.py), [demo sequence](demo.md) | Local child and detach rules. Hosted K-2 exercised a prerequisite, a distinct case from parent review. |
| R5–R6 | [Overdue, member and outbox tests](../test_karya.py), [local sweep](local-sweep.md) | Local transfer, suppression and cooldown. Earlier hosted email receipts do not prove every removal race. |
| R7 | [Dashboard browser steps](../verify_local.py) | Local employee drilldown and manager day filtering. Hosted signed-in parity remains open. |
| R8–R9 | [Verification](verification.md), [conflict and replay checks](local-sweep.md) | Local conflict produced one winner and one rejection. Earlier hosted archive and restore preserved task data. |
| R10 | [Astra tests](../test_astra.py), [provider boundaries](local-sweep.md#ai-boundaries) | Isolated tests plus selected hosted answers. Results depend on the provider and prompt. |

## 7. Independent projects and delivery history · 21 December

[Release c21c164](https://github.com/vkeerthivikram/karya/actions/runs/50726865008) added a project workflow choice, weekly completion snapshots and a delivery attempt log. Existing projects kept Team review. The [route retest](route-performance.md) measured local performance. The [verification record](verification.md) separates the restore rehearsal, production migration and public probes from signed-in acceptance.

### Documentation and tour

The [documentation refresh](https://github.com/vkeerthivikram/karya/commit/a0a83bb) followed the application release. The [7:47 tour](demo.md#tour-chapters) compares the two workflows, weekly reporting and Delivery desk. It uses local accounts and Mailpit. Its AI planning example uses a prepared response.

## 8. Operations, recovery and remaining work

The [manual workflow](../.github/workflows/ci.yml) separates verification, first-image preparation and deployment. A push alone does not deploy. Operators use the [infrastructure guide](infra.md) and [release procedure](deployment.md) to check the image, database revision, grants, service traffic and client assets together.

For delayed mail, check the next scheduled scan, job state, worker callback, provider result and mailbox. See [Operations](operations.md).

A reviewed revert can fix a code regression if the schema stays compatible. It cannot recall mail or undo a migration. For incompatible data changes, pause writes and workers, preserve state and test an isolated restore before switching databases. The production backup passed an isolated restore. A live cutover remains untested.

**Next acceptance pass**

1. On the released build, sign in as manager, open a workload count and compare the task IDs against the same project and filters in List. Check the employee Underway list and admin review queue in separate sessions.
2. Measure the new Home on representative hosted accounts. Recheck archive outliers and Board latency with matched fixtures before setting a performance target.
3. Check [signed-out playback](verification.md#product-tour) after publishing the README and MP4 together. The release record does not establish submission or reviewer acceptance.

At the time of release, Karya was live. The team had neither retired the service nor disposed of its data.
