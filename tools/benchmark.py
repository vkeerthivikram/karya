import argparse
import concurrent.futures
import json
import os
import secrets
import statistics
import subprocess
import sys
import time
from pathlib import Path

from tools.browser_server import wait_for_fixture

import httpx
import pyotp
from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser()
mode = parser.add_mutually_exclusive_group()
mode.add_argument(
    "--boards-only",
    action="store_true",
    help="Run only the standard board, drawer and status trials at all three sizes",
)
mode.add_argument(
    "--bulk",
    type=int,
    help="Measure bulk archive in a fresh project of N tasks (N >= 150)",
)
mode.add_argument(
    "--catalog",
    type=int,
    metavar="TASKS",
    help="Measure the complete dashboard and switching from List page 2 to Board",
)
mode.add_argument(
    "--profile",
    type=int,
    metavar="TRIALS",
    help="Profile DOM readiness, frames and API timings over 1–12 warm trials per size",
)
mode.add_argument(
    "--visits",
    type=int,
    metavar="TRIALS",
    help="Check useful page content and timings on all 15 routes at 1,500 tasks",
)
mode.add_argument(
    "--workflows",
    type=int,
    metavar="TASKS",
    help="Exercise Timeline, Team, project saves and bulk completion on at least 150 tasks",
)
mode.add_argument(
    "--reorder",
    type=int,
    metavar="TASKS",
    help="Drag a task before and after a neighbor and verify every rank",
)
mode.add_argument(
    "--edits",
    type=int,
    metavar="TASKS",
    help="Time saves with no prerequisite, a leaf, a short chain and a long chain",
)
mode.add_argument(
    "--history",
    type=int,
    metavar="EVENTS",
    help="Read and save in a quiet project while a separate project has a long history",
)
mode.add_argument(
    "--multi-project",
    action="store_true",
    help="Check activity on Team across 500 visible projects with gaps in the history",
)
mode.add_argument(
    "--surfaces",
    type=int,
    metavar="TASKS",
    help="Check deadlines, calendar, assistant choices, new tasks and a full archive",
)
mode.add_argument(
    "--navigation",
    type=int,
    metavar="TASKS",
    help="Open a search result, select a day, save from List, edit again and filter Board",
)
mode.add_argument(
    "--spread",
    type=int,
    metavar="TASKS",
    help="Render many parents and a busy calendar with deadlines across all 42 cells",
)
args = parser.parse_args()
if args.spread is not None and (args.spread < 5500 or args.spread % 6):
    parser.error("--spread needs a multiple of six, at least 5500")
if args.navigation is not None and (args.navigation < 150 or args.navigation % 3):
    parser.error("--navigation needs a multiple of three, at least 150")
if args.surfaces is not None and (args.surfaces < 150 or args.surfaces % 3):
    parser.error("--surfaces needs a multiple of three, at least 150")
if args.bulk is not None and args.bulk < 150:
    parser.error("--bulk needs at least 150 tasks")
if args.catalog is not None and args.catalog < 150:
    parser.error("--catalog needs at least 150 tasks")
if args.workflows is not None and args.workflows < 150:
    parser.error("--workflows needs at least 150 tasks")
if args.reorder is not None and args.reorder < 150:
    parser.error("--reorder needs at least 150 tasks")
if args.edits is not None and args.edits < 150:
    parser.error("--edits needs at least 150 tasks")
if args.history is not None and args.history < 1:
    parser.error("--history needs a positive event count")
if args.profile is not None and not 1 <= args.profile <= 12:
    parser.error("--profile needs 1–12 trials")
if args.visits is not None and not 1 <= args.visits <= 12:
    parser.error("--visits needs 1–12 trials")

ROUTES = {
    "dashboard": "Dashboard",
    "my-tasks": "My tasks",
    "projects": "Projects",
    "calendar": "All dates",
    "inbox": "Inbox",
    "settings": "Settings",
    **{
        "projects/1/" + name: name.title()
        for name in ("list", "calendar", "timeline", "analytics", "team", "archive")
    },
    "projects/1/assistant": "AI assistant",
    "tasks/1500": "Board",
}

db = "perf_" + secrets.token_hex(6)


def docker(op):
    subprocess.run(
        ["docker", "exec", "karya-local-postgres", op, "-U", "postgres", db], check=True
    )


# Start observing before application scripts run. All timestamps are milliseconds
# from navigation or the action, except app_ms, a server duration through headers.
PROFILE = r"""
(() => {
  const one = selector => document.querySelector(selector);
  const card = '.card[data-task-id="3"]';
  const title = 'Review monthly report 3';
  const round = n => Math.round(n * 10) / 10;
  function measure(ready, act) {
    return new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(Error('Timed out: ' + ready)), 12000);
      const observer = new MutationObserver(() => {
        if (!ready()) return;
        observer.disconnect();
        const elapsed = () => round(performance.now() - start);
        const dom_ms = elapsed();
        requestAnimationFrame(() => {
          const frame1_ms = elapsed();
          requestAnimationFrame(() => {
            const frame2_ms = elapsed();
            clearTimeout(timeout);
            const api = performance.getEntriesByType('resource')
              .filter(r => r.startTime >= start && r.name.includes('/api/'))
              .map(r => ({
                path: new URL(r.name).pathname,
                bytes: r.decodedBodySize,
                start_ms: round(r.startTime - start),
                end_ms: round(r.responseEnd - start),
                app_ms: r.serverTiming.find(t => t.name === 'app')?.duration ?? null
              }));
            resolve({dom_ms, frame1_ms, frame2_ms, api});
          });
        });
      });
      observer.observe(document, {childList: true, subtree: true, characterData: true});
      const start = act ? performance.now() : 0;
      if (act) act();
    });
  }
  window.routeProfile = measure(() => {
    if (location.pathname === '/projects')
      return one('.projectLink')?.textContent.includes('Benchmark');
    if (location.pathname === '/inbox')
      return one('article[data-view="Inbox"]')?.textContent.includes('Recent activity');
    if (location.pathname === '/settings')
      return !!one('.personalSettings input[name=title]');
    if (location.pathname === '/tasks/1500')
      return one('.taskRead h2')?.textContent === 'Review monthly report 1500' &&
        !!one('.properties select:enabled');
    if (location.pathname.endsWith('/dashboard') || location.pathname.endsWith('/analytics'))
      return !!one('.distribution') && !!one('.taskRow strong');
    if (location.pathname.endsWith('/calendar'))
      return !!one('.calendar button');
    if (location.pathname.endsWith('/assistant'))
      return one('select[aria-label="Task context"]')?.options.length > 1;
    if (location.pathname.endsWith('/archive'))
      return !!one('.archiveState') ||
        one('article[data-view="Archive"]')?.textContent.includes('No archived tasks.');
    if (location.pathname.endsWith('/timeline'))
      return !!one('.timeline button strong')?.textContent.startsWith('Review monthly report ');
    if (location.pathname.endsWith('/team'))
      return !!one('article[data-view="Team"] .row strong') &&
        !!one('article[data-view="Team"] .featurePanel');
    if (location.pathname.endsWith('/list') || location.pathname === '/my-tasks') {
      const rows = document.querySelectorAll('.taskRow strong');
      return rows.length === 50 && rows[49].textContent === 'Review monthly report 50'
        && one('.inlineActions small')?.textContent === '1 of 30';
    }
    const lanes = [...document.querySelectorAll('.lane')];
    return lanes.length === 3 && lanes.every(lane => lane.querySelector('.card'))
      && one(card + ' strong')?.textContent === title;
  });
  window.drawerProfile = () => measure(
    () => one('.taskRead h2')?.textContent === title && one('.properties select:enabled'),
    () => one(card).click()
  );
  window.projectProfile = title => measure(
    () => one('article[data-view="Team"] h1')?.textContent === title,
    () => one('article[data-view="Team"] .featurePanel form').requestSubmit()
  );
  window.editProfile = () => measure(
    () => !one('.taskEdit') && !one('.taskRead') && location.pathname.endsWith('/board'),
    () => one('.taskEdit').requestSubmit()
  );
  window.listSaveProfile = title => measure(
    () => !one('.taskEdit') && location.pathname.endsWith('/list') &&
      one('.taskRow strong')?.textContent === title,
    () => one('.taskEdit').requestSubmit()
  );
  window.dayProfile = total => measure(
    () => !!one('.week button[aria-pressed=true]') && !!one('.taskRow strong') &&
      one('.distribution')?.viewBox.baseVal.width === total,
    () => [...document.querySelectorAll('.week button')].find(
      el => el.textContent.includes(total + ' due')).click()
  );
  window.quickProfile = n => {
    const title = 'Review monthly report ' + n;
    let typed = false, chosen = false;
    return measure(() => {
      const input = one('.quick input');
      if (input && !typed) {
        typed = true;
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,'#'+n);
        input.dispatchEvent(new Event('input',{bubbles:true}));
      }
      const hit = one('.quick [role=option] span');
      if (hit?.textContent === title && !chosen) {
        chosen = true;
        hit.click();
      }
      return chosen && one('.taskRead h2')?.textContent === title &&
        one('.taskRead')?.textContent.includes('a'.repeat(200));
    }, () => one('aside button.find').click());
  };
  window.newTaskProfile = n => measure(
    () => one('.taskEdit select[name=blocked]')?.options.length === n + 1 &&
      !!one('.taskEdit select[aria-label="Use template"] option:not([value=""])'),
    () => one(".projectHeading button.primary").click()
  );
  window.nextEditor = ([n, previous]) => measure(
    () => {
      const choices = one('.taskEdit select[name=blocked]');
      return choices?.options.length === n &&
        choices.querySelector('option[value="3"]')?.textContent.endsWith(previous);
    },
    () => [...document.querySelectorAll('.taskPanel button')].find(
      el => el.textContent.trim()==='Edit').click()
  );
  window.filterProfile = n => measure(
    () => document.querySelectorAll('.lane .card').length===1 &&
      one('.lane .card strong').textContent === 'Review monthly report '+n,
    () => {
      const input = one('input[aria-label="Filter tasks"]');
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,'K-'+n);
      input.dispatchEvent(new Event('input',{bubbles:true}));
    }
  );
  window.tabProfile = ([tab, total]) => measure(
    () => one('.projectHeading progress')?.max === total &&
      (tab === "team"
        ? !!one('article[data-view="Team"] .row strong') &&
          !!one('article[data-view="Team"] .featurePanel')
        : document.querySelectorAll(".lane .card").length > 0 &&
          [...document.querySelectorAll(".lane h3 small")].reduce((n,el) => n+Number(el.textContent),0) === total),
    () => one('main nav a[href$="/' + tab + '"]').click()
  );
  window.statusProfile = status => measure(
    () => !one('.taskRead') && one('.lane[data-status="' + status + '"] ' + card),
    () => {
      const select = one('.properties select');
      if (select.value === status) throw Error('Stale status');
      select.value = status;
      select.dispatchEvent(new Event('change', {bubbles: true}));
    }
  );
})();
"""


def profile_routes(page, n, trials):
    def report(action, sample):
        if trial:  # Discard the first run of each workflow to warm caches.
            row = {"tasks": n, "trial": trial, "action": action, **sample}
            print(json.dumps(row), flush=True)

    # Toggle the same visible task, keeping all three lanes populated at 30 tasks.
    for trial in range(trials + 1):
        page.goto(host + "/projects/1/board", wait_until="commit")
        board = page.evaluate("routeProfile")
        assert sum(map(int, page.locator(".lane h3 small").all_text_contents())) == n
        report("board", board)
        report("drawer", page.evaluate("drawerProfile()"))
        status = page.locator(".properties select").input_value()
        target = "In progress" if status == "To do" else "To do"
        with page.expect_response(lambda r: r.request.method == "PATCH") as saved:
            update = page.evaluate("status => statusProfile(status)", target)
        assert saved.value.status == 200
        changed = saved.value.json()["changed"][0]
        assert changed["id"] == 3 and changed["status"] == target
        assert changed["version"] == saved.value.request.post_data_json["version"] + 1
        report("status", update)

    if n == 1500:
        for view in ("list", "timeline", "team"):
            for trial in range(trials + 1):
                page.goto(host + "/projects/1/" + view, wait_until="commit")
                report(view, page.evaluate("routeProfile"))


def profile_visits(page, trials):
    # This supplements the original visit timer. Keep both clocks so a
    # small change near a frame boundary can be checked against real content.
    for trial in range(trials + 1):
        for route in ("projects/1/board", *ROUTES):
            page.goto(host + "/" + route, wait_until="commit")
            sample = page.evaluate("routeProfile")
            if route == "projects/1/board":
                assert (
                    sum(map(int, page.locator(".lane h3 small").all_text_contents()))
                    == 1500
                )
            if route in ("dashboard", "projects/1/analytics"):
                assert (
                    page.locator(".distribution").evaluate(
                        "svg => svg.viewBox.baseVal.width"
                    )
                    == 1500
                )
            if trial:
                report_view(1500, route, trial, sample)


def project_history(api, uid):
    """Compare the newest 200 visible events across gaps and many busy projects."""
    from sqlalchemy import text

    with Session.begin() as s:
        other = User(name="Other", role="manager")
        s.add(other)
        s.flush()
        s.add(Project(id=1001, manager=other.id, name="Hidden"))
        outsider = other.id

    def events(first, projects, count, actor):
        with Session.begin() as s:
            s.execute(
                text("""
                    INSERT INTO events(project, actor, at, action, state)
                    SELECT :first + (i % :projects), :actor, :at, 'edit', ''
                    FROM generate_series(0, :n - 1) i
                """),
                dict(
                    first=first,
                    projects=projects,
                    n=count,
                    actor=actor,
                    at=now() - 3600,
                ),
            )
            s.execute(text("ANALYZE events"))

    def observe(action, admin=False):
        # This fixture has no approval events. Only the admin can see the
        # sign-in event. Neither user joins the other manager's project.
        with Session() as s:
            expected = s.scalars(
                text("""
                    SELECT id FROM events
                    WHERE project BETWEEN 1 AND 500 OR (:admin AND project IS NULL)
                    ORDER BY id DESC LIMIT 200
                """),
                {"admin": admin},
            ).all()
        assert len(expected) == 200
        for trial in range(7):
            start = time.perf_counter()
            response = api.get(
                "/api/state", headers={"X-Karya-View": "team:1"}
            ).raise_for_status()
            elapsed = (time.perf_counter() - start) * 1000
            data = response.json()
            assert [entry["id"] for entry in data["events"]] == expected
            assert data["revision"] == expected[0]
            if trial:
                print(
                    json.dumps(
                        dict(
                            action=action,
                            trial=trial,
                            ms=round(elapsed, 2),
                            bytes=len(response.content),
                            sql=int(response.headers["x-queries"]),
                        )
                    ),
                    flush=True,
                )

    events(1, 1, 300, uid)
    observe("single")
    events(1001, 1, 30000, outsider)
    observe("hidden")
    with Session.begin() as s:
        s.add_all(
            Project(id=i, manager=uid, name=f"Project {i}") for i in range(2, 501)
        )
        s.flush()
        s.add_all(Member(project=i, user=uid, active=True) for i in range(2, 501))
        s.flush()
        s.execute(text("ANALYZE members"))
        s.execute(text("ANALYZE projects"))
    observe("quiet")
    events(1, 500, 100000, uid)
    observe("interleaved")
    events(1, 1, 500, uid)
    observe("one-busy")
    events(1001, 1, 30000, outsider)
    observe("one-busy-hidden")
    events(1, 500, 25, uid)
    observe("gap")
    with Session.begin() as s:
        s.get(User, uid).role = "admin"
    observe("admin", True)
    events(1, 500, 1000, uid)
    observe("admin-active", True)


def history(api, uid, n):
    from sqlalchemy import text
    from models import Event

    with Session.begin() as s:
        other = User(name="Other manager", role="manager")
        s.add(other)
        s.flush()
        s.add(Project(id=2, manager=other.id, name="Separate project"))
        # Keep the project quiet. A reminder due inside the trial would add
        # a real mail event and advance the revision between status writes.
        s.add(
            Task(
                id=1,
                project=1,
                owner=uid,
                creator=uid,
                title="Quiet",
                due=now() + 360000,
            )
        )
        s.flush()
        entries = [
            Event(project=1, actor=uid, action="edit", at=now() - 3600)
            for _ in range(55)
        ]
        s.add_all(entries)
        s.flush()
        revision = entries[-1].id
        s.execute(
            text("""
            INSERT INTO events(project, actor, at, action, state)
            SELECT 2, :actor, :at, 'hidden', '' FROM generate_series(1, :n)
        """),
            {"actor": other.id, "at": now() - 60, "n": n},
        )
        s.execute(text("ANALYZE events"))
    for route in ("version", "state", "tasks/1"):
        for trial in range(11):
            if route == "tasks/1":
                # Keep the latest visible event separated from the tail.
                with Session.begin() as s:
                    s.add(Event(project=2, actor=other.id, action="hidden"))
            start = time.perf_counter()
            response = (
                api.patch(
                    "/api/tasks/1",
                    json=dict(
                        project=1,
                        version=trial + 1,
                        status="To do" if trial % 2 else "In progress",
                    ),
                    headers={"Idempotency-Key": f"history-trial-{trial}"},
                )
                if route == "tasks/1"
                else api.get("/api/" + route, headers={"X-Karya-View": "team:1"})
            ).raise_for_status()
            ms = (time.perf_counter() - start) * 1000
            data = response.json()
            if route == "state":
                assert len(data["events"]) == 55 and all(
                    e["project"] == 1 for e in data["events"]
                )
                assert data["revision"] == revision
            elif route == "version":
                assert data["revision"] == revision
            else:
                assert (
                    data["base"] == revision
                    and data["changed"][0]["version"] == trial + 2
                )
                revision = data["revision"]
            print(
                json.dumps(
                    dict(
                        route=route,
                        trial=trial,
                        ms=round(ms, 2),
                        sql=int(response.headers["x-queries"]),
                    )
                )
            )


def edit_profiles(page, n):
    """Check the committed task independently of the browser's close animation."""
    from sqlalchemy import text

    page.set_default_timeout(60000)
    with Session.begin() as s:
        s.execute(
            text("UPDATE tasks SET status='To do' WHERE id IN (1,2,:n)"), {"n": n}
        )
        s.execute(
            text("UPDATE tasks SET details=json_build_object('blocked', 1) WHERE id=2")
        )
    version = 1
    for action, blocked in [("plain", 0), ("leaf", 1), ("sparse", 2), ("chain", n - 2)]:
        if action == "chain":
            with Session.begin() as s:
                s.execute(
                    text(
                        "UPDATE tasks SET status='To do', details=json_build_object('blocked',id-1) "
                        "WHERE id BETWEEN 2 AND :last"
                    ),
                    {"last": n - 2},
                )
        for trial in range(6):
            page.goto(host + f"/tasks/{n}")
            page.evaluate(
                """n => {
                document.addEventListener("click", () => {
                    const start = performance.now();
                    const observer = new MutationObserver(() => {
                        if (document.querySelector("select[name=blocked]")?.options.length !== n) return;
                        window.editorReady = performance.now()-start;
                        observer.disconnect();
                    });
                    observer.observe(document,{childList:true,subtree:true});
                },{once:true,capture:true});
            }""",
                n,
            )
            page.get_by_role("button", name="Edit", exact=True).click()
            page.locator("select[name=blocked]").select_option(str(blocked))
            editor_ms = page.evaluate("window.editorReady")
            assert editor_ms is not None
            title = f"Review {action} {trial}"
            page.locator(".taskEdit input[name=title]").fill(title)
            with page.expect_response(
                lambda r: r.url.endswith("/api/do/edit")
            ) as saved:
                sample = page.evaluate("editProfile()")
            assert saved.value.status == 200
            version += 1
            with Session() as s:
                task = s.get(Task, n)
                assert (task.title, task.version, task.details["blocked"]) == (
                    title,
                    version,
                    blocked,
                )
            if trial:
                print(
                    json.dumps(
                        dict(
                            tasks=n,
                            action=action,
                            trial=trial,
                            editor_ms=round(editor_ms, 1),
                            sql=int(saved.value.headers["x-queries"]),
                            bytes=len(saved.value.body()),
                            **sample,
                        )
                    ),
                    flush=True,
                )


def report_view(n, action, trial, sample):
    if trial:
        requests = [r for r in sample["api"] if r["path"] != "/api/local/updates"]
        print(
            json.dumps(
                dict(
                    tasks=n,
                    action=action,
                    trial=trial,
                    reads=len(requests),
                    bytes=sum(r["bytes"] for r in requests),
                    **sample,
                )
            ),
            flush=True,
        )


def navigation(page, n):
    page.set_default_timeout(60000)
    for trial in range(5):
        page.goto(host + "/projects/1/board")
        page.locator(".card").first.wait_for()
        report_view(n, "quick", trial, page.evaluate("quickProfile", n))
        assert page.url == host + f"/tasks/{n}"
        page.go_back()
        page.locator(".card").first.wait_for()
        page.goto(host + "/dashboard")
        page.wait_for_function(
            "n=>document.querySelector('.distribution')?.viewBox.baseVal.width===n",
            arg=n,
        )
        report_view(n, "day", trial, page.evaluate("dayProfile", n * 2 // 3))
        assert "day=" in page.url
        first = page.locator(".taskRow").first
        first.evaluate("""row=>{
            const div = row.closest('[style*="overflow-y: auto"]');
            if (div) div.scrollTop=div.scrollHeight;
        }""")
        page.locator(".taskRow", has_text=f"Review monthly report {n}").first.wait_for()
        page.goto(host + "/projects/1/list?page=2")
        first.click()
        page.get_by_role("button", name="Edit", exact=True).click()
        title = "Saved from List " + str(trial)
        page.locator(".taskEdit input[name=title]").fill(title)
        with page.expect_response(lambda r: r.url.endswith("/api/do/edit")) as saved:
            sample = page.evaluate("listSaveProfile", title)
        assert saved.value.status == 200 and page.url.endswith("/list?page=2")
        report_view(n, "list-save", trial, sample)
        with Session() as s:
            assert s.get(Task, 51).title == title

    # Edit two different cards in one session. The second task's choices
    # must include the name just saved, even if no second read is needed.
    for trial in range(5):
        page.goto(host + "/projects/1/board")
        page.locator('.card[data-task-id="3"]').click()
        page.get_by_role("button", name="Edit", exact=True).click()
        title = f"First card {trial}"
        page.locator(".taskEdit input[name=title]").fill(title)
        with page.expect_response(lambda r: r.url.endswith("/api/do/edit")) as response:
            page.evaluate("editProfile()")
        assert response.value.status == 200
        page.locator('.card[data-task-id="6"]').click()
        page.get_by_role("button", name="Edit", exact=True).wait_for()
        report_view(n, "next-editor", trial, page.evaluate("nextEditor", [n, title]))
        page.keyboard.press("Escape")
        page.wait_for_url(host + "/projects/1/board")
        page.goto(host + "/projects/1/board")
        page.locator(".card").first.wait_for()
        report_view(n, "filter", trial, page.evaluate("filterProfile", n))
        # A filtered board shows matching cards without project progress.
        assert page.locator(".lane .card").count() == 1
        assert page.locator(".lane .card").get_attribute("data-task-id") == str(n)
        assert page.locator(".projectHeading progress").count() == 0
        page.get_by_role("button", name="Clear filters").click()
        page.wait_for_function(
            "n => document.querySelector('.projectHeading progress')?.max === n",
            arg=n,
        )


def spread(page, n):
    from sqlalchemy import text

    # Pair each parent with one child. Use local noons across six weeks,
    # including any daylight saving change in the browser's time zone.
    times = page.evaluate("""() => {
        const first = new Date(2027, 2, 1);
        return Array.from({length:42}, (_,i) =>
            new Date(2027, 2, 1-first.getDay()+i,12).getTime()/1000);
    }""")
    with Session.begin() as s:
        s.execute(
            text("""
            UPDATE tasks SET parent=CASE WHEN id % 2=0 THEN id-1 END,
                due=(CAST(:times AS int[]))[1+(id-1) % 42],
                body=repeat('a',2400)
        """),
            {"times": times},
        )
        s.execute(text("ANALYZE tasks"))
    for view in ("board", "calendar"):
        for trial in range(5):
            url = host + "/projects/1/" + view
            if view == "calendar":
                url += "?month=2027-03"
                page.goto(url, wait_until="commit")
                sample = page.evaluate("routeProfile")
            else:
                with page.expect_request(
                    lambda r: (
                        r.url.endswith("/api/state")
                        and r.headers.get("x-karya-view") == "board:1"
                    )
                ) as read:
                    page.goto(url, wait_until="commit")
                    sample = page.evaluate("routeProfile")
                data = read.value.response().json()
            report_view(n, "spread-" + view, trial, sample)
            if view == "board":
                assert data["children"]["3"] == [1, 0]
                first = page.locator('.card[data-task-id="3"]')
                assert "0/1" in first.inner_text()
                with page.expect_response(
                    lambda r: "/api/boards/1/lane" in r.url
                ) as more:
                    page.locator(".lane").first.get_by_text("Load more").click()
                loaded = more.value.json()
                totals = {**data["children"], **(loaded.get("children") or {})}
                assert totals["99"] == [1, 0] and loaded["tasks"][0]["id"] == 99
                page.locator(".lane").first.locator(
                    '[style*="overflow-y: auto"]'
                ).evaluate("el => el.scrollTop=0")
                first.click()
                assert "a" * 2400 in page.locator(".taskRead").inner_text()
                page.locator(".related", has_text="Review monthly report 4").wait_for()
            else:
                assert page.locator(".calendar > div:has(button)").count() == 42
                target = str((n - 1) % 42 + 1)
                first = page.get_by_role(
                    "button", name="Review monthly report " + target, exact=True
                )
                first.evaluate("""el => {
                    const scroll = el.closest('[style*="overflow-y: auto"]');
                    scroll.scrollTop = scroll.scrollHeight;
                }""")
                page.get_by_role(
                    "button", name=f"Review monthly report {n}", exact=True
                ).click()
                assert "a" * 2400 in page.locator(".taskRead").inner_text()
            page.keyboard.press("Escape")
            page.wait_for_url(url)
            page.locator(".taskRead").wait_for(state="detached")


def surfaces(page, n):
    """Measure actual content, then check the last row or option outside the timer."""
    from sqlalchemy import text
    from functools import partial

    page.set_default_timeout(60000)
    report = partial(report_view, n)

    def last(selector, title):
        first = page.locator(selector).first
        first.evaluate("""el => {
            const div = el.closest('[style*="overflow-y: auto"]');
            if (div) div.scrollTop = div.scrollHeight;
        }""")
        page.locator(selector).filter(has_text=title).first.wait_for()

    with Session.begin() as s:
        t = s.get(Task, n)
        t.details = {"template": True, "labels": "Original"}
        due = t.due
        s.execute(
            text("SELECT setval(pg_get_serial_sequence('tasks','id'),:n)"), {"n": n}
        )
    month = page.evaluate(
        """due=>{
        const date = new Date(due*1000);
        return date.getFullYear()+'-'+String(date.getMonth()+1).padStart(2,'0')
    }""",
        due,
    )
    title = f"Review monthly report {n}"
    for path in [
        "dashboard",
        "projects/1/analytics",
        "projects/1/calendar?month=" + month,
        "projects/1/assistant",
    ]:
        for trial in range(4):
            page.goto(host + "/" + path, wait_until="commit")
            sample = page.evaluate("routeProfile")
            name = path.split("/")[-1].split("?")[0]
            report(name, trial, sample)
            if name in ("dashboard", "analytics"):
                assert page.locator(".distribution rect").first.get_attribute(
                    "width"
                ) == str(n)
                last(".taskRow", title)
            elif name == "calendar":
                assert page.locator(".projectHeading progress").get_attribute(
                    "max"
                ) == str(n)
                last(".calendar button", title)
            else:
                selector = page.get_by_label("Task context", exact=True)
                assert selector.locator("option").count() == 1 + n * 2 // 3
                selector.select_option(str(n))
                assert selector.input_value() == str(n)
                page.get_by_label("AI action", exact=True).select_option("Summary")
                assert (
                    selector.locator("option").count() == 1 + n
                    and selector.input_value() == "0"
                )
    for trial in range(4):
        page.goto(host + "/projects/1/board")
        page.locator(".card").first.wait_for()
        sample = page.evaluate("newTaskProfile", n + trial)
        report("new-task", trial, sample)
        page.get_by_label("Use template").select_option(str(n))
        field = page.get_by_label("Task title", exact=True)
        assert field.input_value() == title
        name = f"Task from template {trial}"
        field.fill(name)
        with page.expect_response(lambda r: r.url.endswith("/api/do/create")) as saved:
            sample = page.evaluate("editProfile()")
        assert saved.value.status == 200
        report("create", trial, sample)
        with Session() as s:
            created = s.get(Task, saved.value.json()["id"])
            assert (
                created.title == name
                and created.details["labels"] == "Original"
                and created.body == "a" * 200
            )
    with Session.begin() as s:
        s.execute(text("UPDATE tasks SET archived='archive',wake=NULL"))
    for trial in range(4):
        # Inspect the actual navigation response without an extra state read.
        with page.expect_response(
            lambda r: (
                r.url == host + "/api/state"
                and r.request.headers.get("x-karya-view") == "archive-page:1"
            )
        ) as archive:
            page.goto(host + "/projects/1/archive", wait_until="commit")
            sample = page.evaluate("routeProfile")
        report("archive", trial, sample)
        assert archive.value.status == 200
        assert archive.value.json()["archive"]["total"] == n + 4
        assert page.locator(".projectHeading progress").count() == 0
        last(".row", name)
    with page.expect_response(lambda r: r.url.endswith("/api/do/restore")) as restored:
        page.locator(".row", has_text=name).get_by_text("Restore").click()
    assert restored.value.status == 200
    with Session() as s:
        assert s.get(Task, n + 4).archived == ""


def reorder(page, n):
    """Exercise the board's drag handlers, committed response and visible ordering."""
    page.set_default_timeout(60000)
    page.goto(host + "/projects/1/board")
    page.locator('.card[data-task-id="6"]').wait_for()
    for trial in range(7):
        before = trial % 2 == 0
        with page.expect_response(lambda r: r.url.endswith("/api/do/order")) as saved:
            elapsed = page.evaluate(
                """async before => {
              const source = document.querySelector('.card[data-task-id="6"]');
              const anchor = document.querySelector('.card[data-task-id="3"]');
              const box = anchor.getBoundingClientRect();
              const dataTransfer = new DataTransfer();
              const fire = (el, type) => el.dispatchEvent(new DragEvent(type, {
                bubbles: true, cancelable: true, dataTransfer,
                clientY: box.top + box.height * (before ? 0.25 : 0.75),
              }));
              const first = () => document.querySelector('.lane .card')?.dataset.taskId;
              const expected = before ? '6' : '3';
              if (first() === expected) throw Error('Stale board');
              const start = performance.now();
              fire(source, 'dragstart');
              fire(anchor, 'dragover');
              fire(anchor, 'drop');
              fire(source, 'dragend');
              while (first() !== expected) {
                if (performance.now()-start > 50000) throw Error('Order did not change');
                await new Promise(requestAnimationFrame);
              }
              return (await frames()) - start;
            }""",
                before,
            )
        assert saved.value.status == 200
        payload = saved.value.body()
        with Session() as s:
            lane = (
                s.query(Task.id, Task.rank)
                .filter_by(project=1, status="To do")
                .order_by(Task.rank, Task.id)
                .all()
            )
            ids = list(range(3, n + 1, 3))
            if before:
                ids[0], ids[1] = ids[1], ids[0]
            assert lane == [(tid, i) for i, tid in enumerate(ids)]
            assert s.get(Task, 6).version == trial + 2 and s.get(Task, 3).version == 1
        print(
            json.dumps(
                dict(
                    tasks=n,
                    trial=trial,
                    ms=round(elapsed, 1),
                    bytes=len(payload),
                    sql=int(saved.value.headers["x-queries"]),
                )
            )
        )


def workflows(page, n):
    """Time through visible content and two frame callbacks. Validate outside the timer."""
    from models import Event

    def report(action, trial, sample, response):
        assert response.status == 200
        if trial:
            print(
                json.dumps(
                    dict(
                        tasks=n,
                        action=action,
                        trial=trial,
                        sql=int(response.headers["x-queries"]),
                        bytes=sum(r["bytes"] for r in sample["api"]),
                        **sample,
                    )
                ),
                flush=True,
            )

    page.set_default_timeout(60000)

    for name in ("timeline", "team", "team-501"):
        if name == "team-501":
            with Session.begin() as s:
                people = [User(name=f"Person {i}", role="member") for i in range(500)]
                s.add_all(people)
                s.flush()
                s.add_all(
                    Member(user=p.id, project=1, active=True) for p in people[::2]
                )
        view = name.split("-")[0]
        for trial in range(6):
            with page.expect_response(lambda r: r.url == host + "/api/state") as state:
                page.goto(host + "/projects/1/" + view, wait_until="commit")
                sample = page.evaluate("routeProfile")
            report(name, trial, sample, state.value)
            if view == "timeline":
                first = page.locator(".timeline button").first
                target = page.locator(".timeline").get_by_text(
                    f"Review monthly report {n}", exact=True
                )
            else:
                payload = state.value.json()
                assert (
                    payload["listing"]["total"] == n
                    and payload["listing"]["done"] == n // 3
                )
                assert len(payload["users"]) == (501 if name == "team-501" else 1)
                first = page.locator('article[data-view="Team"] .row strong').first
                target = page.locator('article[data-view="Team"] .row').get_by_text(
                    payload["users"][-1]["name"], exact=True
                )
            first.evaluate("""el => {
              const scroll = el.closest('[style*="overflow-y: auto"]');
              if (scroll) scroll.scrollTop = scroll.scrollHeight;
            }""")
            target.scroll_into_view_if_needed()
            assert target.is_visible()

    page.get_by_text("Project settings", exact=True).click()
    for trial in range(6):
        title = f"Benchmark update {trial}"
        page.get_by_label("Project name").fill(title)
        with page.expect_response(
            lambda r: r.url.endswith("/api/do/project-edit")
        ) as saved:
            sample = page.evaluate("title => projectProfile(title)", title)
        report("project-edit", trial, sample, saved.value)
        with Session() as s:
            assert s.get(Project, 1).name == title

    start = time.perf_counter()
    response = api.post(
        "/api/do/bulk",
        headers={"Idempotency-Key": "complete-benchmark"},
        json={
            "project": 1,
            "action": "status",
            "status": "Done",
            "items": [{"id": i, "version": 1} for i in range(1, 101)],
        },
    ).raise_for_status()
    result = response.json()
    elapsed = round((time.perf_counter() - start) * 1000, 1)
    assert len(result["events"]) == 100 and len(result["changed"]) == 67
    with Session() as s:
        assert (
            s.query(Task).filter(Task.id <= 100, Task.status == "Done").count() == 100
        )
        assert s.query(Event).filter_by(action="Bulk status").count() == 100
    print(
        json.dumps(
            dict(
                tasks=n,
                action="complete-100",
                elapsed_ms=elapsed,
                sql=int(response.headers["x-queries"]),
            )
        ),
        flush=True,
    )

    page.goto(host + "/projects/1/board")
    page.locator(".card").first.wait_for()
    for trial in range(6):
        for tab in ["team", "board"]:
            sample = page.evaluate("tabProfile", [tab, n])
            if trial:
                reads = [r for r in sample["api"] if r["path"] == "/api/state"]
                print(
                    json.dumps(
                        dict(
                            tasks=n,
                            action=tab + "-tab",
                            trial=trial,
                            reads=len(reads),
                            bytes=sum(r["bytes"] for r in reads),
                            **sample,
                        )
                    ),
                    flush=True,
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
        print(
            "Database",
            connection.exec_driver_sql("select version()").scalar(),
            file=sys.stderr
            if args.profile
            or args.visits
            or args.workflows
            or args.reorder
            or args.edits
            or args.history
            or args.multi_project
            or args.surfaces
            or args.navigation
            or args.spread
            else sys.stdout,
        )

    server = subprocess.Popen([sys.executable, "-m", "tools.browser_server", "8193"])
    with httpx.Client(base_url=host, headers={"X-Karya": "1"}, timeout=30) as api:
        wait_for_fixture(api, server)
        account = {"email": "benchmark@karya.test", "password": secrets.token_hex(18)}
        secret = (
            api.post("/api/local/setup", json=account)
            .raise_for_status()
            .json()["secret"]
        )
        # Finish the password check within the same TOTP window. Setup is
        # outside all measured requests and no authentication rule changes.
        remaining = 30 - time.time() % 30
        if remaining < 1:
            time.sleep(remaining + 0.01)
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

        if args.history:
            history(api, uid, args.history)
            sys.exit(0)
        if args.multi_project:
            project_history(api, uid)
            sys.exit(0)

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
            page.add_init_script(
                PROFILE
                if args.profile
                or args.visits
                or args.workflows
                or args.edits
                or args.surfaces
                or args.navigation
                or args.spread
                else """window.long=[];new PerformanceObserver(list=>long.push(...list.getEntries().map(x=>x.duration))).observe({type:'longtask',buffered:true})
   window.frames=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(performance.now()))))
   window.boardReady=new Promise(resolve=>{const o=new MutationObserver(()=>{if(document.querySelector('.card')){o.disconnect();resolve(frames())}});o.observe(document,{childList:true,subtree:true})})"""
            )
            last = 0
            one_size = (
                args.bulk
                or (1500 if args.visits else None)
                or args.catalog
                or args.workflows
                or args.reorder
                or args.edits
                or args.surfaces
                or args.navigation
                or args.spread
            )
            for n in [one_size] if one_size else [30, 300, 1500]:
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
                if args.visits:
                    profile_visits(page, args.visits)
                    b.close()
                    sys.exit(0)
                if args.spread:
                    spread(page, n)
                    b.close()
                    sys.exit(0)
                if args.navigation:
                    navigation(page, n)
                    b.close()
                    sys.exit(0)
                if args.surfaces:
                    surfaces(page, n)
                    b.close()
                    sys.exit(0)
                if args.edits:
                    edit_profiles(page, n)
                    b.close()
                    sys.exit(0)
                if args.reorder:
                    reorder(page, n)
                    b.close()
                    sys.exit(0)
                if args.workflows:
                    workflows(page, n)
                    b.close()
                    sys.exit(0)
                if args.profile:
                    profile_routes(page, n, args.profile)
                    continue
                if args.catalog:
                    page.set_default_timeout(60000)
                    page.add_init_script("""window.dataReads = () => {
                        const reads = performance.getEntriesByType('resource')
                            .filter(r => /\\/api\\/(state|tasks\\?)/.test(r.name));
                        return [reads.length, reads.reduce((n,r) => n + r.decodedBodySize, 0)];
                    }""")
                    for trial in range(4):
                        page.goto(host + "/dashboard", wait_until="commit")
                        page.wait_for_function(
                            "n => document.querySelector('.distribution')?.viewBox.baseVal.width === n",
                            arg=n,
                        )
                        ready = page.evaluate("frames()")
                        dashboard = page.evaluate("dataReads()")
                        page.goto(host + "/projects/1/list?page=2", wait_until="commit")
                        page.locator(".taskRow strong").nth(49).wait_for()
                        assert (
                            page.locator(".taskRow strong").first.inner_text()
                            == "Review monthly report 51"
                        )
                        elapsed = page.evaluate(
                            """async n => {
                            const start = performance.now();
                            performance.clearResourceTimings();
                            document.querySelector('main nav a[href*="/board"]').click();
                            const count = () => Array.from(document.querySelectorAll('.lane h3 small'))
                                .reduce((sum, el) => sum + Number(el.textContent), 0);
                            while (count() !== n || !document.querySelector('.card')) {
                                if (performance.now() - start > 60000) throw Error('Incomplete board');
                                await new Promise(requestAnimationFrame);
                            }
                            return (await frames()) - start;
                        }""",
                            n,
                        )
                        if trial:
                            print(
                                n,
                                "Dashboard ms",
                                round(ready, 1),
                                "requests,bytes",
                                dashboard,
                                "List to board ms",
                                round(elapsed, 1),
                                "requests,bytes",
                                page.evaluate("dataReads()"),
                            )
                    b.close()
                    sys.exit(0)
                if args.bulk:
                    from models import Event

                    page.set_default_timeout(60000)
                    page.goto(host + "/")
                    page.wait_for_url(host + "/projects/1/board")
                    page.locator(".card").first.wait_for()
                    assert (
                        sum(
                            map(int, page.locator(".lane h3 small").all_text_contents())
                        )
                        == n
                    )
                    print(n, "Home to board ms", round(page.evaluate("boardReady"), 1))

                    # Time List navigation separately from submitting the archive.
                    page.add_init_script("""window.listReady = new Promise(resolve => {
                        const observer = new MutationObserver(() => {
                            if (document.querySelectorAll('.taskRow strong').length === 50) {
                                observer.disconnect();
                                resolve(window.frames());
                            }
                        });
                        observer.observe(document, {childList: true, subtree: true});
                    })""")
                    page.goto(host + "/projects/1/list")
                    page.locator(".taskRow strong").nth(49).wait_for()
                    print(n, "List ready ms", round(page.evaluate("listReady"), 1))
                    page.get_by_text("Bulk edit", exact=False).click()
                    page.get_by_label("Bulk action").select_option("archive")
                    boxes = page.locator(".featurePanel input[type=checkbox]")
                    assert boxes.count() == 50
                    boxes.evaluate_all("els => els.forEach(el => el.click())")
                    page.get_by_text("50 selected", exact=False).wait_for()
                    page.once("dialog", lambda dialog: dialog.accept())
                    with page.expect_response(
                        lambda r: r.url.endswith("/api/do/bulk")
                    ) as saved:
                        elapsed = page.evaluate("""async () => {
                            const start = performance.now();
                            document.querySelector('.featurePanel form').requestSubmit();
                            while (document.querySelector('.taskRow strong')?.textContent !== 'Review monthly report 51') {
                                if (performance.now() - start > 60000) throw Error('List did not advance');
                                await new Promise(requestAnimationFrame);
                            }
                            return (await frames()) - start;
                        }""")
                    assert saved.value.status == 200
                    assert len(saved.value.json()["changed"]) == 50
                    print(
                        n,
                        "List archive 50 ms",
                        round(elapsed, 1),
                        "SQL",
                        saved.value.headers["x-queries"],
                        saved.value.headers["server-timing"],
                    )
                    page.close()

                    # The API accepts 100. Use the next 100 untouched tasks.
                    payload = {
                        "project": 1,
                        "action": "archive",
                        "items": [{"id": i, "version": 1} for i in range(51, 151)],
                    }
                    start = time.perf_counter()
                    result = api.post(
                        "/api/do/bulk",
                        json=payload,
                        timeout=60,
                        headers={"Idempotency-Key": "archive-benchmark"},
                    ).raise_for_status()
                    assert len(result.json()["changed"]) == 100
                    print(
                        n,
                        "API archive 100 ms",
                        round((time.perf_counter() - start) * 1000, 1),
                        "SQL",
                        result.headers["x-queries"],
                    )
                    with Session() as s:
                        assert (
                            s.query(Task)
                            .filter_by(archived="archive", version=2)
                            .filter(Task.id <= 150)
                            .count()
                            == 150
                        )
                        assert (
                            s.query(Task).filter_by(archived="", version=1).count()
                            == n - 150
                        )
                        assert (
                            s.query(Event).filter_by(action="Bulk archive").count()
                            == 150
                        )
                    b.close()
                    sys.exit(0)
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
            if args.profile or args.boards_only:
                b.close()
                sys.exit(0)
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
            for route, view in ROUTES.items():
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
