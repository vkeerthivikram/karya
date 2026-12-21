# Publish Karya from GitHub Actions

For an existing service, skip first-time provisioning. Use the [release checklist](deployment.md#subsequent-releases). Match the run SHA to main, review the production environment request and keep mail rotation off unless changing credentials.

This workflow accepts only vkeerthivikram/karya and GitHub account 61373970. A fork needs its own IDs, workflow path, environment protections and cloud trust policy. Never grant someone else's repository access to your project.

## First release

1. Install the local dependencies from the README. Use the Google Cloud CLI, Terraform 1.12.2 and GitHub CLI on a trusted computer. Sign in with a Google account that can create a project and attach billing. Run these commands at the repository root.

   ```sh
   ./karya login
   ./karya check
   ./karya bootstrap
   ./karya github-vars
   ```

   Review the Terraform plan before approval. Back up both local state directories and .local/project-id privately. Select a monthly budget of 2 for USD or the desired amount in the billing currency. Alerts do not stop spending. The bootstrap provisions a dedicated project, the registry, Firebase and the GitHub OpenID Connect trust. Google may take a few minutes to propagate permissions.

2. In [production settings](https://github.com/vkeerthivikram/karya/settings/environments), open **production**. Restrict deployments to main. Keep vkeerthivikram as the reviewer and sole writer. Leave self-review enabled so the owner can approve releases. Under **Environment variables** enter the three values printed by the last command.

   | Variable | Meaning |
   |---|---|
   | PROJECT | Dedicated Google project ID |
   | WIF_PROVIDER | Full workload identity provider resource name |
   | DEPLOYER | Release service account email |

   Under **Environment secrets**, add the following values directly. Never paste credentials into GitHub workflow inputs, issues, logs or chat.

   | Secret | Value |
   |---|---|
   | NEON_MIGRATION_URL | Direct, unpooled PostgreSQL connection URL for a dedicated empty Neon database. Its role must be able to create a restricted runtime login. Keep this available for migrations on every release. |
   | RESEND_KEY | Sending-only API key for the verified krya-mail.vkvikram.com domain. Used during prepare and when rotating mail credentials. |

3. In [Firebase](https://console.firebase.google.com/), verify email/password and TOTP authentication and configure Google sign-in. Create your initial administrator using Authentication → Users and keep its Firebase UID for step 5. Production identities are separate from local accounts.

   Apply the DNS records from `./karya dns` for karya.vkvikram.com. Verify the sending subdomain in Resend.

4. Open [Karya Actions](https://github.com/vkeerthivikram/karya/actions/workflows/ci.yml), select **Run workflow** on **main**, choose **prepare**, check the commit and approve the production job. The job builds the image, migrates Neon and writes runtime credentials into Secret Manager. Copy the full image URI ending in @sha256 and its digest from the run summary.

   If the job fails, check the logs and secret versions before retrying. Migrations may already have run.

5. Run `./karya foundation` locally. Enter the Firebase admin UID and the full image URI from the approved run. Review the service Terraform plan.

   This one-time step requires elevated permissions. It creates the Cloud Run service, assigns its runtime identity and sets up the reminder queue and scheduler. The GitHub deployment identity cannot create projects or grant itself IAM permissions. Cloud Run will be publicly reachable at this stage.

6. Run **deploy** on the same main commit and approve the production job. It migrates the database, updates Cloud Run with the built image digest, deploys Firebase Hosting, and checks public configuration and anonymous denial. Verify HTTPS, MFA, assignment and delivery as described in [deployment checks](deploy.md#5-verify-business-flows). Use `./karya verify` once custom DNS and TLS are ready.

## Acceptance checks

[Acceptance](../.github/workflows/acceptance.yml) runs on pull requests and when called by the manual workflow. It builds the client, runs focused Python lint and Chromium checks, tests the Compose worker with Mailpit, and checks client validation, Python tests and generated types. It also migrates disposable PostgreSQL, runs the database checks, builds and imports the production image, and validates and tests both Terraform roots. The Compose step runs on the CI runner and has no production credentials.

## Security checks

[Security](../.github/workflows/security.yml) runs on pull requests, pushes to main and Mondays at 03:17 UTC. It has read-only repository access and no production environment. [Dependabot](../.github/dependabot.yml) proposes weekly updates for npm, Python, GitHub Actions, Docker and Terraform. Review and merge updates separately.

Every manual Karya run starts the same security checks alongside the tests. Both must pass before **prepare** or **deploy** can enter production. The production job scans its freshly built image again before Google authentication and pushes that same image.

- npm audits all three lockfiles including development dependencies. Trivy checks Terraform under both infrastructure roots and the image's OS and Python packages. High and critical findings block release, including those without a fix. Review lower severities in the job logs.
- pip-audit checks the local requirements including the production pins. Any known Python advisory fails the check. Gitleaks checks the history reachable from the checked-out commit with redaction enabled.
- If a check fails, review the affected package or configuration, update it and rerun **verify** on the corrected main commit. For a leaked credential, revoke or rotate it first. Historical matches remain detectable after deletion from the working tree.

## Subsequent releases

- Choose **verify** to run tests without cloud credentials. GitHub's manual dispatch requires write access. The manual jobs check the original actor, the person triggering a rerun, the upstream repository and main. Google also checks the signed token's repository, owner, actor, workflow, environment, event and ref. Review any permission or workflow changes before approval.
- Choose **deploy** for each release. Use backward-compatible migrations. To roll back code, revert on main and deploy the reviewed revert. Database migrations require a separate recovery plan. When reapplying Terraform, use the current deployed digest to avoid reverting the API accidentally.
- To rotate mail credentials, replace RESEND_KEY in production, select **rotate_mail** during deploy, verify delivery and revoke the old key. Cloud Run resolves the Secret Manager references when instances start. The migration URL stays out of Cloud Run. The API uses a generated restricted Neon role. If that role already exists, provisioning preserves it and expects the matching karya-db secret.
- Configure AI from admin settings after MFA. The API writes keys to Secret Manager and stores a version reference. The public Firebase web configuration is part of sign-in. Never place provider keys in browser code, Docker build arguments, Terraform variables or GitHub artifacts.

## Local keys

From the repository root, create a private file only if one does not already exist.

```sh
test -e .env || install -m 600 .env.example .env
```

Edit the private file and restart `./karya local`. The [launcher](../local_stack.py) rejects symlinks and files with group or other permissions. It reads the mail keys, provider keys and `APPROVED_AI_BASE`.

To change the reporting timezone, export `KARYA_TIMEZONE` in the shell before startup. The launcher does not load that setting from `.env`. Shell variables override values in .env. RESEND_KEY overrides the encrypted local mail setting.

Select your AI provider and model in admin settings. If you haven't saved a key there, the server uses the matching local provider key.

Keep the existing encrypted vault and backups private. Vite does not read .env and the Docker build excludes it.

See [GitHub manual runs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow) and [Google Cloud federation for deployment pipelines](https://cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines).
