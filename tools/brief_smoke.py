"""Check sign-in, weekly reporting and delivery on a disposable Compose stack."""

from pathlib import Path
import json, os, subprocess, time
import httpx, pyotp
from playwright.sync_api import sync_playwright, expect

BASE = "http://127.0.0.1:8177"
MAIL = "http://127.0.0.1:18071"
directory = Path(os.getenv("KARYA_CAPTURE_DIR", ".local/brief"))
directory.mkdir(parents=True, exist_ok=True)


def capture(page, name):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
    page.screenshot(path=directory / (name + ".png"), animations="disabled")


def run(browser):
    people = json.loads(
        subprocess.check_output(
            [
                "tools/demo.sh",
                "exec",
                "-T",
                "web",
                "cat",
                ".local/workspace/people.json",
            ]
        )
    )
    errors = []

    def visit(name, width=1360):
        page = browser.new_page(
            viewport={"width": width, "height": 900},
            reduced_motion="reduce",
            color_scheme="dark" if width < 600 else "light",
        )
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(9000)
        person = people[name]
        for _ in range(2):
            response = page.request.post(
                BASE + "/api/local/login",
                headers={"X-Karya": "1"},
                data=dict(
                    email=person["email"],
                    password=person["password"],
                    code=pyotp.TOTP(person["seed"]).now(),
                ),
            )
            if response.ok:
                break
            time.sleep(31 - time.time() % 30)
        assert response.ok, response.status
        page.goto(BASE + "/dashboard")
        expect(page.locator(".workTabs")).to_be_visible()
        capture(page, name + "-home")
        return page

    assert httpx.get(BASE + "/api/ready").json()["ready"]
    if os.getenv("KARYA_REHEARSE") == "1":
        pages = [visit(name) for name in ("Asha", "Ravi", "Noor", "Jess")]
        mail = browser.new_page()
        mail.goto(MAIL)
        pages[0].bring_to_front()
        input("Demo ready. Press Enter to close the rehearsal windows. ")
        return
    for _ in range(30):
        messages = httpx.get(MAIL + "/api/v1/messages").json()["messages"]
        if messages:
            break
        time.sleep(1)
    assert (
        len(messages) == 1 and messages[0]["To"][0]["Address"] == "noor@example.invalid"
    )
    text = httpx.get(MAIL + "/api/v1/message/" + messages[0]["ID"]).json()["Text"]
    assert "Research and collect relevant data" in text and "Overdue" in text
    mail = browser.new_page()
    mail.goto(MAIL)
    mail.get_by_text(messages[0]["Subject"], exact=True).first.click(timeout=8000)
    mail.get_by_text("Plain text", exact=False).first.click(
        timeout=6000
    ) if mail.get_by_text("Plain text", exact=False).count() else None
    mail.wait_for_load_state("networkidle")
    capture(mail, "mail")
    lead = visit("Asha")
    lead.locator(".workTabs a").last.focus()
    lead.keyboard.press("Enter")
    expect(lead.locator(".reportWin")).to_contain_text("1 completed")
    capture(lead, "managed")
    lead.locator(".reportBars a").first.click()
    expect(lead.locator(".emptyReport")).to_be_visible()
    lead.go_back()
    lead.locator(".reportCards a").nth(1).click()
    expect(lead.locator(".reportRow")).to_have_count(2)
    capture(lead, "filtered")
    lead.locator(".reportRow").first.click()
    expect(lead.locator(".taskPanel")).to_be_visible()
    capture(lead, "detail")
    lead.keyboard.press("Escape")
    expect(lead.locator(".reportRow")).to_have_count(2)
    member = visit("Ravi", 390)
    member.locator(".workTabs a").nth(1).click()
    expect(member.locator(".reportWin")).to_contain_text("0 completed")
    capture(member, "mine")
    member.locator(".reportCards a").nth(1).click()
    expect(member.locator(".reportRow")).to_have_count(1)
    member.locator(".reportRow").first.click()
    member.locator(".properties select").select_option("Done")
    expect(member.locator(".taskPanel")).to_have_count(0)
    expect(member.locator(".emptyReport")).to_be_visible()
    member.locator(".reportHead a").click()
    expect(member.locator(".reportWin")).to_contain_text("1 completed")
    member.locator(".reportWin").click()
    expect(member.locator(".reportRow")).to_contain_text("Prepare the presentation")
    capture(member, "week")
    admin = visit("Jess")
    admin.get_by_role("link", name="Delivery desk").click()
    expect(admin.locator(".reportWin")).to_contain_text("Running")
    capture(admin, "operations")
    admin.locator(".reportCards a").filter(has_text="Sent").click()
    expect(admin.locator(".reportRow")).to_have_count(1)
    admin.locator(".reportRow summary").click()
    capture(admin, "history")
    assert not errors, errors
    print(
        "Compose readiness, SMTP inbox, authenticated role dashboards, drill-downs, completion, weekly refresh and attempt history passed."
    )


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=os.getenv("KARYA_REHEARSE") != "1",
            executable_path=os.getenv("KARYA_CHROMIUM"),
        )
        run(browser)
        browser.close()
