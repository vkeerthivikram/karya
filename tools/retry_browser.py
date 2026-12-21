import os, secrets, time, subprocess, sys, concurrent.futures
from pathlib import Path

from tools.browser_server import wait_for_fixture
import httpx, pyotp
from playwright.sync_api import expect, sync_playwright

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

    server = subprocess.Popen([sys.executable, "-m", "tools.browser_server", "8194"])
    with httpx.Client(base_url=host, headers={"X-Karya": "1"}, timeout=30) as api:
        wait_for_fixture(api, server)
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

            page.route(
                "**/api/do/create",
                lambda route: route.fulfill(
                    status=200, json={"id": 1, "changed": [{}]}
                ),
                times=1,
            )
            page.get_by_role("button", name="Save task").click()
            alert = page.get_by_role("alert")
            expect(alert).to_contain_text("Unexpected response")
            expect(page.get_by_label("Task title")).to_have_value(
                "Retry after refresh failure"
            )
            alert.click()
            expect(alert).to_have_count(0)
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
            # A complete board already has every candidate for these filters.
            extra_reads = []
            observer.on(
                "request",
                lambda r: (
                    extra_reads.append(r.url) if r.url.endswith("/api/state") else None
                ),
            )
            query = observer.get_by_label("Filter tasks", exact=True)
            current = observer.locator('.lane[data-status="In progress"]')
            query.fill("No such task")
            expect(current.locator("h3 small")).to_have_text("0")
            expect(current.locator(".card")).to_have_count(0)
            query.fill("Retry")
            expect(current.locator("h3 small")).to_have_text("1")
            expect(current.locator(".card strong")).to_have_text(
                "Retry after refresh failure"
            )
            query.fill("")
            expect(current.locator(".card")).to_have_count(1)
            assert not extra_reads, extra_reads
            print("Complete Board filtered and cleared without a new snapshot")
            observer.close()

            with Session.begin() as s:
                s.add_all(
                    Task(
                        project=1,
                        owner=uid,
                        creator=uid,
                        due=now() + 300000,
                        title=f"History {i}",
                        archived="archive" if i > 60 else "",
                    )
                    for i in range(1, 161)
                )
            page.goto(host + "/projects/1/board")
            lane = page.locator(".lane").first
            with page.expect_response(lambda r: "/api/boards/1/lane" in r.url):
                lane.get_by_text("Load more").click()
            scroller = lane.locator("div").first
            scroller.evaluate("el => el.scrollTop = el.scrollHeight")
            late = lane.locator(".card").filter(has_text="History 60")
            late.click()
            page.locator(".taskRead h2", has_text="History 60").wait_for()
            # A reload keeps the history background. A later board-only fetch
            # would lose the selected card because it isn't on page one.
            reads = []
            page.on(
                "request",
                lambda r: (
                    reads.append(r.headers["x-karya-view"])
                    if r.url.endswith("/api/state")
                    else None
                ),
            )
            page.reload()
            page.locator(".discussion, .routeError").first.wait_for()
            assert not page.locator(".routeError").count(), (page.title(), reads)
            assert page.locator(".taskRead h2").inner_text() == "History 60"
            assert len(reads) == 1 and reads[0].startswith("task:"), reads
            page.keyboard.press("Escape")
            page.wait_for_url(host + "/projects/1/board")
            print("Reloaded second-page task with board history")

            # Hold a live board refresh after its HTTP response. Opening a
            # later card during this interval must not drop it on the floor.
            page.goto(host + "/projects/1/board")
            with page.expect_response(lambda r: "/api/boards/1/lane" in r.url):
                lane.get_by_text("Load more").click()
            expect(lane.get_by_text("Load more")).to_have_count(0)
            scroller.evaluate("el => el.scrollTop = el.scrollHeight")
            late.wait_for()
            focused = late.get_attribute("data-task-id")
            page.evaluate("""() => {
                const send = window.fetch;
                window.fetch = async (...args) => {
                    const response = await send(...args);
                    if (args[0] === '/api/state') {
                        window.fetch = send;
                        await new Promise(resolve => window.releaseState = resolve);
                    }
                    return response;
                };
            }""")
            with Session() as s:
                task = (
                    s.query(Task).filter_by(title="Retry after refresh failure").one()
                )
                url = f"/api/tasks/{task.id}"
                patch = {"project": 1, "version": task.version, "status": "To do"}

            def save_status(_):
                return api.patch(
                    url, json=patch, headers={"Idempotency-Key": "concurrent-status"}
                )

            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                replies = list(pool.map(save_status, range(2)))
            assert [r.status_code for r in replies] == [200, 200]
            assert sum(bool(r.json().get("replayed")) for r in replies) == 1
            assert (
                api.patch(
                    url, json=patch, headers={"Idempotency-Key": "stale-status"}
                ).status_code
                == 409
            )
            page.wait_for_function("typeof window.releaseState === 'function'")
            late.click()
            expect(page.locator(".taskRead h2")).to_have_text("History 60")
            with page.expect_response(
                lambda r: r.request.headers.get("x-karya-view") == "task:" + focused
            ):
                page.evaluate("window.releaseState()")
            expect(lane.locator("h3 small")).to_have_text("61")
            expect(page.locator(".taskRead h2")).to_have_text("History 60")
            print(
                "Concurrent PATCH retry, stale version and in-flight drawer refresh passed"
            )

            # The retry created one active task. The archive must stay out of
            # both the response and the totals on the two paginated routes.
            active = ["Retry after refresh failure"] + [
                f"History {i}" for i in range(1, 61)
            ]
            titles = page.locator(".taskRow strong")
            pager = page.locator(".inlineActions")

            def listing_response(view):
                return page.expect_response(
                    lambda r: (
                        r.url == host + "/api/state"
                        and r.request.headers.get("x-karya-view") == view
                    )
                )

            def check_listing(response, number, expected):
                assert response.status == 200
                assert response.headers["cache-control"] == "private, no-store"
                payload = response.json()
                assert payload["listing"] == {"page": number, "total": 61, "done": 0}
                assert [t["title"] for t in payload["tasks"]] == expected
                expect(titles).to_have_text(expected)
                expect(pager.locator("small")).to_have_text(f"{number} of 2")

            for path, scope in (("/projects/1/list", "list:1"), ("/my-tasks", "mine:")):
                with listing_response(scope + ":1") as first_page:
                    html = page.goto(host + path)
                assert html.headers["cache-control"] == "private, no-store"
                check_listing(first_page.value, 1, active[:50])
                if scope == "list:1":
                    page.route(
                        "**/api/state",
                        lambda r: r.fulfill(status=503, json={}),
                        times=1,
                    )
                    pager.get_by_role("button", name="Next", exact=True).click()
                    retry = page.get_by_text("Refresh workspace", exact=True)
                    retry.wait_for()
                    expect(titles).to_have_count(0)
                    expect(page.get_by_text("Bulk edit", exact=False)).to_have_count(0)
                    retry.click()
                    expect(titles).to_have_text(active[50:])
                    pager.get_by_role("button", name="Previous", exact=True).click()
                    expect(titles).to_have_text(active[:50])
                with listing_response(scope + ":2") as second_page:
                    pager.get_by_role("button", name="Next", exact=True).click()
                check_listing(second_page.value, 2, active[50:])
                before_open = len(reads)
                titles.last.click()
                expect(page.locator(".taskRead h2")).to_have_text("History 60")
                page.go_back()
                page.wait_for_url(host + path + "?page=2")
                expect(page.locator(".taskRead")).to_have_count(0)
                expect(titles).to_have_text(active[50:])
                assert len(reads) == before_open, reads[before_open:]
                pager.get_by_role("button", name="Previous", exact=True).click()
                expect(titles).to_have_text(active[:50])
                page.get_by_label("Filter tasks", exact=True).fill("History 60")
                expect(titles).to_have_text(["History 60"])
                print(path, "page fetch, task history and cross-page search passed")

            # A save on the last page must keep its URL and counts, and
            # display the committed row even with a cold workspace cache.
            listing_url = host + "/projects/1/list?page=2"
            page.goto(listing_url)
            expect(titles.last).to_have_text("History 60")
            before = len(reads)
            titles.last.click()
            page.get_by_role("button", name="Edit", exact=True).click()
            page.locator(".taskEdit [name=body]").fill("From the second page")
            with page.expect_response(
                lambda r: r.url.endswith("/api/do/edit")
            ) as update:
                page.get_by_role("button", name="Save task", exact=True).click()
            assert update.value.status == 200
            page.wait_for_url(listing_url)
            titles.last.click()
            expect(page.locator(".taskRead")).to_contain_text("From the second page")
            page.get_by_label("Comment", exact=True).fill("Still on page two")
            page.get_by_role("button", name="Post comment").click()
            expect(page.locator(".discussion .note")).to_contain_text(
                "Still on page two"
            )
            for status, done in [("Done", 1), ("To do", 0)]:
                page.locator(".properties select").first.select_option(status)
                page.wait_for_url(listing_url)
                expect(titles).to_have_text(active[50:])
                expect(page.locator(".projectHeading progress")).to_have_attribute(
                    "value", str(done)
                )
                expect(page.locator(".taskRow .taskStatus").last).to_contain_text(
                    status
                )
                if done:
                    titles.last.click()
            assert len(reads) == before, reads[before:]
            print(
                "List edit, comment, completion and reopen retained page 2 without reloading"
            )

            # Request the build's actual hashed assets even if Chromium has
            # already reused them from its cache on these later navigations.
            for selector, attr in (
                ('script[src^="/assets/"][src$=".js"]', "src"),
                ('link[rel="stylesheet"][href^="/assets/"][href$=".css"]', "href"),
            ):
                path = page.locator(selector).first.get_attribute(attr)
                asset = ctx.request.get(host + path)
                assert asset.status == 200
                policy = asset.headers["cache-control"]
                assert policy == "public, max-age=31536000, immutable", (path, policy)
            theme = ctx.request.get(host + "/theme.js")
            assert theme.status == 200
            assert theme.headers["cache-control"] == "private, no-store"
            script = page.locator('script[src^="/assets/theme-"]').get_attribute("src")
            hashed = ctx.request.get(host + script)
            # The production bundle starts with the theme and appends the
            # early state loader. Compare the served bytes to the build.
            built = Path("dist/assets") / Path(script).name
            assert script == "/assets/" + built.name
            assert hashed.status == 200
            assert (
                hashed.headers["cache-control"] == "public, max-age=31536000, immutable"
            )
            bundle = hashed.body()
            assert bundle == built.read_bytes()
            assert theme.body() == Path("public/theme.js").read_bytes()
            assert bundle.startswith(theme.body())
            assert b"karyaInitial" in bundle[len(theme.body()) :]
            print("Immutable JS and CSS, private HTML and state passed")

            page.goto(host + "/projects/1/archive")
            first = page.locator(".archiveState").first
            first.wait_for()
            assert page.locator(".archiveState").count() < 100
            first.evaluate("""el => {
                const div = el.closest('[style*="overflow-y: auto"]');
                div.scrollTop = div.scrollHeight;
            }""")
            last = page.locator(".row", has_text="History 160")
            with page.expect_response(
                lambda r: r.url.endswith("/api/do/restore")
            ) as restored:
                last.get_by_text("Restore").click()
            assert restored.value.status == 200
            assert restored.value.json()["changed"][0]["archived"] == ""
            last.wait_for(state="detached")
            print("Restored last virtualized archive row")

            # Carrying a List cursor must not force a full Board catalog.
            page.goto(host + "/projects/1/list?page=2&month=2026-12")
            expect(titles.first).to_have_text(active[50])
            with listing_response("board:1"):
                page.locator('main nav a[href*="/board"]').click()
            expect(lane.locator("h3 small")).to_have_text("62")
            first_card = lane.locator(".card").first
            assert first_card.get_attribute("href").startswith("/tasks/")
            assert first_card.evaluate("""card => {
                let native;
                window.addEventListener('click', event => {
                    native = !event.defaultPrevented;
                    event.preventDefault();
                }, {once:true});
                card.dispatchEvent(new MouseEvent('click', {bubbles:true, cancelable:true, ctrlKey:true}));
                return native && !document.querySelector('.taskRead');
            }""")
            first_card.focus()
            page.keyboard.press("Enter")
            expect(page.get_by_label("Close task")).to_be_focused()
            assert page.locator("main").evaluate("el => el.inert")
            page.keyboard.press("Escape")
            page.wait_for_url(host + "/projects/1/board?page=2&month=2026-12")
            with listing_response("catalog:1") as filtered:
                page.get_by_label("Filter tasks", exact=True).fill("History 60")
            expect(lane.locator(".card strong")).to_have_text(["History 60"])
            assert len(filtered.value.json()["tasks"]) == 1
            assert filtered.value.request.headers["x-karya-filter"] == "q=history+60"
            before_narrowing = len(reads)
            field = page.get_by_label("Filter tasks", exact=True)
            field.fill("History 600")
            expect(lane.locator(".card")).to_have_count(0)
            field.fill("History 60")
            expect(lane.locator(".card strong")).to_have_text(["History 60"])
            assert len(reads) == before_narrowing
            with listing_response("catalog:1") as broadened:
                field.fill("History 1")
            # History 160 just returned from the archive. It matches too.
            matching = [
                name for name in active + ["History 160"] if "History 1" in name
            ]
            assert [row["title"] for row in broadened.value.json()["tasks"]] == matching
            expect(lane.locator("h3 small")).to_have_text(str(len(matching)))
            with listing_response("board:1"):
                field.fill("")
            expect(lane.locator("h3 small")).to_have_text("62")
            print(
                "Scoped tab navigation, keyboard focus, modified click and filtered Board passed"
            )

            # Delay the response after commit, then leave the saving drawer.
            # The late result must not dismiss a different task.
            page.goto(host + "/projects/1/board")
            first_card.click()
            page.evaluate("""() => {
                const send = window.fetch;
                window.fetch = async (...args) => {
                    const response = await send(...args);
                    if (args[1]?.method === 'PATCH' && response.ok)
                        await new Promise(resolve => { window.releaseSave = resolve; });
                    return response;
                };
            }""")
            page.locator(".properties select").first.select_option("In progress")
            page.wait_for_function("typeof window.releaseSave === 'function'")
            page.keyboard.press("Escape")
            page.wait_for_url(host + "/projects/1/board")
            lane.get_by_text("History 1", exact=True).click()
            title = page.locator(".taskRead h2")
            expect(title).to_have_text("History 1")
            page.evaluate("window.releaseSave()")
            expect(page.locator(".properties select").first).to_be_enabled()
            expect(title).to_have_text("History 1")
            page.keyboard.press("Escape")
            page.wait_for_url(host + "/projects/1/board")
            page.go_forward()
            expect(title).to_have_text("History 1")
            print("Delayed status result preserved new drawer and history")

            # An editor on a partial board can load choices without replacing
            # the board. Retry a failed choice request before entering text.
            page.route(
                "**/api/choices/1?*", lambda r: r.fulfill(status=503, json={}), times=1
            )
            with page.expect_response(lambda r: "/api/choices/1?" in r.url) as failed:
                page.get_by_role("button", name="Edit", exact=True).click()
            assert failed.value.status == 503, failed.value.status
            retry = page.get_by_role("button", name="Retry loading task options")
            expect(retry).to_be_visible()
            with page.expect_response(lambda r: "/api/choices/1?" in r.url) as picked:
                retry.click()
            assert picked.value.status == 200, picked.value.status
            data = picked.value.json()
            options = page.locator(".taskEdit select[name=blocked] option")
            expect(options).to_have_count(len(data["items"]))
            assert not any(
                text.endswith(" History 1") for text in options.all_text_contents()
            )
            draft = page.locator(".taskEdit [name=body]")
            draft.fill("Unsaved work stays here")
            current = int(page.url.rsplit("/", 1)[1])
            before = api.get(f"/api/tasks/{current}").raise_for_status().json()
            # Update activity, then change this task in a second client.
            # Neither refresh may replace typed text or adopt the new
            # version silently in a form that started at the old one.
            with listing_response(f"task:{current}"):
                api.post(
                    "/api/do/comment",
                    json=dict(
                        project=1,
                        id=current,
                        version=before["version"],
                        body="From the second client",
                    ),
                ).raise_for_status()
            expect(draft).to_have_value("Unsaved work stays here")

            def external_status(status, version):
                return api.patch(
                    f"/api/tasks/{current}",
                    headers={"Idempotency-Key": f"other-session-{version}"},
                    json=dict(project=1, version=version, status=status),
                ).raise_for_status()

            with listing_response(f"task:{current}"):
                external_status("In progress", before["version"])
            expect(draft).to_have_value("Unsaved work stays here")
            with page.expect_response(
                lambda r: r.url.endswith("/api/do/edit")
            ) as stale:
                page.get_by_role("button", name="Save task").click()
            assert stale.value.status == 409
            expect(draft).to_have_value("Unsaved work stays here")
            expect(alert).to_contain_text("Task changed")
            alert.click()
            with listing_response(f"task:{current}"):
                external_status("To do", before["version"] + 1)
            page.get_by_role("button", name="Cancel", exact=True).click()
            expect(title).to_have_text("History 1")
            expect(page.locator(".discussion .note")).to_contain_text(
                "From the second client"
            )
            print(
                "Retried the dependency choices and preserved unsaved text across activity and a 409"
            )

            # Read a task near the end of the timeline. Editing and a search
            # by custom fields must still resolve complete records.
            with Session.begin() as s:
                task = s.get(Task, int(focused))
                task.body = "Full description from the task route"
                blocker = s.query(Task).filter_by(title="History 1").one().id
                task.details = {
                    "blocked": blocker,
                    "custom": "Customer = Marigold",
                    "start": now() + 60,
                }
                task.due = now() + 600000
            with listing_response("timeline:1") as schedule:
                page.goto(host + "/projects/1/timeline")
            assert "Marigold" not in schedule.value.text()
            first_date = page.locator(".timeline button").first
            first_date.evaluate("""el => {
                const div = el.closest('[style*="overflow-y: auto"]');
                div.scrollTop = div.scrollHeight;
            }""")
            before_drawer = len(reads)
            with page.expect_response(
                lambda r: r.url.endswith(f"/api/tasks/{focused}/focus")
            ) as drawer:
                page.locator(".timeline button", has_text="History 60").click()
            assert drawer.value.status == 200
            assert [r["id"] for r in drawer.value.json()["related"]] == [blocker]
            expect(title).to_have_text("History 60")
            expect(page.locator(".taskRead")).to_contain_text(
                "Full description from the task route"
            )
            expect(page.locator(".taskMeta")).to_contain_text("History 1")
            expect(page.locator(".discussion .note")).to_contain_text(
                "Still on page two"
            )
            page.get_by_role("button", name="Edit", exact=True).click()
            expect(page.locator(".taskEdit [name=blocked]")).to_have_value(str(blocker))
            expect(page.locator(".taskEdit [name=custom]")).to_have_value(
                "Customer = Marigold"
            )
            assert len(reads) == before_drawer, reads[before_drawer:]
            page.get_by_label("Close task").click()
            page.wait_for_url(host + "/projects/1/timeline")
            page.reload()
            first_date.wait_for()
            with listing_response("catalog:1"):
                page.get_by_label("Filter tasks", exact=True).fill("Marigold")
            expect(page.locator(".timeline button strong")).to_have_text(["History 60"])
            print(
                "Timeline scroll, drawer, dependency editor and custom-field filter passed"
            )

            noon, month = page.evaluate("""() => {
                const day = new Date();
                day.setDate(day.getDate()+10);
                day.setHours(12,0,0,0);
                return [day.getTime()/1000, day.getFullYear()+'-'+String(day.getMonth()+1).padStart(2,'0')];
            }""")
            with Session.begin() as s:
                s.add_all(
                    Task(
                        project=1,
                        owner=uid,
                        creator=uid,
                        title=f"Later date {i}"
                        + (" wraps" * 15 if i in (344, 346, 348) else ""),
                        body=f"Detail {i}",
                        due=noon + i,
                    )
                    for i in range(350)
                )

            def resize_list(selector):
                # An estimated first viewport must give way to the real box.
                # Grow from a phone to a tall desktop while still on page one.
                original = page.viewport_size
                try:
                    for width, height in [(390, 640), (1360, 1500)]:
                        page.set_viewport_size({"width": width, "height": height})
                        page.wait_for_function(
                            """selector => {
                              const first = document.querySelector(selector);
                              const box = first?.closest('[style*="overflow-y: auto"]');
                              if (!box || !box.clientHeight) return false;
                              const rows = box.querySelectorAll('[data-index]');
                              const last = rows[rows.length - 1];
                              return rows.length < 50 && rows[0]?.dataset.index === "0" &&
                                last.getBoundingClientRect().bottom >= box.getBoundingClientRect().bottom - 1;
                            }""",
                            arg=selector,
                        )
                finally:
                    page.set_viewport_size(original)

            def check_timeline_retry(resize):
                with listing_response("timeline:1") as window:
                    page.goto(host + "/projects/1/timeline")
                meta = window.value.json()["timeline"]
                assert (
                    meta["total"] == 412
                    and len(window.value.json()["schedule"]) == meta["size"]
                )
                if resize:
                    resize_list(".timeline button")
                page.route(
                    "**/api/projects/1/timeline?*",
                    lambda r: r.fulfill(status=503, json={}),
                    times=1,
                )
                with page.expect_response(
                    lambda r: "/api/projects/1/timeline?" in r.url
                ) as failed_page:
                    first_date.evaluate("""el => {
                        const div = el.closest('[style*="overflow-y: auto"]');
                        div.scrollTop = div.scrollHeight;
                    }""")
                assert failed_page.value.status == 503
                button = page.get_by_role("button", name="Retry loading timeline")
                # A click can scroll to an overscan row and mask the original bug.
                # Check the button in the list before using any action that scrolls.
                assert button.evaluate("""el => {
                    const box = el.closest('[style*="overflow-y: auto"]').getBoundingClientRect();
                    const r = el.getBoundingClientRect();
                    return r.top >= box.top - 1 && r.bottom <= box.bottom + 1;
                }""")
                with page.expect_response(
                    lambda r: "/api/projects/1/timeline?" in r.url
                ) as retry:
                    button.click()
                assert retry.value.status == 200, (retry.value.status, retry.value.url)
                assert failed_page.value.url == retry.value.url
                last_offset = (meta["total"] - 1) // meta["size"] * meta["size"]
                assert f"offset={last_offset}&" in retry.value.url
                # Allow the virtualizer to replace estimates with the heights
                # of wrapping task titles. No second scroll to recover the end.
                page.locator(".timeline button", has_text="Later date 349").wait_for()
                page.evaluate(
                    "new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))"
                )
                page.wait_for_function("""() => {
                    const box = document.querySelector('.timeline [style*="overflow-y: auto"]');
                    const last = box.querySelector('[data-index="411"] button');
                    if (!last?.textContent.includes("Later date 349")) return false;
                    const b = box.getBoundingClientRect(), r = last.getBoundingClientRect();
                    return r.top >= b.top - 1 && r.bottom <= b.bottom + 1 &&
                      box.scrollHeight - box.scrollTop - box.clientHeight <= 2;
                }""")

            original = page.viewport_size
            try:
                page.set_viewport_size({"width": 390, "height": 640})
                check_timeline_retry(False)
            finally:
                page.set_viewport_size(original)
            check_timeline_retry(True)
            last_date = page.locator(".timeline button", has_text="Later date 349")
            before_open = len(reads)
            last_date.click()
            expect(title).to_have_text("Later date 349")
            expect(page.locator(".taskRead")).to_contain_text("Detail 349")
            page.go_back()
            last_date.wait_for()
            page.go_forward()
            expect(title).to_have_text("Later date 349")
            assert len(reads) == before_open
            page.reload()
            expect(title).to_have_text("Later date 349")
            print(
                "Last timeline window retry, focused task, Back, Forward and reload passed"
            )

            def scroll_to_end(first):
                first.evaluate("""el => {
                    const div = el.closest('[style*="overflow-y: auto"]');
                    div.scrollTop = div.scrollHeight;
                }""")

            with listing_response("overview") as dashboard:
                page.goto(host + "/dashboard")
            metrics = dashboard.value.json()["overview"]
            assert metrics["total"] == 412
            assert len(dashboard.value.json()["schedule"]) < 350
            expect(page.locator(".distribution rect").first).to_have_attribute(
                "width", "412"
            )
            with page.expect_response(
                lambda r: "/api/projects/0/dates?" in r.url
            ) as more:
                scroll_to_end(page.locator(".taskRow").last)
            assert more.value.status == 200
            page.locator(".taskRow", has_text="Later date 349").click()
            expect(title).to_have_text("Later date 349")
            expect(page.locator(".taskRead")).to_contain_text("Detail 349")
            page.go_back()
            with listing_response("dates:1:" + month) as month_response:
                page.goto(host + "/projects/1/calendar?month=" + month)
            grid = month_response.value.json()["calendar"]
            assert max(grid["days"]) == 350
            with page.expect_response(
                lambda r: "/api/projects/1/dates?" in r.url
            ) as later:
                scroll_to_end(
                    page.locator(".calendar button", has_text="Later date").first
                )
            assert later.value.status == 200
            page.get_by_role("button", name="Later date 349", exact=True).click()
            expect(title).to_have_text("Later date 349")
            expect(page.locator(".taskRead")).to_contain_text("Detail 349")
            page.go_back()
            page.get_by_role("button", name="Next month").click()
            with listing_response("dates:1:" + month):
                page.get_by_role("button", name="Previous month").click()
            page.locator(".calendar button", has_text="Later date").first.wait_for()
            print(
                "Dashboard and calendar totals, final dates, full details and month navigation passed"
            )

            # A quiet workspace can cross midnight without a single event.
            # Move the browser's date forward in a separate tab and re-focus.
            from datetime import datetime, timedelta, timezone

            clocked = b.new_page(storage_state=ctx.storage_state())
            clocked.set_default_timeout(6000)
            today = datetime.now(timezone.utc)
            clocked.clock.set_fixed_time(today)
            with clocked.expect_response(
                lambda r: r.url.endswith("/api/state")
            ) as initial:
                clocked.goto(host + "/dashboard")
            clocked.locator(".distribution").wait_for()
            clocked.clock.set_fixed_time(today + timedelta(days=8))
            with clocked.expect_response(
                lambda r: r.url.endswith("/api/state")
            ) as rolled:
                clocked.evaluate("window.dispatchEvent(new Event('focus'))")
            before_clock, after_clock = initial.value.json(), rolled.value.json()
            assert before_clock["revision"] == after_clock["revision"]
            assert before_clock["overview"]["week"] != after_clock["overview"]["week"]
            expect(clocked.locator(".week button", has_text="350 due")).to_be_visible()
            clocked.goto(host + "/calendar")
            clocked.locator(".calendar").wait_for()
            clocked.clock.set_fixed_time(today + timedelta(days=45))
            with clocked.expect_response(
                lambda r: r.url.endswith("/api/state")
            ) as changed_month:
                clocked.evaluate("window.dispatchEvent(new Event('focus'))")
            assert changed_month.value.request.headers["x-karya-view"] == "dates::"
            assert changed_month.value.json()["revision"] == after_clock["revision"]
            expected_month = clocked.evaluate(
                "new Date().toLocaleString('en', {month: 'long', year: 'numeric'})"
            )
            expect(
                clocked.get_by_role("heading", name=expected_month, exact=True)
            ).to_be_visible()
            clocked.close()
            print("Visible dates advanced at unchanged workspace revision")

            page.goto(host + "/tasks/" + focused)
            expect(title).to_have_text("History 60")
            before_edit = len(reads)
            page.get_by_role("button", name="Edit", exact=True).click()
            expect(page.locator("select[name=blocked]")).to_have_value(str(blocker))
            page.locator(".taskEdit [name=body]").fill("Confirmed deep link edit")
            with page.expect_response(
                lambda r: r.url.endswith("/api/do/edit")
            ) as updated:
                page.get_by_role("button", name="Save task", exact=True).click()
            assert updated.value.status == 200
            page.wait_for_url(host + "/projects/1/board")
            first_card.wait_for()
            page.evaluate(
                "() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))"
            )
            assert len(reads) == before_edit, reads[before_edit:]
            with Session() as s:
                saved_task = s.get(Task, int(focused))
                assert saved_task.body == "Confirmed deep link edit"
                assert saved_task.details["blocked"] == blocker
            print(
                "Deep link edit preserved prerequisite without a second workspace read"
            )

            with Session.begin() as s:
                s.add_all(User(name=f"Roster {i}", role="member") for i in range(100))
            with listing_response("team:1") as team:
                page.goto(host + "/projects/1/team")
            roster = team.value.json()["users"]
            members = page.locator('article[data-view="Team"] .row')
            members.first.wait_for()
            assert len(roster) == 101 and members.count() < 50
            resize_list('article[data-view="Team"] .row')
            members.first.evaluate("""el => {
                const div = el.closest('[style*="overflow-y: auto"]');
                div.scrollTop = div.scrollHeight;
            }""")
            person = members.filter(has_text=roster[-1]["name"])
            before_request = len(reads)
            with page.expect_response(
                lambda r: r.url.endswith("/api/do/request")
            ) as requested:
                person.get_by_role("button", name="Request access").click()
            assert requested.value.status == 200
            assert requested.value.json()["membership"] == {
                "user": roster[-1]["id"],
                "project": 1,
                "active": False,
                "pending": "add",
            }
            expect(
                person.get_by_role("button", name="Pending approval")
            ).to_be_disabled()
            assert len(reads) == before_request
            print("Scrolled to the final Team entry and verified the pending request")

            page.goto(host + "/projects/1/board")
            first_card.wait_for()
            before_team = len(reads)
            page.locator('main nav a[href$="/team"]').click()
            expect(page.locator(".projectHeading progress")).to_have_attribute(
                "max", "412"
            )
            page.get_by_text("Project settings", exact=True).click()
            page.get_by_label("Project name").fill("Updated from Team")
            page.get_by_label("Additional stages").fill("Review")
            with page.expect_response(
                lambda r: r.url.endswith("/api/do/project-edit")
            ) as saved:
                page.get_by_role("button", name="Save project", exact=True).click()
            patch = saved.value.json()
            assert (
                patch["project"]["name"] == "Updated from Team"
                and patch["events"][-1]["action"] == "project-edit"
            )
            expect(page.locator(".projectHeading h1")).to_have_text("Updated from Team")
            page.locator('main nav a[href$="/board"]').click()
            expect(page.locator('.lane[data-status="Review"] h3 small')).to_have_text(
                "0"
            )
            first_card.wait_for()
            assert len(reads) == before_team, reads[before_team:]
            expect(lane.get_by_text("Load more")).to_have_count(1)
            print(
                "Team reused Board totals, saved settings, preserved cursors and added the new lane"
            )

            # The dashboard includes links for the Inbox. A superseded tab
            # fetch should abort instead of continuing to download pages.
            page.goto(host + "/dashboard")
            page.locator(".distribution").wait_for()
            before_inbox = len(reads)
            page.locator('aside a[href="/inbox"]').click()
            page.get_by_text("Recent activity", exact=True).wait_for()
            assert len(reads) == before_inbox
            page.goto(host + "/projects/1/board")
            first_card.wait_for()
            page.evaluate("""() => {
                const send = window.fetch;
                window.fetch = (url, options) => {
                    if (options?.headers?.['X-Karya-View'] !== 'timeline:1')
                        return send(url, options);
                    window.catalogSignal = options.signal;
                    return new Promise((_, reject) => options.signal.addEventListener(
                        'abort', () => reject(options.signal.reason), {once:true}
                    ));
                };
            }""")
            page.locator('main nav a[href$="/timeline"]').click()
            page.wait_for_function("!!window.catalogSignal")
            page.locator('main nav a[href$="/board"]').click()
            page.wait_for_function("window.catalogSignal.aborted")
            first_card.wait_for()
            assert not page.get_by_text("Refresh workspace", exact=True).count()
            print("Inbox reused linked tasks and abandoned timeline fetch aborted")

            page.goto(host + "/?task=" + focused)
            page.wait_for_url(host + "/tasks/" + focused)
            expect(title).to_have_text("History 60")
            before_home = len(reads)
            page.goto(host + "/")
            page.wait_for_url(host + "/dashboard")
            expect(page.locator(".distribution").first).to_be_visible()
            assert reads[before_home:] == ["overview"], reads[before_home:]
            page.go_back()
            expect(title).to_have_text("History 60")
            print("Signed-in home, legacy task link and Back passed")

            with Session.begin() as s:
                s.add(Project(id=2, name="Another project", manager=uid))
                s.flush()
                s.add(Member(project=2, user=uid, active=True))
                elsewhere = Task(
                    project=2,
                    creator=uid,
                    owner=uid,
                    title="Café %_ plan",
                    body="From another project",
                    due=now() + 7200,
                )
                s.add(elsewhere)
                s.flush()
                remote_id = elsewhere.id
            page.goto(host + "/projects/1/board")
            first_card.wait_for()
            before_search = len(reads)
            page.keyboard.press("Control+k")
            search = page.get_by_role("combobox", name="Search workspace")
            search.fill("café %_")
            expect(page.locator(".quick [role=option]")).to_have_text(
                ["Café %_ planK-" + str(remote_id) + " · Another project"]
            )
            with page.expect_response(
                lambda r: r.url.endswith(f"/api/tasks/{remote_id}/focus")
            ) as opened:
                search.press("Enter")
            assert opened.value.status == 200
            expect(title).to_have_text("Café %_ plan")
            expect(page.locator(".taskRead")).to_contain_text("From another project")
            page.get_by_role("button", name="Edit", exact=True).click()
            expect(page.locator(".taskEdit [name=blocked] option")).to_have_count(1)
            page.keyboard.press("Escape")
            page.wait_for_url(host + "/projects/1/board")
            expect(page.locator(".projectHeading progress")).to_have_attribute(
                "max", "412"
            )
            expect(lane.get_by_text("Load more")).to_have_count(1)
            page.go_forward()
            expect(title).to_have_text("Café %_ plan")
            page.go_back()
            page.keyboard.press("Control+k")
            search.fill("#" + str(remote_id))
            search.press("Enter")
            expect(title).to_have_text("Café %_ plan")
            page.go_back()
            page.wait_for_url(host + "/projects/1/board")
            assert len(reads) == before_search, reads[before_search:]
            page.goto(host + "/projects/1/timeline")
            page.locator(".timeline button").first.wait_for()
            before_search = len(reads)
            page.keyboard.press("Control+k")
            search.fill("#" + str(remote_id))
            search.press("Enter")
            expect(title).to_have_text("Café %_ plan")
            page.go_back()
            page.wait_for_url(host + "/projects/1/timeline")
            assert len(reads) == before_search, reads[before_search:]
            print(
                "Quick Open reached another project by literal text and ID without replacing Board or Timeline"
            )

            # Exercise the compact context with a stubbed answer. Task detail,
            # reminder text, and all access checks still use the real app.
            def answer_prompt(route):
                prompt = route.request.post_data_json
                assert prompt["project"] == 2 and prompt["id"] == remote_id, prompt
                route.fulfill(json={"answer": f"Review #{remote_id} and #{focused}"})

            page.route("**/api/do/ai", answer_prompt)
            page.goto(host + "/assistant")
            context = page.get_by_label("Task context")
            expect(context.locator("option").first).to_have_text("Whole project")
            expect(context.locator(f'option[value="{remote_id}"]')).to_have_count(0)
            page.goto(host + "/projects/2/assistant")
            expect(context.locator("option")).to_have_text(
                ["Whole project", f"#{remote_id} Café %_ plan"]
            )
            for width in (390, 1280):
                page.set_viewport_size({"width": width, "height": 820})
                box = context.bounding_box()
                assert 80 < box["width"] <= width and box["height"] >= 30, box
            page.get_by_label("AI action").select_option("Assign")
            expect(page.locator("article form")).to_contain_text("1 open")
            page.get_by_label("AI action").select_option("Draft")
            context.select_option(str(remote_id))
            page.get_by_label("Prompt").fill("Write a short follow-up")
            page.get_by_role("button", name="Generate", exact=True).click()
            review = page.get_by_role("button", name="Review reminder")
            expect(review).to_be_visible()
            expect(
                page.get_by_role("button", name=f"#{remote_id} Café %_ plan")
            ).to_be_visible()
            expect(
                page.get_by_role("button", name=f"#{focused} History 60")
            ).to_have_count(0)
            review.click()
            expect(title).to_have_text("Café %_ plan")
            expect(page.get_by_label("Reminder message")).to_have_value(
                f"Review #{remote_id} and #{focused}"
            )
            page.keyboard.press("Escape")
            page.wait_for_url(host + "/projects/2/assistant")
            expect(context).to_have_value(str(remote_id))
            page.get_by_label("AI action").select_option("Plan")
            expect(context).to_have_value("0")
            context.select_option(str(remote_id))
            page.get_by_role("button", name="Generate", exact=True).click()
            page.get_by_role("button", name="Review · Review").click()
            expect(page.locator('.taskEdit [name="title"]')).to_have_value(
                f"Review #{remote_id} and #{focused}"
            )
            expect(page.locator('.taskEdit [name="blocked"] option')).to_have_count(1)
            page.keyboard.press("Escape")
            page.unroute("**/api/do/ai", answer_prompt)
            print(
                "Assistant project isolation, mobile select, draft and plan previews passed"
            )

            # This task is past the first cursor in its initial lane. After a
            # move into a short lane, the card and its count must agree.
            page.goto(host + "/tasks/" + focused)
            expect(title).to_have_text("History 60")
            page.locator(".properties select").select_option("In progress")
            page.wait_for_url(host + "/projects/1/board")
            destination = page.locator('.lane[data-status="In progress"]')
            expect(
                destination.locator(f'.card[data-task-id="{focused}"]')
            ).to_be_visible()
            assert (
                int(destination.locator("h3 small").inner_text())
                == destination.locator(".card").count()
            )

            # Carry an acknowledged rename across consecutive edits, then
            # verify a different session's change invalidates that snapshot.
            renamed = "New title for History 60"
            choice_reads = []
            page.on(
                "request",
                lambda r: (
                    choice_reads.append(r.url) if "/api/choices/" in r.url else None
                ),
            )
            destination.locator(f'.card[data-task-id="{focused}"]').click()
            edit_button = page.get_by_role("button", name="Edit", exact=True)
            edit_button.click()
            page.get_by_label("Task title", exact=True).fill(renamed)
            page.get_by_role("button", name="Save task").click()
            expect(
                destination.locator(".card strong", has_text=renamed)
            ).to_be_visible()
            assert len(choice_reads) == 1
            first_card.click()
            edit_button.click()
            option = page.locator(f'select[name=blocked] option[value="{focused}"]')
            expect(option).to_contain_text(renamed)
            assert len(choice_reads) == 1
            page.keyboard.press("Escape")
            page.wait_for_url(host + "/projects/1/board")
            latest = api.get("/api/tasks/" + focused).raise_for_status().json()
            with listing_response("board:1"):
                api.post(
                    "/api/do/edit",
                    json=dict(
                        project=1,
                        id=int(focused),
                        version=latest["version"],
                        owner=uid,
                        title="Changed elsewhere",
                        due=latest["due"],
                    ),
                ).raise_for_status()
            expect(
                destination.locator(".card strong", has_text="Changed elsewhere")
            ).to_be_visible()
            first_card.click()
            edit_button.click()
            expect(option).to_contain_text("Changed elsewhere")
            assert len(choice_reads) == 2
            print(
                "Deep-link move, consecutive edits and remote choice invalidation passed"
            )

            # An authorized related task beyond the board cursor has not been
            # requested yet. A partial snapshot cannot prove that it's missing.
            with Session.begin() as s:
                s.add_all(
                    Task(
                        project=2,
                        creator=uid,
                        owner=uid,
                        due=now() + 3600,
                        title=f"Extra {i}",
                    )
                    for i in range(40)
                )
                child = Task(
                    project=2,
                    creator=uid,
                    owner=uid,
                    due=now() + 3600,
                    parent=remote_id,
                    title="Hidden linked card",
                )
                s.add(child)
                s.flush()
                child_id = child.id
            page.goto(host + f"/tasks/{remote_id}")
            related = page.locator(".related", has_text="Hidden linked card")
            related.wait_for()
            page.evaluate("""() => {
                window.falseErrors = [];
                new MutationObserver(() => {
                    if (document.querySelector('.routeError'))
                        window.falseErrors.push(location.pathname);
                }).observe(document.body, {subtree:true, childList:true});
            }""")
            related.click()
            expect(title).to_have_text("Hidden linked card")
            assert page.url == host + f"/tasks/{child_id}"
            assert page.evaluate("window.falseErrors") == [], page.evaluate(
                "window.falseErrors"
            )
            page.goto(host + "/tasks/2147483647")
            expect(page.locator(".routeError")).to_be_visible()
            print(
                "Off-page related link opened directly without a false error and a missing task stayed unavailable"
            )

            # Use the cloud UI against local responses, without contacting Firebase.
            configs = []

            def config(route):
                configs.append(route.request.url)
                route.fulfill(json={"workstation": False})

            def cloud_state(route):
                assert route.request.headers["x-karya-boot"] == "1"
                response = route.fetch()
                body = response.json()
                assert body["bootstrap"]["workstation"] is True
                body["bootstrap"] = {"workstation": False}
                route.fulfill(response=response, json=body)

            page.route("**/api/config", config)
            page.route("**/api/state", cloud_state, times=1)
            # The confirmation flow needs an editable board card.
            page.goto(host + "/projects/1/board")
            page.locator(".card").first.wait_for()
            assert not configs
            assert not page.evaluate("""performance.getEntriesByType('resource').some(
                r => r.name.includes('/assets/login-'))""")
            page.route(
                "**/api/tasks/*", lambda r: r.fulfill(status=428, json={}), times=1
            )
            page.locator(".card").first.click()
            page.locator(".properties select").first.select_option("In progress")
            dialog = page.get_by_role("dialog", name="Confirm your identity")
            dialog.get_by_text("Continue with Google").wait_for()
            dialog.get_by_text("Cancel action").click()
            page.route("**/api/state", lambda r: r.fulfill(status=401, json={}))
            page.goto(host + "/login")
            page.get_by_text("Continue with Google").wait_for()
            assert len(configs) == 1
            print("Cloud login deferred until confirmation or signed-out visit")
            b.close()
finally:
    if server:
        server.terminate()
        server.wait(timeout=45)
    from models import engine

    engine.dispose()
    docker("dropdb")
