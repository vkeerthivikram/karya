"""Run python -m tools.dispatch_smoke after a production build. No live identities."""

import os
from pathlib import Path
from playwright.sync_api import expect, sync_playwright
from tools.ui_character_smoke import fixture


def capture(page, name):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
    if folder := os.getenv("KARYA_CAPTURE_DIR"):
        page.screenshot(path=Path(folder) / (name + ".png"), animations="disabled")


def move(page, tid, status, expected=200):
    with page.expect_response(lambda r: r.url.endswith(f"/api/tasks/{tid}") and r.request.method == "PATCH") as response:
        page.locator(".properties select").select_option(status)
    assert response.value.status == expected, response.value.status
    if expected == 200:
        expect(page.locator(".taskPanel")).to_have_count(0)
    else:
        expect(page.locator(".receipt span")).to_have_count(0)


def exercise(base, browser):
    errors = []

    def visit(uid, path, width=1280):
        page = browser.new_page(viewport={"width": width, "height": 850},
                                color_scheme="dark" if width == 320 else "light",
                                extra_http_headers={"X-Fixture-User": str(uid)})
        page.set_default_timeout(9000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base + path)
        return page

    board = "/projects/1/board"
    lead = visit(1, "/dashboard")
    lead.get_by_role("button", name="1 overdue").click()
    expect(lead.locator("#overdue")).to_be_focused()
    lead.goto(base + board)
    expect(lead.get_by_text("2 of 6 done")).to_be_visible()
    lead.get_by_role("button", name="New task", exact=True).first.click()
    title = lead.get_by_label("Task title")
    title.fill("   ")
    lead.locator('select[name="owner"]').select_option("2")
    lead.locator('input[name="due"]').fill("2032-05-03T14:30")
    with lead.expect_response("**/api/do/create") as bad:
        title.press("Control+Enter")
    assert bad.value.status == 422
    expect(lead.get_by_role("alert")).to_contain_text("Check title")
    expect(lead.locator(".receipt span")).to_have_count(0)
    expect(lead.locator('select[name="owner"]')).to_have_value("2")
    capture(lead, "failed-save")
    lead.get_by_role("alert").click()
    title.fill("Prepare launch handout")
    with lead.expect_response("**/api/do/create") as created:
        title.press("Control+Enter")
    assert created.value.ok
    tid = created.value.json()["id"]
    expect(lead.locator(".receipt")).to_contain_text(f"K-{tid} · Assigned to Noor Ali")
    expect(lead.get_by_text("2 of 7 done")).to_be_visible()
    capture(lead, "assigned")
    member = visit(2, "/my-tasks", 320)
    member.locator(".taskRow").first.wait_for()
    member.keyboard.press("/")
    expect(member.locator("#search")).to_be_focused()
    member.locator("#search").fill(f"K-{tid}")
    match = member.locator(f'.taskRow[data-task-id="{tid}"]')
    expect(match).to_contain_text("Prepare launch handout")
    match.click()
    expect(member.locator(".properties")).to_contain_text("Noor Ali")
    expect(member.locator(".properties")).to_contain_text("2032")
    expect(member.get_by_role("button", name="Edit", exact=True)).to_have_count(0)
    move(member, tid, "Done")
    lead.reload()
    expect(lead.get_by_text("3 of 7 done")).to_be_visible()
    member.goto(base + board)
    expect(member.get_by_text("3 of 7 done")).to_be_visible()
    member.locator(f'[data-task-id="{tid}"]').click()
    move(member, tid, "To do")
    lead.reload()
    expect(lead.get_by_text("2 of 7 done")).to_be_visible()
    print(f"K-{tid} failed save, creator assignment, assignee search and verified close/reopen 2/7 → 3/7 → 2/7")
    lead.locator('[data-task-id="3"]').click()
    expect(lead.locator(".reviewSlip")).to_contain_text("Noor Ali")
    move(lead, 3, "Done", 403)
    expect(lead.get_by_role("alert")).to_contain_text("Parent assignee must review")
    expect(lead.locator(".properties select")).to_have_value("In progress")
    member.goto(base + board)
    member.locator('[data-task-id="3"]').click()
    expect(member.locator(".reviewSlip")).to_contain_text("Ready for your review")
    capture(member, "review")
    move(member, 3, "Done")
    member.reload()
    expect(member.get_by_text("3 of 7 done")).to_be_visible()
    lead.goto(base + "/projects/1/list")
    lead.get_by_role("button", name="Due first").click()
    expect(lead.locator(".taskRow").first).to_have_attribute("data-task-id", "3")
    lead.locator(f'[data-task-id="{tid}"]').click()
    lead.get_by_role("button", name="Edit", exact=True).click()
    lead.locator('select[name="owner"]').select_option("1")
    with lead.expect_response("**/api/do/edit") as edited:
        lead.get_by_role("button", name="Save task").click()
    assert edited.value.ok
    expect(lead.locator(".receipt")).to_contain_text("Assigned to Asha Patel")
    member.goto(base + "/my-tasks")
    member.locator(".taskRow").first.wait_for()
    expect(member.locator(f'[data-task-id="{tid}"]')).to_have_count(0)
    lead.locator(".batchPanel summary").click()
    lead.get_by_text("Select this page").click()
    expect(lead.locator(".batchPanel summary")).to_contain_text("7 selected")
    lead.get_by_text("Clear selection").click()
    lead.get_by_role("button", name="Mine", exact=True).click()
    expect(lead.locator(".taskRow")).to_have_count(5)
    lead.goto(base + "/inbox")
    lead.locator(".trail").first.wait_for()
    capture(lead, "activity")
    print("Parent review denial and rollback, owner close, sorting, reassignment, batch selection, Mine and inbox passed")
    lead.goto(base + "/dashboard")
    lead.get_by_role("button", name="My tasks", exact=False).click()
    lead.wait_for_url("**/my-tasks")
    lead.goto(base + "/projects/1/calendar")
    lead.get_by_role("button", name="Next month").click()
    lead.get_by_role("button", name="Back to this month").click()
    expect(lead.locator(".calendar [data-today]")).to_be_visible()
    lead.goto(base + "/projects/1/timeline")
    lead.locator(".todayPin").first.wait_for()
    lead.keyboard.press("Control+k")
    search = lead.get_by_role("combobox", name="Search workspace")
    search.fill(f"K-{tid}")
    search.press("Enter")
    expect(lead.locator(".taskRead h2")).to_have_text("Prepare launch handout")
    lead.locator(".history summary").click()
    expect(lead.locator(".history .trail").first).to_be_visible()
    lead.get_by_role("button", name="Archive", exact=True).click()
    expect(lead.locator(".taskPanel")).to_have_count(0)
    lead.goto(base + "/projects/1/archive")
    lead.get_by_role("button", name="Restore", exact=True).click()
    expect(lead.locator(".receipt")).to_contain_text("restored")
    print("Dashboard navigation, calendar reset, timeline, Quick Open exact ID, history and archive/restore passed")
    member.goto(base + "/admin/approvals")
    expect(member.get_by_text("Admin access required")).to_be_visible()
    member.goto(base + "/projects/2/board")
    expect(member.get_by_text("Page unavailable")).to_be_visible()
    pending = visit(4, "/", 320)
    expect(pending.get_by_text("Waiting for admin approval")).to_be_visible()
    capture(pending, "pending")
    admin = visit(3, "/admin/approvals", 320)
    for panel in ["approvals", "users", "ownership", "ai", "email", "audit"]:
        admin.goto(base + "/admin/" + panel)
        admin.locator(".settingPanel").first.wait_for()
        capture(admin, "admin-" + panel)
    login = visit(1, "/settings")
    login.route("**/api/state", lambda route: route.fulfill(status=401, json={"detail": "Sign in"}))
    login.route("**/api/local/setup", lambda route: route.fulfill(json={"needed": False}))
    for path, label in [("/login", "Welcome back"), ("/register", "Request access")]:
        login.goto(base + path)
        expect(login.locator(".entryBody h1")).to_have_text(label)
        capture(login, path[1:])
    assert not errors, errors
    print("Pending, denied admin and inaccessible project, six admin panels, local login and registration rendering passed")


if __name__ == "__main__":
    with fixture(viewer=1) as base, sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("KARYA_CHROMIUM"))
        exercise(base, browser)
        browser.close()
