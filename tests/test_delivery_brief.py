"""Adani acceptance checks on the real routes, with an isolated mail transport."""

import pytest
from test_karya import act, bulk_db, client, headers, create
from models import Member, Config, User, Task, Project, Completion, MailJob, now
import delivery
import insights


@pytest.fixture
def demo(bulk_db, monkeypatch):
    with bulk_db.begin() as s:
        s.get(Project, 1).details = {"independent": True}
        s.add(Config(id=1))
        s.add_all(
            [
                User(id=3, role="admin"),
                User(id=4, role="member", email="data@example.invalid"),
            ]
        )
        s.add(Member(project=1, user=4, active=True))
    monkeypatch.setattr(delivery, "Session", bulk_db)
    monkeypatch.setattr(delivery, "smtp_transport", lambda *args: None)
    return bulk_db


def report(uid, scope="mine", **kw):
    r = client.get(
        "/api/insights", headers=headers(uid), params=dict(scope=scope, **kw)
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_independent_review_and_history(demo):
    parent = create(u=2, owner=4, title="Create a presentation on the defence sector")
    a = create(
        u=2,
        parent=parent,
        owner=4,
        title="Research and collect relevant data",
        due=now() - 60,
    )
    b = create(u=2, parent=parent, owner=2, title="Prepare the presentation")
    act("archive", 2, 409, id=parent, version=1)
    act("status", 1, 403, id=parent, version=1, status="Done")
    act("status", 2, id=parent, version=1, status="Done")
    for v, state in enumerate(("Done", "To do", "Done", "In progress"), 1):
        act("status", 4, id=a, version=v, status=state)
    act("bulk", 2, items=[dict(id=b, version=1)], action="status", status="Done")
    for uid, scope, total in [
        (2, "managed", 3),
        (4, "mine", 2),
        (2, "mine", 1),
        (1, "managed", 0),
    ]:
        cards = report(uid, scope)["cards"]
        assert cards[-1]["count"] == total
        for c in cards:
            detail = report(uid, scope, metric=c["key"], start=c["start"], end=c["end"])
            assert c["count"] == detail["total"] == len(detail["rows"])
    assert report(4, metric="late")["rows"][0]["id"] == a
    with demo() as s:
        assert s.query(Completion).filter_by(task=a).count() == 2
    assert client.get(f"/api/tasks/{a}", headers=headers(3)).status_code == 404
    act("archive", 2, id=a, version=5)
    assert report(4, metric="late")["total"] == 0


def test_week_edges_and_pages(demo, monkeypatch):
    clock = now()
    monkeypatch.setattr(insights, "now", lambda: clock)
    _, lo, hi = list(insights.windows(clock, True))[-1]
    with demo.begin() as s:
        for i in range(1, 29):
            s.add(
                Task(
                    id=i,
                    project=1,
                    owner=2,
                    creator=2,
                    title=str(i),
                    due=clock + 604800,
                )
            )
        for stamp in (lo - 1, lo, lo + 30, hi):
            s.add(Completion(task=1, owner=2, actor=1, at=stamp))
    assert report(2, metric="todo", page=1)["total"] == 28
    assert len(report(2, metric="todo", page=1)["rows"]) == 3
    assert report(2, metric="upcoming")["total"] == 0
    assert report(2, metric="week", start=lo, end=hi)["rows"][0]["stamp"] == lo + 30


def test_revision_boundary_cooldown_and_cancel(demo, monkeypatch):
    clock = now()
    messages = []
    monkeypatch.setattr(delivery, "now", lambda: clock)
    monkeypatch.setattr(delivery, "smtp_transport", lambda *args: messages.append(args))
    t = create(owner=4, due=clock)
    act("manual", 1, 409, id=t, version=1)
    delivery.tick()
    assert not messages
    clock += 2
    delivery.tick()
    clock += 90000
    with demo.begin() as s:
        s.get(Task, t).wake = clock
    delivery.tick()
    assert len(messages) == 1 and messages[0][0] == "data@example.invalid"
    act("edit", 1, id=t, version=1, title="New date", owner=4, due=clock - 1)
    delivery.tick()
    assert len(messages) == 2
    assert (
        client.get(f"/api/tasks/{t}/reminders", headers=headers(2)).status_code == 404
    )
    assert (
        len(client.get(f"/api/tasks/{t}/reminders", headers=headers(4)).json()["rows"])
        == 2
    )
    act("manual", 1, id=t, version=2)
    act("manual", 1, 429, id=t, version=2)
    act("status", 4, id=t, version=2, status="Done")
    delivery.tick()
    assert len(messages) == 2
    assert (
        report(3, "operations", metric="Cancelled")["rows"][0]["history"][0]["reason"]
        == "Completed"
    )


def test_retry_exhaustion_and_permissions(demo, monkeypatch):
    t = create(owner=4, due=now() - 40)

    def fail(*args):
        raise TimeoutError("private transport detail")

    monkeypatch.setattr(delivery, "smtp_transport", fail)
    delivery.tick()
    for _ in range(7):
        with demo.begin() as s:
            job = s.query(MailJob).filter_by(task=t).one()
            assert job.available > now()
            job.available = now()
        delivery.dispatch()
    row = report(3, "operations", metric="Failed")["rows"][0]
    assert len(row["history"]) == 16 and "private" not in str(row)
    assert (
        client.get("/api/insights?scope=operations", headers=headers(1)).status_code
        == 403
    )
    for uid, code in [(1, 403), (3, 200), (3, 409)]:
        assert (
            client.post(
                "/api/retry-mail",
                params={"token": row["token"]},
                json={},
                headers=headers(uid),
            ).status_code
            == code
        )
    monkeypatch.setattr(delivery, "smtp_transport", lambda *args: None)
    delivery.dispatch()
    assert report(3, "operations", metric="Sent")["total"] == 1


def test_admin_access(demo):
    act("role", 3, user=2, role="admin")
    assert report(2, "operations")["cards"]
    act("role", 3, user=2, role="member")
    act("role", 3, 403, user=3, role="member")


def test_project_policy_round_trip_and_user_scopes(demo):
    project = act("project", 1, title="Hands-on planning", independent=True)["id"]
    with demo() as s:
        assert s.get(Project, project).details["independent"]
    act("project-edit", 1, project=project, title="Renamed")
    with demo() as s:
        assert s.get(Project, project).details["independent"]
    act("project-edit", 1, project=project, title="Team review", independent=False)
    with demo() as s:
        assert not s.get(Project, project).details.get("independent")
    t = create(u=2, owner=4)
    act("edit", 1, 403, id=t, version=1, title="Manager", owner=1, due=now())
    assert report(2, "managed", metric="todo", owner=4)["total"] == 1
    assert report(2, "managed", metric="todo", until="2001-01-01")["total"] == 0
    assert report(2, "mine", metric="todo")["total"] == 0
    denied = client.get(
        "/api/insights?scope=managed&since=2026-04-01&until=2026-03-01",
        headers=headers(2),
    )
    assert denied.status_code == 422


def test_private_work_does_not_cross_assignments(demo):
    parent = create(u=2, owner=2, title="Private briefing")
    child = create(u=2, owner=4, parent=parent, title="Research")
    assert client.get(f"/api/tasks/{parent}", headers=headers(4)).status_code == 404
    assert (
        client.get(f"/api/tasks/{parent}/focus", headers=headers(4)).status_code == 404
    )
    assert (
        client.get(f"/api/tasks/{child}", headers=headers(4)).json()["parent"] == parent
    )
    for view in ("full", "overview", "board:1", "list:1", "catalog:1", f"task:{child}"):
        bounds = ",".join(str(1797800000 + i * 86400) for i in range(8))
        r = client.get(
            "/api/state",
            headers={**headers(4), "X-Karya-View": view, "X-Karya-Periods": bounds},
        )
        assert r.status_code == 200 and "Private briefing" not in r.text, view
    act("duplicate", 4, 403, id=parent, version=1)
    act("comment", 4, 403, id=parent, version=1, body="hello")
    assert client.get(f"/api/tasks/{parent}", headers=headers(2)).status_code == 200
