"""Production API smoke checks only against disposable localhost Postgres."""

import os
from contextlib import contextmanager
from unittest.mock import patch
from sqlalchemy import event
from sqlalchemy.engine import make_url

db = make_url(os.environ["DATABASE_URL"])
if db.host not in ("127.0.0.1", "localhost") or os.getenv("KARYA_DEMO"):
    raise RuntimeError("Disposable localhost DB required")
from main import app, auth
from models import Session, Config, engine, now
from delivery import tick
from fastapi.testclient import TestClient

os.environ.update(
    ADMIN_UID="root",
    RESEND_KEY="test",
    APPROVED_AI_BASE="https://example.com/v1",
)
clients = {}


@contextmanager
def sql_budget(action, maximum):
    """Count client statements including sign-in checks, never SQL or values."""
    count = 0

    def executed(*args):
        nonlocal count
        count += 1

    # These requests use a fresh session and run outside the concurrency tests.
    # Wall-clock timings belong to the paired browser benchmark.
    event.listen(engine, "before_cursor_execute", executed)
    try:
        yield
    finally:
        event.remove(engine, "before_cursor_execute", executed)
    assert 0 < count <= maximum, (action, count, maximum)


def exchange(actor):
    client = TestClient(app, base_url="https://testserver", headers={"x-karya": "1"})
    result = client.post(
        "/api/session", headers={"authorization": "Bearer " + actor}, json={}
    )
    if result.status_code == 200:
        clients[actor] = client
    return result


def request(actor, op="", status=200, **kw):
    if actor not in clients:
        assert exchange(actor).status_code == 200
    client = clients[actor]
    h = {"x-karya": "1"}
    res = (
        client.post("/api/do/" + op, headers=h, json=kw)
        if op
        else client.get("/api/state", headers=h)
    )
    assert res.status_code == status, (op, res.status_code, res.text[:150])
    return res.json()


def verify(token, check_revoked):
    assert check_revoked
    return dict(
        uid=token,
        email=token + "@example.test",
        auth_time=now(),
        email_verified=True,
        firebase=dict(sign_in_second_factor="totp" if token != "noMFA" else ""),
    )


with (
    patch.object(auth, "verify_id_token", verify),
    patch.object(
        auth,
        "get_user",
        lambda uid: type(
            "Account",
            (),
            dict(
                disabled=False,
                email_verified=True,
                email=uid + "@example.test",
                tokens_valid_after_timestamp=0,
            ),
        )(),
    ),
    patch("main.enqueue"),
    patch("delivery.enqueue"),
):
    assert exchange("noMFA").status_code == 403
    root = request("root")["me"]["id"]
    mgr = request("lead")["me"]["id"]
    request("root", "role", user=mgr, role="manager")
    pid = request("lead", "project", title="Private")["id"]
    request("root", "ai", status=403, project=pid, mode="Ask")
    assert not request("root")["projects"]
    t = request(
        "lead",
        "create",
        project=pid,
        title="Presentation",
        owner=mgr,
        due=now() - 4 * 86400,
    )["id"]
    from sqlalchemy import text

    from main import lock_project
    from models import Member, Project, Task

    # A reminder can have a task locked while an editor is about to lock
    # that same task. Reproduce the two wake updates that caused a deadlock.
    with Session() as editor, Session() as worker:
        reminder = worker.get(Task, t, with_for_update=True)
        assert lock_project(editor, pid)
        worker.execute(text("SET LOCAL lock_timeout = '500ms'"))
        reminder.wake = None
        worker.flush()
        reminder.wake = now() + 60
        worker.flush()
        # Another writer still cannot take the project lock.
        assert (
            worker.get(
                Project, pid, with_for_update={"key_share": True, "skip_locked": True}
            )
            is None
        )
    print("Concurrent reminder and project lock check passed")

    unlocked = []

    def verify_unlock(*args, **kwargs):
        with Session.begin() as other:
            assert other.get(Project, pid, with_for_update={"nowait": True})
            assert other.get(Task, t, with_for_update={"nowait": True})
            unlocked.append(True)
        from unittest.mock import Mock

        response = Mock()
        response.json.return_value = {"id": "test-receipt"}
        return response

    with patch("delivery.httpx.post", side_effect=verify_unlock) as send:
        tick()
        tick()
        assert send.call_count == 1 and unlocked == [True]
    with Session.begin() as s:
        cfg = s.get(Config, 1)
        cfg.secret = "stub"
        cfg.model = "example"
        cfg.limit = 12
    with (
        patch(
            "socket.getaddrinfo", return_value=[(0, 0, 0, "", ("93.184.216.34", 443))]
        ),
        patch("ai.secrets") as secret,
        patch("ai.httpx.post") as post,
    ):
        secret.return_value.access_secret_version.return_value.payload.data = b"test"
        post.return_value.raise_for_status.return_value.json.return_value = {
            "content": [{"text": "ok"}],
            "choices": [{"message": {"content": "ok"}}],
        }
        for provider in ("Anthropic", "OpenAI", "Gemini", "Compatible"):
            with Session.begin() as s:
                s.get(Config, 1).provider = provider
            assert request("lead", "ai", project=pid, mode="Summary")["answer"] == "ok"
        for mode in (
            "Plan",
            "Daily briefing",
            "Balance workload",
            "Search",
            "Assign",
            "Draft",
            "Risks",
            "Ask",
        ):
            # Separate windows keep the per-minute limit independent from the monthly cap.
            with patch("ai.now", return_value=now() + 120):
                assert request("lead", "ai", project=pid, mode=mode)["answer"] == "ok"
            import json

            context = json.loads(
                post.call_args.kwargs["json"]["messages"][-1]["content"]
            )
            assert context["tasks"][0]["id"] == t and context["members"][0]["id"] == mgr
        request("lead", "ai", status=429, project=pid, mode="Ask")
        assert post.call_count == 12
    request("root", "role", user=mgr, role="suspended", status=409)
    employee = request("employee")["me"]["id"]
    request("root", "role", user=employee, role="suspended")
    request("employee", status=401)
    request("root", "role", user=employee, role="member")
    request("employee", status=401)
    from models import Event
    from sqlalchemy.exc import DBAPIError

    # Hold the project lock until the status command has finished checking
    # its receipt. The command must include this commit in its merge base.
    from concurrent.futures import ThreadPoolExecutor
    import time

    with ThreadPoolExecutor(max_workers=1) as pool, Session() as writer:
        lock_project(writer, pid)
        version = writer.get(Task, t).version
        prior = Event(actor=root, task=t, project=pid, action="edit")
        writer.add(prior)
        writer.flush()

        def command(key):
            return clients["lead"].patch(
                f"/api/tasks/{t}",
                headers={"X-Karya": "1", "Idempotency-Key": key},
                json={"project": pid, "version": version, "status": "In progress"},
            )

        original_key = "concurrent-project-edit"
        response = pool.submit(command, original_key)
        # Observe real contention instead of assuming where the lock is taken.
        deadline = time.monotonic() + 10
        blocked = text("""
            SELECT EXISTS (SELECT 1 FROM pg_locks WHERE NOT granted
                AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))
        """)
        while not writer.scalar(blocked):
            assert not response.done() and time.monotonic() < deadline
            time.sleep(0.01)
        writer.commit()
        result = response.result(timeout=10).raise_for_status().json()
        assert result["base"] == prior.id
        assert result["revision"] > prior.id
        assert [row["id"] for row in result["events"]] == [result["revision"]]
        assert result["events"][0]["at"] > 0 and result["events"][0]["state"] == ""
    print("Concurrent commit included in status merge base")

    # A rejected activity event must roll back both the retry key and the
    # task edit, even when the two INSERTs share a PostgreSQL statement.
    import commands
    from models import CommandReceipt
    from sqlalchemy.exc import IntegrityError

    with Session() as s:
        original = s.get(Task, t).title
        s.get(Task, t).title = "Should roll back"
        key = "rollback-of-combined-event"
        s.info["receipt"] = CommandReceipt(actor=mgr, key=key, fingerprint="test")
        try:
            commands.finish(s, {"id": t}, activity=(pid, mgr, [(-1, None, "edit")]))
        except IntegrityError:
            s.rollback()
        else:
            raise AssertionError("Activity without a task was accepted")
        assert s.get(Task, t).title == original
        assert s.get(CommandReceipt, (mgr, key)) is None
    print("Failed event rolled back the task and operation key")

    def check_totals(s):
        live = s.execute(
            text("""
            SELECT project, status, count(*) FROM tasks
            WHERE archived = '' GROUP BY project, status ORDER BY project, status
        """)
        ).all()
        stored = s.execute(
            text("""
            SELECT project, status, total FROM task_stage_totals
            WHERE total <> 0 ORDER BY project, status
        """)
        ).all()
        assert stored == live, (stored, live)

    # Exercise set inserts, independent and mixed updates, rollback, deletion,
    # cross-project moves and concurrent writes to the same stage counter.
    second = request("lead", "project", title="Another project")["id"]
    with Session.begin() as s:
        cards = [
            Task(
                project=second,
                creator=mgr,
                owner=mgr,
                due=now() + 3600,
                title=f"Check {i}",
                details={"recur": 7} if i == 0 else {},
            )
            for i in range(132)
        ]
        s.add_all(cards)
        s.flush()
        check_totals(s)
        with s.begin_nested() as trial:
            s.query(Task).filter_by(project=second).update({Task.status: "Done"})
            s.query(Task).filter(Task.id == cards[0].id).update({Task.project: pid})
            s.query(Task).filter(Task.id == cards[1].id).delete()
            s.query(Task).filter(Task.id == cards[2].id).update(
                {Task.archived: "archive"}
            )
            check_totals(s)
            trial.rollback()
        check_totals(s)
        ids = [c.id for c in cards]

    def change_stage(i):
        with Session.begin() as s:
            s.get(Task, ids[i]).status = "In progress"

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(change_stage, [-1, -2]))
    with Session() as s:
        check_totals(s)

    def scoped(actor, view):
        return (
            clients[actor]
            .get(
                "/api/state",
                headers={"X-Karya": "1", "X-Karya-View": f"{view}:{second}"},
            )
            .raise_for_status()
            .json()
        )

    filtered = {"X-Karya-View": f"catalog:{second}", "X-Karya-Filter": "q=check+13"}
    page = clients["lead"].get("/api/state", headers=filtered).raise_for_status().json()
    assert [t["id"] for t in page["tasks"]] == [ids[13], ids[130], ids[131]]
    assert clients["root"].get("/api/state", headers=filtered).json()["tasks"] == []
    continuation = dict(project=second, compact=True, batch=True, after=ids[13])
    for actor, expected in (("lead", ids[130:]), ("root", [])):
        page = (
            clients[actor]
            .get("/api/tasks", params=continuation, headers=filtered)
            .raise_for_status()
            .json()
        )
        assert [t["id"] for t in page["tasks"]] == expected

    def complete():
        return (
            clients["lead"]
            .post(
                "/api/do/bulk",
                headers={"X-Karya": "1", "Idempotency-Key": "recurring-plan-test"},
                json={
                    "project": second,
                    "action": "status",
                    "status": "Done",
                    "items": [{"id": ids[i], "version": 1} for i in (1, 0, 2)],
                },
            )
            .raise_for_status()
            .json()
        )

    completed = complete()
    assert complete() == {"ok": True, "replayed": True}
    created = next(row["id"] for row in completed["changed"] if row["id"] not in ids)
    assert [event["task"] for event in completed["events"]] == [
        ids[1],
        created,
        ids[0],
        ids[2],
    ]
    assert completed["events"][1]["recipient"] == mgr
    assert completed["events"][1]["action"] == "Recurring task created"
    assert all(row["at"] > 0 and row["state"] == "" for row in completed["events"])
    assert scoped("root", "team")["listing"]["total"] == 0
    forbidden = scoped("root", "board")
    assert (
        "board" not in forbidden
        and not forbidden["tasks"]
        and not forbidden.get("children")
    )
    for view, maximum in [("team", 2), ("list", 3), ("timeline", 2)]:
        with sql_budget(view, maximum):
            state = scoped("lead", view)
        totals = state["timeline" if view == "timeline" else "listing"]
        assert (totals["total"], totals["done"]) == (133, 3)
        if view == "team":
            assert state["tasks"] == [] and "schedule" not in state
        if view == "timeline":
            assert state["tasks"] == [] and len(state["schedule"]) == 128
    assert {k: p["total"] for k, p in scoped("lead", "board")["board"].items()} == {
        "To do": 128,
        "In progress": 2,
        "Done": 3,
    }
    lane_path = f"/api/boards/{second}/lane"
    params = {"status": "To do", "after": ""}
    assert (
        clients["root"]
        .get(lane_path, headers={"X-Karya": "1"}, params=params)
        .status_code
        == 403
    )
    seen = []
    for _ in range(4):
        segment = (
            clients["lead"]
            .get(lane_path, headers={"X-Karya": "1"}, params=params)
            .raise_for_status()
            .json()
        )
        assert len(segment["tasks"]) == 32 and segment["total"] == 128
        seen.extend(r["id"] for r in segment["tasks"])
        params["after"] = segment["next"]
    assert params["after"] is None and len(set(seen)) == 128
    params["after"] = "2147483647.2147483647"
    assert clients["lead"].get(
        lane_path, headers={"X-Karya": "1"}, params=params
    ).json() == {
        "total": 128,
        "tasks": [],
        "next": None,
    }
    path = f"/api/projects/{second}/timeline?offset=128&version={state['revision']}"
    assert clients["root"].get(path, headers={"X-Karya": "1"}).status_code == 403
    with sql_budget("next timeline window", 2):
        tail = (
            clients["lead"]
            .get(path, headers={"X-Karya": "1"})
            .raise_for_status()
            .json()
        )
    assert len(tail["schedule"]) == 5
    start = now() - 60
    for mode, days in [("overview", 7), ("dates", 42)]:
        periods = ",".join(str(start + i * 86400) for i in range(days + 1))
        view = {
            "X-Karya": "1",
            "X-Karya-View": f"{mode}:{second}",
            "X-Karya-Periods": periods,
        }
        report = (
            clients["lead"].get("/api/state", headers=view).raise_for_status().json()
        )
        counts = report["overview" if mode == "overview" else "calendar"]
        assert (counts["total"], counts["done"]) == (133, 3)
        if mode == "overview":
            assert counts["week"] == [129] + [0] * 6 and counts["assigned"] == {
                str(mgr): 130
            }
            window = [start, start + 23 * 3600]
            week = ",".join(
                map(str, [start] + [window[1] + 86400 * i for i in range(7)])
            )
            selected = (
                clients["lead"]
                .get(
                    "/api/state",
                    headers={
                        **view,
                        "X-Karya-View": f"overview::{start},{window[1]}",
                        "X-Karya-Periods": week,
                    },
                )
                .raise_for_status()
                .json()
            )
            info = selected["overview"]
            assert info["day"] == window and info["done"] == 0
            assert info["total"] == info["week"][0] >= 129
            assert info["mine"] >= 130 and info["assigned"][str(mgr)] >= 129
            assert {
                t[1] for t in selected["schedule"] if start <= t[7] < window[1]
            } >= {second}
        else:
            assert counts["days"][0] == 132 and counts["days"][7] == 1
        page = (
            f"/api/projects/{second}/dates?offset=128&version={report['revision']}"
            f"&calendar={mode == 'dates'}&low={start}&high={start + 86400}"
        )
        assert clients["root"].get(page, headers={"X-Karya": "1"}).status_code == 403
        later = (
            clients["lead"]
            .get(page, headers={"X-Karya": "1"})
            .raise_for_status()
            .json()
        )
        assert len(later["schedule"]) == (1 if mode == "overview" else 4)
    request("lead", "archive", project=second, id=ids[0], version=2)
    assert clients["lead"].get(path, headers={"X-Karya": "1"}).status_code == 409
    assert clients["lead"].get(page, headers={"X-Karya": "1"}).status_code == 409
    end = (
        clients["lead"]
        .get(
            "/api/state",
            headers={"X-Karya": "1", "X-Karya-View": f"list:{second}:99999999"},
        )
        .raise_for_status()
        .json()
    )
    assert end["listing"] == {"total": 132, "done": 2, "page": 3}
    assert len(end["tasks"]) == 32
    with Session() as s:
        check_totals(s)
    print(
        "Project totals, concurrent changes, recurring batch and authorized timeline passed"
    )

    # Check the actual PostgreSQL edit endpoint with both kinds of links.
    # Use an untouched part of the same project, after the count assertions.
    def edit(index, blocked, status=200, version=1):
        return request(
            "lead",
            "edit",
            status,
            project=second,
            id=ids[index],
            title=f"Dependency {index}",
            version=version,
            owner=mgr,
            due=now() + 3600,
            blocked=blocked,
        )

    edit(10, ids[9])
    edit(11, ids[10])
    assert edit(9, ids[11], 409)["detail"] == "Dependency cycle"
    assert edit(12, t, 422)["detail"] == "Select an active task in this project"
    assert edit(12, ids[0], 422)["detail"] == "Select an active task in this project"
    with Session.begin() as s:
        s.get(Task, ids[13]).parent = ids[12]
        s.get(Task, ids[14]).status = "Done"
    assert edit(13, ids[12], 409)["detail"] == "A child cannot depend on its parent"
    assert edit(14, ids[11], 409)["detail"] == "Finish the prerequisite first"
    edit(13, ids[11])
    assert edit(9, ids[12], 409)["detail"] == "Dependency cycle"
    with Session.begin() as s:
        s.get(Task, ids[9]).details = {"blocked": t}
    assert edit(15, ids[12], 422)["detail"] == "Select an active task in this project"
    edit(15, ids[16])  # The invalid branch is unreachable.
    with Session() as s:
        assert s.get(Task, ids[9]).version == 1
        assert s.get(Task, ids[15]).details["blocked"] == ids[16]
    print("PostgreSQL dependency graph, nested cycles and invalid links passed")

    # Exercise the keyed single-row status path, including a rejected event
    # after validation. The failed command must leave the version, stage,
    # counter and receipt unchanged.
    with Session() as s:
        current = s.get(Task, t, with_for_update=True)
        before_move = (current.version, current.status, current.wake)
        current.status = "To do"
        current.version += 1
        current.wake = now()
        key = "rejected-status-activity"
        s.info["receipt"] = CommandReceipt(actor=mgr, key=key, fingerprint="test")
        s.info["changes"] = {"base": 0, "tasks": {}, "events": {}}
        try:
            commands.finish(
                s,
                {"id": t},
                activity=(pid, mgr, [(t, -1, "status To do")]),
                status_task=current,
            )
        except IntegrityError:
            s.rollback()
        else:
            raise AssertionError("Status change accepted a missing recipient")
        assert (current.version, current.status, current.wake) == before_move
        assert s.get(CommandReceipt, (mgr, key)) is None
        check_totals(s)

    def change_occurrence(key, status):
        return (
            clients["lead"]
            .patch(
                f"/api/tasks/{created}",
                headers={"Idempotency-Key": key},
                json={"project": second, "version": 1, "status": status},
            )
            .raise_for_status()
            .json()
        )

    unchanged = change_occurrence("same-step-status", "To do")
    assert unchanged["changed"] == [] and len(unchanged["events"]) == 1
    again = change_occurrence("recurring-status", "Done")
    assert len(again["changed"]) == 2
    assert [e["action"] for e in again["events"]] == [
        "Recurring task created",
        "status Done",
    ]
    assert change_occurrence("recurring-status", "Done") == {
        "id": created,
        "replayed": True,
    }
    with Session() as s:
        assert s.get(Task, created).status == "Done"
        check_totals(s)
    print("Single status rollback, unchanged, recurring completion and retry passed")

    # Single-event edits combine the activity and receipt in one statement.
    # Check sparse updates, changes to task details, scheduling and retries.
    saved_id = ids[24]
    with Session.begin() as s:
        row = s.get(Task, saved_id)
        row.warned, row.escalated, row.last = True, True, 17
        row.manual = 41
        future = row.due + 600
        current_version = row.version

    def save_edit(key, body):
        return clients["lead"].post(
            "/api/do/edit", json=body, headers={"Idempotency-Key": key}
        )

    body = dict(
        project=second,
        id=saved_id,
        title="Edited",
        body="notes",
        priority="High",
        version=current_version,
        owner=mgr,
        due=future,
        blocked=ids[16],
        labels=" team ",
        custom=" result ",
        start=future - 100,
        template=True,
    )
    edit_key = "same-edit-key"
    with sql_budget("edit with a leaf prerequisite", 6):
        changed = save_edit(edit_key, body).raise_for_status().json()
    assert [event["action"] for event in changed["events"]] == ["edit"]
    assert len(changed["changed"]) == 1
    assert save_edit(edit_key, body).raise_for_status().json() == {
        "id": saved_id,
        "replayed": True,
    }
    assert save_edit("stale-edit", body).status_code == 422  # Key too short
    stale = save_edit("stale-edit-key", body)
    assert stale.status_code == 409, stale.json()
    assert stale.json()["detail"] == "Task changed. Refresh first."
    with Session() as s:
        edited = s.get(Task, saved_id)
        assert changed["changed"] == [commands.task_data(edited)]
        assert (
            edited.title,
            edited.body,
            edited.priority,
            edited.due,
            edited.owner,
        ) == ("Edited", "notes", "High", future, mgr)
        assert edited.version == current_version + 1
        assert edited.details == dict(
            blocked=ids[16],
            labels="team",
            custom="result",
            template=True,
            start=future - 100,
            recur=0,
        )
        assert not edited.warned and not edited.escalated
        assert edited.manual == 41 and edited.last == 0 and edited.wake
        assert s.get(CommandReceipt, (mgr, "stale-edit-key")) is None
        check_totals(s)
    second_edit = dict(body, version=current_version + 1, title="Only the title")
    with sql_budget("title-only save", 6):
        save_edit("title-only-edit", second_edit).raise_for_status()
    with Session() as s:
        edited = s.get(Task, saved_id)
        assert (
            edited.title == "Only the title" and edited.version == current_version + 2
        )
        assert edited.body == "notes" and edited.manual == 41 and edited.due == future
    print("Keyed edit, sparse changes, reminders, stale version and retry passed")

    with sql_budget("move task to In progress", 5):
        moved = (
            clients["lead"]
            .patch(
                f"/api/tasks/{saved_id}",
                headers={"Idempotency-Key": "move-after-title-edit"},
                json={
                    "project": second,
                    "version": current_version + 2,
                    "status": "In progress",
                },
            )
            .raise_for_status()
            .json()
        )
    with Session() as s:
        saved = s.get(Task, saved_id)
        assert saved.status == "In progress" and saved.version == current_version + 3
        assert moved["changed"] == [commands.task_data(saved)]
        check_totals(s)

    # Match the browser benchmark. A long chain must not turn into a query
    # per link, and validating it must still reject a cycle at the far end.
    with Session.begin() as s:
        chain = Project(name="Dependency checks", manager=mgr)
        s.add(chain)
        s.flush()
        s.add(Member(project=chain.id, user=mgr, active=True))
        nodes = [
            Task(project=chain.id, title=str(i), owner=mgr, creator=mgr, due=future)
            for i in range(1500)
        ]
        s.add_all(nodes)
        s.flush()
        for previous, node in zip(nodes, nodes[1:-2]):
            node.details = {"blocked": previous.id}
    edit_chain = dict(
        project=chain.id,
        id=nodes[-1].id,
        title="Last",
        version=1,
        owner=mgr,
        due=future,
        blocked=nodes[-3].id,
    )
    with sql_budget("edit with 1,498 prerequisites", 7):
        result = save_edit("long-chain-edit", edit_chain).raise_for_status().json()
    assert result["changed"][0]["details"]["blocked"] == nodes[-3].id
    cycle = dict(edit_chain, id=nodes[0].id, blocked=nodes[-1].id)
    rejected = save_edit("long-chain-cycle", cycle)
    assert (
        rejected.status_code == 409 and rejected.json()["detail"] == "Dependency cycle"
    )
    with Session() as s:
        assert s.get(Task, nodes[0].id).version == 1
        assert s.get(Task, nodes[-1].id).details["blocked"] == nodes[-3].id
        assert s.get(CommandReceipt, (mgr, "long-chain-cycle")) is None
    print("Timeline, Team, List and save statement budgets passed")

    # An exact retry is allowed even over the limit. Neither that retry nor
    # a rate-limited new key may wait for a busy project.
    with Session.begin() as s:
        s.add_all(Event(actor=mgr, project=pid, action="edit") for _ in range(60))
    with ThreadPoolExecutor(max_workers=1) as pool, Session() as writer:
        lock_project(writer, pid)
        replay = pool.submit(command, original_key).result(timeout=5)
        assert replay.raise_for_status().json() == {"id": t, "replayed": True}
        assert (
            pool.submit(command, "rate-limited-key").result(timeout=5).status_code
            == 429
        )
    print("Receipt replay and rate limit while project locked passed")

    # Greek final sigma and dotted I can differ between a browser and a
    # database collation. More than 60 near matches share the numeric
    # suffix, and the Kelvin sign lowercases to the same k as a task ID.
    with Session.begin() as s:
        s.get(Project, second).name = "Mélodie 77221"
        s.add_all(
            Task(
                project=second,
                owner=mgr,
                creator=mgr,
                due=now() + 360000,
                title="Été 72145",
            )
            for _ in range(130)
        )
        hit = Task(
            project=second,
            owner=mgr,
            creator=mgr,
            due=now() + 360000,
            title="İstanbul ΟΣ %_ K-72145",
        )
        s.add(hit)
        s.flush()
        expected = [{"id": hit.id, "project": second, "title": hit.title}]

    def quick(actor, term):
        return (
            clients[actor]
            .post("/api/quick", json={"query": term})
            .raise_for_status()
            .json()
        )

    for term in ("İstanbul", "ΟΣ", "%_", "K-72145", f"K-{hit.id}", hit.title):
        assert quick("lead", term.lower()) == expected, term
        assert quick("root", term.lower()) == []
    assert len(quick("lead", "été")) == 60
    assert len(quick("lead", "mélodie 77221")) == 60
    assert quick("root", "mélodie 77221") == []
    print("Quick Open Unicode matches, access and result cap passed")

    # The integrated initial reads must authorize the project even with just
    # a task ID. Check an empty window, ties, child progress, a long body,
    # the full-page cursor and withdrawal of access.
    def opened(actor, view):
        data = (
            clients[actor]
            .get("/api/state", headers={"X-Karya-View": view})
            .raise_for_status()
            .json()
        )
        if actor == "lead":
            assert all("email" not in u for u in data["users"])
        return data

    with Session.begin() as s:
        sample = Project(manager=mgr, name="Date window")
        s.add(sample)
        s.flush()
        s.add(Member(project=sample.id, user=mgr, active=True))
    view = f"timeline:{sample.id}"
    empty = opened("lead", view)
    assert empty["schedule"] == [] and empty["children"] == {}
    assert empty["timeline"] == dict(first=None, last=None, total=0, done=0, size=128)
    day = now() + 360000
    with Session.begin() as s:
        parent = Task(
            project=sample.id,
            creator=mgr,
            owner=mgr,
            title="Earlier start",
            body="Long" * 400,
            due=day,
            details={"start": day - 300},
            rank=2,
        )
        s.add(parent)
        s.flush()
        child = Task(
            project=sample.id,
            creator=mgr,
            owner=mgr,
            title="First",
            due=day,
            parent=parent.id,
            rank=1,
        )
        later = Task(
            project=sample.id,
            creator=mgr,
            owner=mgr,
            title="Last",
            due=day + 7200,
            status="Done",
            parent=parent.id,
        )
        s.add_all([child, later])
    data = opened("lead", view)
    assert [row[0] for row in data["schedule"]] == [child.id, parent.id, later.id]
    assert data["children"] == {str(parent.id): [2, 1]}
    assert data["timeline"] == dict(
        first=day - 300, last=day + 7200, total=3, done=1, size=128
    )
    deep = f"task:{parent.id}"
    data = opened("lead", deep)
    assert data["board"]["To do"]["tasks"][1]["body"] == parent.body
    assert data["children"] == {str(parent.id): [2, 1]}
    assert "board" not in opened("root", deep)
    assert "schedule" not in opened("root", view)
    first = opened("lead", "full")
    assert len(first["tasks"]) == 150 and first["more"] == first["tasks"][-1]["id"]
    assert not opened("root", "full")["tasks"]
    with Session.begin() as s:
        s.get(Project, sample.id).details = {"archived": True}
    assert "board" not in opened("lead", deep)
    assert "schedule" not in opened("lead", view)
    with Session.begin() as s:
        s.get(Project, sample.id).details = {}
        s.get(Member, (sample.id, mgr)).active = False
    assert "board" not in opened("lead", deep)
    assert "schedule" not in opened("lead", view)
    print(
        "Authorized task, timeline, window bounds, child progress and full cursor passed"
    )

    # Include more than 200 projects, a large gap in visible activity, and
    # approvals that may be visible under two rules. Compare the whole feed
    # with a straightforward membership query, then withdraw access.

    def check_feed(actor, uid):
        admin = actor == "root"
        response = (
            clients[actor]
            .get("/api/state", headers={"X-Karya-View": "summary"})
            .raise_for_status()
            .json()
        )
        with Session() as s:
            relevant = s.query(Member.project).filter_by(user=uid, active=True)
            can_read = Event.project.in_(relevant)
            if admin:
                can_read |= Event.project.is_(None) | (
                    (Event.actor == uid)
                    & Event.action.in_(["approve accept", "approve reject"])
                )
            expected = [
                i
                for (i,) in s.query(Event.id)
                .filter(can_read)
                .order_by(Event.id.desc())
                .limit(200)
            ]
        assert [item["id"] for item in response["events"]] == expected
        assert len(expected) == 200
        with sql_budget("poll visible revision", 1):
            latest = clients[actor].get("/api/version").raise_for_status().json()
        assert latest["revision"] == response["revision"]
        return response

    with Session.begin() as s:
        projects = [Project(manager=mgr, name=f"Visible {i}") for i in range(205)]
        hidden = Project(manager=employee, name="Unrelated")
        s.add_all([*projects, hidden])
        s.flush()
        for p in projects:
            s.add_all(
                Member(project=p.id, user=uid, active=True) for uid in (mgr, root)
            )
            s.add(Event(project=p.id, actor=mgr, action="edit"))
        s.flush()
        s.add_all(
            Event(project=hidden.id, actor=employee, action="private")
            for _ in range(600)
        )
        s.flush()
        s.add(Event(project=projects[-1].id, actor=root, action="approve accept"))
        s.add(Event(project=hidden.id, actor=root, action="approve reject"))
        s.add(Event(actor=employee, action="system"))
        s.add(Event(project=hidden.id, actor=employee, action="request"))
    check_feed("lead", mgr)
    check_feed("root", root)
    with Session.begin() as s:
        s.add_all(
            Event(project=projects[0].id, actor=mgr, action="edit") for _ in range(240)
        )
    check_feed("lead", mgr)
    check_feed("root", root)
    with Session.begin() as s:
        s.get(Member, (projects[0].id, mgr)).active = False
    after = check_feed("lead", mgr)
    assert all(e["project"] != projects[0].id for e in after["events"])
    print("Ordered activity, gaps, visibility, deduplication and revocation passed")

    # Use separate actors so the first batch cannot consume the second
    # actor's rate allowance. Keep both UI and direct API limits covered.
    for size, maximum in [(50, 9), (100, 8)]:
        actor = f"bulk-{size}"
        owner = request(actor)["me"]["id"]
        request("root", "role", user=owner, role="manager")
        project = request(actor, "project", title="Archive checks")["id"]
        with Session.begin() as s:
            batch = [
                Task(
                    project=project,
                    title=str(i),
                    body=f"Task {i} " + "description " * 300,
                    details={"custom": f"archive payload {i}"},
                    owner=owner,
                    creator=owner,
                    rank=i,
                    due=now() + 3600,
                )
                for i in range(size + 50)
            ]
            s.add_all(batch)
        client = clients[actor]
        if size == 50:
            with sql_budget("Team project settings", 6):
                patch_result = (
                    client.post(
                        "/api/do/project-edit",
                        headers={
                            "X-Karya-View": f"team:{project}",
                            "Idempotency-Key": "rename-project",
                        },
                        json={
                            "project": project,
                            "title": "Updated",
                            "workflow": "Review",
                        },
                    )
                    .raise_for_status()
                    .json()
                )
            assert patch_result["project"]["name"] == "Updated"
            assert patch_result["changed"] == []
        headers = {"Idempotency-Key": f"archive-batch-{size}"}
        if size == 50:
            headers["X-Karya-View"] = f"list:{project}:1"
        selected = batch[:size][::-1]
        payload = dict(
            project=project,
            action="archive",
            items=[{"id": row.id, "version": 1} for row in selected],
        )
        # A late stale item must reject the entire operation and leave the
        # operation key available for a valid retry.
        stale = {
            **payload,
            "items": [*payload["items"][:-1], {"id": selected[-1].id, "version": 2}],
        }
        assert (
            client.post("/api/do/bulk", headers=headers, json=stale).status_code == 409
        )
        with Session() as s:
            assert (
                not s.query(Task).filter_by(project=project, archived="archive").count()
            )
        with sql_budget(f"archive {size}", maximum):
            result = (
                client.post("/api/do/bulk", headers=headers, json=payload)
                .raise_for_status()
                .json()
            )
        assert [event["task"] for event in result["events"]] == [t.id for t in selected]
        assert [field["id"] for field in result["changed"]] == [t.id for t in selected]
        for row, task in zip(result["changed"], selected):
            assert row["body"] == task.body and row["details"] == task.details
            assert row["version"] == 2 and row["archived"] == "archive"
            assert row["wake"] is None
        if size == 50:
            assert [r["id"] for r in result["refill"]["tasks"]] == [
                t.id for t in batch[size:]
            ]
        else:
            assert "refill" not in result
        retry = client.post("/api/do/bulk", headers=headers, json=payload)
        assert retry.raise_for_status().json() == {"ok": True, "replayed": True}
        with Session() as s:
            assert (
                s.query(Task)
                .filter_by(project=project, archived="archive", version=2)
                .count()
                == size
            )
            assert (
                s.query(Event).filter_by(project=project, action="Bulk archive").count()
                == size
            )
            check_totals(s)
    print("Team settings, both archive sizes, refill and replay budgets passed")

    with Session() as s:
        try:
            s.query(Event).filter(Event.id == -1).delete()
        except DBAPIError as exc:
            assert "append only" in str(exc)
            s.rollback()
        else:
            raise AssertionError("Event guard missing")
    print("PostgreSQL append-only guard and smoke passed. External services mocked.")

    # Reuse the same cookie and pooled connections across privacy changes.
    viewer = request("perfreader")["me"]["id"]
    request("root", "role", user=viewer, role="member")
    with Session.begin() as s:
        sample = Project(name="Visibility switch", manager=mgr)
        s.add(sample)
        s.flush()
        s.add_all(Member(project=sample.id, user=i, active=True) for i in (mgr, viewer))
        s.flush()
        hidden = Task(
            project=sample.id,
            title="Hidden sentinel",
            owner=mgr,
            creator=mgr,
            due=now() + 3600,
        )
        own = Task(
            project=sample.id,
            title="Assigned sentinel",
            owner=viewer,
            creator=mgr,
            due=now() + 3600,
        )
        s.add_all([hidden, own])
        s.flush()
        project_id, hidden_id = sample.id, hidden.id

    viewer_client = clients["perfreader"]
    for private in (False, True, False):
        with Session.begin() as s:
            s.get(Project, project_id).details = {"independent": private}
        for view in (
            "full",
            f"board:{project_id}",
            f"task:{hidden_id}",
            f"context:{project_id}",
        ):
            response = viewer_client.get("/api/state", headers={"X-Karya-View": view})
            response.raise_for_status()
            assert ("Hidden sentinel" in response.text) == (not private), view
            if view == "full" or view.startswith("context:"):
                assert "Assigned sentinel" in response.text
        continuation = viewer_client.get(
            "/api/tasks",
            params={"after": hidden_id - 1, "project": project_id, "context": True},
        ).raise_for_status()
        assert ("Hidden sentinel" in continuation.text) == (not private)
        assert "Assigned sentinel" in continuation.text
        detail = viewer_client.get(f"/api/tasks/{hidden_id}")
        assert detail.status_code == (404 if private else 200)
    print("Shared and private snapshot visibility passed")

    # Renewal ends the original transaction. A privacy change committed during
    # the identity check must apply to reads in the replacement transaction.
    from models import WebSession

    with Session.begin() as s:
        s.query(WebSession).filter_by(user_id=viewer).update({"expires": now() + 60})
    get_account = auth.get_user

    def change_privacy(uid):
        with Session.begin() as s:
            s.get(Project, project_id).details = {"independent": True}
        return get_account(uid)

    with patch.object(auth, "get_user", change_privacy):
        renewed = viewer_client.get("/api/state")
        renewed.raise_for_status()
        assert "set-cookie" in renewed.headers
        assert "Hidden sentinel" not in renewed.text
        assert "Assigned sentinel" in renewed.text

    # The same prepared board query must bind the current reader every time.
    other = request("perforigin")["me"]["id"]
    request("root", "role", user=other, role="member")
    with Session.begin() as s:
        s.add(Member(project=project_id, user=other, active=True))
        s.get(Task, hidden_id).owner = other
    for actor, expected in (
        ("perfreader", False),
        ("perforigin", True),
        ("perfreader", False),
    ):
        response = clients[actor].get(
            "/api/state", headers={"X-Karya-View": f"board:{project_id}"}
        )
        response.raise_for_status()
        assert ("Hidden sentinel" in response.text) == expected
        assert ("Assigned sentinel" in response.text) != expected
    print("Renewal race and alternating private readers passed")

    # A hidden update should neither expose activity nor force a refresh.
    before_hidden = request("perfreader")["revision"]
    with Session.begin() as s:
        s.add(Event(actor=mgr, project=project_id, task=hidden_id, action="edit"))
    assert request("perfreader")["revision"] == before_hidden
    for actor in ("perfreader", "perforigin"):
        current = request(actor)["revision"]
        poll = clients[actor].get("/api/version").raise_for_status().json()
        assert poll["revision"] == current, (actor, current, poll["revision"])
    print("Private task activity and poll revisions agree")
