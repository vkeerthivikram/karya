# Give an end-to-end Karya demo

[Watch the narrated tour](media/karya-tour.mp4) · [Watch the short version](media/karya.webm) · [Local setup](../README.md#try-it-locally) · [Architecture](architecture.md)

Open with the problem. **“A release review is late. Can the right person finish it, and what happens if that person leaves the project?”** Keep the same project and names throughout. Let the audience predict what will happen before you change roles.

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

Leave the terminal open. This launches a temporary board as Noor using [the UI test fixture](../tools/ui_character_smoke.py). It uses a random loopback port, synthetic identity, temporary SQLite data and disabled mail delivery. Stay on the local board. The fixture skips login, so use the full setup below for approvals and mail.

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

If you already have approved test accounts, start with the project membership request. Use fresh MFA just before the presentation. Keep a redacted example of a prior reminder and escalation available if you have one. Label it as previous evidence. A real overdue task can send mail immediately and again later. Skip live mail unless the recipients and workspace are suitable for a test.

## Seven-minute walkthrough

| Time | Show | Say or verify |
| --- | --- | --- |
| 0:00–0:40 | Noor’s pending screen. Admin opens **Settings → Approvals** and selects manager for Asha and member for Noor. | “Approval lets them enter the workspace. Which projects can Noor see?” |
| 0:40–1:30 | Asha clicks **Check access**, creates **Pilot launch**, opens **Team** and requests access for Noor. Refresh Noor’s **Projects** before admin acceptance. | The project stays absent while the request is pending. |
| 1:30–2:00 | Admin accepts the project request. Refresh Noor’s view. | The same user can now open Pilot launch. Point out the difference between the two approvals. |
| 2:00–3:00 | Asha creates **Review the release notes** for Noor, due tomorrow. Open it and add **Check keyboard navigation** for Asha, due today. | Show two owners, two deadlines and one parent. A parent with an open child cannot close. |
| 3:00–3:50 | Asha completes the child. Noor opens the parent, reviews the finished child, posts a comment and selects **Done**. | “The person doing the check and the person accepting the release can be different.” Reload to confirm. |
| 3:50–4:50 | In an isolated mail test, Asha assigns **Confirm launch window** to Noor with a deadline four days ago. Open **Overdue** and compare the task ID with redacted mail evidence. | With default settings, Noor is eligible for overdue mail and Asha for escalation. A queue entry alone cannot prove inbox delivery. |
| 4:50–6:10 | Keep that second task open. Copy its link and note its deadline. Asha requests Noor’s removal. Admin accepts. Refresh the link as Noor, then open the task as Asha. | Before approval Noor retains access. After approval the next read is denied. Asha owns the unfinished task with its original deadline. The completed review retains its history. |
| 6:10–7:00 | Asha closes the remaining test task and opens **Analytics**. | “We can explain who approved access, who finished each step and who inherited the deadline.” End on the result. |

If you skip live mail, make **Confirm launch window** due next week and use it for the transfer. Explain overdue delivery separately. For an optional extra minute, open **AI assistant → Plan** on approved sample content. Ask “What three checks should we do before launch?” Edit a suggestion and stop at review. Model requests may incur charges.

## If something interrupts the demo

- **Access still missing** — use Check access or refresh in the correct profile. Check both the workspace role and the project request.
- **Parent cannot close** — inspect open children and prerequisites, then switch to the parent assignee.
- **Admin sees another MFA prompt** — pause screen sharing, authenticate as the same admin and resume after verifying the action.
- **Mail is slow** — show the deadline and audit status. Avoid repeat sends. Use a redacted receipt if available or describe the [disposable integration test](../verify_local.py), which checks SMTP delivery, escalation, duplicate suppression, transfer and revocation.
- **Only 30 seconds left** — play the [captioned recording](media/karya.webm). It demonstrates task completion and persistence. It does not show authentication, access changes or mail.

After the demo, close any open reminder test tasks, sign out of all profiles and stop the temporary fixture. Leave shared projects and production configuration untouched.
