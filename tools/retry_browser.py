import os, secrets, time, subprocess, sys, statistics, concurrent.futures
from pathlib import Path
import httpx, pyotp
from playwright.sync_api import sync_playwright

db = "perf_" + secrets.token_hex(6)


def docker(op):
    subprocess.run(
        ["docker", "exec", "karya-local-postgres", op, "-U", "postgres", db], check=True
    )


os.environ.update(
    KARYA_WORKSTATION="1",
    KARYA_SMTP_PORT="1",
    DATABASE_URL="postgresql+psycopg://postgres:"
    + Path(".local/workspace/postgres").read_text()
    + "@127.0.0.1:55498/"
    + db,
)
host = "http://127.0.0.1:8194"
docker("createdb")
server = None
try:
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    from models import Session, User, Task, Member, Project, now

    server = subprocess.Popen(
        [
            sys.executable,
            "-c",
            """
import uvicorn,workstation,contextvars
from sqlalchemy import event
from models import engine
counter=contextvars.ContextVar("queries",default=None)
@event.listens_for(engine,"before_cursor_execute")
def record(*args):
 c=counter.get()
 if c is not None:c.append(1)
@workstation.app.middleware("http")
async def count(request,call_next):
 c=[]
 counter.set(c)
 r=await call_next(request)
 r.headers["X-Queries"]=str(len(c))
 return r
uvicorn.run(workstation.app,host="127.0.0.1",port=8194,access_log=False,log_level="warning",timeout_graceful_shutdown=30)
""",
        ]
    )
    with httpx.Client(base_url=host, headers={"X-Karya": "1"}, timeout=30) as api:
        for _ in range(100):
            try:
                assert api.get("/api/config").json()["workstation"]
                break
            except httpx.ConnectError:
                time.sleep(0.15)
        account = {"email": "benchmark@karya.test", "password": secrets.token_hex(18)}
        secret = (
            api.post("/api/local/setup", json=account)
            .raise_for_status()
            .json()["secret"]
        )
        login = api.post(
            "/api/local/login", json={**account, "code": pyotp.TOTP(secret).now()}
        ).raise_for_status()
        token = login.cookies["__session"]
        api.headers["Cookie"] = "__session=" + token
        with Session.begin() as s:
            u = s.query(User).one()
            u.role = "manager"
            uid = u.id
            s.add(Project(id=1, name="Benchmark", manager=uid))
            s.flush()
            s.add(Member(project=1, user=uid, active=True))

        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context()
            ctx.add_cookies(
                [
                    dict(
                        url=host + "/api/",
                        name="__session",
                        value=token,
                        secure=True,
                        httpOnly=True,
                        sameSite="Strict",
                    )
                ]
            )
            page = ctx.new_page()
            page.set_default_timeout(12000)
            page.on("pageerror", lambda e: print("page error", str(e)[:100]))
            page.goto(host + "/projects/1/board")
            page.get_by_role("button", name="New task", exact=True).first.click()
            page.get_by_label("Task title").fill("Retry after refresh failure")

            page.locator(".taskEdit [name=due]").fill(
                time.strftime("%Y-%m-%dT%H:%M", time.localtime(time.time() + 300000))
            )

            def drop(route):
                assert route.fetch().status == 200
                route.abort()

            page.route("**/api/do/create", drop, times=1)
            page.get_by_role("button", name="Save task").click()
            page.get_by_role("alert").wait_for()
            page.route(
                "**/api/state",
                lambda r: r.fulfill(status=503, json={"detail": "Unavailable"}),
            )
            with page.expect_response(
                lambda resp: resp.url.endswith("/api/do/create")
            ) as result:
                page.get_by_role("button", name="Save task").click()
            assert result.value.json()["replayed"]
            page.locator(".taskEdit").wait_for(state="hidden")
            assert not page.get_by_role("button", name="Save task").count()
            page.get_by_text("Saved. Refresh", exact=False).click()
            page.unroute("**/api/state")
            page.get_by_text("Refresh workspace", exact=True).click()
            page.locator(".card").wait_for()
            assert len(api.get("/api/state").json()["tasks"]) == 1
            print("Response lost after commit, one task on retry")
            page.route(
                "**/api/tasks/*",
                lambda r: r.fulfill(status=409, json={"detail": "Conflict"}),
                times=1,
            )
            page.locator(".card").click()
            page.locator(".properties select").first.select_option("In progress")
            page.get_by_text("Conflict", exact=False).wait_for()
            assert page.locator(".properties select").first.input_value() == "To do"
            print("Optimistic rollback passed")
            observer = ctx.new_page()
            observer.goto(host + "/projects/1/board")
            observer.locator(".lane").first.locator(".card").wait_for()
            page.locator(".properties select").first.select_option("In progress")
            observer.locator(".lane").nth(1).locator(".card").wait_for(timeout=7000)
            print("Second tab received PATCH")
            b.close()
finally:
    if server:
        server.terminate()
        server.wait(timeout=45)
    from models import engine

    engine.dispose()
    docker("dropdb")
