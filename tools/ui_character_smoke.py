"""Test the production client and real write routes with a disposable SQLite fixture.

After npm run build, run: python -m tools.ui_character_smoke
Set KARYA_CHROMIUM to use a system Chromium and KARYA_CAPTURE_DIR for screenshots.
Identity is fixture-only; no live accounts, mail, or hosted services are used.
"""

from contextlib import contextmanager
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

from fastapi.staticfiles import StaticFiles
from playwright.sync_api import expect, sync_playwright
import httpx


def serve(port, dist="dist", extra=0, viewer=0):
    from fastapi import Request
    import uvicorn
    import delivery

    from main import app, check_api
    from models import Base, Config, Member, Project, Session, Task, User, engine, now

    Base.metadata.create_all(engine)
    with Session.begin() as session:
        session.add(Config(id=1))
        session.add(User(id=1, uid="fixture", email="ui@example.invalid", name="Asha Patel", role="manager"))
        session.add(Project(id=1, name="Pilot launch", manager=1))
        session.add(Project(id=2, name="Empty studio", manager=1))
        session.add(Member(project=1, user=1, active=True))
        session.add(Member(project=2, user=1, active=True))
        session.add(Task(id=1, project=1, owner=1, creator=1, title="Write the README", status="Done", due=now() + 86400))
        session.add(Task(id=2, project=1, owner=1, creator=1, title="Check mobile sign-in", status="To do", due=now() + 172800))

        if viewer:
            for uid, name, role in [(2, "Noor Ali", "member"), (3, "Jess Park", "admin"), (4, "Drew Lin", "pending")]:
                session.add(User(id=uid, uid=f"fixture{uid}", email=f"ui{uid}@example.invalid", name=name, role=role))
            session.add(Member(project=1, user=2, active=True))
            for tid, title, owner, status, offset, parent in [
                (3, "Review the release notes", 2, "In progress", -1, None),
                (4, "Check keyboard navigation", 1, "Done", 1, 3),
                (5, "Record the product tour", 1, "To do", 3, None),
                (6, "Prepare demo accounts", 2, "In progress", 5, None),
            ]:
                session.add(Task(id=tid, project=1, owner=owner, creator=1, title=title,
                                 status=status, due=now() + offset * 86400, parent=parent))
        for i in range(3, extra + 3):
            session.add(Task(
                id=i, project=1, owner=1, creator=1, title=f"Work {i}",
                status=("To do", "In progress", "Done")[i % 3], due=now() + 86400,
            ))

    def local_identity(request, session):
        check_api(request)
        uid = request.headers.get("x-fixture-user", "1") if viewer else "1"
        return session.get(User, int(uid))

    app.state.local_identity = local_identity
    delivery.smtp_transport = lambda *args: None

    class WorkspaceFiles(StaticFiles):
        async def get_response(self, path, scope):
            if "text/html" in Request(scope).headers.get("accept", "") and not Path(path).suffix:
                path = "index.html"
            return await super().get_response(path, scope)

    app.mount("/", WorkspaceFiles(directory=dist, html=True))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning", access_log=False)


def exercise(base):
    capture = os.getenv("KARYA_CAPTURE_DIR")
    if capture:
        Path(capture).mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        binary = os.getenv("KARYA_CHROMIUM")
        browser = playwright.chromium.launch(**({"executable_path": binary} if binary else {}))
        for width, height, theme, motion in (
            (1440, 950, "dark", "no-preference"),
            (390, 844, "light", "reduce"),
            (320, 700, "dark", "reduce"),
        ):
            context = browser.new_context(viewport={"width": width, "height": height}, color_scheme=theme, reduced_motion=motion)
            page = context.new_page()
            page.set_default_timeout(8000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base + "/projects/1/board")

            heading = page.get_by_role("heading", name="Pilot launch")
            expect(heading).to_be_visible()
            expect(heading).to_have_css("color", "rgb(255, 244, 248)")
            expect(page.locator('progress[aria-label="Tasks complete"]')).to_have_attribute("value", "1")
            expect(page.get_by_text("1 of 2 done")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            expect(page.locator(".dawnArt")).to_have_attribute("aria-hidden", "true")
            expect(page.locator(".dawnBirds")).to_have_count(0)
            start = page.locator(".dawnSun").evaluate("(el) => el.closest('.dawnArt').style.getPropertyValue('--sun-altitude')")
            if capture:
                page.screenshot(path=Path(capture) / f"karya-board-{theme}-{width}.png", animations="disabled")

            # Open the card via the keyboard, then use the normal task drawer.
            card = page.get_by_role("link", name="Check mobile sign-in", exact=False)
            card.focus()
            card.press("Enter")
            status = page.locator(".properties select").first
            expect(status).to_be_visible()
            with page.expect_response(lambda r: r.url.endswith("/api/tasks/2") and r.request.method == "PATCH") as finished:
                status.select_option("Done")
            assert finished.value.ok
            page.wait_for_url(base + "/projects/1/board")
            expect(page.locator(".dawnArt")).to_have_attribute("data-finish", "true")
            expect(page.get_by_text("2 of 2 done")).to_be_visible()
            expect(page.get_by_text("Every task is done.", exact=False)).to_be_visible()
            assert page.locator(".dawnSun").evaluate("(el) => el.closest('.dawnArt').style.getPropertyValue('--sun-altitude')") != start
            assert page.locator(".dawnBirds").bounding_box()["width"] >= 45
            if motion == "reduce":
                assert page.locator(".dawnSun").evaluate("(e) => getComputedStyle(e).transitionDuration") == "0s"
                assert page.locator(".dawnBirds").evaluate("(e) => getComputedStyle(e).animationName") == "none"
            if capture:
                page.screenshot(path=Path(capture) / f"karya-done-{theme}-{width}.png", animations="disabled")

            page.get_by_role("textbox", name="Filter tasks").fill("README")
            expect(page.get_by_text("The sunrise follows the full board.")).to_be_visible()
            expect(page.locator(".dawnBirds")).to_have_count(0)
            expect(page.locator(".dawnSun")).to_be_hidden()
            expect(page.locator(".projectStats progress")).to_have_count(0)
            page.get_by_role("button", name="Clear filters").click()
            expect(page.locator(".dawnArt")).to_have_attribute("data-finish", "true")

            context.set_offline(True)
            expect(page.locator(".dawnBirds")).to_have_count(0)
            expect(page.locator(".projectStats progress")).to_have_count(0)
            context.set_offline(False)
            page.get_by_role("button", name="Refresh workspace").click()
            expect(page.locator(".dawnBirds")).to_have_count(1)
            page.get_by_role("link", name="Check mobile sign-in", exact=False).click()
            expect(status).to_be_visible()
            with page.expect_response(lambda r: r.url.endswith("/api/tasks/2") and r.request.method == "PATCH") as reopened:
                status.select_option("To do")
            assert reopened.value.ok
            page.wait_for_url(base + "/projects/1/board")
            expect(page.get_by_text("1 of 2 done")).to_be_visible()
            expect(page.locator(".dawnBirds")).to_have_count(0)
            page.goto(base + "/projects/2/board")
            expect(page.get_by_text("Add the first task", exact=False)).to_be_visible()
            expect(page.locator(".dawnBirds")).to_have_count(0)

            expect(page.locator(".dawnSun")).to_be_hidden()
            expect(page.locator(".projectStats progress")).to_have_count(0)
            if capture:
                page.screenshot(path=Path(capture) / f"karya-empty-{theme}-{width}.png", animations="disabled")
            routes = [
                ("/dashboard", "Workspace briefing"),
                ("/my-tasks", "Personal planner"),
                ("/projects", "Workspace map"),
                ("/calendar", "Workspace calendar"),
                ("/inbox", "Dispatches"),
                ("/settings", "Workspace preferences"),
                ("/projects/1/list", "Task ledger"),
                ("/projects/1/calendar", "Project calendar"),
                ("/projects/1/timeline", "Project sequence"),
                ("/projects/1/analytics", "Project pulse"),
                ("/projects/1/team", "Project crew"),
                ("/projects/1/archive", "Project records"),
                ("/projects/1/assistant", "Astra"),
            ]
            for route, label in routes:
                page.goto(base + route)
                expect(page.locator(".viewKicker")).to_have_text(label)
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, route)
            page.goto(base + "/projects/999/board")
            expect(page.get_by_role("heading", name="Page unavailable")).to_be_visible()
            expect(page.locator(".dawnArt, .projectStats progress")).to_have_count(0)
            assert not errors, errors
            context.close()
            print(f"{width}px {theme}, motion {motion}: project progress, complete/reopen, filters, offline recovery, empty and unavailable boards, keyboard and 13 surfaces passed", flush=True)
        browser.close()


@contextmanager
def fixture(dist="dist", extra=0, viewer=0):
    if not (Path(dist) / "index.html").is_file():
        raise SystemExit("Build Karya first with npm run build.")
    with socket.socket() as socket_probe:
        socket_probe.bind(("127.0.0.1", 0))
        port = socket_probe.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="karya-ui-") as folder:
        env = dict(os.environ, DATABASE_URL=f"sqlite:///{folder}/fixture.db")
        server = subprocess.Popen(
            [sys.executable, "-m", __spec__.name, str(port), dist, str(extra), str(viewer)], env=env
        )
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("UI fixture stopped before startup")
                try:
                    httpx.get(base + "/api/config", timeout=0.5, trust_env=False).raise_for_status()
                    break
                except httpx.TransportError:
                    time.sleep(0.1)
            else:
                raise TimeoutError("UI fixture did not start")
            yield base
        finally:
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        serve(int(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
    else:
        with fixture() as base:
            exercise(base)
