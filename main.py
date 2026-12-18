import os, secrets, hashlib
import collaboration as work
from models import Note
from fastapi.responses import Response
from sqlalchemy import func
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi import FastAPI, HTTPException, Request, Depends, Header
import commands, contracts

from pydantic import BaseModel, Field, ConfigDict
from models import WebSession, User, Project, Member, Task, Event, Config, Session, now
from delivery import enqueue, tick, manual
from ai import local_provider_key, configure, generate
from sqlalchemy import or_

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
from telemetry import instrument
from models import engine

instrument(app, engine)
import firebase_admin
from firebase_admin import auth

firebase_admin.initialize_app()


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse({"detail": "Invalid request fields"}, status_code=422)


def check(ok, msg="Access denied", code=403):
    if not ok:
        raise HTTPException(code, msg)


def db():
    with Session() as s:
        yield s


@app.middleware("http")
async def headers(request, call_next):
    if request.method in ("POST", "PATCH") and request.url.path.startswith("/api/"):
        length = request.headers.get("content-length", "")
        if not length.isdigit() or int(length) > (
            1450000 if request.url.path == "/api/do/comment" else 32768
        ):
            return JSONResponse({"detail": "Invalid request size"}, status_code=413)
    r = await call_next(request)
    if getattr(request.state, "refresh_cookie", False):
        set_session(r, request.cookies[COOKIE])
    r.headers.update(
        {
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
        }
    )
    return r


# Firebase Hosting forwards only this cookie to Cloud Run.
COOKIE = "__session"
LIFETIME = max(1, min(30, int(os.getenv("KARYA_SESSION_DAYS", "7")))) * 86400
RENEW_INTERVAL = 3600


def cookie_digest(request):
    return hashlib.sha256(request.cookies.get(COOKIE, "").encode()).hexdigest()


def set_session(response, token):
    response.set_cookie(
        COOKIE,
        token,
        max_age=LIFETIME,
        httponly=True,
        secure=True,
        samesite="strict",
        path="/api",
    )


def check_api(request):
    check(request.headers.get("x-karya") == "1")
    check(request.headers.get("sec-fetch-site") in (None, "same-origin", "none"))


def issue_session(request, s, u, authenticated, local):
    stamp = now()
    check(u.role != "suspended" and authenticated >= u.revoked, "Access revoked", 403)
    old = cookie_digest(request)
    if request.headers.get("x-karya-reauth") == "1":
        previous = s.get(WebSession, old)
        check(
            previous
            and previous.expires > stamp
            and previous.local == local
            and previous.user_id == u.id
            and previous.authenticated >= u.revoked,
            "Use the same account to confirm this action.",
            403,
        )
    s.query(WebSession).filter(
        or_(WebSession.digest == old, WebSession.expires <= stamp)
    ).delete(synchronize_session=False)
    token = secrets.token_urlsafe(40)
    s.add(
        WebSession(
            digest=hashlib.sha256(token.encode()).hexdigest(),
            user_id=u.id,
            authenticated=authenticated,
            expires=stamp + LIFETIME,
            local=local,
        )
    )
    s.add(Event(actor=u.id, action="Session started"))
    s.commit()
    response = JSONResponse({"signedIn": True})
    set_session(response, token)
    return response


def session_user(request, s, local):
    check_api(request)
    ticket = s.get(WebSession, cookie_digest(request))
    stamp = now()
    check(
        ticket and ticket.local == local and ticket.expires > stamp,
        "Session expired",
        401,
    )
    u = s.get(User, ticket.user_id)
    check(
        u and u.role != "suspended" and ticket.authenticated >= u.revoked,
        "Session revoked",
        401,
    )
    if not local:
        try:
            account = auth.get_user(u.uid)
        except auth.UserNotFoundError:
            raise HTTPException(401, "Account removed") from None
        except Exception:
            raise HTTPException(503, "Could not check account status") from None
        check(
            not account.disabled
            and account.email_verified
            and account.email
            and account.email.lower() == u.email
            and ticket.authenticated * 1000
            >= (account.tokens_valid_after_timestamp or 0),
            "Sign in again",
            401,
        )
    u.fresh = stamp - ticket.authenticated <= 300
    if (
        request.url.path != "/api/version"
        and ticket.expires <= stamp + LIFETIME - RENEW_INTERVAL
    ):
        updated = (
            s.query(WebSession)
            .filter(
                WebSession.digest == ticket.digest, WebSession.expires == ticket.expires
            )
            .update({"expires": stamp + LIFETIME}, synchronize_session=False)
        )
        s.commit()
        if updated:
            request.state.refresh_cookie = True
    return u


def identity(request: Request, s=Depends(db)):
    return session_user(request, s, False)


@app.post("/api/session")
def exchange(request: Request, s=Depends(db)):
    check_api(request)
    check(identity not in app.dependency_overrides, "Unavailable locally", 404)
    try:
        claims = auth.verify_id_token(
            request.headers.get("authorization", "").removeprefix("Bearer "),
            check_revoked=True,
        )
    except Exception:
        raise HTTPException(401, "Sign in again")
    check(
        claims.get("email_verified")
        and claims.get("firebase", {}).get("sign_in_second_factor") == "totp",
        "Verify email and sign in with authenticator",
    )
    check(0 <= now() - claims["auth_time"] <= 300, "Sign in again", 401)
    uid = claims["uid"]

    u = s.query(User).filter_by(uid=uid).first()
    if not u:
        mail = claims["email"].lower()
        u = User(
            uid=uid,
            email=mail,
            name=claims.get("name") or mail.split("@")[0],
            role="admin" if uid == os.getenv("ADMIN_UID") else "pending",
        )
        s.add(u)
        s.flush()
    return issue_session(request, s, u, claims["auth_time"], False)


@app.post("/api/logout")
def logout(request: Request, s=Depends(db)):
    check_api(request)
    ticket = s.get(WebSession, cookie_digest(request))
    if ticket:
        s.add(Event(actor=ticket.user_id, action="Signed out"))
        s.delete(ticket)
    s.commit()
    response = JSONResponse({"ok": True})
    response.delete_cookie(
        COOKIE, path="/api", secure=True, httponly=True, samesite="strict"
    )
    return response


@app.post("/api/renew")
def renew(u=Depends(identity)):
    return {"ok": True}


@app.get("/api/config")
def config():
    return dict(
        workstation=identity in app.dependency_overrides,
        apiKey=os.getenv("WEB_KEY"),
        authDomain=os.getenv("AUTH_DOMAIN"),
        projectId=os.getenv("GOOGLE_CLOUD_PROJECT"),
    )


@app.post("/api/webhooks/resend")
async def receipt(request: Request):
    from standardwebhooks.webhooks import Webhook
    from fastapi.concurrency import run_in_threadpool
    from delivery import record_receipt

    key = os.getenv("RESEND_WEBHOOK_SECRET")
    check(key, "Unavailable", 404)
    raw = await request.body()
    try:
        signed = {
            "webhook-" + item: request.headers["svix-" + item]
            for item in ("id", "timestamp", "signature")
        }
        payload = Webhook(key).verify(raw, signed)
    except Exception:
        raise HTTPException(401, "Invalid webhook") from None
    return await run_in_threadpool(record_receipt, payload)


@app.get("/api/operations")
def operations(s=Depends(db), u=Depends(identity)):
    check(u.role == "admin")
    cutoff = now() - 86400
    return {
        "mailFailures": s.query(Event)
        .filter(Event.at > cutoff, Event.state.in_(["Bounced", "Failed", "Complaint"]))
        .count(),
        "locks": s.query(Event)
        .filter(Event.at > cutoff, Event.action == "Sign-in temporarily locked")
        .count(),
        "delayed": s.query(Task).filter(Task.wake < now() - 300).count(),
        "sessions": s.query(WebSession).filter(WebSession.expires > now()).count(),
        "receipts": bool(os.getenv("RESEND_WEBHOOK_SECRET")),
    }


@app.post("/internal/tick")
def run(request: Request):
    from google.oauth2.id_token import verify_oauth2_token
    from google.auth.transport.requests import Request as GoogleRequest

    try:
        c = verify_oauth2_token(
            request.headers["authorization"].removeprefix("Bearer "),
            GoogleRequest(),
            os.environ["SERVICE_URL"],
        )
    except Exception:
        raise HTTPException(403)
    check(c.get("email_verified") and c.get("email") == os.environ["WORKER"])
    tick()
    return {"ok": True}


def fields(x, names):
    return {k: getattr(x, k) for k in names.split()}


def public(u):
    return dict(**fields(u, "id name role"), capacity=u.prefs.get("capacity", 5))


@app.get("/api/sessions")
def sessions(request: Request, s=Depends(db), u=Depends(identity)):
    return [
        {
            "current": x.digest == cookie_digest(request),
            "authenticated": x.authenticated,
            "expires": x.expires,
            "id": hashlib.sha256(x.digest.encode()).hexdigest(),
        }
        for x in s.query(WebSession).filter(
            WebSession.user_id == u.id, WebSession.expires > now()
        )
    ]


@app.post("/api/sessions/revoke/{target}")
def revoke(target: str, request: Request, s=Depends(db), u=Depends(identity)):
    check(u.fresh, "Sign in again", 428)
    for item in s.query(WebSession).filter_by(user_id=u.id).with_for_update():
        if item.digest != cookie_digest(request) and (
            target == "others"
            or hashlib.sha256(item.digest.encode()).hexdigest() == target
        ):
            s.delete(item)
    s.add(Event(actor=u.id, action="Remote sign-out"))
    s.commit()
    return {"ok": True}


@app.get("/api/notes/{tid}")
def discussion(tid: int, s=Depends(db), u=Depends(identity)):
    return work.notes(s, u, tid)


@app.get("/api/files/{nid}")
def download(nid: int, s=Depends(db), u=Depends(identity)):
    from urllib.parse import quote

    n = s.get(Note, nid)
    check(n and n.payload)
    work.accessible(s, s.get(Task, n.task).project, u.id)
    return Response(
        n.payload,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(n.filename),
            "Content-Security-Policy": "sandbox",
        },
    )


def revision(s, u):
    ids = s.query(Member.project).filter_by(user=u.id, active=True)
    visible = or_(Event.project.in_(ids), Event.recipient == u.id, Event.actor == u.id)
    if u.role == "admin":
        visible = or_(visible, Event.project.is_(None), Event.action == "request")
    return s.query(func.max(Event.id)).filter(visible).scalar() or 0


@app.get("/api/version")
def latest(s=Depends(db), u=Depends(identity)):
    return {"revision": revision(s, u)}


TASK_FIELDS = "id title body parent project owner creator priority status due version wake manual details archived rank"


def task_page(s, ids, after):
    rows = (
        s.query(Task)
        .filter(Task.project.in_(ids), Task.id > after)
        .order_by(Task.id)
        .limit(151)
        .all()
    )
    return {
        "tasks": [fields(t, TASK_FIELDS) for t in rows[:150]],
        "more": rows[149].id if len(rows) > 150 else None,
    }


@app.get("/api/tasks/{tid}", response_model=contracts.TaskView)
def one_task(tid: int, s=Depends(db), u=Depends(identity)):
    t = (
        s.query(Task)
        .join(Member, Member.project == Task.project)
        .filter(Task.id == tid, Member.user == u.id, Member.active.is_(True))
        .first()
    )
    check(t and u.role != "pending", "Task unavailable", 404)
    return commands.task_data(t)


@app.get("/api/boards/{pid}/lane", response_model=contracts.Lane)
def lane_page(pid: int, status: str, after: str, s=Depends(db), u=Depends(identity)):
    p = work.accessible(s, pid, u.id)
    check(status in work.stages(p))
    n = s.query(Task.id).filter_by(project=pid, status=status, archived="").count()
    return commands.lane(s, pid, status, n, after)


@app.get("/api/tasks", response_model=contracts.Page, response_model_exclude_unset=True)
def more_tasks(
    after: int,
    compact: bool = False,
    project: int = 0,
    s=Depends(db),
    u=Depends(identity),
):
    check(u.role != "pending" and after > 0)
    ids = s.query(Member.project).filter_by(user=u.id, active=True)
    if project:
        ids = ids.filter(Member.project == project)
    return (commands.compact_page if compact else task_page)(s, ids, after)


@app.get(
    "/api/state",
    response_model=contracts.Workspace | contracts.Pending,
    response_model_exclude_unset=True,
)
def state(
    x_karya_view: str = Header(default="full"), s=Depends(db), u=Depends(identity)
):
    if u.role == "pending":
        return {"me": public(u)}
    baseline = revision(s, u)
    admin = u.role == "admin"
    ids = [m.project for m in s.query(Member).filter_by(user=u.id, active=True)]
    ps = s.query(Project).filter(Project.id.in_(ids)).order_by(Project.id).all()
    managed = [p.id for p in ps if p.manager == u.id]
    members = (
        s.query(Member)
        .filter(or_(Member.project.in_(ids), Member.pending != "" if admin else False))
        .all()
    )
    visible = {m.user for m in members if m.active}
    users = (
        s.query(User)
        .filter(
            True
            if admin
            else or_(
                User.id.in_(visible | {u.id}),
                User.role.in_(["member", "manager", "admin"]) if managed else False,
            )
        )
        .all()
    )
    event_scope = Event.project.in_(ids)
    if admin:
        # Reviewing membership does not grant access to project work.
        event_scope = or_(
            event_scope,
            Event.project.is_(None),
            (Event.actor == u.id) & Event.action.in_(("approve accept", "approve reject")),
        )
    ev = (
        s.query(Event)
        .filter(event_scope)
        .order_by(Event.id.desc())
        .limit(200)
    )
    c = s.get(Config, 1)
    mode, _, key = x_karya_view.partition(":")
    scoped = next((p for p in ps if str(p.id) == key), None)
    if mode == "board" and scoped and not scoped.details.get("archived"):
        data = {
            "board": commands.board(s, scoped),
            "tasks": [],
            "children": commands.child_totals(s, scoped.id),
        }
    elif mode in ("index", "board"):
        data = commands.compact_page(
            s, [scoped.id] if scoped else ([] if key else ids), 0
        )
    else:
        data = task_page(s, ids, 0)
    return dict(
        me=public(u),
        preferences=u.prefs,
        revision=baseline,
        oversight=[fields(x, "id manager") for x in s.query(Project)] if admin else [],
        projects=[fields(p, "id name manager details") for p in ps],
        users=[dict(**public(v), email=v.email) if admin else public(v) for v in users],
        members=[
            fields(m, "project user active pending")
            for m in members
            if admin or m.project in managed or m.active
        ],
        **data,
        events=[
            fields(e, "id at actor project task recipient action state") for e in ev
        ],
        settings=dict(
            **fields(c, "before repeat escalate cooldown provider model limit used"),
            connected=bool(c.secret or local_provider_key(c.provider)),
        )
        if admin
        else None,
    )


class Item(BaseModel, extra="forbid"):
    id: int
    version: int


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=4000)
    items: list[Item] = Field(default_factory=list, max_length=100)
    titles: list[str] = Field(default_factory=list, max_length=30)
    workflow: str = ""
    milestones: str = ""
    archived: bool = False
    template: bool = False
    labels: str = Field("", max_length=250)
    custom: str = Field("", max_length=500)
    start: int = Field(0, ge=0, le=2147483647)
    blocked: int = 0
    recur: int = 0
    reply: int = 0
    filename: str = Field("", max_length=128)
    file: str = Field("", max_length=1400000)
    project: int = 0
    id: int = 0
    user: int = 0
    parent: int | None = None
    owner: int = 0
    title: str = Field("", max_length=180)
    body: str = ""
    priority: str = "Medium"
    status: str = "To do"
    due: int = Field(0, ge=0, le=2147483647)
    version: int = 0
    role: str = ""
    action: str = ""
    mode: str = ""
    provider: str = ""
    model: str = ""
    key: str = ""
    limit: int = Field(100, ge=0, le=100000)
    before: int = Field(1440, ge=1, le=40000)
    repeat: int = Field(1440, ge=1, le=40000)
    cooldown: int = Field(60, ge=1, le=40000)
    escalate: int = Field(4320, ge=1, le=40000)


def transfer(s, p, old, new):
    for t in (
        s.query(Task)
        .filter(Task.project == p.id, Task.owner == old, Task.status != "Done")
        .with_for_update()
    ):
        t.owner = new
        t.version += 1
        t.wake = None if t.archived or p.details.get("archived") else now()
        t.warned = False
        t.last = 0
        t.manual = 0
        t.escalated = False


def change(op, d, s, u, key):
    check(u.role != "pending")
    admin = u.role == "admin"
    if op in ("role", "approve", "settings", "handover", "test-provider") or (
        op == "ai" and d.mode == "Test"
    ):
        check(admin)
        check(u.fresh, "Confirm your identity to continue.", 428)
    previous = commands.begin_command(s, u, key, op, d, revision)
    if previous:
        return previous
    pid = d.project or None
    tid = None
    wake = False

    def active(i):
        m = s.get(Member, (pid, i))
        return m and m.active and s.get(User, i).role in ("member", "manager", "admin")

    def target():
        v = s.get(User, d.user)
        check(v)
        return v

    if op == "test-provider":
        check(admin and u.fresh)
        return {
            "answer": generate(
                s,
                s.get(Config, 1, with_for_update=True),
                u,
                None,
                "Test",
                "Reply with OK",
            )
        }
    if op == "profile":
        check(
            0 < len(d.title.strip()) <= 80 and d.action in ("all", "mentions", "none"),
            "Check name and notifications",
            422,
        )
        u.name = d.title.strip()
        u.prefs = {**u.prefs, "notify": d.action, "capacity": max(1, min(d.limit, 100))}
        pid = None
    elif op == "read":
        u.prefs = {**u.prefs, "read": min(d.id, revision(s, u))}
        return commands.finish(s, {"ok": True})
    elif op == "role":
        v = target()
        if (
            d.role == "suspended"
            and d.action == "takeover"
            and v.role == "manager"
            and v.id != u.id
        ):
            for managed in (
                s.query(Project)
                .filter_by(manager=v.id)
                .order_by(Project.id)
                .with_for_update()
            ):
                replacement = s.get(Member, (managed.id, u.id))
                if not replacement:
                    replacement = Member(project=managed.id, user=u.id)
                    s.add(replacement)
                replacement.active = True
                replacement.pending = ""
                managed.manager = u.id
                transfer(s, managed, v.id, u.id)
                s.add(
                    Event(
                        project=managed.id,
                        actor=u.id,
                        recipient=v.id,
                        action="Manager departure · admin takeover",
                    )
                )
            s.flush()
        check(
            v.id != u.id
            and v.role != "admin"
            and d.role in ("member", "manager", "suspended")
        )
        if d.role != "manager":
            check(
                not s.query(Project).filter_by(manager=v.id).first(),
                "Transfer managed projects first",
                409,
            )
        if d.role == "suspended":
            v.revoked = now() + 1
            s.query(WebSession).filter_by(user_id=v.id).delete()
            for m in s.query(Member).filter_by(user=v.id):
                p = s.get(Project, m.project, with_for_update=True)
                transfer(s, p, v.id, p.manager)
                m.active = False
                m.pending = ""
            wake = True
        v.role = d.role
    elif op == "settings":
        c = s.get(Config, 1, with_for_update=True)
        try:
            configure(c, d)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "Could not store key")

        for k in ("before", "repeat", "escalate", "cooldown"):
            setattr(c, k, getattr(d, k))
        s.query(Task).filter(Task.status != "Done", Task.archived == "").update(
            {"wake": now()}
        )
        wake = True
    elif op == "project":
        check(u.role == "manager" and d.title.strip())
        p = Project(name=d.title.strip(), manager=u.id)
        s.add(p)
        s.flush()
        pid = p.id
        s.add(Member(user=u.id, project=pid, active=True))
    else:
        p = s.get(Project, pid, with_for_update=True) if pid else None
        check(p)
        manager = p.manager == u.id
        if op == "project-edit":
            check(manager and active(u.id))
            work.edit_project(s, p, d)
            wake = True
        elif op in ("request", "approve", "handover"):
            v = target()
            m = s.get(Member, (pid, v.id))
            if op == "handover":
                check(v.id != p.manager)
                if v.id == u.id and p.manager != u.id:
                    if not m:
                        m = Member(project=pid, user=u.id)
                        s.add(m)
                    m.active = True
                    m.pending = ""
                else:
                    check(
                        manager
                        and v.role == "manager"
                        and active(v.id)
                        and not m.pending
                    )

                old = p.manager
                p.manager = v.id
                transfer(s, p, old, v.id)
                old_member = s.get(Member, (pid, old))
                old_member.active = False
                old_member.pending = ""
                wake = True
            elif op == "request":
                check(manager and v.role in ("manager", "member") and v.id != u.id)
                if not m:
                    m = Member(project=pid, user=v.id, active=False)
                    s.add(m)
                check(not m.pending)
                m.pending = "remove" if m.active else "add"
            else:
                check(
                    m
                    and m.pending
                    and d.action in ("accept", "reject")
                    and v.id != u.id
                )
                if d.action == "accept":
                    if m.pending == "remove":
                        check(v.id != p.manager)
                        transfer(s, p, v.id, p.manager)
                        wake = True
                    else:
                        check(v.role not in ("pending", "suspended"))
                    m.active = m.pending == "add"
                m.pending = ""
        else:
            check(active(u.id))
            check(not p.details.get("archived"), "Restore this project first", 409)
            if op == "bulk":
                work.bulk(s, u, p, d)
                result = commands.finish(s, {"ok": True})
                enqueue(now())
                return result
            if op == "plan":
                check(
                    active(d.owner)
                    and d.due
                    and d.titles
                    and all(0 < len(x.strip()) <= 180 for x in d.titles),
                    "Check titles, assignee and deadline",
                    422,
                )
                if d.parent:
                    parent = s.get(Task, d.parent)
                    check(
                        parent
                        and parent.project == pid
                        and (manager or parent.creator == u.id)
                        and parent.status != "Done"
                        and not parent.archived
                        and not parent.parent
                    )
                for title in d.titles:
                    item = Task(
                        project=pid,
                        parent=d.parent or None,
                        creator=u.id,
                        owner=d.owner,
                        title=title.strip(),
                        due=d.due,
                        wake=now(),
                    )
                    s.add(item)
                    s.flush()
                    s.add(
                        Event(
                            actor=u.id,
                            project=pid,
                            recipient=d.owner,
                            task=item.id,
                            action="Plan created",
                        )
                    )
                result = commands.finish(s, {"count": len(d.titles)})
                enqueue(now())
                return result
            if op == "ai":
                check(d.mode != "Test" or admin)
                return {
                    "answer": generate(
                        s,
                        s.get(Config, 1, with_for_update=True),
                        u,
                        pid,
                        d.mode,
                        d.body,
                        d.id,
                    )
                }

            def task(i):
                t = s.get(Task, i, with_for_update=True)
                check(t and t.project == pid)
                return t

            if op == "create":
                if d.parent:
                    parent = task(d.parent)
                    check((manager or parent.creator == u.id) and not parent.archived)
                    check(
                        not parent.parent and parent.status != "Done",
                        "Parent must be open",
                        409,
                    )
                t = Task(project=pid, creator=u.id, parent=d.parent)
                s.add(t)
                s.flush()
            else:
                t = task(d.id)
                check(t.version == d.version, "Task changed. Refresh first.", 409)
                edit = manager or t.creator == u.id
                if op == "comment":
                    return commands.finish(s, work.comment(s, u, t, d))
                check(
                    not t.archived or op in ("trash", "restore"),
                    "Restore this task first",
                    409,
                )
                if op in ("archive", "trash", "restore"):
                    check(edit)
                    work.lifecycle(s, t, op)
                    wake = True
                elif op == "duplicate":
                    check(active(u.id))
                    t = work.clone(t, u.id, d.due or now() + 86400)
                    t.owner = u.id
                    s.add(t)
                    wake = True
                elif op == "order":
                    check(edit or t.owner == u.id)
                    anchor = task(d.user)
                    check(
                        anchor.status == t.status
                        and not anchor.archived
                        and anchor.id != t.id
                    )
                    group = (
                        s.query(Task)
                        .filter_by(project=pid, status=t.status, archived="")
                        .order_by(Task.rank, Task.id)
                        .all()
                    )
                    group.remove(t)
                    group.insert(
                        group.index(anchor) + (1 if d.action == "after" else 0), t
                    )
                    for rank, row in enumerate(group):
                        row.rank = rank
                    t.version += 1
                elif op == "detach":
                    check(t.parent and (manager or task(t.parent).creator == u.id))
                    t.parent = None
                    t.version += 1
                elif op == "manual":
                    check(edit)
                    manual(s, t, d.body)
                    wake = True
                elif op == "status":
                    work.change_status(s, t, d.status, u, manager, work.stages(p))
                    wake = True
                elif op == "edit":
                    check(edit)
                else:
                    raise HTTPException(404)
            if op in ("create", "edit"):
                check(
                    active(d.owner)
                    and d.due
                    and d.title.strip()
                    and d.priority in ("High", "Medium", "Low"),
                    "Check title, member and deadline",
                    422,
                )
                check(
                    not d.start or d.start <= d.due, "Start must precede deadline", 422
                )
                t.details = work.extra(s, t, d)
                if t.owner != d.owner:
                    t.manual = 0
                    if u.id != d.owner:
                        s.add(
                            Event(
                                project=pid,
                                actor=u.id,
                                recipient=d.owner,
                                action="Assigned task",
                                task=t.id,
                            )
                        )
                if (t.owner, t.due) != (d.owner, d.due):
                    t.warned = False
                    t.last = 0
                    t.escalated = False
                    t.wake = now() if t.status != "Done" else None
                    wake = True
                for k in ("title", "owner", "body", "due", "priority"):
                    setattr(t, k, getattr(d, k))
                t.version = 1 if op == "create" else t.version + 1
            s.flush()
            tid = t.id
    s.add(
        Event(
            actor=u.id,
            project=pid if op not in ("role", "settings") else None,
            task=tid,
            recipient=d.user
            if op in ("request", "approve", "handover", "role")
            else None,
            action=" ".join(
                filter(
                    None,
                    [
                        op,
                        d.action if op == "approve" else "",
                        d.role if op == "role" else "",
                        t.status if op == "status" else "",
                    ],
                )
            ),
        )
    )
    result = commands.finish(s, {"id": tid or pid})
    if wake:
        enqueue(now())
    return result


def register_command(op):
    schema = contracts.command_model(Form, op)
    response = contracts.Answer if op in ("ai", "test-provider") else contracts.Ack

    def handle(
        d: schema,
        s=Depends(db),
        u=Depends(identity),
        idempotency_key: str | None = Header(
            None, min_length=12, max_length=64, pattern="^[a-zA-Z0-9_-]+$"
        ),
    ):
        return change(op, Form.model_validate(d.model_dump()), s, u, idempotency_key)

    app.add_api_route(
        "/api/do/" + op,
        handle,
        methods=["POST"],
        operation_id=op,
        response_model=response,
        response_model_exclude_unset=True,
    )


for operation in contracts.COMMANDS:
    register_command(operation)


@app.patch(
    "/api/tasks/{tid}", response_model=contracts.Ack, response_model_exclude_unset=True
)
def patch_task(
    tid: int,
    d: contracts.StatusPatch,
    s=Depends(db),
    u=Depends(identity),
    idempotency_key: str = Header(
        min_length=12, max_length=64, pattern="^[a-zA-Z0-9_-]+$"
    ),
):
    return change("status", Form(id=tid, **d.model_dump()), s, u, idempotency_key)
