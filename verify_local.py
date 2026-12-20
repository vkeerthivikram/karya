"""Integration test with a temporary PostgreSQL DB and test-only SMTP server."""

import os, sys, secrets, time, subprocess, re
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path
import httpx, pyotp
from playwright.sync_api import sync_playwright

name = "check_" + secrets.token_hex(6)
smtp = "karya-" + name


def docker(*args):
    subprocess.run(["docker", *args], check=True)


def sql(*args):
    docker("exec", "karya-local-postgres", *args, "-U", "postgres", name)


pw = Path(".local/workspace/postgres").read_text()
env = dict(
    os.environ,
    KARYA_WORKSTATION="1",
    KARYA_SMTP_PORT="11026",
    DATABASE_URL=f"postgresql+psycopg://postgres:{pw}@127.0.0.1:55498/{name}",
)
url = "http://127.0.0.1:8188"


def mail(endpoint):
    return (
        httpx.get("http://127.0.0.1:18026/api/v1/" + endpoint).raise_for_status().json()
    )


def letters():
    return mail("messages")["messages"]


def code(email):
    for _ in range(25):
        for m in letters():
            if m["To"][0]["Address"] == email:
                return re.search(
                    "Verification code: ([a-f0-9]+)", mail("message/" + m["ID"])["Text"]
                )[1]
        time.sleep(0.2)
    raise AssertionError("No verification mail")


def req(actor, op="", expected=200, **kw):
    headers = {"X-Karya": "1", "Cookie": "__session=" + actor}
    r = (
        httpx.post(url + "/api/do/" + op, headers=headers, json=kw)
        if op
        else httpx.get(url + "/api/state", headers=headers)
    )
    assert r.status_code == expected, (op, r.status_code)
    return r.json()


credentials = {}


def check_themes(page, view):
    switch = page.get_by_role("button", name="Theme", exact=True)
    for mode, accent in [("light", "#ae2d56"), ("dark", "#ff91aa")]:
        if page.evaluate("getComputedStyle(document.documentElement).colorScheme") != mode:
            switch.click()
        assert page.evaluate(
            "getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()"
        ) == accent
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if directory := os.getenv("KARYA_THEME_PREVIEWS"):
            page.screenshot(path=Path(directory) / f"{view}-{mode}.png", animations="disabled")
    switch.click()


def register(browser, user):
    email = user + "@karya.test"
    page = browser.new_context().new_page()
    page.set_default_timeout(7000)
    page.goto(url + ("/dashboard?entry=first" if user == "admin" else ""))
    page.wait_for_url(url + "/login")
    if user == "admin":
        page.get_by_text("Set up Karya", exact=True).wait_for()
        for width, height in [(320, 640), (390, 844), (768, 1024), (1440, 900)]:
            page.set_viewport_size(dict(width=width, height=height))
            page.evaluate("document.fonts.ready")
            assert page.evaluate("document.body.scrollWidth<=innerWidth"), width
            if os.getenv("KARYA_CAPTURE") and width in (390, 1440):
                page.screenshot(path=f"docs/setup-{width}.png", full_page=True)
        check_themes(page, "setup")
    elif user == "lead":
        page.get_by_text("Register", exact=True).wait_for()
        check_themes(page, "login")
    page.locator("[name=email]").fill(email)
    password = secrets.token_hex(14)
    credentials[user] = password
    if user != "admin":
        page.get_by_text("Register", exact=True).click()
        page.wait_for_url(url + "/register")
    page.locator("[name=password]").fill(password)
    page.locator("[name=confirm]").fill(password)
    if user == "admin":
        page.get_by_text("Create admin account", exact=True).click()
    else:
        page.get_by_text("Request access", exact=True).last.click()
        page.locator("[name=code]").wait_for()
        page.locator("[name=code]").fill(code(email))
        page.get_by_text("Verify", exact=True).click()
    assert page.locator(".factor svg").bounding_box()["width"] >= 144
    page.locator("summary").click()
    secret = page.locator("code").inner_text()
    credentials[user + "-factor"] = secret
    page.locator("[name=code]").fill("invalid")
    page.get_by_text("Verify", exact=True).click()
    page.get_by_role("alert").wait_for()
    # Avoid submitting an expiring code during the browser round trip.
    while time.time() % 30 > 28:
        time.sleep(0.1)
    first_factor = pyotp.TOTP(secret).now()
    page.locator("[name=code]").fill(first_factor)
    with page.expect_response(
        lambda r: r.url.endswith("/api/local/login") and r.status == 200
    ) as response:
        page.get_by_text("Verify", exact=True).click()
    assert response.value.json() == {"signedIn": True}
    cookie = next(c for c in page.context.cookies() if c["name"] == "__session")
    assert cookie["secure"] and cookie["httpOnly"] and cookie["sameSite"] == "Strict"
    assert abs(cookie["expires"] - time.time() - 7 * 86400) < 10
    assert "__session" not in page.evaluate("document.cookie")
    token = cookie["value"]
    page.locator(".app, .trust").first.wait_for()
    if user == "admin":
        page.get_by_text("Welcome to Karya").wait_for()
    else:
        page.get_by_text("Waiting for admin approval").wait_for()
    page.reload()

    if user == "admin":
        page.get_by_text("Welcome to Karya").wait_for()
        page.wait_for_url(url + "/dashboard?entry=first")
        check_themes(page, "dashboard")
        assert not req(token)["projects"] and not req(token)["tasks"]
        assert httpx.get(url + "/api/local/setup", headers={"X-Karya": "1"}).json() == {
            "needed": False
        }
        assert (
            httpx.post(
                url + "/api/local/setup",
                headers={"X-Karya": "1"},
                json={"email": email, "password": password},
            ).status_code
            == 409
        )
        page.get_by_role("link", name="Monthly AI usage").click()
        page.wait_for_url(url + "/admin/ai")
        page.get_by_role("link", name="Email", exact=True).click()
        page.wait_for_url(url + "/admin/email")
        page.locator(".mailSettings").get_by_text(
            "reminders@krya-mail.vkvikram.com", exact=False
        ).wait_for()
        assert page.locator(".mailSettings select").count() == 0
        page.go_back()
        page.wait_for_url(url + "/admin/ai")
        assert (
            page.get_by_role("link", name="Reminders & AI").get_attribute(
                "aria-current"
            )
            == "page"
        )
        # Age just the isolated session, leaving the browser clock and MFA intact.
        sql(
            "psql",
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            "UPDATE web_sessions SET authenticated=authenticated-7200, expires=expires-7200",
        )
        with page.expect_response(lambda r: r.url.endswith("/api/state")) as renewal:
            page.reload()
        page.wait_for_url(url + "/admin/ai")
        assert "Max-Age=604800" in (renewal.value.header_value("set-cookie") or "")
        save = page.get_by_role("button", name="Save settings")
        with page.expect_response(
            lambda r: r.url.endswith("/api/do/settings")
        ) as stale:
            save.click()
        assert stale.value.status == 428
        confirm = page.get_by_role("dialog", name="Confirm your identity")
        confirm.get_by_text("Cancel action").click()
        save.click()
        confirm.locator("[name=email]").fill(email)
        confirm.locator("[name=password]").fill(password)
        confirm.get_by_role("button", name="Sign in").click()
        confirm.locator("[name=code]").wait_for()
        while pyotp.TOTP(secret).now() == first_factor or time.time() % 30 > 28:
            time.sleep(0.25)
        confirm.locator("[name=code]").fill(pyotp.TOTP(secret).now())
        confirm.get_by_role("button", name="Verify").click()
        page.get_by_text("Settings saved", exact=False).wait_for()
        req(token, expected=401)
        token = next(
            c["value"] for c in page.context.cookies() if c["name"] == "__session"
        )
        assert req(token)["me"]["role"] == "admin"
        print(
            "Sliding renewal, separate MFA freshness, cancellation and session rotation passed"
        )
        page.get_by_role("link", name="Dashboard").click()
        page.get_by_role("button", name="Manage access").click()
        for panel in [
            "Approvals",
            "Users",
            "Ownership",
            "Reminders & AI",
            "Email",
            "Audit log",
        ]:
            page.get_by_role("link", name=panel, exact=True).click()
            assert page.locator(".settingPanel:visible").count() == 1
            assert page.locator(".settingPanel").count() == 1
        page.get_by_role("link", name="Dashboard").click()
        page.get_by_role("heading", name="Workspace control").wait_for()
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        page.keyboard.press("Control+k")
        search = page.get_by_role("combobox", name="Search workspace")
        search.fill("no-such-result")
        page.get_by_text("No matches.", exact=False).wait_for()
        search.fill("")
        search.press("ArrowDown")
        search.press("Enter")
        page.locator("h1").get_by_text("My tasks").wait_for()
        page.locator("#search").press_sequentially("missing")
        assert page.locator("#search").input_value() == "missing"
        page.get_by_text("Clear filters").click()
        assert not page.locator("#search").input_value()
        page.get_by_role("button", name="Theme").click()
        for width in (320, 390, 768, 1280):
            page.set_viewport_size(dict(width=width, height=800))
            page.keyboard.press("Control+k")
            search.wait_for()
            assert page.evaluate("document.body.scrollWidth<=innerWidth"), width
            search.press("Escape")
            search.wait_for(state="hidden")
        print(
            "Quick open, empty results, keyboard navigation, clear filters and narrow layout passed"
        )
        print("First-admin lock, QR sizing and empty workspace navigation passed")
    else:
        page.get_by_text("Waiting for admin approval").wait_for()
    return token, page


server = None
sql("createdb")
try:
    docker(
        "run",
        "--rm",
        "-d",
        "--name",
        smtp,
        "-p",
        "127.0.0.1:11026:1025",
        "-p",
        "127.0.0.1:18026:8025",
        "axllent/mailpit:v1.27.8",
    )
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True
    )
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "workstation:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8188",
            "--no-access-log",
        ],
        env=env,
    )
    for _ in range(50):
        try:
            if httpx.get(url + "/api/config").json()["workstation"]:
                break
        except httpx.ConnectError:
            time.sleep(0.2)
    assert server.poll() is None
    with sync_playwright() as p:
        b = p.chromium.launch()
        (root, admin_page), (lead, lead_page), (employee, worker) = [
            register(b, u) for u in ["admin", "lead", "employee"]
        ]
        print(
            "Email verification, invalid TOTP rejection, login and pending state passed"
        )

        def mail_access(token):
            headers = {"X-Karya": "1", "Cookie": "__session=" + token}
            return httpx.get(url + "/api/local/mail", headers=headers)

        assert mail_access(root).status_code == 200
        assert mail_access(root).json()["sender"] == "reminders@krya-mail.vkvikram.com"
        assert (
            httpx.post(
                url + "/api/local/mail",
                json={"sender": "other@example.invalid"},
                headers={"X-Karya": "1", "Cookie": "__session=" + root},
            ).status_code
            == 422
        )
        assert mail_access(employee).status_code == 403
        assert (
            httpx.post(
                url + "/api/local/mail",
                json={},
                headers={"X-Karya": "1", "Cookie": "__session=" + employee},
            ).status_code
            == 403
        )
        assert set(mail_access(root).json()) == {"configured", "managed", "sender"}
        print("Mail settings access control and credential redaction passed")
        manager = req(lead)["me"]["id"]
        member = req(employee)["me"]["id"]
        req(employee, "project", 403, title="Deny")
        admin_page.goto(url + "/admin/approvals")
        for email, role in [
            ("lead@karya.test", "manager"),
            ("employee@karya.test", "member"),
        ]:
            row = admin_page.locator(".settingPanel:visible .row", has_text=email)
            row.locator("select").select_option(role)
            row.wait_for(state="hidden")
        lead_page.get_by_text("Check access").click()
        preview = lead_page.locator(".monthPreview")
        current_month = preview.locator("h2").inner_text()
        preview.get_by_label("Show next month").click()
        assert preview.locator("h2").inner_text() != current_month
        preview.get_by_text("Today", exact=True).click()
        assert preview.locator("h2").inner_text() == current_month
        lead_page.get_by_role("button", name="Create project", exact=True).click()
        lead_page.get_by_label("Project name").fill("Research")
        lead_page.get_by_role("dialog").get_by_text(
            "Create project", exact=True
        ).last.click()
        lead_page.get_by_role("link", name="Team", exact=True).click()
        pid = req(lead)["projects"][0]["id"]
        lead_page.locator(".row", has_text="Employee").get_by_text(
            "Request access", exact=True
        ).click()
        lead_page.get_by_text("Pending approval", exact=True).wait_for()
        assert not req(employee)["projects"]
        admin_page.reload()
        admin_page.get_by_role("button", name="accept", exact=True).click()
        admin_page.get_by_text("There are no pending requests.").wait_for()
        lead_page.reload()
        lead_page.get_by_role("link", name="Board", exact=True).click()
        lead_page.get_by_role("button", name="New task", exact=True).first.click()
        lead_page.get_by_label("Task title").fill("Research")
        lead_page.locator(".taskEdit [name=owner]").select_option(str(member))
        lead_page.locator(".taskEdit [name=due]").fill(
            time.strftime("%Y-%m-%dT%H:%M", time.localtime(time.time() - 345600))
        )
        lead_page.get_by_text("Save task", exact=True).click()
        lead_page.locator(".card").wait_for()
        check_themes(lead_page, "board")
        t = req(lead)["tasks"][0]["id"]
        print(
            "Browser approvals, project creation, membership, assignee and backdated deadline passed"
        )
        worker.set_viewport_size(dict(width=390, height=844))
        worker.get_by_text("Check access").click()
        worker.wait_for_url(url + "/dashboard")
        worker.get_by_role("heading", name="My day", exact=True).wait_for()
        worker.goto(url + f"/projects/{pid}/board")
        worker.locator(".card").wait_for()
        worker.get_by_role("button", name="Theme", exact=True).click()
        worker.reload()
        worker.locator(".card").wait_for()
        assert worker.evaluate("document.documentElement.classList.contains('dark')")
        worker.evaluate("""() => {
          window.motionLog = [];
          document.addEventListener("animationstart", e => motionLog.push(e.animationName));
        }""")
        worker.get_by_role("button", name="Quick open").click()
        search = worker.get_by_role("combobox", name="Search workspace")
        search.fill(f"#{t}")
        search.press("Enter")
        worker.get_by_role("dialog", name="Task details").wait_for()
        worker.wait_for_function("motionLog.includes('task-panel')")
        assert worker.locator(".taskRead h2").inner_text() == "Research"
        if directory := os.getenv("KARYA_THEME_PREVIEWS"):
            worker.screenshot(path=Path(directory) / "details-dark.png", animations="disabled")
        assert worker.get_by_role("button", name="Edit", exact=True).count() == 0
        worker.keyboard.press("Escape")
        worker.get_by_role("link", name="List", exact=True).click()
        worker.locator(".taskRow .avatar").wait_for()
        assert worker.evaluate("document.body.scrollWidth<=innerWidth")
        print("Task ID lookup, details and mobile assignee layout passed")
        listing = url + f"/projects/{pid}/list"
        worker.wait_for_url(listing)
        worker.locator("#search").fill("Research")
        worker.wait_for_url(listing + "?q=Research")
        worker.reload()
        assert worker.locator(".taskRow").get_attribute("href") == f"/tasks/{t}"
        worker.locator(".taskRow").click()
        worker.wait_for_url(url + f"/tasks/{t}")
        worker.reload()
        worker.locator(".taskRead").wait_for()
        worker.go_back()
        worker.wait_for_url(listing + "?q=Research")
        assert worker.locator("#search").input_value() == "Research"
        worker.go_forward()
        worker.locator(".taskRead").wait_for()
        worker.keyboard.press("Escape")
        worker.wait_for_url(listing + "?q=Research")
        worker.locator("#search").fill("")
        probe = worker.context.new_page()
        probe.set_default_timeout(7000)
        probe.goto(url + f"/?task={t}")
        probe.wait_for_url(url + f"/tasks/{t}")
        probe.locator(".taskRead").wait_for()
        probe.keyboard.press("Escape")
        probe.wait_for_url(url + f"/projects/{pid}/board")
        for route, status in [
            ("/admin/users", 403),
            ("/admin/email", 403),
            ("/projects/999999/board", 404),
            ("/tasks/999999", 404),
            ("/unknown", 404),
        ]:
            probe.goto(url + route)
            probe.get_by_text(f"Karya / {status}").wait_for()
            assert not probe.locator(".card,.taskRead,.settingPanel").count()
        probe.goto(url + "/projects")
        probe.locator(".projectLink").click()
        probe.wait_for_url(url + f"/projects/{pid}/board")
        probe.locator("nav a", has_text="Calendar").click()
        probe.get_by_role("button", name="Next month").click()
        probe.wait_for_url("**/calendar?month=*")
        shown = probe.locator("article h2").first.inner_text()
        probe.reload()
        assert probe.locator("article h2").first.inner_text() == shown
        probe.close()
        worker.evaluate(
            "window.motionLog=[]; document.addEventListener('animationstart', e => motionLog.push(e.animationName))"
        )
        print(
            "History, reload, filtered list, direct task link, legacy URL, 403 and 404 passed"
        )
        time.sleep(7)
        received = [
            (m["Subject"], m["To"][0]["Address"])
            for m in letters()
            if m["Subject"].startswith("Karya")
        ]
        assert (
            len(received) == 2
            and any("Escalation" in x and y == "lead@karya.test" for x, y in received)
            and any("Overdue" in x and y == "employee@karya.test" for x, y in received)
        ), received
        print("Background SMTP reminder, escalation and duplicate suppression passed")
        req(lead, "manual", project=pid, id=t, version=1)
        req(lead, "manual", 429, project=pid, id=t, version=1)
        worker.set_viewport_size(dict(width=1280, height=800))
        worker.get_by_role("link", name="Board", exact=True).click()
        destination = worker.locator(".lane").nth(1)
        worker.locator(".card").drag_to(destination)
        destination.locator(".card[data-moved]").wait_for()
        worker.wait_for_function("motionLog.includes('place-task')")
        assert req(employee)["tasks"][0]["status"] == "In progress"
        assert not worker.locator(".lane[data-target]").count()
        worker.emulate_media(reduced_motion="reduce")
        worker.evaluate("motionLog.length = 0")
        assert destination.locator(".card").get_attribute("href") == f"/tasks/{t}"
        destination.locator(".card").click()
        worker.get_by_role("dialog", name="Task details").wait_for()
        worker.keyboard.press("Escape")
        worker.keyboard.press("Control+k")
        search.wait_for()
        worker.keyboard.press("Escape")
        worker.wait_for_selector("[data-moved]", state="detached")
        assert worker.evaluate("motionLog") == []
        worker.get_by_role("link", name="Dashboard", exact=True).click()
        worker.get_by_role("link", name="Underway · 1").click()
        worker.locator(f'.dashboardDetail .taskRow[data-task-id="{t}"]').wait_for()
        lead_page.goto(url + "/dashboard")
        lead_page.locator(".distribution").wait_for()
        assert lead_page.locator(".distribution rect").nth(1).get_attribute("width") == "1"
        lead_page.locator(".week button").first.click()
        lead_page.locator(".deadlineDetail").wait_for()
        assert lead_page.locator(".taskRow").count() == 0
        lead_page.get_by_role("button", name="Clear filters").click()
        lead_page.locator(".taskRow").wait_for()
        print(
            "Confirmed board move, drawer motion, day filtering and reduced motion passed"
        )
        lead_page.set_viewport_size(dict(width=1440, height=900))
        original = req(employee)["tasks"][0]
        assert original["id"] == t and original["status"] == "In progress"
        ready = Barrier(2)

        def race(actor, status):
            with httpx.Client() as client:
                ready.wait(timeout=10)
                result = client.patch(
                    url + f"/api/tasks/{t}",
                    headers={"X-Karya": "1", "Cookie": "__session=" + actor,
                             "Idempotency-Key": secrets.token_hex(16)},
                    json={"status": status, "project": pid, "version": original["version"]},
                )
                return result.status_code, status

        with ThreadPoolExecutor(2) as pool:
            results = sorted(pool.map(race, [lead, employee], ["To do", "Done"]))
        assert [code for code, _ in results] == [200, 409], results
        saved = req(employee)["tasks"][0]
        assert saved["status"] == results[0][1] and saved["version"] == original["version"] + 1
        req(lead, "status", project=pid, id=t, version=saved["version"], status="In progress")
        print("Simultaneous PM and employee edits: one persisted, stale update rejected")
        lead_page.goto(url + f"/projects/{pid}/team")
        lead_page.get_by_text("Project settings", exact=True).click()
        lead_page.locator("[name=workflow]").fill("Review")
        lead_page.locator("[name=milestones]").fill("Delivery")
        lead_page.get_by_text("Save project", exact=True).click()
        lead_page.get_by_text("Project saved", exact=False).wait_for()
        lead_page.get_by_role("link", name="Board", exact=True).click()
        lead_page.locator(".lane h3", has_text="Review").wait_for()
        lead_page.get_by_text("No tasks in Review", exact=True).wait_for()
        lead_page.get_by_role("button", name="New task", exact=True).first.click()
        lead_page.get_by_label("Task title").fill("Work item")
        lead_page.locator(".moreFields summary").click()
        lead_page.locator("[name=labels]").fill("priority")
        lead_page.get_by_text("Save task", exact=True).click()
        lead_page.locator(".card", has_text="Work item").click()
        lead_page.locator(".taskMeta", has_text="priority").wait_for()
        lead_page.locator(".discussion textarea").fill("Please review")
        lead_page.get_by_label("Mention teammate").select_option(str(member))
        lead_page.locator("[name=attachment]").set_input_files(
            dict(
                name="summary.txt", mimeType="text/plain", buffer=b"verified attachment"
            )
        )
        lead_page.get_by_text("Post comment", exact=True).click()
        lead_page.locator(".note", has_text="Please review").wait_for()
        with lead_page.expect_download() as download:
            lead_page.get_by_text("summary.txt", exact=True).click()
        assert download.value.path().read_bytes() == b"verified attachment"
        lead_page.get_by_role("button", name="Archive", exact=True).click()
        lead_page.get_by_role("link", name="Archive", exact=True).click()
        lead_page.get_by_role("button", name="Restore", exact=True).click()
        lead_page.get_by_text("No archived tasks.").wait_for()
        lead_page.get_by_role("link", name="Timeline", exact=True).click()
        lead_page.locator(".timeline", has_text="Work item").wait_for()
        print(
            "Custom stage, create, labels, mention, attachment round trip, archive, restore and timeline passed"
        )
        worker.locator(".unread").wait_for()
        worker.get_by_role("link", name="Inbox").click()
        worker.get_by_text("Mention", exact=False).first.wait_for()
        worker.get_by_text("Mark all read").click()
        worker.get_by_text("Mark all read").wait_for(state="hidden")
        lead_page.get_by_role("link", name="List", exact=True).click()
        lead_page.get_by_text("Bulk edit", exact=False).click()
        lead_page.get_by_label("Bulk action").select_option("priority")
        lead_page.locator("label", has_text="Work item").locator("input").check()
        lead_page.get_by_text("Apply changes").click()
        lead_page.locator(".taskRow", has_text="Work item").get_by_text(
            "High"
        ).wait_for()
        lead_page.get_by_role("button", name="Save current view").click()
        lead_page.reload()
        lead_page.locator(".saved summary").click()
        assert (
            lead_page.locator(".saved a").first.get_attribute("href")
            == f"/projects/{pid}/list"
        )
        lead_page.locator(".taskRow", has_text="Work item").click()
        lead_page.get_by_text("Add subtask").click()
        lead_page.get_by_label("Task title").fill("Split")
        lead_page.get_by_text("Save task", exact=True).click()
        lead_page.locator(".taskRow", has_text="Split").click()
        lead_page.get_by_text("Convert to standalone task").click()
        lead_page.locator(".taskRead").wait_for(state="hidden")
        assert not next(x for x in req(lead)["tasks"] if x["title"] == "Split")[
            "parent"
        ]

        lead_page.locator(".taskRow", has_text="Split").click()
        lead_page.get_by_role("button", name="Edit", exact=True).click()
        lead_page.locator("[name=template]").check()
        lead_page.locator("[name=recur]").select_option("7")
        lead_page.locator(".taskEdit [name=body]").fill("**Reusable**")
        lead_page.get_by_text("Save task", exact=True).click()
        lead_page.get_by_role("button", name="New task", exact=True).first.click()
        lead_page.get_by_label("Use template").select_option(label="Split")
        assert (
            lead_page.locator(".taskEdit textarea[name=body]").input_value()
            == "**Reusable**"
        )
        lead_page.get_by_label("Task title").fill("Dependent task")
        lead_page.locator(".moreFields summary").click()
        blocker = next(x for x in req(lead)["tasks"] if x["title"] == "Split")
        lead_page.locator("[name=blocked]").select_option(str(blocker["id"]))
        lead_page.get_by_text("Save task", exact=True).click()
        lead_page.locator(".taskRow", has_text="Dependent task").click()
        lead_page.locator(".properties select").select_option("Done")
        lead_page.get_by_text("Finish the prerequisite first", exact=False).wait_for()
        lead_page.keyboard.press("Escape")
        lead_page.locator(".taskRow", has_text="Split").click()
        lead_page.locator(".properties select").select_option("Done")
        lead_page.locator(".taskRead").wait_for(state="hidden")
        assert len([x for x in req(lead)["tasks"] if x["title"] == "Split"]) == 2
        lead_page.locator(".taskRow", has_text="Dependent task").click()
        lead_page.locator(".properties select").select_option("Done")
        lead_page.locator(".taskRead").wait_for(state="hidden")
        lead_page.locator(".taskRow", has_text="Dependent task").click()
        lead_page.get_by_role("button", name="Duplicate", exact=True).click()
        lead_page.locator(".taskRead").wait_for(state="hidden")
        lead_page.locator(".taskRow", has_text="Dependent task").last.click()
        lead_page.once("dialog", lambda d: d.accept())
        lead_page.get_by_role("button", name="Delete", exact=True).click()
        lead_page.get_by_role("link", name="Archive", exact=True).click()
        assert any(
            x["title"] == "Dependent task" and x["archived"] == "trash"
            for x in req(lead)["tasks"]
        )
        lead_page.get_by_text("Trash", exact=True).wait_for()
        lead_page.get_by_role("button", name="Restore").click()
        lead_page.get_by_text("No archived tasks.").wait_for()
        lead_page.get_by_role("link", name="Analytics").click()
        lead_page.get_by_text("Recent completions").wait_for()
        admin_page.goto(url + "/admin/audit")
        admin_page.get_by_text("Service status").wait_for()
        print(
            "Template, dependency, recurrence, completion, duplicate, trash, restore, analytics and service status passed"
        )
        lead_page.goto(url + "/settings")
        lead_page.get_by_label("Display name").fill("Lead Editor")
        lead_page.get_by_text("Save preferences").click()
        lead_page.get_by_text("Preferences saved", exact=False).wait_for()
        assert req(lead)["me"]["name"] == "Lead Editor"
        print(
            "Cross-user mentions, read state, bulk edit, favourites, subtask promotion and profile passed"
        )
        lead_page.once("dialog", lambda d: d.accept())
        lead_page.get_by_text("Generate recovery codes").click()
        backup = lead_page.locator("pre").inner_text().splitlines()
        assert len(backup) == len(set(backup)) == 8
        recovered = b.new_page()
        recovered.set_default_timeout(7000)
        recovered.goto(url + "/login")
        recovered.get_by_text("Lost your authenticator?").click()
        recovered.locator("[name=email]").fill("lead@karya.test")
        recovered.locator("[name=password]").fill(credentials["lead"])
        recovered.locator("[name=recovery]").fill(backup[0])
        recovered.get_by_text("Verify", exact=True).click()
        recovered.locator("summary").click()
        seed = recovered.locator("code").inner_text()
        recovered.locator("[name=code]").fill(pyotp.TOTP(seed).now())
        recovered.get_by_text("Verify", exact=True).click()
        recovered.wait_for_url(url + "/dashboard")
        recovered.get_by_role("heading", name="Team overview", exact=True).wait_for()
        recovered.goto(url + f"/projects/{pid}/board")
        recovered.locator(".card").first.wait_for()
        req(lead, expected=401)
        lead = next(
            c["value"] for c in recovered.context.cookies() if c["name"] == "__session"
        )
        reused = httpx.post(
            url + "/api/local/login",
            headers={"X-Karya": "1"},
            json={
                "email": "lead@karya.test",
                "password": credentials["lead"],
                "recovery": backup[0],
            },
        )
        assert reused.status_code == 401
        print(
            "Recovery, replacement TOTP, revoked old session and rejected reused recovery code passed"
        )
        reset = b.new_page()
        reset.set_default_timeout(8000)
        reset.goto(url + "/login")
        reset.get_by_text("Forgot password?").click()
        reset.locator("[name=email]").fill("lead@karya.test")
        new_password = secrets.token_hex(14)
        reset.locator("[name=password]").fill(new_password)
        reset.locator("[name=confirm]").fill(new_password)
        reset.locator("[name=recovery]").fill(backup[1])
        initial_code = pyotp.TOTP(seed).now()
        while pyotp.TOTP(seed).now() == initial_code or time.time() % 30 > 27:
            time.sleep(0.25)
        reset.locator("[name=code]").fill(pyotp.TOTP(seed).now())
        reset.get_by_text("Verify", exact=True).click()
        reset.wait_for_url(url + "/dashboard")
        reset.get_by_role("heading", name="Team overview", exact=True).wait_for()
        reset.goto(url + f"/projects/{pid}/board")
        reset.locator(".card").first.wait_for()
        req(lead, expected=401)
        lead = next(
            c["value"] for c in reset.context.cookies() if c["name"] == "__session"
        )
        print(
            "Password reset required backup code and fresh TOTP and revoked prior session"
        )
        req(lead, "request", project=pid, user=member)
        req(root, "approve", project=pid, user=member, action="accept")
        worker.goto(url + f"/tasks/{t}")
        worker.get_by_text("Karya / 404").wait_for()
        worker.get_by_role("link", name="Return to dashboard").click()
        assert not req(employee)["tasks"] and req(lead)["tasks"][0]["owner"] == manager
        req(employee, "ai", 403, project=pid, mode="Summary")
        worker.reload()
        worker.get_by_text("Welcome to Karya").wait_for()
        worker.get_by_role("button", name="Sign out", exact=True).click()
        worker.get_by_text("Welcome back").wait_for()
        other = b.new_page()
        other.set_default_timeout(7000)
        other.goto(url + "/login")
        other.locator("[name=email]").fill("admin@karya.test")
        other.locator("[name=password]").fill(credentials["admin"])
        other.get_by_role("button", name="Sign in", exact=True).click()
        other.locator("[name=code]").wait_for()
        while time.time() % 30 > 27:
            time.sleep(0.2)
        other.locator("[name=code]").fill(pyotp.TOTP(credentials["admin-factor"]).now())
        other.get_by_text("Verify", exact=True).click()
        other.get_by_text("Welcome to Karya").wait_for()
        revoked = next(
            c["value"] for c in other.context.cookies() if c["name"] == "__session"
        )
        admin_page.goto(url + "/settings")
        admin_page.get_by_text("Sign out device", exact=True).click()
        admin_page.get_by_text("Sign out device", exact=True).wait_for(state="hidden")
        req(revoked, expected=401)
        assert req(root)["me"]["role"] == "admin"
        print(
            "Two distinct browser sessions, selective remote revocation and surviving current session passed"
        )
        admin_page.goto(url + "/admin/users")
        admin_page.once("dialog", lambda d: d.accept())
        admin_page.get_by_label("Role for Lead Editor").select_option("suspended")
        admin_page.wait_for_function(
            """()=>document.querySelector('[aria-label="Role for Lead Editor"]')?.value==="suspended" """
        )
        admin_page.goto(url + f"/projects/{pid}/board")
        admin_page.locator(".card").first.wait_for()
        assert req(root)["projects"][0]["manager"] == req(root)["me"]["id"]
        req(lead, expected=401)
        # Ownership only needs membership data, while Audit must still link to tasks.
        with admin_page.expect_response(lambda r: r.url.endswith("/api/state")) as state:
            admin_page.goto(url + "/admin/ownership")
        assert state.value.request.headers["x-karya-view"] == "summary"
        assert state.value.json()["tasks"] == []
        admin_page.locator(".settingPanel .row", has_text=f"Project #{pid}").wait_for()
        assert not admin_page.get_by_role("button", name="Transfer to").count()
        admin_page.get_by_role("link", name="Audit log", exact=True).click()
        admin_page.locator(f'.settingPanel a[href="/tasks/{t}"]').first.wait_for()
        print(
            "Departing manager suspension, automatic admin takeover and session revocation passed"
        )
        assert not any(c["name"] == "__session" for c in worker.context.cookies())
        req(employee, expected=401)
        print("Reload and browser logout passed")
        b.close()
    httpx.post(
        url + "/api/logout",
        headers={"X-Karya": "1", "Cookie": "__session=" + lead},
        json={},
    ).raise_for_status()
    req(lead, expected=401)
    sql("psql", "-c", "UPDATE web_sessions SET expires=0")
    req(root, expected=401)
    print("Expired session rejected")
    print("Cooldown, transfer, access revocation and logout passed")
finally:
    if server:
        server.terminate()
        server.wait()
    subprocess.run(["docker", "stop", smtp])
    sql("dropdb")
