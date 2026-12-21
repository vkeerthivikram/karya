"""Loopback integration environment, with independent authentication and SMTP."""

import json
import gc
import asyncio
from models import Session
from main import LOCAL_REVISION, cookie_digest
from fastapi.concurrency import run_in_threadpool
import os, secrets, time, hashlib, smtplib, threading, logging
from email.message import EmailMessage
from pathlib import Path
from sqlalchemy.engine import make_url
from sqlalchemy import Column, String, Integer
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
import pyotp
from cryptography.fernet import Fernet
from fastapi import Request, Depends, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, SecretStr

if (
    os.getenv("K_SERVICE")
    or os.getenv("KARYA_WORKSTATION") != "1"
    or make_url(os.environ["DATABASE_URL"]).host != "127.0.0.1"
):
    raise RuntimeError("Use local_stack.py")
from main import app, db, check, session_user, issue_session, check_api
from models import Base, engine, User, now, Recovery, Event, WebSession
import delivery, ai
from sqlalchemy import text
from pydantic import field_validator

vault = Fernet(Path(".local/workspace/vault").read_bytes())
ph = PasswordHasher()


class Account(Base):
    __tablename__ = "local_logins"
    email = Column(String, primary_key=True)
    password = Column(String, nullable=False)
    seed = Column(String, nullable=False)
    code = Column(String)
    expires = Column(Integer)
    last = Column(Integer, default=-1)
    attempts = Column(Integer, default=0)
    locked = Column(Integer, default=0)


Base.metadata.create_all(engine, tables=[Account.__table__])


def digest(x):
    return hashlib.sha256(x.encode()).hexdigest()


MAIL_FILE = Path(".local/workspace/resend.enc")


def mail_key():
    if os.getenv("KARYA_SMTP_PORT"):
        return None
    if os.getenv("RESEND_KEY"):
        return os.environ["RESEND_KEY"]
    if MAIL_FILE.exists():
        record = vault.decrypt(MAIL_FILE.read_bytes()).decode()
        if record.startswith("re_"):
            return record
        saved = json.loads(record)
        return saved["key"] if saved.get("sender") == delivery.SENDER else None
    return None


def smtp(to, subject, text, token=None):
    if not os.getenv("KARYA_SMTP_PORT"):
        key = mail_key()
        if not key:
            raise HTTPException(
                503, "Email delivery is not configured. Contact the administrator."
            )
        return delivery.resend_email(
            key, to, subject, text, "local-" + token if token else None
        )
    msg = EmailMessage()
    msg["From"] = delivery.SENDER
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text)
    with smtplib.SMTP(
        "127.0.0.1", int(os.getenv("KARYA_SMTP_PORT", "11025")), timeout=5
    ) as mail:
        mail.send_message(msg)


def guard(r):
    check_api(r)
    check(
        r.client.host == "127.0.0.1"
        and r.url.hostname in ("127.0.0.1", "localhost")
        and r.headers.get("x-karya") == "1"
    )


def session(request: Request, s=Depends(db)):
    guard(request)
    return session_user(request, s, True)


# Only this loopback entry point installs local authentication. FastAPI can
# reuse its dependency graph instead of rebuilding it for overrides on each call.
app.state.local_identity = session


class MailSetup(BaseModel, extra="forbid"):
    key: SecretStr | None = None


@app.get("/api/local/mail")
def mail_status(u=Depends(session)):
    check(u.role == "admin")
    key = mail_key()
    return {
        "configured": bool(key),
        "sender": delivery.SENDER,
        "managed": bool(os.getenv("RESEND_KEY") or os.getenv("KARYA_SMTP_PORT")),
    }


@app.post("/api/local/mail")
def configure_mail(d: MailSetup, u=Depends(session)):
    import tempfile

    check(u.role == "admin")
    check(u.fresh, "Confirm your identity to change email delivery.", 428)
    check(not os.getenv("KARYA_SMTP_PORT"), "Email settings are locked during testing.")
    if d.key is not None:
        check(not os.getenv("RESEND_KEY"), "The server environment controls this key.")
        key = d.key.get_secret_value().strip()
        check(
            key.startswith("re_")
            and 12 <= len(key) <= 256
            and key.isascii()
            and key.isprintable()
            and " " not in key,
            "Enter a Resend API key.",
            422,
        )
    else:
        key = mail_key()
        check(key, "Enter a sending key first.", 422)
    delivery.resend_email(
        key,
        u.email,
        "Karya · Email delivery check",
        "Your administrator requested this test from Karya. No action is required.",
    )
    if d.key is not None:
        with tempfile.NamedTemporaryFile(dir=MAIL_FILE.parent, delete=False) as tmp:
            tmp.write(vault.encrypt(key.encode()))
        os.replace(tmp.name, MAIL_FILE)
    return {"configured": True, "sender": delivery.SENDER}


@app.post("/api/local/recovery-codes")
def recovery_codes(u=Depends(session), s=Depends(db)):
    check(u.fresh, "Confirm your identity", 428)
    check(u.role != "pending")
    s.get(User, u.id, with_for_update=True)
    s.query(Recovery).filter_by(user_id=u.id).delete()
    codes = [secrets.token_hex(16) for _ in range(8)]
    s.add_all(Recovery(user_id=u.id, digest=digest(c)) for c in codes)
    s.add(Event(actor=u.id, action="Recovery codes replaced"))
    s.commit()
    return {"codes": codes}


class Login(BaseModel):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def address(cls, value):
        import re

        value = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9._%+\-]+@[a-z0-9.-]+\.[a-z]{2,63}", value):
            raise ValueError("Invalid email")
        return value

    password: str = Field(min_length=12, max_length=128)
    code: str = Field("", max_length=64)
    reset: bool = False
    recovery: str = Field("", max_length=40)
    challenge: str = Field("", max_length=1024)


@app.get("/api/local/setup")
def setup_status(request: Request, s=Depends(db)):
    guard(request)
    return {"needed": s.query(User).first() is None}


@app.post("/api/local/{action}")
def login(action: str, d: Login, request: Request, s=Depends(db)):
    guard(request)
    check(action in ("setup", "register", "login", "resend"), "Unknown operation", 404)
    if action == "setup":
        s.execute(text("SELECT pg_advisory_xact_lock(775803)"))
        check(not s.query(User).first(), "Administrator already configured", 409)
        existing = s.query(Account).first()
        check(
            not existing or existing.email == d.email,
            "Setup in progress. Use the original email.",
            409,
        )
        if existing:
            try:
                ph.verify(existing.password, d.password)
            except VerifyMismatchError:
                raise HTTPException(401, "Invalid credentials")
            return {
                "stage": "totp",
                "secret": vault.decrypt(existing.seed.encode()).decode(),
            }
        secret = pyotp.random_base32()
        s.add(
            Account(
                email=d.email,
                password=ph.hash(d.password),
                seed=vault.encrypt(secret.encode()).decode(),
            )
        )
        s.commit()
        return {"stage": "totp", "secret": secret}
    if action != "login":
        check(s.query(User).first(), "Set up the administrator first", 409)
    a = s.get(Account, d.email, with_for_update=True)
    if action == "register":
        check(not a, "Already registered. Verify your email or sign in.", 409)
        code = secrets.token_hex(8)
        a = Account(
            email=d.email,
            password=ph.hash(d.password),
            seed=vault.encrypt(pyotp.random_base32().encode()).decode(),
            code=digest(code),
            expires=now() + 900,
        )
        s.add(a)
        smtp(d.email, "Verify Karya registration", "Verification code: " + code)
        s.commit()
        return {"stage": "verify"}
    check(a and now() >= a.locked, "Check credentials or wait before retrying", 401)

    def fail():
        a.attempts += 1
        if a.attempts == 5:
            failed = s.query(User).filter_by(email=d.email).first()
            if failed:
                s.add(
                    Event(
                        actor=failed.id,
                        action="Sign-in temporarily locked",
                        state="Failed",
                    )
                )
        if a.attempts >= 5:
            a.locked = now() + 300
            a.attempts = 0
        s.commit()
        raise HTTPException(
            401,
            "Invalid or expired credentials. Wait for a fresh code if you just used one.",
        )

    if d.reset:
        check(
            action == "login"
            and not request.headers.get("x-karya-reauth")
            and not a.code
        )
        user = s.query(User).filter_by(email=d.email).first()
        row = s.get(Recovery, digest(d.recovery.strip()), with_for_update=True)
        current = now() // 30
        if (
            not user
            or user.role in ("pending", "suspended")
            or not row
            or row.user_id != user.id
            or current <= a.last
            or not pyotp.TOTP(vault.decrypt(a.seed.encode()).decode()).verify(d.code)
        ):
            fail()
        a.password = ph.hash(d.password)
        a.last = current
        a.attempts = 0
        s.delete(row)
        s.query(WebSession).filter_by(user_id=user.id).delete()
        s.add(Event(actor=user.id, action="Password reset with recovery code"))
        return issue_session(request, s, user, now(), True)
    try:
        ph.verify(a.password, d.password)
    except VerifyMismatchError:
        fail()
    if action == "resend" and a.code:
        check(
            a.expires < now() + 840, "Wait a minute before requesting another code", 429
        )
        code = secrets.token_hex(8)
        a.code = digest(code)
        a.expires = now() + 900
        smtp(d.email, "Verify Karya registration", "Verification code: " + code)
        s.commit()
        return {"stage": "verify"}
    secret = vault.decrypt(a.seed.encode()).decode()
    if a.code:
        if not d.code:
            return {"stage": "verify"}
        if a.expires < now() or not secrets.compare_digest(digest(d.code), a.code):
            fail()
        a.code = None
        a.attempts = 0
        s.commit()
        return {"stage": "totp", "secret": secret}
    if d.recovery:
        check(not request.headers.get("x-karya-reauth"))
        user = s.query(User).filter_by(email=d.email).first()
        row = s.get(Recovery, digest(d.recovery.strip()), with_for_update=True)
        if (
            not user
            or user.role in ("pending", "suspended")
            or not row
            or row.user_id != user.id
        ):
            fail()
        if not d.challenge:
            fresh = pyotp.random_base32()
            challenge = vault.encrypt(json.dumps([row.digest, fresh]).encode()).decode()
            return {"stage": "replace", "challenge": challenge, "secret": fresh}
        try:
            expected, fresh = json.loads(vault.decrypt(d.challenge.encode(), ttl=300))
        except Exception:
            fail()
        if expected != row.digest or not pyotp.TOTP(fresh).verify(d.code):
            fail()
        secret = fresh
        a.seed = vault.encrypt(secret.encode()).decode()
        a.last = -1
        s.delete(row)
        s.query(WebSession).filter_by(user_id=user.id).delete()
        s.add(Event(actor=user.id, action="Authenticator replaced with recovery code"))
    if not d.code:
        return {"stage": "totp"}
    current = now() // 30
    if current <= a.last or not pyotp.TOTP(secret).verify(d.code):
        fail()
    a.last = current
    a.attempts = 0
    u = s.query(User).filter_by(email=d.email).first()
    if not u:
        s.execute(text("SELECT pg_advisory_xact_lock(775803)"))
        u = User(
            uid=secrets.token_hex(16),
            email=d.email,
            name=d.email.split("@")[0].replace(".", " ").title(),
            role="admin" if not s.query(User).first() else "pending",
        )
        s.add(u)
        s.flush()
    check(u.role != "suspended")
    return issue_session(request, s, u, now(), True)


# A workstation is one process. Wake waiting clients on successful commands,
# then re-check the session and visibility before reporting any change.
signal = asyncio.Condition()
generation = 0


def notify_clients(asgi_app):
    async def handle(scope, receive, send):
        if (
            scope["type"] != "http"
            or scope["method"] not in ("POST", "PATCH")
            or scope["path"] in ("/api/renew", "/api/quick")
        ):
            return await asgi_app(scope, receive, send)

        async def respond(message):
            global generation
            if message["type"] == "http.response.start" and message["status"] < 300:
                async with signal:
                    generation += 1
                    signal.notify_all()
            await send(message)

        await asgi_app(scope, receive, respond)

    return handle


app.add_middleware(notify_clients)


def current_revision(request):
    with Session() as s:
        ticket = s.execute(LOCAL_REVISION, {"digest": cookie_digest(request)}).one_or_none()
        check(ticket and ticket.local and ticket.expires > now(), "Sign in again", 401)
        check(
            ticket.role != "suspended" and ticket.authenticated >= ticket.revoked,
            "Sign in again",
            401,
        )
        return ticket.revision or 0


@app.get("/api/local/updates")
async def updates(request: Request, since: int):
    guard(request)
    end = time.monotonic() + 24
    while True:
        observed = generation
        value = await run_in_threadpool(current_revision, request)
        if value != since or time.monotonic() >= end:
            return {"revision": value}
        # A zero-time disconnect probe can miss the message through ASGI
        # middleware. Wait for either event and always reap the losing task.
        async def disconnected():
            while (await request.receive())["type"] != "http.disconnect":
                pass

        async def changed():
            async with signal:
                await signal.wait_for(lambda: generation != observed)

        closed = asyncio.create_task(disconnected())
        updated = asyncio.create_task(changed())
        try:
            await asyncio.wait(
                {closed, updated}, timeout=max(0, end - time.monotonic()),
                return_when=asyncio.FIRST_COMPLETED,
            )
            if closed.done():
                closed.result()
                return {"revision": since}
            if updated.done():
                updated.result()
        finally:
            closed.cancel()
            updated.cancel()
            await asyncio.gather(closed, updated, return_exceptions=True)


def worker():
    while True:
        try:
            delivery.tick()
        except Exception:
            logging.error("Local reminder scan failed")
        time.sleep(3)


delivery.smtp_transport = smtp
ai.local_vault = vault
# Pay for tracing the imported dependencies before serving local traffic.
# Otherwise the first full collection can stall an edit holding task locks.
gc.collect()
if os.getenv("KARYA_EXTERNAL_WORKER") != "1":
    threading.Thread(target=worker, daemon=True).start()


class WorkspaceFiles(StaticFiles):
    async def get_response(self, path, scope):
        # Only browser navigations should fall back to the client router.
        if (
            scope["method"] in {"GET", "HEAD"}
            and "text/html" in Request(scope).headers.get("accept", "")
            and path.split("/", 1)[0] not in {"api", "assets"}
            and not Path(path).suffix
        ):
            path = "index.html"
        return await super().get_response(path, scope)


app.mount("/", WorkspaceFiles(directory="dist", html=True))
