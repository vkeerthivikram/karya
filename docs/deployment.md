# Deploy and recover Karya

[Infrastructure map](infra.md) · [GitHub configuration](github.md) · [Manual workstation release](deploy.md) · [Operations](operations.md)

Use this runbook to choose a release path. The [Karya workflow](../.github/workflows/ci.yml) is manually dispatched on the upstream main branch. A commit, pull request or push alone does not run it.

| Goal | Action | Production effects |
| --- | --- | --- |
| Check a candidate | **verify** | Runs checks with disposable services, without deployment credentials |
| First image and database | **prepare** | Pushes an image, migrates Neon, provisions grants and publishes credentials. Stops before service and Hosting rollout. |
| Create the service once | `./karya foundation` | Applies service Terraform using the prepared digest and admin UID |
| Release to an existing service | **deploy** | Builds and pushes, migrates and grants, updates Cloud Run, publishes Hosting and probes the default site |
| Check both public origins | `./karya verify` | Reads HTTPS configuration and checks anonymous denial. Requires local bootstrap outputs and working DNS. |

**Do not run prepare as a dry run.** Both release modes can change the database before the new application is live. For documentation or video changes alone, no cloud release is needed.

![Verify stops after checks. Prepare and deploy both migrate Neon. Prepare supplies a digest for initial provisioning. Deploy updates Cloud Run and Firebase Hosting.](diagrams/deployment.png)

[Full-size image](diagrams/deployment.png) · [Editable Excalidraw file](diagrams/deployment.excalidraw)

## Before any database change

1. Record the target Google project, Neon database and branch, current Alembic revision, deployed Cloud Run image digest, Hosting release and candidate Git commit. Confirm that the frontend and API can both work with the intermediate schema.
2. Make a protected database backup and restore it to an isolated target. Compare user, project, membership, task and event counts. Keep mail and worker callbacks disconnected from restored data. Record the recovery point and the operator responsible for restoration.
3. Run `.venv/bin/alembic heads` and confirm it lists a single head, `af2401100011`. Rehearse the upgrade on the restored copy. Check legacy task details, especially integer ranges for `blocked` and `start`. Allow for JSONB conversion, table locks, new indexes, disk use and stage-total initialization on older deployments.
4. Verify grants as the runtime role, including stage totals, notes, receipts, sessions, completions, mail jobs, mail attempts and sequences. Read a task, then change its status. See [provision_db.py](../provision_db.py) and [migration notes](operations.md).
5. Run **verify** and inspect the results. The workflow checks the client build, validations, dependency audits, Python tests, generated types, disposable PostgreSQL, container import and both Terraform roots. These checks cannot verify hosted account enrollment or external delivery.

Use a **fresh disposable localhost database** for the PostgreSQL smoke test. Set `DATABASE_URL` in an isolated shell and check its target before running Alembic. [verify_postgres.py](../verify_postgres.py) checks for localhost only after Alembic has run. Never point this test at the persistent workstation database.

```sh
.venv/bin/alembic upgrade head
.venv/bin/python verify_postgres.py
```

## First deployment only

The configuration names the upstream owner, repository, domain and sender. Before provisioning a fork, change those values in the [launcher](../karya), [workflow](../.github/workflows/ci.yml), [provisioner](../provision_db.py), [federation policy](../infra/bootstrap/github.tf), Firebase setup and mail links. Do not grant an unrelated repository access.

1. Install the [local prerequisites](../README.md#try-it-locally), Google Cloud CLI, Firebase CLI, GitHub CLI and Terraform 1.12.2. Confirm the billing account, DNS ownership, dedicated Neon database and verified Resend sender. Use a trusted desktop.
2. Run the following from the repository root. Review the proposed project and billing changes before accepting the Terraform plan. Budget alerts do not enforce a spending limit.

   ```sh
   ./karya login
   ./karya check
   ./karya bootstrap
   ./karya github-vars
   ./karya dns
   ```

3. Preserve the private state described in [Infrastructure](infra.md). Apply the DNS records. Configure Firebase email/password, TOTP and Google sign-in, verify authorized domains and create the bootstrap administrator in Firebase Authentication. Record the exact Firebase UID privately. Local accounts do not transfer.
4. Protect the GitHub **production** environment by requiring review and limiting deployments to main. Set variables `PROJECT`, `WIF_PROVIDER` and `DEPLOYER` from the launcher output. Store the direct, unpooled `NEON_MIGRATION_URL` and sending-only `RESEND_KEY` as environment secrets. See the [owner-specific setup](github.md).
5. Dispatch **prepare** from [Karya Actions](https://github.com/vkeerthivikram/karya/actions/workflows/ci.yml). Review the commit and approve the production job. Copy the full image URI ending in `@sha256:<digest>` from the summary.
6. Run `./karya foundation`. Enter the verified UID and full prepared URI. Review resource names, region, identities, public invocation and callback audience. This step makes the API reachable.
7. Confirm main still points to the reviewed commit, then run **deploy**. Record the actual deployed digest from this run because the workflow builds again. Complete the checks below.

For the alternative privileged local release, follow [deploy.md](deploy.md). Its `./karya secrets` step provisions the database and credentials. `./karya deploy` builds and publishes from the workstation. Keep that path separate from the GitHub flow.

## Subsequent releases

Skip bootstrap and foundation. After the backup drill and verification, dispatch **deploy** for the reviewed main commit.

Select **rotate_mail** only for a planned key change. Confirm that the service uses the new secret and that a test message reaches an inbox you control before retiring the old key.

When you next run Terraform, supply the deployed digest so you don't restore an older API by mistake.

### Confirm the release target

Compare `git rev-parse HEAD` with the remote main SHA and the run's `headSha`. Check both acceptance and security results before approving the production job.

Even a documentation-only release still rebuilds the image and runs database provisioning. Confirm the migration head and retain the previous digest and Hosting version. This workflow does not apply Terraform.

## Verify the release

| Check | Expected evidence |
| --- | --- |
| Default Hosting site and custom domain | HTTPS works, `/api/config` returns the intended project and public web config, and anonymous `/api/state` with `X-Karya: 1` returns 401 |
| Readiness and assets | Check `/api/ready` on both domains, compare the script files from `/login` with the release build and inspect Cloud Run traffic |
| Direct navigation | A task URL loads the SPA, resumes after sign-in and denies a non-member |
| First administrator | Correct Firebase UID, verified email, enrolled authenticator and access to admin settings |
| Business workflow | [Three-profile demo](demo.md#seven-minute-walkthrough) shows approval, task and subtask ownership, refresh and transfer |
| Independent workflow | Repeat the [briefing](demo.md#defence-presentation) with controlled accounts. Check separate closure, a hidden parent, weekly completions and one scheduled overdue notice per assignee and deadline revision. |
| Team review and delivery | Verify parent sign-off, recurring overdue notices and manager escalation. Compare [worker and job history](operations.md#delivery-and-recovery) with a controlled mailbox. |
| Optional Astra | Approved sample input, expected provider, review before applying and provider spending controls |

The workflow probes readiness, configuration and anonymous denial on the default Hosting site. These checks do not exercise authenticated dashboards, the worker or external delivery. Run `./karya verify` when custom DNS and TLS are ready. Record authenticated and delivery checks separately. Keep private IDs, keys, cookies and unredacted inbox screenshots out of release notes.

## Failure and recovery

| Where the run stopped | What to do before retrying |
| --- | --- |
| Build or image push | Check the failed job and registry digest. Confirm which later steps were skipped. |
| Migration or provisioning | Inspect the actual database revision, runtime grants and secret versions. An existing runtime role needs its matching connection secret. Never substitute the owner URL. |
| Cloud Run updated, Hosting failed | Check compatibility with the currently served client. Fix the Hosting failure and redeploy the reviewed pair, or restore a known compatible release. |
| New version misbehaves | Record the failing route and revision. If the schema remains compatible, revert the code on main through review and deploy the revert. Verify both origins again. |
| Data or schema incompatible | Pause writes and worker activity under operator control. Preserve the current state, assess changes since the recovery point and restore into an isolated database. Validate application compatibility and reconcile newer writes before an approved cutover. |

An application rollback leaves database changes and sent messages in place. After recovery, check task counts, membership, pending mail, admin access and a real task edit. Record the final commit, image digest, schema revision, verification results and any unresolved delivery risk.
