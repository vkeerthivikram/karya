"""Isolated browser regression. Run from repo root with PYTHONPATH=. and local Postgres."""
import os
import secrets
import subprocess
import sys
import time
import tempfile
from pathlib import Path

import httpx
import pyotp
from playwright.sync_api import sync_playwright

name = "sweep_" + secrets.token_hex(6)
url = "http://127.0.0.1:8196"
axe = Path(".local/sweep/node_modules/axe-core/axe.min.js")
errors = []


def database(op):
    subprocess.run(["docker", "exec", "karya-local-postgres", op, "-U", "postgres", name], check=True)


def scan(page, view):
    if not axe.exists():
        raise RuntimeError("Install axe-core under .local/sweep")
    page.evaluate("document.fonts.ready")
    page.evaluate("Promise.all(document.getAnimations().filter(a=>a.effect?.getTiming().iterations!==Infinity).map(a=>a.finished.catch(()=>{})))")
    if not page.evaluate("!!window.axe"):
        page.add_script_tag(path=str(axe))
    issues = page.evaluate("""async () => (await axe.run(document, {
      runOnly: {type:'tag', values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}
    })).violations.map(v=>[v.id,v.nodes.length,v.nodes[0].target,v.nodes[0].failureSummary.slice(0,200)])""")
    print(view, "axe", issues)
    if issues:
        errors.append(view)


def exercise(engine, token):
    browser = engine.launch(executable_path=os.getenv("KARYA_WEBKIT") if engine.name == "webkit" else None)
    try:
        print(engine.name, browser.version)
        ctx = browser.new_context(viewport={"width": 1280, "height": 800})
        page = ctx.new_page()
        page.set_default_timeout(6500)
        page.on("pageerror", lambda err: errors.append(str(err)[:120]))
        page.goto(url + "/login")
        page.get_by_text("Welcome back", exact=True).wait_for()
        if engine.name == "chromium":
            scan(page, "login")
        ctx.add_cookies([dict(url=url + "/api/", name="__session", value=token,
                              secure=True, httpOnly=True, sameSite="Strict")])
        for path, selector in [("/dashboard", ".horizon"), ("/projects/1/board", ".card"),
                               ("/tasks/1", ".taskRead"), ("/projects/1/assistant", "[aria-label='Prompt']"),
                               ("/settings", "article input")]:
            page.goto(url + path)
            page.locator(selector).first.wait_for()
            if engine.name == "chromium":
                scan(page, path)
            for width in (320, 390, 1280):
                page.set_viewport_size({"width": width, "height": 800})
                page.evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
                    errors.append((engine.name, path, width))
            if path.endswith("/board"):
                page.keyboard.press("Control+k")
                page.get_by_role("combobox", name="Search workspace").wait_for()
                page.keyboard.press("Escape")
                page.get_by_role("combobox", name="Search workspace").wait_for(state="hidden")
                page.get_by_role("button", name="Theme", exact=True).click()
                if engine.name == "chromium":
                    scan(page, "dark board")
                page.locator(".card").first.click()
                page.locator(".taskRead").wait_for()
                page.keyboard.press("Escape")
                page.locator(".taskRead").wait_for(state="hidden")
            if path.endswith("assistant") and engine.name == "chromium":
                requests = []
                def hold(route):
                    requests.append(route)
                page.route("**/api/do/ai", hold)
                page.get_by_label("Task context").select_option("1")
                page.get_by_label("Prompt").fill("Summarize the work")
                page.get_by_role("button", name="Generate").click()
                page.wait_for_function("document.querySelector('[aria-label=\"AI action\"]').disabled")
                assert requests[0].request.post_data_json["id"] == 1
                page.reload()
                page.get_by_label("Prompt").wait_for()
                assert len(requests) == 1
                assert page.get_by_role("button", name="Generate").is_enabled()
                print("Reload while AI request pending: no replay and form usable")
                page.get_by_label("Prompt").fill("Review priorities")
                with page.expect_request("**/api/do/ai"):
                    page.get_by_role("button", name="Generate").click()
                page.get_by_role("link", name="Dashboard", exact=True).click()
                page.locator(".horizon").wait_for()
                page.go_back()
                page.get_by_label("Prompt").wait_for()
                assert len(requests) == 2
                requests[-1].fulfill(json={"answer": "Previous view response"})
                page.wait_for_function("!document.querySelector('[aria-label=\"AI action\"]').disabled")
                assert not page.get_by_text("Previous view response").count()
                print("Delayed AI response discarded after navigation")
        print(engine.name, "navigation, keyboard, reload and widths finished")
    finally:
        browser.close()


def run():
    os.environ.update(KARYA_WORKSTATION="1", KARYA_SMTP_PORT="1",
        DATABASE_URL="postgresql+psycopg://postgres:" + Path(".local/workspace/postgres").read_text()
        + "@127.0.0.1:55498/" + name)
    database("createdb")
    server = None
    logs = tempfile.TemporaryFile(mode="w+")
    try:
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
        from models import Session, User, Project, Member, Task, now, engine
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "workstation:app",
            "--port", "8196", "--host", "127.0.0.1", "--no-access-log", "--timeout-graceful-shutdown", "5"], stderr=logs)
        with httpx.Client(base_url=url, headers={"X-Karya":"1"}) as client:
            for _ in range(60):
                try:
                    if client.get("/api/config").is_success:
                        break
                except httpx.ConnectError:
                    time.sleep(.2)
            assert server.poll() is None
            creds = {"email":"browser@karya.test","password":secrets.token_hex(15)}
            seed = client.post("/api/local/setup", json=creds).raise_for_status().json()["secret"]
            while time.time()%30 > 27:
                time.sleep(.1)
            token = client.post("/api/local/login", json={**creds,"code":pyotp.TOTP(seed).now()}).raise_for_status().cookies["__session"]
        with Session.begin() as s:
            u = s.query(User).one()
            u.role = "manager"
            s.add(Project(id=1, name="Browser checks", manager=u.id))
            s.flush()
            s.add(Member(project=1,user=u.id,active=True))
            s.add(Task(id=1,project=1,creator=u.id,owner=u.id,title="Keyboard navigation",due=now()+300000))
        with sync_playwright() as pw:
            for browser in (pw.chromium,pw.firefox,pw.webkit):
                try:
                    exercise(browser,token)
                except Exception as exc:
                    print(browser.name, str(exc)[:500])
                    errors.append(browser.name)
        engine.dispose()
        assert not errors, errors
    finally:
        if server:
            server.terminate()
            server.wait(timeout=35)
        database("dropdb")
        logs.seek(0)
        output = logs.read()
        logs.close()
        print(output)
        assert "ERROR:" not in output and "Application shutdown complete." in output


if __name__ == "__main__":
    run()
