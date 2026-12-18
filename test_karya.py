import os, tempfile

folder = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + folder.name + "/test.db"
from main import app, identity, db, check
from fastapi import Request, Depends
from fastapi.testclient import TestClient
from models import (
    now,
    Session,
    Task,
    Event,
    User,
    Base,
    Config,
    Member,
    Project,
    engine,
)
import delivery
from delivery import tick

Base.metadata.create_all(engine)
with Session.begin() as s:
    s.add(Config(id=1))
    for i, role in enumerate(["admin", "manager", "member", "member", "pending"], 1):
        s.add(User(id=i, uid=str(i), email=f"{i}@example.invalid", role=role))
        if i < 5:
            s.add(Member(project=1, user=i, active=True))
    s.add(Project(id=1, manager=2))
    s.add(Project(id=2, manager=2))
    for i in (1001, 1002):
        s.add(Task(id=i, project=1, creator=1, owner=2, due=now() + 4000))


def test_identity_override(request: Request, s=Depends(db)):
    check(request.headers.get("x-karya") == "1")
    u = s.get(User, int(request.headers["x-test"]))
    u.fresh = True
    return u


test_identity_override.__test__ = False
app.dependency_overrides[identity] = test_identity_override
delivery.smtp_transport = lambda *a: None
client = TestClient(app)


def headers(u):
    return {"x-test": str(u), "x-karya": "1"}


def act(op, u=1, code=200, **kwargs):
    r = client.post("/api/do/" + op, headers=headers(u), json={"project": 1, **kwargs})
    assert r.status_code == code, r.text
    return r.json()


def create(**kw):
    return act(
        "create", **dict({"title": "Review", "owner": 3, "due": now() + 100000}, **kw)
    )["id"]


def test_boundaries():
    assert client.get("/api/state").status_code == 403
    assert "tasks" not in client.get("/api/state", headers=headers(5)).json()
    act("role", 3, 403, user=3, role="admin")
    act("ai", 3, 403, project=2, mode="Ask")
    act("create", 3, 403, project=2, owner=1, title="x", due=now())
    act("edit", 3, 403, id=1002, version=1, title="Bypass", owner=3, due=now())
    act("status", 3, 403, id=1001, version=1, status="Done")


def test_parent():
    p = create()
    c = create(parent=p)
    act("status", 3, 409, id=p, version=1, status="Done")
    act("detach", 3, 403, id=c, version=1)
    act("detach", id=c, version=1)
    with Session() as s:
        assert s.get(Task, p).status == "To do" and s.get(Task, c).owner == 3
    act("status", 3, id=p, version=1, status="Done")
    act("status", 3, 409, id=p, version=1, status="To do")


def test_overdue():
    t = create(due=now() - 4 * 86400)
    tick()
    tick()
    with Session() as s:
        assert sorted(
            (e.action, e.recipient)
            for e in s.query(Event).filter_by(task=t, state="Accepted")
        ) == [("Escalation", 2), ("Overdue", 3)]
    act("manual", id=t, version=1)
    act("manual", 1, 429, id=t, version=1)
    act("status", 3, id=t, version=1, status="Done")
    with Session() as s:
        assert s.get(Task, t).wake is None


def test_member():
    t = create(owner=4)
    act("request", 2, user=4)
    act("approve", 2, 403, user=4, action="accept")
    assert client.get("/api/state", headers=headers(4)).json()["tasks"]
    act("approve", user=4, action="accept")
    act("ai", 4, 403, mode="Ask")
    with Session() as s:
        assert s.get(Task, t).owner == 2


def test_takeover():
    pid = act("project", 2, title="Private")["id"]
    t = act("create", 2, project=pid, owner=2, title="Private task", due=now() + 1000)[
        "id"
    ]
    act("ai", 1, 403, project=pid, mode="Ask")
    act("handover", 1, project=pid, user=1)
    act("ai", 2, 403, project=pid, mode="Ask")
    with Session() as s:
        assert s.get(Task, t).owner == 1


def test_pre_due_and_retry(monkeypatch):
    import delivery
    from fastapi import HTTPException

    t = create(due=now() + 1200)
    with monkeypatch.context() as patch:
        real = delivery.send

        def failed(s, item, *args):
            if item.id == t:
                raise HTTPException(503)
            return real(s, item, *args)

        patch.setattr(delivery, "send", failed)
        tick()
    with Session.begin() as s:
        item = s.get(Task, t)
        assert not item.warned and now() < item.wake < item.due
        item.wake = now()
    tick()
    tick()
    with Session() as s:
        assert s.query(Event).filter_by(task=t, action="Due soon").count() == 1


def test_no_secret_echo():
    bad = client.post(
        "/api/do/settings", headers=headers(1), json={"key": "private-value" * 500}
    )
    assert bad.status_code == 422 and "private-value" not in bad.text


def test_resend_transport(monkeypatch):
    import httpx, pytest
    from fastapi import HTTPException

    statuses = iter([200, 401, 403, 429, 500])

    def respond(url, **kwargs):
        assert url == "https://api.resend.com/emails"
        assert kwargs["headers"]["Idempotency-Key"] == "local-unique"
        assert kwargs["json"]["from"] == "reminders@krya-mail.vkvikram.com"
        assert kwargs["json"]["to"] == ["person@example.invalid"]
        assert kwargs["follow_redirects"] is False
        return httpx.Response(
            next(statuses),
            request=httpx.Request("POST", url),
            json={"id": "accepted", "detail": "sensitive response"},
        )

    monkeypatch.setattr(delivery.httpx, "post", respond)

    def send():
        delivery.resend_email(
            "private-key",
            "person@example.invalid",
            "Subject",
            "Text",
            "local-unique",
        )

    send()
    for _ in range(4):
        with pytest.raises(HTTPException) as exc:
            send()
        assert exc.value.status_code == 503
        assert (
            "private-key" not in exc.value.detail
            and "sensitive response" not in exc.value.detail
        )


def test_collaboration_boundaries():
    import base64

    parent = create()
    act("create", 3, 403, parent=parent, owner=3, title="Not permitted", due=now() + 60)
    sub = create(parent=parent)
    act("detach", 3, 403, id=sub, version=1)
    act("archive", id=parent, version=1, code=409)
    act(
        "comment",
        3,
        id=parent,
        version=1,
        body="Check",
        user=2,
        file=base64.b64encode(b"x" * 50000).decode(),
        filename="check.txt",
    )
    note = client.get(f"/api/notes/{parent}", headers=headers(3)).json()[0]
    assert note["author"] == 3 and "payload" not in note
    path = "/api/files/" + str(note["id"])
    assert client.get(path, headers=headers(2)).content == b"x" * 50000
    assert client.get(path, headers=headers(5)).status_code == 403
    act("comment", 3, 422, id=sub, version=1, file="YmFk", filename="../unsafe.html")
    act("comment", 3, 403, id=sub, version=1, reply=note["id"], body="cross-task reply")
    act("comment", 3, 403, id=sub, version=1, user=5, body="private")


def test_bulk_rollback_recurrence_and_dependencies():
    first = create(recur=7)
    second = create(blocked=first)
    act("status", 3, 409, id=second, version=1, status="Done")
    act(
        "edit",
        id=first,
        version=1,
        blocked=second,
        due=now() + 60,
        owner=3,
        title="A",
        code=409,
    )
    pair = [dict(id=first, version=1), dict(id=second, version=2)]
    act("bulk", action="priority", priority="High", items=pair, code=409)
    with Session() as s:
        assert s.get(Task, first).priority == "Medium"
    pair[1]["version"] = 1
    act("bulk", 3, 403, action="assign", owner=2, items=pair)
    act("bulk", action="priority", priority="High", items=pair)
    with Session() as s:
        before = s.query(Task).count()
    act("status", 3, id=first, version=2, status="Done")
    with Session() as s:
        assert s.query(Task).count() == before + 1
    act("status", 3, id=second, version=2, status="Done")
    act("status", 3, 409, id=first, version=3, status="To do")
    act("archive", id=second, version=3)
    with Session() as s:
        assert s.get(Task, second).wake is None
    act("restore", id=second, version=4)
    act("trash", id=second, version=5)
    act("restore", id=second, version=6)


def test_manager_exit_and_project_restore():
    with Session.begin() as s:
        s.add(User(id=12, role="manager", uid="new", name="new"))
    pid = act("project", 12, title="New")["id"]
    act("project-edit", 12, project=pid, title="New", workflow="Review")
    act("plan", 12, project=pid, owner=12, due=now() + 600, titles=["a", "b"])
    with Session() as s:
        a, b = s.query(Task).filter_by(project=pid).order_by(Task.id)
    act("order", 12, project=pid, id=b.id, version=1, user=a.id)
    act("status", 12, project=pid, id=a.id, version=1, status="Review")
    act("project-edit", 12, project=pid, title="New", code=409)
    act("project-edit", 12, project=pid, title="New", workflow="Review", archived=True)
    act("create", 12, 409, project=pid, owner=12, title="x", due=now())
    act("project-edit", 12, project=pid, title="New", workflow="Review")
    act("role", user=12, role="suspended", code=409)
    act("role", user=12, role="suspended", action="takeover")
    with Session() as s:
        assert s.get(Project, pid).manager == 1
        assert all(t.owner == 1 for t in s.query(Task).filter_by(project=pid))
        assert not s.get(Member, (pid, 12)).active
        assert s.get(Member, (pid, 1)).active


def test_cursor_membership():
    with Session.begin() as s:
        s.add(User(id=13, role="manager", uid="cursor", name="cursor"))
        s.add(Project(id=99, manager=13, name="Pages"))
        s.add(Member(project=99, user=13, active=True))
        for i in range(160):
            s.add(Task(title=str(i), project=99, creator=13, owner=13, due=now() + 500))
    first = client.get("/api/state", headers=headers(13)).json()
    assert len(first["tasks"]) == 150
    path = "/api/tasks?after=" + str(first["more"])
    rest = client.get(path, headers=headers(13)).json()
    assert len(rest["tasks"]) == 10 and rest["more"] is None
    assert client.get(path, headers=headers(3)).json()["tasks"] == []


def test_hook_signature_and_replay(monkeypatch):
    import secrets, datetime, base64, json
    from standardwebhooks.webhooks import Webhook

    key = "whsec_" + base64.b64encode(secrets.token_bytes(32)).decode()
    monkeypatch.setenv("RESEND_WEBHOOK_SECRET", key)
    msg_id = secrets.token_hex(12)
    with Session.begin() as s:
        s.add(
            Event(
                provider_id=msg_id,
                action="Overdue",
                state="Accepted",
                project=1,
                task=1001,
                recipient=3,
            )
        )
    stamp = datetime.datetime.now(datetime.UTC)
    body = json.dumps({"type": "email.bounced", "data": {"email_id": msg_id}})
    signature = Webhook(key).sign("delivery", stamp, body)
    head = {
        "svix-id": "delivery",
        "svix-timestamp": str(int(stamp.timestamp())),
        "svix-signature": signature,
    }
    path = "/api/webhooks/resend"
    assert client.post(path, headers=head, content=body + " ").status_code == 401
    for _ in range(2):
        assert client.post(path, headers=head, content=body).status_code == 200
    with Session() as s:
        assert s.query(Event).filter_by(task=1001, state="Bounced").count() == 1
    assert client.get("/api/operations", headers=headers(3)).status_code == 403
    assert client.get("/api/operations", headers=headers(1)).json()["mailFailures"] >= 1


def test_scoped_contract_and_versioned_patch():
    with Session.begin() as s:
        s.add(User(id=14, role="manager", uid="lanes", name="Manager"))
        s.add(Project(id=98, name="Restricted", manager=14))
        s.add(Member(project=98, user=14, active=True))
        for i in range(42):
            s.add(
                Task(
                    title=str(i),
                    project=98,
                    creator=14,
                    owner=14,
                    body="Private",
                    due=now() + 400000,
                )
            )
    h = {**headers(14), "X-Karya-View": "board:98"}
    result = client.get("/api/state", headers=h)
    assert "server-timing" in result.headers
    lane = result.json()["board"]["To do"]
    assert lane["total"] == 42 and len(lane["tasks"]) == 32
    path = "/api/boards/98/lane"
    params = {"status": "To do", "after": lane["next"]}
    page = client.get(path, params=params, headers=h).json()
    assert len(page["tasks"]) == 10 and page["next"] is None
    assert client.get(path, params=params, headers=headers(3)).status_code == 403
    assert (
        client.get(path, params={**params, "after": "bad"}, headers=h).status_code
        == 422
    )
    compact = client.get("/api/state", headers={**h, "X-Karya-View": "index:98"}).json()
    assert all(t.get("body") is None for t in compact["tasks"])
    tid = lane["tasks"][0]["id"]
    url = f"/api/tasks/{tid}"
    assert client.get(url, headers=headers(3)).status_code == 404
    assert client.get(url, headers=h).json()["body"] == "Private"
    data = {"project": 98, "version": 1, "status": "In progress"}
    assert client.patch(url, json=data, headers=h).status_code == 422
    h["Idempotency-Key"] = "once-per-actor"
    first = client.patch(url, json=data, headers=h).json()
    assert first["changed"][0]["version"] == 2 and first["revision"] > first["base"]
    assert client.patch(url, json=data, headers=h).json()["replayed"]
    assert (
        client.patch(url, json={**data, "status": "Done"}, headers=h).status_code == 409
    )
    assert (
        client.patch(
            url, json=data, headers={**h, "Idempotency-Key": "second-action"}
        ).status_code
        == 409
    )
    with Session.begin() as s:
        s.get(Member, (98, 14)).active = False
    assert client.patch(url, json=data, headers=h).status_code == 403


def test_mail_outbox_retries_and_suppresses_stale_jobs(monkeypatch):
    from models import MailJob

    with Session.begin() as s:
        s.add(User(id=15, role="manager", uid="worker", name="Worker"))
        s.add(Project(id=97, name="Mail", manager=15))
        s.add(Member(project=97, user=15, active=True))
        t = Task(project=97, creator=15, owner=15, title="Report", due=now() + 9000)
        s.add(t)
        s.flush()
        tid = t.id
        delivery.send(s, t, 15, "Manual reminder", "mail-lease", "Message")
    attempts = []

    def transport(*args):
        attempts.append(args[-1])
        if len(attempts) == 1:
            raise TimeoutError()
        return "receipt"

    monkeypatch.setattr(delivery, "smtp_transport", transport)
    delivery.dispatch()
    with Session.begin() as s:
        job = s.get(MailJob, "mail-lease")
        assert job.available > now() and job.attempts == 1
        job.available = now()
    delivery.dispatch()
    with Session.begin() as s:
        job = s.get(MailJob, "mail-lease")
        assert job.available is None and not job.body
        assert s.query(Event).filter_by(token=job.token).count() == 1
        delivery.send(s, s.get(Task, tid), 15, "Manual reminder", "stale-mail")
        s.get(Member, (97, 15)).active = False
    delivery.dispatch()
    assert attempts == ["mail-lease", "mail-lease"]
