"""Production API smoke checks only against disposable localhost Postgres."""

import os
from unittest.mock import patch
from sqlalchemy.engine import make_url

db = make_url(os.environ["DATABASE_URL"])
if db.host not in ("127.0.0.1", "localhost") or os.getenv("KARYA_DEMO"):
    raise RuntimeError("Disposable localhost DB required")
from main import app, auth
from models import Session, Config, now
from delivery import tick
from fastapi.testclient import TestClient

os.environ.update(
    ADMIN_UID="root",
    RESEND_KEY="test",
    APPROVED_AI_BASE="https://example.com/v1",
)
clients = {}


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
    from models import Project, Task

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

    with Session() as s:
        try:
            s.query(Event).filter(Event.id == -1).delete()
        except DBAPIError as exc:
            assert "append only" in str(exc)
            s.rollback()
        else:
            raise AssertionError("Event guard missing")
    print("PostgreSQL append-only guard and smoke passed. External services mocked.")
