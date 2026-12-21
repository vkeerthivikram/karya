# Deploy Karya to a new Google Cloud project

Use these steps to deploy from your workstation. For the owner-only GitHub workflow, follow [GitHub Actions setup](github.md). The bootstrap grants release access to the upstream repository. Review infra/bootstrap/github.tf before applying.

You need a billing account, permission to create projects and link billing, a dedicated Neon database, DNS control and a Resend account.

Terraform keeps two states. The first creates an isolated project, enables APIs and sets a budget alert. It configures the web app, hosting site, domain, email/password sign-in and authenticator. It also creates a Docker registry and empty secret containers.

The second provisions the API, delivery queue, recovery job and scoped identities. [Terraform](../infra/main.tf) specifies a recovery scan every minute. Review the [deployed interval and cost implications](infra.md#capacity-and-recovery) before applying a change to an existing service. The Firebase CLI publishes the frontend.

## 1. Sign in

From the Karya repository run

```bash
./karya login
./karya check
```

Use the Google account that can create a project and manage billing. The login also sets local Application Default Credentials for Terraform. Do not paste OAuth codes, secret keys or database URLs into chat.

If the billing list is empty, open [Billing](https://console.cloud.google.com/billing) and create or request access to a billing account. The login and checks do not create resources.

Add those tools to PATH. Install Docker, Python 3.14 and Node 24. Install the Python dependencies and pytest in .venv and run npm ci.

Use a protected workstation. Terraform saves state in infra and infra/bootstrap on the first run. Back up both directories securely. Before sharing access, migrate both states to distinct prefixes in an encrypted, access-restricted backend.

## 2. Create the project

```bash
./karya bootstrap
./karya dns
```

The wrapper generates one project ID under .local/project-id and reuses it. At the terminal prompts, enter the billing account ID, currency and alert amount. For USD use 2. For INR use your preferred rupee equivalent. An organisation may require TF_VAR_org_id or a folder-specific configuration.

Terraform previews the plan before asking for yes. Check the project and billing account. Stop if the plan includes unexpected changes. Alerts at 50%, 80% and 100% do not stop spending. Keep the project ID and Terraform states if any operation is interrupted.

If Google requires quota configuration, check Service Usage permissions and the active quota project. Re-run bootstrap with the same ID after correcting permissions. Reusing the ID avoids creating a second project.

Google may wait for your DNS records before linking the domain. The DNS output may change during certificate provisioning. Refresh state with terraform -chdir=infra/bootstrap apply -refresh-only using the original variables when needed.

## 3. Configure account-owned services

1. In [Firebase](https://console.firebase.google.com/) select the generated project. Verify email/password and TOTP in Identity Platform. Enable Google as a provider and select a support email. Confirm the web API key allows the required authentication APIs.

   Add an email/password account in Authentication → Users for the initial admin and copy its UID. Use an address you control. The user must still verify email and enrol an authenticator on first login. Never use an email address in place of the UID.
2. At [Njalla](https://njal.la/) apply the Firebase records for karya.vkvikram.com. Copy the exact sending records from [Resend](https://resend.com/domains) for krya-mail.vkvikram.com. Do not overwrite root mail records or remove unrelated records. Resolve any CNAME conflict before proceeding. Wait for hosting TLS and sender verification.
3. Create an empty [Neon](https://console.neon.tech/) PostgreSQL database. Choose a nearby region and copy its direct migration URL. Use a dedicated project where the migration role can create a restricted login. Generate a sending-only Resend key scoped to the verified domain.

## 4. Install credentials and deploy

```bash
./karya secrets
./karya deploy
./karya verify
```

`./karya secrets` hides sensitive values as you type. It runs Alembic, creates a restricted runtime role if needed and stores the pooled URL and mail key as Secret Manager versions. If an earlier setup left an existing role without a matching secret, rotate the role password and update the secret before continuing. Inspect privileges on public schema objects. Never use the migration URL as the runtime connection.

`./karya deploy` prompts for the admin UID. It verifies secret metadata, builds and tests locally, uploads a Docker image, asks for Terraform approval, and deploys the frontend to the dedicated Firebase Hosting site. The hosting rewrite requires public HTTP access to Cloud Run. Karya verifies identity and authorisation in Python. Check the real service URL, callback audience and logs.

`./karya verify` checks HTTPS, production configuration and anonymous denial on both hosts. If the custom domain is pending, check the Firebase web.app site first.

## 5. Verify business flows

- Enrol the admin, register two test accounts and approve one as manager. Verify both auth methods and denial before MFA. A manager creates a project and requests the other member. The admin approves it.
- Use controlled inboxes and different people as manager and assignee. With Team review defaults, create a task four days overdue and check the initial assignee notice and manager escalation. Close the task to stop repeats.
- In an independent project, check one scheduled overdue notice per task, recipient and deadline revision. Confirm the manager receives no automatic escalation. Check [Delivery desk](operations.md#delivery-and-recovery) and verify inbox receipt separately.
- In Settings enter a provider, compatible model, request allowance and admin key. Use Test provider before submitting approved sample content. Set spending controls at the AI provider. The provider may charge for requests. Never test with confidential project data.
- Check the billing dashboard, database hours and mail quota after a day of use. Review docs/operations.md before onboarding employees.

## Local integration without cloud access

Follow [local setup](../README.md#try-it-locally) to install dependencies and start the persistent workspace with cloud and database overrides unset. For local server keys, see [private configuration](github.md#local-keys).

Visit http://127.0.0.1:8177. Use your own email and a unique password to set up the initial local administrator. Complete authenticator enrolment. If interrupted before the first code is verified, resume with the same email and password. Anyone with access to the trusted machine could claim an unconfigured workspace, so complete setup before other people use it.

The local database and encrypted authenticator seeds persist across restarts. Keep .local/workspace private. Local authentication and production Firebase identities are separate. The production administrator must match the configured Firebase UID.

Verify krya-mail.vkvikram.com with Resend using its domain-specific DNS records. For local employee verification and reminders, sign in as administrator and open Settings → Email within five minutes. Paste a sending-only domain-scoped key, click Send test and save, then check your admin inbox. Karya sends only from reminders@krya-mail.vkvikram.com.

Karya encrypts the key in the local workspace vault once Resend accepts the message. Check the inbox separately to confirm delivery.

To rotate the key, repeat with a new key, then revoke the old key in Resend. The RESEND_KEY environment variable overrides local configuration.

Local task links work only on the computer running Karya. Cloud deployment still uses the separate Secret Manager setup above. The running workspace sends real mail. External requests can incur charges.

To restart, use ./karya local. Stop the local Python process and run docker stop karya-local-postgres to stop the database. Do not remove its persistent volume.
