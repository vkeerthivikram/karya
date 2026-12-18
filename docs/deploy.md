# Deploy Karya to a new Google Cloud project

For the owner-only deployment flow, follow [GitHub Actions setup](github.md). The steps below describe the local alternative. The bootstrap grants release access to the upstream repository. Review infra/bootstrap/github.tf before applying.

The infrastructure is split into two Terraform states. The first creates an isolated project, API enablement, a budget alert, a web app, hosting site and domain association, email/password and authenticator configuration, a Docker registry and empty secret containers. The second deploys the API, delivery queue, hourly recovery job and scoped identities. Firebase CLI publishes the frontend. You need a billing account, permission to create projects and link billing, a dedicated Neon database, DNS control and a Resend account.

## 1. Sign in

From the Karya repository run

```bash
./karya login
./karya check
```

Use the Google account that can create a project and manage billing. The login also sets local Application Default Credentials for Terraform. Do not paste OAuth codes, secret keys or database URLs into chat. If the billing list is empty, open [Billing](https://console.cloud.google.com/billing) and create or request access to a billing account. The login and checks do not create resources.

Install those tools on PATH, Docker, Python 3.14 and Node 24. Install the Python dependencies and pytest in .venv and run npm ci. Use a protected workstation. The first run stores Terraform state locally in infra and infra/bootstrap. Back up both securely. Before collaborative use migrate both states to distinct prefixes in an encrypted, access-restricted backend.

## 2. Create the project

```bash
./karya bootstrap
./karya dns
```

The wrapper generates one project ID under .local/project-id and reuses it. Enter the billing account ID in the terminal, the account currency and an alert amount in that currency. For USD use 2. For INR use your preferred rupee equivalent. An organisation may require TF_VAR_org_id or a folder-specific configuration. Terraform previews the plan before asking for yes. Inspect project, billing account and changes. Stop on unexpected changes. Alerts at 50%, 80% and 100% do not stop spending. Keep the project ID and Terraform states if any operation is interrupted.

If Google requires quota configuration, check Service Usage permissions and the active quota project. Re-run bootstrap with the same ID after correcting permissions. Avoid creating a second project. A domain association can wait on your DNS records. The DNS output may change during certificate provisioning. Refresh state with terraform -chdir=infra/bootstrap apply -refresh-only using the original variables when needed.

## 3. Configure account-owned services

1. In [Firebase](https://console.firebase.google.com/) select the generated project. Verify email/password and TOTP in Identity Platform. Enable Google as a provider and select a support email. Confirm the web API key allows the required authentication APIs. Add an email/password account in Authentication → Users for the initial admin and copy its UID. Use an address you control. The user must still verify email and enrol an authenticator on first login. Never use an email address in place of the UID.
2. At [Njalla](https://njal.la/) apply the Firebase records for karya.vkvikram.com. Add the exact sending records supplied by [Resend](https://resend.com/domains) for krya-mail.vkvikram.com. Do not overwrite root mail records or remove unrelated records. Resolve any CNAME conflict before proceeding. Wait for hosting TLS and sender verification.
3. Create an empty [Neon](https://console.neon.tech/) PostgreSQL database. Choose a nearby region and copy its direct migration URL. Use a dedicated project where the migration role can create a restricted login. Generate a sending-only Resend key scoped to the verified domain.

## 4. Install credentials and deploy

```bash
./karya secrets
./karya deploy
./karya verify
```

The first command takes sensitive values through hidden terminal prompts. It runs Alembic, creates a restricted runtime role and stores the pooled URL and mail key as Secret Manager versions. An existing runtime role is preserved. If an earlier setup left an existing role without a matching secret, rotate the role password and update the secret before continuing. Inspect privileges on public schema objects. Never use the migration URL as the runtime connection.

The deployment asks for the admin UID. It verifies secret metadata, builds and tests locally, uploads a Docker image, asks for Terraform approval, and deploys the frontend to the dedicated Firebase Hosting site. Public HTTP access to the Cloud Run endpoint is required for the hosting rewrite. Karya verifies identity and authorisation in Python. Check the real service URL, callback audience and logs. The verify command checks HTTPS, production configuration and anonymous denial on both hosts. If the custom domain is pending, the Firebase web.app site can be used first.

## 5. Verify business flows

- Enrol the admin, register two test accounts and approve one as manager. Verify both auth methods and denial before MFA. A manager creates a project and requests the other member. The admin approves it.
- Use inboxes you control. Create a task overdue by four days. Confirm exactly one assignee message and one manager escalation. Check retries, a manual cooldown and revoked access from another session.
- In Settings enter a provider, compatible model, request allowance and admin key. Use Test provider before submitting approved sample content. Set spending controls at the AI provider. Real requests can be chargeable. Never test with confidential project data.
- Check the billing dashboard, database hours and mail quota after a day of use. Review docs/operations.md before onboarding employees.

## Local integration without cloud access

```bash
.venv/bin/python -m pip install -r requirements-local.txt pytest playwright
./karya local
```

Visit http://127.0.0.1:8177. Use your own email and a unique password to set up the initial local administrator. Complete authenticator enrolment. If interrupted before the first code is verified, resume with the same email and password. Anyone with access to the trusted machine could claim an unconfigured workspace, so complete setup before other people use it.

The local database and encrypted authenticator seeds persist across restarts. Keep .local/workspace private. Local authentication and production Firebase identities are separate. The production administrator must match the configured Firebase UID. Verify krya-mail.vkvikram.com with Resend using its domain-specific DNS records. For local employee verification and reminders, sign in as administrator and open Settings → Email within five minutes. Paste a sending-only domain-scoped key, click Send test and save, then check your admin inbox. Karya sends only from reminders@krya-mail.vkvikram.com. Provider acceptance is not proof of inbox delivery. After acceptance the key is encrypted locally with the workspace vault. To rotate, repeat with a new key, then revoke the old key in Resend. The RESEND_KEY environment variable overrides local configuration. Local task links work only on the computer running Karya. Cloud deployment still uses the separate Secret Manager setup above. External requests can incur charges. There is no inbox simulator in the running workspace.

To restart, use ./karya local. Stop the local Python process and run docker stop karya-local-postgres to stop the database. Do not remove its persistent volume.
