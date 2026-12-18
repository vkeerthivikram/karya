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
host = "http://127.0.0.1:8193"
docker("createdb")
server = None
try:
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    from models import Session, User, Task, Member, Project, now
    from models import engine

    with engine.connect() as connection:
        print("Database", connection.exec_driver_sql("select version()").scalar())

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
uvicorn.run(workstation.app,host="127.0.0.1",port=8193,access_log=False,log_level="warning",timeout_graceful_shutdown=30)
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

        def full(_=0, scope="full"):
            st = time.perf_counter()
            path = "/api/state"
            total = queries = count = 0
            while path:
                resp = api.get(path, headers={"X-Karya-View": scope}).raise_for_status()
                total += len(resp.content)
                queries += int(resp.headers["x-queries"])
                count += 1
                after = resp.json().get("more")
                path = f"/api/tasks?after={after}" if after else None
            return [round(1000 * (time.perf_counter() - st), 1), count, total, queries]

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
            page.add_init_script("""window.long=[];new PerformanceObserver(list=>long.push(...list.getEntries().map(x=>x.duration))).observe({type:'longtask',buffered:true})
   window.frames=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(performance.now()))))
   window.boardReady=new Promise(resolve=>{const o=new MutationObserver(()=>{if(document.querySelector('.card')){o.disconnect();resolve(frames())}});o.observe(document,{childList:true,subtree:true})})""")
            last = 0
            for n in [30, 300, 1500]:
                with Session.begin() as s:
                    s.add_all(
                        [
                            Task(
                                id=i,
                                project=1,
                                creator=uid,
                                owner=uid,
                                title=f"Review monthly report {i}",
                                body="a" * 200,
                                status=["To do", "In progress", "Done"][i % 3],
                                due=now() + 360000,
                            )
                            for i in range(last + 1, n + 1)
                        ]
                    )
                last = n
                full()
                samples = [full() for i in range(7)]
                print(
                    "snapshot",
                    n,
                    "median ms",
                    statistics.median(x[0] for x in samples),
                    "requests,bytes,SQL",
                    samples[0][1:],
                )
                scoped = [full(scope="board:1") for i in range(7)]
                print(
                    "scoped",
                    n,
                    "median ms",
                    statistics.median(x[0] for x in scoped),
                    "requests,bytes,SQL",
                    scoped[0][1:],
                )
                board = []
                opens = []
                updates = []
                patches = []
                page.on(
                    "response",
                    lambda r, patches=patches: (
                        patches.append(r.status)
                        if r.request.method == "PATCH"
                        else None
                    ),
                )
                for trial in range(3):
                    page.goto(host + "/projects/1/board")
                    page.locator(".card").first.wait_for()
                    board.append(round(page.evaluate("boardReady")))
                    assert (
                        sum(
                            map(int, page.locator(".lane h3 small").all_text_contents())
                        )
                        == n
                    )
                    assert 0 < page.locator(".card").count() <= min(n, 96)
                    dom = page.evaluate("document.querySelectorAll('*').length")
                    opens.append(
                        round(
                            page.evaluate(
                                """async()=>{const st=performance.now();document.querySelector('.card').click();while(!document.querySelector('.taskRead')) await frames();return (await frames())-st}"""
                            )
                        )
                    )
                    updates.append(
                        round(
                            page.evaluate(
                                """async()=>{const st=performance.now();const el=document.querySelector('.properties select');el.value=el.value==='To do'?'In progress':'To do';el.dispatchEvent(new Event('change',{bubbles:true}));while(document.querySelector('.taskRead')&&performance.now()-st<9000)await frames();return (await frames())-st}"""
                            )
                        )
                    )
                    assert not page.locator(".taskRead").count()
                    resources = page.evaluate(
                        """performance.getEntriesByType('resource').filter(r=>r.name.includes('/api/state')||r.name.includes('/api/tasks?')).length"""
                    )
                    assert resources == 1, resources
                    assert patches == [200] * (trial + 1), patches
                print(
                    n,
                    "board ms",
                    board,
                    "open ms",
                    opens,
                    "update ms",
                    updates,
                    "DOM",
                    dom,
                    "last longest task ms",
                    page.evaluate("Math.max(0,...long)"),
                )
            scroll = page.locator(".lane").first.locator("div").first
            with page.expect_response(
                lambda r: "/api/boards/1/lane" in r.url
            ) as loaded:
                scroll.evaluate("el=>el.scrollTop=el.scrollHeight")
            assert loaded.value.status == 200
            scroll.evaluate("el=>el.scrollTop=el.scrollHeight")
            page.wait_for_function(
                "Array.from(document.querySelectorAll('.lane:first-child .card')).some(el=>Number(el.dataset.taskId)>102)"
            )
            print("Scrolled into second page")
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
                times = sorted(x[0] for x in ex.map(full, range(20)))
                print("5 concurrent reads,20 snapshots", times)
                times = sorted(
                    x[0] for x in ex.map(lambda i: full(i, "board:1"), range(20))
                )
            print("5 concurrent reads,20 boards", times)
            seen = set()
            for status, lane in (
                api.get("/api/state", headers={"X-Karya-View": "board:1"})
                .json()["board"]
                .items()
            ):
                while True:
                    for t in lane["tasks"]:
                        assert t["id"] not in seen
                        seen.add(t["id"])
                    if not lane["next"]:
                        break
                    lane = (
                        api.get(
                            "/api/boards/1/lane",
                            params={"status": status, "after": lane["next"]},
                        )
                        .raise_for_status()
                        .json()
                    )
            assert len(seen) == 1500
            routes = {
                "dashboard": "Dashboard",
                "my-tasks": "My tasks",
                "projects": "Projects",
                "calendar": "All dates",
                "inbox": "Inbox",
                "settings": "Settings",
                **{
                    "projects/1/" + name: name.title()
                    for name in (
                        "list",
                        "calendar",
                        "timeline",
                        "analytics",
                        "team",
                        "archive",
                    )
                },
                "projects/1/assistant": "AI assistant",
                "tasks/1500": "Board",
            }
            for route, view in routes.items():
                timings = []
                for trial in range(3):
                    page.goto(host + "/" + route, wait_until="commit")
                    timing = page.evaluate(
                        """async view => {
                      const ready = () => {
                        const el = document.querySelector('article[data-view="' + view + '"]');
                        return el && el.querySelector("h1") &&
                          !el.querySelector('p[role=status]') &&
                          (view !== "Board" || document.querySelector(".taskRead"));
                      };
                      if (!ready()) await new Promise(resolve => {
                        const observer = new MutationObserver(() => {
                          if (ready()) {observer.disconnect(); resolve()}
                        });
                        observer.observe(document, {childList:true, subtree:true});
                        setTimeout(resolve, 12000);
                      });
                      if (!ready()) throw Error("View failed: " + view);
                      return await window.frames();
                    }""",
                        view,
                    )
                    timings.append(round(timing))
                print(
                    "route",
                    route,
                    timings,
                    "median",
                    statistics.median(timings),
                    "DOM",
                    page.locator("*").count(),
                )
                if view in ("Calendar", "All dates", "Timeline"):
                    container = ".timeline" if view == "Timeline" else ".calendar"
                    first = page.locator(container + " button").first
                    first.wait_for()
                    first.evaluate("""button => {
                      const scroller = button.closest('[style*="overflow-y: auto"]');
                      if (scroller) scroller.scrollTop = scroller.scrollHeight;
                    }""")
                    page.locator(container + " button").filter(
                        has_text="Review monthly report 1500"
                    ).wait_for()
            # Exercise the actual editor, including a committed write and drawer close.
            from sqlalchemy import text

            with Session.begin() as s:
                s.execute(
                    text(
                        "UPDATE tasks SET status='To do', details=json_build_object('blocked', id-1) WHERE id BETWEEN 2 AND 1498"
                    )
                )
            edits = []
            queries = []
            for trial in range(3):
                page.goto(host + "/tasks/1500")
                page.get_by_role("button", name="Edit", exact=True).click()
                page.locator("select[name=blocked]").select_option("1498")
                page.locator(".taskEdit input[name=title]").fill(f"Chain edit {trial}")
                with page.expect_response(
                    lambda r: r.url.endswith("/api/do/edit")
                ) as saved:
                    elapsed = page.evaluate("""async () => {
                      const start = performance.now();
                      document.querySelector(".taskEdit").requestSubmit();
                      while (document.querySelector(".taskEdit") && performance.now()-start < 20000)
                        await frames();
                      return (await frames()) - start;
                    }""")
                assert saved.value.status == 200, saved.value.text()[:250]
                assert not page.locator(".taskEdit").count()
                queries.append(int(saved.value.headers["x-queries"]))
                edits.append(round(elapsed))
                task = api.get("/api/tasks/1500").raise_for_status().json()
                assert (
                    task["details"]["blocked"] == 1498
                    and task["title"] == f"Chain edit {trial}"
                )
            print("Dependency edit ms", edits, "SQL", queries)
            b.close()
            if Path(".local/load-venv/bin/locust").exists():
                subprocess.run(
                    [
                        ".local/load-venv/bin/locust",
                        "-f",
                        "tools/locustfile.py",
                        "--host",
                        host,
                        "--headless",
                        "-u",
                        "5",
                        "-r",
                        "5",
                        "-t",
                        "8s",
                        "--only-summary",
                    ],
                    env=dict(os.environ, KARYA_TEST_COOKIE=token),
                    check=True,
                )
            from sqlalchemy import text

            with Session.begin() as s:
                s.execute(
                    text("SELECT setval(pg_get_serial_sequence('tasks','id'),1500)")
                )

            def post(op, payload):
                return api.post(
                    "/api/do/" + op,
                    json={"project": 1, **payload},
                    headers={"Idempotency-Key": "concurrent-test-" + op},
                )

            for op, payload in [
                ("create", dict(title="Single", owner=uid, due=now() + 250000)),
                ("plan", dict(titles=["One", "Two"], owner=uid, due=now() + 250000)),
                (
                    "comment",
                    dict(
                        id=1,
                        version=api.get("/api/tasks/1").json()["version"],
                        body="Single",
                    ),
                ),
            ]:
                with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                    answers = list(
                        ex.map(
                            lambda i: post(op, payload).raise_for_status().json(),
                            range(4),
                        )
                    )
                assert sum(bool(a.get("replayed")) for a in answers) == 3
                print(op, "concurrent retries passed")
            assert (
                post(
                    "create", dict(title="Different", owner=uid, due=now() + 250000)
                ).status_code
                == 409
            )
            with Session() as s:
                assert s.query(Task).count() == 1503
            page = None
finally:
    if server:
        server.terminate()
        server.wait(timeout=45)
    from models import engine

    engine.dispose()
    docker("dropdb")
