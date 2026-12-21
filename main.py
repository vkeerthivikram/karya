import os, secrets, hashlib
import collaboration as work
from collaboration import require as check
from models import Note
from fastapi.responses import Response
from sqlalchemy import String, func
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
import visibility
from fastapi import FastAPI, HTTPException, Request, Depends, Header
from starlette.datastructures import Headers, MutableHeaders
import commands, contracts, reports

from pydantic import BaseModel, Field, ConfigDict, TypeAdapter
from models import WebSession, User, Project, Member, Task, Event, Config, Session, now
from delivery import enqueue, tick, manual, cancel_jobs
from ai import local_provider_key, configure, generate
from sqlalchemy import (
    and_,
    bindparam,
    case,
    literal,
    or_,
    select,
    true,
    union_all,
    update,
)
from types import SimpleNamespace

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.state.local_identity = None
from telemetry import instrument
from models import engine

instrument(app, engine)
import firebase_admin
from firebase_admin import auth

firebase_admin.initialize_app()


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse({"detail": "Invalid request fields"}, status_code=422)


async def db():
    # Session construction does not check out a connection. Keep teardown
    # in a worker with an independent limiter for pool exhaustion.
    from anyio import CancelScope, CapacityLimiter, to_thread

    s = Session()
    try:
        yield s
    finally:
        with CancelScope(shield=True):
            await to_thread.run_sync(s.close, limiter=CapacityLimiter(1))


def headers(asgi_app):
    # Intercept headers in place. Leave the request body, streaming responses
    # and long-poll disconnects on the original ASGI channels.
    async def handle(scope, receive, send):
        if scope["type"] != "http":
            return await asgi_app(scope, receive, send)
        path = scope["path"]
        if scope["method"] in ("POST", "PATCH") and path.startswith("/api/"):
            length = Headers(scope=scope).get("content-length", "")
            limit = 1450000 if path == "/api/do/comment" else 32768
            if not length.isdigit() or int(length) > limit:
                error = JSONResponse(
                    {"detail": "Invalid request size"}, status_code=413
                )
                return await error(scope, receive, send)

        async def respond(message):
            if message["type"] == "http.response.start":
                h = MutableHeaders(scope=message)
                if scope.get("state", {}).get("refresh_cookie"):
                    cookie = Response()
                    set_session(cookie, Request(scope).cookies[COOKIE])
                    h.append("set-cookie", cookie.headers["set-cookie"])
                h["Cache-Control"] = (
                    "public, max-age=31536000, immutable"
                    if path.startswith("/assets/") and message["status"] in (200, 304)
                    else "private, no-store"
                )
                h["X-Content-Type-Options"] = "nosniff"
                h["Referrer-Policy"] = "no-referrer"
                h["X-Frame-Options"] = "DENY"
            await send(message)

        await asgi_app(scope, receive, respond)

    return handle


app.add_middleware(headers)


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


_SESSION_USER = (
    select(WebSession, User)
    .join(User, User.id == WebSession.user_id)
    .where(WebSession.digest == bindparam("digest"))
)


# This is a plan selection hint only. Both activity queries recheck project
# membership in the workspace snapshot, even if it changed since sign-in.
_STATE_USER = _SESSION_USER.add_columns(
    select(Member.project)
    .where(Member.user == User.id, Member.active.is_(True))
    .offset(4)
    .exists()
)


# Use the same PostgreSQL snapshot for membership, privacy and task reads.
# Check every active membership, including archived projects and admins.
_STATE_WITH_POLICY = _STATE_USER.add_columns(
    select(Member.project)
    .join(Project, Project.id == Member.project)
    .where(
        Member.user == User.id,
        Member.active.is_(True),
        Project.details["independent"].as_boolean().is_(True),
    )
    .correlate(User)
    .exists()
)


def session_user(request, s, local):
    check_api(request)
    query = _SESSION_USER
    if request.url.path == "/api/state":
        query = _STATE_USER
        if s.bind.dialect.name == "postgresql" and not s.in_transaction():
            s.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            query = _STATE_WITH_POLICY
    elif request.url.path == "/api/version":
        query = _VERSION_USER
    session = s.execute(query, {"digest": cookie_digest(request)}).one_or_none()
    ticket, u = session[:2] if session else (None, None)
    stamp = now()
    check(
        ticket and ticket.local == local and ticket.expires > stamp,
        "Session expired",
        401,
    )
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
    if query is _STATE_USER or query is _STATE_WITH_POLICY:
        s.info["many_projects"] = session[2]
    elif query is _VERSION_USER:
        s.info["polled_revision"] = session[2] or 0
    u.fresh = stamp - ticket.authenticated <= 300
    if (
        request.url.path != "/api/version"
        and ticket.expires <= stamp + LIFETIME - RENEW_INTERVAL
    ):
        if query is _STATE_WITH_POLICY:
            # Renew under READ COMMITTED so parallel renewals can race safely.
            # After ending this snapshot reader() must use full filtering.
            s.commit()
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
    elif query is _STATE_WITH_POLICY and not session[3]:
        s.info["shared_snapshot"] = (s.get_transaction(), u.id)
    return u


def identity(request: Request, s=Depends(db)):
    if app.state.local_identity is not None:
        return app.state.local_identity(request, s)
    return session_user(request, s, False)


def is_workstation():
    return app.state.local_identity is not None or identity in app.dependency_overrides


@app.post("/api/session")
def exchange(request: Request, s=Depends(db)):
    check_api(request)
    check(not is_workstation(), "Unavailable locally", 404)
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


def web_config():
    return dict(
        workstation=is_workstation(),
        apiKey=os.getenv("WEB_KEY"),
        authDomain=os.getenv("AUTH_DOMAIN"),
        projectId=os.getenv("GOOGLE_CLOUD_PROJECT"),
    )


@app.get("/api/config")
async def config():
    return web_config()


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


def reader(s=Depends(db), u=Depends(identity)):
    if s.info.get("shared_snapshot") != (s.get_transaction(), u.id):
        visibility.scope_reads(s, u.id)
    return u


@app.get("/api/notes/{tid}", response_model=list[contracts.NoteView])
def discussion(tid: int, s=Depends(db), u=Depends(reader)):
    return work.notes(s, u, tid)


@app.get("/api/files/{nid}")
def download(nid: int, s=Depends(db), u=Depends(reader)):
    from urllib.parse import quote

    n = s.get(Note, nid)
    check(n and n.payload)
    task = s.get(Task, n.task)
    check(task, "File unavailable", 404)
    work.accessible(s, task.project, u.id)
    return Response(
        n.payload,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(n.filename),
            "Content-Security-Policy": "sandbox",
        },
    )


def _revision_query(admin, uid=None):
    poll_filters = ()
    if uid is None:
        uid = bindparam("uid")
    else:
        # Session polls run before reader() can scope the connection.
        # Ignore the same hidden events as the workspace, or the client
        # refreshes a snapshot that can never reach the advertised revision.
        visible_task = (
            select(Task.id)
            .join(Project, Project.id == Task.project)
            .where(
                Task.id == Event.task,
                or_(
                    Task.creator == uid,
                    Task.owner == uid,
                    Project.details["independent"].as_boolean().is_not(True),
                ),
            )
            .correlate_except(Task, Project)
            .exists()
        )
        poll_filters = (or_(Event.task.is_(None), visible_task),)

    # Each MAX can stop at the last matching index entry. A combined OR
    # can instead skip the entire history of every unrelated project.
    def latest(*filters):
        return (
            select(func.max(Event.id).label("last_id"))
            .where(*filters, *poll_filters)
            .correlate_except(Event)
        )

    project = latest(Event.project == Member.project).scalar_subquery()
    membership = (
        select(func.max(project).label("last_id"))
        .where(Member.user == uid, Member.active.is_(True))
        .correlate_except(Member)
    )
    sources = [membership, latest(Event.actor == uid), latest(Event.recipient == uid)]
    if admin is not False:
        sources.extend(
            [
                latest(admin, Event.project.is_(None)),
                latest(admin, Event.action == literal("request", literal_execute=True)),
            ]
        )
    if engine.dialect.name == "postgresql":
        # GREATEST ignores empty sources and returns NULL when all are empty.
        return select(func.greatest(*(q.scalar_subquery() for q in sources)))
    candidates = union_all(*sources).subquery()
    return select(func.max(candidates.c.last_id))


def _recent_events(projects, admin, revision):
    def recent(*conditions):
        return (
            select(*(getattr(Event, k) for k in contracts.Activity.__annotations__))
            .where(*conditions)
            .order_by(Event.id.desc())
            .limit(200)
        )

    if revision is None:
        rows = recent(Event.project == projects.c.id).lateral()
        visible = select(rows).select_from(projects.join(rows, true()))
    else:
        rows = _project_feed(projects, revision, recent)
        visible = select(rows)
    if admin:
        # Approvals can also be project activity. UNION removes duplicates.
        rows = visible.union(
            recent(Event.project.is_(None)),
            recent(
                Event.actor == bindparam("uid"),
                Event.action.in_(
                    [
                        literal(name, literal_execute=True)
                        for name in ("approve accept", "approve reject")
                    ]
                ),
            ),
        ).subquery()
        visible = select(rows)
    return visible.order_by(rows.c.id.desc()).limit(200)


def _project_feed(projects, revision, recent):
    # The revision is an upper bound for every project event visible here.
    # Look at a fixed range first. If it fills the feed we can skip the
    # per-project scans. Older rows use (project, id) to skip private history.
    floor = revision - 512
    nearby = recent(
        Event.id > floor, Event.id <= revision, Event.project.in_(select(projects.c.id))
    ).cte("recent_project_events")
    missing = select(func.count()).select_from(nearby).scalar_subquery() < 200
    # At most 200 projects can contribute to the rest of the feed.
    # If 200 have an event, we can also discard everything older than
    # the 200th newest project head. There are already 200 newer matches.
    last = (
        select(func.max(Event.id))
        .where(Event.project == projects.c.id, Event.id <= floor)
        .scalar_subquery()
    )
    active = (
        select(projects.c.id, last.label("last_id"))
        .where(missing)
        .order_by(last.desc().nulls_last())
        .limit(200)
        .cte("active_projects")
    )
    bound = (
        select(func.min(active.c.last_id))
        .having(func.count(active.c.last_id) == 200)
        .scalar_subquery()
    )
    prior = recent(
        Event.project == active.c.id,
        Event.id <= floor,
        Event.id >= func.coalesce(bound, 0),
    ).lateral()
    older = select(prior).select_from(active.join(prior, true()))
    return select(nearby).union_all(older).subquery()


# Read the revision with the session on short polls. Authorization,
# including hosted revocation checks, still completes before responding.
_SESSION_REVISION = (
    _revision_query(User.role == "admin", User.id).scalar_subquery().label("revision")
)
_VERSION_USER = _SESSION_USER.add_columns(_SESSION_REVISION)


# The workstation checks this on each long-poll wakeup. Read only the session
# fields needed for revocation and the revision visible to that exact user.
LOCAL_REVISION = (
    select(
        WebSession.local,
        WebSession.expires,
        WebSession.authenticated,
        User.role,
        User.revoked,
        _SESSION_REVISION,
    )
    .join_from(WebSession, User, User.id == WebSession.user_id)
    .where(WebSession.digest == bindparam("digest"))
)


def _workspace_queries(admin, *, postgres, many=False):
    uid = bindparam("uid")
    projects = (
        select(Project.id, Project.name, Project.manager, Project.details)
        .join(Member, Member.project == Project.id)
        .where(Member.user == uid, Member.active.is_(True))
        .cte("my_projects")
    )
    ids = select(projects.c.id)
    member_scope = Member.project.in_(ids)
    event_scope = Event.project.in_(ids)
    if admin:
        member_scope = or_(member_scope, Member.pending != "")
        # Reviewing membership does not grant access to project work.
        event_scope = or_(
            event_scope,
            Event.project.is_(None),
            (Event.actor == uid)
            & Event.action.in_(("approve accept", "approve reject")),
        )
    members = (
        select(Member.project, Member.user, Member.active, Member.pending)
        .where(member_scope)
        .cte("project_members")
    )
    capacity = func.coalesce(User.prefs["capacity"].as_integer(), 5).label("capacity")
    users = select(User.id, User.name, User.role, capacity)
    if admin:
        users = users.add_columns(User.email)
    else:
        visible = select(members.c.user).where(members.c.active.is_(True))
        manages = ids.where(projects.c.manager == uid).exists()
        users = users.where(
            (User.id == uid)
            | User.id.in_(visible)
            | (manages & User.role.in_(("member", "manager", "admin")))
        )
    revision = _REVISION[admin].scalar_subquery()
    if many:
        # If the newest event belongs to a visible project, we can skip
        # a separate index lookup for every project.
        head = (
            select(Event.id, Event.project)
            .order_by(Event.id.desc())
            .limit(1)
            .subquery()
        )
        latest = select(head.c.id).where(head.c.project.in_(ids)).scalar_subquery()
        revision = (
            select(func.coalesce(latest, revision))
            .cte("workspace_revision")
            .select()
            .scalar_subquery()
        )
    events = (
        _recent_events(projects, admin, revision if many else None)
        if postgres
        else (
            select(
                *(getattr(Event, name) for name in contracts.Activity.__annotations__)
            )
            .where(event_scope)
            .order_by(Event.id.desc())
            .limit(200)
        )
    )
    # Reuse the membership CTE. Being an administrator alone never grants
    # access to counts from a project outside this workspace.
    target = bindparam("workspace_target")
    live = projects.c.details["archived"].as_boolean().is_not(True)
    visible_project = ids.where(projects.c.id == target, live)
    # This is a single authorized project. An uncorrelated EXISTS lets the
    # planner check visibility once, even before it has task statistics.
    team = (
        commands.project_totals(project=target).where(visible_project.exists())
        if postgres
        else select(
            func.count().label("total"),
            func.count().filter(Task.status == "Done").label("done"),
        ).where(
            Task.project == target,
            visible_project.exists(),
            work.ACTIVE_TASK,
        )
    )
    groups = {
        "projects": select(projects).order_by(projects.c.id),
        "members": select(members),
        "users": users,
        "events": events,
    }
    if admin:
        # Expose the connection flag only. The provider secret itself must
        # never enter the workspace result, even for an administrator.
        groups["oversight"] = select(Project.id, Project.manager)
        groups["settings"] = select(
            Config.before,
            Config.repeat,
            Config.escalate,
            Config.cooldown,
            Config.provider,
            Config.model,
            Config.limit,
            Config.used,
            (Config.secret != "").label("connected"),
        ).where(Config.id == 1)
    if postgres:
        query = select(
            revision.label("revision"),
            *(commands.row_group(q).label(name) for name, q in groups.items()),
        )
        # Resolve deep links and the requested board from the same snapshot.
        # A missing or private task must still return the user's metadata.
        focus = (
            select(Task.id, Task.project)
            .where(
                Task.id == target, Task.project.in_(ids.where(live)), work.ACTIVE_TASK
            )
            .cte("focused_task")
        )
        focus_id = select(focus.c.id).scalar_subquery()
        focus_project = select(focus.c.project).scalar_subquery()
        anchor = select(literal(1)).subquery()
        # Do not skip a closed first project in favor of a later one.
        home = (
            select(case((live, projects.c.id)))
            .order_by(projects.c.id)
            .limit(1)
            .scalar_subquery()
        )
        return {
            "metadata": query,
            "full": query.add_columns(commands.full_window(ids)),
            "team": query.add_columns(team.subquery()),
            "home": query.add_columns(*commands.board_columns(home)),
            "timeline": query.add_columns(
                commands.timeline_window(visible_project.scalar_subquery())
            ),
            "task": query.add_columns(
                Task, *commands.board_columns(focus_project, target)
            ).select_from(anchor.outerjoin(Task, Task.id == focus_id)),
            "board": query.add_columns(
                *commands.board_columns(visible_project.scalar_subquery())
            ),
        }
    return groups, team


_REVISION = {admin: _revision_query(admin) for admin in (False, True)}
_WORKSPACE = {
    admin: _workspace_queries(admin, postgres=False) for admin in (False, True)
}
_POSTGRES_WORKSPACE = {
    (admin, many): _workspace_queries(admin, postgres=True, many=many)
    for admin in (False, True)
    for many in (False, True)
}

visibility.prepare_workspace(_POSTGRES_WORKSPACE)


def _project_window_access(admin):
    return (
        select(
            Project.details["archived"].as_boolean().label("closed"),
            _REVISION[admin].scalar_subquery().label("current_revision"),
        )
        .join_from(Project, Member, Member.project == Project.id)
        .where(
            Project.id == bindparam("pid"),
            Member.user == bindparam("uid"),
            Member.active.is_(True),
        )
        .subquery()
    )


_CONTINUATIONS = {
    admin: commands.timeline_query(False, access=_project_window_access(admin))
    for admin in (False, True)
}
_ARCHIVE_PAGES = {
    admin: commands.archive_query(_project_window_access(admin))
    for admin in (False, True)
}
_DATE_PAGES = {
    (admin, dates): reports.continuation_query(_REVISION[admin], dates)
    for admin in (False, True)
    for dates in (False, True)
}


def revision(s, u):
    return s.scalar(_REVISION[u.role == "admin"], {"uid": u.id}) or 0


def _workspace(s, u, admin, mode, target):
    params = {"uid": u.id, "workspace_target": target, "offset": 0}
    if s.bind.dialect.name == "postgresql":
        # Read the baseline and metadata in a single round trip and snapshot.
        queries = _POSTGRES_WORKSPACE[admin, s.info.get("many_projects", False)]
        return (
            s.execute(queries.get(mode, queries["metadata"]), params).mappings().one()
        )
    queries, team = _WORKSPACE[admin]
    result = {"revision": revision(s, u)}
    for name, query in queries.items():
        result[name] = [dict(row) for row in s.execute(query, params).mappings()]
    if mode == "team":
        result.update(s.execute(team, params).mappings().one())
    return result


@app.get("/api/version")
def latest(s=Depends(db), u=Depends(reader)):
    if "polled_revision" in s.info:
        return {"revision": s.info["polled_revision"]}
    return {"revision": revision(s, u)}


_TASK_ACCESS = (Member.user == bindparam("uid"), Member.active.is_(True))
_ONE_TASK = (
    select(Task)
    .join(Member, Member.project == Task.project)
    .where(*_TASK_ACCESS, Task.id == bindparam("tid"))
)
_ACTIVE_PROJECT = Project.details["archived"].as_boolean().is_not(True)
_FOCUS = _ONE_TASK.join(Project, Project.id == Task.project).where(
    _ACTIVE_PROJECT, work.ACTIVE_TASK
)
# Scope each relationship to the same active project, even if an old link
# points elsewhere. Do not read related descriptions or attachment bytes.
_SUBJECT = _FOCUS.with_only_columns(
    Task.id, Task.project, Task.parent, work.BLOCKED.label("blocked")
).cte()
_RELATED = (
    select(*(getattr(Task, k) for k in contracts.RelatedTask.model_fields))
    .join_from(Task, _SUBJECT, Task.project == _SUBJECT.c.project)
    .where(
        work.ACTIVE_TASK,
        or_(
            Task.parent == _SUBJECT.c.id,
            Task.id == _SUBJECT.c.parent,
            Task.id == _SUBJECT.c.blocked,
        ),
    )
    .order_by(Task.rank, Task.id)
)
_DISCUSSION = (
    select(*(getattr(Note, k) for k in contracts.NoteView.model_fields))
    .where(Note.task == bindparam("tid"))
    .order_by(Note.id.desc())
    .limit(200)
)
_POSTGRES_FOCUS = select(
    Task, commands.row_group(_RELATED), commands.row_group(_DISCUSSION)
).join_from(Task, _SUBJECT, Task.id == _SUBJECT.c.id)


@app.get("/api/tasks/{tid}/focus", response_model=contracts.FocusedTask)
def focus_task(tid: int, s=Depends(db), u=Depends(reader)):
    # A Quick Open hit may belong to another project or a later board page.
    # Authorize it again and keep the current view's rows and totals intact.
    check(
        u.role in ("member", "manager", "admin") and 0 < tid < 2**31,
        "Task unavailable",
        404,
    )
    params = {"uid": u.id, "tid": tid}
    if s.bind.dialect.name == "postgresql":
        row = s.execute(_POSTGRES_FOCUS, params).one_or_none()
        check(row, "Task unavailable", 404)
        task, related, notes = row
    else:
        task = s.scalar(_FOCUS, params)
        check(task, "Task unavailable", 404)
        related = s.execute(_RELATED, params).mappings().all()
        notes = s.execute(_DISCUSSION, params).mappings().all()
    return {
        **commands.task_data(task),
        "related": related or [],
        "notes": notes or [],
    }


class QuickSearch(BaseModel):
    query: str


_QUICK = (
    select(Task.id, Task.project, Task.title)
    .join(Member, Member.project == Task.project)
    .join(Project, Project.id == Task.project)
    .where(*_TASK_ACCESS, _ACTIVE_PROJECT, work.ACTIVE_TASK)
    .order_by(Task.rank, Task.id)
)
_SEARCH_TEXT = (
    func.coalesce(Task.title, "null")
    + " K-"
    + Task.id.cast(String)
    + " · "
    + func.coalesce(Project.name, "null")
)
_QUICK_TEXT = _QUICK.add_columns(_SEARCH_TEXT.label("text"))
_QUICK_DIGITS = _QUICK_TEXT.where(func.strpos(_SEARCH_TEXT, bindparam("digits")) > 0)
_QUICK_MATCH = _QUICK_TEXT.where(
    or_(
        func.strpos(func.lower(_SEARCH_TEXT.collate("C")), bindparam("term")) > 0,
        func.octet_length(Task.title) != func.length(Task.title),
        func.octet_length(Project.name) != func.length(Project.name),
    )
)


@app.post("/api/quick", response_model=list[contracts.QuickHit])
def quick_search(d: QuickSearch, s=Depends(db), u=Depends(reader)):
    # Keep the query text out of URLs. Search the same title and subtitle
    # as the dialog, treating percent and underscore as literal characters.
    check(u.role in ("member", "manager", "admin"))
    term = d.query.strip().lower()
    if "\x00" in term:
        return []
    params = {"uid": u.id, "term": term}
    if not term:
        return s.execute(_QUICK.limit(60), params).mappings().all()

    # Database collations can disagree with the browser on dotted I and
    # final sigma. Retain non-ASCII candidates and apply the cap only after
    # matching. Stream them so a common query can stop at the first 60 hits.
    from itertools import islice

    query = _QUICK_TEXT
    if s.bind.dialect.name == "postgresql":
        # Lowercasing preserves ASCII digits. A substantial numeric suffix
        # can narrow the stream even when every project name is non-ASCII.
        digits = term[len(term.rstrip("0123456789")) :]
        if len(digits) >= 3:
            params["digits"] = digits
            query = _QUICK_DIGITS
        else:
            query = _QUICK_MATCH
    with s.execute(query.execution_options(yield_per=128), params) as rows:
        hits = (row for row in rows.mappings() if term in row["text"].lower())
        return list(islice(hits, 60))


_CHOICE_SIZE = 5000
_CHOICES = (
    select(Task.id, Task.rank, Task.title)
    .join(Member, Member.project == Task.project)
    .join(Project, Project.id == Task.project)
    .where(
        *_TASK_ACCESS,
        Task.project == bindparam("pid"),
        _ACTIVE_PROJECT,
        work.ACTIVE_TASK,
        Task.id > bindparam("after"),
    )
    .order_by(Task.id)
    .limit(_CHOICE_SIZE + 1)
)
_TEMPLATE = Task.details["template"].as_boolean().is_(True)
_NEW_CHOICES = _CHOICES.add_columns(
    Task.priority,
    case((_TEMPLATE, Task.body)).label("body"),
    case((_TEMPLATE, Task.details)).label("template"),
)


@app.get(
    "/api/choices/{pid}",
    response_model=contracts.Choices,
    response_model_exclude_unset=True,
)
def choices(
    pid: int,
    after: int = 0,
    templates: bool = False,
    s=Depends(db),
    u=Depends(reader),
):
    check(u.role in ("member", "manager", "admin"))
    check(0 < pid < 2**31 and 0 <= after < 2**31, "Invalid cursor", 422)
    # These are scalar columns only. Keep the session transaction but skip
    # ORM row processing and unpack template columns only on create.
    rows = (
        s.connection()
        .execute(
            _NEW_CHOICES if templates else _CHOICES,
            {"pid": pid, "uid": u.id, "after": after},
        )
        .all()
    )
    page = rows[:_CHOICE_SIZE]
    result = {
        "items": [row[:3] for row in page],
        "more": page[-1].id if len(rows) > _CHOICE_SIZE else None,
    }
    if templates:
        result["templates"] = [
            dict(
                id=task_id,
                rank=rank,
                title=title,
                body=body,
                priority=priority,
                details={k: details.get(k, "") for k in ("labels", "custom")},
            )
            for task_id, rank, title, priority, body, details in page
            if details
        ]
    return _choices_response(result)


@app.get("/api/tasks/{tid}", response_model=contracts.TaskView)
def one_task(tid: int, s=Depends(db), u=Depends(reader)):
    t = s.scalar(_ONE_TASK, {"uid": u.id, "tid": tid})
    check(t and u.role != "pending", "Task unavailable", 404)
    return commands.task_data(t)


@app.get(
    "/api/boards/{pid}/lane",
    response_model=contracts.Lane,
    response_model_exclude_unset=True,
)
def lane_page(pid: int, status: str, after: str, s=Depends(db), u=Depends(reader)):
    check(u.role in ("manager", "member", "admin") and 0 < pid < 2**31)
    return commands.lane(s, pid, u.id, status, after)


# Validate and encode large responses in the worker already serving the
# request. Keep the same wire contract and exclude absent compact fields.
def _json_response(model):
    adapter = TypeAdapter(model)

    def respond(content):
        checked = adapter.validate_python(content, from_attributes=True)
        return Response(
            adapter.dump_json(checked, by_alias=True, exclude_unset=True),
            media_type="application/json",
        )

    return respond


_choices_response = _json_response(contracts.Choices)
_page_response = _json_response(contracts.Page)
_state_response = _json_response(contracts.Workspace | contracts.Pending)
_ack_response = _json_response(contracts.Ack)


@app.get("/api/tasks", response_model=contracts.Page, response_model_exclude_unset=True)
def more_tasks(
    after: int,
    compact: bool = False,
    project: int = 0,
    archived_only: bool = False,
    batch: bool = False,
    schedule: bool = False,
    context: bool = False,
    x_karya_filter: str = Header(default=""),
    s=Depends(db),
    u=Depends(reader),
):
    check(u.role != "pending" and after > 0)
    if context:
        check(0 < project < 2**31 and after < 2**31, "Invalid cursor", 422)
        return commands.context_page(s, project, u.id, after)
    ids = s.query(Member.project).filter_by(user=u.id, active=True)
    if project:
        ids = ids.filter(Member.project == project)
    if schedule:
        return commands.schedule_page(s, ids, after)
    return _page_response(
        commands.task_page(
            s,
            ids,
            after,
            compact,
            batch=batch,
            archived_only=archived_only,
            filters=x_karya_filter if compact and batch and project else "",
        )
    )


@app.get(
    "/api/projects/{pid}/timeline",
    response_model=contracts.Page,
    response_model_exclude_unset=True,
)
def timeline_page(
    pid: int, offset: int, version: int, s=Depends(db), u=Depends(reader)
):
    check(
        0 < pid < 2**31 and 0 < offset < 2**31 and offset % commands.WINDOW_SIZE == 0,
        "Invalid timeline offset",
        422,
    )
    check(u.role in ("member", "manager", "admin"))
    return commands.timeline(
        s,
        pid,
        offset,
        continuation=_CONTINUATIONS[u.role == "admin"],
        uid=u.id,
        version=version,
    )


@app.get(
    "/api/projects/{pid}/archive",
    response_model=contracts.Page,
    response_model_exclude_unset=True,
)
def archive_page(pid: int, offset: int, version: int, s=Depends(db), u=Depends(reader)):
    check(
        0 < pid < 2**31 and 0 < offset < 2**31 and offset % commands.WINDOW_SIZE == 0,
        "Invalid archive offset",
        422,
    )
    check(u.role in ("member", "manager", "admin"))
    return commands.archive(
        s,
        pid,
        offset,
        continuation=_ARCHIVE_PAGES[u.role == "admin"],
        uid=u.id,
        version=version,
    )


@app.get(
    "/api/projects/{pid}/dates",
    response_model=contracts.Page,
    response_model_exclude_unset=True,
)
def date_page(
    pid: int,
    offset: int,
    version: int,
    low: int,
    high: int,
    calendar: bool,
    s=Depends(db),
    u=Depends(reader),
):
    check(u.role in ("member", "manager", "admin"))
    return reports.continuation(
        s,
        _DATE_PAGES[u.role == "admin", calendar],
        u.id,
        pid,
        offset,
        version,
        low,
        high,
        dates=calendar,
    )


def list_number(number):
    if len(number) <= 8 and number.isascii() and number.isdecimal():
        return max(1, int(number))
    return 1


@app.get(
    "/api/state",
    response_model=contracts.Workspace | contracts.Pending,
    response_model_exclude_unset=True,
)
def state(
    x_karya_view: str = Header(default="full"),
    x_karya_boot: str = Header(default=""),
    x_karya_periods: str = Header(default=""),
    x_karya_filter: str = Header(default=""),
    s=Depends(db),
    u=Depends(reader),
):
    initial = {"bootstrap": web_config()} if x_karya_boot == "1" else {}
    if u.role == "pending":
        return {"me": public(u), **initial}
    admin = u.role == "admin"
    mode, _, key = x_karya_view.partition(":")
    day = None
    if mode in ("list", "mine", "team"):
        key, _, number = key.partition(":")
        requested = list_number(number)
    elif mode == "dates":
        key = key.partition(":")[0]
    elif mode == "overview" and key.startswith(":"):
        day = reports.boundaries(key[1:], 1)
        key = ""
    target = 0
    if mode in ("board", "team", "task", "timeline"):
        target = int(key) if len(key) <= 10 and key.isascii() and key.isdecimal() else 0
        if not 0 < target < 2**31 or (mode != "task" and str(target) != key):
            target = 0
    workspace = _workspace(s, u, admin, mode, target)
    projects = workspace["projects"] or []
    events = workspace["events"] or []
    settings = None
    if admin and workspace["settings"]:
        settings = workspace["settings"][0]
        settings["connected"] = bool(
            settings["connected"] or local_provider_key(settings["provider"])
        )
    ps = [SimpleNamespace(**row) for row in projects]
    ids = [p.id for p in ps]
    managed = {p.id for p in ps if p.manager == u.id}
    scoped = next((p for p in ps if str(p.id) == key), None)
    focused = None
    if mode == "home":
        # The router opens the first visible board after sign-in.
        scoped = ps[0] if ps else None
    elif mode == "task":
        # Deep links can point beyond the first page of a lane. Only members
        # can read the task, including when the caller is an administrator.
        if "Task" in workspace:
            focused = workspace["Task"]
        elif target:
            focused = (
                s.query(Task)
                .filter(Task.id == target, Task.project.in_(ids), Task.archived == "")
                .first()
            )
        scoped = (
            next((p for p in ps if p.id == focused.project), None) if focused else None
        )
    if (
        mode in ("board", "task", "home")
        and scoped
        and not scoped.details.get("archived")
    ):
        board, children = commands.board(s, scoped, focused, workspace=workspace)
        extra = []
        if focused:
            visible = {card["id"] for lane in board.values() for card in lane["tasks"]}
            if focused.id not in visible:
                extra.append(commands.task_data(focused))
            blocked = focused.details.get("blocked")
            if blocked and blocked not in visible and blocked != focused.id:
                linked = s.scalar(
                    _ONE_TASK.where(Task.project == scoped.id, work.ACTIVE_TASK),
                    {"uid": u.id, "tid": blocked},
                )
                if linked:
                    extra.append(commands.task_data(linked))
        data = {
            "board": board,
            "tasks": extra,
            "children": children,
        }
    elif mode == "team":
        total, done = workspace["total"], workspace["done"]
        page = min(requested, max(1, (total + 49) // 50))
        data = {"tasks": [], "listing": {"page": page, "total": total, "done": done}}
    elif mode in ("list", "mine"):
        active = [
            p.id
            for p in ps
            if (mode == "mine" or p == scoped) and not p.details.get("archived")
        ]
        data = commands.list_page(
            s,
            active,
            requested,
            owner=u.id if mode == "mine" else None,
        )
    elif mode in ("overview", "dates"):
        active = [
            p.id
            for p in ps
            if (not key or p == scoped) and not p.details.get("archived")
        ]
        data = reports.initial(
            s, active, mode == "dates", x_karya_periods, events, day=day, uid=u.id
        )
    elif mode == "timeline":
        data = (
            commands.timeline(s, scoped.id, workspace=workspace)
            if scoped and not scoped.details.get("archived")
            else {"tasks": []}
        )
    elif mode == "archive-page":
        data = (
            commands.archive(s, scoped.id)
            if scoped and not scoped.details.get("archived")
            else {"tasks": []}
        )
    elif mode == "context":
        # The workspace assistant starts with the first project. Project
        # switching uses its own URL and reads only that project's context.
        target = scoped if key else (ps[0] if ps else None)
        data = (
            commands.context_page(s, target.id, u.id)
            if target and not target.details.get("archived")
            else {"tasks": [], "context": []}
        )
    elif mode == "schedule":
        data = commands.schedule_page(
            s, [scoped.id] if scoped else ([] if key else ids), 0
        )
    elif mode == "activity":
        # Only visible, live tasks can be linked from the activity feed.
        linked = {e["task"] for e in events if e["task"]}
        data = (
            commands.task_page(s, ids, 0, compact=True, linked=linked)
            if linked
            else {"tasks": []}
        )
    elif mode in ("summary", "task", "home"):
        data = {"tasks": []}
    elif mode in ("index", "board", "catalog", "archive"):
        data = commands.task_page(
            s,
            [scoped.id] if scoped else ([] if key else ids),
            0,
            compact=True,
            batch=mode in ("catalog", "archive"),
            archived_only=mode == "archive",
            filters=x_karya_filter if mode in ("catalog", "archive") and key else "",
        )
    elif "full_rows" in workspace:
        data = commands.page_result(workspace["full_rows"] or [])
    else:
        data = commands.task_page(s, ids, 0)
    return _state_response(
        dict(
            me=public(u),
            **initial,
            preferences=u.prefs,
            revision=workspace["revision"] or 0,
            oversight=workspace.get("oversight") or [],
            projects=projects,
            users=workspace["users"] or [],
            members=[
                m
                for m in workspace["members"] or []
                if admin or m["project"] in managed or m["active"]
            ],
            **data,
            events=events,
            settings=settings,
        )
    )


class Item(BaseModel, extra="forbid"):
    id: int
    version: int


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=4000)
    items: list[Item] = Field(default_factory=list, max_length=100)
    titles: list[str] = Field(default_factory=list, max_length=30)
    independent: bool | None = None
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


def lock_project(s, pid):
    # Project IDs never change. FOR NO KEY UPDATE still serializes all
    # project edits while allowing a worker holding a task lock to check
    # its project foreign key (FOR KEY SHARE) before committing.
    return s.get(Project, pid, with_for_update={"key_share": True})


def transfer(s, p, old, new):
    cancel_jobs(
        s,
        select(Task.id).where(
            Task.project == p.id, Task.owner == old, Task.status != "Done"
        ),
        "Reassigned",
    )
    wake = None if p.details.get("archived") else case((work.ACTIVE_TASK, now()))
    s.execute(
        update(Task)
        .where(Task.project == p.id, Task.owner == old, Task.status != "Done")
        .values(
            owner=new,
            version=Task.version + 1,
            wake=wake,
            warned=False,
            last=0,
            manual=0,
            escalated=False,
        )
        .execution_options(synchronize_session="evaluate")
    )


def _write_target(admin, lock_task):
    # Reuse the membership read to establish the client's merge base. This
    # statement must start *after* the project lock has been acquired.
    query = select(Member, _REVISION[admin].scalar_subquery().label("base")).where(
        Member.project == bindparam("pid"),
        Member.user == bindparam("uid"),
        Member.active.is_(True),
    )
    if lock_task:
        query = (
            query.add_columns(Task)
            .join_from(Member, Task, Task.project == Member.project)
            .where(Task.id == bindparam("tid"))
            .with_for_update(of=Task)
        )
    return query.execution_options(populate_existing=True)


_WRITE_TARGET = {
    (admin, lock): _write_target(admin, lock)
    for admin in (False, True)
    for lock in (False, True)
}
# Fetch the graph in the same post-lock snapshot as the target task.
# Preserve a missing prerequisite as NULL so validation returns the same
# error as an inaccessible or archived link, distinct from a missing task.
_LINKED_EDIT = {
    admin: _WRITE_TARGET[admin, True]
    .add_columns(work.PREREQUISITE)
    .outerjoin_from(Task, work.PREREQUISITE, true())
    for admin in (False, True)
}
_MEMBER_TARGET = (
    select(User, Member)
    .outerjoin(Member, and_(Member.user == User.id, Member.project == bindparam("pid")))
    .where(User.id == bindparam("person"))
)


def change(op, d, s, u, key, view=""):
    check(u.role != "pending")
    admin = u.role == "admin"
    if op in ("role", "approve", "settings", "handover", "test-provider") or (
        op == "ai" and d.mode == "Test"
    ):
        check(admin)
        check(u.fresh, "Confirm your identity to continue.", 428)
    previous, locked_project = commands.begin_command(s, u, key, op, d)
    if previous:
        return previous
    pid = d.project or None
    tid = None
    wake = False
    ordered = None
    team_patch = False
    activities = []

    def active(i):
        return work.active_member(s, pid, i)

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
        # Serialize both participants so two admins cannot demote each other
        # concurrently and leave the workspace without an administrator.
        participants = (
            s.query(User)
            .filter(User.id.in_([u.id, d.user]))
            .order_by(User.id)
            .with_for_update()
            .populate_existing()
            .all()
        )
        check(len(participants) == 2 and u.role == "admin")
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
                .with_for_update(key_share=True)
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
            and d.role in ("member", "manager", "suspended", "admin")
            and (d.role != "admin" or v.role in ("member", "manager"))
        )
        if d.role not in ("manager", "admin"):
            check(
                not s.query(Project).filter_by(manager=v.id).first(),
                "Transfer managed projects first",
                409,
            )
        if d.role == "suspended":
            v.revoked = now() + 1
            s.query(WebSession).filter_by(user_id=v.id).delete()
            for m in s.query(Member).filter_by(user=v.id):
                p = lock_project(s, m.project)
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
        p = Project(
            name=d.title.strip(),
            manager=u.id,
            details={"independent": True} if d.independent else {},
        )
        s.add(p)
        s.flush()
        pid = p.id
        s.add(Member(user=u.id, project=pid, active=True))
    else:
        p = locked_project or (lock_project(s, pid) if pid else None)
        check(p)
        manager = p.manager == u.id
        team_patch = view == f"team:{pid}" and (
            op == "request"
            or (op == "project-edit" and bool(p.details.get("archived")) == d.archived)
        )
        if team_patch:
            check(manager)
            target_row = s.execute(
                _WRITE_TARGET[admin, False], {"pid": pid, "uid": u.id}
            ).one_or_none()
            check(target_row and active(u.id))
            s.info["changes"] = {
                "base": target_row.base or 0,
                "tasks": {},
                "events": {},
            }
        if op == "project-edit":
            check(manager and active(u.id))
            wake = work.edit_project(s, p, d)
        elif op in ("request", "approve", "handover"):
            row = s.execute(
                _MEMBER_TARGET, {"pid": pid, "person": d.user}
            ).one_or_none()
            check(row)
            v, m = row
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
            independent = p.details.get("independent", False)
            manager = manager and not independent
            locked = None
            prerequisite = None
            if op != "ai":
                lock_task = op in (
                    "status",
                    "order",
                    "edit",
                    "comment",
                    "archive",
                    "trash",
                    "restore",
                ) and not p.details.get("archived")
                linked_edit = (
                    lock_task
                    and op == "edit"
                    and d.blocked
                    and s.bind.dialect.name == "postgresql"
                )
                target_row = s.execute(
                    _LINKED_EDIT[admin]
                    if linked_edit
                    else _WRITE_TARGET[admin, lock_task],
                    {"pid": pid, "uid": u.id, "tid": d.id, "root_id": d.blocked},
                ).one_or_none()
                check(target_row)
                if linked_edit:
                    prerequisite = target_row
                if lock_task:
                    locked = target_row
                s.info["changes"] = {
                    "base": target_row.base or 0,
                    "tasks": {},
                    "events": {},
                }
            check(active(u.id))
            check(not p.details.get("archived"), "Restore this project first", 409)
            if independent:
                requested = {x.id for x in d.items}
                if op not in ("create", "plan", "bulk", "ai"):
                    requested.add(d.id)
                if d.blocked:
                    requested.add(d.blocked)
                if op == "order":
                    requested.add(d.user)
                if requested:
                    allowed = (
                        s.query(Task.id)
                        .filter(
                            Task.id.in_(requested),
                            Task.project == pid,
                            or_(Task.owner == u.id, Task.creator == u.id),
                        )
                        .count()
                    )
                    check(allowed == len(requested))
                if op == "ai":
                    visibility.scope_reads(s, u.id)
            if op == "bulk":
                events = work.bulk(s, u, p, d)
                if d.action in ("archive", "trash", "assign") or (
                    d.action == "status" and d.status == "Done"
                ):
                    cancel_jobs(
                        s,
                        [x.id for x in d.items],
                        {"assign": "Reassigned", "status": "Completed"}.get(
                            d.action, "Archived"
                        ),
                        d.owner if d.action == "assign" else None,
                    )
                # Only the authenticated project can supply replacement rows.
                # Read under the same lock, but keep task data out of receipts.
                prefix = f"list:{pid}:"
                refill = None
                if view.startswith(prefix) and not independent:
                    refill = commands.list_page(
                        s, [pid], list_number(view[len(prefix) :])
                    )
                    refill.setdefault("children", {})
                result = commands.finish(s, {"ok": True}, activity=(pid, u.id, events))
                if refill is not None:
                    result["refill"] = refill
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
                        and (independent or parent.status != "Done")
                        and not parent.archived
                        and not parent.parent
                    )
                items = [
                    Task(
                        project=pid,
                        parent=d.parent or None,
                        creator=u.id,
                        owner=d.owner,
                        title=title.strip(),
                        due=d.due,
                        wake=now(),
                    )
                    for title in d.titles
                ]
                s.add_all(items)
                s.flush()
                events = [(item.id, d.owner, "Plan created") for item in items]
                result = commands.finish(
                    s, {"count": len(d.titles)}, activity=(pid, u.id, events)
                )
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
                        not parent.parent and (independent or parent.status != "Done"),
                        "Parent must be open",
                        409,
                    )
                t = Task(project=pid, creator=u.id, parent=d.parent)
                # Linked tasks need their generated ID for cycle detection.
                # Otherwise insert the complete task just once below.
                if d.blocked:
                    s.add(t)
                    s.flush()
            else:
                t = locked.Task if locked else task(d.id)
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
                    if op != "restore":
                        cancel_jobs(s, [t.id], "Archived")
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
                    ordered = commands.reorder(
                        s, t, anchor, d.action == "after", view == f"board:{pid}"
                    )
                elif op == "detach":
                    check(t.parent and (manager or task(t.parent).creator == u.id))
                    t.parent = None
                    t.version += 1
                elif op == "manual":
                    check(edit)
                    manual(s, t, d.body)
                    wake = True
                elif op == "status":
                    if d.status == "Done":
                        cancel_jobs(s, [t.id], "Completed")
                    work.change_status(
                        s, t, d.status, u, manager, work.stages(p), independent
                    )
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
                t.details = work.extra(s, t, d, prerequisite)
                notify_owner = t.owner != d.owner and u.id != d.owner
                if t.owner != d.owner:
                    t.manual = 0
                if op == "edit" and t.due != d.due:
                    t.deadline_revision += 1
                if (t.owner, t.due) != (d.owner, d.due):
                    if op == "edit":
                        cancel_jobs(
                            s, [t.id], "Rescheduled" if t.due != d.due else "Reassigned"
                        )
                    t.warned = False
                    t.last = 0
                    t.escalated = False
                    t.wake = now() if t.status != "Done" else None
                    wake = True
                for k in ("title", "owner", "body", "due", "priority"):
                    setattr(t, k, getattr(d, k))
                t.version = 1 if op == "create" else t.version + 1
                if op == "create" and not d.blocked:
                    s.add(t)
            # A status update already has a locked task ID. Let finish()
            # write it together with its activity and retry receipt.
            if op != "status":
                s.flush()
            tid = t.id
            if op in ("create", "edit") and notify_owner:
                activities.append((tid, d.owner, "Assigned task"))
    action = op
    if op == "approve":
        action += " " + d.action
    elif op == "role" and d.role:
        action += " " + d.role
    elif op == "status":
        action += " " + t.status
    recipient = d.user if op in ("request", "approve", "handover", "role") else None
    project_id = pid if op not in ("role", "settings") else None
    activities.append((tid, recipient, action))
    result = commands.finish(
        s,
        {"id": tid or pid},
        activity=(project_id, u.id, activities),
        status_task=t if op == "status" else None,
    )
    if team_patch:
        if op == "request":
            result["membership"] = {
                k: getattr(m, k) for k in contracts.Membership.__annotations__
            }
        else:
            result["project"] = {
                k: getattr(p, k) for k in contracts.ProjectView.__annotations__
            }
    if ordered is not None:
        result["ordered"] = ordered
    if wake:
        enqueue(now())
    return result


def register_command(op):
    schema = contracts.command_model(Form, op)
    response = contracts.Answer if op in ("ai", "test-provider") else contracts.Ack

    def handle(
        d: schema,
        request: Request,
        s=Depends(db),
        u=Depends(identity),
        idempotency_key: str | None = Header(
            None, min_length=12, max_length=64, pattern="^[a-zA-Z0-9_-]+$"
        ),
    ):
        result = change(
            op,
            Form.model_validate(d.model_dump()),
            s,
            u,
            idempotency_key,
            request.headers.get("x-karya-view", ""),
        )
        return _ack_response(result) if response is contracts.Ack else result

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
    return _ack_response(
        change("status", Form(id=tid, **d.model_dump()), s, u, idempotency_key)
    )


@app.get("/api/ready")
def ready(s=Depends(db)):
    s.execute(select(Task.deadline_revision).limit(1))
    return {"ready": True}


@app.get("/api/insights")
def insights(
    scope: str,
    metric: str = "",
    start: int = 0,
    end: int = 0,
    page: int = 0,
    owner: int = 0,
    status: str = "",
    since: str = "",
    until: str = "",
    s=Depends(db),
    u=Depends(identity),
):
    from insights import report

    return report(s, u, scope, metric, start, end, page, owner, status, since, until)


@app.post("/api/retry-mail")
def retry_mail(token: str, s=Depends(db), u=Depends(identity)):
    from models import MailJob
    from delivery import mark

    check(u.role == "admin")
    check(u.fresh, "Confirm your identity to continue.", 428)
    job = s.get(MailJob, token, with_for_update=True)
    check(job and job.stage == "Failed", "Only exhausted jobs can be retried", 409)
    job.failures = 0
    job.available = now()
    mark(s, job, "Pending", "Administrator requested retry", u.id)
    s.commit()
    enqueue(now())
    return {"ok": True}


@app.get("/api/tasks/{tid}/reminders")
def task_reminders(tid: int, page: int = 0, s=Depends(db), u=Depends(identity)):
    from insights import ZONE, SIZE
    from models import MailJob

    check(0 < tid < 2**31 and 0 <= page < 100000, "Invalid page or task", 422)
    t = s.scalar(_ONE_TASK, {"uid": u.id, "tid": tid})
    check(t and u.role in ("member", "manager", "admin"), "Task unavailable", 404)
    p = s.get(Project, t.project)
    check(
        u.id in (t.owner, t.creator)
        or (u.id == p.manager and not p.details.get("independent")),
        "Task unavailable",
        404,
    )
    jobs = (
        s.query(MailJob)
        .filter_by(task=tid)
        .order_by(MailJob.updated.desc().nullslast(), MailJob.token)
        .offset(page * SIZE)
        .limit(SIZE + 1)
        .all()
    )
    return dict(
        zone=ZONE.key,
        more=len(jobs) > SIZE,
        rows=[
            dict(
                kind=j.kind,
                stage=j.stage,
                reason=j.reason,
                at=j.updated,
                attempts=j.attempts,
            )
            for j in jobs[:SIZE]
        ],
    )
