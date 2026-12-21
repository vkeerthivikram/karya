# Give an end-to-end Karya demo

[Watch the narrated tour](media/karya-tour.mp4) · [Watch the short version](media/karya.webm) · [Local setup](../README.md#try-it-locally) · [Architecture](architecture.md)

"A release review is late. Can the right person finish it, and what happens if that person leaves the project?" Keep the same project and names throughout. Let the audience predict what will happen before you change roles.

## Defence presentation

From a Linux checkout with the [local dependencies](../README.md#try-it-locally), Docker Compose and Chromium installed, use a **fresh** disposable stack. This uses port 8177, so leave the persistent workstation stopped. Ports 55571, 11071 and 18071 must also be free. The demo uses Linux host networking for the loopback-only workstation and worker. It keeps its database in temporary storage. No personal accounts or external mail are required.

```sh
npm run build
.venv/bin/playwright install chromium
tools/demo.sh up
KARYA_REHEARSE=1 .venv/bin/python -m tools.brief_smoke
```

The launcher opens separate authenticated browser sessions without displaying passwords or authenticator seeds. Leave the terminal open during the demo. Select each session from the window switcher.

1. **Asha, two minutes.** Open Work I manage. Check Completed, then the current weekly bar. Open In progress and show the two child records. Open the parent from the board and compare deadlines and assignees.
2. **Ravi, two minutes.** Open My work, select In progress and finish Prepare the presentation. Return to the dashboard and open the new completion. Reopen and finish again to show one task in the weekly history. The parent remains open.
3. **Noor, one minute.** Open the overdue research task and expand Reminder history. Compare the recipient and task link with the captured message in [Mailpit](http://127.0.0.1:18071).
4. **Jess, one minute.** Open Delivery desk, inspect Sent and its history, check the worker and open a zero count. No task membership was needed.
5. **Release evidence, one minute.** Show the [diagrams](diagrams/brief.md) and [test plan](test-plan.md). Show the [independent workflow release](https://github.com/vkeerthivikram/karya/actions/runs/50726865008). Use the demo accounts for the signed-in flow. The [public checks](verification.md) cover readiness and access denial. Mailpit demonstrates local capture only.

Press Enter to close the rehearsal. Run `tools/demo.sh down` to stop only the disposable stack. Restart it for a fresh scenario. For automated evidence run `.venv/bin/python -m tools.brief_smoke` on a fresh stack without KARYA_REHEARSE. It performs a real status change and writes synthetic screenshots under `.local/brief`. Repeating a login may wait for the next authenticator interval. The test expects one new message, so reset the fixture between runs.

## Rehearse with sample data

After installing the [README dependencies](../README.md#try-it-locally), run this from the repository root in a graphical desktop terminal. Allow two minutes for the walkthrough once Chromium is installed.

```sh
npm run build
.venv/bin/playwright install chromium
.venv/bin/python -c '
from tools.ui_character_smoke import fixture, sync_playwright
with fixture(viewer=2) as base, sync_playwright() as pw:
    browser = pw.chromium.launch(headless=False)
    page = browser.new_page(
        viewport={"width": 1440, "height": 900},
        color_scheme="dark",
        extra_http_headers={"x-fixture-user": "2"},
    )
    page.goto(base + "/projects/1/board")
    page.get_by_text("2 of 6 done").wait_for()
    input("Press Enter here to end the rehearsal. ")
    browser.close()
'
```

Leave the terminal open. [The UI test fixture](../tools/ui_character_smoke.py) opens a temporary board as Noor on a random loopback port. It uses a test identity and temporary SQLite data. Stay on the local board. The fixture skips login and disables mail, so use the full setup below to demonstrate approvals and delivery.

1. Point to **2 of 6 done**. Select **Due date → Overdue**. Only **Review the release notes** remains.
2. Open it. Asha owns **Check keyboard navigation**, already done. Noor owns the parent and makes the final decision.
3. Set **Status → Done**. Pause on the empty filtered board. Ask where the card went.
4. **Clear filters**. Find the card in Done and read **3 of 6 done**. Reload, then open **Analytics**. Show **1 recorded in recent activity** and **No overdue tasks**. The fixture starts with two completed tasks without recorded completion events, which explains the different counts.
5. Press Enter in the terminal to close the browser and discard the fixture. Run the command again for a fresh board.

## Prepare the full demonstration

Use a dedicated test workspace and three separate browser profiles. Tabs within one profile share the session. Use only addresses and projects you control. Keep passwords, QR codes, recovery codes, provider keys and personal inboxes off screen.

| Profile | Prepare before presenting | What it proves |
| --- | --- | --- |
| Admin | Complete setup and MFA. Configure and test mail privately. | Account approval, project access, removal and audit |
| Asha | Register, verify email, enrol TOTP and wait for approval | Manager creates a project and requests access |
| Noor | Register separately and leave the account pending | Member visibility, task ownership and final review |

If you already have approved test accounts, start with the project membership request. Use fresh MFA just before the presentation. If you show a reminder and escalation from an earlier run, redact them and tell the audience when you captured them. A real overdue task can send mail immediately and again later. Skip live mail unless the recipients and workspace are suitable for a test.

## Seven-minute walkthrough

| Time | Show | Say or verify |
| --- | --- | --- |
| 0:00–0:40 | Noor's pending screen. Admin opens **Settings → Approvals** and selects manager for Asha and member for Noor. | "Approval lets them enter the workspace. Which projects can Noor see?" |
| 0:40–1:30 | Asha clicks **Check access**, creates **Pilot launch**, opens **Team** and requests access for Noor. Refresh Noor's **Projects** before admin acceptance. | The project stays absent while the request is pending. |
| 1:30–2:00 | Admin accepts the project request. Refresh Noor's view. | The same user can now open Pilot launch. Point out the difference between the two approvals. |
| 2:00–3:00 | Asha creates **Review the release notes** for Noor, due tomorrow. Open it and add **Check keyboard navigation** for Asha, due today. | Show two owners, two deadlines and one parent. A parent with an open child cannot close. |
| 3:00–3:50 | Asha completes the child. Noor opens the parent, reviews the finished child, posts a comment and selects **Done**. | "The person doing the check and the person accepting the release can be different." Reload to confirm. |
| 3:50–4:50 | In an isolated mail test, Asha assigns **Confirm launch window** to Noor with a deadline four days ago. Open **Overdue** and compare the task ID with redacted mail evidence. | With default settings, Noor is eligible for overdue mail and Asha for escalation. A queue entry alone cannot prove inbox delivery. |
| 4:50–6:10 | Keep that second task open. Copy its link and note its deadline. Asha requests Noor's removal. Admin accepts. Refresh the link as Noor, then open the task as Asha. | Before approval Noor retains access. After approval the next read is denied. Asha owns the unfinished task with its original deadline. The completed review retains its history. |
| 6:10–7:00 | Asha closes the remaining test task and opens **Analytics**. | "We can explain who approved access, who finished each step and who inherited the deadline." End on the result. |

If you skip live mail, make **Confirm launch window** due next week and use it for the transfer. Explain overdue delivery separately. For an optional extra minute, open **AI assistant → Plan** on approved sample content. Ask "What three checks should we do before launch?" Edit a suggestion and stop at review. Model requests may incur charges.

## If something interrupts the demo

- If access is missing, select **Check access** or refresh in the correct profile. Check the workspace role and the project request.
- If the parent won't close, check for open children and prerequisites. Switch to the parent assignee.
- If the admin sees another MFA prompt, pause screen sharing. Authenticate as the same admin and verify the action before you resume.
- If mail is slow, show the deadline and audit status. Avoid repeat sends. Use a redacted receipt if available or describe the [disposable integration test](../verify_local.py), which checks SMTP delivery, escalation, duplicate suppression, transfer and revocation.
- If you have only 30 seconds left, play the [captioned recording](media/karya.webm). It demonstrates task completion and persistence. It does not show authentication, access changes or mail.

After the demo, close any open reminder test tasks, sign out of all profiles and stop the temporary fixture. Leave shared projects and production configuration untouched.
